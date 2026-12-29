"""Chat with your own document: on-the-fly RAG over a PDF or text file the user uploads.

The document is split into overlapping, page-tagged passages, indexed with BM25 + TF-IDF,
and searched per question. Offline, answers are the best-matching sentences with page numbers;
with the AI engine, a grounded answer cites [p. N]. Nothing is stored after the session.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import numpy as np

from .. import knowledge
from ..retrieval import lexical, semantic

WORDS_PER_PASSAGE = 140
OVERLAP = 30
_SECTION_REF = re.compile(r"\b(?:Section|Sec\.|S\.)\s*(\d+[A-Z]?(?:\([0-9a-z]+\))*)\s+(?:of\s+(?:the\s+)?)?([A-Z][A-Za-z ,]+?(?:Act|Code|Sanhita|Adhiniyam))", re.M)
_ARTICLE_REF = re.compile(r"\bArticle\s+(\d+[A-Z]?)", re.M)
_DATE = re.compile(r"\b(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December),?\s+\d{4})\b")
_MONEY = re.compile(r"(?:₹|Rs\.?|INR)\s?[\d,]+(?:\.\d+)?(?:\s?(?:lakh|crore))?", re.I)


@dataclass
class Passage:
    page: int
    text: str


@dataclass
class DocIndex:
    name: str
    pages: list[str]
    passages: list[Passage] = field(default_factory=list)
    words: int = 0

    def __post_init__(self):
        for n, page in enumerate(self.pages, 1):
            words = page.split()
            step = WORDS_PER_PASSAGE - OVERLAP
            for start in range(0, max(len(words), 1), step):
                chunk = " ".join(words[start:start + WORDS_PER_PASSAGE]).strip()
                if len(chunk.split()) >= 8:
                    self.passages.append(Passage(n, chunk))
                if start + WORDS_PER_PASSAGE >= len(words):
                    break
        self.words = sum(len(p.split()) for p in self.pages)
        texts = [p.text for p in self.passages] or [""]
        self._bm25 = lexical.BM25([lexical.tokenize(t) for t in texts])
        self._tfidf = semantic.TfidfRetriever(texts)

    def search(self, question: str, k: int = 4) -> list[tuple[Passage, float]]:
        if not self.passages:
            return []
        bm = np.array(self._bm25.scores(lexical.tokenize(question)))
        tf = self._tfidf.scores(question)
        fused = np.zeros(len(self.passages))
        for scores, w in ((bm, 1.0), (tf, 0.9)):
            for r, i in enumerate(np.argsort(-scores)[:20]):
                if scores[i] > 0:
                    fused[i] += w / (60 + r + 1)
        order = [i for i in np.argsort(-fused) if fused[i] > 0][:k]
        return [(self.passages[i], float(fused[i])) for i in order]


def read_file(name: str, data: bytes) -> list[str]:
    """Pages of text. PDFs page by page; text files split into ~500-word 'pages'."""
    if name.lower().endswith(".pdf"):
        from ..ingestion.parser import pdf_pages

        return [p for p in pdf_pages(io.BytesIO(data))]
    text = data.decode("utf-8", errors="ignore")
    words = text.split()
    return [" ".join(words[i:i + 500]) for i in range(0, len(words), 500)] or [""]


def build(name: str, data: bytes) -> DocIndex:
    return DocIndex(name, read_file(name, data))


_ABBR = re.compile(r"\b(v|vs|No|Nos|Art|Arts|Sec|Secs|S|Mr|Mrs|Ms|Dr|Hon'ble|Ltd|Pvt|Co|i\.e|e\.g|viz|etc|cf|Cr|P|Govt|Dept)\.", re.I)


def _is_heading(s: str) -> bool:
    letters = [c for c in s if c.isalpha()]
    return len(s.split()) < 6 or (letters and sum(c.isupper() for c in letters) / len(letters) > 0.6)


def _sentences(text: str) -> list[str]:
    protected = _ABBR.sub(lambda m: m.group(0).replace(".", "§"), text)
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z(“\"])", protected)
    out = [p.replace("§", ".").strip() for p in parts]
    return [s for s in out if not _is_heading(s)]


def extractive_answer(doc: DocIndex, question: str, k: int = 3) -> tuple[str, list[tuple[Passage, float]]]:
    hits = doc.search(question, k=4)
    if not hits:
        return "I couldn't find anything about that in this document. Try other words, or check the summary.", []
    q = set(lexical.tokenize(question))
    need = min(2, len(q)) or 1
    scored = []
    for p, _ in hits:
        for s in _sentences(p.text):
            overlap = len(q & set(lexical.tokenize(s)))
            if overlap >= need:
                scored.append((overlap / (len(s.split()) ** 0.3), s, p.page))
    scored.sort(reverse=True)
    picked, seen = [], set()
    for _, s, page in scored:
        if s not in seen:
            seen.add(s)
            picked.append(f"- {s} *[p. {page}]*")
        if len(picked) == k:
            break
    if not picked:
        p = hits[0][0]
        picked = [f"- {' '.join(p.text.split()[:60])}… *[p. {p.page}]*"]
    return "Here's what the document says:\n\n" + "\n".join(picked), hits


def summary(doc: DocIndex, n: int = 6) -> dict:
    """Extractive summary (sentences most central to the document) plus facts worth noticing."""
    text = " ".join(doc.pages)
    sents = []
    for page_no, page in enumerate(doc.pages, 1):
        sents += [(s, page_no) for s in _sentences(page)]
    key_points: list[str] = []
    if sents:
        from sklearn.feature_extraction.text import TfidfVectorizer

        tf = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit_transform([s for s, _ in sents])
        centroid = np.asarray(tf.mean(axis=0)).ravel()
        scores = tf @ centroid
        position_bonus = np.linspace(0.15, 0, len(sents))  # openings of documents carry weight
        top = sorted(np.argsort(-(scores + position_bonus))[:n])
        key_points = [f"{sents[i][0]} *[p. {sents[i][1]}]*" for i in top]
    sections = sorted({f"Section {m.group(1)} of the {m.group(2).strip()}" for m in _SECTION_REF.finditer(text)})[:12]
    articles = sorted({f"Article {m.group(1)}" for m in _ARTICLE_REF.finditer(text)}, key=lambda a: (len(a), a))[:12]
    terms = [t for t in knowledge.glossary() if re.search(rf"\b{re.escape(t)}\b", text, re.I)][:12]
    return {
        "key_points": key_points, "sections": sections, "articles": articles, "terms": terms,
        "dates": sorted(set(_DATE.findall(text)))[:10], "amounts": sorted(set(m.group(0) for m in _MONEY.finditer(text)))[:10],
        "pages": len(doc.pages), "words": doc.words,
    }


def context_for_llm(hits: list[tuple[Passage, float]]) -> str:
    return "\n\n".join(f"[p. {p.page}] {p.text}" for p, _ in hits)


SAMPLE_NAME = "Sample judgment: Maneka Gandhi v. Union of India (summary).txt"
SAMPLE_TEXT = """IN THE SUPREME COURT OF INDIA. Maneka Gandhi v. Union of India, decided on 25 January 1978 by a seven-judge bench.

Facts. The petitioner's passport was impounded by the Regional Passport Officer under Section 10(3)(c) of the Passports Act, 1967 "in the interest of the general public". The Government declined to give reasons for the order. The petitioner challenged the order under Article 32 as violating her Fundamental Rights under Articles 14, 19 and 21.

Issues. Whether the right to travel abroad is part of personal liberty under Article 21. Whether 'procedure established by law' means any procedure enacted by the legislature, or a procedure that is fair, just and reasonable. Whether Articles 14, 19 and 21 operate in isolation.

Held. The Court held that the right to travel abroad is part of personal liberty under Article 21. Any procedure that deprives a person of life or personal liberty must be fair, just and reasonable, not fanciful, oppressive or arbitrary. Articles 14, 19 and 21 are not mutually exclusive; a law depriving personal liberty must satisfy all three. The principles of natural justice, in particular audi alteram partem, must be read into the procedure, and the petitioner should have been given a hearing.

Reasoning. The Court departed from the narrow view in A.K. Gopalan v. State of Madras (1950), which had treated each Fundamental Right as a separate compartment. Reading the rights together, the Court said arbitrariness is the antithesis of equality under Article 14. Since the Attorney General gave an assurance that the petitioner would be heard, the Court did not quash the order but directed that the hearing be given.

Significance. The judgment transformed Article 21 into a source of substantive due process. Later decisions recognised the rights to privacy, livelihood, speedy trial, legal aid and a clean environment as part of the right to life and personal liberty.
"""
