import json
import urllib.error
import os
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")


def is_running(url=OLLAMA_URL):
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def installed_models(url=OLLAMA_URL):
    with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
        return [m["name"] for m in json.loads(r.read())["models"]]

NUM_CTX = 4096

KEEP_ALIVE = "30m"

MAX_ANSWER_TOKENS = 1500

SEED = 7

def ask(prompt, model=DEFAULT_MODEL, temperature=0.2, url=OLLAMA_URL, timeout=900, num_ctx=NUM_CTX):
    
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "keep_alive": KEEP_ALIVE,
        "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": MAX_ANSWER_TOKENS},
    }
    req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["message"]["content"]


if __name__ == "__main__":
    if not is_running():
        print("Ollama is not running. Start the Ollama app (or run 'ollama serve') and try again.")
    else:
        print("models:", installed_models())
        print(ask("Reply with one word: ready"))