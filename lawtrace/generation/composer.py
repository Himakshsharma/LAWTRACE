"""Offline answer composition: readable, cited answers built only from retrieved documents."""
from __future__ import annotations

import re

from .. import knowledge

LEGAL_AID = "For advice on your own situation, free legal aid is available on the NALSA helpline **15100**."


def old_equivalent(d: dict) -> str | None:
    if d.get("type") != "section":
        return None
    for r in knowledge.conversions():
        if r["new"] == d["act"] and r["new_sec"] != "—" and r["new_sec"].split("(")[0] == str(d["section"]).split("(")[0]:
            return f"{r['old']} {r['old_sec']}"
    return None


def related_cases(d: dict) -> list[dict]:
    if d.get("type") != "section":
        return []
    out = []
    olds = {f"Section {s.strip()}" for r in knowledge.conversions()
            if r["new"] == d["act"] and r["new_sec"].split("(")[0] == str(d["section"]).split("(")[0]
            for s in re.split(r"[/,]", r["old_sec"])}
    for case in knowledge.cases():
        blob = f"{case['held']} {case['why']} {case['facts']}"
        if d["act"] == "Constitution" and str(d["section"]) in case["articles"]:
            out.append(case)
        elif f"{d['act']} Section {str(d['section']).split('(')[0]}" in blob or any(o in blob for o in olds):
            out.append(case)
    return out[:3]


def _first_sentences(text: str, n: int = 2) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text)[:n])


def _pick(results: list[dict], limit: int = 3) -> list[dict]:
    if not results:
        return []
    top = results[0]["score"]
    keep = [r for r in results if r["score"] >= 0.8 * top or r.get("referenced")]
    return keep[:limit]


def _law_lines(docs: list[dict]) -> list[str]:
    lines = []
    for d in docs:
        if d.get("type") == "section":
            lines.append(f"- {d['plain']} **{knowledge.bracket(d)}**")
        elif d.get("type") == "concept":
            lines.append(f"- {d['plain']} **{knowledge.bracket(d)}**")
    return lines


_PUNISH = re.compile(r"\b(punish\w*|imprisonment|fine of|fine up to|fine not|jail|years?\b)", re.I)


def punishment(text: str) -> str:
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if _PUNISH.search(s) and re.search(r"punish|imprison|fine", s, re.I))


def _section_answer(picks: list[dict], exam: bool, kind: str = "general") -> list[str]:
    lines = []
    lead = picks[0]
    lines.append(f"{lead['plain']} **{knowledge.bracket(lead)}**")
    if kind == "penalty":
        p = punishment(lead["text"])
        if p:
            lines.append(f"\n**Punishment:** {p}")
    others = [p for p in picks[1:] if p["type"] == "section"]
    if others:
        lines.append("\n### Related provisions")
        lines += _law_lines(others)
    if exam:
        lines.append("\n### Exam notes")
        for p in [lead] + others:
            lines.append(f"\n**{p['citation']}: {p['title']}**\n")
            lines.append(f"- *Provision:* {_first_sentences(p['text'], 3)}")
            oe = old_equivalent(p)
            if oe:
                lines.append(f"- *Old law equivalent:* {oe}")
            cs = related_cases(p)
            if cs:
                lines.append("- *Cases to cite:* " + "; ".join(f"{c['name']} ({c['year']})" for c in cs))
    return lines


def _guide_answer(guide: dict, picks: list[dict]) -> list[str]:
    lines = [guide["plain"], "", "### What you can do"]
    lines += [f"{n}. {s}" for n, s in enumerate(guide["steps"], 1)]
    if guide.get("helplines"):
        lines.append("\n**Helplines and portals:** " + " · ".join(guide["helplines"]))
    refs = [knowledge.by_id()[r] for r in guide.get("refs", []) if r in knowledge.by_id()][:4]
    extra = [p for p in picks if p["type"] == "section" and p["id"] not in {r["id"] for r in refs}][:1]
    law = _law_lines(refs + extra)
    if law:
        lines.append("\n### The law behind this")
        lines += law
    lines.append(f"\n*Source: {knowledge.bracket(guide)}*")
    return lines


def _concept_answer(d: dict) -> list[str]:
    lines = [f"{d['text']} **{knowledge.bracket(d)}**"]
    refs = [knowledge.by_id()[r] for r in d.get("refs", []) if r in knowledge.by_id()][:3]
    law = _law_lines(refs)
    if law:
        lines.append("\n### Related provisions")
        lines += law
    return lines


def _case_answer(d: dict) -> list[str]:
    return [f"**{d['name']} ({d['year']})**: {d['why']}", "", f"**Facts:** {d['facts']}", "", f"**Held:** {d['held']}",
            f"\n*Source: {knowledge.bracket(d)}*"]


def _maxim_term_answer(d: dict) -> list[str]:
    if d["type"] == "maxim":
        return [f"**{d['title']}** means *“{d['plain']}”*", "", f"{d['text']} **{knowledge.bracket(d)}**"]
    return [f"**{d['title'].capitalize()}**: {d['plain']} **{knowledge.bracket(d)}**"]


def compose(results: list[dict], trace: dict, route: str, exam: bool = False, engine_available: bool = False) -> str:
    if not results:
        return no_match(engine_available)
    picks = _pick(results)
    top = results[0]
    kind = trace.get("kind", "general")
    lines: list[str] = []
    if route == "partial":
        lines.append("I don't have a provision that answers this exactly, but this is the closest I found:\n")
    for n in trace.get("conversions", []):
        lines.append(f"> {n}\n")
    guide = next((r for r in results[:2] if r["type"] == "guide"), None)
    if top["type"] == "guide" or (guide and kind in ("procedural", "general") and not top.get("referenced")):
        lines += _guide_answer(guide or top, picks)
    elif top["type"] == "concept":
        lines += _concept_answer(top)
    elif top["type"] == "case":
        lines += _case_answer(top)
    elif top["type"] in ("maxim", "term"):
        lines += _maxim_term_answer(top)
        concept = next((r for r in results[1:4] if r["type"] == "concept"), None)
        if concept:
            lines += ["", f"{concept['text']} **{knowledge.bracket(concept)}**"]
    else:
        lines += _section_answer([p for p in picks if p["type"] == "section"] or [top], exam, kind)
    if route == "partial":
        tip = " or turn on the free AI engine in Settings for a broader answer" if not engine_available else ""
        lines.append(f"\nIf this isn't what you meant, try adding what happened and what you want to do{tip}. {LEGAL_AID}")
    return "\n".join(lines).strip()


def no_match(engine_available: bool) -> str:
    tip = "" if engine_available else " Turning on the free AI engine in Settings lets me answer more broadly."
    return ("I couldn't find this in the LAWTRACE law library. Try describing what happened and what you want to do, "
            f"for example *\"my employer hasn't paid my salary for two months\"*.{tip} {LEGAL_AID}")


def general_offline(question: str, wiki: dict | None, task_request: bool, busy: bool = False) -> str:
    """Answer a non-legal question without the AI engine: Wikipedia if it knows, otherwise an honest note.

    busy=True means the AI engine is on but couldn't answer just now; otherwise it is switched off.
    """
    if wiki:
        return (f"{wiki['extract']}\n\n*From Wikipedia: [{wiki['title']}]({wiki['url']})*\n\n"
                "I'm a law assistant, so for anything legal I can give you exact sections. Ask away.")
    fix = ("Please try again in a minute." if busy else
           "Turn on **Free AI engine** in **Settings** (no key or sign-up needed) and I can help with this too.")
    if task_request:
        return (f"That's a creative or general task, which needs the AI engine. {fix}\n\nMeanwhile, I can answer legal "
                "questions, simplify clauses, draft letters like an RTI application, or read your PDFs.")
    return (f"That's outside my law library, and I couldn't find a reliable answer for it right now. {fix}\n\n"
            "For anything about Indian law, ask me directly; I'll cite the exact section.")


def followups(results: list[dict], trace: dict, route: str) -> list[str]:
    if route not in ("legal", "partial") or not results:
        return []
    out: list[str] = []
    top = results[0]
    if top["type"] == "section":
        guide = next((g for g in knowledge.guides() if top["id"] in g.get("refs", [])), None)
        if guide and trace.get("kind") != "procedural":
            out.append(guide["title"])
        if not trace.get("conversions") and old_equivalent(top):
            out.append(f"What was {top['citation']} under the old law?")
    floor = 0.55 * top["score"]
    for d in results[1:5]:
        if d["score"] < floor:
            continue
        if d["type"] == "section":
            out.append(f"Explain {d['citation']}")
        elif d["type"] == "guide":
            out.append(d["title"])
        elif d["type"] == "concept":
            out.append(f"Explain: {d['title']}")
        elif d["type"] == "case":
            out.append(f"Tell me about {d['name']}")
    seen, uniq = set(), []
    for o in out:
        if o.lower() not in seen:
            seen.add(o.lower())
            uniq.append(o)
    return uniq[:3]


STARTERS = [
    "My landlord isn't returning my deposit",
    "What is IPC 420 under the new law?",
    "Someone hacked my Instagram account",
]
