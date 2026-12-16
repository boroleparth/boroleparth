"""The ONLY file that knows about Ollama. To switch models or providers,
change this file and keep the signature of ask_model() the same.

Run `python llm.py` on its own to check that Ollama answers with valid JSON.
"""

import base64
import io
import json
import urllib.error
import urllib.request

OLLAMA_HOST = "http://localhost:11434"
OLLAMA_URL = OLLAMA_HOST + "/api/chat"
DEFAULT_MODEL = "qwen3.5:9b"

# Context window in tokens. Bigger = more VRAM. 4096 is enough for our small
# prompts plus one screenshot, and keeps the 9B model on an 8 GB card.
NUM_CTX = 4096


class ModelError(Exception):
    pass


def ask_model(prompt, schema, image=None, model=DEFAULT_MODEL, timeout=120):
    """Send a text prompt (and optional PIL image) to the model.
    Returns the reply parsed as a dict that matches `schema`.
    Raises ModelError if the model can't be reached or returns bad JSON."""
    message = {"role": "user", "content": prompt}
    if image is not None:
        message["images"] = [_image_to_base64(image)]

    body = {
        "model": model,
        "messages": [message],
        "format": schema,     # Ollama constrains the output to this JSON schema
        "stream": False,
        "think": False,       # Qwen3.5 "thinking" is slow and not needed here
        "keep_alive": "30m",  # keep the model loaded between steps
        "options": {"num_ctx": NUM_CTX, "temperature": 0.3},
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise ModelError(f"Ollama returned HTTP {e.code}: {e.read().decode(errors='replace')}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise ModelError(f"Could not reach Ollama at {OLLAMA_URL}: {e}. Is `ollama serve` running?")

    text = data.get("message", {}).get("content", "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise ModelError(f"Model reply is not valid JSON: {text[:300]!r}")


def _image_to_base64(image):
    # The Game Boy screen is only 160x144; scale it up 2x with hard edges so
    # the vision encoder sees clearer tiles.
    image = image.convert("RGB").resize((image.width * 2, image.height * 2), 0)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def check_model(model=DEFAULT_MODEL):
    """Setup check used by check_setup.py. Returns a list of (ok, message).
    Checks: Ollama is running, the model is downloaded and can see images,
    it answers with valid JSON, and it fits fully in GPU memory."""
    from PIL import Image

    results = []
    try:
        version = _get("/api/version")["version"]
        results.append((True, f"Ollama is running (version {version})"))
    except Exception as e:
        return [(False, f"Ollama is not reachable at {OLLAMA_HOST} ({e}). Start the Ollama app or run `ollama serve`.")]

    try:
        info = _post("/api/show", {"model": model})
    except urllib.error.HTTPError:
        return results + [(False, f"Model {model} is not downloaded. Run: ollama pull {model}")]
    caps = info.get("capabilities", [])
    if caps and "vision" not in caps:
        results.append((False, f"Model {model} cannot read images (capabilities: {caps})."))
    else:
        results.append((True, f"Model {model} is downloaded" + (" and supports images" if caps else "")))

    # A real call with a small image, so the vision part is loaded too and
    # the memory reading below matches what the agent will use.
    schema = {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}
    try:
        reply = ask_model("Reply with number=42.", schema, image=Image.new("RGB", (160, 144)), model=model)
        results.append((reply.get("number") == 42, f"JSON reply works: {reply}"))
    except ModelError as e:
        return results + [(False, f"Model call failed: {e}")]

    loaded = [m for m in _get("/api/ps").get("models", []) if m.get("name") == model or m.get("model") == model]
    if loaded:
        size, vram = loaded[0].get("size", 0), loaded[0].get("size_vram", 0)
        gb = lambda n: f"{n / 1024**3:.1f} GB"
        if size and vram >= size:
            results.append((True, f"Model fits fully in GPU memory ({gb(vram)} at {NUM_CTX}-token context)"))
        else:
            results.append((False, f"Only {gb(vram)} of {gb(size)} is in GPU memory; the rest runs on CPU (slow). "
                                   f"Try a smaller model, e.g. --model qwen3.5:4b"))
    return results


def _get(path):
    with urllib.request.urlopen(OLLAMA_HOST + path, timeout=10) as r:
        return json.loads(r.read())


def _post(path, body):
    req = urllib.request.Request(OLLAMA_HOST + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    import sys

    for ok, msg in check_model(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL):
        print(("OK   " if ok else "FAIL ") + msg)
