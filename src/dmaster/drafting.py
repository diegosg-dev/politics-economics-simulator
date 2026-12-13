"""
Free-form Natural-Language Legislative Drafting & Analysis Desk.

Implements Section 5.4 of the Master Specification.
Converts free-form bill titles and text written by the player into:
1. Validated ClampedPolicyPayload lists for the ClampedBridgeEngine.
2. 350-seat parliamentary bloc alignment predictions.
3. Constitutional Court challenge risk assessment.
"""

from __future__ import annotations
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

from src.dmaster.llm_client import CLIENT
from src.hard_layer.clamped_bridge import (
    ClampedPolicyPayload,
    DiagnosticChannel,
    DiegeticDiagnosticClue,
    ImpactTier,
    LagArchetype,
    TargetVariable,
)
from src.hard_layer.state import MacroState
from src.soft_layer.state import PoliticalState


class DraftedBillAnalysis(BaseModel):
    title: str
    summary: str
    route: str = "ordinary"  # "ordinary" or "decree"
    political_cost: float = 12.0
    controversy: float = 0.40
    is_urgent_necessity: bool = False
    constitutional_challenge_risk: str = "LOW"  # "LOW", "MODERATE", "HIGH"
    bloc_alignment: Dict[str, float] = Field(default_factory=dict)
    payloads: List[ClampedPolicyPayload] = Field(default_factory=list)
    key_stakeholder_reactions: Dict[str, str] = Field(default_factory=dict)


class LegislativeDraftingDesk:
    """Translates free-form natural-language bills into Clamped Bridge payloads."""

    @staticmethod
    def analyze_bill_text(
        title: str,
        text: str,
        route: str,
        macro: MacroState,
        politics: PoliticalState,
    ) -> DraftedBillAnalysis:
        """
        Parses player-written bill text into validated ClampedPolicyPayload items and bloc support.
        """
        def deterministic_fallback() -> DraftedBillAnalysis:
            lower = f"{title} {text}".lower()
            payloads = []
            alignments = {
                "government_core": 10.0,
                "regional_allies": 5.0,
                "left_opposition": 0.0,
                "liberal_opposition": 5.0,
                "conservative_opposition": -5.0,
            }
            reactions = {
                "chief_staff": "Elena Navarro: The measure will require disciplined committee shepherding."
            }

            # Housing detection
            if any(w in lower for w in ["rent", "housing", "vivienda", "inquilino", "alquiler"]):
                if "cap" in lower or "freeze" in lower or "tope" in lower or "control" in lower:
                    alignments["left_opposition"] += 20.0
                    alignments["liberal_opposition"] -= 20.0
                    alignments["conservative_opposition"] -= 25.0
                    clue = DiegeticDiagnosticClue(
                        channel=DiagnosticChannel.TECHNICAL_MINISTRY_MEMO,
                        source_agent="Agent_Cobra_Supply_Freeze",
                        headline_or_memo="Land Registry detects landlords switching long-term leases into seasonal tourist apartments.",
                        trigger_delay_months=2,
                    )
                    payloads.extend([
                        ClampedPolicyPayload(
                            source_agent="Natural_Language_Drafting_Desk",
                            policy_id="custom_bill:rent_inflation",
                            target_variable=TargetVariable.SECTOR_5_RENT_INFLATION,
                            impact_tier=ImpactTier.MODERATE_DECREASE,
                            lag_archetype=LagArchetype.IMMEDIATE_DECAY_12M,
                        ),
                        ClampedPolicyPayload(
                            source_agent="Agent_Cobra_Supply_Freeze",
                            policy_id="custom_bill:tourist_diversion",
                            target_variable=TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION,
                            impact_tier=ImpactTier.MODERATE_INCREASE,
                            lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                            diegetic_diagnostic_clue=clue,
                        ),
                    ])
                    reactions["housing_movement"] = "Urgent tenant protection welcomed, but call for tighter supply checks."
                    reactions["employers"] = "Property developers caution against supply contraction."
                else:
                    # Supply / building
                    alignments["regional_allies"] += 15.0
                    alignments["liberal_opposition"] += 10.0
                    payloads.append(
                        ClampedPolicyPayload(
                            source_agent="Natural_Language_Drafting_Desk",
                            policy_id="custom_bill:housing_supply",
                            target_variable=TargetVariable.SECTOR_5_HOUSING_SUPPLY,
                            impact_tier=ImpactTier.HIGH_INCREASE,
                            lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                        )
                    )

            # Wage / labor detection
            elif any(w in lower for w in ["wage", "salario", "labor", "labour", "union", "smi", "contract"]):
                alignments["government_core"] += 10.0
                alignments["left_opposition"] += 15.0
                payloads.append(
                    ClampedPolicyPayload(
                        source_agent="Natural_Language_Drafting_Desk",
                        policy_id="custom_bill:wage_moderation",
                        target_variable=TargetVariable.WAGE_MODERATION_PACT,
                        impact_tier=ImpactTier.MODERATE_INCREASE,
                        lag_archetype=LagArchetype.PERSISTENT,
                    )
                )

            # Fiscal / deficit / tax detection
            elif any(w in lower for w in ["fiscal", "deficit", "tax", "impuesto", "tribut", "spending"]):
                alignments["liberal_opposition"] += 20.0
                alignments["conservative_opposition"] += 15.0
                alignments["left_opposition"] -= 15.0
                payloads.append(
                    ClampedPolicyPayload(
                        source_agent="Natural_Language_Drafting_Desk",
                        policy_id="custom_bill:fiscal_compact",
                        target_variable=TargetVariable.EXPECTED_DEFICIT_NUDGE,
                        impact_tier=ImpactTier.MODERATE_DECREASE,
                        lag_archetype=LagArchetype.PERSISTENT,
                    )
                )

            else:
                # Default generic reform
                payloads.append(
                    ClampedPolicyPayload(
                        source_agent="Natural_Language_Drafting_Desk",
                        policy_id="custom_bill:credibility",
                        target_variable=TargetVariable.INSTITUTIONAL_CREDIBILITY,
                        impact_tier=ImpactTier.MINOR_INCREASE,
                        lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                    )
                )

            return DraftedBillAnalysis(
                title=title or "Custom Executive Measure",
                summary=text[:250] if text else "Executive reform initiative.",
                route=route,
                political_cost=12.0 if route == "ordinary" else 15.0,
                controversy=0.45,
                is_urgent_necessity=bool("urgent" in lower or "emergency" in lower or "crisis" in lower),
                constitutional_challenge_risk="HIGH" if route == "decree" and "urgent" not in lower else "LOW",
                bloc_alignment=alignments,
                payloads=payloads,
                key_stakeholder_reactions=reactions,
            )

        prompt = f"""
        Analyze this proposed legislation:
        Title: {title}
        Text: {text}
        Route: {route} (ordinary law vs emergency decree)

        Current Macro Context:
        GDP Growth: {100.0 * macro.real_gdp_growth_annual:.2f}%
        Inflation: {100.0 * macro.headline_cpi_annual:.2f}%
        Sovereign Spread: {macro.fiscal.sovereign_spread_bps:.0f} bps
        State Capacity Xi: {macro.fiscal.state_capacity_xi:.2f}

        Map the legislation strictly into:
        1. ClampedPolicyPayload list using allowed TargetVariable, ImpactTier, and LagArchetype.
        2. Five parliamentary bloc alignments (government_core, regional_allies, left_opposition, liberal_opposition, conservative_opposition).
        3. Constitutional Court risk if issued as a decree.
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=DraftedBillAnalysis,
            system_instruction="You are the Legislative Drafting Sub-Agent. Map natural language bills into validated ClampedPolicyPayload schemas.",
            fallback_fn=deterministic_fallback,
        )
