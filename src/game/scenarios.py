"""
Calibrated Historical and Crisis Starting Scenarios.

Scenarios:
1. baseline_consensus: The Fragile Majority (Tick-0 balanced growth path).
2. stagflation_energy_shock: The Autumn Energy Shock (Oil spike, high inflation, rising interest rates).
3. sovereign_spread_crisis: On the Brink of the Troika (High debt, 440 bps spread, prorogued budget).
4. fragmented_cortes: The Minority Parliament (118 UC seats, high censure risk).
"""

from __future__ import annotations
from typing import Dict, Any

from src.i18n import country, tr
from src.hard_layer import CohortId, SectorId
from src.game.campaign import Campaign


def apply_scenario(campaign: Campaign, scenario_id: str) -> None:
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
            tr("Energy shock ripples through Eurozone as ECB raises rates to 4.25%"),
            tr("High imported crude prices push domestic headline CPI to 5.8%."),
            "WARNING",
        )

    elif scenario_id == "sovereign_spread_crisis":
        st.fiscal.sovereign_debt_bn = 1680.0 if country().code == "es" else 3700.0
        st.fiscal.sovereign_spread_bps = 440.0
        st.fiscal.treasury_cash_account_bn = 26.5 * st.base.money
        st.expectations.institutional_credibility = 0.38
        st.budget.prorogued = True
        st.budget.phase = "PROROGUED"
        st.budget.years_prorogued = 1
        pol.stakeholders["brussels"].ideological_satisfaction = -45.0
        pol.stakeholders["technocrat_baron"].ideological_satisfaction = -35.0
        pol.government_approval = 35.0
        politics._news(
            "The Financial & Market Daily",
            tr("Bonos spread surges to {spread} bps as debt-to-GDP crosses {debt}%", spread=440, debt=116 if country().code == "es" else 125),
            tr("Bond vigilantes demand emergency consolidation; Troika memorandum looms at 550 bps."),
            "WARNING",
        )

    elif scenario_id == "fragmented_cortes":
        # Narrow coalition
        core, social, common = (118, 126, 16) if country().code == "es" else (158, 170, 70)
        pol.blocs["government_core"].seats = core
        pol.blocs["social"].seats = social
        pol.blocs["common"].seats = common
        pol.government_cohesion = 48.0
        pol.political_capital = 50.0
        politics._news(
            "The Parliamentary Wire",
            tr("Fragmented Cortes opens session with {name} holding {seats} seats", name=pol.blocs["government_core"].name, seats=core),
            tr("Even with all {seats} votes from {name}, you need regional votes or abstentions.",
               seats=pol.blocs["national"].seats, name=pol.blocs["national"].name),
            "NEUTRAL",
        )

    # Re-sync briefing and logs
    politics._update_briefing(st)
    politics._log(tr("Initialized campaign with scenario: {scenario_id}.", scenario_id=scenario_id))
