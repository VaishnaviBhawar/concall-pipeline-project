"""Minimal client for any OpenAI-compatible chat API."""
import json
import logging
import re
import threading
import time

import requests

from . import config

log = logging.getLogger("llm")
_lock = threading.Lock()
_last = 0.0


def parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("model reply contained no JSON object")
    return json.loads(match.group(0))


def complete_json(system: str, user: str, tries: int = 5) -> dict:
    global _last
    if not config.LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY is not set (copy .env.example to .env)")
    error = None
    for attempt in range(tries):
        with _lock:
            time.sleep(max(0.0, config.LLM_MIN_INTERVAL - (time.time() - _last)))
            _last = time.time()
        try:
            response = requests.post(
                f"{config.LLM_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
                json={"model": config.LLM_MODEL, "temperature": 0,
                      "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": user}]},
                timeout=180,
            )
            if response.status_code in (429, 500, 502, 503, 504):
                wait = response.headers.get("retry-after", "")
                wait = float(wait) if wait.isdigit() else 15 * (attempt + 1)
                error = f"HTTP {response.status_code}"
                log.warning("LLM %s, waiting %.0fs", error, wait)
                time.sleep(wait)
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"LLM HTTP {response.status_code}: {response.text[:300]}")
            return parse_json(response.json()["choices"][0]["message"]["content"])
        except (requests.RequestException, ValueError, KeyError) as exc:
            error = exc
            log.warning("LLM call failed: %s", exc)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"LLM unavailable after {tries} tries: {error}")
