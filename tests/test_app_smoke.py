"""Runs the real Streamlit app with AppTest: entrance, every section, and the chat flow."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
SECTIONS = ["Ask", "Library", "Tools", "Study", "About"]


def app(**state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def text(at) -> str:
    return "\n".join(m.value for m in at.markdown)


def test_entrance_then_enter():
    at = app()
    assert not at.exception
    assert "LAWTRACE" in text(at) and "Himaksh Sharma" in text(at)
    at.button(key="enter").click().run()
    assert at.session_state["entered"] and not at.exception


@pytest.mark.parametrize("section", SECTIONS)
def test_every_section_renders(section):
    at = app(entered=True, nav=section)
    assert not at.exception, at.exception


def test_chat_conversation_flow():
    at = app(entered=True, nav="Ask")
    at.chat_input[0].set_value("hi").run()
    assert not at.exception and "Hello" in text(at)
    at.chat_input[0].set_value("What is IPC 420 now?").run()
    assert not at.exception and "BNS 318" in text(at)
    at.chat_input[0].set_value("what is the punishment for it?").run()
    assert not at.exception
    msgs = at.session_state["messages"]
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["route"] == "legal"
    assert msgs[-1]["trace"]["followup"]


def test_trace_panel_and_new_chat():
    at = app(entered=True, nav="Ask")
    at.chat_input[0].set_value("my cheque bounced").run()
    at.toggle(key="show_trace").set_value(True).run()
    assert not at.exception and "How I found this" in text(at)
    at.button(key="clear").click().run()
    assert at.session_state["messages"] == []


def test_tools_document_and_draft():
    at = app(entered=True, nav="Tools")
    at.button(key="doc_sample").click().run()
    assert not at.exception and "Maneka Gandhi" in text(at)
    at = app(entered=True, nav="Tools", scan_text="The Owner may enter the premises at any time without notice.")
    assert not at.exception and "Owner can enter without notice" in text(at)


def test_save_to_notebook():
    at = app(entered=True, nav="Ask")
    at.chat_input[0].set_value("how to file an RTI").run()
    save = [b for b in at.button if b.key and b.key.startswith("save_")]
    save[0].click().run()
    assert len(at.session_state["notebook"]) == 1


def test_free_ai_answer_streams_in_the_app(monkeypatch):
    """The real app with the free engine on (its network replaced by a fake): streamed answer, model badge, actions."""
    from lawtrace.generation import free_ai

    def fake_stream(system, prompt, temperature=0.3, meta=None):
        if meta is not None:
            meta["model"] = "Test Model via OVHcloud"
        yield from ["Under [BNS, Section 318] ", "cheating is punishable."]

    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setattr(free_ai, "stream", fake_stream)
    at = app(entered=True, nav="Ask")
    at.chat_input[0].set_value("What is the punishment for cheating?").run()
    assert not at.exception, at.exception
    body = text(at)
    assert "cheating is punishable" in body and "Test Model via OVHcloud" in body
    assert at.button(key="save_1") and at.button(key="exam_1")
