"""Hybrid retrieval over every document type.

Pipeline for one query:

    language bridge (Hindi / Hinglish → English terms)
    → explicit reference resolver (IPC 420, Article 21, 'section 144', BNSS 173 …)
    → lay-to-legal query expansion ('salary' → wages, employer …)
    → up to four retrievers: BM25 · TF-IDF · LSA · optional dense embeddings
    → weighted Reciprocal Rank Fusion
    → rerank (retriever strength, title / keyword overlap, act mentions, document-type prior)
    → MMR diversity → confidence tier

    search(query, k=5, act_filter=None, config=FULL) -> (results, trace)
    retrieve(query, k=5, act_filter=None) -> results
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np

from .. import knowledge, lang
from ..config import get_settings
from . import expansion, lexical, semantic

RRF_K = 60
POOL = 30


@dataclass(frozen=True)
class RetrievalConfig:
    name: str = "LAWTRACE hybrid"
    bm25: bool = True
    tfidf: bool = True
    lsa: bool = True
    dense: bool = True          # used only if dense embeddings are installed and enabled
    expansion: bool = True
    priors: bool = True
    rerank: bool = True
    mmr: bool = True
    w_bm25: float = 1.0
    w_tfidf: float = 0.9
    w_lsa: float = 0.7
    w_dense: float = 1.0
    w_exp: float = 0.6          # weight of the expansion lane (BM25 over the query + everyday-to-legal terms)
    exp_mode: str = "lane"      # "lane": separate weighted lane · "concat": append terms to every retriever's query


FULL = RetrievalConfig()
ABLATIONS = {
    "BM25 only": RetrievalConfig(name="BM25 only", tfidf=False, lsa=False, dense=False, expansion=False, priors=False, rerank=False, mmr=False),
    "TF-IDF only": RetrievalConfig(name="TF-IDF only", bm25=False, lsa=False, dense=False, expansion=False, priors=False, rerank=False, mmr=False),
    "LSA only": RetrievalConfig(name="LSA only", bm25=False, tfidf=False, dense=False, expansion=False, priors=False, rerank=False, mmr=False),
    "BM25 + TF-IDF (v1)": RetrievalConfig(name="BM25 + TF-IDF (v1)", lsa=False, dense=False, expansion=False, priors=False, mmr=False),
    "Hybrid + LSA": RetrievalConfig(name="Hybrid + LSA", expansion=False, priors=False, mmr=False),
    "+ query expansion": RetrievalConfig(name="+ query expansion", priors=False, mmr=False),
    "LAWTRACE v2 (full)": replace(FULL, name="LAWTRACE v2 (full)"),
}

# ── explicit references ────────────────────────────────────────────────────────
_OLD_CODES = {"ipc": "IPC", "crpc": "CrPC", "cr.p.c": "CrPC", "cr.p.c.": "CrPC", "iea": "IEA", "evidence act": "IEA",
              "indian penal code": "IPC", "code of criminal procedure": "CrPC", "indian evidence act": "IEA"}
_NEW_CODES = {
    "bns": "BNS", "bnss": "BNSS", "bsa": "BSA", "rti": "RTI", "rti act": "RTI", "cpa": "CPA",
    "consumer protection act": "CPA", "contract act": "ICA", "ica": "ICA", "lsa": "LSA",
    "legal services authorities act": "LSA", "registration act": "Registration", "model tenancy act": "MTA", "mta": "MTA",
    "nyaya sanhita": "BNS", "nagarik suraksha sanhita": "BNSS", "sakshya adhiniyam": "BSA",
    "it act": "IT", "information technology act": "IT", "dpdp": "DPDP", "dpdp act": "DPDP", "data protection act": "DPDP",
    "ni act": "NI", "negotiable instruments act": "NI", "tpa": "TPA", "transfer of property act": "TPA",
    "hma": "HMA", "hindu marriage act": "HMA", "special marriage act": "SMA", "sma": "SMA",
    "hindu succession act": "HSA", "hsa": "HSA", "dv act": "DV", "domestic violence act": "DV",
    "senior citizens act": "MWPSC", "dowry prohibition act": "DPA", "pocso": "POCSO", "pocso act": "POCSO",
    "sc/st act": "SCST", "sc st act": "SCST", "atrocities act": "SCST", "jj act": "JJ", "juvenile justice act": "JJ",
    "posh act": "POSH", "posh": "POSH", "code on wages": "CoW", "motor vehicles act": "MVA", "mv act": "MVA", "mva": "MVA",
    "cpc": "CPC", "civil procedure code": "CPC", "code of civil procedure": "CPC", "limitation act": "LA",
    "arbitration act": "ACA", "arbitration and conciliation act": "ACA",
}
_NUM = r"(\d+[a-z]?(?:\(\d+\))?)"
_CODE_ALT = "|".join(sorted({re.escape(k) for k in list(_OLD_CODES) + list(_NEW_CODES)}, key=len, reverse=True))
_REF_A = re.compile(rf"\b({_CODE_ALT})\s*,?\s*(?:s\.|sec\.?|section)?\s*{_NUM}(?![\w])", re.I)
_REF_B = re.compile(rf"\b(?:section|sec\.?|s\.)\s*{_NUM}\s*,?\s*(?:of\s+)?(?:the\s+)?({_CODE_ALT})\b", re.I)
_ART = re.compile(rf"\b(?:article|art\.?)\s*{_NUM}", re.I)
_BARE = re.compile(rf"\b(?:section|sec\.?|dhara|धारा)\s*{_NUM}(?!\s*(?:of\s+)?(?:the\s+)?(?:{_CODE_ALT})\b)", re.I)
_ACT_MENTION = {k: v for k, v in _NEW_CODES.items() if len(k) > 3}
_SUFFIXED = re.compile(r"\b(\d{2,3}[a-z])\b", re.I)   # 498A, 304B, 354D, 65B: distinctive old section numbers


def _expand_old(old_sec: str) -> list[str]:
    out = []
    for part in re.split(r"[/,]", old_sec):
        part = part.strip()
        m = re.match(r"(\d+)\s*[–-]\s*(\d+)$", part)
        if m:
            out += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif part:
            out.append(part)
    return out


def _match_ids(act: str, sec: str) -> list[str]:
    sec = sec.upper().replace(" ", "")
    hits = []
    for c in knowledge.chunks():
        if c["act"] != act:
            continue
        s = str(c["section"]).upper().replace(" ", "")
        if s == sec or s.startswith(sec + "("):
            hits.append(c["id"])
    return hits


def _old_to_new(old: str, sec: str, ids: list, notes: list, assumed: bool = False) -> bool:
    found = False
    for row in knowledge.conversions():
        if row["old"] == old and sec.upper() in [s.upper() for s in _expand_old(row["old_sec"])]:
            found = True
            lead = f"Assuming you mean {old} {sec}: " if assumed else ""
            if row["new_sec"] == "—":
                notes.append(f"{lead}{old} {sec} has no equivalent in the new law ({row['topic']}).")
                continue
            notes.append(f"{lead}{old} {sec} is now {row['new']} {row['new_sec']} ({row['topic']}).")
            base = row["new_sec"].split("–")[0].split("(")[0]
            ids += _match_ids(row["new"], row["new_sec"]) or _match_ids(row["new"], base)
    return found


def references(query: str) -> tuple[list[str], list[str]]:
    """(document ids explicitly referenced, notes about old → new conversions)."""
    ids: list[str] = []
    notes: list[str] = []
    pairs = [(m.group(1), m.group(2)) for m in _REF_A.finditer(query)]
    pairs += [(m.group(2), m.group(1)) for m in _REF_B.finditer(query)]
    for code, sec in pairs:
        key = code.lower()
        if key in _OLD_CODES:
            _old_to_new(_OLD_CODES[key], sec, ids, notes)
        elif key in _NEW_CODES:
            ids += _match_ids(_NEW_CODES[key], sec)
    for m in _ART.finditer(query):
        ids += _match_ids("Constitution", m.group(1))
    if not pairs:  # 'section 144' or '498A' with no code: try the famous old sections
        bare = [m.group(1) for m in _BARE.finditer(query)]
        bare += [m.group(1) for m in _SUFFIXED.finditer(query) if m.group(1) not in bare]
        for sec in bare:
            if not _old_to_new("CrPC", sec, ids, notes, assumed=True) | _old_to_new("IPC", sec, ids, notes, assumed=True):
                _old_to_new("IEA", sec, ids, notes, assumed=True)
    seen, uniq = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            uniq.append(i)
    return uniq, notes


def acts_mentioned(query: str) -> set[str]:
    low = query.lower()
    out = {v for k, v in _ACT_MENTION.items() if re.search(rf"\b{re.escape(k)}\b", low)}
    if re.search(r"\b(constitution|article \d)", low):
        out.add("Constitution")
    return out


# ── index ──────────────────────────────────────────────────────────────────────
def doc_text(d: dict) -> str:
    parts = [d["title"], d["title"], d.get("text", ""), d.get("plain", ""), d.get("keywords", ""), d.get("keywords", "")]
    if d["type"] == "section":
        parts.append(d.get("act_name", ""))
    if d["type"] == "guide":
        parts += [d["plain"], d["title"]]
    if d["type"] == "case":
        parts += [d.get("name", ""), d.get("why", "")]
    return " ".join(p for p in parts if p)


class Index:
    def __init__(self, docs: list[dict] | None = None):
        s = get_settings()
        self.docs = docs if docs is not None else knowledge.docs()
        texts = [doc_text(d) for d in self.docs]
        self.bm25 = lexical.BM25([lexical.tokenize(t) for t in texts])
        self.tfidf = semantic.TfidfRetriever(texts)
        self.lsa = semantic.LSARetriever(texts)
        self.dense = semantic.build_dense(texts, s.dense_model) if s.use_dense else None
        self.title_tokens = [set(lexical.tokenize(d["title"])) for d in self.docs]
        self.kw_tokens = [set(lexical.tokenize(d["title"] + " " + d.get("keywords", ""))) for d in self.docs]
        self.titles_lower = [d["title"].lower() for d in self.docs]
        self.pos = {d["id"]: n for n, d in enumerate(self.docs)}
        self.types = np.array([d["type"] for d in self.docs])
        self.acts = np.array([d.get("act", "") for d in self.docs])
        self.cross = None
        if s.use_cross_encoder:
            try:
                from sentence_transformers import CrossEncoder

                self.cross = CrossEncoder(s.reranker_model)
            except Exception:
                self.cross = None

    @property
    def retriever_names(self) -> list[str]:
        names = ["BM25", self.tfidf.name, self.lsa.name]
        return names + (["Dense"] if self.dense else [])


@lru_cache(maxsize=1)
def get_index() -> Index:
    return Index()


def _rank(scores: np.ndarray, allowed: np.ndarray) -> list[int]:
    order = np.argsort(-scores)
    return [int(i) for i in order[: POOL * 4] if allowed[i] and scores[i] > 0][:POOL]


def _title_hit(idx: Index, i: int, low_query: str, kind: str = "definitional") -> bool:
    t = idx.titles_lower[i]
    if idx.docs[i]["type"] == "case":
        party = idx.docs[i]["name"].lower().split(" v. ")[0].split(" (")[0]
        party = re.sub(r"[^a-z0-9 ]", " ", party).strip()
        first = " ".join(party.split()[:2])
        return len(first) >= 6 and re.search(rf"\b{re.escape(first)}\b", re.sub(r"[^a-z0-9 ]", " ", low_query)) is not None
    if len(t) < 5 or idx.docs[i]["type"] == "section":
        return False
    if idx.docs[i]["type"] in ("term", "maxim") and kind not in ("definitional", "general"):
        return False
    if " " not in t and idx.docs[i]["type"] == "term" and len(t) < 8:
        return False
    return re.search(rf"\b{re.escape(t)}\b", low_query) is not None


def search(query: str, k: int = 5, act_filter: str | None = None, types: tuple[str, ...] | None = None,
           config: RetrievalConfig = FULL, index: Index | None = None):
    t0 = time.perf_counter()
    idx = index or get_index()
    user_lang = lang.detect(query)
    bridged = lang.bridge(query)
    ref_ids, notes = references(bridged)
    added: list[str] = []
    expanded = bridged
    if config.expansion:
        expanded, added = expansion.expand(bridged)
    kind = expansion.question_kind(query)
    ref_titles = " ".join(knowledge.by_id()[i]["title"] for i in ref_ids if i in knowledge.by_id())
    q_exp = f"{expanded} {ref_titles}".strip()
    q_text = q_exp if config.exp_mode == "concat" else f"{bridged} {ref_titles}".strip()
    low = bridged.lower()

    allowed = np.ones(len(idx.docs), dtype=bool)
    if act_filter and act_filter != "All":
        allowed &= idx.acts == act_filter
    if types:
        allowed &= np.isin(idx.types, list(types))

    lanes: dict[str, tuple[list[int], np.ndarray]] = {}
    q_tokens_all = lexical.tokenize(q_text)
    if config.bm25:
        bm = np.array(idx.bm25.scores(q_tokens_all))
        lanes["BM25"] = (_rank(bm, allowed), bm)
    if config.tfidf:
        tf = idx.tfidf.scores(q_text)
        lanes["TF-IDF"] = (_rank(tf, allowed), tf)
    if config.lsa:
        ls = idx.lsa.scores(q_text)
        lanes["LSA"] = (_rank(ls, allowed), ls)
    if config.dense and idx.dense is not None:
        dn = idx.dense.scores(bridged)
        lanes["Dense"] = (_rank(dn, allowed), dn)
    if config.expansion and config.exp_mode == "lane" and added:
        bx = np.array(idx.bm25.scores(lexical.tokenize(q_exp)))
        lanes["Expanded"] = (_rank(bx, allowed), bx)
    weights = {"BM25": config.w_bm25, "TF-IDF": config.w_tfidf, "LSA": config.w_lsa, "Dense": config.w_dense, "Expanded": config.w_exp}

    fused: dict[int, float] = {}
    for name, (ranked, _) in lanes.items():
        for r, i in enumerate(ranked):
            fused[i] = fused.get(i, 0.0) + weights[name] / (RRF_K + r + 1)
    for rid in ref_ids:
        if rid in idx.pos and allowed[idx.pos[rid]]:
            fused[idx.pos[rid]] = fused.get(idx.pos[rid], 0.0) + 1.0  # an explicit citation always wins

    mentioned = acts_mentioned(bridged)
    q_tok = set(lexical.tokenize(expanded))
    q_core = set(lexical.tokenize(bridged))
    maxes = {n: (float(s.max()) if s.size and s.max() > 0 else 1.0) for n, (_, s) in lanes.items()}
    cand = sorted(fused, key=fused.get, reverse=True)[:POOL]
    rescored = []
    for i in cand:
        extra = 0.0
        if config.rerank:
            if idx.cross is not None:
                d = idx.docs[i]
                extra += float(idx.cross.predict([(q_text, d["title"] + ". " + d.get("text", ""))])[0]) * 0.02
            for n, (_, s) in lanes.items():
                extra += {"BM25": 0.012, "TF-IDF": 0.012, "LSA": 0.006, "Dense": 0.012, "Expanded": 0.008}[n] * float(s[i]) / maxes[n]
            title = idx.title_tokens[i]
            if title:
                extra += 0.006 * len(q_core & title) / len(title)
            kw = idx.kw_tokens[i]
            extra += 0.004 * len(q_tok & kw) / (len(kw) ** 0.5 + 1)
            if mentioned and idx.docs[i].get("act") in mentioned:
                extra += 0.010
            if _title_hit(idx, i, low, kind):
                extra += 0.018
        if config.priors:
            extra += expansion.TYPE_PRIOR[kind].get(idx.docs[i]["type"], 0.0)
        rescored.append((fused[i] + extra, i))
    rescored.sort(reverse=True)

    order = [i for _, i in rescored]
    score_of = {i: s for s, i in rescored}
    if config.mmr and len(order) > k:
        order = _mmr(idx, order, score_of, k)

    # confidence
    vocab_hits = [t for t in q_core if t in idx.bm25.idf]
    coverage = len(vocab_hits) / len(q_core) if q_core else 0.0
    top = {n: float(s[r[0]]) if r else 0.0 for n, (r, s) in lanes.items()}
    title_hit = any(_title_hit(idx, i, low, kind) for i in order[:3])
    lex_hits = len([t for t in re.findall(r"[a-z]+", low) if t in expansion.LEGAL_LEXICON])
    title_cover = len(q_core) >= 2 and any(q_core <= idx.title_tokens[i] for i in order[:3])
    legal_signal = bool(ref_ids) or title_hit or title_cover or lex_hits > 0 or bool(added) or user_lang != "en"
    top_bm = max(top.get("BM25", 0), top.get("Expanded", 0))
    strong = top_bm >= 9 or top.get("TF-IDF", 0) >= 0.28
    fair = top_bm >= 4 or top.get("TF-IDF", 0) >= 0.16 or top.get("LSA", 0) >= 0.45
    if ref_ids or title_hit or (coverage >= 0.6 and strong):
        confidence = "high"
    elif coverage >= 0.5 and fair:
        confidence = "medium"
    elif fair or (added and top_bm >= 3):
        confidence = "low"
    else:
        confidence = "none"

    results = []
    for rank, i in enumerate(order[:k]):
        d = dict(idx.docs[i])
        d.update(score=round(score_of[i], 4), referenced=d["id"] in ref_ids, citation=knowledge.cite(d), rank=rank + 1,
                 lane_ranks={n: (r.index(i) + 1 if i in r else None) for n, (r, _) in lanes.items()})
        results.append(d)

    def lane(ranked, scores):
        return [{"id": idx.docs[i]["id"], "cite": knowledge.cite(idx.docs[i]), "score": round(float(scores[i]), 3)} for i in ranked[:5]]

    trace = {
        "query": query, "lang": user_lang, "expanded_terms": added, "kind": kind,
        "bridged": bridged if bridged != query else "", "conversions": notes,
        "references": [knowledge.cite(knowledge.by_id()[i]) for i in ref_ids if i in knowledge.by_id()],
        "lanes": {n: lane(r, s) for n, (r, s) in lanes.items()},
        "retrievers": [f"{n}" for n in lanes],
        "final": [{"id": r["id"], "cite": r["citation"], "score": r["score"], "type": r["type"]} for r in results],
        "confidence": confidence, "confident": confidence in ("high", "medium"), "coverage": round(coverage, 2),
        "legal_signal": legal_signal, "act_filter": act_filter or "All", "config": config.name,
        "ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    return results, trace


def _mmr(idx: Index, order: list[int], score_of: dict, k: int, lam: float = 0.85) -> list[int]:
    """Maximal Marginal Relevance on LSA vectors: keep relevance, avoid near-duplicates."""
    vecs = idx.lsa.m
    top = max(score_of.values()) or 1.0
    chosen: list[int] = []
    pool = list(order)
    while pool and len(chosen) < k:
        best, best_val = None, -1e9
        for i in pool:
            rel = score_of[i] / top
            div = max((float(vecs[i] @ vecs[j]) for j in chosen), default=0.0)
            val = lam * rel - (1 - lam) * div
            if score_of[i] >= 1.0:  # explicitly referenced documents stay on top
                val += 10
            if val > best_val:
                best, best_val = i, val
        chosen.append(best)
        pool.remove(best)
    return chosen + [i for i in order if i not in chosen]


# Backwards-compatible helpers -------------------------------------------------
def trace_retrieve(query: str, k: int = 5, act_filter: str | None = None):
    return search(query, k=k, act_filter=act_filter)


def retrieve(query: str, k: int = 5, act_filter: str | None = None) -> list[dict]:
    return search(query, k=k, act_filter=act_filter)[0]
