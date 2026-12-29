"""Free AI engine: public AI services that need no account and no key.

Lanes are tried in order, with automatic failover:

  1. OVHcloud AI Endpoints (EU, GDPR). The anonymous tier allows 2 requests per minute per IP *per model*,
     so LAWTRACE rotates across several open models to spread the load.
     Docs: https://docs.ovhcloud.com/en/guides/public-cloud/ai-machine-learning/ai-endpoints-capabilities
  2. Pollinations (text.pollinations.ai), the keyless "classic" API: about one request every 45 s per IP.

A lane that is rate-limited or failing is rested for a while, shared by every visitor of this server.
If every lane fails, LLMError is raised and the caller shows LAWTRACE's own offline answer instead,
so the chat never breaks.
"""
from __future__ import annotations

import itertools
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

OVH_URL = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions"
POLLINATIONS_URL = "https://text.pollinations.ai/openai"
USER_AGENT = "LAWTRACE/2.0 (Indian law study assistant; https://lawtrace.streamlit.app)"

# Fast instruction models first, stronger reasoning models after. Override with FREE_AI_OVH_MODELS="a,b,c".
OVH_MODELS = (
    "Mistral-Small-3.2-24B-Instruct-2506",
    "gpt-oss-120b",
    "DeepSeek-V4.1-Flash-1017",
    "gemma-4-26b-a4b",
    "Qwen3.5-397B-A17B",
    "gpt-oss-20b",
)
NICE = {
    "Mistral-Small-3.2-24B-Instruct-2506": "Mistral Small 3.2",
    "gpt-oss-120b": "GPT-OSS 120B",
    "gpt-oss-20b": "GPT-OSS 20B",
    "DeepSeek-V4.1-Flash-1017": "DeepSeek V4.1 Flash",
    "gemma-4-26b-a4b": "Gemma 4 26B",
    "Qwen3.5-397B-A17B": "Qwen 3.5",
}

CONNECT_TIMEOUT = 20      # seconds per network read
FIRST_TOKEN_DEADLINE = 40  # seconds a lane may take before its first words
TOTAL_DEADLINE = 75        # seconds across all lanes before giving up


class FreeAIError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


@dataclass
class Lane:
    name: str                 # shown to the user, e.g. "Mistral Small 3.2 via OVHcloud"
    url: str
    model: str | None
    headers: dict = field(default_factory=dict)
    max_prompt_chars: int = 60_000
    extra: dict = field(default_factory=dict)


@dataclass
class _State:
    rest_until: dict = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


_state = _State()
_rotation = itertools.count()


def ovh_models() -> list[str]:
    env = os.environ.get("FREE_AI_OVH_MODELS", "").strip()
    return [m.strip() for m in env.split(",") if m.strip()] if env else list(OVH_MODELS)


def lanes() -> list[Lane]:
    """OVHcloud models, rotated so consecutive questions start on different models, then Pollinations."""
    models = ovh_models()
    start = next(_rotation) % len(models) if models else 0
    ordered = models[start:] + models[:start]
    out = []
    for m in ordered:
        extra = {"reasoning_effort": "low"} if m.startswith("gpt-oss") else {}
        out.append(Lane(f"{NICE.get(m, m)} via OVHcloud", OVH_URL, m, extra=extra))
    out.append(Lane("Pollinations", POLLINATIONS_URL, None, max_prompt_chars=15_000))
    return out


def _resting(lane: Lane) -> bool:
    return _state.rest_until.get(lane.name, 0) > time.time()


def _rest(lane: Lane, seconds: float, host_wide: bool = False, all_lanes: list[Lane] | None = None) -> None:
    """Rest one lane, or every lane on the same server when the server itself is unreachable."""
    with _state.lock:
        targets = [x for x in (all_lanes or []) if x.url == lane.url] if host_wide else [lane]
        for x in targets or [lane]:
            _state.rest_until[x.name] = time.time() + seconds


def reset() -> None:
    """Forget rate-limit cool-downs (used by tests)."""
    with _state.lock:
        _state.rest_until.clear()


class ThinkFilter:
    """Remove <think>…</think> reasoning that some open models put in their answer text, even across chunks."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buf = ""
        self.inside = False

    def feed(self, text: str) -> str:
        self.buf += text
        out = []
        while self.buf:
            if self.inside:
                i = self.buf.find(self.CLOSE)
                if i < 0:
                    self.buf = self.buf[-(len(self.CLOSE) - 1):]
                    break
                self.buf = self.buf[i + len(self.CLOSE):]
                self.inside = False
            else:
                i = self.buf.find(self.OPEN)
                if i < 0:
                    keep = 0  # hold back a possible partial "<think" at the end
                    for k in range(len(self.OPEN) - 1, 0, -1):
                        if self.buf.endswith(self.OPEN[:k]):
                            keep = k
                            break
                    out.append(self.buf[: len(self.buf) - keep])
                    self.buf = self.buf[len(self.buf) - keep:]
                    break
                out.append(self.buf[:i])
                self.buf = self.buf[i + len(self.OPEN):]
                self.inside = True
        return "".join(out)

    def flush(self) -> str:
        rest, self.buf = ("" if self.inside else self.buf), ""
        return rest


def _request(lane: Lane, system: str, prompt: str, temperature: float):
    if len(prompt) > lane.max_prompt_chars:  # trim the middle (sources), keep the instructions and the question
        keep = lane.max_prompt_chars // 2
        prompt = prompt[:keep] + "\n…\n" + prompt[-keep:]
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": temperature, "stream": True, "max_tokens": 1400, **lane.extra}
    if lane.model:
        body["model"] = lane.model
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream, application/json",
               "User-Agent": USER_AGENT, **lane.headers}
    req = urllib.request.Request(lane.url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        return urllib.request.urlopen(req, timeout=CONNECT_TIMEOUT)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        raise FreeAIError(f"{e.code} {detail}", e.code) from e
    except Exception as e:  # DNS, TLS, timeout
        raise FreeAIError(str(e)) from e


def _pieces(resp, started: float) -> Iterator[str]:
    """Yield answer text from an OpenAI-style response: server-sent events, or one JSON body."""
    ctype = (resp.headers.get("content-type") or "").lower()
    if "event-stream" not in ctype:
        raw = resp.read().decode("utf-8", "ignore").strip()
        if raw.startswith("{"):
            data = json.loads(raw)
            if data.get("error"):
                raise FreeAIError(str(data["error"])[:200])
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        else:
            text = raw  # Pollinations can answer in plain text
        if text:
            yield text
        return
    for raw in resp:
        line = raw.decode("utf-8", "ignore").strip()
        if not line.startswith("data:"):
            if time.time() - started > FIRST_TOKEN_DEADLINE * 2:
                raise FreeAIError("timed out")
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        if obj.get("error"):
            raise FreeAIError(str(obj["error"])[:200])
        choices = obj.get("choices") or [{}]
        delta = choices[0].get("delta") or {}
        yield delta.get("content") or ""  # empty pieces let the caller enforce its deadline


def stream(system: str, prompt: str, temperature: float = 0.3, meta: dict | None = None) -> Iterator[str]:
    """Stream an answer from the first free lane that works. Raises FreeAIError if none does."""
    began = time.time()
    order = lanes()
    for lane in order:
        if _resting(lane):
            continue
        if time.time() - began > TOTAL_DEADLINE:
            break
        produced = False
        started = time.time()
        filt = ThinkFilter()
        try:
            resp = _request(lane, system, prompt, temperature)
            with resp:
                for piece in _pieces(resp, started):
                    clean = filt.feed(piece)
                    if clean:
                        if not produced:
                            if not clean.strip():
                                continue
                            clean = clean.lstrip()
                            produced = True
                            if meta is not None:
                                meta["model"] = lane.name
                        yield clean
                    elif not produced and time.time() - started > FIRST_TOKEN_DEADLINE:
                        raise FreeAIError("timed out before answering")
                tail = filt.flush()
                if tail and produced:
                    yield tail
            if produced:
                return
            _rest(lane, 60)
        except FreeAIError as e:
            if produced:  # the answer broke off half-way: let the caller decide
                raise
            if e.status == 429:
                _rest(lane, 65)
            elif e.status in (401, 403, 404, 400, 422):
                _rest(lane, 3600)  # this lane does not accept our request: leave it alone for an hour
            elif e.status == 0:
                _rest(lane, 120, host_wide=True, all_lanes=order)  # server unreachable: skip its other models too
            else:
                _rest(lane, 90)
            log.info("free AI lane %s failed: %s", lane.name, e)
        except Exception as e:  # unexpected payload
            if produced:
                raise FreeAIError(str(e)) from e
            _rest(lane, 300)
            log.info("free AI lane %s failed: %s", lane.name, e)
    raise FreeAIError("The free AI is busy right now.")
