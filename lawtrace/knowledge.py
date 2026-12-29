"""The LAWTRACE knowledge base.

Everything the assistant can retrieve is a *document* with a type:

    section  – a provision of an Act (curated summary, or full text you ingested from a PDF)
    guide    – a step-by-step guide for an everyday legal problem
    concept  – an explainer for a legal doctrine or distinction
    case     – a landmark judgment
    maxim    – a Latin maxim
    term     – a glossary term

`chunks()` returns sections only (used by the bare-acts browser and the converter);
`docs()` returns every document and is what the retriever indexes.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .config import DATA_DIR, PROCESSED_DIR

SECTION_FILES = ("sections.json", "sections_core_more.json", "sections_new_acts.json")
DOC_TYPES = ("section", "guide", "concept", "case", "maxim", "term")
TYPE_LABELS = {"section": "Law", "guide": "Guide", "concept": "Concept", "case": "Case", "maxim": "Maxim", "term": "Term"}


def _load(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def slug(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


@lru_cache(maxsize=1)
def acts() -> dict[str, dict]:
    return {a["short"]: a for a in _load("acts.json")}


@lru_cache(maxsize=1)
def chunks() -> list[dict]:
    """All sections: bundled summaries plus any chunks.jsonl you ingested."""
    out, seen = [], set()
    for fname in SECTION_FILES:
        if not (DATA_DIR / fname).exists():
            continue
        for s in _load(fname):
            a = acts()[s["act"]]
            cid = f"{s['act']}-{s['sec']}"
            if cid in seen:
                continue
            seen.add(cid)
            out.append({
                "id": cid, "type": "section", "act": s["act"], "act_name": a["name"], "year": a["year"],
                "unit": a["unit"], "category": a.get("category", ""), "section": s["sec"], "title": s["title"],
                "text": s["text"], "plain": s["plain"], "keywords": s.get("kw", ""),
                "source_url": a["url"], "origin": "curated",
            })
    extra = PROCESSED_DIR / "chunks.jsonl"
    if extra.exists():
        for line in extra.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            c = json.loads(line)
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            c.setdefault("plain", "")
            c.setdefault("keywords", "")
            c.setdefault("act", c.get("act_name", "Act"))
            c.setdefault("unit", "Section")
            c.update(type="section", origin="ingested")
            out.append(c)
    return out


@lru_cache(maxsize=1)
def guides() -> list[dict]:
    return _load("guides.json")


@lru_cache(maxsize=1)
def concepts() -> list[dict]:
    return _load("concepts.json")


@lru_cache(maxsize=1)
def conversions() -> list[dict]:
    return _load("conversions.json")


@lru_cache(maxsize=1)
def cases() -> list[dict]:
    return sorted(_load("cases.json"), key=lambda c: c["year"])


@lru_cache(maxsize=1)
def maxims() -> list[dict]:
    return _load("maxims.json")


@lru_cache(maxsize=1)
def glossary() -> dict[str, list[str]]:
    return _load("glossary.json")


@lru_cache(maxsize=1)
def docs() -> list[dict]:
    """Every retrievable document, of all types."""
    out = list(chunks())
    section_ids = {c["id"] for c in out}
    for g in guides():
        out.append({
            "id": f"guide:{g['id']}", "type": "guide", "title": g["title"], "plain": g["summary"],
            "text": " ".join(g["steps"]), "steps": g["steps"], "refs": g.get("refs", []),
            "helplines": g.get("helplines", []), "keywords": g.get("kw", ""), "origin": "curated",
        })
    for c in concepts():
        out.append({
            "id": f"concept:{c['id']}", "type": "concept", "title": c["title"], "plain": c["body"].split(". ")[0] + ".",
            "text": c["body"], "refs": c.get("refs", []), "keywords": c.get("kw", ""), "origin": "curated",
        })
    for c in cases():
        arts = " ".join(f"article {a}" for a in c["articles"])
        out.append({
            "id": f"case:{slug(c['name'])}", "type": "case", "title": f"{c['name']} ({c['year']})", "name": c["name"],
            "year": c["year"], "area": c["area"], "plain": c["why"], "text": f"{c['facts']} Held: {c['held']}",
            "facts": c["facts"], "held": c["held"], "why": c["why"], "articles": c["articles"],
            "refs": [f"Constitution-{a}" for a in c["articles"] if f"Constitution-{a}" in section_ids], "keywords": f"{c['area']} case judgment {arts}",
            "origin": "curated",
        })
    for m in maxims():
        out.append({
            "id": f"maxim:{slug(m['term'])}", "type": "maxim", "title": m["term"], "plain": m["meaning"],
            "text": m["use"], "refs": [], "keywords": "maxim latin meaning", "origin": "curated",
        })
    for term, (plain, meaning) in glossary().items():
        out.append({
            "id": f"term:{slug(term)}", "type": "term", "title": term, "plain": meaning,
            "text": f"{term} means {plain}. {meaning}", "refs": [], "keywords": "meaning definition legal term",
            "origin": "curated",
        })
    return out


@lru_cache(maxsize=1)
def by_id() -> dict[str, dict]:
    return {d["id"]: d for d in docs()}


def cite(d: dict) -> str:
    """Short human label: 'BNSS s. 173', 'Constitution Art. 21', 'CPC Order 39 Rules 1-2', 'Guide: …'."""
    t = d.get("type", "section")
    if t == "section":
        sec = str(d["section"])
        if sec.startswith("Order") or sec == "Schedule":
            return f"{d['act']} {sec}"
        unit = "Art." if d.get("unit") == "Article" else "s."
        return f"{d['act']} {unit} {sec}"
    if t == "case":
        return f"{d['name']} ({d['year']})"
    return f"{TYPE_LABELS[t]}: {d['title']}"


def bracket(d: dict) -> str:
    """Citation in the bracket form the assistant uses inline: [BNSS, Section 173]."""
    if d.get("type", "section") != "section":
        return f"[{cite(d)}]"
    sec = str(d["section"])
    if sec.startswith("Order") or sec == "Schedule":
        return f"[{d['act']}, {sec}]"
    return f"[{d['act']}, {'Article' if d.get('unit') == 'Article' else 'Section'} {sec}]"


def stats() -> dict:
    counts = {t: 0 for t in DOC_TYPES}
    for d in docs():
        counts[d["type"]] += 1
    counts["acts"] = len(acts())
    counts["conversions"] = len(conversions())
    return counts
