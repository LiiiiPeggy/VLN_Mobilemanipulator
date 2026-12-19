################################
# Local Ollama adapter for MSGNav LLM calls (qwen3:8b).
# Bridge-network containers reach host Ollama via the compose gateway.
################################
import json
import os
import re
import urllib.error
import urllib.request


def local_ollama_enabled() -> bool:
    flag = os.getenv("USE_LOCAL_OLLAMA", "").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    endpoint = os.getenv("GPT_END_POINT") or os.getenv("OPENAI_BASE_URL") or ""
    return "11434" in endpoint


def strip_images_enabled() -> bool:
    # qwen3:8b is text-only; drop image payloads unless explicitly disabled.
    if not local_ollama_enabled():
        return False
    value = os.getenv("OLLAMA_STRIP_IMAGES", "1").strip().lower()
    return value not in ("0", "false", "no")


def clean_llm_text(text):
    if not isinstance(text, str):
        return text
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    cleaned = re.sub(r"</?think>", "", cleaned, flags=re.I)
    return cleaned.strip()


def chat_extra_kwargs() -> dict:
    if not local_ollama_enabled():
        return {}
    # Disable Qwen3 thinking so parsers still see a short action line.
    return {"extra_body": {"think": False}}


def retry_sleep_seconds() -> float:
    return 2.0 if local_ollama_enabled() else 60.0


def ollama_native_host() -> str:
    host = (os.getenv("OLLAMA_HOST") or "").strip()
    if host:
        if not host.startswith("http"):
            host = "http://" + host
        return host.rstrip("/")
    endpoint = os.getenv("GPT_END_POINT") or os.getenv("OPENAI_BASE_URL") or ""
    return endpoint.replace("/v1", "").rstrip("/")


def call_ollama_chat(sys_prompt, contents, temperature=0.7, num_predict=1024):
    """Call native /api/chat so Qwen3 thinking can be disabled."""
    user_text = "\n".join(c[0] for c in contents)
    payload = {
        "model": os.getenv("GPT_MODEL", "qwen3:8b"),
        "think": False,
        "stream": False,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_text},
        ],
        "options": {
            "temperature": temperature,
            "num_predict": num_predict,
        },
    }
    req = urllib.request.Request(
        ollama_native_host() + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    message = (data.get("message") or {}).get("content") or ""
    return clean_llm_text(message)
################################
