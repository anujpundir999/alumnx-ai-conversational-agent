"""Hybrid Retriever (ChromaDB Vector + BM25 Keyword) with RRF and strict refusal gate."""

import logging
import re
from dataclasses import dataclass
from typing import Any

from rank_bm25 import BM25Okapi

from app.core.config import get_settings
from app.rag.ingestion import KBChunk, build_kb_chunks, get_chroma_collection, ingest_kb_to_chroma

logger = logging.getLogger(__name__)

RRF_K = 60
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "about",
    "what", "who", "when", "where", "why", "how", "can", "could", "would",
    "should", "do", "does", "did", "i", "me", "my", "you", "your", "we",
    "they", "it", "this", "that", "and", "or", "but", "if", "not", "tell",
    "give", "show", "know", "please", "hi", "hello", "hey", "much", "many",
}


def tokenize_for_bm25(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer stripping common stopwords."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    filtered = [t for t in tokens if len(t) > 1 and t not in STOPWORDS]
    return filtered or tokens


@dataclass
class RetrievedChunk:
    """Ranked chunk returned from HybridRetriever."""

    chunk_id: str
    section: str
    text: str
    page_start: int
    page_end: int
    vector_similarity: float
    bm25_score: float
    rrf_score: float
    lexical_overlap: float

    def to_citation(self) -> dict[str, Any]:
        # Strip leading "[Section: ...]\n" prefix for a clean UI snippet
        body = re.sub(r"^\[Section:[^\]]+\]\s*", "", self.text).strip()
        snippet = body[:220] + ("..." if len(body) > 220 else "")
        return {
            "chunk_id": self.chunk_id,
            "section": self.section,
            "pages": (
                f"{self.page_start}"
                if self.page_start == self.page_end
                else f"{self.page_start}-{self.page_end}"
            ),
            "relevance_score": round(self.vector_similarity, 3),
            "snippet": snippet,
        }


class HybridRetriever:
    """Combines embedded ChromaDB cosine search with in-memory BM25 via RRF."""

    def __init__(self, use_chroma: bool = True) -> None:
        self.use_chroma = use_chroma
        self.chunks: list[KBChunk] = []
        self._chunk_by_id: dict[str, KBChunk] = {}
        self._bm25: BM25Okapi | None = None
        self._tokenized_corpus: list[list[str]] = []
        self._collection = None
        self._initialized = False

    def initialize(self, force_reindex: bool = False) -> None:
        """Load chunks, build BM25 index, and ensure ChromaDB is populated."""
        if self._initialized and not force_reindex:
            return

        if self.use_chroma:
            try:
                self.chunks = ingest_kb_to_chroma(force_reindex=force_reindex)
                self._collection = get_chroma_collection()
            except Exception as exc:
                logger.warning(
                    "ChromaDB unavailable (%s); falling back to BM25-only retrieval.", exc
                )
                self.chunks = build_kb_chunks()
                self._collection = None
        else:
            self.chunks = build_kb_chunks()

        self._chunk_by_id = {c.chunk_id: c for c in self.chunks}
        self._tokenized_corpus = [tokenize_for_bm25(c.text) for c in self.chunks]
        if self._tokenized_corpus:
            self._bm25 = BM25Okapi(self._tokenized_corpus)
        self._initialized = True
        logger.info(
            "HybridRetriever ready: %d chunks (chroma=%s, bm25=%s).",
            len(self.chunks),
            self._collection is not None,
            self._bm25 is not None,
        )

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        relevance_threshold: float | None = None,
    ) -> tuple[list[RetrievedChunk], bool]:
        """Retrieve top-K grounded chunks and indicate whether the refusal gate passed.

        Returns:
            (chunks, passed_gate): If `passed_gate` is False, caller MUST refuse cleanly
            without hallucinating.
        """
        if not self._initialized:
            self.initialize()

        if not query or not query.strip() or not self.chunks:
            return [], False

        settings = get_settings()
        k = top_k or settings.rag_top_k
        threshold = (
            settings.rag_relevance_threshold
            if relevance_threshold is None
            else relevance_threshold
        )
        candidate_k = min(len(self.chunks), max(k * 3, 10))

        # 1. BM25 lexical search
        query_tokens = tokenize_for_bm25(query)
        query_token_set = set(query_tokens)
        bm25_scores_by_id: dict[str, float] = {}
        bm25_ranks: dict[str, int] = {}

        if self._bm25 is not None and query_tokens:
            raw_scores = self._bm25.get_scores(query_tokens)
            ranked_indices = sorted(
                range(len(raw_scores)), key=lambda idx: raw_scores[idx], reverse=True
            )[:candidate_k]
            for rank, idx in enumerate(ranked_indices, 1):
                cid = self.chunks[idx].chunk_id
                score = float(raw_scores[idx])
                bm25_scores_by_id[cid] = score
                if score > 0:
                    bm25_ranks[cid] = rank

        # 2. ChromaDB vector search (cosine distance -> similarity = 1 - distance)
        vector_sim_by_id: dict[str, float] = {}
        vector_ranks: dict[str, int] = {}

        if self._collection is not None:
            try:
                res = self._collection.query(
                    query_texts=[query],
                    n_results=candidate_k,
                    include=["distances"],
                )
                ids = (res.get("ids") or [[]])[0]
                distances = (res.get("distances") or [[]])[0]
                for rank, (cid, dist) in enumerate(zip(ids, distances), 1):
                    sim = max(0.0, 1.0 - float(dist))
                    vector_sim_by_id[cid] = sim
                    vector_ranks[cid] = rank
            except Exception as exc:
                logger.warning("ChromaDB query failed; using BM25 fallback: %s", exc)

        # 3. Reciprocal Rank Fusion (RRF)
        candidate_ids = set(vector_ranks.keys()) | set(bm25_ranks.keys())
        if not candidate_ids:
            return [], False

        results: list[RetrievedChunk] = []
        for cid in candidate_ids:
            chunk = self._chunk_by_id.get(cid)
            if not chunk:
                continue
            rrf = 0.0
            if cid in vector_ranks:
                rrf += 1.0 / (RRF_K + vector_ranks[cid])
            if cid in bm25_ranks:
                rrf += 1.0 / (RRF_K + bm25_ranks[cid])

            chunk_token_set = set(tokenize_for_bm25(chunk.text))
            overlap = (
                len(query_token_set & chunk_token_set) / len(query_token_set)
                if query_token_set
                else 0.0
            )
            results.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    section=chunk.section,
                    text=chunk.text,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    vector_similarity=vector_sim_by_id.get(cid, 0.0),
                    bm25_score=bm25_scores_by_id.get(cid, 0.0),
                    rrf_score=rrf,
                    lexical_overlap=overlap,
                )
            )

        results.sort(key=lambda item: item.rrf_score, reverse=True)
        top_results = results[:k]

        # 4. Strict relevance gate to prevent off-topic hallucinations
        best_vec = max((r.vector_similarity for r in top_results), default=0.0)
        best_bm25 = max((r.bm25_score for r in top_results), default=0.0)
        best_overlap = max((r.lexical_overlap for r in top_results), default=0.0)

        if self._collection is not None:
            # Primary gate: vector cosine similarity (empirically 0.39-0.64 on-topic vs 0.01-0.07 off-topic).
            # Secondary lexical override handles exact short proper-noun/acronym queries ("MCP", "FDE").
            passed_gate = (best_vec >= threshold) or (
                best_vec >= 0.16 and best_bm25 >= 5.0 and best_overlap >= 0.60
            )
        else:
            # BM25-only fallback gate (stricter to reject stray numbers/dates)
            passed_gate = best_bm25 >= 5.0 and best_overlap >= 0.55

        if not passed_gate:
            logger.info(
                "RAG refusal gate triggered (best_vec=%.3f, best_bm25=%.2f, overlap=%.2f, threshold=%.2f)",
                best_vec,
                best_bm25,
                best_overlap,
                threshold,
            )
            return [], False

        return top_results, True


_retriever_instance: HybridRetriever | None = None


def get_hybrid_retriever() -> HybridRetriever:
    """Return singleton HybridRetriever."""
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = HybridRetriever(use_chroma=True)
    return _retriever_instance
