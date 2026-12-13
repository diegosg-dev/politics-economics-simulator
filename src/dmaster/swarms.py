"""
The 8 Specialized Dialectical MoE Swarms and Sparse Gating Router.

Implements Section 5.3 & 5.4 of the Master Specification.
Enforces Symmetric Dialectical Activation:
- Loopholes, slow-walks, and Cobra effects activate when policies are un-audited, rushed, or state capacity is starved.
- Pacts, synergies, and competence multipliers activate when social partners are aligned and capacity is funded.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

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


class SwarmEvaluation(BaseModel):
    """Result of an MoE Swarm evaluation pass."""
    active_swarms: List[str] = Field(default_factory=list)
    activated_agents: List[str] = Field(default_factory=list)
    payloads: List[ClampedPolicyPayload] = Field(default_factory=list)
    diagnostic_clues: List[DiegeticDiagnosticClue] = Field(default_factory=list)
    summary: str = ""


class DialecticalSwarmEngine:
    """Evaluates policies and structural events through the 8 Dialectical Swarms."""

    @staticmethod
    def evaluate_rent_policy(
        macro: MacroState,
        politics: PoliticalState,
        policy_id: str,
        has_supply_compact: bool = False,
    ) -> SwarmEvaluation:
        """
        Evaluates rent cap / tenancy regulations.
        Demonstrates dialectical activation:
        - If Xi_t < 1.05 and no supply compact -> Cobra supply freeze & tourist diversion.
        - If Xi_t >= 1.05 and supply compact -> State capacity multiplier & rent dampening without freeze.
        """
        eval_res = SwarmEvaluation()
        xi = macro.fiscal.state_capacity_xi
        regional_sat = politics.stakeholders["regional_baron"].ideological_satisfaction

        if not has_supply_compact or xi < 1.02 or regional_sat < 0.0:
            # Swarm 1: Cobra Effect Swarm
            eval_res.active_swarms.append("Cobra Effect & Arbitrage Swarm")
            eval_res.activated_agents.append("Agent_Cobra_Supply_Freeze")
            clue = DiegeticDiagnosticClue(
                channel=DiagnosticChannel.TECHNICAL_MINISTRY_MEMO,
                source_agent="Agent_Cobra_Supply_Freeze",
                headline_or_memo="Land Registry detects a drop in long-term lease renewals in urban areas, with units shifting to short-term tourist lets.",
                trigger_delay_months=2,
            )
            eval_res.diagnostic_clues.append(clue)
            eval_res.payloads.append(
                ClampedPolicyPayload(
                    source_agent="Agent_Cobra_Supply_Freeze",
                    policy_id=f"{policy_id}:cobra_tourist",
                    target_variable=TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION,
                    impact_tier=ImpactTier.MODERATE_INCREASE if xi < 1.0 else ImpactTier.MINOR_INCREASE,
                    lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                    diegetic_diagnostic_clue=clue,
                )
            )
            eval_res.summary = "Rent cap enacted without matching supply or inspection capacity: landlords divert stock into tourist rentals."
        else:
            # Swarm 2: Synergy & Competence Swarm
            eval_res.active_swarms.append("Synergy, Pact & Competence Swarm")
            eval_res.activated_agents.append("Agent_State_Capacity_Multiplier")
            clue = DiegeticDiagnosticClue(
                channel=DiagnosticChannel.TECHNICAL_MINISTRY_MEMO,
                source_agent="Agent_State_Capacity_Multiplier",
                headline_or_memo="Regional housing agencies report high compliance with rent moderation agreements; public supply pipeline absorbs demand.",
                trigger_delay_months=3,
            )
            eval_res.diagnostic_clues.append(clue)
            eval_res.payloads.append(
                ClampedPolicyPayload(
                    source_agent="Agent_State_Capacity_Multiplier",
                    policy_id=f"{policy_id}:synergy_supply",
                    target_variable=TargetVariable.SECTOR_5_HOUSING_SUPPLY,
                    impact_tier=ImpactTier.MINOR_INCREASE,
                    lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                    diegetic_diagnostic_clue=clue,
                )
            )
            eval_res.summary = "Rent cap paired with state capacity and regional consensus: price growth slows with minimal evasive leakage."

        return eval_res

    @staticmethod
    def evaluate_social_pact(
        macro: MacroState,
        politics: PoliticalState,
        policy_id: str,
    ) -> SwarmEvaluation:
        """Evaluates tripartite social pacts between unions and employers."""
        eval_res = SwarmEvaluation()
        unions = politics.stakeholders["industrial_unions"]
        employers = politics.stakeholders["employers"]

        if unions.trust_score >= 10.0 and employers.trust_score >= 10.0:
            eval_res.active_swarms.append("Synergy, Pact & Competence Swarm")
            eval_res.activated_agents.extend(["Agent_Tripartite_Pact", "Agent_Trust_Dividend"])
            clue = DiegeticDiagnosticClue(
                channel=DiagnosticChannel.INVESTIGATIVE_PRESS,
                source_agent="Agent_Tripartite_Pact",
                headline_or_memo="Social partners formalize a 3-year incomes pact, stabilizing collective bargaining benchmarks across industrial sectors.",
                trigger_delay_months=1,
            )
            eval_res.diagnostic_clues.append(clue)
            eval_res.payloads.extend([
                ClampedPolicyPayload(
                    source_agent="Agent_Tripartite_Pact",
                    policy_id=f"{policy_id}:wage_moderation",
                    target_variable=TargetVariable.WAGE_MODERATION_PACT,
                    impact_tier=ImpactTier.MODERATE_INCREASE,
                    lag_archetype=LagArchetype.PERSISTENT,
                    diegetic_diagnostic_clue=clue,
                ),
                ClampedPolicyPayload(
                    source_agent="Agent_Trust_Dividend",
                    policy_id=f"{policy_id}:credibility_dividend",
                    target_variable=TargetVariable.INSTITUTIONAL_CREDIBILITY,
                    impact_tier=ImpactTier.MINOR_INCREASE,
                    lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                ),
            ])
            eval_res.summary = "Bipartite social pact verified: industrial strikes suppressed and wage-price spirals moderated."
        else:
            eval_res.active_swarms.append("Corporatist, Oligarch & Street Power Swarm")
            eval_res.activated_agents.append("Agent_Union_Dualism")
            eval_res.summary = "Social partners lack trust: pact has limited ground enforcement."

        return eval_res

    @staticmethod
    def evaluate_deficit_and_markets(
        macro: MacroState,
        politics: PoliticalState,
        policy_id: str,
    ) -> SwarmEvaluation:
        """Evaluates bond market and fiscal watchdog reactions."""
        eval_res = SwarmEvaluation()
        deficit = macro.annualized_deficit_to_gdp
        spread = macro.fiscal.sovereign_spread_bps
        credibility = macro.expectations.institutional_credibility

        if deficit > 0.040 and credibility < 0.65:
            eval_res.active_swarms.append("Eurozone, Vigilante & Geopolitical Swarm")
            eval_res.activated_agents.extend(["Agent_Bond_Vigilante", "Agent_Brussels_Rulebook"])
            clue = DiegeticDiagnosticClue(
                channel=DiagnosticChannel.INVESTIGATIVE_PRESS,
                source_agent="Agent_Bond_Vigilante",
                headline_or_memo="European sovereign debt desks widen the spread on 10-year Bonos, demanding an updated Stability Programme trajectory.",
                trigger_delay_months=1,
            )
            eval_res.diagnostic_clues.append(clue)
            eval_res.payloads.append(
                ClampedPolicyPayload(
                    source_agent="Agent_Bond_Vigilante",
                    policy_id=f"{policy_id}:market_spread_push",
                    target_variable=TargetVariable.SOVEREIGN_SPREAD_NUDGE,
                    impact_tier=ImpactTier.MINOR_INCREASE,
                    lag_archetype=LagArchetype.IMMEDIATE_DECAY_12M,
                    diegetic_diagnostic_clue=clue,
                )
            )
            eval_res.summary = "Unfunded deficit expansion triggers bond vigilante repricing on sovereign debt."

        return eval_res


class GatingRouter:
    """Routes events to the top relevant MoE Swarms."""

    def __init__(self) -> None:
        self.swarm_engine = DialecticalSwarmEngine()

    def route_policy(
        self,
        domain: str,
        macro: MacroState,
        politics: PoliticalState,
        policy_id: str,
        context: Optional[Dict[str, any]] = None,
    ) -> SwarmEvaluation:
        ctx = context or {}
        if domain == "housing":
            return self.swarm_engine.evaluate_rent_policy(
                macro, politics, policy_id, ctx.get("has_supply_compact", False)
            )
        elif domain == "labor_pact":
            return self.swarm_engine.evaluate_social_pact(macro, politics, policy_id)
        elif domain == "fiscal":
            return self.swarm_engine.evaluate_deficit_and_markets(macro, politics, policy_id)
        return SwarmEvaluation(summary="No specialized swarm triggered.")
