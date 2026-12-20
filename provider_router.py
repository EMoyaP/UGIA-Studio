"""Automatic local inference routing between Magnitude and llama.cpp.

Magnitude is used only for OpenAI-compatible chat completions. Runtime
management endpoints (slots, tokenizer, template) remain on llama.cpp.
"""
import json, os, urllib.error, urllib.request

MAGNITUDE_URL = os.environ.get("UGIA_MAGNITUDE_URL", "http://127.0.0.1:10100/inference/v1")
MAGNITUDE_MODEL = os.environ.get(
    "UGIA_MAGNITUDE_MODEL",
    "local:qwen4-35b-a3b-uncensored-q4_k_m:37747677c5f3",
)

def _call(url, payload, timeout, api_key=""):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
    if api_key:
        req.add_header("Authorization", "Bearer " + api_key)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as response:
        return json.load(response)

def _magnitude_payload(payload):
    # Strip llama.cpp-only controls while preserving the OpenAI chat contract.
    allowed = {"model", "messages", "stream", "temperature", "top_p", "max_tokens", "response_format", "stop"}
    result = {k:v for k,v in payload.items() if k in allowed}
    result["model"] = MAGNITUDE_MODEL
    result.setdefault("stream", False)
    return result

def try_magnitude(path, payload, timeout, api_key=""):
    if os.environ.get("UGIA_MAGNITUDE_AUTO", "1").lower() in ("0", "false", "no"):
        return None
    if path != "/v1/chat/completions" or not isinstance(payload, dict):
        return None
    return _call(MAGNITUDE_URL + "/chat/completions", _magnitude_payload(payload), timeout, api_key)

def status():
    try:
        req = urllib.request.Request(MAGNITUDE_URL + "/models", method="GET")
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=2) as response:
            data = json.load(response)
        return {"available": True, "provider": "magnitude", "models": data.get("data", [])}
    except Exception:
        return {"available": False, "provider": "llama.cpp", "models": []}
