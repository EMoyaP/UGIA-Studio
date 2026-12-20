"""Studio-owned adapter for the official local Codex App Server."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import queue
import secrets
import subprocess
import threading
import time
from vscode_lifecycle import VSCodeLifecycle

MAX_LINE = 1024 * 1024
MAX_EVENTS = 2000
MAX_OUTPUT = 200_000
MODEL = "qwen4-35b-a3b-uncensored-q4_k_m"
PROVIDER = "ugia_polystrata"
PROVIDER_BASE_URL = os.environ.get("UGIA_AGENT_BASE_URL", "http://127.0.0.1:10100/inference/v1")

class CodexRun:
    def __init__(self, exe: Path, home: Path, workspace: Path, objective: str, expected_hash: str, resume_id=None, on_thread=None, on_finish=None, editor=None):
        self.id = secrets.token_urlsafe(24)
        self.exe, self.home, self.workspace = exe.resolve(), home.resolve(), workspace.resolve()
        self.objective = objective.strip()
        self.expected_hash = expected_hash.lower()
        self.started = time.monotonic()
        self.state = "starting"
        self.thread_id = None
        self.resume_id, self.on_thread, self.on_finish = resume_id, on_thread, on_finish
        self.editor = editor
        self.tokens = None
        self.completed_at = None
        self.finalizing = True
        self.turn_id = None
        self.events = []
        self.output = ""
        self.pending = None
        self.error = None
        self.result = None
        self.lock = threading.RLock()
        self.write_lock = threading.Lock()
        self.decision_event = threading.Event()
        self.decision = None
        self.incoming = queue.Queue(maxsize=256)
        self.stop_event = threading.Event()
        self.proc = None
        self.reader = None
        self.worker = threading.Thread(target=self._run, name="ugia-codex-" + self.id[:8], daemon=True)
        self.worker.start()

    def _record(self, kind, value):
        with self.lock:
            self.events.append({"time": round(time.monotonic() - self.started, 2), "kind": kind, "value": value})
            if len(self.events) > MAX_EVENTS:
                del self.events[:len(self.events)-MAX_EVENTS]

    def _view(self):
        with self.lock:
            elapsed = round((self.completed_at or time.monotonic()) - self.started, 1)
            return {"id": self.id, "state": self.state, "thread_id": self.thread_id,
                    "turn_id": self.turn_id, "workspace": str(self.workspace),
                    "elapsed_seconds": elapsed, "finalizing": self.finalizing,
                    "events": list(self.events[-250:]), "output": self.output[-MAX_OUTPUT:],
                    "approval": (dict(self.pending["public"]) if self.pending else None),
                    "error": self.error, "result": self.result,
                    "tokens_generated": self.tokens, "tokens_per_second": round(self.tokens / elapsed, 2) if self.tokens is not None and elapsed > 0 else None}

    def view(self):
        return self._view()

    def _read_output(self):
        try:
            while not self.stop_event.is_set():
                raw = self.proc.stdout.readline(MAX_LINE + 1)
                if not raw:
                    self.incoming.put_nowait({"_eof": True})
                    return
                if len(raw) > MAX_LINE:
                    self.incoming.put_nowait({"_fatal": "Codex App Server line exceeded limit."})
                    return
                msg = json.loads(raw)
                if not isinstance(msg, dict):
                    raise ValueError("Invalid App Server message.")
                self.incoming.put_nowait(msg)
        except Exception:
            try: self.incoming.put_nowait({"_fatal": "Codex App Server output was invalid or exceeded limits."})
            except queue.Full: pass

    def _send(self, obj):
        raw = json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(raw) > 32768 or not self.proc or self.proc.poll() is not None:
            raise RuntimeError("Codex App Server is unavailable.")
        with self.write_lock:
            self.proc.stdin.write(raw)
            self.proc.stdin.flush()

    def _receive(self, deadline):
        while time.monotonic() < deadline:
            try:
                msg = self.incoming.get(timeout=min(.25, max(.01, deadline-time.monotonic())))
            except queue.Empty:
                if self.stop_event.is_set():
                    raise RuntimeError("Run interrupted.")
                if self.proc and self.proc.poll() is not None:
                    raise RuntimeError("Codex App Server exited.")
                continue
            if "_fatal" in msg: raise RuntimeError(msg["_fatal"])
            if "_eof" in msg: raise RuntimeError("Codex App Server closed its output.")
            return msg
        raise TimeoutError("Codex App Server request timed out.")

    def _approval(self, msg):
        method = msg.get("method")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if method not in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
            self._send({"id": msg["id"], "error": {"code": -32601, "message": "Unsupported local request"}})
            self._record("blocked_request", method)
            return
        token = secrets.token_urlsafe(24)
        kind = "command" if method.endswith("commandExecution/requestApproval") else "file_change"
        public = {"token": token, "kind": kind}
        if kind == "command":
            public.update({"command": params.get("command"), "cwd": params.get("cwd"),
                           "actions": params.get("commandActions"), "reason": params.get("reason"),
                           "available_decisions": params.get("availableDecisions")})
        else:
            public.update({"reason": params.get("reason"), "grant_root": str(params.get("grantRoot") or "")})
        with self.lock:
            self.pending = {"rpc_id": msg["id"], "method": method, "public": public}
            self.decision = None
            self.decision_event.clear()
            self.state = "approval"
        self._record("approval_requested", {k:v for k,v in public.items() if k != "token"})
        if not self.decision_event.wait(300):
            choice = "cancel"
        else:
            choice = self.decision or "cancel"
        response = {"decision": choice}
        self._send({"id": msg["id"], "result": response})
        with self.lock:
            self.pending = None
            self.state = "running"
            self.decision = None
        self._record("approval_resolved", choice)

    def approve(self, token, allow):
        if type(allow) is not bool:
            raise ValueError("Approval choice must be true or false.")
        with self.lock:
            pending = self.pending
            if not pending or pending["public"]["token"] != token or self.decision_event.is_set():
                raise ValueError("Approval is no longer pending.")
            self.decision = "accept" if allow else "decline"
            self.decision_event.set()
        return self.view()

    def cancel(self):
        with self.lock:
            if self.state in ("finished", "failed", "cancelled"):
                return self._view()
            self.state = "cancelling"
            pending = self.pending
            if pending:
                self.decision = "cancel"
                self.decision_event.set()
        try:
            if self.thread_id and self.turn_id and self.proc and self.proc.poll() is None:
                self._send({"id": 900001, "method": "turn/interrupt", "params": {"threadId": self.thread_id, "turnId": self.turn_id}})
        except Exception: pass
        self.stop_event.set()
        self._record("cancel_requested", "User requested cancellation.")
        return self.view()

    def _rpc(self, ident, method, params, timeout=120):
        self._send({"id": ident, "method": method, "params": params})
        deadline = time.monotonic() + timeout
        while True:
            msg = self._receive(deadline)
            if "method" in msg:
                if "id" in msg:
                    self._approval(msg)
                    continue
                self._notification(msg)
                continue
            if msg.get("id") != ident:
                raise RuntimeError("Unexpected Codex RPC response.")
            if "error" in msg:
                err = msg.get("error") if isinstance(msg.get("error"), dict) else {}; raise RuntimeError("Codex rejected " + method + ": " + str(err.get("code", "?")) + " " + str(err.get("message", "unknown error"))[:240])
            result = msg.get("result")
            if not isinstance(result, dict):
                raise RuntimeError("Codex returned an invalid RPC result.")
            return result

    def _notification(self, msg):
        method = msg.get("method", "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if method == "error":
            detail = params.get("message", "Codex reported an error.")
            error = {key: value for key, value in params.items() if key in ("message", "willRetry", "threadId", "turnId")}
            self._record("error", error or detail)
            # Surface terminal server errors immediately instead of leaving the UI
            # in its generic "working" state until the turn timeout.
            if params.get("willRetry") is not True:
                with self.lock:
                    if self.state in ("starting", "running"):
                        self.error = str(detail)[:400]
                        self.state = "failed"
            return
        if method == "item/agentMessage/delta":
            delta = params.get("delta")
            if isinstance(delta, str):
                with self.lock:
                    self.output = (self.output + delta)[-MAX_OUTPUT:]
        if method in ("item/started", "item/completed"):
            item = params.get("item") if isinstance(params.get("item"), dict) else {}
            summary = {"type": item.get("type"), "id": item.get("id")}
            if item.get("type") == "agentMessage" and isinstance(item.get("text"), str):
                summary["text"] = item["text"][:5000]
                with self.lock: self.output = item["text"][-MAX_OUTPUT:]
            elif item.get("type") == "commandExecution":
                summary.update({k:item.get(k) for k in ("command","cwd","status","exitCode") if k in item})
                summary["output"] = str(item.get("aggregatedOutput") or "")[-4000:]
            elif item.get("type") == "mcpToolCall":
                summary.update({k:item.get(k) for k in ("server","tool","status")})
            elif item.get("type") == "fileChange":
                changes = item.get("changes")
                if isinstance(changes, list):
                    summary["changes"] = [{"path":c.get("path"),"kind":c.get("kind"),"diff":str(c.get("diff",""))[:8000]}
                                          for c in changes[:30] if isinstance(c,dict)]
                    if self.editor:
                        try: self.editor.record_changes(changes)
                        except Exception: pass
            self._record(method, summary)
        elif method == "turn/completed":
            turn = params.get("turn") if isinstance(params.get("turn"),dict) else {}
            status = turn.get("status")
            failure = turn.get("error") or turn.get("lastError")
            with self.lock:
                self.result = {"status": status, "id": turn.get("id"), "error": failure}
                self.state = "finished" if status == "completed" else "failed"
                if status != "completed" and not self.error:
                    self.error = str(failure or f"Codex turn ended with status {status or 'unknown'}.")[:400]
            self._record("turn_completed", self.result)
        elif method == "thread/tokenUsage/updated":
            if not self.turn_id or params.get("turnId") != self.turn_id:
                return
            usage = params.get("tokenUsage") or {}
            total = (usage.get("total") or {}).get("outputTokens")
            last = (usage.get("last") or {}).get("outputTokens")
            if type(total) is int and type(last) is int:
                with self.lock:
                    if not hasattr(self, "usage_baseline"):
                        self.usage_baseline = max(0, total - last) if self.resume_id else 0
                    self.tokens = max(0, total - self.usage_baseline)
            self._record(method, params)
        elif method == "turn/started":
            if params.get("threadId") == self.thread_id:
                self.turn_id = (params.get("turn") or {}).get("id")
            self._record(method, params)
        elif method == "thread/started":
            self._record(method, params)

    def _run(self):
        try:
            if not self.exe.is_file() or self.exe.stat().st_size > 512*1024*1024:
                raise RuntimeError("The D: Codex executable is missing or invalid.")
            digest = hashlib.sha256()
            with self.exe.open("rb") as f:
                for block in iter(lambda:f.read(1024*1024), b""): digest.update(block)
            if digest.hexdigest() != self.expected_hash:
                raise RuntimeError("The D: Codex executable hash changed.")
            if not self.workspace.is_dir() or self.workspace == Path(self.workspace.anchor):
                raise RuntimeError("Choose a valid project workspace.")
            env = dict(os.environ)
            env.pop("CODEX_WINDOWS_REGISTERED_CORE", None)
            env.pop("CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY", None)
            for key in list(env):
                if key.upper() in ("OPENAI_API_KEY","OPENAI_BASE_URL","HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","CODEX_API_KEY"):
                    env.pop(key, None)
            env["CODEX_HOME"] = str(self.home)
            runtime_root = self.home.resolve().parent.parent
            env["RUSTUP_HOME"] = str(runtime_root / "rustup")
            env["CARGO_HOME"] = str(self.home.resolve().parent / "cargo-cache")
            env["PATH"] = str(runtime_root / "cargo" / "bin") + os.pathsep + env.get("PATH", "")
            env["UGIA_LOCAL_API_KEY"] = "local-polystrata-only"
            env["NO_PROXY"] = "127.0.0.1,localhost"
            env["no_proxy"] = env["NO_PROXY"]
            log_dir = self.home.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            err = (log_dir / ("codex-app-server-" + time.strftime("%Y%m%d-%H%M%S") + ".err.log")).open("ab")
            self.proc = subprocess.Popen([str(self.exe), "app-server", "--listen", "stdio://", "--strict-config"],
                cwd=str(self.workspace), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=err, shell=False, bufsize=0, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.reader = threading.Thread(target=self._read_output, daemon=True)
            self.reader.start()
            init = self._rpc(1, "initialize", {"clientInfo":{"name":"ugia-studio","title":"UG.IA Studio","version":"0.24.7"},
                "capabilities":{"experimentalApi":True,"explicitGatewayOauth":False,"requiredHumanApproval":True}}, timeout=60)
            if not isinstance(init.get("userAgent"), str) or not init.get("userAgent"):
                raise RuntimeError("Codex App Server identity was not verified.")
            if Path(init.get("codexHome","")).resolve() != self.home:
                raise RuntimeError("Codex App Server opened a different data folder.")
            self._send({"method":"initialized"})
            conf = self._rpc(2, "config/read", {"cwd":str(self.workspace),"includeLayers":False}, timeout=30).get("config",{})
            provider = (conf.get("model_providers") or {}).get(PROVIDER,{})
            if (conf.get("model") != MODEL or conf.get("model_provider") != PROVIDER or
                provider.get("base_url") != PROVIDER_BASE_URL or provider.get("wire_api") != "responses" or
                conf.get("web_search") != "disabled" or conf.get("analytics",{}).get("enabled") is not False):
                raise RuntimeError("Codex effective provider or offline policy did not match Studio configuration.")
            thread_params = {"model":MODEL,"modelProvider":PROVIDER,"cwd":str(self.workspace),
                "approvalPolicy":"never","sandbox":"workspace-write","runtimeWorkspaceRoots":[str(self.workspace)],"ephemeral":False,
                "baseInstructions":("Use only the selected local workspace and configured local model. Build the requested software; do not stop at a plan or code pasted into chat. All AI inference stays on local Qwen; never call hosted AI services. Stay within the scoped workspace-write roots. Run ordinary project commands and relevant dependency/official-extension downloads automatically. Stop only for system/OS access, credentials, or writes outside those roots. "
                    "Start with a bounded survey: read project instructions and inspect only the relevant files, using at most three short discovery commands or 45 seconds. Then begin implementation. Do not repeat environment/toolchain probing after a concrete blocker is confirmed. "
                    "For story work, read structured files selectively: load only the assigned story, its dependencies, and explicitly required canon fields. Never print an entire backlog, transcript, generated file, target directory, toolchain, or cache into model context. Do not create scratch or temporary files; write only to files assigned by the active story unless that story explicitly requires another deliverable. "
                    "If a dependency or tool is missing, verify that once, then keep building source and report the exact build limitation. Never retry a failed install/download with the same method. If a child CLI fails because its inherited stdout/stderr pipe is denied, make one sandbox-preserving retry with stdin redirected from NUL and stdout/stderr redirected to a bounded log file inside the workspace; read only the relevant log lines. Do not change sandbox settings or bypass isolation. "
                    "Keep every tool-call argument and command under 6000 characters. For large files, make small sequential edits of at most 2500 characters each, with quoting-safe commands; after each edit verify only the affected file or focused output. Do not dump source code or large command output in chat. "
                    "Use the selected workspace as the project root unless existing project structure clearly specifies otherwise; avoid accidental nested project folders. Preserve existing user files and data. "
                    "For software tasks, Studio opens VS Code on the exact selected workspace with its isolated D: profile before this agent starts; do not open duplicate windows. The local UG.IA extension marks files changed during the agent run in green and opens changed files for review. Work only in the selected workspace and the isolated VSCodeProfile data/extensions roots on D:. Relevant project dependencies and extensions may be downloaded automatically from the official Visual Studio Marketplace after verifying the exact ID and verified publisher; record installations and never use untrusted VSIX files or request administrator access. Network is permitted only for project dependencies and official extensions by instruction; every AI inference remains on the configured local Qwen endpoint, never hosted AI APIs. "
                    "Run the task's relevant local checks, record exact pass/fail evidence, and report untested behavior as untested. Track elapsed time and token throughput from runtime metrics when available; distinguish measured values from estimates. Keep reasoning concise and task-focused; do not dump source code in chat.")}
            if self.resume_id:
                thread_params.pop("ephemeral")
                thread_params["threadId"] = self.resume_id
                thread_params["excludeTurns"] = True
            t = self._rpc(3, "thread/resume" if self.resume_id else "thread/start", thread_params, timeout=90)
            thread = t.get("thread") if isinstance(t.get("thread"),dict) else {}
            sand = t.get("sandbox") if isinstance(t.get("sandbox"),dict) else {}
            self._record("thread_start_debug", {"cwd":t.get("cwd"),"sandbox":t.get("sandbox"),"model":t.get("model"),"modelProvider":t.get("modelProvider"),"thread":t.get("thread")})
            if not thread.get("id") or t.get("model") != MODEL or t.get("modelProvider") != PROVIDER:
                raise RuntimeError("Codex thread did not use the requested local model.")
            if str(t.get("cwd","")).lower() != str(self.workspace).lower() or sand.get("type") != "workspaceWrite" or sand.get("networkAccess") is not False:
                raise RuntimeError("Codex workspace or local-only sandbox was not verified.")
            if self.resume_id and thread["id"] != self.resume_id:
                raise RuntimeError("Codex resumed a different conversation.")
            self.thread_id = thread["id"]
            if self.on_thread:
                self.on_thread(self.thread_id)
            self._record("thread_started", {"thread_id":self.thread_id,"model":MODEL,"workspace":str(self.workspace),"thread_network":False,"turn_network":True})
            with self.lock: self.state = "running"
            vscode_profile = Path(__file__).resolve().parent.parent / "VSCodeProfile"
            cargo_cache = self.home.resolve().parent / "cargo-cache"
            allowed_roots = [str(self.workspace), str(vscode_profile / "data"),
                             str(vscode_profile / "extensions"), str(cargo_cache)]
            started = self._rpc(4, "turn/start", {
                "threadId":self.thread_id, "effort":"low",
                "approvalPolicy":"never",
                "sandboxPolicy":{"type":"workspaceWrite","writableRoots":allowed_roots,
                    "networkAccess":True,"excludeTmpdirEnvVar":True,"excludeSlashTmp":True},
                "input":[{"type":"text","text":self.objective,"textElements":[]}]
            }, timeout=120)
            turn = started.get("turn") if isinstance(started.get("turn"),dict) else {}
            self.turn_id = turn.get("id")
            deadline = time.monotonic() + 1800
            while self.state in ("running","approval","cancelling") and time.monotonic() < deadline:
                if self.state == "cancelling" and self.stop_event.is_set(): break
                msg = self._receive(deadline)
                if "method" in msg:
                    if "id" in msg: self._approval(msg)
                    else: self._notification(msg)
            if time.monotonic() >= deadline: raise TimeoutError("Codex agent exceeded its 30-minute limit.")
            with self.lock:
                if self.state == "cancelling": self.state = "cancelled"
                elif self.state == "running": self.state = "finished"
        except Exception as exc:
            with self.lock:
                if self.state not in ("cancelled","cancelling"):
                    self.state = "failed"
                    self.error = f"{type(exc).__name__}: {str(exc)[:400]}"
            self._record("failed", self.error or "Codex agent failed.")
        finally:
            self.stop_event.set()
            proc = self.proc
            if proc and proc.poll() is None:
                try: proc.terminate(); proc.wait(timeout=4)
                except Exception:
                    try:
                        subprocess.run(["taskkill.exe","/PID",str(proc.pid),"/T","/F"],stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,shell=False)
                    except Exception: pass
            if self.reader and self.reader.is_alive(): self.reader.join(timeout=2)
            with self.lock:
                self.completed_at = time.monotonic()
                if self.state == "cancelling":
                    self.state = "cancelled"
            try:
                if self.editor:
                    self.editor.finish_agent()
                if self.on_finish:
                    self.on_finish(self.view())
            except Exception:
                with self.lock:
                    self.state = "failed"
                    self.error = "No se pudo guardar el resultado en el historial."
            finally:
                with self.lock:
                    self.finalizing = False

class CodexAgents:
    def __init__(self, exe, home, expected_hash):
        self.exe, self.home, self.expected_hash = Path(exe), Path(home), expected_hash
        self.runs = {}
        self.lock = threading.RLock()
        self.editor = VSCodeLifecycle(self.home.resolve().parent.parent)
    def start(self, workspace, objective, resume_id=None, on_thread=None, on_finish=None):
        if not isinstance(objective,str) or not objective.strip() or len(objective)>12000:
            raise ValueError("Describe an objective within 12,000 characters.")
        with self.lock:
            active=[r for r in self.runs.values() if r.view()["finalizing"]]
            if active: raise ValueError("There is already an active Codex Studio run.")
            editor_info=self.editor.open_for_agent(Path(workspace))
            run=CodexRun(self.exe,self.home,Path(workspace),objective,self.expected_hash,resume_id,on_thread,on_finish,self.editor)
            run._record("vscode_workspace_opened", editor_info)
            self.runs[run.id]=run
            if len(self.runs)>8:
                for key in list(self.runs):
                    if self.runs[key].view()["state"] in ("finished","failed","cancelled"):
                        del self.runs[key]
                        if len(self.runs)<=8:break
            return run.view()
    def close_editor(self):
        with self.lock:
            active=[run for run in self.runs.values() if run.view()["finalizing"]]
        for run in active:
            run.cancel()
        deadline=time.monotonic()+12
        while time.monotonic()<deadline and any(run.view()["finalizing"] for run in active):
            time.sleep(0.1)
        return self.editor.close()
    def get(self, ident):
        with self.lock: run=self.runs.get(ident)
        if not run: raise ValueError("Unknown Codex Studio run.")
        return run
