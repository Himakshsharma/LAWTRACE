"""The free keyless AI engine: parsing, failover, cool-downs and graceful fallback (no network)."""
import io
import json
import urllib.error

import pytest

from lawtrace.generation import answer, free_ai, llm


class FakeResp(io.BytesIO):
    def __init__(self, body: bytes, ctype: str):
        super().__init__(body)
        self.headers = {"content-type": ctype}


def sse(*pieces: str) -> FakeResp:
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}\n" for p in pieces]
    return FakeResp(("".join(lines) + "data: [DONE]\n").encode(), "text/event-stream")


def http_error(code: int):
    return urllib.error.HTTPError("u", code, "err", {}, io.BytesIO(b'{"error":"x"}'))


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    free_ai.reset()
    monkeypatch.delenv("FREE_AI_OVH_MODELS", raising=False)
    yield
    free_ai.reset()


def install(monkeypatch, behaviour):
    """behaviour(model, url) returns a response or raises."""
    calls = []

    def fake(req, timeout=0):
        body = json.loads(req.data)
        calls.append(body.get("model") or req.full_url)
        return behaviour(body.get("model"), req.full_url)

    monkeypatch.setattr(free_ai.urllib.request, "urlopen", fake)
    return calls


def test_streams_sse_and_names_the_model(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")
    install(monkeypatch, lambda m, u: sse("Canberra ", "is the capital."))
    meta = {}
    assert "".join(free_ai.stream("sys", "q", meta=meta)) == "Canberra is the capital."
    assert meta["model"] == "m1 via OVHcloud"


def test_fails_over_on_rate_limit_and_rests_the_lane(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "busy,ok")

    def b(m, u):
        if m == "busy":
            raise http_error(429)
        return sse("hello")

    calls = install(monkeypatch, b)
    for _ in range(2):  # rotation may start on either model
        assert "".join(free_ai.stream("s", "q")) == "hello"
    assert calls.count("busy") == 1  # rested after its 429, not asked again


def test_falls_back_to_pollinations_plain_text(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")

    def b(m, u):
        if "ovh" in u:
            raise http_error(503)
        return FakeResp(b"Plain answer", "text/plain")

    install(monkeypatch, b)
    meta = {}
    assert "".join(free_ai.stream("s", "q", meta=meta)) == "Plain answer"
    assert meta["model"] == "Pollinations"


def test_json_body_without_streaming(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")
    body = json.dumps({"choices": [{"message": {"content": "From JSON"}}]}).encode()
    install(monkeypatch, lambda m, u: FakeResp(body, "application/json"))
    assert "".join(free_ai.stream("s", "q")) == "From JSON"


def test_think_tags_are_removed_across_chunks(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")
    install(monkeypatch, lambda m, u: sse("<thi", "nk>secret plan</th", "ink>", "Final ", "answer"))
    assert "".join(free_ai.stream("s", "q")) == "Final answer"


def test_all_lanes_failing_raises_then_answer_falls_back(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "a,b")

    def b(m, u):
        raise urllib.error.URLError("unreachable")

    install(monkeypatch, b)
    with pytest.raises(free_ai.FreeAIError):
        list(free_ai.stream("s", "q"))
    free_ai.reset()
    turn = answer.respond("my employer has not paid my salary", engine=llm.Engine("free", "auto"))
    assert turn.engine.startswith("Offline engine")
    assert "busy" in turn.error.lower()
    assert "wages" in turn.text.lower() or "salary" in turn.text.lower()


def test_legal_answer_through_free_engine(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")
    install(monkeypatch, lambda m, u: sse("Under [BNS, Section 318], cheating is punishable."))
    turn = answer.respond("what is the punishment for cheating", engine=llm.Engine("free", "auto"))
    assert turn.route == "legal"
    assert turn.engine == "m1 via OVHcloud · free"
    assert "Section 318" in turn.text


def test_general_question_falls_back_to_honest_busy_note(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "m1")
    install(monkeypatch, lambda m, u: (_ for _ in ()).throw(http_error(500)))
    turn = answer.respond("write a short poem about the sea", engine=llm.Engine("free", "auto"))
    assert turn.route == "general"
    assert "try again in a minute" in turn.text.lower()


def test_resolve_engine_defaults_to_free(monkeypatch):
    for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    assert llm.resolve_engine().provider == "free"
    assert llm.resolve_engine(allow_free=False).provider == "offline"
    monkeypatch.setenv("FREE_AI", "false")
    assert llm.resolve_engine().provider == "offline"
    monkeypatch.setenv("FREE_AI", "true")
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    assert llm.resolve_engine().provider == "offline"


def test_unreachable_server_skips_its_other_models(monkeypatch):
    monkeypatch.setenv("FREE_AI_OVH_MODELS", "a,b,c")

    def b(m, u):
        if "ovh" in u:
            raise urllib.error.URLError("timed out")
        return FakeResp(b"Backup answer", "text/plain")

    calls = install(monkeypatch, b)
    assert "".join(free_ai.stream("s", "q")) == "Backup answer"
    assert sum(1 for c in calls if c in ("a", "b", "c")) == 1
