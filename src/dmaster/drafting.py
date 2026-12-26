"""Bill analysis for callers that send a title and a text.

The understanding itself lives in ``src/game/translator.py``. This module keeps
the older interface and returns the same result in its shape, so there is only
one place that decides what words mean.
"""

from __future__ import annotations

from typing import Dict, List

from pydantic import BaseModel, Field

from src.hard_layer.clamped_bridge import ClampedPolicyPayload, ImpactTier, LagArchetype, TargetVariable
from src.hard_layer.state import MacroState
from src.soft_layer.state import PoliticalState


class DraftedBillAnalysis(BaseModel):
    title: str
    summary: str
    route: str = "ordinary"  # "ordinary" or "decree"
    political_cost: float = 12.0
    controversy: float = 0.40
    is_urgent_necessity: bool = False
    constitutional_challenge_risk: str = "LOW"
    bloc_alignment: Dict[str, float] = Field(default_factory=dict)
    payloads: List[ClampedPolicyPayload] = Field(default_factory=list)
    lever_deltas: Dict[str, float] = Field(default_factory=dict)
    not_understood: List[str] = Field(default_factory=list)
    key_stakeholder_reactions: Dict[str, str] = Field(default_factory=dict)


class LegislativeDraftingDesk:
    """Translates a written bill into bounded effects, without deciding anything."""

    @staticmethod
    def analyze_bill_text(title: str, text: str, route: str, macro: MacroState, politics: PoliticalState) -> DraftedBillAnalysis:
        from src.game.translator import translate  # The game layer builds on this package.

        draft = translate(f"{title}. {text}", macro, politics)
        return DraftedBillAnalysis(
            title=title or draft.title or "Untitled measure",
            summary=draft.summary or text[:250],
            route=route,
            political_cost=round((5.0 + 13.0 * draft.controversy) * (1.3 if route == "decree" else 1.0), 1),
            controversy=draft.controversy,
            is_urgent_necessity=draft.urgent,
            constitutional_challenge_risk="HIGH" if route == "decree" and not draft.urgent else "LOW",
            bloc_alignment=draft.alignment,
            payloads=[
                ClampedPolicyPayload(source_agent="Decision_Desk", policy_id=f"custom_bill:{key}:{target}",
                                     target_variable=TargetVariable(target), impact_tier=ImpactTier(tier), lag_archetype=LagArchetype(lag))
                for key, target, tier, lag in draft.effects
            ],
            lever_deltas=draft.lever_deltas,
            not_understood=draft.not_understood,
            key_stakeholder_reactions={v["stakeholder_id"]: v["quote"] for v in draft.voices},
        )
