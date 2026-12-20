"""Lifecycle and narrow local bridge for the UG.IA-managed VS Code window."""
from __future__ import annotations
import json
import os
import secrets
from pathlib import Path
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.request

class VSCodeLifecycle:
    def __init__(self, runtime_root: Path):
        self.runtime_root = runtime_root.resolve()
        self.workspace_root = (self.runtime_root / "workspaces").resolve()
        self.profile_root = self.runtime_root / "VSCodeProfile"
        self.data_root = self.profile_root / "data"
        self.extensions_root = self.profile_root / "extensions"
        self.code = Path(os.environ.get(
            "UGIA_VSCODE_EXE",
            r"C:\Users\uge\AppData\Local\Programs\Microsoft VS Code\Code.exe"))
        self.lock = threading.RLock()
        self.session = None
        self.last_heartbeat = time.monotonic()
        monitor = threading.Thread(target=self._watch_studio, name="ugia-vscode-lifecycle", daemon=True)
        monitor.start()

    def _inside_workspace(self, workspace: Path) -> Path:
        root = workspace.resolve()
        try:
            root.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError("VS Code solo puede abrir workspaces de UG.IA en D:.") from None
        if not root.is_dir():
            raise ValueError("El workspace seleccionado no existe.")
        return root

    def _request(self, endpoint: str, payload=None, timeout=4):
        session = self.session
        if not session:
            return None
        info = session["bridge"]
        data = json.dumps(payload or {}).encode("utf-8")
        request = urllib.request.Request(
            "http://127.0.0.1:%d/%s" % (info["port"], endpoint),
            data=data, method="POST",
            headers={"Content-Type":"application/json",
                     "Authorization":"Bearer " + info["token"]})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read(65536).decode("utf-8"))
        except (OSError, ValueError, urllib.error.URLError):
            return None

    def open_for_agent(self, workspace: Path):
        root = self._inside_workspace(workspace)
        with self.lock:
            if self.session and self.session["workspace"] == root:
                self._request("start", {"workspace":str(root)})
                return {"workspace":str(root), "reused":True}
            if self.session:
                self._close_locked()
            if not self.code.is_file():
                raise RuntimeError("No se encontró el VS Code instalado y verificado.")
            self.data_root.mkdir(parents=True, exist_ok=True)
            self.extensions_root.mkdir(parents=True, exist_ok=True)
            session_id = secrets.token_hex(8)
            data_dir = self.data_root
            user_dir = data_dir / "User"
            user_dir.mkdir(parents=True, exist_ok=True)
            settings = user_dir / "settings.json"
            if not settings.exists():
                settings.write_text(json.dumps({
                    "telemetry.telemetryLevel":"off",
                    "extensions.autoCheckUpdates":False,
                    "extensions.autoUpdate":False,
                    "git.decorations.enabled":True,
                    "scm.diffDecorations":"all",
                    "workbench.colorCustomizations":{
                        "gitDecoration.modifiedResourceForeground":"#57d68d",
                        "gitDecoration.untrackedResourceForeground":"#57d68d",
                        "diffEditor.insertedTextBackground":"#2fa86a44",
                        "editorGutter.addedBackground":"#3fbf74"
                    }
                }, indent=2), encoding="utf-8")
            global_storage = data_dir / "User" / "globalStorage" / "ugia.agent-activity" / "bridge.json"
            args = [str(self.code), "--new-window", "--user-data-dir", str(data_dir),
                    "--extensions-dir", str(self.extensions_root), str(root)]
            flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            child = subprocess.Popen(args, cwd=str(root), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     shell=False, creationflags=flags)
            deadline = time.monotonic() + 35
            bridge = None
            while time.monotonic() < deadline:
                try:
                    value = json.loads(global_storage.read_text(encoding="utf-8"))
                    if (isinstance(value, dict) and type(value.get("port")) is int
                            and isinstance(value.get("token"), str)
                            and str(value.get("workspace", "")).lower() == str(root).lower()):
                        bridge = value
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(0.25)
            if not bridge:
                if child.poll() is None:
                    try:
                        subprocess.run(["taskkill.exe","/PID",str(child.pid),"/T","/F"],
                                       stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL,timeout=8,shell=False)
                    except Exception: pass
                raise RuntimeError("VS Code se abrió, pero el puente local de UG.IA no respondió.")
            self.session = {"workspace":root, "data":data_dir, "child":child,
                            "bridge":bridge, "opened_at":time.monotonic(),"session_id":session_id}
            if not self._request("start", {"workspace":str(root)}):
                self.session = None
                raise RuntimeError("VS Code abrió, pero no confirmó el workspace.")
            return {"workspace":str(root), "reused":False}

    def heartbeat(self):
        with self.lock:
            self.last_heartbeat = time.monotonic()

    def _watch_studio(self):
        while True:
            time.sleep(2)
            with self.lock:
                stale = self.session is not None and time.monotonic() - self.last_heartbeat > 15
                if stale:
                    self._close_locked()

    def record_changes(self, changes):
        paths = []
        for change in changes if isinstance(changes, list) else []:
            if isinstance(change, dict) and isinstance(change.get("path"), str):
                paths.append(change["path"])
        if paths:
            self._request("changed", {"paths":paths})

    def finish_agent(self):
        with self.lock:
            if self.session:
                self._request("finish", {})

    def close(self):
        with self.lock:
            return self._close_locked()

    def _close_locked(self):
        session = self.session
        if not session:
            return {"ok":True, "closed":False}
        ack = self._request("close", {}, timeout=8)
        child = session.get("child")
        if child and child.poll() is None:
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                pass
        self.session = None
        return {"ok":bool(ack and ack.get("ok")), "closed":True}
