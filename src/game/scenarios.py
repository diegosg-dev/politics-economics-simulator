"""
Calibrated Historical and Crisis Starting Scenarios.

Scenarios:
1. baseline_consensus: The Fragile Majority (Tick-0 balanced growth path).
2. stagflation_energy_shock: The Autumn Energy Shock (Oil spike, high inflation, rising interest rates).
3. sovereign_spread_crisis: On the Brink of the Troika (High debt, 440 bps spread, prorogued budget).
4. fragmented_cortes: The Minority Parliament (118 government seats, high censure risk).
"""

from __future__ import annotations

from typing import Dict

from src.hard_layer import BUDGET_SPENDING_KEYS, CohortId
from src.game.campaign import Campaign

SCENARIOS: Dict[str, Dict[str, str]] = {
    "baseline_consensus": {
        "title": "The Fragile Majority",
        "summary": "Balanced start: a 170-seat coalition that needs one more partner for every vote.",
    },
    "stagflation_energy_shock": {
        "title": "The Autumn Energy Shock",
        "summary": "Oil at $118, 5.8% inflation, the ECB hiking and the industrial unions restless.",
    },
    "sovereign_spread_crisis": {
        "title": "On the Brink of the Troika",
        "summary": "Debt at 116% of GDP, a legacy energy-subsidy hole, a prorogued budget and spreads at 440 bp.",
    },
    "fragmented_cortes": {
        "title": "The Minority Parliament",
        "summary": "Only 118 government seats and low cohesion: every bill is a negotiation.",
    },
}


def apply_scenario(campaign: Campaign, scenario_id: str) -> None:
    if scenario_id not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario_id}'. Choose one of: {', '.join(SCENARIOS)}.")
    hard = campaign.hard
    politics = campaign.politics
    st = hard.state
    pol = politics.state

    if scenario_id == "stagflation_energy_shock":
        # Global energy jump
        st.exogenous.oil_price = 118.0
        st.exogenous.ez_inflation_annual = 0.052
        st.exogenous.ecb_rate = 0.0425
        st.headline_cpi_annual = 0.058
        # Squeeze prime working class with mortgage resets
        st.cohorts[CohortId.PRIME_WORKING].avg_mortgage_rate_annual = 0.051
        # Strikes threat
        pol.stakeholders["industrial_unions"].ideological_satisfaction = -28.0
        pol.stakeholders["industrial_unions"].trust_score = -5.0
        pol.government_approval = 42.0
        politics._news(
            "The Financial & Market Daily",
            "Energy shock ripples through Eurozone as ECB raises rates to 4.25%",
            "High imported crude prices push domestic headline CPI to 5.8%.",
            "WARNING",
        )

    elif scenario_id == "sovereign_spread_crisis":
        f = st.fiscal
        f.sovereign_debt_bn = 1680.0
        f.sovereign_debt_long_bonos_bn = f.sovereign_debt_bn - f.sovereign_debt_short_letras_bn
        f.sovereign_spread_bps = 440.0
        f.treasury_cash_account_bn = 26.5
        # A legacy energy shield nobody had the votes to unwind: a real
        # structural hole (~3% of GDP), so the crisis does not defuse itself.
        f.spend_energy_subsidies_bn = 3.6
        st.expectations.institutional_credibility = 0.38
        st.expectations.expected_deficit_gdp_12m = 0.065
        st.budget.prorogued = True
        st.budget.phase = "PROROGUED"
        st.budget.years_prorogued = 1
        f.budget_prorogued = True
        # The prorogued baseline is the one in force today, subsidies included.
        spending = {key: float(getattr(f, key)) for key in BUDGET_SPENDING_KEYS}
        st.budget.baseline_spending_real_bn = dict(spending)
        st.budget.approved_spending_real_bn = dict(spending)
        st.budget.last_indexed_spending_real_bn = dict(spending)
        pol.stakeholders["brussels"].ideological_satisfaction = -45.0
        pol.stakeholders["technocrat_baron"].ideological_satisfaction = -35.0
        pol.government_approval = 35.0
        politics._news(
            "The Financial & Market Daily",
            "Bonos spread surges to 440 bps as debt-to-GDP crosses 116%",
            "Bond vigilantes demand emergency consolidation; Troika memorandum looms at 550 bps.",
            "WARNING",
        )

    elif scenario_id == "fragmented_cortes":
        # Narrow coalition
        pol.blocs["government_core"].seats = 118
        pol.blocs["regional_allies"].seats = 42
        pol.blocs["left_opposition"].seats = 35
        pol.blocs["liberal_opposition"].seats = 85
        pol.blocs["conservative_opposition"].seats = 70
        pol.government_cohesion = 48.0
        pol.political_capital = 50.0
        politics._news(
            "The Parliamentary Wire",
            "Fragmented Cortes opens session with government holding only 118 seats",
            "Passing any legislation will require multi-party negotiations across regional and left blocs.",
            "NEUTRAL",
        )

    # Re-sync briefing and logs
    politics._update_briefing(st)
    politics._log(f"Initialized campaign with scenario: {scenario_id}.")
