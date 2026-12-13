"""
Stanford Smallville-Style Episodic Memory, Retrieval & Commitment Tracking.

Implements Section 4.2 & 6.1:
- Episodic Memory nodes with timestamps, importance scores (1-10), and verifiable commitments.
- Memory Retrieval scoring: Recency + Importance + Semantic/Keyword relevance.
- A read-only projection of the Soft Layer memory ledger (``episodic_view``).
  Commitment verification itself lives in ``PoliticalEngine._update_promises``.
"""

from __future__ import annotations
import math
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

from src.soft_layer.state import MemoryEntry


class EpisodicMemoryNode(BaseModel):
    node_id: str
    month: int
    importance: int = Field(default=5, ge=1, le=10)
    category: str  # "CONSULTATION", "PROMISE", "BETRAYAL", "PRESSURE", "DEBATE", "PACT"
    summary: str
    verifiable_key: Optional[str] = None  # e.g., "spend_healthcare_bn", "deficit", "fiscal_compact"
    target_threshold: Optional[float] = None
    due_month: Optional[int] = None
    is_resolved: bool = False
    is_broken: bool = False


class MemoryRetriever:
    """Scores and retrieves relevant episodic memories for conversational agent hydration."""

    @staticmethod
    def score_memory(node: EpisodicMemoryNode, current_month: int, query_keywords: List[str]) -> float:
        # 1. Recency component: exponential decay with half-life ~12 months
        elapsed = max(0, current_month - node.month)
        recency_score = math.exp(-0.06 * elapsed)

        # 2. Importance component: normalized to [0, 1]
        importance_score = node.importance / 10.0

        # 3. Relevance component: keyword matching
        relevance_score = 0.2
        text_lower = node.summary.lower()
        for kw in query_keywords:
            if kw.lower() in text_lower:
                relevance_score += 0.4
        relevance_score = min(1.0, relevance_score)

        # Unresolved commitments get an extra salience boost
        if not node.is_resolved:
            importance_score = min(1.0, importance_score + 0.3)

        return 0.35 * recency_score + 0.35 * importance_score + 0.30 * relevance_score

    @classmethod
    def retrieve_top_memories(
        cls,
        memories: List[EpisodicMemoryNode],
        current_month: int,
        query_context: str,
        top_k: int = 5,
    ) -> List[EpisodicMemoryNode]:
        keywords = [w.strip().lower() for w in query_context.split() if len(w.strip()) > 3]
        scored = [(cls.score_memory(m, current_month, keywords), m) for m in memories]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [pair[1] for pair in scored[:top_k]]


# Importance (1-10) of each soft-layer memory kind when surfaced to an LLM.
_KIND_IMPORTANCE: Dict[str, int] = {
    "PROMISE": 8,
    "PROMISE_BROKEN": 9,
    "PROMISE_KEPT": 7,
    "PRESSURE": 7,
    "CONSULTATION": 4,
}


def episodic_view(entries: List[MemoryEntry], stakeholder_id: str) -> List[EpisodicMemoryNode]:
    """Project a stakeholder's soft-layer memory ledger into retrievable nodes.

    ``StakeholderState.memory`` is the single source of truth (it is serialized,
    bookmarked and checked by ``PoliticalEngine._update_promises``). This view
    only adds the importance scores the retriever needs.
    """
    return [
        EpisodicMemoryNode(
            node_id=f"{stakeholder_id}-{index}",
            month=entry.month,
            importance=_KIND_IMPORTANCE.get(entry.kind, 5),
            category=entry.kind,
            summary=entry.text,
            verifiable_key=entry.verifiable_key,
            target_threshold=entry.target_threshold,
            due_month=entry.due_month,
            # Only open promises count as unresolved; other kinds are events.
            is_resolved=entry.resolved or entry.kind != "PROMISE",
            is_broken=entry.is_broken,
        )
        for index, entry in enumerate(entries)
    ]
