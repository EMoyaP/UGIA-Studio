"""Exclusive local GPU runtime switching for PolyStrata and ComfyUI."""
from __future__ import annotations

import base64
import ctypes
import copy
import json
import os
import re
import secrets
import struct
import subprocess
import threading
import time
import uuid
import urllib.error
import urllib.request
try:
    import provider_router
except ImportError:
    provider_router = None
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
RUNTIME = APP.parent
DATA = RUNTIME / "Data"
IMAGE_ROOT = RUNTIME / "ImageGen"
PORTABLE = IMAGE_ROOT / "portable" / "ComfyUI_windows_portable"
COMFY = PORTABLE / "ComfyUI"
IMAGE_PY = PORTABLE / "python_embeded" / "python.exe"
IMAGE_CONFIG = IMAGE_ROOT / "extra_model_paths.yaml"
IMAGE_DATA = DATA / "ImageGen"
POLY_PY = APP / "engines" / "PolyStrata" / "python-env" / "Scripts" / "python.exe"
POLY_SERVER = APP / "engines" / "PolyStrata-source" / "terminal" / "serve" / "server.py"
POLY_CONFIG = DATA / "PolyStrata" / "studio-test" / "experiments" / "poly-uncensored-q4km-20261211" / "retry-vram2048" / "config.json"
MANIFEST = DATA / "PolyStrata" / "studio-test" / "studio-processes.json"
STATE = IMAGE_DATA / "runtime.json"
OUTPUT_NAME_MAP = IMAGE_DATA / "output-names.json"
API_TEMPLATE = IMAGE_DATA / "workflows" / "moss_api_template.json"
IMAGE_MODELS = RUNTIME / "Models" / "ImageGen"
VIDEO_ROOT = RUNTIME / "VideoGen"
POLY_PORT = int(os.environ.get("NEMOTRON_LLM_PORT", "8088"))
IMAGE_PORT = 8188
MIN_RAM_GIB = 8.0
MIN_VRAM_MIB = 1000
MAX_TEMP_C = 80
_LOCK = threading.RLock()
_WATCHER = None


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _ram_free_gib():
    m = _MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise RuntimeError("No se pudo leer la memoria libre de Windows.")
    return m.ullAvailPhys / (1024 ** 3)


def _gpu():
    result = subprocess.run(["nvidia-smi", "--query-gpu=memory.free,temperature.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, check=True)
    fields = result.stdout.strip().splitlines()[0].split(",")
    if len(fields) < 2:
        raise RuntimeError("nvidia-smi devolvió datos incompletos.")
    return int(fields[0].strip()), float(fields[1].strip())


def resource_usage():
    """Return current physical RAM and local NVIDIA VRAM use for the Studio UI."""
    memory = _MEMORYSTATUSEX()
    memory.dwLength = ctypes.sizeof(memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        raise RuntimeError("No se pudo leer la memoria de Windows.")
    gib = 1024 ** 3
    resources = {
        "ram_total_gib": round(memory.ullTotalPhys / gib, 2),
        "ram_used_gib": round((memory.ullTotalPhys - memory.ullAvailPhys) / gib, 2),
        "ram_free_gib": round(memory.ullAvailPhys / gib, 2),
        "vram_total_mib": None,
        "vram_used_mib": None,
        "vram_free_mib": None,
        "gpu_temp_c": None,
    }
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,memory.free,temperature.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True)
        fields = [field.strip() for field in result.stdout.strip().splitlines()[0].split(",")]
        if len(fields) == 4 and all(field.isdigit() for field in fields[:3]):
            resources.update({
                "vram_used_mib": int(fields[0]),
                "vram_total_mib": int(fields[1]),
                "vram_free_mib": int(fields[2]),
                "gpu_temp_c": float(fields[3]) if fields[3].replace(".", "", 1).isdigit() else None,
            })
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        pass
    return resources


def _limits():
    ram = _ram_free_gib()
    vram, temp = _gpu()
    if ram < MIN_RAM_GIB:
        raise ValueError(f"Cambio detenido: quedan {ram:.1f} GiB de RAM libre; mínimo {MIN_RAM_GIB:.0f} GiB.")
    if vram < MIN_VRAM_MIB:
        raise ValueError(f"Cambio detenido: quedan {vram} MiB de VRAM libre; mínimo {MIN_VRAM_MIB} MiB.")
    if temp >= MAX_TEMP_C:
        raise ValueError(f"Cambio detenido: GPU a {temp:.0f} °C; límite {MAX_TEMP_C} °C.")
    return {"ram_free_gib": round(ram, 2), "vram_free_mib": vram, "gpu_temp_c": temp}


def _read_json(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _post_json(url, payload=None, timeout=3):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def _healthy(mode):
    try:
        if mode == "image":
            # Model loading can briefly block ComfyUI's event loop. Give the
            # health endpoint time to answer before treating it as a dead process.
            _read_json(f"http://127.0.0.1:{IMAGE_PORT}/system_stats", 8)
        else:
            _read_json(f"http://127.0.0.1:{POLY_PORT}/v1/models", 2)
        return True
    except (OSError, ValueError, TimeoutError, urllib.error.URLError):
        return False


def _load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"mode": "chat", "updated": None}


def _write_state(mode, **extra):
    IMAGE_DATA.mkdir(parents=True, exist_ok=True)
    state = {"mode": mode, "updated": datetime.now().astimezone().isoformat(), **extra}
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)
    return state


def _load_manifest():
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def _save_manifest(value):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(tmp, MANIFEST)


def _process_info(pid):
    script = ("$p=Get-CimInstance Win32_Process -Filter 'ProcessId=" + str(int(pid)) + "'; "
              "if($p){[Console]::WriteLine($p.ExecutablePath);[Console]::WriteLine($p.CommandLine)}")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, timeout=12)
    lines = result.stdout.splitlines()
    return (lines[0].strip(), lines[1].strip()) if len(lines) >= 2 else ("", "")


def _stop_owned(pid, root, command_token):
    if not pid:
        return
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise ValueError("El identificador del motor guardado no es válido.")
    executable, command = _process_info(pid)
    if not executable:
        return
    root_norm = os.path.normcase(os.path.abspath(root)) + os.sep
    exe_norm = os.path.normcase(os.path.abspath(executable))
    if not exe_norm.startswith(root_norm) or command_token.casefold() not in command.casefold():
        raise ValueError("No detuve un proceso que no coincide con el motor local registrado.")
    tree_script = ("$rootPid=" + str(pid) + "; $all=@(Get-CimInstance Win32_Process); "
                   "$ids=[System.Collections.Generic.HashSet[int]]::new(); [void]$ids.Add($rootPid); "
                   "do{$changed=$false; foreach($p in $all){if($ids.Contains([int]$p.ParentProcessId) -and $ids.Add([int]$p.ProcessId)){$changed=$true}}}while($changed); "
                   "$ids | ForEach-Object {[Console]::WriteLine($_)}")
    tree_result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", tree_script],
                                 capture_output=True, text=True, timeout=12)
    owned_ids = [int(value) for value in tree_result.stdout.splitlines() if value.strip().isdigit()]
    if not owned_ids:
        owned_ids = [pid]
    result = subprocess.run(["taskkill.exe", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, timeout=20)
    if result.returncode not in (0, 128):
        raise RuntimeError("Windows no pudo cerrar el motor local registrado.")
    # Do not claim memory release until the engine and its spawned workers exit.
    id_list = ",".join(str(value) for value in owned_ids)
    wait_script = ("$ids=@(" + id_list + "); for($i=0;$i -lt 80;$i++){ "
                   "$alive=Get-CimInstance Win32_Process | Where-Object {$ids -contains [int]$_.ProcessId}; "
                   "if(-not $alive){exit 0}; Start-Sleep -Milliseconds 250 }; exit 1")
    waited = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", wait_script],
                           capture_output=True, text=True, timeout=24)
    if waited.returncode != 0:
        raise RuntimeError("El proceso del motor sigue activo; Studio permanece abierto para no declarar memoria liberada.")


def _wait_down(mode, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if not _healthy(mode):
            return
        time.sleep(0.5)
    raise RuntimeError(f"El motor {mode} no liberó el puerto a tiempo.")


def _wait_up(mode, process, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if process.poll() is not None:
            raise RuntimeError(f"El motor {mode} terminó al arrancar. Revisa data\\logs.")
        _limits()
        if _healthy(mode):
            return
        time.sleep(2)
    raise RuntimeError(f"El motor {mode} no respondió dentro del tiempo esperado.")


def _launch_poly(manifest):
    if _healthy("chat"):
        pid = manifest.get("engine_pid")
        if pid:
            return int(pid)
        raise ValueError("El puerto de Poly está ocupado por un proceso que no consta en el registro de Studio.")
    _limits()
    if not all(p.is_file() for p in (POLY_PY, POLY_SERVER, POLY_CONFIG)):
        raise RuntimeError("Faltan archivos de PolyStrata o su configuración local.")
    logs = DATA / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log = (logs / f"poly-switch-{stamp}.log").open("ab")
    proc = subprocess.Popen([str(POLY_PY), str(POLY_SERVER), "--engine", "strata", "--config", str(POLY_CONFIG), "--port", str(POLY_PORT)],
                            cwd=str(POLY_SERVER.parent), env=os.environ.copy(), stdout=log, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    manifest.update({"engine_pid": proc.pid, "engine_port": POLY_PORT})
    _save_manifest(manifest)
    try:
        _wait_up("chat", proc, 300)
    except Exception:
        _stop_owned(proc.pid, APP, "terminal\\serve\\server.py")
        manifest["engine_pid"] = None
        _save_manifest(manifest)
        raise
    return proc.pid


def _launch_image(manifest):
    if _healthy("image"):
        pid = manifest.get("image_pid")
        if pid:
            return int(pid)
        raise ValueError("El puerto del generador está ocupado por un proceso que no consta en el registro de Studio.")
    _limits()
    if not all(p.exists() for p in (IMAGE_PY, COMFY / "main.py", IMAGE_CONFIG)):
        raise RuntimeError("ComfyUI o su configuración local no están instalados por completo.")
    logs = DATA / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    IMAGE_DATA.mkdir(parents=True, exist_ok=True)
    for folder in (IMAGE_DATA / "output", IMAGE_DATA / "input", IMAGE_DATA / "temp", IMAGE_DATA / "user"):
        folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log = (logs / f"imagegen-{stamp}.log").open("ab")
    env = os.environ.copy()
    env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HOME": str(IMAGE_DATA / "hf-cache"),
                "HUGGINGFACE_HUB_CACHE": str(IMAGE_DATA / "hf-cache"), "PIP_DISABLE_PIP_VERSION_CHECK": "1"})
    args = [str(IMAGE_PY), "-s", str(COMFY / "main.py"), "--windows-standalone-build", "--listen", "127.0.0.1", "--port", str(IMAGE_PORT),
            "--disable-auto-launch",
            "--extra-model-paths-config", str(IMAGE_CONFIG), "--output-directory", str(IMAGE_DATA / "output"),
            "--input-directory", str(IMAGE_DATA / "input"), "--temp-directory", str(IMAGE_DATA / "temp"),
            "--user-directory", str(IMAGE_DATA / "user"), "--fast-disk", "--reserve-vram", "2.5"]
    proc = subprocess.Popen(args, cwd=str(COMFY), env=env, stdout=log, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    manifest.update({"image_pid": proc.pid, "image_port": IMAGE_PORT, "engine_pid": None})
    _save_manifest(manifest)
    try:
        _wait_up("image", proc, 120)
    except Exception:
        _stop_owned(proc.pid, IMAGE_ROOT, "main.py")
        manifest["image_pid"] = None
        _save_manifest(manifest)
        raise
    return proc.pid


def _check_queue_idle():
    queue = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 3)
    if queue.get("queue_running") or queue.get("queue_pending"):
        raise ValueError("Hay una generación en curso o en cola. Termínala en ComfyUI antes de volver a cargar Poly.")


def _monitor(pid):
    violations = 0
    health_failures = 0
    while True:
        time.sleep(2)
        state = _load_state()
        if state.get("mode") != "image" or int(state.get("image_pid") or 0) != int(pid):
            return
        health_failures = 0 if _healthy("image") else health_failures + 1
        try:
            ram = _ram_free_gib()
            vram, temp = _gpu()
            reasons = []
            if ram < MIN_RAM_GIB: reasons.append(f"RAM libre {ram:.1f} GiB < {MIN_RAM_GIB:.0f} GiB")
            if vram < MIN_VRAM_MIB: reasons.append(f"VRAM libre {vram} MiB < {MIN_VRAM_MIB} MiB")
            if temp >= MAX_TEMP_C: reasons.append(f"GPU {temp:.0f} °C >= {MAX_TEMP_C} °C")
        except Exception as exc:
            reasons = [f"No se pudieron leer límites del equipo: {type(exc).__name__}"]
        violations = violations + 1 if reasons else 0
        if violations >= 2:
            try: _post_json(f"http://127.0.0.1:{IMAGE_PORT}/interrupt", {})
            except Exception: pass
            time.sleep(1)
            try: _stop_owned(pid, IMAGE_ROOT, "main.py")
            except Exception: pass
            with _LOCK:
                manifest = _load_manifest(); manifest["image_pid"] = None; _save_manifest(manifest)
                _write_state("safe_stopped", reason="; ".join(reasons), ram_free_gib=round(ram, 2), vram_free_mib=vram, gpu_temp_c=temp)
            return
        if health_failures >= 3:
            try: _stop_owned(pid, IMAGE_ROOT, "main.py")
            except Exception: pass
            with _LOCK:
                manifest = _load_manifest(); manifest["image_pid"] = None; _save_manifest(manifest)
                _write_state("image_stopped", reason="ComfyUI no respondió en tres comprobaciones consecutivas.")
            return


def _start_monitor(pid):
    global _WATCHER
    if _WATCHER and _WATCHER.is_alive():
        return
    _WATCHER = threading.Thread(target=_monitor, args=(pid,), name="ugia-image-safety", daemon=True)
    _WATCHER.start()


def generate_image(prompt, negative_prompt="", orientation="square", megapixels="0.59", lora="moss-photo", client_id=None):
    """Queue one local MOSS image using the saved ComfyUI API graph."""
    state = _load_state()
    if state.get("mode") != "image" or not _healthy("image"):
        raise ValueError("El generador local no está activo.")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 8000:
        raise ValueError("Escribe un prompt positivo de hasta 8.000 caracteres.")
    if not isinstance(negative_prompt, str) or len(negative_prompt) > 4000:
        raise ValueError("El prompt negativo supera los 4.000 caracteres.")
    sizes = {"0.59": 0.59, "0.8": 0.8, "1.0": 1.0, "4k": 8.2944}
    if str(megapixels) not in sizes:
        raise ValueError("La resolución seleccionada no es válida.")
    if str(megapixels) == "4k":
        if orientation != "landscape":
            raise ValueError("El preset 4K UHD requiere orientación horizontal.")
        aspect = "16:9 (Widescreen)"
    else:
        aspect = {
            "square": "1:1 (Square)",
            "portrait": "3:4 (Portrait Standard)",
            "landscape": "4:3 (Standard)",
        }.get(orientation)
        if aspect is None:
            raise ValueError("La orientación seleccionada no es válida.")
    lora_options = {"none", "moss-photo", "moss-realism", "moss-realism-nsfw"}
    if lora not in lora_options:
        raise ValueError("El LoRA seleccionado no es compatible con MOSS-Image.")
    if client_id is not None and (not isinstance(client_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", client_id)):
        raise ValueError("Identificador de seguimiento no válido.")
    metrics = _limits()
    if not API_TEMPLATE.is_file():
        raise RuntimeError("Falta la plantilla local de MOSS para el generador simplificado.")
    queue = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 3)
    if queue.get("queue_running") or queue.get("queue_pending"):
        raise ValueError("Ya hay una generación en curso.")
    graph = json.loads(API_TEMPLATE.read_text(encoding="utf-8"))
    filename_prefix = "ugia_pic_" + datetime.now().astimezone().strftime("%Y%m%d_%H%M")
    graph["9"]["inputs"]["filename_prefix"] = filename_prefix
    graph["19"]["inputs"].update({"aspect_ratio": aspect, "megapixels": sizes[str(megapixels)]})
    graph["18:17"]["inputs"]["value"] = prompt.strip()
    graph["18:5"]["inputs"]["text"] = negative_prompt.strip()
    graph["18:7"]["inputs"]["seed"] = secrets.randbelow(2**53)
    original_lora = "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors"
    realism_lora = "moss-image-realism-v2.safetensors"
    if lora == "moss-realism":
        graph["18:34"]["inputs"].update({"lora_name": realism_lora, "strength_model": 0.7})
    else:
        graph["18:34"]["inputs"].update({"lora_name": original_lora, "strength_model": 0.6})
    graph["18:35"]["inputs"].update({"lora_name": realism_lora, "strength_model": 0.7, "model": ["18:34", 0]})
    graph["18:15"]["inputs"]["model"] = ["18:35" if lora == "moss-realism-nsfw" else "18:34", 0]
    switch = graph["18:32"]["inputs"]
    switch.update({"switch": lora != "none", "on_true": ["18:15", 0], "on_false": ["18:1", 0]})
    payload = {"prompt": graph}
    if client_id:
        payload["client_id"] = client_id
    result = _post_json(f"http://127.0.0.1:{IMAGE_PORT}/prompt", payload, timeout=8)
    prompt_id = result.get("prompt_id")
    if not isinstance(prompt_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", prompt_id):
        raise RuntimeError("ComfyUI no confirmó la tarea de generación local.")
    names = _load_output_name_map()
    names[prompt_id] = {"prefix": filename_prefix, "filename": None}
    _save_output_name_map(names)
    progress_plan = []
    # ComfyUI's queue entry contains the output nodes it actually planned to
    # execute after validating the API graph. This accounts for lazy switch
    # branches and the selected LoRA rather than guessing fixed phases.
    plan_deadline = time.monotonic() + 2.0
    while time.monotonic() < plan_deadline:
        try:
            queued = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 0.5)
            item = next((entry for group in ("queue_running", "queue_pending")
                         for entry in queued.get(group, [])
                         if isinstance(entry, (list, tuple)) and len(entry) > 4 and str(entry[1]) == prompt_id), None)
            if item:
                roots = item[4] if isinstance(item[4], (list, tuple, set)) else []
                visited = set()
                ordered = []

                def visit(node_id):
                    node_id = str(node_id)
                    if node_id in visited or node_id not in graph:
                        return
                    visited.add(node_id)
                    node = graph[node_id]
                    inputs = node.get("inputs", {})
                    links = inputs.items()
                    if node.get("class_type") == "ComfySwitchNode":
                        branch = "on_true" if inputs.get("switch") else "on_false"
                        links = [(branch, inputs.get(branch))]
                    for _, value in links:
                        if isinstance(value, (list, tuple)) and len(value) == 2 and str(value[0]) in graph:
                            visit(value[0])
                    ordered.append({"id": node_id,
                                    "title": str((node.get("_meta") or {}).get("title") or node.get("class_type") or node_id),
                                    "class_type": str(node.get("class_type") or "")})

                for root_id in roots:
                    visit(root_id)
                progress_plan = ordered
                break
        except Exception:
            pass
        time.sleep(0.1)
    return {"prompt_id": prompt_id, "state": "queued", "metrics": metrics, "progress_plan": progress_plan}


def image_job(prompt_id):
    if not isinstance(prompt_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", prompt_id):
        raise ValueError("Identificador de tarea no válido.")
    history = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/history/{prompt_id}", 3)
    record = history.get(prompt_id)
    if record:
        for output in (record.get("outputs") or {}).values():
            images = output.get("images", []) if isinstance(output, dict) else []
            for item in images:
                filename = item.get("filename")
                if filename:
                    names = _load_output_name_map()
                    job_name = names.get(prompt_id) if isinstance(names.get(prompt_id), dict) else None
                    if job_name and job_name.get("filename"):
                        target = image_file(job_name["filename"])
                    else:
                        source = image_file(filename)
                        prefix = job_name.get("prefix") if job_name else None
                        if isinstance(prefix, str) and re.fullmatch(r"ugia_pic_\d{8}_\d{4}", prefix):
                            stem = prefix
                            target = IMAGE_DATA / "output" / f"{stem}.png"
                            suffix = 2
                            while target.exists():
                                target = IMAGE_DATA / "output" / f"{stem}_{suffix:02d}.png"
                                suffix += 1
                            source.replace(target)
                            names[prompt_id] = {"prefix": prefix, "filename": target.name}
                            _save_output_name_map(names)
                        else:
                            target = source
                    path = target
                    width, height = image_dimensions(path)
                    _cleanup_edit_input((job_name or {}).get("input_filename"))
                    _cleanup_edit_input((job_name or {}).get("mask_filename"))
                    return {"state": "complete", "filename": path.name, "width": width, "height": height}
        status = record.get("status") or {}
        if status.get("status_str") == "error":
            names = _load_output_name_map()
            failed_job = names.get(prompt_id) or {}
            _cleanup_edit_input(failed_job.get("input_filename"))
            _cleanup_edit_input(failed_job.get("mask_filename"))
            return {"state": "error", "reason": "ComfyUI informó un error durante la generación."}
    queue = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 3)
    running = {str(item[1]) for item in queue.get("queue_running", []) if isinstance(item, (list, tuple)) and len(item) > 1}
    pending = {str(item[1]) for item in queue.get("queue_pending", []) if isinstance(item, (list, tuple)) and len(item) > 1}
    if prompt_id in running:
        return {"state": "running"}
    if prompt_id in pending:
        return {"state": "queued"}
    return {"state": "unknown"}


def _load_output_name_map():
    try:
        value = json.loads(OUTPUT_NAME_MAP.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_output_name_map(value):
    IMAGE_DATA.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT_NAME_MAP.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, OUTPUT_NAME_MAP)


def image_file(filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,200}\.png", filename, re.IGNORECASE):
        raise ValueError("Nombre de imagen no válido.")
    root = (IMAGE_DATA / "output").resolve()
    path = (root / filename).resolve()
    if path.parent != root or not path.is_file():
        raise FileNotFoundError("No se encontró el PNG generado.")
    return path


def image_dimensions(path):
    with Path(path).open("rb") as image:
        header = image.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError("El archivo de salida no es un PNG válido.")
    return struct.unpack(">II", header[16:24])


def latest_image():
    files = sorted((IMAGE_DATA / "output").glob("*.png"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in files:
        try:
            width, height = image_dimensions(path)
            return {"filename": path.name, "width": width, "height": height, "size_bytes": path.stat().st_size}
        except (OSError, ValueError):
            continue
    return None


def _stop_image(manifest):
    pid = manifest.get("image_pid")
    if not pid and _healthy("image"):
        raise ValueError("No detuve un generador que no consta en el registro de Studio.")
    if pid:
        executable, _ = _process_info(pid)
        if executable:
            # Never terminate ComfyUI while a job is queued or while its queue
            # endpoint is unavailable; the user may be waiting for the result.
            _check_queue_idle()
        _stop_owned(pid, IMAGE_ROOT, "main.py")
    _wait_down("image", 30)
    manifest["image_pid"] = None
    _save_manifest(manifest)


def _stop_chat(manifest):
    pid = manifest.get("engine_pid")
    if not pid and _healthy("chat"):
        raise ValueError("No detuve PolyStrata porque su proceso no consta en el registro de Studio.")
    if pid:
        _stop_owned(pid, APP, "terminal\\serve\\server.py")
    _wait_down("chat", 30)
    manifest["engine_pid"] = None
    _save_manifest(manifest)



def photo_edit_available():
    """The local Qwen Image 2.1 editing graph reuses the already installed weights."""
    files = (
        IMAGE_MODELS / "qwen21" / "diffusion_models" / "qwen_image_2.1_int8_convrot.safetensors",
        IMAGE_MODELS / "qwen21" / "text_encoders" / "qwen3vl_8b_int8_convrot.safetensors",
        IMAGE_MODELS / "qwen21" / "vae" / "qwen_image_2.1_vae_bf16.safetensors",
    )
    return image_generation_available() and all(path.is_file() for path in files)


def video_generation_status():
    """Report installed local video assets separately from Studio integration readiness."""
    framepack = VIDEO_ROOT / "FramePack"
    model_paths = [VIDEO_ROOT / "models" / "FramePackI2V_HY" / f"diffusion_pytorch_model-{i:05d}-of-00003.safetensors" for i in range(1, 4)]
    model_paths += [
        VIDEO_ROOT / "models" / "HunyuanVideo-encoders" / "text_encoder" / f"model-{i:05d}-of-00004.safetensors" for i in range(1, 5)
    ]
    model_paths += [
        VIDEO_ROOT / "models" / "HunyuanVideo-encoders" / "text_encoder_2" / "model.safetensors",
        VIDEO_ROOT / "models" / "HunyuanVideo-encoders" / "vae" / "diffusion_pytorch_model.safetensors",
        VIDEO_ROOT / "models" / "flux_redux_bfl" / "image_encoder" / "model.safetensors",
    ]
    weights_present = all(path.is_file() for path in model_paths)
    manifest_path = VIDEO_ROOT / "model-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        weights_verified = bool(manifest.get("artifacts")) and all(item.get("matches_hub") for item in manifest["artifacts"])
    except (OSError, ValueError, TypeError):
        weights_verified = False
    piper = VIDEO_ROOT / "venv" / "Scripts" / "piper.exe"
    voice_names = {
        "es-ES": "es_ES-sharvard-medium.onnx",
        "en-US": "en_US-lessac-medium.onnx",
        "fr-FR": "fr_FR-siwis-medium.onnx",
        "de-DE": "de_DE-thorsten-medium.onnx",
    }
    voice_root = VIDEO_ROOT / "voice"
    voices = {locale: any(voice_root.rglob(name)) for locale, name in voice_names.items()}
    installed = (framepack / "demo_gradio.py").is_file() and weights_present
    return {
        "available": False,
        "installed": installed,
        "integration_ready": False,
        "engine": "FramePack",
        "mode": "Imagen a vídeo. El flujo de Studio aún no está conectado al motor.",
        "model_present": weights_present,
        "weights_verified": weights_verified,
        "minimum_vram_gib": 6,
        "maximum_segment_seconds": 120,
        "voice_engine": "Piper local" if piper.is_file() else None,
        "voice_available": piper.is_file() and any(voices.values()),
        "voices": voices,
        "audio": "Síntesis local Piper; falta integrar la mezcla con el vídeo en Studio.",
    }


def _edit_input_path(filename):
    if not isinstance(filename, str) or not re.fullmatch(r"ugia_edit_(?:input_[0-9a-f]{32}\.(?:png|jpg|webp)|mask_[0-9a-f]{32}\.png)", filename):
        raise ValueError("Nombre de imagen temporal no válido.")
    root = (IMAGE_DATA / "input").resolve()
    path = (root / filename).resolve()
    if path.parent != root:
        raise ValueError("Ruta de imagen temporal no válida.")
    return path


def _cleanup_edit_input(filename):
    if not filename:
        return
    try:
        _edit_input_path(filename).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def _plan_for_prompt(prompt_id, graph):
    plan_deadline = time.monotonic() + 2.0
    while time.monotonic() < plan_deadline:
        try:
            queued = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 0.5)
            item = next((entry for group in ("queue_running", "queue_pending")
                         for entry in queued.get(group, [])
                         if isinstance(entry, (list, tuple)) and len(entry) > 4 and str(entry[1]) == prompt_id), None)
            if item:
                roots = item[4] if isinstance(item[4], (list, tuple, set)) else []
                visited = set()
                ordered = []

                def visit(node_id):
                    node_id = str(node_id)
                    if node_id in visited or node_id not in graph:
                        return
                    visited.add(node_id)
                    node = graph[node_id]
                    inputs = node.get("inputs", {})
                    links = inputs.items()
                    if node.get("class_type") == "ComfySwitchNode":
                        branch = "on_true" if inputs.get("switch") else "on_false"
                        links = [(branch, inputs.get(branch))]
                    for _, value in links:
                        if isinstance(value, (list, tuple)) and len(value) == 2 and str(value[0]) in graph:
                            visit(value[0])
                    ordered.append({"id": node_id,
                                    "title": str((node.get("_meta") or {}).get("title") or node.get("class_type") or node_id),
                                    "class_type": str(node.get("class_type") or "")})

                for root_id in roots:
                    visit(root_id)
                return ordered
        except Exception:
            pass
        time.sleep(0.1)
    return []


def edit_image(prompt, image_base64, content_type="image/png", lora="none", client_id=None, scope="global", mask_base64=None):
    """Queue a local Qwen Image 2.1 edit; local edits are composited through a protected mask."""
    state = _load_state()
    if state.get("mode") != "image" or not _healthy("image"):
        raise ValueError("El motor local de imágenes no está activo.")
    if not photo_edit_available():
        raise RuntimeError("Faltan archivos del modelo Qwen Image 2.1 para editar fotos.")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 8000:
        raise ValueError("Escribe una instrucción de edición de hasta 8.000 caracteres.")
    if not isinstance(image_base64, str) or len(image_base64) > 16_777_216:
        raise ValueError("La foto supera el límite local de 12 MiB.")
    if lora not in {"none", "qwen21-nsfw"}:
        raise ValueError("Ese LoRA no es compatible con el editor Qwen Image 2.1.")
    if scope not in {"global", "local"}:
        raise ValueError("El alcance debe ser global o local.")
    if client_id is not None and not re.fullmatch(r"[0-9a-fA-F-]{36}", str(client_id)):
        raise ValueError("Identificador de seguimiento no válido.")
    metrics = _limits()
    try:
        raw = base64.b64decode(image_base64, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("No se pudo leer la imagen cargada.") from exc
    if not raw or len(raw) > 12 * 1024 * 1024:
        raise ValueError("La foto debe ocupar como máximo 12 MiB.")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif raw.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        ext = "webp"
    else:
        raise ValueError("Formato admitido: PNG, JPEG o WebP.")
    expected_type = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}[ext]
    if content_type not in (expected_type, "application/octet-stream"):
        raise ValueError("El formato declarado no coincide con la imagen.")
    mask_raw = None
    mask_name = None
    if scope == "local":
        if not isinstance(mask_base64, str) or len(mask_base64) > 16_777_216:
            raise ValueError("Marca la zona que quieres editar antes de continuar.")
        try:
            mask_raw = base64.b64decode(mask_base64, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise ValueError("No se pudo leer la máscara de edición.") from exc
        if len(mask_raw) < 33 or len(mask_raw) > 12 * 1024 * 1024 or not mask_raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("La máscara local debe ser un PNG válido de hasta 12 MiB.")
        mask_width, mask_height = struct.unpack(">II", mask_raw[16:24])
        if not mask_width or not mask_height or mask_width > 8192 or mask_height > 8192 or mask_width * mask_height > 32_000_000:
            raise ValueError("El tamaño de la máscara no es válido.")
        if mask_width * mask_height < 1:
            raise ValueError("La máscara está vacía.")
    if image_queue_status()["active"]:
        raise ValueError("Ya hay una tarea de imagen en curso.")
    IMAGE_DATA.joinpath("input").mkdir(parents=True, exist_ok=True)
    upload_name = "ugia_edit_input_" + uuid.uuid4().hex + "." + ext
    upload_path = _edit_input_path(upload_name)
    upload_path.write_bytes(raw)
    if mask_raw is not None:
        mask_name = "ugia_edit_mask_" + uuid.uuid4().hex + ".png"
        _edit_input_path(mask_name).write_bytes(mask_raw)
    filename_prefix = "ugia_pic_" + datetime.now().astimezone().strftime("%Y%m%d_%H%M")
    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "4": {"class_type": "LoadImage", "inputs": {"image": upload_name}},
        "5": {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": ["2", 0], "prompt": prompt.strip(), "negative_prompt": "", "resolution": 1024, "images": {"image_1": ["4", 0]}, "vae": ["3", 0]}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": secrets.randbelow(2**53), "steps": 20, "cfg": 4.0, "sampler_name": "euler", "scheduler": "simple", "positive": ["5", 0], "negative": ["5", 1], "latent_image": ["5", 2], "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
    }
    output_node = ["8", 0]
    if scope == "local":
        graph["12"] = {"class_type": "LoadImageMask", "inputs": {"image": mask_name, "channel": "red"}}
        graph["7"]["inputs"]["latent_image"] = ["13", 0]
        graph["7"]["inputs"]["denoise"] = 1.0
        graph["13"] = {"class_type": "VAEEncodeForInpaint", "inputs": {"pixels": ["4", 0], "vae": ["3", 0], "mask": ["12", 0], "grow_mask_by": 24}}
        graph["16"] = {"class_type": "GrowMask", "inputs": {"mask": ["12", 0], "expand": 24, "tapered_corners": True}}
        graph["15"] = {"class_type": "ImageBlur", "inputs": {"image": ["16", 0], "blur_radius": 31, "sigma": 10.0}}
        graph["17"] = {"class_type": "ImageBlur", "inputs": {"image": ["15", 0], "blur_radius": 31, "sigma": 10.0}}
        graph["18"] = {"class_type": "ImageBlur", "inputs": {"image": ["17", 0], "blur_radius": 31, "sigma": 10.0}}
        graph["14"] = {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["4", 0], "source": ["8", 0], "x": 0, "y": 0, "resize_source": True, "mask": ["18", 0]}}
        output_node = ["14", 0]
    graph["11"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": output_node}}
    if lora == "qwen21-nsfw":
        graph["6"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "nsfw_qwen_21.safetensors", "strength_model": 0.65}}
        graph["7"]["inputs"]["model"] = ["6", 0]
    payload = {"prompt": graph}
    if client_id:
        payload["client_id"] = client_id
    try:
        result = _post_json(f"http://127.0.0.1:{IMAGE_PORT}/prompt", payload, timeout=8)
        prompt_id = result.get("prompt_id")
        if not isinstance(prompt_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", prompt_id):
            raise RuntimeError("ComfyUI no confirmó la tarea de edición local.")
        names = _load_output_name_map()
        names[prompt_id] = {"prefix": filename_prefix, "filename": None, "input_filename": upload_name, "mask_filename": mask_name, "scope": scope}
        _save_output_name_map(names)
        return {"prompt_id": prompt_id, "state": "queued", "metrics": metrics, "progress_plan": _plan_for_prompt(prompt_id, graph)}
    except Exception:
        _cleanup_edit_input(upload_name)
        _cleanup_edit_input(mask_name)
        raise

def image_generation_available():
    return all(path.is_file() for path in (IMAGE_PY, COMFY / "main.py", IMAGE_CONFIG, API_TEMPLATE))


def image_queue_status():
    queue = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 3)
    return {"running": len(queue.get("queue_running", [])), "pending": len(queue.get("queue_pending", [])),
            "active": bool(queue.get("queue_running") or queue.get("queue_pending"))}


def force_close():
    """Cancel local image work only after an explicit UI confirmation, then release engines."""
    with _LOCK:
        manifest = _load_manifest()
        image_pid = manifest.get("image_pid")
        if image_pid or _healthy("image"):
            if not image_pid:
                raise ValueError("ComfyUI no consta como proceso de Studio; no lo interrumpí.")
            executable, _ = _process_info(image_pid)
            root_norm = os.path.normcase(os.path.abspath(IMAGE_ROOT)) + os.sep
            if not executable or not os.path.normcase(os.path.abspath(executable)).startswith(root_norm):
                raise ValueError("El proceso de imagen no coincide con el registro local; no lo interrumpí.")
            queue = _read_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", 3)
            running = queue.get("queue_running", [])
            pending_ids = [str(item[1]) for item in queue.get("queue_pending", []) if isinstance(item, (list, tuple)) and len(item) > 1]
            if running:
                _post_json(f"http://127.0.0.1:{IMAGE_PORT}/interrupt", {}, timeout=5)
            if pending_ids:
                _post_json(f"http://127.0.0.1:{IMAGE_PORT}/queue", {"delete": pending_ids}, timeout=5)
            deadline = time.time() + 120
            while time.time() < deadline:
                if not image_queue_status()["active"]:
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("ComfyUI no acabó la interrupción; Studio sigue abierto para proteger el proceso.")
            _stop_image(manifest)
        if manifest.get("engine_pid") or _healthy("chat"):
            _stop_chat(manifest)
        return _write_state("home", image_pid=None, engine_pid=None, memory_released=True)



def _release_image_models():
    """Request ComfyUI to unload weights and clear its cache after the queue is idle."""
    _check_queue_idle()
    _post_json(f"http://127.0.0.1:{IMAGE_PORT}/free", {"unload_models": True, "free_memory": True}, timeout=5)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            _read_json(f"http://127.0.0.1:{IMAGE_PORT}/system_stats", 2)
        except (OSError, ValueError, TimeoutError, urllib.error.URLError):
            raise RuntimeError("ComfyUI dejó de responder mientras liberaba el modelo.")
        time.sleep(0.25)


def switch_mode(mode):
    """Load exactly the selected local engine, or release both in Home mode."""
    with _LOCK:
        if mode == "status":
            state = _load_state()
            metrics = {}
            try: metrics = _limits()
            except Exception: pass
            state.update(metrics)
            return state
        if mode not in ("image", "chat", "home"):
            raise ValueError("Modo de motor no reconocido.")
        manifest = _load_manifest()
        current = _load_state().get("mode", "home")
        if mode == "home":
            if manifest.get("image_pid") or _healthy("image"):
                _stop_image(manifest)
            if manifest.get("engine_pid") or _healthy("chat"):
                _stop_chat(manifest)
            return _write_state("home", image_pid=None, engine_pid=None, memory_released=True)
        if mode == "image":
            if _healthy("image"):
                pid = manifest.get("image_pid")
                if not pid: raise ValueError("El puerto de ComfyUI está ocupado por un proceso no registrado.")
                if current == "image":
                    _release_image_models()
                _start_monitor(pid)
                return _write_state("image", image_pid=pid, url=f"http://127.0.0.1:{IMAGE_PORT}", models_released=(current == "image"))
            if _healthy("chat"):
                pid = manifest.get("engine_pid")
                if not pid: raise ValueError("Poly responde, pero Studio no tiene su PID para cerrarlo con seguridad.")
                _stop_owned(pid, APP, "terminal\\serve\\server.py")
                _wait_down("chat", 30)
                manifest["engine_pid"] = None
                _save_manifest(manifest)
            elif manifest.get("engine_pid"):
                _stop_owned(manifest["engine_pid"], APP, "terminal\\serve\\server.py")
                manifest["engine_pid"] = None
                _save_manifest(manifest)
            try:
                pid = _launch_image(manifest)
            except Exception:
                try:
                    if not _healthy("chat"):
                        poly_pid = _launch_poly(manifest)
                        _write_state("chat", engine_pid=poly_pid, recovered_after_image_error=True)
                except Exception:
                    pass
                raise
            _start_monitor(pid)
            return _write_state("image", image_pid=pid, url=f"http://127.0.0.1:{IMAGE_PORT}", **_limits())
        if current == "image" or _healthy("image"):
            _stop_image(manifest)
        # Magnitude owns the chat inference process when it is available.
        # Do not start the legacy Poly/llama runtime in that case: the UI
        # would report a misleading HTTP 409 even though Chat is usable.
        if provider_router is not None and os.environ.get("UGIA_MAGNITUDE_AUTO", "1").lower() not in ("0", "false", "no"):
            return _write_state("chat", engine_pid=None,
                                provider="magnitude", model=provider_router.MAGNITUDE_MODEL,
                                memory_released=False)
        if not _healthy("chat"):
            pid = _launch_poly(manifest)
        else:
            pid = manifest.get("engine_pid")
            if not pid: raise ValueError("El puerto de Poly está ocupado por un proceso no registrado.")
        return _write_state("chat", engine_pid=pid, **_limits())

