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

from src.i18n import ByCountry, is_french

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


def _french_bills() -> Dict[str, BillDefinition]:
    from src.french.politics import BILLS
    return BILLS


SPANISH_BILLS: Dict[str, BillDefinition] = {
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
        {
            "government_core": 12, "social": 26, "common": 32, "national": -7, "basque_left": 14,
            "horizon": 15, "galicia": 12, "basque": 10, "catalan": 10, "islands": 8,
            "south": 7, "levant": 15, "navarre": 5, "neighbours": 19,
        },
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
        {
            "government_core": -24, "social": 30, "common": 34, "national": -32, "basque_left": 23,
            "horizon": 24, "galicia": 18, "basque": -8, "catalan": -14, "islands": -8,
            "south": 19, "levant": 18, "navarre": -12, "neighbours": 40,
        },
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
        {
            "government_core": 10, "social": 10, "common": 12, "national": -9, "basque_left": 10,
            "horizon": 12, "galicia": 13, "basque": 16, "catalan": 10, "islands": 15,
            "south": 8, "levant": 12, "navarre": 8, "neighbours": 7,
        },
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
        {
            "government_core": 10, "social": -8, "common": -6, "national": 9, "basque_left": 0,
            "horizon": -4, "galicia": 2, "basque": 12, "catalan": 12, "islands": 6,
            "south": 0, "levant": 9, "navarre": 7, "neighbours": -10,
        },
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
        {
            "government_core": 14, "social": -18, "common": -24, "national": 14, "basque_left": -20,
            "horizon": -12, "galicia": -12, "basque": 6, "catalan": 9, "islands": 0,
            "south": -8, "levant": -5, "navarre": 9, "neighbours": -14,
        },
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
        {
            "government_core": 14, "social": 19, "common": 26, "national": 4, "basque_left": 14,
            "horizon": 12, "galicia": 15, "basque": 8, "catalan": 3, "islands": 18,
            "south": 18, "levant": 12, "navarre": 7, "neighbours": 23,
        },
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
        {
            "government_core": 0, "social": 12, "common": 29, "national": -17, "basque_left": 16,
            "horizon": 12, "galicia": 12, "basque": -4, "catalan": -9, "islands": 4,
            "south": 15, "levant": 15, "navarre": 0, "neighbours": 18,
        },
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
        {
            "government_core": 8, "social": -18, "common": -25, "national": -4, "basque_left": -22,
            "horizon": -12, "galicia": -12, "basque": 4, "catalan": 8, "islands": -2,
            "south": -8, "levant": -2, "navarre": 7, "neighbours": -17,
        },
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
        {
            "government_core": 12, "social": 12, "common": 10, "national": -10, "basque_left": 6,
            "horizon": 3, "galicia": -7, "basque": 11, "catalan": 8, "islands": 14,
            "south": 5, "levant": 15, "navarre": 6, "neighbours": 3,
        },
        ("infra_ceo", "employers", "technocrat_baron"),
    ),
}


BILL_CATALOG = ByCountry(SPANISH_BILLS, _french_bills)


def create_initial_political_state() -> PoliticalState:
    if is_french():
        from src.french.politics import create_french_political_state
        return create_french_political_state()
    return create_spanish_political_state()


def create_spanish_political_state() -> PoliticalState:
    state = PoliticalState()
    # Fictional legislature. Cabinet membership is distinct from outside support.
    parties = [
        ParliamentaryBloc("neighbours", "Barrio en Pie", "BeP", 1, False, 1, 21, color="#81355a"),
        ParliamentaryBloc("common", "Plaza Común", "PC", 10, False, .98, 29, color="#bc397a"),
        ParliamentaryBloc("social", "Alianza Social", "AS", 117, False, .99, 32, color="#d83c40"),
        ParliamentaryBloc("south", "Sur Abierto", "Sur", 4, False, 1, 33, color="#ce6754",
                          territory="Andalusia", negotiator="south_whip", demand="Bring Andalusian farm workers into the hearings"),
        ParliamentaryBloc("basque_left", "Herri Sarea", "HS", 7, False, 1, 28, color="#799923",
                          territory="Basque Country & Navarre", negotiator="basque_left_whip", demand="Include municipal housing and care services in implementation talks"),
        ParliamentaryBloc("horizon", "Horitzó Català", "HC", 11, False, .99, 33, color="#d99718",
                          territory="Catalonia", negotiator="horizon_whip", demand="Give the Generalitat a seat on the implementation committee"),
        ParliamentaryBloc("galicia", "Galicia Viva", "GV", 2, False, 1, 38, color="#56a8d7",
                          territory="Galicia", negotiator="galicia_whip", demand="Publish a separate impact assessment for rural Galicia"),
        ParliamentaryBloc("levant", "Llevant Verd", "LV", 2, False, 1, 37, color="#ec8439",
                          territory="Valencian Community", negotiator="levant_whip", demand="Give Valencian municipalities a formal review of water and land use"),
        ParliamentaryBloc("basque", "Euskal Bidea", "EB", 3, False, 1, 47, color="#11745b",
                          territory="Basque Country", negotiator="regional_baron", demand="Review the bill with the Basque treasury under the Concierto Económico"),
        ParliamentaryBloc("catalan", "Pacte Català", "PaC", 5, False, 1, 41, color="#159d9e",
                          territory="Catalonia", negotiator="catalan_whip", demand="Negotiate the timetable bilaterally with the Generalitat"),
        ParliamentaryBloc("islands", "Voz Insular", "VI", 2, False, 1, 51, color="#8270a9",
                          territory="Canary Islands", negotiator="islands_whip", demand="Review the extra cost of delivering services on the islands"),
        ParliamentaryBloc("navarre", "Fuero Navarro", "FN", 1, False, 1, 60, color="#35496f",
                          territory="Navarre", negotiator="navarre_whip", demand="Consult the Parliament of Navarre on its fiscal powers"),
        ParliamentaryBloc("government_core", "Unión Cívica", "UC", 133, True, .99, 76, color="#226ac0"),
        ParliamentaryBloc("national", "Raíz Nacional", "RN", 52, False, .99, 56, color="#539a34",
                          confidence_partner=True),
    ]
    state.blocs = {party.bloc_id: party for party in parties}
    roster = [
        ("chief_staff", "Elena Navarro", "Chief of Staff", "Executive", 0.35, 0.03, ["Institutional continuity"], "government_core", False, None),
        ("economy_minister", "Martín Vidal", "Economy & Finance Minister", "UC · Fiscal wing", 0.42, 0.08, ["Deficit below 3%", "No unfunded permanent commitments"], "government_core", True, "economy"),
        ("labour_minister", "Lucía Ferrer", "Deputy PM and Labour Minister", "UC · Social wing", 0.36, 0.08, ["Pension indexation", "Permanent-contract protection"], "government_core", True, "labour"),
        ("welfare_minister", "Sofía León", "Health & Education Minister", "UC · Social wing", 0.30, 0.06, ["Real health and education budgets"], "government_core", True, "welfare"),
        ("interior_minister", "Álvaro Santos", "Interior & Administration Minister", "UC · Fiscal wing", 0.28, 0.10, ["State capacity", "Constitutional legality"], "government_core", True, "interior"),
        ("technocrat_baron", "Ignacio Rovira", "UC parliamentary whip", "UC · Fiscal wing", 0.48, 0.15, ["Credible fiscal path"], "government_core", False, None),
        ("oldguard_baron", "Carmen Molina", "UC parliamentary veteran", "UC · Social wing", 0.48, 0.17, ["Contributory pensions", "Small business payrolls"], "government_core", False, None),
        ("regional_baron", "Jon Aguirre", "Euskal Bidea spokesperson in Congress", "Euskal Bidea", 0.55, 0.19, ["Basque fiscal autonomy", "Regional transfers"], "basque", False, None),
        ("horizon_whip", "Laia Soler", "Horitzó spokesperson in Congress", "Horitzó", .51, .12, ["Catalan public services", "Rodalies commuter rail"], "horizon", False, None),
        ("catalan_whip", "Pau Serra", "Pacte parliamentary negotiator", "Pacte", .53, .21, ["Bilateral negotiations", "Catalan fiscal powers"], "catalan", False, None),
        ("basque_left_whip", "Ane Larrea", "Herri Sarea spokesperson in Congress", "Herri Sarea", .46, .10, ["Public housing", "Municipal autonomy"], "basque_left", False, None),
        ("galicia_whip", "Uxía Castro", "Galicia Viva parliamentary negotiator", "Galicia Viva", .32, .12, ["Rural services", "Galician rail links"], "galicia", False, None),
        ("islands_whip", "Marta Cabrera", "Canary Islands delegate", "Voz Insular", .30, .08, ["Island transport costs", "Canary economic and fiscal regime"], "islands", False, None),
        ("national_whip", "Rodrigo Valdés", "Raíz Nacional parliamentary whip", "Raíz Nacional", .40, .19, ["Central government powers", "Lower taxes"], "national", False, None),
        ("south_whip", "Rocío Montes", "Andalusian spokesperson", "Sur Abierto", .32, .12, ["Seasonal workers", "Rural healthcare"], "south", False, None),
        ("levant_whip", "Vicent Riera", "Valencian delegate", "Llevant Verd", .32, .12, ["Water policy", "Regional investment"], "levant", False, None),
        ("navarre_whip", "Inés Arrieta", "Navarre delegate", "Fuero Navarro", .30, .08, ["Fiscal charter", "Local infrastructure"], "navarre", False, None),
        ("common_whip", "Clara Robles", "Left parliamentary spokesperson", "Plaza Común", .42, .12, ["Collective bargaining", "Public housing"], "common", False, None),
        ("neighbours_whip", "Óscar Valle", "Independent urban left deputy", "Barrio en Pie", .20, .14, ["Evictions", "Tenant rights"], "neighbours", False, None),
        ("industrial_unions", "Marcos Ortega", "Industrial & Public Union Leader", "Labour", 0.42, 0.10, ["Real wages", "Permanent contracts"], None, False, None),
        ("service_unions", "Nadia Beltrán", "Precariat & Service Union Leader", "Labour", 0.30, 0.12, ["Youth unemployment", "Rent burden"], None, False, None),
        ("employers", "Rafael Quesada", "Employers' Confederation President", "Business", 0.45, 0.10, ["Labour-cost predictability", "Regulatory certainty"], None, False, None),
        ("infra_ceo", "Paula Sanz", "Infrastructure & Renewables CEO", "Business", 0.28, 0.08, ["Public works pipeline", "Planning certainty"], None, False, None),
        ("retail_ceo", "Hugo Miranda", "Retail & Logistics Magnate", "Business", 0.30, 0.12, ["Consumer demand", "No windfall taxation"], None, False, None),
        ("bank_chair", "Beatriz Cifuentes", "Domestic Bank Chair", "Finance", 0.50, 0.14, ["Bank capital", "Orderly sovereign market"], None, False, None),
        ("tech_ceo", "Daniel Costa", "Telecom & Technology CEO", "Business", 0.27, 0.08, ["R&D incentives", "High-skill migration"], None, False, None),
        ("brussels", "Claire Dubois", "European Commission Representative", "Eurozone", 0.52, 0.04, ["Deficit rules", "Structural reforms"], None, False, None),
        ("central_banker", "Henrik Weiss", "Supranational Central Banker", "Eurozone", 0.58, 0.02, ["Price stability", "Central-bank independence"], None, False, None),
        ("us_envoy", "Elizabeth Ward", "United States Ambassador", "Diplomatic", 0.20, 0.04, ["Digital taxation", "Defence commitments"], None, False, None),
        ("core_envoy", "Matthias Keller", "Franco-German Core Ambassador", "Diplomatic", 0.24, 0.04, ["Fiscal orthodoxy", "Auto supply chains"], None, False, None),
        ("china_envoy", "Li Wei", "Chinese Ambassador", "Diplomatic", 0.22, 0.05, ["Port investment", "Market access"], None, False, None),
        ("south_envoy", "Samira El Mansouri", "North African & LatAm Envoy", "Diplomatic", 0.24, 0.05, ["Migration cooperation", "Agricultural trade"], None, False, None),
        ("court_president", "Teresa Ibáñez", "Constitutional Court President", "Institution", 0.60, 0.01, ["Urgent necessity for decrees", "Separation of powers"], None, False, None),
        ("pensioners", "Antonio Ruiz", "Retirees' Movement Leader", "Civil Society", 0.30, 0.07, ["CPI-indexed pensions", "Healthcare access"], None, False, None),
        ("housing_movement", "Irene Vargas", "Youth Housing Union Leader", "Civil Society", 0.28, 0.09, ["Rent burden", "Long-term housing supply"], None, False, None),
        ("opposition_leader", "Javier de la Cruz", "Leader of the opposition", "Alianza Social", 0.52, 0.22, ["Government accountability", "Regional funding parity"], "social", False, None),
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
        "Unión Cívica governs alone with 133 seats. Raíz Nacional backed your investiture with 52 votes but refused cabinet posts.",
        "Javier de la Cruz leads the 117-seat Alianza Social. He will negotiate on wages and housing if the unions have a seat at the table.",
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
