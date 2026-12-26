"""
Section 5.4 & 5.5: The Clamped Deterministic Translation Bridge (Anti-Explosion Guardrail)
& Diegetic Diagnostic Telegraphing.

Micro-agents are strictly forbidden from outputting raw floating-point numbers or arbitrary
multipliers. Instead, every micro-agent outputs a validated JSON payload containing Discrete
Enum Tiers and Standardized Lag Curve Archetypes, which a deterministic lookup table translates
into mathematically safe, bounded deltas.
"""

from __future__ import annotations
from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class TargetVariable(str, Enum):
    """Discrete target variables in the Hard Layer that DMaster micro-agents can nudge."""
    SECTOR_5_RENT_INFLATION = "SECTOR_5_RENT_INFLATION"
    SECTOR_5_TO_6_TOURIST_DIVERSION = "SECTOR_5_TO_6_TOURIST_DIVERSION"
    SECTOR_5_HOUSING_SUPPLY = "SECTOR_5_HOUSING_SUPPLY"
    REGIONAL_EXECUTION_MULTIPLIER = "REGIONAL_EXECUTION_MULTIPLIER"
    SHADOW_ECONOMY_PRESSURE = "SHADOW_ECONOMY_PRESSURE"
    TEMP_CONTRACT_SUBSTITUTION = "TEMP_CONTRACT_SUBSTITUTION"
    WAGE_MODERATION_PACT = "WAGE_MODERATION_PACT"
    INSTITUTIONAL_CREDIBILITY = "INSTITUTIONAL_CREDIBILITY"
    STATE_CAPACITY_XI = "STATE_CAPACITY_XI"
    EXPECTED_INFLATION_NUDGE = "EXPECTED_INFLATION_NUDGE"
    EXPECTED_DEFICIT_NUDGE = "EXPECTED_DEFICIT_NUDGE"
    SOVEREIGN_SPREAD_NUDGE = "SOVEREIGN_SPREAD_NUDGE"
    SECTOR_3_EXPORT_COMPETITIVENESS = "SECTOR_3_EXPORT_COMPETITIVENESS"
    SECTOR_4_TFP_GROWTH = "SECTOR_4_TFP_GROWTH"
    PRIVATE_CAPEX_CONFIDENCE = "PRIVATE_CAPEX_CONFIDENCE"
    COHORT_5_DIVIDEND_CAPTURE = "COHORT_5_DIVIDEND_CAPTURE"


class ImpactTier(str, Enum):
    """Clamped Impact Tiers (Section 5.4)."""
    SEVERE_DECREASE = "SEVERE_DECREASE"
    MODERATE_DECREASE = "MODERATE_DECREASE"
    MINOR_DECREASE = "MINOR_DECREASE"
    NEUTRAL = "NEUTRAL"
    MINOR_INCREASE = "MINOR_INCREASE"
    MODERATE_INCREASE = "MODERATE_INCREASE"
    HIGH_INCREASE = "HIGH_INCREASE"


class LagArchetype(str, Enum):
    """Standardized Lag Curve Archetypes (Section 5.4)."""
    IMMEDIATE_DECAY_12M = "IMMEDIATE_DECAY_12M"
    RAMP_UP_3_TO_9M = "RAMP_UP_3_TO_9M"
    J_CURVE_24M = "J_CURVE_24M"
    PERSISTENT = "PERSISTENT"


class DiagnosticChannel(str, Enum):
    """Section 5.5: In-world channels for Diegetic Diagnostic Clues."""
    TECHNICAL_MINISTRY_MEMO = "TECHNICAL_MINISTRY_MEMO"
    INVESTIGATIVE_PRESS = "INVESTIGATIVE_PRESS"
    MINISTERIAL_AUDIT = "MINISTERIAL_AUDIT"


class DiegeticDiagnosticClue(BaseModel):
    """Structured diegetic clue emitted when a Friction, Cobra Effect, or Slow-Walk agent activates."""
    model_config = ConfigDict(extra="forbid")

    channel: DiagnosticChannel
    source_agent: str = Field(..., min_length=3, max_length=80)
    headline_or_memo: str = Field(..., min_length=10, max_length=500)
    trigger_delay_months: int = Field(default=1, ge=0, le=6)


class ClampedPolicyPayload(BaseModel):
    """
    Validated JSON Schema output by DMaster Micro-Agents.
    Strictly forbids raw floats or arbitrary multipliers (`extra='forbid'`).
    """
    model_config = ConfigDict(extra="forbid")

    source_agent: str = Field(..., min_length=3, max_length=80)
    policy_id: str = Field(..., min_length=2, max_length=80)
    target_variable: TargetVariable
    impact_tier: ImpactTier
    lag_archetype: LagArchetype
    diegetic_diagnostic_clue: Optional[DiegeticDiagnosticClue] = None


# Deterministic unit weights for each ImpactTier
IMPACT_TIER_MULTIPLIER: Dict[ImpactTier, float] = {
    ImpactTier.SEVERE_DECREASE: -1.00,
    ImpactTier.MODERATE_DECREASE: -0.55,
    ImpactTier.MINOR_DECREASE: -0.25,
    ImpactTier.NEUTRAL: 0.00,
    ImpactTier.MINOR_INCREASE: +0.25,
    ImpactTier.MODERATE_INCREASE: +0.55,
    ImpactTier.HIGH_INCREASE: +1.00,
}

# Maximum safe monthly delta per unit of ImpactTier (=1.0) and cumulative cap across all stacked laws
# Tuple: (base_monthly_effect_at_tier_1, max_abs_cumulative_clamp)
TARGET_VARIABLE_BOUNDS: Dict[TargetVariable, tuple[float, float]] = {
    TargetVariable.SECTOR_5_RENT_INFLATION: (0.055, 0.110),          # Annualized rent inflation delta (+/- 11% max)
    TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION: (0.035, 0.080),  # Share of housing diverted to tourist lets
    TargetVariable.SECTOR_5_HOUSING_SUPPLY: (3.60, 8.00),            # Housing stock index delta
    TargetVariable.REGIONAL_EXECUTION_MULTIPLIER: (0.12, 0.25),      # Delta to eta_{reg,t}
    TargetVariable.SHADOW_ECONOMY_PRESSURE: (0.025, 0.060),          # Delta to shadow labor share
    TargetVariable.TEMP_CONTRACT_SUBSTITUTION: (0.035, 0.080),       # Delta to temporary contract share
    TargetVariable.WAGE_MODERATION_PACT: (0.015, 0.035),             # Annualized wage moderation nudge
    TargetVariable.INSTITUTIONAL_CREDIBILITY: (0.10, 0.25),          # Delta to Credibility_t
    TargetVariable.STATE_CAPACITY_XI: (0.08, 0.20),                  # Delta to Xi_t
    TargetVariable.EXPECTED_INFLATION_NUDGE: (0.012, 0.030),         # Delta to E_t[pi_{t+12}]
    TargetVariable.EXPECTED_DEFICIT_NUDGE: (0.015, 0.035),           # Delta to E_t[Deficit/Y]
    TargetVariable.SOVEREIGN_SPREAD_NUDGE: (65.0, 160.0),            # Direct bps risk premium nudge
    TargetVariable.SECTOR_3_EXPORT_COMPETITIVENESS: (0.60, 1.50),    # Monthly EUR Bn net export shift
    TargetVariable.SECTOR_4_TFP_GROWTH: (0.0035, 0.0080),            # Monthly TFP growth impulse
    TargetVariable.PRIVATE_CAPEX_CONFIDENCE: (8.0, 20.0),            # Business confidence points
    TargetVariable.COHORT_5_DIVIDEND_CAPTURE: (0.45, 1.20),          # Monthly EUR Bn subsidy capture
}


def compute_lag_weight(lag_archetype: LagArchetype, elapsed_months: int) -> float:
    """
    Returns the temporal envelope weight in [-0.5, 1.0] at `elapsed_months` (0, 1, 2, ...)
    since the policy schedule was activated.
    """
    if elapsed_months < 0:
        return 0.0

    if lag_archetype == LagArchetype.IMMEDIATE_DECAY_12M:
        # Full impact at month 0, decaying linearly to 0 over 12 months
        if elapsed_months >= 12:
            return 0.0
        return max(0.0, 1.0 - (elapsed_months / 12.0))

    if lag_archetype == LagArchetype.RAMP_UP_3_TO_9M:
        # Zero for months 0-2, linear ramp from month 3 to full strength at month 9, persistent thereafter
        if elapsed_months < 3:
            return 0.0
        if elapsed_months >= 9:
            return 1.0
        return (elapsed_months - 2) / 7.0

    if lag_archetype == LagArchetype.J_CURVE_24M:
        # Months 0..5: Transitional disruption (opposite sign -0.45)
        # Months 6..11: Crossover recovery from -0.30 to +0.20
        # Months 12..24: Ramp up to +1.00 structural gain
        if elapsed_months <= 5:
            return -0.45
        if elapsed_months <= 11:
            progress = (elapsed_months - 5) / 6.0
            return -0.45 + progress * 0.65  # reaches +0.20 at month 11
        if elapsed_months <= 24:
            progress = (elapsed_months - 11) / 13.0
            return 0.20 + progress * 0.80   # reaches +1.00 at month 24
        return 1.00

    if lag_archetype == LagArchetype.PERSISTENT:
        return 1.00

    return 0.0


class ActivePolicySchedule(BaseModel):
    """Tracks an active clamped policy schedule across monthly ticks."""
    payload: ClampedPolicyPayload
    start_month: int
    clue_emitted: bool = False
    strength: float = 1.0  # How well it works in practice. Set by the game, never by an agent.


class ClampedBridgeEngine:
    """
    Manages all active DMaster micro-agent schedules, computes bounded monthly parameter
    offsets with anti-explosion clamping, and dispatches diegetic diagnostic clues.
    """

    def __init__(self) -> None:
        self.active_schedules: List[ActivePolicySchedule] = []
        self.emitted_clues_history: List[tuple[int, DiegeticDiagnosticClue]] = []

    def register_payload(self, payload: ClampedPolicyPayload, current_month: int, strength: float = 1.0) -> None:
        """Validates and registers a new ClampedPolicyPayload into the active schedule list."""
        validated = ClampedPolicyPayload.model_validate(payload)
        self.active_schedules.append(
            ActivePolicySchedule(payload=validated, start_month=current_month, strength=strength)
        )

    def register_raw_json(self, raw_dict: dict, current_month: int) -> ClampedPolicyPayload:
        """Validates a raw dict/JSON from an LLM micro-agent against the strict Pydantic schema."""
        validated = ClampedPolicyPayload.model_validate(raw_dict)
        self.active_schedules.append(
            ActivePolicySchedule(payload=validated, start_month=current_month)
        )
        return validated

    def revoke_policy(self, policy_id: str) -> int:
        """Withdraw every schedule belonging to a bill and return the count.

        Legislative effects use ``bill_id:target`` identifiers. Supporting both
        that prefix and an exact identifier keeps ordinary micro-agent policies
        revocable without weakening the numeric clamps.
        """
        prefix = f"{policy_id}:"
        retained = [
            schedule for schedule in self.active_schedules
            if schedule.payload.policy_id != policy_id
            and not schedule.payload.policy_id.startswith(prefix)
        ]
        revoked = len(self.active_schedules) - len(retained)
        self.active_schedules = retained
        return revoked

    def compute_clamped_offsets(
        self, current_month: int
    ) -> tuple[Dict[TargetVariable, float], List[DiegeticDiagnosticClue]]:
        """
        Evaluates all active policy schedules at `current_month`, sums their lag-weighted
        impacts per TargetVariable, clamps each total strictly within TARGET_VARIABLE_BOUNDS,
        and returns any DiegeticDiagnosticClues due this tick.
        """
        raw_totals: Dict[TargetVariable, float] = {tv: 0.0 for tv in TargetVariable}
        clues_due: List[DiegeticDiagnosticClue] = []

        for sched in self.active_schedules:
            elapsed = current_month - sched.start_month
            if elapsed < 0:
                continue

            tv = sched.payload.target_variable
            tier_mult = IMPACT_TIER_MULTIPLIER[sched.payload.impact_tier]
            lag_w = compute_lag_weight(sched.payload.lag_archetype, elapsed)
            base_effect, _ = TARGET_VARIABLE_BOUNDS[tv]

            raw_totals[tv] += tier_mult * lag_w * base_effect * sched.strength

            # Check if a diegetic diagnostic clue should be emitted on this tick
            clue = sched.payload.diegetic_diagnostic_clue
            if clue is not None and not sched.clue_emitted:
                if elapsed >= clue.trigger_delay_months:
                    sched.clue_emitted = True
                    clues_due.append(clue)
                    self.emitted_clues_history.append((current_month, clue))

        # Apply strict anti-explosion cumulative clamp per TargetVariable
        clamped_totals: Dict[TargetVariable, float] = {}
        for tv, val in raw_totals.items():
            _, max_clamp = TARGET_VARIABLE_BOUNDS[tv]
            clamped_totals[tv] = max(-max_clamp, min(max_clamp, val))

        return clamped_totals, clues_due
