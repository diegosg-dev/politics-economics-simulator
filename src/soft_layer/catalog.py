"""Initial political roster and carefully bounded legislation catalogue."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.hard_layer.clamped_bridge import (
    ClampedPolicyPayload,
    DiagnosticChannel,
    DiegeticDiagnosticClue,
    ImpactTier,
    LagArchetype,
    TargetVariable,
)

from .state import BillState, ParliamentaryBloc, PoliticalState, StakeholderState


@dataclass(frozen=True)
class EffectSpec:
    target: TargetVariable
    tier: ImpactTier
    lag: LagArchetype
    clue: Optional[Tuple[DiagnosticChannel, str, int]] = None


@dataclass(frozen=True)
class BillDefinition:
    definition_id: str
    title: str
    summary: str
    political_cost: float
    controversy: float
    effects: Tuple[EffectSpec, ...]
    alignment: Dict[str, float] = field(default_factory=dict)
    sponsors: Tuple[str, ...] = ()


BILL_CATALOG: Dict[str, BillDefinition] = {
    "social_pact": BillDefinition(
        "social_pact",
        "Social Dialogue & Wage Moderation Pact",
        "A negotiated incomes pact trades industrial peace for predictable wage and price setting.",
        12.0,
        0.30,
        (
            EffectSpec(TargetVariable.WAGE_MODERATION_PACT, ImpactTier.MODERATE_INCREASE, LagArchetype.PERSISTENT),
            EffectSpec(TargetVariable.INSTITUTIONAL_CREDIBILITY, ImpactTier.MINOR_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
        ),
        {"government_core": 14, "regional_allies": 10, "left_opposition": 12, "liberal_opposition": 8, "conservative_opposition": 2},
        ("industrial_unions", "service_unions", "employers"),
    ),
    "rent_cap": BillDefinition(
        "rent_cap",
        "Emergency Tenancy Protection Act",
        "Caps rent growth without matching supply reform; tenant relief can divert homes into tourist lets.",
        10.0,
        0.68,
        (
            EffectSpec(TargetVariable.SECTOR_5_RENT_INFLATION, ImpactTier.MODERATE_DECREASE, LagArchetype.IMMEDIATE_DECAY_12M),
            EffectSpec(
                TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION,
                ImpactTier.MODERATE_INCREASE,
                LagArchetype.RAMP_UP_3_TO_9M,
                (DiagnosticChannel.TECHNICAL_MINISTRY_MEMO, "Land Registry detects falling long-term lease renewals alongside new tourist licences.", 2),
            ),
        ),
        {"government_core": 4, "regional_allies": 8, "left_opposition": 22, "liberal_opposition": -18, "conservative_opposition": -22},
        ("service_unions", "housing_movement"),
    ),
    "housing_supply": BillDefinition(
        "housing_supply",
        "Housing Supply & Regional Planning Compact",
        "Funds a slow housing pipeline and rewards regional cooperation rather than freezing prices.",
        14.0,
        0.42,
        (
            EffectSpec(TargetVariable.SECTOR_5_HOUSING_SUPPLY, ImpactTier.HIGH_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
            EffectSpec(TargetVariable.REGIONAL_EXECUTION_MULTIPLIER, ImpactTier.MINOR_INCREASE, LagArchetype.PERSISTENT),
        ),
        {"government_core": 10, "regional_allies": 20, "left_opposition": 8, "liberal_opposition": 10, "conservative_opposition": 4},
        ("regional_baron", "housing_movement", "infra_ceo"),
    ),
    "tech_compact": BillDefinition(
        "tech_compact",
        "Digital Industry & Research Compact",
        "Accepts short implementation disruption for delayed productivity and private-investment gains.",
        13.0,
        0.38,
        (
            EffectSpec(TargetVariable.SECTOR_4_TFP_GROWTH, ImpactTier.MODERATE_INCREASE, LagArchetype.J_CURVE_24M),
            EffectSpec(TargetVariable.PRIVATE_CAPEX_CONFIDENCE, ImpactTier.MINOR_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
        ),
        {"government_core": 10, "regional_allies": 4, "left_opposition": -4, "liberal_opposition": 18, "conservative_opposition": 14},
        ("tech_ceo", "economy_minister", "employers"),
    ),
    "fiscal_compact": BillDefinition(
        "fiscal_compact",
        "Credible Medium-Term Fiscal Compact",
        "A legislated consolidation path anchors deficit expectations and sovereign-market confidence.",
        15.0,
        0.62,
        (
            EffectSpec(TargetVariable.EXPECTED_DEFICIT_NUDGE, ImpactTier.MODERATE_DECREASE, LagArchetype.PERSISTENT),
            EffectSpec(TargetVariable.INSTITUTIONAL_CREDIBILITY, ImpactTier.MODERATE_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
        ),
        {"government_core": -4, "regional_allies": -10, "left_opposition": -24, "liberal_opposition": 22, "conservative_opposition": 24},
        ("technocrat_baron", "economy_minister", "bank_chair", "brussels"),
    ),
    "energy_relief": BillDefinition(
        "energy_relief",
        "Temporary Cost-of-Living Shield",
        "Immediate energy-price relief with a temporary, explicit fiscal-expectation cost.",
        9.0,
        0.40,
        (
            EffectSpec(TargetVariable.EXPECTED_INFLATION_NUDGE, ImpactTier.MINOR_DECREASE, LagArchetype.IMMEDIATE_DECAY_12M),
            EffectSpec(TargetVariable.EXPECTED_DEFICIT_NUDGE, ImpactTier.MINOR_INCREASE, LagArchetype.IMMEDIATE_DECAY_12M),
        ),
        {"government_core": 14, "regional_allies": 16, "left_opposition": 14, "liberal_opposition": -4, "conservative_opposition": -10},
        ("regional_baron", "pensioners", "service_unions"),
    ),
    "inspection_reform": BillDefinition(
        "inspection_reform",
        "Labour Inspection & Formalisation Reform",
        "Builds enforcement capacity and reduces incentives for shadow work and contract rotation.",
        11.0,
        0.46,
        (
            EffectSpec(TargetVariable.STATE_CAPACITY_XI, ImpactTier.MODERATE_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
            EffectSpec(TargetVariable.SHADOW_ECONOMY_PRESSURE, ImpactTier.MODERATE_DECREASE, LagArchetype.PERSISTENT),
            EffectSpec(TargetVariable.TEMP_CONTRACT_SUBSTITUTION, ImpactTier.MINOR_DECREASE, LagArchetype.PERSISTENT),
        ),
        {"government_core": 12, "regional_allies": 4, "left_opposition": 18, "liberal_opposition": -2, "conservative_opposition": -12},
        ("labour_minister", "industrial_unions", "service_unions"),
    ),
    "pension_sustainability": BillDefinition(
        "pension_sustainability",
        "Actuarial Pension & Silver Economy Reform",
        "Introduces sustainability factors to safeguard the reserve fund at the cost of pensioner friction.",
        14.0,
        0.65,
        (
            EffectSpec(TargetVariable.EXPECTED_DEFICIT_NUDGE, ImpactTier.MODERATE_DECREASE, LagArchetype.PERSISTENT),
            EffectSpec(TargetVariable.INSTITUTIONAL_CREDIBILITY, ImpactTier.MINOR_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
        ),
        {"government_core": -6, "regional_allies": -4, "left_opposition": -25, "liberal_opposition": 24, "conservative_opposition": 20},
        ("economy_minister", "technocrat_baron", "brussels"),
    ),
    "green_grid_acceleration": BillDefinition(
        "green_grid_acceleration",
        "Renewable Permitting & Grid Modernization Act",
        "Streamlines clean energy infrastructure capex, gradually reducing reliance on imported fossil fuels.",
        13.0,
        0.35,
        (
            EffectSpec(TargetVariable.PRIVATE_CAPEX_CONFIDENCE, ImpactTier.MODERATE_INCREASE, LagArchetype.RAMP_UP_3_TO_9M),
            EffectSpec(TargetVariable.SECTOR_3_EXPORT_COMPETITIVENESS, ImpactTier.MINOR_INCREASE, LagArchetype.PERSISTENT),
        ),
        {"government_core": 12, "regional_allies": 10, "left_opposition": 10, "liberal_opposition": 14, "conservative_opposition": 6},
        ("infra_ceo", "employers", "technocrat_baron"),
    ),
}


def create_initial_political_state() -> PoliticalState:
    state = PoliticalState()
    state.blocs = {
        "government_core": ParliamentaryBloc("government_core", "Government Social Democrats", "GOV", 132, True, 0.97, 74.0, color="#e85d75"),
        "regional_allies": ParliamentaryBloc("regional_allies", "Regional Parliamentary Allies", "REG", 38, True, 0.90, 55.0, color="#e7b44a"),
        "left_opposition": ParliamentaryBloc("left_opposition", "Left Opposition", "LEFT", 25, False, 0.95, 43.0, color="#a678de"),
        "liberal_opposition": ParliamentaryBloc("liberal_opposition", "Liberal Centre", "LIB", 89, False, 0.93, 38.0, color="#4fc3a1"),
        "conservative_opposition": ParliamentaryBloc("conservative_opposition", "Conservative Opposition", "CON", 66, False, 0.97, 22.0, color="#5b8def"),
    }
    roster = [
        ("chief_staff", "Elena Navarro", "Chief of Staff", "Executive", 0.35, 0.03, ["Institutional continuity"], "government_core", False, None),
        ("economy_minister", "Martín Vidal", "Economy & Finance Minister", "Fiscal Technocrats", 0.42, 0.08, ["Deficit below 3%", "No unfunded permanent commitments"], "government_core", True, "economy"),
        ("labour_minister", "Lucía Ferrer", "Labour & Social Security Minister", "Old Guard Labour", 0.36, 0.08, ["Pension indexation", "Permanent-contract protection"], "government_core", True, "labour"),
        ("welfare_minister", "Sofía León", "Health & Education Minister", "Old Guard Labour", 0.30, 0.06, ["Real health and education budgets"], "government_core", True, "welfare"),
        ("interior_minister", "Álvaro Santos", "Interior & Administration Minister", "Fiscal Technocrats", 0.28, 0.10, ["State capacity", "Constitutional legality"], "government_core", True, "interior"),
        ("technocrat_baron", "Ignacio Rovira", "Fiscal Technocrat Whip", "Fiscal Technocrats", 0.48, 0.15, ["Credible fiscal path"], "government_core", False, None),
        ("oldguard_baron", "Carmen Molina", "Old-Guard Parliamentary Baron", "Old Guard Labour", 0.48, 0.17, ["No pension cuts", "No labour deregulation"], "government_core", False, None),
        ("regional_baron", "Jon Aguirre", "Regional & Populist Baron", "Regional Barons", 0.55, 0.19, ["Regional transfers", "Territorial infrastructure"], "regional_allies", False, None),
        ("industrial_unions", "Marcos Ortega", "Industrial & Public Union Leader", "Labour", 0.42, 0.10, ["Real wages", "Permanent contracts"], "left_opposition", False, None),
        ("service_unions", "Nadia Beltrán", "Precariat & Service Union Leader", "Labour", 0.30, 0.12, ["Youth unemployment", "Rent burden"], "left_opposition", False, None),
        ("employers", "Rafael Quesada", "Employers' Confederation President", "Business", 0.45, 0.10, ["Labour-cost predictability", "Regulatory certainty"], "liberal_opposition", False, None),
        ("infra_ceo", "Paula Sanz", "Infrastructure & Renewables CEO", "Business", 0.28, 0.08, ["Public works pipeline", "Planning certainty"], "liberal_opposition", False, None),
        ("retail_ceo", "Hugo Miranda", "Retail & Logistics Magnate", "Business", 0.30, 0.12, ["Consumer demand", "No windfall taxation"], "conservative_opposition", False, None),
        ("bank_chair", "Beatriz Cifuentes", "Domestic Bank Chair", "Finance", 0.50, 0.14, ["Bank capital", "Orderly sovereign market"], "conservative_opposition", False, None),
        ("tech_ceo", "Daniel Costa", "Telecom & Technology CEO", "Business", 0.27, 0.08, ["R&D incentives", "High-skill migration"], "liberal_opposition", False, None),
        ("brussels", "Claire Dubois", "European Commission Representative", "Eurozone", 0.52, 0.04, ["Deficit rules", "Structural reforms"], "liberal_opposition", False, None),
        ("central_banker", "Henrik Weiss", "Supranational Central Banker", "Eurozone", 0.58, 0.02, ["Price stability", "Central-bank independence"], None, False, None),
        ("us_envoy", "Elizabeth Ward", "United States Ambassador", "Diplomatic", 0.20, 0.04, ["Digital taxation", "Defence commitments"], None, False, None),
        ("core_envoy", "Matthias Keller", "Franco-German Core Ambassador", "Diplomatic", 0.24, 0.04, ["Fiscal orthodoxy", "Auto supply chains"], "conservative_opposition", False, None),
        ("china_envoy", "Li Wei", "Chinese Ambassador", "Diplomatic", 0.22, 0.05, ["Port investment", "Market access"], None, False, None),
        ("south_envoy", "Samira El Mansouri", "North African & LatAm Envoy", "Diplomatic", 0.24, 0.05, ["Migration cooperation", "Agricultural trade"], "regional_allies", False, None),
        ("court_president", "Teresa Ibáñez", "Constitutional Court President", "Institution", 0.60, 0.01, ["Urgent necessity for decrees", "Separation of powers"], None, False, None),
        ("pensioners", "Antonio Ruiz", "Retirees' Movement Leader", "Civil Society", 0.30, 0.07, ["CPI-indexed pensions", "Healthcare access"], "left_opposition", False, None),
        ("housing_movement", "Irene Vargas", "Youth Housing Union Leader", "Civil Society", 0.28, 0.09, ["Rent burden", "Long-term housing supply"], "left_opposition", False, None),
        ("opposition_leader", "Javier de la Cruz", "Opposition Leader", "Opposition", 0.52, 0.22, ["Government accountability"], "conservative_opposition", False, None),
    ]
    for sid, name, role, faction, leverage, leak, red_lines, bloc, is_min, portfolio in roster:
        state.stakeholders[sid] = StakeholderState(
            stakeholder_id=sid,
            name=name,
            role=role,
            faction=faction,
            leverage_weight=leverage,
            leak_propensity=leak,
            red_lines=red_lines,
            linked_bloc=bloc,
            is_minister=is_min,
            ministry_portfolio=portfolio,
        )
    state.briefing = [
        "The legislature is open. Build a coalition before committing scarce political capital.",
        "The economic team reports a stable baseline, but debt and generational pressures leave little room for error.",
    ]
    return state


def payloads_for_bill(bill: BillState) -> List[ClampedPolicyPayload]:
    if bill.custom_payloads:
        return list(bill.custom_payloads)

    if bill.definition_id not in BILL_CATALOG:
        return []

    definition = BILL_CATALOG[bill.definition_id]
    payloads: List[ClampedPolicyPayload] = []
    for effect in definition.effects:
        clue = None
        if effect.clue:
            channel, text, delay = effect.clue
            clue = DiegeticDiagnosticClue(
                channel=channel,
                source_agent="Agent_Cobra_Supply_Freeze",
                headline_or_memo=text,
                trigger_delay_months=delay,
            )
        payloads.append(
            ClampedPolicyPayload(
                source_agent="Legislative_Bridge",
                policy_id=f"{bill.bill_id}:{effect.target.value}",
                target_variable=effect.target,
                impact_tier=effect.tier,
                lag_archetype=effect.lag,
                diegetic_diagnostic_clue=clue,
            )
        )
    return payloads
