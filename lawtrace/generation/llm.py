"""One interface over several language-model providers, with streaming.

Providers
    gemini   Google Gemini (free key from aistudio.google.com)          key starts with 'AIza'
    groq     Groq, OpenAI-compatible (free tier, very fast Llama)       key starts with 'gsk_'
    openrouter OpenRouter, OpenAI-compatible (many free models)         key starts with 'sk-or-'
    openai   OpenAI or any OpenAI-compatible endpoint (LLM_BASE_URL)    key starts with 'sk-'
    ollama   a local model                                              LLM_PROVIDER=ollama
    free     free public AI services, no key or account (see free_ai.py)  the default without a key
    offline  no model: LAWTRACE composes answers from retrieved text      LLM_PROVIDER=offline

The key comes from Streamlit secrets / environment, or from the visitor's own key entered in the
app ("bring your own key"), which lives only in that browser session and is never stored or logged.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass

from ..config import get_settings
from . import free_ai

log = logging.getLogger(__name__)

GEMINI_FALLBACKS = ("gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash")
DEFAULTS = {
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter/auto"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class Engine:
    provider: str                 # gemini | groq | openrouter | openai | ollama | free | offline
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    source: str = "server"        # server | session

    @property
    def available(self) -> bool:
        return self.provider != "offline"

    @property
    def label(self) -> str:
        if not self.available:
            return "Offline engine"
        if self.provider == "free":
            return "Free AI engine"
        names = {"gemini": "Gemini", "groq": "Groq", "openrouter": "OpenRouter", "openai": "OpenAI", "ollama": "Ollama"}
        own = " · your key" if self.source == "session" else ""
        return f"{names.get(self.provider, self.provider)} · {self.model}{own}"


def detect_provider(key: str) -> str:
    key = key.strip()
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("gsk_"):
        return "groq"
    if key.startswith("sk-or-"):
        return "openrouter"
    if key.startswith("sk-"):
        return "openai"
    return "unknown"


def resolve_engine(session_key: str | None = None, allow_free: bool = True) -> Engine:
    """Pick the engine: the visitor's own key, then the server's key, then the free keyless engine."""
    s = get_settings()
    if session_key and session_key.strip():
        p = detect_provider(session_key)
        if p == "gemini":
            return Engine("gemini", s.gemini_model, session_key.strip(), source="session")
        if p in DEFAULTS:
            base, model = DEFAULTS[p]
            return Engine(p, model, session_key.strip(), base, source="session")
    if s.llm_provider == "offline":
        return Engine("offline")
    if s.llm_provider == "ollama":
        return Engine("ollama", s.ollama_model, base_url=s.ollama_url)
    if s.gemini_api_key and s.llm_provider in ("gemini", "auto", ""):
        return Engine("gemini", s.gemini_model, s.gemini_api_key)
    for p, key in (("groq", s.groq_api_key), ("openrouter", s.openrouter_api_key), ("openai", s.openai_api_key)):
        if key and s.llm_provider in (p, "auto", ""):
            base, model = DEFAULTS[p]
            return Engine(p, s.llm_model or model, key, s.llm_base_url or base)
    if allow_free and s.free_ai and s.llm_provider in ("free", "auto", ""):
        return Engine("free", "auto")
    return Engine("offline")


# Backwards-compatible helpers used by older code and tests
def available(engine: Engine | None = None) -> bool:
    return (engine or resolve_engine()).available


def provider_label(engine: Engine | None = None) -> str:
    return (engine or resolve_engine()).label


def _friendly(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if any(w in low for w in ("api key not valid", "invalid api key", "unauthorized", "401", "permission_denied", "api_key_invalid")):
        return "The AI engine rejected the API key. Check the key in Settings."
    if any(w in low for w in ("quota", "rate limit", "429", "resource_exhausted")):
        return "The AI engine's free quota or rate limit was reached. Try again in a minute."
    if any(w in low for w in ("timed out", "timeout", "connection", "unreachable", "name or service")):
        return "Couldn't reach the AI engine right now."
    return f"The AI engine returned an error: {msg[:160]}"


def stream(engine: Engine, system: str, prompt: str, temperature: float = 0.3, meta: dict | None = None) -> Iterator[str]:
    """Yield the answer text in pieces. Raises LLMError (before or during streaming).

    `meta`, if given, receives {"model": …} naming the model that actually answered (free engine).
    """
    if engine.provider == "free":
        produced = False
        try:
            for piece in free_ai.stream(system, prompt, temperature, meta):
                produced = True
                yield piece
        except free_ai.FreeAIError as e:
            raise LLMError("The free AI service stopped mid-answer." if produced else str(e)) from e
    elif engine.provider == "gemini":
        yield from _gemini_stream(engine, system, prompt, temperature)
    elif engine.provider in DEFAULTS:
        yield from _openai_stream(engine, system, prompt, temperature)
    elif engine.provider == "ollama":
        yield from _ollama_stream(engine, system, prompt, temperature)
    else:
        raise LLMError("No AI engine is connected.")


def generate(engine: Engine, system: str, prompt: str, temperature: float = 0.3) -> str:
    text = "".join(stream(engine, system, prompt, temperature))
    if not text.strip():
        raise LLMError("The AI engine returned an empty answer.")
    return text


def _gemini_stream(engine: Engine, system: str, prompt: str, temperature: float) -> Iterator[str]:
    try:
        from google import genai
        from google.genai import types
    except ImportError as e:  # pragma: no cover
        raise LLMError("The google-genai package is not installed.") from e
    client = genai.Client(api_key=engine.api_key)
    config = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
    models = [engine.model] + [m for m in GEMINI_FALLBACKS if m != engine.model]
    last: Exception | None = None
    for model in models:
        produced = False
        try:
            for chunk in client.models.generate_content_stream(model=model, contents=prompt, config=config):
                text = getattr(chunk, "text", None)
                if text:
                    produced = True
                    yield text
            if produced:
                return
            last = LLMError("empty response")
        except Exception as e:  # model retired / not found → try the next one
            last = e
            if produced:
                raise LLMError(_friendly(e)) from e
            low = str(e).lower()
            if "not found" in low or "404" in low or "not supported" in low:
                continue
            raise LLMError(_friendly(e)) from e
    raise LLMError(_friendly(last or Exception("no model available")))


def _post(url: str, body: dict, headers: dict, timeout: int = 90):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:300]
        raise LLMError(_friendly(Exception(f"{e.code} {detail}"))) from e
    except Exception as e:
        raise LLMError(_friendly(e)) from e


def _openai_stream(engine: Engine, system: str, prompt: str, temperature: float) -> Iterator[str]:
    headers = {"Authorization": f"Bearer {engine.api_key}"}
    if engine.provider == "openrouter":
        headers.update({"HTTP-Referer": "https://lawtrace.streamlit.app", "X-Title": "LAWTRACE"})
    body = {"model": engine.model, "temperature": temperature, "stream": True,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    resp = _post(f"{engine.base_url.rstrip('/')}/chat/completions", body, headers)
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
            except (ValueError, KeyError, IndexError):
                continue
            if delta:
                yield delta


def _ollama_stream(engine: Engine, system: str, prompt: str, temperature: float) -> Iterator[str]:
    body = {"model": engine.model, "stream": True, "options": {"temperature": temperature},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    resp = _post(f"{engine.base_url.rstrip('/')}/api/chat", body, {}, timeout=180)
    with resp:
        for raw in resp:
            try:
                piece = json.loads(raw.decode("utf-8", "ignore"))
            except ValueError:
                continue
            text = piece.get("message", {}).get("content")
            if text:
                yield text
            if piece.get("done"):
                break
