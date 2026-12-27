"""The opening state of a country modelled on France.

The engine is homogeneous: a country with twice the euros and one and a half
times the people behaves like the original, only larger. France therefore starts
as a resized copy of the calibrated baseline, and then receives what really sets
it apart: more public spending, a larger deficit, far fewer informal jobs, lower
unemployment, fixed-rate mortgages and an earlier retirement.
"""

from __future__ import annotations

import math
from dataclasses import fields, is_dataclass

from .state import (
    CohortId,
    CountryBase,
    MacroState,
    SectorId,
    create_initial_spain_state,
)

MONTHLY_GDP = 246.0            # About 2,950 billion euros a year
POPULATION = {                 # Millions
    CohortId.CHILDREN: 14.0,
    CohortId.YOUTH_PRECARIAT: 12.8,
    CohortId.PRIME_WORKING: 19.0,
    CohortId.HIGH_SKILL: 6.2,
    CohortId.CAPITALISTS: 1.6,
    CohortId.RETIREES: 15.0,
}
PEOPLE_FIELDS = {"labor_indefinidos", "labor_temporales", "labor_shadow", "labor_erte", "baseline_total_labor",
                 "target_labor_demand", "vacancies", "monthly_hires", "monthly_layoffs"}
MONEY_FIELDS = {"capital_k", "capital_k_lag1", "baseline_capital_k", "baseline_exports_real", "baseline_imports_real",
                "basic_ed_pipeline", "higher_ed_pipeline", "rd_pipeline", "green_capex_pipeline"}
WAGE_FIELDS = {"monthly_wage_indef", "monthly_wage_temp", "monthly_wage_shadow", "avg_wage_w", "avg_wage_w_lag1"}


def resize(state: MacroState, money: float, people: float) -> None:
    """Multiply every amount of euros and every number of people in the state."""

    def factor(name: str) -> float:
        if name.endswith("_bn") or name in MONEY_FIELDS:
            return money
        if name.endswith(("_millions", "_thousands")) or name in PEOPLE_FIELDS:
            return people
        if name.endswith("_k") or name in WAGE_FIELDS:
            return money / people
        return 1.0

    def walk(node) -> None:
        for item in fields(node):
            value = getattr(node, item.name)
            if item.name == "base":
                continue
            if is_dataclass(value):
                walk(value)
            elif isinstance(value, dict):
                for child in value.values():
                    if is_dataclass(child):
                        walk(child)
            elif isinstance(value, bool):
                continue
            elif isinstance(value, float):
                setattr(node, item.name, value * factor(item.name))
            elif isinstance(value, list) and value and isinstance(value[0], float):
                setattr(node, item.name, [entry * factor(item.name) for entry in value])

    walk(state)


def create_initial_france_state() -> MacroState:
    state = create_initial_spain_state()
    total = sum(POPULATION.values())
    money, people = MONTHLY_GDP / 120.0, total / 48.0
    resize(state, money, people)
    f = state.fiscal

    # People. France is younger, and works a little less than its size suggests.
    for cid, population in POPULATION.items():
        cohort = state.cohorts[cid]
        cohort.population_millions = cohort.baseline_population_millions = population
        cohort.mpc *= 0.975                 # Demand that matches what France produces
        cohort.variable_rate_share = 0.05   # French mortgages are fixed-rate
    state.cohorts[CohortId.YOUTH_PRECARIAT].lfpr = 0.70
    state.cohorts[CohortId.PRIME_WORKING].lfpr = 0.90
    state.cohorts[CohortId.HIGH_SKILL].lfpr = 0.95
    state.num_households_millions = state.baseline_households_millions = (
        0.35 * POPULATION[CohortId.YOUTH_PRECARIAT]
        + 0.65 * (POPULATION[CohortId.PRIME_WORKING] + POPULATION[CohortId.HIGH_SKILL] + POPULATION[CohortId.CAPITALISTS])
        + 0.72 * POPULATION[CohortId.RETIREES]
    )

    state.shadow_economy_share_gdp = 0.05

    # Work: half the informal jobs of the baseline, most of them now declared.
    for sector in state.sectors.values():
        moved = 0.5 * sector.labor_shadow
        sector.labor_shadow -= moved
        sector.labor_indefinidos += moved
        fewer_temps = 0.15 * sector.labor_temporales
        sector.labor_temporales -= fewer_temps
        sector.labor_indefinidos += fewer_temps
    workers = sum(s.total_labor for s in state.sectors.values())
    force = sum(c.population_millions * c.lfpr for c in state.cohorts.values())
    unemployment = 0.076
    resized = force * (1.0 - unemployment) / workers
    for sector in state.sectors.values():
        sector.labor_indefinidos *= resized
        sector.labor_temporales *= resized
        sector.labor_shadow *= resized
    public = state.sectors[SectorId.PUBLIC_SECTOR]
    state.baseline_nairu = state.unemployment_rate = unemployment
    youth_ratio = 2.25
    state.youth_unemployment_rate = youth_ratio * unemployment + 0.018

    # Taxes and wages.
    f.corporate_tax_rate = 0.25
    f.vat_general, f.vat_reduced, f.vat_super_reduced = 0.20, 0.10, 0.055
    f.payroll_tax_rate_ss = 0.334
    f.wealth_tax_rate = 0.004
    f.inheritance_tax_rate = 0.12
    f.minimum_wage_smi_k = f.real_minimum_wage_smi_k = f.minimum_wage_reference_k = 1.823
    f.firing_cost_indef_months = 20.0
    for cid, rate in {
        CohortId.YOUTH_PRECARIAT: 0.12, CohortId.PRIME_WORKING: 0.19,
        CohortId.HIGH_SKILL: 0.32, CohortId.CAPITALISTS: 0.27,
    }.items():
        state.cohorts[cid].irpf_statutory_base = state.cohorts[cid].irpf_effective_rate = rate

    # Pensions: 14% of GDP, paid twelve times a year.
    f.retirement_age = 62.75
    f.monthly_pension_per_retiree_k = f.real_base_pension_per_retiree_k = 2.15
    f.new_retiree_pension_k = 2.15
    f.pension_replacement_rate_rho = 0.66
    f.min_pension_per_retiree_k = 1.10
    f.pension_reserve_fund_bn = 21.0     # Fonds de réserve pour les retraites

    # Public spending, billion euros a month.
    f.spend_healthcare_bn = f.baseline_spend_healthcare_bn = 20.5
    f.spend_basic_ed_bn = f.baseline_spend_basic_ed_bn = 8.6
    f.spend_higher_ed_fp_bn = f.baseline_spend_higher_ed_fp_bn = 3.4
    f.spend_rd_subsidies_bn, f.corporate_rd_tax_credit_bn = 2.4, 0.65
    f.spend_infrastructure_bn = 5.6
    f.spend_energy_subsidies_bn = 0.8
    f.spend_youth_hiring_bn = f.youth_hiring_reference_bn = 1.1
    f.spend_public_admin_bn = 7.2
    f.spend_regional_transfers_bn = 12.5
    execution = f.regional_execution_multiplier
    state.basic_ed_pipeline = [f.spend_basic_ed_bn * execution] * len(state.basic_ed_pipeline)
    state.higher_ed_pipeline = [f.spend_higher_ed_fp_bn * execution] * len(state.higher_ed_pipeline)
    research = f.spend_rd_subsidies_bn + f.corporate_rd_tax_credit_bn
    state.rd_pipeline = [research] * len(state.rd_pipeline)
    green = 0.35 * f.spend_infrastructure_bn + 0.50 * f.spend_energy_subsidies_bn
    state.green_capex_pipeline = [green] * len(state.green_capex_pipeline)

    # Debt and markets: 116% of GDP and a spread of 75 basis points over Germany.
    spread = 75.0
    f.sovereign_debt_bn = 3420.0
    f.sovereign_debt_short_letras_bn = 200.0
    f.sovereign_debt_long_bonos_bn = 3220.0
    f.avg_debt_coupon_rate = 0.0215
    f.sovereign_spread_bps = spread
    f.gov_interest_rate_annual = state.exogenous.ecb_rate + spread / 10000.0
    f.debt_to_gdp_target_bar = 1.10
    f.structural_collection_gap = STRUCTURAL_COLLECTION_GAP
    deficit = 0.054
    state.expectations.institutional_credibility = 0.74
    state.expectations.expected_deficit_gdp_12m = 0.7 * deficit + 0.3 * 0.020
    state.mortgage_rate_annual = state.mortgage_rate_lag1 = state.baseline_mortgage_rate = (
        state.exogenous.ecb_rate + 0.6 * spread / 10000.0 + 0.012
    )
    f.spread_theta_3 = (
        f.spread_theta_1 * (f.sovereign_debt_bn / (12.0 * MONTHLY_GDP) - f.debt_to_gdp_target_bar)
        + f.spread_theta_2 * state.expectations.expected_deficit_gdp_12m
        + math.log(1.0 - spread / f.spread_max_bps)
    ) / state.expectations.institutional_credibility

    # Energy, homes and births.
    state.green_energy_share = state.baseline_green_energy_share = 0.34
    state.fertility_rate = 1.60
    state.labor_immigration_monthly_thousands = 24.0
    state.brain_drain_monthly_thousands = 4.0
    state.net_migration_monthly_thousands = 20.0

    state.base = CountryBase(
        code="fr",
        money=money,
        people=people,
        monthly_gdp=MONTHLY_GDP,
        unemployment=unemployment,
        youth_unemployment=state.youth_unemployment_rate,
        youth_unemployment_ratio=youth_ratio,
        nairu_floor=0.045,
        nairu_ceiling=0.20,
        spread_bps=spread,
        corporate_tax=f.corporate_tax_rate,
        minimum_wage_k=f.minimum_wage_smi_k,
        firing_cost=f.firing_cost_indef_months,
        labor_tax_wedge=0.19 + f.payroll_tax_rate_ss,
        retirement_age=f.retirement_age,
        retirement_floor=60.0,
        extra_pay_months=(),
        public_payroll_bn=f.spend_healthcare_bn + f.spend_basic_ed_bn + f.spend_higher_ed_fp_bn + f.spend_public_admin_bn,
        public_permanent=public.labor_indefinidos,
        public_temporary=public.labor_temporales,
        admin_bn=f.spend_public_admin_bn,
        regional_bn=f.spend_regional_transfers_bn,
        infrastructure_bn=f.spend_infrastructure_bn,
        research_bn=research,
        green_capex_bn=green,
        energy_support_bn=f.spend_energy_subsidies_bn,
        youth_hiring_bn=f.spend_youth_hiring_bn,
        higher_ed_bn=f.spend_higher_ed_fp_bn,
        health_bn=f.spend_healthcare_bn,
        basic_ed_bn=f.spend_basic_ed_bn,
        brain_drain_thousands=4.0,
        immigration_thousands=24.0,
        fertility=1.60,
        youth_income=money,
        youth_temp_share=0.21,
        poverty_rate=0.150,
        income_gini=0.300,
        state_capacity=0.82,
        credibility=0.78,
        # France lives with a deficit that would alarm others. The automatic
        # surcharge only starts when it slips further.
        fiscal_rule_trigger=0.065,
        fiscal_rule_release=0.050,
        usual_deficit=deficit,
        green_share=state.green_energy_share,
    )
    f.state_capacity_xi = state.base.state_capacity
    return state


# Statutory tax that never arrives; solved for a deficit that stays near 5.5% of GDP.
STRUCTURAL_COLLECTION_GAP = 0.205
