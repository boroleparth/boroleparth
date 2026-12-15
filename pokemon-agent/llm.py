"""The ONLY file that knows about Ollama. To switch models or providers,
change this file and keep the signature of ask_model() the same.

Run `python llm.py` on its own to check that Ollama answers with valid JSON.
"""

import base64
import io
import json
import urllib.error
import urllib.request

OLLAMA_URL = "http://localhost:11434/api/chat"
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


if __name__ == "__main__":
    import sys

    model = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    test_schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}, "number": {"type": "integer"}},
        "required": ["answer", "number"],
    }
    print(f"Asking {model} ...")
    print(ask_model("Reply with answer='hello' and number=42.", test_schema, model=model))
