import json
from pathlib import Path

import pytest

from lawtrace import conversation, knowledge
from lawtrace.generation import ask, respond, verify_citations
from lawtrace.generation import llm, web
from lawtrace.ingestion.chunker import chunk_text
from lawtrace.retrieval import ABLATIONS, get_index, references, retrieve, search
from lawtrace.tools import documents, drafts, scanner, simplifier, study

ROOT = Path(__file__).resolve().parent.parent
OFFLINE = llm.Engine("offline")

SAMPLE_QUERIES = [
    ("What is the punishment for murder?", "BNS-103"),
    ("How do I file an FIR online?", "BNSS-173"),
    ("How many days does the PIO have to reply to RTI?", "RTI-7"),
    ("Are WhatsApp chats admissible as evidence?", "BSA-63"),
    ("Is a non-compete clause valid?", "ICA-27"),
]


# ── knowledge base ─────────────────────────────────────────────────────────────
def test_corpus_size_and_unique_ids():
    s = knowledge.stats()
    assert s["acts"] >= 29 and s["section"] >= 300 and s["guide"] >= 20 and s["concept"] >= 30
    ids = [d["id"] for d in knowledge.docs()]
    assert len(ids) == len(set(ids))
    assert all(d["plain"] and d["text"] for d in knowledge.chunks() if d["origin"] == "curated")


def test_every_reference_resolves():
    ids = set(knowledge.by_id())
    for d in knowledge.docs():
        for r in d.get("refs", []):
            assert r in ids, (d["id"], r)
    for item in json.loads((ROOT / "evaluation" / "eval_set.json").read_text()):
        for x in item["expected"]:
            assert x in ids, (item["q"], x)


def test_every_conversion_target_exists():
    for r in knowledge.conversions():
        if r["new_sec"] == "—":
            continue
        base = r["new_sec"].split("–")[0].split("(")[0]
        assert any(c["act"] == r["new"] and str(c["section"]).split("(")[0] == base for c in knowledge.chunks()), r


# ── retrieval ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("q,expected", SAMPLE_QUERIES)
def test_retrieve_top5(q, expected):
    res = retrieve(q, k=5)
    ids = {d["id"] for d in res} | {r for d in res for r in d.get("refs", [])}
    assert expected in ids


def test_result_shape_and_metadata():
    res = retrieve("anticipatory bail", k=5)
    for key in ("id", "type", "title", "citation", "score", "lane_ranks"):
        assert key in res[0]
    assert "BNSS-482" in {d["id"] for d in res} | {r for d in res for r in d.get("refs", [])}


def test_act_filter_limits_results():
    res = retrieve("appeal", k=5, act_filter="RTI")
    assert res and all(r["act"] == "RTI" for r in res)


def test_old_law_and_bare_references():
    assert references("what is IPC 498A now")[0] == ["BNS-85"]
    assert references("section 438 of crpc")[0] == ["BNSS-482"]
    ids, notes = references("IPC 377")
    assert ids == [] and "no equivalent" in notes[0]
    ids, notes = references("what is section 144")
    assert ids == ["BNSS-163"] and notes[0].startswith("Assuming")
    assert references("my wife filed a false 498A case")[0] == ["BNS-85"]
    assert references("Article 21A")[0] == ["Constitution-21A"]


def test_lay_language_reaches_the_right_guide():
    for q, gid in [("my boss is not paying my salary", "guide:salary"), ("someone hacked my instagram", "guide:hacked"),
                   ("my cheque bounced", "guide:cheque"), ("lost money in upi fraud", "guide:cyberfraud")]:
        assert search(q, k=3)[0][0]["id"] == gid, q


def test_hindi_query():
    res, trace = search("अग्रिम जमानत कैसे मिलती है?")
    assert trace["lang"] == "hi"
    assert "BNSS-482" in {d["id"] for d in res} | {r for d in res for r in d.get("refs", [])}


def test_ablation_configs_all_run():
    for cfg in ABLATIONS.values():
        res, trace = search("punishment for theft", k=3, config=cfg)
        assert res and trace["config"] == cfg.name


# ── conversation ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,kind", [("hi", "greeting"), ("Hello there!", "greeting"), ("thank you so much", "thanks"),
                                       ("who made this app", "creator"), ("what can you do?", "capabilities"), ("bye", "bye")])
def test_smalltalk(text, kind):
    assert conversation.smalltalk_kind(text) == kind


def test_smalltalk_does_not_swallow_questions():
    assert conversation.smalltalk_kind("hi, can police arrest me without a warrant?") is None
    assert respond("hi, can police arrest me without a warrant?", engine=OFFLINE).route == "legal"


def test_crisis_language_gets_helplines():
    t = respond("I want to end my life", engine=OFFLINE)
    assert t.route == "crisis" and "14416" in t.text


def test_utilities():
    assert "300" in conversation.utility_answer("what is 15% of 2000")
    assert "144" in conversation.utility_answer("12*12")
    assert conversation.utility_answer("what is the time limit to file a consumer complaint?") is None


def test_followup_resolution():
    idf = get_index().bm25.idf
    hist = [{"role": "user", "content": "what is stalking?"}]
    assert conversation.resolve("what is the punishment for it?", hist, idf).followup
    assert not conversation.resolve("what is the punishment for murder", hist, idf).followup
    assert not conversation.resolve("is it legal to record a phone call?", hist, idf).followup
    t = respond("what is the punishment for it?", hist, engine=OFFLINE)
    assert t.results[0]["id"] == "BNS-78" and "Punishment" in t.text


def test_routing_general_vs_legal():
    assert respond("what is the capital of japan", engine=OFFLINE).route == "general"
    assert respond("who is the prime minister of india", engine=OFFLINE).route == "general"
    assert respond("what is common intention?", engine=OFFLINE).route == "legal"
    assert respond("explain kesavananda bharati case", engine=OFFLINE).route == "legal"


# ── answers ────────────────────────────────────────────────────────────────────
def test_offline_answer_cites_sections():
    out = ask("IPC 302 punishment", exam=True, engine=OFFLINE)
    assert "[BNS, Section 103]" in out["answer"] and "IPC 302" in out["answer"]


def test_guide_answer_has_steps_and_helplines():
    out = ask("I lost money in an online fraud", engine=OFFLINE)
    assert "### What you can do" in out["answer"] and "1930" in out["answer"]


def test_citation_verifier_catches_invented_sections():
    ctx = retrieve("murder punishment", k=3)
    assert verify_citations("Murder is punished [BNS, Section 103].", ctx) == []
    assert verify_citations("See [BNS, Section 999].", ctx) == ["BNS, Section 999"]


def test_ai_engine_path_streams_and_verifies(monkeypatch):
    def fake_stream(engine, system, prompt, temperature=0.3, meta=None):
        assert "CONTEXT" in prompt and "BNS" in prompt
        yield "Murder is punished with death or life imprisonment [BNS, Section 103]. "
        yield "See also [BNS, Section 999]."

    monkeypatch.setattr(llm, "stream", fake_stream)
    t = respond("punishment for murder", engine=llm.Engine("gemini", "test-model", "AIzaTEST"), stream=True)
    text = "".join(t.stream)
    assert "Section 103" in text and t.unverified == ["BNS, Section 999"]


def test_ai_engine_failure_falls_back(monkeypatch):
    def broken(engine, system, prompt, temperature=0.3, meta=None):
        raise llm.LLMError("The AI engine rejected the API key.")
        yield  # pragma: no cover

    monkeypatch.setattr(llm, "stream", broken)
    t = respond("punishment for murder", engine=llm.Engine("gemini", "m", "AIzaBAD"))
    assert t.error and "[BNS, Section 103]" in t.text


def test_general_question_uses_engine(monkeypatch):
    monkeypatch.setattr(llm, "stream", lambda *a, **k: iter(["Tokyo is the capital of Japan."]))
    t = respond("what is the capital of japan", engine=llm.Engine("groq", "m", "gsk_x", "https://example"))
    assert t.route == "general" and "Tokyo" in t.text


def test_provider_detection_and_engine_resolution():
    assert llm.detect_provider("AIzaXYZ") == "gemini"
    assert llm.detect_provider("gsk_abc") == "groq"
    assert llm.detect_provider("sk-or-v1-abc") == "openrouter"
    assert llm.detect_provider("hello") == "unknown"
    assert llm.resolve_engine("gsk_abc").provider == "groq"
    assert llm.resolve_engine("AIzaXYZ").source == "session"
    assert not llm.resolve_engine(None).available


def test_wikipedia_parser():
    v2 = {"query": {"pages": [
        {"index": 2, "title": "Prime minister", "extract": "A prime minister is a head of government.", "fullurl": "https://en.wikipedia.org/wiki/Prime_minister"},
        {"index": 1, "title": "Prime Minister of India", "extract": "The prime minister of India is the head of government of the Republic of India.", "fullurl": "https://en.wikipedia.org/wiki/Prime_Minister_of_India"}]}}
    got = web.parse(v2, "who is the prime minister of india")
    assert got["title"] == "Prime Minister of India"
    v1 = {"query": {"pages": {"1": {"index": 1, "title": "Rain", "extract": "Rain is water droplets that have condensed."}}}}
    assert web.parse(v1, "what is rain")["url"].endswith("/Rain")
    assert web.parse({"query": {"pages": []}}, "anything") is None


# ── tools ──────────────────────────────────────────────────────────────────────
def test_scanner_flags_unfair_sample():
    r = scanner.scan(scanner.SAMPLE)
    rules = {f.rule for f in r["flags"]}
    assert {"Whole deposit can be forfeited", "Owner can enter without notice"} <= rules
    assert r["deposit_months"] == 6.0 and r["score"] < 50


def test_scanner_balanced_agreement_scores_high():
    text = ("The tenancy is for 11 months. The monthly rent is Rs. 15,000. The security deposit is Rs. 30,000, "
            "refundable on vacating after deducting unpaid dues. The owner may enter after 24 hours' written notice. "
            "Either party may terminate with one month's written notice.")
    assert scanner.scan(text)["score"] >= 80


def test_simplifier_offline():
    r = simplifier.simplify("Notwithstanding anything herein, the lessee shall forthwith pay rent within 30 days; "
                            "provided that no penalty exceeding Rs. 5,000 is levied.", use_model=False, engine=OFFLINE)
    assert {"notwithstanding", "lessee", "forthwith"} <= {t[0] for t in r["terms"]}
    assert "must" in r["plain"] and "But" in r["plain"] and r["deadlines"] and r["amounts"]


def test_converter_and_quiz():
    assert study.convert("302")[0]["new_sec"] == "103"
    assert study.convert("bnss 482")[0]["old_sec"] == "438"
    a, b = study.quiz(8, seed=7), study.quiz(8, seed=7)
    assert a == b and len(a) == 8 and all(q["answer"] in q["options"] and len(set(q["options"])) == 4 for q in a)


def test_document_chat():
    d = documents.build(documents.SAMPLE_NAME, documents.SAMPLE_TEXT.encode())
    answer, hits = documents.extractive_answer(d, "what did the court hold about article 21?")
    assert "[p. 1]" in answer and "Article 21" in answer and hits
    s = documents.summary(d)
    assert "Article 21" in s["articles"] and s["key_points"] and "Section 10(3)(c) of the Passports Act" in s["sections"]


def test_drafts_fill_every_template():
    for t in drafts.TEMPLATES:
        text = drafts.fill(t, {})
        assert "[" in text and drafts.legal_basis(t)
    t = drafts.BY_ID["rti"]
    out = drafts.fill(t, {"questions": "Copy of work order\nAmount spent", "office": "PIO, Shimla"})
    assert "1. Copy of work order" in out and "2. Amount spent" in out


def test_chunker_splits_by_section():
    page = ("CHAPTER I\nPRELIMINARY\n1. Short title and commencement.—(1) This Act may be called the Test Act.\n"
            "2. Definitions.—In this Act, unless the context otherwise requires, words have meanings.\n"
            "CHAPTER II\n3. Punishment for testing.—Whoever tests shall be punished with fine.\n")
    cs = chunk_text([page], "Test Act", 2024, short="TA")
    assert [c["section"] for c in cs] == ["1", "2", "3"] and cs[2]["chapter"] == "II" and cs[0]["id"] == "TA-1"


# ── evaluation bar ─────────────────────────────────────────────────────────────
def test_evaluation_meets_bar():
    from evaluation.run_eval import load, retrieval_metrics, routing_metrics

    test = load("test")
    m = retrieval_metrics(test, ABLATIONS["LAWTRACE v2 (full)"])["answer"]
    assert m["hit@5"] >= 0.9 and m["mrr"] >= 0.75
    assert routing_metrics(test)["accuracy"] >= 0.9
