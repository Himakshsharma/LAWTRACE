"""Keyless fallback for general (non-legal) questions: a short answer from Wikipedia.

Used when the AI engine is switched off or busy. It is retrieval-augmented too: search Wikipedia,
pick the best-matching article intro, and show it with a link. Never used for legal answers.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from functools import lru_cache

from ..retrieval import lexical

API = "https://en.wikipedia.org/w/api.php"
UA = "LAWTRACE/2.0 (https://github.com/Himakshsharma/LAWTRACE; legal study app)"
_LEAD = re.compile(r"^(who|what|when|where|which|why|how)\s+(is|are|was|were|does|do|did|many|much)\s+(the\s+|a\s+|an\s+)?", re.I)


def search_terms(question: str) -> str:
    q = question.strip().rstrip("?.! ")
    q = re.sub(r"^(tell me about|explain|define|what do you know about|can you tell me)\s+", "", q, flags=re.I)
    return _LEAD.sub("", q).strip() or q


def parse(payload: dict, question: str) -> dict | None:
    """Pick the best page from a MediaWiki generator=search response (formatversion 1 or 2)."""
    pages = payload.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    pages = [p for p in pages if p.get("extract") and "may refer to" not in p.get("extract", "")[:200]]
    if not pages:
        return None
    q_tok = set(lexical.tokenize(search_terms(question)))
    best, best_score = None, -1.0
    for p in pages:
        title_tok = set(lexical.tokenize(p.get("title", "")))
        body_tok = set(lexical.tokenize(p.get("extract", "")[:600]))
        score = 2.0 * len(q_tok & title_tok) + len(q_tok & body_tok) - 0.3 * (p.get("index", 1) - 1)
        if score > best_score:
            best, best_score = p, score
    if best is None or (q_tok and best_score < 1.0):
        return None
    extract = re.sub(r"\s+", " ", best["extract"]).strip()
    sentences = re.split(r"(?<=[.!?])\s+", extract)
    return {
        "title": best.get("title", ""),
        "extract": " ".join(sentences[:3]),
        "url": best.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(best.get('title', '').replace(' ', '_'))}",
    }


@lru_cache(maxsize=256)
def lookup(question: str, timeout: float = 6.0) -> dict | None:
    params = {
        "action": "query", "format": "json", "formatversion": "2", "generator": "search",
        "gsrsearch": search_terms(question), "gsrlimit": "3", "prop": "extracts|info", "exintro": "1",
        "explaintext": "1", "exsentences": "4", "inprop": "url", "redirects": "1",
    }
    req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return parse(json.loads(r.read().decode("utf-8")), question)
    except Exception:
        return None
