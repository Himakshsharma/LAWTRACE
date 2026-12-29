"""Question → answer. The single entry point the app, the evaluation and the tests use.

    turn = respond(question, history, engine=..., stream=True)
    # turn.stream yields text (AI engine) or turn.text is ready (offline / instant routes)
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .. import conversation, knowledge
from ..config import get_settings
from ..lang import LANG_NAMES
from ..retrieval import get_index, search
from . import composer, llm, prompts, web

NOT_FOUND = composer.no_match(False)
_CITE = re.compile(r"\[([^\[\],:]+),\s*(Section|Article|Order|Schedule)\s*([^\]]*)\]")


@dataclass
class Turn:
    route: str
    text: str = ""
    stream: Iterator[str] | None = None
    results: list[dict] = field(default_factory=list)
    trace: dict | None = None
    engine: str = "Offline engine"
    confidence: str = ""
    followups: list[str] = field(default_factory=list)
    web: dict | None = None
    note: str | None = None
    error: str | None = None
    resolved: str = ""
    unverified: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)


def verify_citations(answer: str, context: list[dict]) -> list[str]:
    """Section-style citations in an answer that are NOT among the retrieved documents."""
    allowed = {(d["act"].lower(), str(d["section"]).lower().replace(" ", "")) for d in context if d.get("type") == "section"}
    bad = []
    for act, unit, sec in _CITE.findall(answer):
        key = (act.strip().lower(), (sec.strip() if unit in ("Section", "Article") else f"{unit} {sec}".strip()).lower().replace(" ", ""))
        if key not in allowed and not any(key[0] == a and key[1].split("(")[0] == s.split("(")[0] for a, s in allowed):
            bad.append(f"{act.strip()}, {unit} {sec.strip()}".strip())
    return bad


def _history_text(history: list[dict], limit: int = 6) -> str:
    lines = []
    for m in (history or [])[-limit:]:
        who = "User" if m.get("role") == "user" else "LAWTRACE"
        text = re.sub(r"\s+", " ", str(m.get("content", "")))[:400]
        lines.append(f"{who}: {text}")
    return "\n".join(lines) or "(start of conversation)"


def _context_docs(results: list[dict], limit: int = 8) -> list[dict]:
    docs, seen = [], set()
    for r in results:
        if r["id"] not in seen:
            docs.append(r)
            seen.add(r["id"])
        if r["type"] in ("guide", "concept"):
            for ref in r.get("refs", [])[:3]:
                d = knowledge.by_id().get(ref)
                if d and ref not in seen:
                    docs.append(d)
                    seen.add(ref)
    return docs[:limit]


def _context_text(docs: list[dict]) -> str:
    blocks = []
    for d in docs:
        if d["type"] == "section":
            head = f"{knowledge.bracket(d)} {d['act_name']} ({d['year']}): {d['title']}"
            body = d["text"]
        elif d["type"] == "guide":
            head = f"{knowledge.bracket(d)}"
            body = d["plain"] + " Steps: " + " ".join(f"({n}) {s}" for n, s in enumerate(d["steps"], 1))
            if d.get("helplines"):
                body += " Helplines: " + "; ".join(d["helplines"])
        elif d["type"] == "case":
            head = f"{knowledge.bracket(d)}"
            body = f"Facts: {d['facts']} Held: {d['held']} Why it matters: {d['why']}"
        else:
            head = f"{knowledge.bracket(d)}"
            body = f"{d['plain']} {d['text']}"
        blocks.append(f"{head}\n{body}")
    return "\n\n".join(blocks)


def _guarded(turn: Turn, source: Iterator[str], fallback, context: list[dict] | None,
             meta: dict | None = None) -> Iterator[str]:
    """Stream from the AI engine; if it fails, fall back to the offline answer without breaking the chat.

    `fallback` is the offline answer, or a function that builds it only when needed (it may look things up).
    """
    parts: list[str] = []
    try:
        for piece in source:
            parts.append(piece)
            yield piece
        turn.text = "".join(parts)
        if not turn.text.strip():
            raise llm.LLMError("The AI engine returned an empty answer.")
    except llm.LLMError as e:
        turn.error = str(e)
        fallback = fallback() if callable(fallback) else fallback
        msg = f"*{e} Here's LAWTRACE's own answer instead.*\n\n"
        notice = ("\n\n" + msg) if parts else msg
        yield notice + fallback
        turn.text = "".join(parts) + notice + fallback
        if turn.engine not in ("Wikipedia",):
            turn.engine = "Offline engine (fallback)"
        return
    if meta and meta.get("model"):
        turn.engine = f"{meta['model']} · free"
    if context is not None:
        turn.unverified = verify_citations(turn.text, context)


def respond(question: str, history: list[dict] | None = None, *, act_filter: str | None = None, exam: bool = False,
            answer_lang: str | None = None, engine: llm.Engine | None = None, stream: bool = False) -> Turn:
    history = history or []
    engine = engine or llm.resolve_engine()
    q = question.strip()

    if conversation.is_crisis(q):
        return Turn(route="crisis", text=conversation.CRISIS_REPLY, engine="LAWTRACE")
    kind = conversation.smalltalk_kind(q)
    if kind:
        fu = composer.STARTERS if kind in ("greeting", "capabilities", "identity", "ack") else []
        return Turn(route="smalltalk", text=conversation.REPLIES[kind], engine="LAWTRACE", followups=fu)
    util = conversation.utility_answer(q)
    if util:
        return Turn(route="utility", text=util, engine="LAWTRACE")

    res = conversation.resolve(q, history, idf=get_index().bm25.idf)
    results, trace = search(res.query, k=6, act_filter=act_filter)
    trace["question"] = q
    trace["followup"] = res.followup
    trace["resolved"] = res.query if res.followup else ""
    route = conversation.route_from_trace(trace)
    lang_code = answer_lang or trace["lang"]
    language = LANG_NAMES.get(lang_code, "English")
    greet = "Hi! " if res.greeting_prefix else ""
    turn = Turn(route=route, results=results if route != "general" else [], trace=trace, engine=engine.label,
                confidence=trace["confidence"], resolved=trace["resolved"],
                topics=[r["title"] for r in results[:2]] if route != "general" else [])

    if route == "general":
        task = bool(conversation.TASK_REQUEST.search(q))
        if engine.available:
            system = prompts.SYSTEM_GENERAL.format(language=language)
            prompt = prompts.GENERAL.format(history=_history_text(history), question=q)

            def fallback() -> str:  # only runs if the AI engine fails
                wiki = web.lookup(q) if (get_settings().web_fallback and not task) else None
                turn.web = wiki
                if wiki:
                    turn.engine = "Wikipedia"
                return composer.general_offline(q, wiki, task, busy=True)

            return _run(turn, engine, system, prompt, fallback, None, stream, prefix=greet)
        wiki = web.lookup(q) if (get_settings().web_fallback and not task) else None
        turn.web = wiki
        turn.engine = "Wikipedia" if wiki else "Offline engine"
        turn.text = greet + composer.general_offline(q, wiki, task)
        return turn

    turn.followups = composer.followups(results, trace, route)
    offline = greet + composer.compose(results, trace, route, exam=exam, engine_available=engine.available)
    if lang_code != "en" and not engine.available:
        turn.note = f"Answers in {language} need the AI engine. Turn on the free AI engine in Settings to get replies in {language}."
    if not engine.available:
        turn.text = offline
        return turn
    ctx = _context_docs(results)
    conv = ("CONVERSIONS\n" + "\n".join(trace["conversions"]) + "\n\n") if trace["conversions"] else ""
    system = prompts.SYSTEM_LEGAL.format(language=language)
    prompt = prompts.ANSWER.format(history=_history_text(history), context=_context_text(ctx), conversions=conv,
                                   question=q, style=prompts.STYLE_EXAM if exam else "")
    return _run(turn, engine, system, prompt, offline, ctx, stream, prefix="")


def _run(turn: Turn, engine: llm.Engine, system: str, prompt: str, fallback, ctx, stream: bool, prefix: str = "") -> Turn:
    meta: dict = {}

    def source():
        if prefix:
            yield prefix
        yield from llm.stream(engine, system, prompt, meta=meta)

    gen = _guarded(turn, source(), fallback, ctx, meta)
    if stream:
        turn.stream = gen
        return turn
    for _ in gen:  # drain
        pass
    return turn


def ask(question: str, act_filter: str | None = None, exam: bool = False, answer_lang: str | None = None,
        history: list[dict] | None = None, engine: llm.Engine | None = None) -> dict:
    """Non-streaming convenience wrapper (evaluation, tests, scripts)."""
    t = respond(question, history, act_filter=act_filter, exam=exam, answer_lang=answer_lang, engine=engine)
    return {"answer": t.text, "results": t.results, "trace": t.trace or {"confident": False, "confidence": "", "references": []},
            "mode": t.engine, "route": t.route, "unverified": t.unverified, "error": t.error, "note": t.note,
            "followups": t.followups, "confidence": t.confidence, "web": t.web}
