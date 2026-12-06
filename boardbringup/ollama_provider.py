"""Local inference with Ollama's structured-output API; the caller selects the installed model."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .core import BoardError, validate_proposal
from .model import SCHEMA, make_prompt


def ask_ollama(facts: dict, model: str) -> tuple[dict, dict]:
    base = os.environ.get("BOARDBRINGUP_OLLAMA","http://127.0.0.1:11434").rstrip("/")
    url = urlsplit(base)
    if url.scheme != "http" or url.hostname not in ("127.0.0.1","localhost","::1") or url.path or url.username:
        raise BoardError("BOARDBRINGUP_OLLAMA expects a local HTTP Ollama service")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, body=None):
        payload = None if body is None else json.dumps(body,ensure_ascii=False).encode("utf8")
        req = urllib.request.Request(base+path,data=payload,headers={"Content-Type":"application/json"})
        try:
            with client.open(req,timeout=180) as result:
                return json.load(result)
        except (OSError, ValueError) as exc:
            raise BoardError(f"Local Ollama call {path} failed: {exc}") from exc

    tags = request("/api/tags").get("models",[])
    item = next((row for row in tags if row["name"]==model),None)
    if item is None:
        raise BoardError(f"Ollama model {model} not found. Pull the exact tag before running.")
    version = request("/api/version")["version"]
    prompt = make_prompt(facts)
    response = request("/api/chat",{"model":model,"messages":[{"role":"user","content":prompt}],
                       "format":json.loads(SCHEMA.read_text(encoding="utf8")),"stream":False,"think":False,
                       "options":{"temperature":0,"seed":42,"num_ctx":4096,"num_predict":850}})
    if not response.get("done") or response.get("model") != model:
        raise BoardError("Local provider returned an incomplete or different model response")
    proposal = json.loads(response["message"]["content"])
    decision = validate_proposal(proposal,facts)
    return decision, {"runtime":"Ollama","host":"Ollama "+version,"model_requested":model,
                      "model_returned":response["model"],"model_digest":item["digest"],
                      "family":item.get("details",{}).get("family"),"transport":"local /api/chat",
                      "prompt":prompt,"response":proposal,"validation":"accepted",
                      "sheet_sha256":facts["source"]["sheet_sha256"]}
