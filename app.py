"""LAWTRACE — one place for Indian law.  Run:  streamlit run app.py"""
from __future__ import annotations

import datetime as dt
import json
import random
import time

import streamlit as st

from lawtrace import knowledge
from lawtrace.config import ROOT
from lawtrace.generation import llm, prompts, respond
from lawtrace.retrieval import get_index
from lawtrace.tools import documents, drafts, scanner, simplifier, study
from lawtrace.ui import components as ui
from lawtrace.ui import theme

st.set_page_config(page_title="LAWTRACE", page_icon=":material/balance:", layout="wide", initial_sidebar_state="collapsed")

SECTIONS = ["Ask", "Library", "Tools", "Study", "About"]
RATE_LIMIT = (25, 600)  # questions per window (seconds) when an AI engine is in use
AVATAR = {"user": ":material/person:", "assistant": ":material/balance:"}
ASK_STARTERS = [
    "Police refused to write my FIR. What can I do?",
    "Someone hacked my Instagram account",
    "My landlord won't return my security deposit",
    "What is IPC 420 under the new law?",
    "RTI ka jawab kitne din mein aana chahiye?",
    "Explain the basic structure doctrine",
]

ss = st.session_state
ss.setdefault("entered", st.query_params.get("enter") == "1")
ss.setdefault("messages", [])
ss.setdefault("notebook", [])
ss.setdefault("quiz_seed", random.randint(0, 10_000))
ss.setdefault("ask_times", [])
ss.setdefault("byok", "")
ss.setdefault("free_ai", True)
ss.setdefault("doc_chat", [])


def engine() -> llm.Engine:
    return llm.resolve_engine(ss.get("byok") or None, allow_free=ss.get("free_ai", True))


def enter(section: str = "Ask") -> None:
    ss.entered = True
    ss.nav = section
    st.rerun()


@st.cache_resource(show_spinner="Opening the library…")
def warm_index():
    return get_index()


def save_note(title: str, body: str, source: str) -> None:
    ss.notebook.append({"title": title[:140], "body": body, "source": source, "time": dt.datetime.now().strftime("%d %b, %H:%M")})
    st.toast("Saved to your notebook", icon=":material/bookmark_added:")


def empty(text: str) -> None:
    st.markdown(f'<div class="lt-empty">{ui.e(text)}</div>', unsafe_allow_html=True)


# ─────────────────────────────── entrance ───────────────────────────────
def gate() -> None:
    st.markdown(theme.css(gate=True), unsafe_allow_html=True)
    with st.container(key="gatenav"):
        cols = st.columns([3.2, 0.8, 1, 0.9, 1, 1.35], vertical_alignment="center")
        cols[0].markdown(ui.brand(36), unsafe_allow_html=True)
        for col, label in zip(cols[1:5], ["Ask", "Library", "Tools", "Study"]):
            with col:
                if st.button(label, key=f"go_{label}"):
                    enter(label)
        with cols[5]:
            if st.button("Get started", key="go_start"):
                enter("Ask")
    st.markdown(ui.gate_hero(), unsafe_allow_html=True)
    if st.button("Enter the court", key="enter"):
        enter("Ask")
    st.markdown(ui.gate_foot() + ui.disclaimer(), unsafe_allow_html=True)


# ─────────────────────────────── shell ───────────────────────────────
def shell() -> str:
    st.markdown(theme.css(gate=False) + f"<style>{theme.masthead_css()}</style>", unsafe_allow_html=True)
    if "nav_target" in ss:
        ss.nav = ss.pop("nav_target")
    if ss.get("nav") not in SECTIONS:
        ss.nav = "Ask"
    eng = engine()
    with st.container(key="topbar"):
        top = st.columns([2.4, 5.2, 2.0, 1.3], vertical_alignment="center")
        top[0].markdown(ui.brand(30), unsafe_allow_html=True)
        with top[1]:
            section = st.radio("Go to", SECTIONS, horizontal=True, key="nav", label_visibility="collapsed")
        top[2].markdown(ui.engine_status(eng.label, eng.available), unsafe_allow_html=True)
        with top[3]:
            with st.container(key="home"):
                if st.button("Home", key="leave", help="Back to the entrance", icon=":material/home:"):
                    ss.entered = False
                    st.rerun()
    st.markdown(ui.disclaimer(), unsafe_allow_html=True)
    return section


# ─────────────────────────────── Ask ───────────────────────────────
def rate_limited(eng: llm.Engine) -> bool:
    if not eng.available:
        return False
    now = time.time()
    ss.ask_times = [t for t in ss.ask_times if now - t < RATE_LIMIT[1]]
    if len(ss.ask_times) >= RATE_LIMIT[0]:
        return True
    ss.ask_times.append(now)
    return False


def settings_popover() -> None:
    with st.popover("Settings", icon=":material/tune:"):
        st.markdown("**Answer style**")
        acts = ["All"] + list(knowledge.acts().keys())
        st.selectbox("Search within", acts, key="act_filter",
                     format_func=lambda k: "All laws and guides" if k == "All" else knowledge.acts()[k]["name"])
        st.toggle("Exam-ready answers", key="exam", help="Adds provisions, old-law equivalents and cases to cite")
        st.selectbox("Answer in", ["Same as my question", "English", "Hindi"], key="answer_lang")
        st.divider()
        st.markdown("**AI engine**")
        # A separate widget key keeps the choice when the Ask page (and this widget) isn't on screen.
        st.toggle("Free AI engine", value=ss.free_ai, key="free_ai_toggle",
                  on_change=lambda: ss.update(free_ai=ss.free_ai_toggle),
                  help="Open conversation, any question, replies in Hindi. No key or sign-up needed.")
        eng = engine()
        if eng.provider == "free":
            st.caption("On, with no key or sign-up. To write each reply, your question and the matching law text are sent to "
                       "free public AI services (OVHcloud AI Endpoints in the EU, or Pollinations). Leave out personal details. "
                       "If they're busy, LAWTRACE answers from its own library.")
        elif eng.available:
            st.caption(f"Connected: {eng.label}.")
        else:
            st.caption("Off: LAWTRACE answers from its law library on its own, and from Wikipedia for general questions. "
                       "Nothing you type leaves this app except Wikipedia searches.")
        with st.expander("Use your own API key (optional)"):
            byok_form()


def byok_form() -> None:
    key = st.text_input("Gemini, Groq or OpenRouter key", type="password", key="byok_input",
                        placeholder="Paste a key to use it in this session only")
    c1, c2 = st.columns(2)
    if c1.button("Use key", key="byok_use", disabled=not key):
        if llm.detect_provider(key) == "unknown":
            st.error("That doesn't look like a Gemini (AIza…), Groq (gsk_…) or OpenRouter (sk-or-…) key.")
        else:
            ss.byok = key.strip()
            st.rerun()
    if c2.button("Remove key", key="byok_clear", disabled=not ss.byok):
        ss.byok = ""
        st.rerun()
    st.caption("Your key stays in this browser session only. It is never saved or logged.")


def render_answer(m: dict, i: int, last: bool) -> None:
    st.markdown(m["content"])
    if m["route"] in ("legal", "partial", "general"):
        st.markdown(ui.answer_meta(m["route"], m.get("confidence", ""), m.get("engine", ""),
                                   bool(m.get("trace", {}) and m["trace"].get("followup")), bool(m.get("web"))), unsafe_allow_html=True)
    if m.get("unverified"):
        st.warning("These citations were not among the retrieved sources, so treat them with caution: " + ", ".join(m["unverified"]))
    if m.get("note"):
        st.caption(m["note"])
    if m.get("results") and m["route"] in ("legal", "partial"):
        shown = m["results"][:4]
        with st.expander(f"Sources ({len(shown)})", icon=":material/menu_book:"):
            st.markdown("".join(ui.source_card(r) for r in shown), unsafe_allow_html=True)
    if not last:
        return
    if m.get("followups"):
        with st.container(key="followups"):
            cols = st.columns(len(m["followups"]))
            for n, (col, f) in enumerate(zip(cols, m["followups"])):
                if col.button(f, key=f"fu_{i}_{n}", width="stretch"):
                    ss.pending = f
                    st.rerun()
    if m["route"] in ("legal", "partial", "general"):
        # A horizontal container keeps the two actions on one line on phones too (columns would stack).
        with st.container(horizontal=True, gap="medium", key=f"acts_{i}"):
            with st.container(key=f"act_save_{i}", width="content"):
                if st.button("Save", key=f"save_{i}", icon=":material/bookmark_add:"):
                    save_note(m.get("question", "Answer"), m["content"], "Ask")
            if m["route"] in ("legal", "partial") and not ss.get("exam"):
                with st.container(key=f"act_exam_{i}", width="content"):
                    if st.button("Exam notes", key=f"exam_{i}", icon=":material/school:"):
                        ss.pending = m.get("question", "")
                        ss.pending_exam = True
                        st.rerun()


def answer_question(q: str, eng: llm.Engine) -> None:
    history = [dict(m) for m in ss.messages]
    ss.messages.append({"role": "user", "content": q})
    with st.chat_message("user", avatar=AVATAR["user"]):
        st.markdown(q)
    lang_code = {"English": "en", "Hindi": "hi"}.get(ss.get("answer_lang", ""))
    act = ss.get("act_filter", "All")
    exam = bool(ss.get("exam")) or bool(ss.pop("pending_exam", False))
    with st.chat_message("assistant", avatar=AVATAR["assistant"]):
        try:
            with st.spinner("Tracing the law…"):
                turn = respond(q, history, act_filter=None if act == "All" else act, exam=exam,
                               answer_lang=lang_code, engine=eng, stream=True)
            if turn.stream is not None:
                st.write_stream(turn.stream)
            else:
                st.markdown(turn.text)
        except Exception as err:  # never crash the chat
            turn = None
            st.error(f"Something went wrong while answering ({err}). Please try again.")
    if turn is None:
        ss.messages.pop()
        return
    ss.messages[-1].update(route=turn.route, resolved=turn.resolved or q, topics=turn.topics)
    ss.messages.append({"role": "assistant", "content": turn.text, "route": turn.route, "confidence": turn.confidence,
                        "engine": turn.engine, "results": turn.results, "trace": turn.trace, "followups": turn.followups,
                        "unverified": turn.unverified, "note": turn.note, "web": turn.web, "question": q})
    st.rerun()


def page_ask() -> None:
    eng = engine()
    prompt = st.chat_input("Ask about Indian law, in English or हिन्दी")
    q = prompt or ss.pop("pending", None)
    wide = ss.get("show_trace", False) and bool(ss.messages)
    with st.container(key="asktools_wide" if wide else "asktools"):
        bar = st.columns([5, 1.35, 1.55, 1.45] if wide else [3.1, 1.55, 1.75, 1.65], vertical_alignment="center")
        bar[0].markdown(ui.pagehead("Ask the law"), unsafe_allow_html=True)
        with bar[1]:
            settings_popover()
        bar[2].toggle("Show trace", key="show_trace", disabled=not ss.messages, help="See how LAWTRACE searched for the answer")
        if bar[3].button("New chat", key="clear", icon=":material/add_comment:", disabled=not ss.messages):
            ss.messages = []
            st.rerun()
    show_trace = ss.get("show_trace", False) and bool(ss.messages)
    if show_trace:
        chat, side = st.columns([1.75, 1], gap="large")
    else:
        chat, side = st.container(key="chatcol"), None

    with chat:
        if not ss.messages and not q:
            st.markdown(ui.masthead("What's your legal question?",
                                    "Describe your situation in your own words, or ask about any section, concept or case. "
                                    "Every legal answer cites its sources, and you can ask follow-up questions."),
                        unsafe_allow_html=True)
            with st.container(key="starters"):
                cols = st.columns(3)
                for n, s in enumerate(ASK_STARTERS):
                    if cols[n % 3].button(s, key=f"sug{n}", width="stretch"):
                        ss.pending = s
                        st.rerun()
            if not eng.available:
                st.caption("Running on the offline engine. Turn on the free AI engine in Settings (no key needed) to chat about anything.")
        last_assistant = max((n for n, m in enumerate(ss.messages) if m["role"] == "assistant"), default=-1)
        for n, m in enumerate(ss.messages):
            with st.chat_message(m["role"], avatar=AVATAR[m["role"]]):
                if m["role"] == "user":
                    st.markdown(m["content"])
                else:
                    render_answer(m, n, n == last_assistant and not q)
        if q:
            if rate_limited(eng):
                st.warning("You've asked 25 questions in 10 minutes. Please wait a few minutes, then ask again.")
            else:
                answer_question(q, eng)

    if side is not None:
        with side:
            st.markdown('<div class="lt-pagehead"><div><h2 style="font-size:1.25rem !important">How I found this</h2></div></div>', unsafe_allow_html=True)
            last = next((m.get("trace") for m in reversed(ss.messages) if m["role"] == "assistant" and m.get("trace")), None)
            st.markdown(ui.trace_html(last), unsafe_allow_html=True)


# ─────────────────────────────── Library ───────────────────────────────
def page_library() -> None:
    st.markdown(ui.pagehead("Library", "Bare acts, step-by-step guides, landmark cases, the old-to-new converter and a glossary."), unsafe_allow_html=True)
    t = st.tabs(["Bare acts", "Guides", "Cases", "Old → New", "Glossary & maxims"])
    with t[0]:
        lib_acts()
    with t[1]:
        lib_guides()
    with t[2]:
        lib_cases()
    with t[3]:
        lib_convert()
    with t[4]:
        lib_glossary()


def lib_acts() -> None:
    sotd = study.section_of_the_day()
    st.markdown(ui.section_of_day(sotd), unsafe_allow_html=True)
    cats = sorted({a.get("category", "") for a in knowledge.acts().values()})
    c1, c2, c3 = st.columns([1.2, 1.6, 1.6])
    cat = c1.selectbox("Area of law", ["All areas"] + cats, key="lib_cat")
    acts = [k for k, a in knowledge.acts().items() if cat == "All areas" or a.get("category") == cat]
    act = c2.selectbox("Act", acts, key="lib_act", format_func=lambda k: f"{knowledge.acts()[k]['name']}, {knowledge.acts()[k]['year']}")
    term = c3.text_input("Search within this act", placeholder="e.g. bail, deposit, appeal", key="lib_term")
    a = knowledge.acts()[act]
    st.caption(a["about"])
    rows = [c for c in knowledge.chunks() if c["act"] == act]
    if term.strip():
        tl = term.lower()
        rows = [c for c in rows if tl in (c["title"] + c["text"] + c.get("plain", "") + c.get("keywords", "")).lower()]
    if not rows:
        empty("No provision in this act matches that word. Try a broader term, or ask the question on the Ask page.")
    st.markdown("".join(ui.source_card(c) for c in rows), unsafe_allow_html=True)
    with st.expander(f"All {len(knowledge.acts())} acts in LAWTRACE", icon=":material/library_books:"):
        st.markdown(ui.act_cards(None if cat == "All areas" else cat), unsafe_allow_html=True)


def lib_guides() -> None:
    q = st.text_input("Find a guide", placeholder="e.g. salary, cyber fraud, divorce, challan", key="guide_q")
    gs = knowledge.guides()
    if q.strip():
        ql = q.lower()
        gs = [g for g in gs if ql in json.dumps(g).lower()]
    if not gs:
        empty("No guide matches that word. Ask the question on the Ask page instead; LAWTRACE will find the law.")
    for g in gs:
        doc = knowledge.by_id()[f"guide:{g['id']}"]
        st.markdown(ui.guide_card(doc), unsafe_allow_html=True)
        cols = st.columns([1, 1, 5])
        if cols[0].button("Ask about this", key=f"g_ask_{g['id']}", icon=":material/chat:"):
            ss.pending = g["title"]
            ss.nav_target = "Ask"
            st.rerun()
        if cols[1].button("Save", key=f"g_save_{g['id']}", icon=":material/bookmark_add:"):
            save_note(g["title"], g["summary"] + "\n\n" + "\n".join(f"{n}. {s}" for n, s in enumerate(g["steps"], 1)), "Guide")


def lib_cases() -> None:
    cs = knowledge.cases()
    areas = sorted({c["area"] for c in cs})
    c1, c2 = st.columns([2, 1])
    term = c1.text_input("Search cases", placeholder="e.g. privacy, arrest, basic structure, Article 21", key="case_q")
    pick = c2.multiselect("Area", areas, key="case_area")
    if pick:
        cs = [c for c in cs if c["area"] in pick]
    if term.strip():
        tl = term.lower().replace("article ", "")
        cs = [c for c in cs if tl in json.dumps(c).lower()]
    if not cs:
        empty("No case matches. Clear the filters or search a broader word.")
        return
    st.caption(f"{len(cs)} cases, oldest first")
    st.markdown(ui.case_timeline(cs), unsafe_allow_html=True)


def lib_convert() -> None:
    picks = ["IPC 302", "IPC 420", "IPC 498A", "IPC 307", "CrPC 154", "CrPC 438", "IEA 65B"]
    cols = st.columns(len(picks))
    for col, p in zip(cols, picks):
        if col.button(p, key=f"cv_{p}", width="stretch"):
            ss.conv_q = p
    q = st.text_input("Old section, new section or topic", key="conv_q", placeholder="e.g. 302, 438 CrPC, BNS 318, anticipatory bail")
    if q.strip():
        rows = study.convert(q)
        if rows:
            st.markdown("".join(ui.conversion_card(r) for r in rows[:8]), unsafe_allow_html=True)
            r = rows[0]
            new = next((c for c in knowledge.chunks() if c["act"] == r["new"] and str(c["section"]).split("(")[0] == r["new_sec"].split("(")[0]), None)
            if new:
                st.markdown(ui.source_card(new), unsafe_allow_html=True)
        else:
            empty("That section isn't in the table yet. Try the topic name instead, such as 'cheating' or 'bail'.")
    st.markdown("#### Full conversion table")
    tabs = st.tabs(["IPC → BNS", "CrPC → BNSS", "Evidence Act → BSA"])
    for tab, old in zip(tabs, ["IPC", "CrPC", "IEA"]):
        with tab:
            data = [{"Old": f"{r['old']} {r['old_sec']}", "New": "Not in new law" if r["new_sec"] == "—" else f"{r['new']} {r['new_sec']}", "Topic": r["topic"]}
                    for r in knowledge.conversions() if r["old"] == old]
            st.dataframe(data, width="stretch", hide_index=True)


def lib_glossary() -> None:
    term = st.text_input("Search maxims and terms", placeholder="e.g. audi, liability, bail", key="gl_q")
    ms = knowledge.maxims()
    if term.strip():
        ms = [m for m in ms if term.lower() in json.dumps(m).lower()]
    st.markdown("#### Latin maxims")
    st.caption("Read the maxim, recall the meaning, then tap to check.")
    st.markdown(ui.maxim_cards(ms) if ms else '<div class="lt-empty">No maxim matches that word.</div>', unsafe_allow_html=True)
    st.markdown("#### Glossary")
    g = knowledge.glossary()
    items = [(k, v[0], v[1]) for k, v in sorted(g.items()) if not term.strip() or term.lower() in (k + v[1]).lower()]
    st.markdown(ui.term_cards(items) if items else '<div class="lt-empty">No term matches that word.</div>', unsafe_allow_html=True)


# ─────────────────────────────── Tools ───────────────────────────────
def page_tools() -> None:
    st.markdown(ui.pagehead("Tools", "Read your own documents, draft letters, simplify legal text and check agreements."), unsafe_allow_html=True)
    t = st.tabs(["Chat with a document", "Draft a letter", "Simplify a clause", "Check an agreement"])
    with t[0]:
        tool_document()
    with t[1]:
        tool_draft()
    with t[2]:
        tool_simplify()
    with t[3]:
        tool_scanner()


def tool_document() -> None:
    eng = engine()
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    up = c1.file_uploader("Upload a judgment, bare act, notes or contract (PDF or text)", type=["pdf", "txt", "md"], key="doc_up")
    if c2.button("Try a sample judgment", key="doc_sample", icon=":material/gavel:"):
        ss.doc = documents.build(documents.SAMPLE_NAME, documents.SAMPLE_TEXT.encode())
        ss.doc_chat = []
    if up is not None and (ss.get("doc") is None or ss.doc.name != up.name):
        with st.spinner("Reading and indexing your document…"):
            ss.doc = documents.build(up.name, up.getvalue())
            ss.doc_chat = []
    doc = ss.get("doc")
    if doc is None:
        empty("Upload a PDF or text file, or try the sample judgment. LAWTRACE indexes it in seconds, summarises it and answers "
              "questions with page numbers. Nothing you upload is stored after you leave.")
        return
    if not doc.passages:
        st.error("No readable text was found. If it's a scanned PDF, please upload a text version.")
        return
    s = documents.summary(doc)
    st.markdown(ui.doc_summary(doc.name, s), unsafe_allow_html=True)
    if eng.available and st.button("Write a full AI summary", key="doc_ai_sum", icon=":material/auto_awesome:"):
        with st.spinner("Summarising…"):
            try:
                txt = llm.generate(eng, prompts.PERSONA, prompts.DOC_SUMMARY.format(
                    name=doc.name, language="English", text="\n".join(f"[p. {n}] {p}" for n, p in enumerate(doc.pages, 1))[:24000]))
                ss.doc_chat.append({"q": "Full summary", "a": txt, "hits": []})
            except llm.LLMError as err:
                st.error(str(err))
    for turn in ss.doc_chat:
        with st.chat_message("user", avatar=AVATAR["user"]):
            st.markdown(turn["q"])
        with st.chat_message("assistant", avatar=AVATAR["assistant"]):
            st.markdown(turn["a"])
            if turn["hits"]:
                with st.expander("Passages used", icon=":material/description:"):
                    st.markdown(ui.passages(turn["hits"]), unsafe_allow_html=True)
    with st.form("doc_q", clear_on_submit=True):
        q = st.text_input("Ask about this document", placeholder="e.g. What did the court hold? What are the deadlines?")
        sent = st.form_submit_button("Ask", icon=":material/send:")
    if sent and q.strip():
        if eng.available:
            hits = doc.search(q, k=5)
            try:
                a = llm.generate(eng, prompts.PERSONA, prompts.DOC_QA.format(name=doc.name, language="English",
                                                                         context=documents.context_for_llm(hits), question=q))
            except llm.LLMError as err:
                a, hits = documents.extractive_answer(doc, q)
                a = f"*{err} Showing the matching passages instead.*\n\n" + a
        else:
            a, hits = documents.extractive_answer(doc, q)
        ss.doc_chat.append({"q": q, "a": a, "hits": hits})
        st.rerun()


def tool_draft() -> None:
    eng = engine()
    tid = st.selectbox("What do you need to write?", [t.id for t in drafts.TEMPLATES], key="draft_tpl",
                       format_func=lambda i: drafts.BY_ID[i].title)
    t = drafts.BY_ID[tid]
    st.caption(t.use)
    with st.form(f"draft_{tid}"):
        cols = st.columns(2)
        values = {}
        for n, f in enumerate(t.fields):
            col = cols[n % 2]
            values[f.key] = (col.text_area(f.label, placeholder=f.placeholder, key=f"d_{tid}_{f.key}", height=96) if f.long
                             else col.text_input(f.label, placeholder=f.placeholder, key=f"d_{tid}_{f.key}"))
        made = st.form_submit_button("Create draft", icon=":material/edit_document:")
    if made:
        ss[f"draft_text_{tid}"] = drafts.fill(t, values)
        miss = drafts.missing(t, values)
        ss[f"draft_missing_{tid}"] = miss
    text = ss.get(f"draft_text_{tid}")
    if not text:
        empty("Fill in what you know and press Create draft. Blank fields appear in [brackets] so you can complete them later.")
        return
    if ss.get(f"draft_missing_{tid}"):
        st.caption("Still to fill: " + ", ".join(ss[f"draft_missing_{tid}"]))
    edited = st.text_area("Your draft (you can edit it here)", text, height=420, key=f"draft_edit_{tid}")
    c1, c2, _ = st.columns([1, 1.3, 3])
    c1.download_button("Download", edited, file_name=drafts.filename(t), icon=":material/download:")
    if eng.available and c2.button("Polish with AI", key=f"polish_{tid}", icon=":material/auto_awesome:"):
        with st.spinner("Polishing…"):
            try:
                ss[f"draft_text_{tid}"] = llm.generate(eng, prompts.PERSONA, prompts.DRAFT_POLISH.format(draft=edited))
                ss.pop(f"draft_edit_{tid}", None)
                st.rerun()
            except llm.LLMError as err:
                st.error(str(err))
    basis = drafts.legal_basis(t)
    if basis:
        st.markdown("#### Legal basis")
        st.markdown("".join(ui.source_card(b) for b in basis), unsafe_allow_html=True)
    st.caption("This is a starting draft, not legal advice. Check facts and dates before sending.")


SIMPLIFY_SAMPLES = {
    "A bail provision": ("When a person accused of a bailable offence is arrested or detained without warrant and is prepared "
                         "to give bail, such person shall be released on bail; provided that where such person is indigent and "
                         "cannot furnish surety, the officer or Court may, in lieu thereof, discharge him on his executing a bond "
                         "without sureties for his appearance."),
    "A rent clause": ("Notwithstanding anything contained hereinbefore, the Lessee shall forthwith indemnify and hold harmless "
                      "the Lessor against all losses, and the security deposit shall be forfeited in the event the Lessee "
                      "vacates the demised premises before the expiry of the lock-in period of 11 months; provided that the "
                      "Lessee shall not be liable for any force majeure event."),
    "A contract term": ("The parties hereto agree that this Agreement shall be governed by the laws of India and the courts at "
                        "Mumbai shall have exclusive jurisdiction; inter alia, the Employee shall not, for a period of two years "
                        "after termination, engage in any business similar to that of the Company, and any breach thereof shall "
                        "entitle the Company to liquidated damages of Rs. 5,00,000."),
}


def tool_simplify() -> None:
    eng = engine()
    cols = st.columns(len(SIMPLIFY_SAMPLES) + 1, vertical_alignment="center")
    cols[0].caption("Try a sample:")
    for col, (name, text) in zip(cols[1:], SIMPLIFY_SAMPLES.items()):
        if col.button(name, key=f"ss_{name}", width="stretch"):
            ss.simplify_text = text
    text = st.text_area("Legal text", key="simplify_text", height=150, placeholder="Paste a section, clause or paragraph…")
    use_model = st.toggle("Also write a full plain-language rewrite with AI", value=eng.available, disabled=not eng.available,
                          help=None if eng.available else "Turn on the free AI engine in Ask → Settings to enable this")
    if not text.strip():
        empty("Paste text above or pick a sample. Underlined words show a plain meaning when you hover over them.")
        return
    r = simplifier.simplify(text, use_model=use_model, engine=eng)
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("#### Original, with jargon marked")
        st.markdown(f'<div class="lt-original">{r["highlighted"]}</div>', unsafe_allow_html=True)
    with b:
        st.markdown("#### In plain words")
        st.markdown(f'<div class="lt-plain">\n\n{r["plain"]}\n\n</div>', unsafe_allow_html=True)
        facts = []
        if r["deadlines"]:
            facts.append("**Time limits:** " + "; ".join(r["deadlines"]))
        if r["amounts"]:
            facts.append("**Amounts:** " + "; ".join(r["amounts"]))
        if facts:
            st.markdown("  \n".join(facts))
    if r["model_rewrite"]:
        st.markdown("#### AI rewrite")
        st.markdown(r["model_rewrite"])
    elif r["error"]:
        st.caption(r["error"])
    if r["terms"]:
        st.markdown(f"#### {len(r['terms'])} terms explained")
        st.markdown(ui.term_cards(r["terms"]), unsafe_allow_html=True)


def tool_scanner() -> None:
    eng = engine()
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    up = c1.file_uploader("Rent agreement or contract (PDF or text)", type=["pdf", "txt", "md"], key="scan_up")
    if c2.button("Load a sample rent agreement", key="sample_rent", icon=":material/description:"):
        ss.scan_text = scanner.SAMPLE
    text = ""
    if up is not None:
        text = scanner.read_upload(up.name, up.getvalue())
        if not text.strip():
            st.error("No text could be read from this file. If it's a scanned image, paste the text instead.")
    pasted = st.text_area("Or paste the agreement text", key="scan_text", height=160)
    text = text or pasted
    if not text.strip():
        empty("Add a file or paste text to check it. LAWTRACE marks risky clauses, explains why, and links the law behind each concern.")
        return
    r = scanner.scan(text)
    a, b = st.columns([1, 2.3], gap="large")
    with a:
        st.markdown(ui.score_dial(r["score"], r["verdict"]), unsafe_allow_html=True)
        st.metric("Clauses flagged", len(r["flags"]))
        if r["rent"]:
            st.metric("Monthly rent found", f"₹{r['rent']:,}")
        if r["deposit_months"]:
            st.metric("Deposit", f"{r['deposit_months']:g} months' rent")
    with b:
        if not r["flags"]:
            st.success("No risky patterns found. Still read every clause before you sign.")
        st.markdown("".join(ui.flag_card(f) for f in r["flags"]), unsafe_allow_html=True)
        if eng.available and r["flags"] and st.button("Suggest fairer wording with AI", key="negotiate", icon=":material/auto_awesome:"):
            flags = "\n".join(f"- {f.rule}: {f.clause}" for f in r["flags"])
            with st.spinner("Drafting suggestions…"):
                try:
                    st.markdown(llm.generate(eng, "You help tenants negotiate fair agreements in India.",
                                             prompts.SCAN.format(flags=flags, doc=text[:6000], language="English")))
                except llm.LLMError as err:
                    st.error(str(err))
    report = [f"# LAWTRACE clause check\n\nFairness score: {r['score']}/100, {r['verdict']}\n"]
    for f in r["flags"]:
        report.append(f"## {f.rule} ({f.severity})\n> {f.clause}\n\n{f.why}\n")
    report.append("\n_Information, not legal advice._")
    st.download_button("Download this report", "\n".join(report), file_name="lawtrace-clause-check.md", icon=":material/download:")


# ─────────────────────────────── Study ───────────────────────────────
def page_study() -> None:
    st.markdown(ui.pagehead("Study", "Quick self-tests and your saved notes."), unsafe_allow_html=True)
    t = st.tabs(["Practice quiz", f"Notebook ({len(ss.notebook)})"])
    with t[0]:
        study_quiz()
    with t[1]:
        study_notebook()


def study_quiz() -> None:
    c1, c2, c3 = st.columns([1, 2, 1], vertical_alignment="bottom")
    n = c1.select_slider("Questions", [5, 8, 10, 15], value=8, key="quiz_n")
    kinds = {"Old → new": "convert", "Case law": "case", "Maxims": "maxim", "Bare acts": "section"}
    chosen = c2.multiselect("Topics", list(kinds), default=list(kinds), key="quiz_topics")
    if c3.button("New set", key="newset", width="stretch", icon=":material/refresh:"):
        ss.quiz_seed = random.randint(0, 10_000)
    if not chosen:
        empty("Pick at least one topic.")
        return
    qs = study.quiz(n, seed=ss.quiz_seed, topics=tuple(kinds[c] for c in chosen))
    with st.form(f"quiz_{ss.quiz_seed}_{n}_{'-'.join(chosen)}"):
        picks = []
        for i, q in enumerate(qs, 1):
            st.markdown(f"**{i}. {q['q']}**  \n<span class='lt-tag'>{q['kind']}</span>", unsafe_allow_html=True)
            picks.append(st.radio(f"q{i}", q["options"], index=None, key=f"r_{ss.quiz_seed}_{i}", label_visibility="collapsed"))
        done = st.form_submit_button("Check my answers")
    if done:
        right = sum(p == q["answer"] for p, q in zip(picks, qs))
        st.markdown(f'<div class="lt-score">{right} / {len(qs)}</div>', unsafe_allow_html=True)
        for i, (p, q) in enumerate(zip(picks, qs), 1):
            ok = p == q["answer"]
            st.markdown(f"{':material/check_circle:' if ok else ':material/cancel:'} **{i}.** {'Correct' if ok else 'Answer: ' + q['answer']}")
            st.markdown(f"<div class='lt-explain'>{q['explain']}</div>", unsafe_allow_html=True)


def study_notebook() -> None:
    if not ss.notebook:
        empty("Your notebook is empty. Press Save under any answer or guide to keep it here, then export everything as one file.")
        return
    for n, note in enumerate(ss.notebook):
        with st.expander(note["title"], icon=":material/bookmark:"):
            st.caption(f"{note['source']}, saved {note['time']}")
            st.markdown(note["body"])
            if st.button("Remove", key=f"rm_note_{n}", icon=":material/delete:"):
                ss.notebook.pop(n)
                st.rerun()
    md = "# My LAWTRACE notebook\n\n" + "\n\n---\n\n".join(f"## {x['title']}\n*{x['source']}, {x['time']}*\n\n{x['body']}" for x in ss.notebook)
    c1, c2, _ = st.columns([1.2, 1, 3])
    c1.download_button("Export notebook", md, file_name="lawtrace-notebook.md", icon=":material/download:")
    if c2.button("Clear all", key="clear_notes", icon=":material/delete_sweep:"):
        ss.notebook = []
        st.rerun()
    st.caption("Notes last for this browser session. Export them to keep a copy.")


# ─────────────────────────────── About ───────────────────────────────
def page_about() -> None:
    st.markdown(ui.pagehead("About LAWTRACE", "Founded and created by Himaksh Sharma: a one-place study and research companion for Indian law."),
                unsafe_allow_html=True)
    t = st.tabs(["How it works", "Evaluation lab", "Data & sources", "AI engine setup"])
    with t[0]:
        about_how()
    with t[1]:
        about_lab()
    with t[2]:
        about_data()
    with t[3]:
        about_engine()


def about_how() -> None:
    idx = warm_index()
    st.markdown("LAWTRACE is a **retrieval-augmented generation (RAG)** system. It searches its law library first and answers "
                "only from what it finds, citing every source. For everyday questions that aren't about law, it hands over to a "
                "general AI engine (free, no key needed), or to Wikipedia when the engine is off or busy.")
    st.markdown(ui.pipeline(), unsafe_allow_html=True)
    s = knowledge.stats()
    c = st.columns(4)
    c[0].metric("Acts", s["acts"])
    c[1].metric("Searchable documents", sum(s[k] for k in knowledge.DOC_TYPES))
    c[2].metric("Step-by-step guides", s["guide"])
    c[3].metric("Old → new mappings", s["conversions"])
    eng = engine()
    st.markdown(f"""
- **Retrievers:** {", ".join(idx.retriever_names)}, merged by weighted reciprocal rank fusion and reranked
- **Understanding:** small-talk detection, follow-up resolution with conversation memory, Hindi and Hinglish bridge, everyday-to-legal term expansion, question-type detection
- **Answer engine:** {eng.label}
- **Safety rails:** answers legal questions only from retrieved sources, says when the library doesn't cover something, checks every citation an AI answer gives against the retrieved set, and responds to crisis language with helplines
""")


def about_lab() -> None:
    res = ROOT / "evaluation" / "results.json"
    if not res.exists():
        empty("Run python -m evaluation.run_eval to generate evaluation results.")
        return
    m = json.loads(res.read_text())
    if "ablation" not in m:
        empty("These results come from an older evaluation. Run python -m evaluation.run_eval again.")
        return
    split = st.segmented_control("Question set", ["test", "dev"], default="test", key="lab_split",
                                 format_func=lambda s: "Held-out test" if s == "test" else "Development")
    split = split or "test"
    a, r = m[split]["answer"], m["routing"][split]
    c = st.columns(4)
    c[0].metric("Right source first (Hit@1)", f"{a['hit@1']:.0%}")
    c[1].metric("In the top 5 (Hit@5)", f"{a['hit@5']:.0%}")
    c[2].metric("Mean reciprocal rank", f"{a['mrr']:.2f}")
    c[3].metric("Routing accuracy", f"{r['accuracy']:.0%}")
    st.markdown("#### How each retrieval setup performs")
    st.caption(f"Share of {'held-out test' if split == 'test' else 'development'} questions where the right source came first (Hit@1), on a 0–100% scale. "
               f"Each row adds or swaps one part of the pipeline. 95% confidence interval for the full system: "
               f"{a['hit@1_ci'][0]:.0%}–{a['hit@1_ci'][1]:.0%}, so rows inside that range are statistically tied.")
    st.markdown(ui.ablation_bars(m["ablation"], split), unsafe_allow_html=True)
    with st.expander("Table view", icon=":material/table_chart:"):
        st.markdown(ui.ablation_table(m["ablation"], split), unsafe_allow_html=True)
    st.caption(f"{a['n']} legal questions plus {r['n'] - a['n']} small-talk and general questions. Strict Hit@1 (exact document only): "
               f"{m[split]['strict']['hit@1']:.0%}. {m['notes']} Generated {m.get('generated', '')}.")


def about_data() -> None:
    st.markdown(ui.act_cards(), unsafe_allow_html=True)
    st.markdown("""
#### Adding the full text of more acts
1. Download bare-act PDFs from [India Code](https://www.indiacode.nic.in/) into `data/raw/`, named like `Bharatiya Nyaya Sanhita__2023.pdf`.
2. Run `python -m lawtrace.ingestion.chunker --input data/raw --output data/processed/chunks.jsonl`.
3. Restart the app. The new sections are searchable and cited like the built-in ones.

The built-in provisions are study summaries written for LAWTRACE, not the official wording. Laws change; always confirm with the official text.
""")


def about_engine() -> None:
    eng = engine()
    st.markdown(ui.engine_status(eng.label, eng.available), unsafe_allow_html=True)
    st.markdown("""
**Nothing to set up.** LAWTRACE's AI engine works out of the box, with no key, account or payment:

| Step | What answers |
|---|---|
| 1 | **OVHcloud AI Endpoints** (EU, GDPR): open models such as Mistral Small 3.2, GPT-OSS 120B and DeepSeek V4.1 Flash, on their free anonymous tier. LAWTRACE rotates between models to stay within the free limits. |
| 2 | **Pollinations**, a free open-source AI service, if OVHcloud is busy. |
| 3 | **LAWTRACE's own offline engine** (and Wikipedia for general questions) if both are busy. Legal answers never depend on the AI being up. |

Legal answers are always grounded: the AI only sees the provisions LAWTRACE retrieved and must cite them, and any citation
outside that set is flagged. Free services have rate limits and no uptime guarantee, which is why the offline engine is always there.

**Privacy:** with the free engine on, your question and the matching law text are sent to the service that writes the reply.
Turn it off in **Ask → Settings** to keep everything inside LAWTRACE.

**Optional, for higher limits:** a site owner can add `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENROUTER_API_KEY` under
**share.streamlit.io → app → ⋮ → Settings → Secrets**, or a visitor can paste their own key in **Ask → Settings** for one session.
Neither is needed.
""")


ROUTES = {"Ask": page_ask, "Library": page_library, "Tools": page_tools, "Study": page_study, "About": page_about}

if not ss.entered:
    gate()
else:
    warm_index()
    ROUTES[shell()]()
