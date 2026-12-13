"""
Stanford Smallville-Style Episodic Memory, Retrieval & Commitment Tracking.

Implements Section 4.2 & 6.1:
- Episodic Memory nodes with timestamps, importance scores (1-10), and verifiable commitments.
- Memory Retrieval scoring: Recency + Importance + Semantic/Keyword relevance.
- Automatic commitment checking against macro state and policy history.
"""

from __future__ import annotations
import math
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

from src.hard_layer.state import MacroState
from src.soft_layer.state import StakeholderState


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


class CommitmentTracker:
    """Verifies open promises and commitments made by the Prime Minister."""

    @staticmethod
    def verify_commitments(
        stakeholder_id: str,
        memories: List[EpisodicMemoryNode],
        current_month: int,
        macro: MacroState,
    ) -> List[Tuple[EpisodicMemoryNode, bool]]:
        """
        Checks open promises against current macro state.
        Returns a list of (memory_node, is_honored) for commitments due or evaluated this month.
        """
        results = []
        for m in memories:
            if not m.is_resolved and m.due_month is not None and m.due_month <= current_month:
                honored = True
                if m.verifiable_key and m.target_threshold is not None:
                    # Spending floor check
                    if hasattr(macro.fiscal, m.verifiable_key):
                        current_val = float(getattr(macro.fiscal, m.verifiable_key))
                        if current_val < m.target_threshold - 1e-4:
                            honored = False
                    # Deficit ceiling check
                    elif m.verifiable_key == "deficit_gdp_max":
                        if macro.annualized_deficit_to_gdp > m.target_threshold:
                            honored = False

                m.is_resolved = True
                m.is_broken = not honored
                results.append((m, honored))

        return results
