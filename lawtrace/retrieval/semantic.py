"""Meaning-based retrievers.

* TfidfRetriever  – sparse word + character n-grams (catches spelling variants, partial words)
* LSARetriever    – Latent Semantic Analysis: TF-IDF compressed by truncated SVD into a dense
                    concept space, so 'salary' can match 'wages' through co-occurrence
* DenseRetriever  – optional neural embeddings (BAAI/bge-m3, multilingual) when
                    USE_DENSE_EMBEDDINGS=true and sentence-transformers is installed

All expose `.scores(query) -> np.ndarray` (cosine similarity per document) and `.name`.
"""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)


def _normalize(m):
    from sklearn.preprocessing import normalize

    return normalize(m)


class TfidfRetriever:
    name = "TF-IDF"
    detail = "word 1-2 grams + character 3-5 grams"

    def __init__(self, texts: list[str]):
        from scipy.sparse import hstack
        from sklearn.feature_extraction.text import TfidfVectorizer

        self._hstack = hstack
        self.word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)
        self.m = _normalize(hstack([self.word.fit_transform(texts), 0.6 * self.char.fit_transform(texts)]).tocsr())

    def vector(self, query: str):
        return _normalize(self._hstack([self.word.transform([query]), 0.6 * self.char.transform([query])]).tocsr())

    def scores(self, query: str) -> np.ndarray:
        return (self.m @ self.vector(query).T).toarray().ravel()


class LSARetriever:
    name = "LSA"
    detail = "latent semantic analysis (TF-IDF → truncated SVD)"

    def __init__(self, texts: list[str], dims: int = 160, seed: int = 7):
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)
        x = self.vec.fit_transform(texts)
        k = max(2, min(dims, x.shape[0] - 1, x.shape[1] - 1))
        self.svd = TruncatedSVD(n_components=k, random_state=seed)
        self.m = _normalize(self.svd.fit_transform(x))
        self.detail = f"latent semantic analysis, {k} dimensions"

    def embed(self, query: str) -> np.ndarray:
        q = self.svd.transform(self.vec.transform([query]))
        return _normalize(q)[0]

    def scores(self, query: str) -> np.ndarray:
        return self.m @ self.embed(query)


class DenseRetriever:
    def __init__(self, texts: list[str], model_name: str):
        from sentence_transformers import SentenceTransformer

        self.name = "Dense"
        self.detail = f"neural embeddings ({model_name})"
        self.model = SentenceTransformer(model_name)
        self.m = self.model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)

    def scores(self, query: str) -> np.ndarray:
        q = self.model.encode([query], normalize_embeddings=True)[0]
        return self.m @ q


def build_dense(texts: list[str], model_name: str):
    try:
        return DenseRetriever(texts, model_name)
    except Exception as e:  # missing package / no network / low memory
        log.warning("Dense embeddings unavailable (%s); continuing without them", e)
        return None
