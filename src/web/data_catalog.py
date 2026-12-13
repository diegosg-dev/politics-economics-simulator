"""Canonical metadata registry for the simulation Data Explorer.

The explorer deliberately refuses arbitrary paths. Every queryable series is
declared here with a stable identifier, source snapshot, unit, accounting kind
and selector. This keeps client charts and API exports tied to the same
audited definitions used by the simulation.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class SeriesSpec:
    series_id: str
    label: str
    group: str
    subgroup: str
    unit: str
    unit_kind: str                 # decimal_rate, percent, share, eur_bn_m, eur_bn, eur, millions, index, bps, score, count
    value_kind: str                # stock, flow, rate, index, score
    source: str                    # hard or politics
    path: Tuple[Any, ...]
    selector: Optional[str] = None # cohorts, sectors, blocs, stakeholders
    selector_container: Optional[str] = None
    description: str = ""


def _spec(
    series_id: str,
    label: str,
    group: str,
    subgroup: str,
    unit: str,
    unit_kind: str,
    value_kind: str,
    path: Sequence[Any],
    *,
    source: str = "hard",
    selector: Optional[str] = None,
    selector_container: Optional[str] = None,
    description: str = "",
) -> SeriesSpec:
    return SeriesSpec(
        series_id=series_id,
        label=label,
        group=group,
        subgroup=subgroup,
        unit=unit,
        unit_kind=unit_kind,
        value_kind=value_kind,
        source=source,
        path=tuple(path),
        selector=selector,
        selector_container=selector_container,
        description=description,
    )


def build_catalog() -> List[SeriesSpec]:
    specs: List[SeriesSpec] = []

    def add(*args: Any, **kwargs: Any) -> None:
        specs.append(_spec(*args, **kwargs))

    # National aggregates and labour market.
    macro = ("Macro", "National aggregates")
    add("hard.monthly_gdp_bn", "Real GDP", *macro, "EUR Bn / month", "eur_bn_m", "flow", ("monthly_gdp_bn",), description="Real monthly value added at t=0 prices.")
    add("hard.annualized_gdp_bn", "Real GDP annualized", *macro, "EUR Bn / year", "eur_bn", "flow", ("annualized_gdp_bn",))
    add("hard.monthly_nominal_gdp_bn", "Nominal GDP", *macro, "EUR Bn / month", "eur_bn_m", "flow", ("monthly_nominal_gdp_bn",))
    add("hard.nominal_gdp_bn", "Nominal GDP annualized", *macro, "EUR Bn / year", "eur_bn", "flow", ("nominal_gdp_bn",))
    add("hard.gdp_price_deflator", "GDP deflator", *macro, "Index", "index", "index", ("gdp_price_deflator",))
    add("hard.real_gdp_growth_annual", "Real GDP growth", *macro, "% / year", "decimal_rate", "rate", ("real_gdp_growth_annual",))
    add("hard.real_gdp_per_capita_eur", "Real GDP per capita", *macro, "EUR / year", "eur", "flow", ("real_gdp_per_capita_eur",))
    add("hard.nominal_gdp_per_capita_eur", "Nominal GDP per capita", *macro, "EUR / year", "eur", "flow", ("nominal_gdp_per_capita_eur",))
    add("hard.headline_cpi_annual", "Headline CPI", *macro, "% / year", "decimal_rate", "rate", ("headline_cpi_annual",))
    add("hard.food_cpi_annual", "Food CPI", *macro, "% / year", "decimal_rate", "rate", ("food_cpi_annual",))
    add("hard.energy_cpi_annual", "Energy CPI", *macro, "% / year", "decimal_rate", "rate", ("energy_cpi_annual",))
    add("hard.expected_inflation", "Expected inflation", *macro, "% / year", "decimal_rate", "rate", ("expectations", "expected_inflation_12m"), description="Forward-looking 12-month expectation.")
    add("hard.business_confidence", "Business confidence", *macro, "Score", "score", "score", ("expectations", "business_confidence_index"))

    labour = ("Macro", "Labour market")
    add("hard.unemployment_rate", "Unemployment rate", *labour, "%", "decimal_rate", "rate", ("unemployment_rate",))
    add("hard.youth_unemployment_rate", "Youth unemployment", *labour, "%", "decimal_rate", "rate", ("youth_unemployment_rate",))
    add("hard.nairu", "NAIRU", *labour, "%", "decimal_rate", "rate", ("nairu_unemployment_rate",))
    add("hard.unemployed_millions", "Unemployed workers", *labour, "Millions", "millions", "stock", ("unemployed_millions",))
    add("hard.short_term_unemployed_millions", "Short-term unemployed", *labour, "Millions", "millions", "stock", ("short_term_unemployed_millions",))
    add("hard.long_term_unemployed_millions", "Long-term unemployed", *labour, "Millions", "millions", "stock", ("long_term_unemployed_millions",))
    add("hard.long_term_unemployment_share", "Long-term unemployment share", *labour, "%", "decimal_rate", "rate", ("long_term_unemployment_share",))
    add("hard.active_labor_force_millions", "Active labour force", *labour, "Millions", "millions", "stock", ("active_labor_force_millions",))
    add("hard.total_employed_millions", "Total employed", *labour, "Millions", "millions", "stock", ("total_employed_millions",))
    add("hard.total_erte_millions", "ERTE furloughed", *labour, "Millions", "millions", "stock", ("total_erte_furloughed_millions",))
    add("hard.shadow_economy_share_gdp", "Shadow-economy share", *labour, "% of GDP", "decimal_rate", "rate", ("shadow_economy_share_gdp",))
    add("hard.labor_tax_wedge", "Labour tax wedge", *labour, "%", "decimal_rate", "rate", ("labor_tax_wedge",))
    add("hard.fertility_rate", "Fertility rate", *labour, "Children / woman", "ratio", "rate", ("fertility_rate",))
    add("hard.brain_drain_monthly_thousands", "Brain drain", *labour, "Thousands / month", "count", "flow", ("brain_drain_monthly_thousands",))
    add("hard.labor_immigration_monthly_thousands", "Labour immigration", *labour, "Thousands / month", "count", "flow", ("labor_immigration_monthly_thousands",))

    # Fiscal and sovereign accounts.
    fiscal = ("Fiscal", "Revenue and spending")
    add("hard.total_tax_revenue_bn", "Structural tax revenue", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "total_tax_revenue_bn"))
    add("hard.seasonal_tax_revenue_bn", "Cash tax revenue", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "seasonal_tax_revenue_bn"))
    add("hard.primary_expenditure_bn", "Nominal primary expenditure", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "primary_expenditure_bn"))
    add("hard.real_primary_expenditure_bn", "Real primary expenditure", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "real_primary_expenditure_bn"))
    add("hard.primary_deficit_bn", "Primary deficit", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "primary_deficit_bn"))
    add("hard.total_fiscal_deficit_bn", "Total structural deficit", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "total_fiscal_deficit_bn"))
    add("hard.seasonal_total_deficit_bn", "Total cash deficit", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "seasonal_total_deficit_bn"))
    add("hard.debt_interest_service_bn", "Debt interest", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "debt_interest_service_bn"))
    add("hard.annualized_deficit_to_gdp", "Deficit / GDP", *fiscal, "% of GDP", "decimal_rate", "rate", ("annualized_deficit_to_gdp",))
    add("hard.primary_balance_gdp", "Primary balance / GDP", *fiscal, "% of GDP", "decimal_rate", "rate", ("fiscal", "primary_balance_gdp"))
    add("hard.structural_balance_gdp", "Structural balance / GDP", *fiscal, "% of GDP", "decimal_rate", "rate", ("fiscal", "structural_balance_gdp"))
    add("hard.cyclically_adjusted_balance_gdp", "Cyclically adjusted balance", *fiscal, "% of GDP", "decimal_rate", "rate", ("fiscal", "cyclically_adjusted_balance_gdp"))
    add("hard.output_gap_gdp", "Weighted output gap", *fiscal, "% of potential GDP", "decimal_rate", "rate", ("fiscal", "output_gap_gdp"))
    add("hard.government_expenditure_deflator", "Government expenditure deflator", *fiscal, "Index", "index", "index", ("fiscal", "government_expenditure_deflator"))
    add("hard.automatic_fiscal_surcharge_gdp", "Automatic stability surcharge", *fiscal, "% of GDP", "decimal_rate", "rate", ("fiscal", "automatic_fiscal_surcharge_gdp"))
    add("hard.automatic_surcharge_revenue_bn", "Stability surcharge revenue", *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "automatic_fiscal_surcharge_revenue_bn"))
    for key, label in [
        ("spend_healthcare_bn", "Healthcare"),
        ("spend_basic_ed_bn", "Basic education"),
        ("spend_higher_ed_fp_bn", "Higher education / FP"),
        ("spend_rd_subsidies_bn", "R&D subsidies"),
        ("spend_infrastructure_bn", "Infrastructure"),
        ("spend_energy_subsidies_bn", "Energy subsidies"),
        ("spend_youth_hiring_bn", "Youth hiring"),
        ("spend_public_admin_bn", "Public administration"),
        ("spend_regional_transfers_bn", "Regional transfers"),
    ]:
        add(f"hard.{key}", label, *fiscal, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", key))

    debt = ("Fiscal", "Sovereign debt")
    add("hard.sovereign_debt_bn", "Sovereign debt", *debt, "EUR Bn", "eur_bn", "stock", ("fiscal", "sovereign_debt_bn"))
    add("hard.sovereign_debt_short_bn", "Short-term Letras", *debt, "EUR Bn", "eur_bn", "stock", ("fiscal", "sovereign_debt_short_letras_bn"))
    add("hard.sovereign_debt_long_bn", "Long-term Bonos", *debt, "EUR Bn", "eur_bn", "stock", ("fiscal", "sovereign_debt_long_bonos_bn"))
    add("hard.debt_to_gdp_ratio", "Debt / GDP", *debt, "% of GDP", "decimal_rate", "rate", ("debt_to_gdp_ratio",))
    add("hard.sovereign_spread_bps", "Sovereign spread", *debt, "Basis points", "bps", "rate", ("fiscal", "sovereign_spread_bps"))
    add("hard.government_interest_rate", "Marginal sovereign yield", *debt, "% / year", "decimal_rate", "rate", ("fiscal", "gov_interest_rate_annual"))
    add("hard.average_debt_coupon", "Average debt coupon", *debt, "% / year", "decimal_rate", "rate", ("fiscal", "avg_debt_coupon_rate"))
    add("hard.treasury_cash_account_bn", "Treasury cash account", *debt, "EUR Bn", "eur_bn", "stock", ("fiscal", "treasury_cash_account_bn"))
    add("hard.emergency_letras_auction_bn", "Emergency Letras issuance", *debt, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "emergency_letras_auction_bn"))
    add("hard.monthly_gross_issuance_bn", "Gross debt issuance", *debt, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "monthly_gross_issuance_bn"))

    social = ("Fiscal", "Social Security")
    add("hard.ss_revenue_bn", "Payroll revenue", *social, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "ss_monthly_revenue_bn"))
    add("hard.ss_pensions_bn", "Pension payments", *social, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "ss_monthly_pensions_bn"))
    add("hard.ss_unemployment_bn", "Unemployment / ERTE payments", *social, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "ss_monthly_unemp_bn"))
    add("hard.ss_balance_bn", "Social Security balance", *social, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "ss_monthly_balance_bn"))
    add("hard.pension_reserve_bn", "Pension reserve (Hucha)", *social, "EUR Bn", "eur_bn", "stock", ("fiscal", "pension_reserve_fund_bn"))
    add("hard.ss_budget_transfer_bn", "General-budget SS transfer", *social, "EUR Bn / month", "eur_bn_m", "flow", ("fiscal", "ss_budget_transfer_bn"))
    add("hard.average_pension_k", "Average monthly pension", *social, "Thousand EUR / month", "eur", "flow", ("fiscal", "monthly_pension_per_retiree_k"))

    budget = ("Fiscal", "Automatic budget rules")
    add("hard.budget_forecast_revenue_bn", "Forecast revenue", *budget, "EUR Bn / year", "eur_bn", "flow", ("budget", "projection", "forecast_revenue_bn"))
    add("hard.budget_forecast_spending_bn", "Forecast primary spending", *budget, "EUR Bn / year", "eur_bn", "flow", ("budget", "projection", "forecast_primary_expenditure_bn"))
    add("hard.budget_forecast_interest_bn", "Forecast interest", *budget, "EUR Bn / year", "eur_bn", "flow", ("budget", "projection", "forecast_interest_bn"))
    add("hard.budget_forecast_balance_bn", "Forecast balance", *budget, "EUR Bn / year", "eur_bn", "flow", ("budget", "projection", "forecast_balance_bn"))
    add("hard.budget_forecast_deficit_gdp", "Forecast deficit / GDP", *budget, "% of GDP", "decimal_rate", "rate", ("budget", "projection", "forecast_deficit_gdp"))
    add("hard.budget_forecast_debt_gdp", "Forecast debt / GDP", *budget, "% of GDP", "decimal_rate", "rate", ("budget", "projection", "forecast_debt_gdp"))
    add("hard.budget_forecast_debt_bn", "Forecast debt", *budget, "EUR Bn", "eur_bn", "stock", ("budget", "projection", "forecast_debt_bn"))

    # Household cohorts.
    cohort_fields = [
        ("population_millions", "Population", "Millions", "millions", "stock"),
        ("gross_wage_income", "Gross wage income", "EUR Bn / month", "eur_bn_m", "flow"),
        ("gross_capital_rent_income", "Capital and rent income", "EUR Bn / month", "eur_bn_m", "flow"),
        ("public_transfers", "Public transfers", "EUR Bn / month", "eur_bn_m", "flow"),
        ("debt_service", "Debt service", "EUR Bn / month", "eur_bn_m", "flow"),
        ("disposable_income", "Disposable income", "EUR Bn / month", "eur_bn_m", "flow"),
        ("consumption", "Consumption", "EUR Bn / month", "eur_bn_m", "flow"),
        ("savings", "Savings", "EUR Bn / month", "eur_bn_m", "flow"),
        ("financial_wealth_bn", "Financial wealth", "EUR Bn", "eur_bn", "stock"),
        ("housing_wealth_bn", "Housing wealth", "EUR Bn", "eur_bn", "stock"),
        ("debt_stock_bn", "Household debt", "EUR Bn", "eur_bn", "stock"),
        ("net_wealth_bn", "Net wealth", "EUR Bn", "eur_bn", "stock"),
        ("per_capita_disposable_monthly_eur", "Disposable income per capita", "EUR / month", "eur", "flow"),
        ("per_capita_consumption_monthly_eur", "Consumption per capita", "EUR / month", "eur", "flow"),
        ("cohort_cpi_annual", "Cohort CPI", "% / year", "decimal_rate", "rate"),
        ("real_disposable_income_index", "Real disposable-income index", "Index", "index", "index"),
        ("debt_service_to_income_ratio", "Debt-service ratio", "% of disposable income", "decimal_rate", "rate"),
        ("approval_rating", "Cohort approval", "Score", "score", "score"),
    ]
    cohort_names = {1: "Children", 2: "Youth / precariat", 3: "Prime working", 4: "High skill", 5: "Capitalists", 6: "Retirees"}
    for cid, name in cohort_names.items():
        for field, label, unit, unit_kind, value_kind in cohort_fields:
            specs.append(_spec(
                f"hard.cohorts.{cid}.{field}",
                f"{name}: {label}",
                "Households",
                name,
                unit,
                unit_kind,
                value_kind,
                (None, field),
                selector="cohorts",
                selector_container="cohorts",
                description=f"Simulated {label.lower()} for cohort {cid}.",
            ))

    # Sectoral production, prices, labour and trade.
    sector_fields = [
        ("potential_output", "Potential value added", "EUR Bn / month", "eur_bn_m", "flow"),
        ("actual_output", "Actual value added", "EUR Bn / month", "eur_bn_m", "flow"),
        ("output_gap", "Output gap", "% of potential", "decimal_rate", "rate"),
        ("nominal_output", "Nominal value added", "EUR Bn / month", "eur_bn_m", "flow"),
        ("price_level_p", "Price level", "Index", "index", "index"),
        ("inflation_annual", "Sector inflation", "% / year", "decimal_rate", "rate"),
        ("inventory_scarcity_premium", "Inventory scarcity premium", "Annualized contribution", "decimal_rate", "rate"),
        ("inventory_stock_real", "Inventories", "EUR Bn", "eur_bn_m", "stock"),
        ("order_backlog_real", "Order backlog", "EUR Bn", "eur_bn_m", "stock"),
        ("effective_tfp_a", "Effective TFP", "Index", "index", "index"),
        ("capital_k", "Capital stock", "EUR Bn", "eur_bn", "stock"),
        ("investment_monthly", "Investment", "EUR Bn / month", "eur_bn_m", "flow"),
        ("corporate_debt_bn", "Corporate debt", "EUR Bn", "eur_bn", "stock"),
        ("cash_flow_margin", "Cash-flow margin", "% of output", "decimal_rate", "rate"),
        ("bankruptcy_rate_monthly", "Bankruptcy rate", "% / month", "decimal_rate", "rate"),
        ("corporate_borrowing_rate", "Corporate borrowing rate", "% / year", "decimal_rate", "rate"),
        ("labor_indefinidos", "Permanent employment", "Millions", "millions", "stock"),
        ("labor_temporales", "Temporary employment", "Millions", "millions", "stock"),
        ("labor_erte", "ERTE employment", "Millions", "millions", "stock"),
        ("labor_shadow", "Shadow employment", "Millions", "millions", "stock"),
        ("avg_wage_w", "Composite wage", "Thousand EUR / month", "eur", "flow"),
        ("consumption_demand_monthly", "Consumption demand", "EUR Bn / month", "eur_bn_m", "flow"),
        ("intermediate_demand_monthly", "Intermediate demand", "EUR Bn / month", "eur_bn_m", "flow"),
        ("gov_purchases_monthly", "Government purchases", "EUR Bn / month", "eur_bn_m", "flow"),
        ("exports_real_monthly", "Exports", "EUR Bn / month", "eur_bn_m", "flow"),
        ("imports_real_monthly", "Imports", "EUR Bn / month", "eur_bn_m", "flow"),
        ("net_exports_monthly", "Net exports", "EUR Bn / month", "eur_bn_m", "flow"),
        ("strike_disruption", "Strike disruption", "% of potential output", "decimal_rate", "rate"),
    ]
    sector_names = {
        1: "Energy & utilities", 2: "Agriculture & food", 3: "Heavy industry & auto",
        4: "Tech & pharma", 5: "Real estate & construction", 6: "Tourism & retail", 7: "Public sector",
    }
    for sid, name in sector_names.items():
        for field, label, unit, unit_kind, value_kind in sector_fields:
            specs.append(_spec(
                f"hard.sectors.{sid}.{field}",
                f"{name}: {label}",
                "Sectors",
                name,
                unit,
                unit_kind,
                value_kind,
                (None, field),
                selector="sectors",
                selector_container="sectors",
                description=f"Simulated {label.lower()} for sector {sid}.",
            ))

    # Housing, infrastructure, human capital and distribution.
    structure = ("Real economy", "Housing and capital")
    add("hard.housing_stock_index", "Housing stock", *structure, "Index", "index", "stock", ("housing_stock_index",))
    add("hard.house_price_index", "House price index", *structure, "Index", "index", "index", ("house_price_index",))
    add("hard.market_rent_index", "Market rent index", *structure, "Index", "index", "index", ("market_rent_index",))
    add("hard.rent_inflation_annual", "Rent inflation", *structure, "% / year", "decimal_rate", "rate", ("rent_inflation_annual",))
    add("hard.tourist_rental_share", "Tourist rental share", *structure, "%", "decimal_rate", "rate", ("tourist_rental_share",))
    add("hard.mortgage_rate_annual", "Spot mortgage rate", *structure, "% / year", "decimal_rate", "rate", ("mortgage_rate_annual",))
    add("hard.housing_starts_monthly", "Housing starts", *structure, "Million units / month", "millions", "flow", ("housing_starts_monthly",))
    add("hard.public_infra_grid_rail_bn", "Grid / rail capital", *structure, "EUR Bn", "eur_bn", "stock", ("public_infra_grid_rail_bn",))
    add("hard.public_infra_water_bn", "Water capital", *structure, "EUR Bn", "eur_bn", "stock", ("public_infra_water_bn",))
    add("hard.green_energy_share", "Renewable share", *structure, "%", "decimal_rate", "rate", ("green_energy_share",))
    add("hard.foundational_human_capital", "Foundational human capital", *structure, "Index", "index", "stock", ("foundational_human_capital_basic",))
    add("hard.active_human_capital", "Workforce human capital", *structure, "Index", "index", "stock", ("active_human_capital_h",))
    add("hard.state_capacity_xi", "State capacity", *structure, "Index", "index", "index", ("fiscal", "state_capacity_xi"))
    add("hard.regional_execution_multiplier", "Regional execution multiplier", *structure, "Multiplier", "ratio", "index", ("fiscal", "regional_execution_multiplier"))

    distribution = ("Distribution", "Income and welfare")
    for field, label, unit, unit_kind, value_kind in [
        ("disposable_income_gini", "Disposable-income Gini", "Index", "index", "index"),
        ("median_disposable_income_monthly_eur", "Median disposable income", "EUR / month", "eur", "flow"),
        ("mean_disposable_income_monthly_eur", "Mean disposable income", "EUR / month", "eur", "flow"),
        ("relative_poverty_rate", "Relative poverty rate", "%", "decimal_rate", "rate"),
        ("relative_poverty_gap_pct", "Relative poverty gap", "%", "decimal_rate", "rate"),
        ("palma_ratio", "Palma ratio", "Ratio", "ratio", "rate"),
        ("bottom_50_income_share", "Bottom-50 income share", "%", "decimal_rate", "rate"),
        ("top_10_income_share", "Top-10 income share", "%", "decimal_rate", "rate"),
        ("top_1_income_share", "Top-1 income share", "%", "decimal_rate", "rate"),
        ("housing_cost_overburden_rate", "Housing-cost overburden", "%", "decimal_rate", "rate"),
        ("mortgage_service_stress_rate", "Mortgage-service stress", "%", "decimal_rate", "rate"),
        ("child_poverty_rate", "Child poverty", "%", "decimal_rate", "rate"),
        ("elderly_poverty_rate", "Elderly poverty", "%", "decimal_rate", "rate"),
    ]:
        add(f"hard.income_distribution.{field}", label, *distribution, unit, unit_kind, value_kind, ("income_distribution", field))

    banking = ("Banking", "Credit and balance sheets")
    for field, label, unit, unit_kind, value_kind in [
        ("household_loans_bn", "Household loans", "EUR Bn", "eur_bn", "stock"),
        ("corporate_loans_bn", "Corporate loans", "EUR Bn", "eur_bn", "stock"),
        ("total_private_loans_bn", "Total private loans", "EUR Bn", "eur_bn", "stock"),
        ("sovereign_exposure_bn", "Sovereign exposure", "EUR Bn", "eur_bn", "stock"),
        ("risk_weighted_assets_bn", "Risk-weighted assets", "EUR Bn", "eur_bn", "stock"),
        ("bank_equity_bn", "Bank equity", "EUR Bn", "eur_bn", "stock"),
        ("gross_interest_income_bn", "Gross interest income", "EUR Bn / month", "eur_bn_m", "flow"),
        ("funding_cost_bn", "Funding cost", "EUR Bn / month", "eur_bn_m", "flow"),
        ("operating_cost_bn", "Operating cost", "EUR Bn / month", "eur_bn_m", "flow"),
        ("writeoffs_bn", "NPL write-offs", "EUR Bn / month", "eur_bn_m", "flow"),
        ("net_bank_profit_bn", "Net bank profit", "EUR Bn / month", "eur_bn_m", "flow"),
        ("new_household_credit_bn", "New household credit", "EUR Bn / month", "eur_bn_m", "flow"),
        ("new_corporate_credit_bn", "New corporate credit", "EUR Bn / month", "eur_bn_m", "flow"),
        ("credit_repayments_bn", "Credit repayments", "EUR Bn / month", "eur_bn_m", "flow"),
        ("net_new_credit_bn", "Net new credit", "EUR Bn / month", "eur_bn_m", "flow"),
        ("credit_supply_index", "Credit-supply index", "Index", "index", "index"),
        ("credit_demand_index", "Credit-demand index", "Index", "index", "index"),
        ("loan_yield_annual", "Loan yield", "% / year", "decimal_rate", "rate"),
        ("funding_rate_annual", "Funding rate", "% / year", "decimal_rate", "rate"),
        ("net_interest_margin_annual", "Net interest margin", "% / year", "decimal_rate", "rate"),
    ]:
        add(f"hard.banking.{field}", label, *banking, unit, unit_kind, value_kind, ("banking", field))
    add("hard.bank_npl_stock_bn", "NPL stock", *banking, "EUR Bn", "eur_bn", "stock", ("bank_npl_stock_bn",))
    add("hard.bank_npl_ratio", "NPL ratio", *banking, "%", "decimal_rate", "rate", ("bank_npl_ratio",))
    add("hard.bank_car_ratio", "Capital adequacy ratio", *banking, "%", "decimal_rate", "rate", ("bank_car_ratio",))
    add("hard.total_corporate_debt_bn", "Total corporate debt", *banking, "EUR Bn", "eur_bn", "stock", ("total_corporate_debt_bn",))
    add("hard.total_household_debt_bn", "Total household debt", *banking, "EUR Bn", "eur_bn", "stock", ("total_household_debt_bn",))

    # Exogenous world.
    world = ("World", "Exogenous shocks")
    add("hard.oil_price", "Oil price", *world, "USD / barrel", "ratio", "index", ("exogenous", "oil_price"))
    add("hard.climate_drought_index", "Climate / drought index", *world, "Index", "index", "index", ("exogenous", "climate_drought_index"))
    add("hard.effective_drought_damage", "Effective drought damage", *world, "%", "decimal_rate", "rate", ("exogenous", "effective_drought_damage"))
    add("hard.eurozone_output_gap", "Eurozone output gap", *world, "%", "decimal_rate", "rate", ("exogenous", "ez_output_gap"))
    add("hard.eurozone_inflation", "Eurozone inflation", *world, "% / year", "decimal_rate", "rate", ("exogenous", "ez_inflation_annual"))
    add("hard.ecb_rate", "ECB policy rate", *world, "% / year", "decimal_rate", "rate", ("exogenous", "ecb_rate"))
    add("hard.deposit_rate", "Deposit rate", *world, "% / year", "decimal_rate", "rate", ("deposit_rate_annual",))
    add("hard.energy_price_index", "Energy price index", *world, "Index", "index", "index", ("energy_price_index",))

    # Political state.
    politics = ("Politics", "Government and campaign")
    for field, label, unit, unit_kind, value_kind in [
        ("political_capital", "Political capital", "Score", "score", "stock"),
        ("government_cohesion", "Government cohesion", "Score", "score", "stock"),
        ("government_approval", "Government approval", "Score", "score", "stock"),
        ("institutional_legitimacy", "Institutional legitimacy", "Score", "score", "stock"),
        ("laws_enacted", "Laws enacted", "Count", "count", "stock"),
        ("laws_rejected", "Laws rejected", "Count", "count", "stock"),
        ("decrees_issued", "Decrees issued", "Count", "count", "stock"),
    ]:
        add(f"politics.{field}", label, *politics, unit, unit_kind, value_kind, (field,), source="politics")
    add("politics.month_tick", "Political month", *politics, "Month", "count", "stock", ("month_tick",), source="politics")

    bloc_fields = [("support", "Bloc support", "Score", "score", "stock"), ("lobbying_bonus", "Lobbying bonus", "Score", "score", "stock"), ("seats", "Seats", "Seats", "count", "stock")]
    bloc_names = {
        "government_core": "Government", "regional_allies": "Regional allies", "left_opposition": "Left opposition",
        "liberal_opposition": "Liberal centre", "conservative_opposition": "Conservative opposition",
    }
    for bloc_id, name in bloc_names.items():
        for field, label, unit, unit_kind, value_kind in bloc_fields:
            specs.append(_spec(
                f"politics.blocs.{bloc_id}.{field}",
                f"{name}: {label}",
                "Politics",
                name,
                unit,
                unit_kind,
                value_kind,
                (None, field),
                source="politics",
                selector="blocs",
                selector_container="blocs",
            ))

    stakeholder_fields = [("trust_score", "Trust", "Score", "score", "stock"), ("ideological_satisfaction", "Satisfaction", "Score", "score", "stock")]
    for stakeholder_id in [
        "chief_staff", "economy_minister", "labour_minister", "welfare_minister", "interior_minister",
        "technocrat_baron", "oldguard_baron", "regional_baron", "industrial_unions", "service_unions",
        "employers", "infra_ceo", "retail_ceo", "bank_chair", "tech_ceo", "brussels", "central_banker",
        "us_envoy", "core_envoy", "china_envoy", "south_envoy", "court_president", "pensioners",
        "housing_movement", "opposition_leader",
    ]:
        for field, label, unit, unit_kind, value_kind in stakeholder_fields:
            specs.append(_spec(
                f"politics.stakeholders.{stakeholder_id}.{field}",
                label,
                "Stakeholders",
                stakeholder_id,
                unit,
                unit_kind,
                value_kind,
                (None, field),
                source="politics",
                selector="stakeholders",
                selector_container="stakeholders",
            ))

    return specs


CATALOG: Dict[str, SeriesSpec] = {spec.series_id: spec for spec in build_catalog()}


def catalog_payload() -> Dict[str, Any]:
    selectors = {
        "cohorts": [{"id": str(i), "label": label} for i, label in [
            (1, "Children (0-17)"), (2, "Youth / precariat"), (3, "Prime working"),
            (4, "High skill"), (5, "Capitalists"), (6, "Retirees"),
        ]],
        "sectors": [{"id": str(i), "label": label} for i, label in [
            (1, "Energy & utilities"), (2, "Agriculture & food"), (3, "Heavy industry & auto"),
            (4, "Tech & pharma"), (5, "Real estate & construction"), (6, "Tourism & retail"),
            (7, "Public sector"),
        ]],
        "blocs": [{"id": key, "label": label} for key, label in [
            ("government_core", "Government"), ("regional_allies", "Regional allies"),
            ("left_opposition", "Left opposition"), ("liberal_opposition", "Liberal centre"),
            ("conservative_opposition", "Conservative opposition"),
        ]],
        "stakeholders": [{"id": key, "label": label} for key, label in [
            ("chief_staff", "Chief of Staff"), ("economy_minister", "Economy Minister"),
            ("labour_minister", "Labour Minister"), ("welfare_minister", "Welfare Minister"),
            ("interior_minister", "Interior Minister"), ("technocrat_baron", "Technocrat Baron"),
            ("oldguard_baron", "Old-Guard Baron"), ("regional_baron", "Regional Baron"),
            ("industrial_unions", "Industrial Unions"), ("service_unions", "Service Unions"),
            ("employers", "Employers"), ("infra_ceo", "Infrastructure CEO"),
            ("retail_ceo", "Retail CEO"), ("bank_chair", "Bank Chair"), ("tech_ceo", "Technology CEO"),
            ("brussels", "European Commission"), ("central_banker", "Central Banker"),
            ("us_envoy", "US Ambassador"), ("core_envoy", "Core Envoy"),
            ("china_envoy", "Chinese Ambassador"), ("south_envoy", "South Envoy"),
            ("court_president", "Court President"), ("pensioners", "Pensioners' Movement"),
            ("housing_movement", "Housing Movement"), ("opposition_leader", "Opposition Leader"),
        ]],
    }
    return {
        "series": [asdict(spec) for spec in CATALOG.values()],
        "selectors": selectors,
        "selector_names": selector_names({"selectors": selectors}),
        "transforms": [
            {"id": "LEVEL", "label": "Level"},
            {"id": "CHANGE", "label": "Monthly change"},
            {"id": "PCT_CHANGE", "label": "Monthly % change"},
            {"id": "INDEX_100", "label": "Index first month = 100"},
            {"id": "CUMULATIVE", "label": "Cumulative"},
        ],
    }


def resolve_value(snapshot: Dict[str, Any], spec: SeriesSpec, selector_id: Any) -> float:
    node: Any = snapshot
    for part in spec.path:
        if part is None:
            container = spec.selector_container or ""
            key = str(selector_id)
            if container not in node or key not in node[container]:
                raise KeyError(f"Missing selector {container}/{key}")
            node = node[container][key]
        else:
            if part not in node:
                raise KeyError(f"Missing path component {part} for {spec.series_id}")
            node = node[part]
    value = float(node)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"Non-finite value for {spec.series_id}")
    return value


def selector_names(catalog: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
    result: Dict[str, Dict[str, str]] = {}
    for kind, items in catalog.get("selectors", {}).items():
        result[kind] = {str(item["id"]): item["label"] for item in items}
    return result



TRANSFORMS = ("LEVEL", "CHANGE", "PCT_CHANGE", "INDEX_100", "CUMULATIVE")


class UnknownSeriesError(ValueError):
    def __init__(self, series_ids: List[str]) -> None:
        super().__init__(f"Unknown data series: {', '.join(series_ids)}")
        self.series_ids = series_ids


def _finite(value: float) -> bool:
    return value == value


def _transform(values: List[float], transform: str, unit: str) -> Tuple[List[float], str]:
    if transform == "CHANGE":
        return [
            values[i] - values[i - 1] if i and _finite(values[i]) and _finite(values[i - 1]) else float("nan")
            for i in range(len(values))
        ], f"{unit} Δ/month"
    if transform == "PCT_CHANGE":
        return [
            100.0 * (values[i] / values[i - 1] - 1.0)
            if i and _finite(values[i]) and _finite(values[i - 1]) and abs(values[i - 1]) > 1e-12
            else float("nan")
            for i in range(len(values))
        ], "% change / month"
    if transform == "INDEX_100":
        first = next((value for value in values if _finite(value)), 0.0)
        return [
            100.0 * value / first if _finite(value) and abs(first) > 1e-12 else float("nan")
            for value in values
        ], "Index (first = 100)"
    if transform == "CUMULATIVE":
        running, out = 0.0, []
        for value in values:
            if _finite(value):
                running += value
            out.append(running)
        return out, f"{unit} cumulative"
    return list(values), unit


def build_series_rows(
    series_ids: List[str],
    selectors: Dict[str, List[Any]],
    transform: str,
    hard_snapshots: List[Dict[str, Any]],
    political_snapshots: List[Dict[str, Any]],
    month_from: Optional[int] = None,
    month_to: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Resolve catalogue series against serialized monthly snapshots.

    Raises ``ValueError`` for unknown series/transforms or bad month bounds.
    """
    unknown = [series_id for series_id in series_ids if series_id not in CATALOG]
    if unknown:
        raise UnknownSeriesError(unknown[:20])
    if transform not in TRANSFORMS:
        raise ValueError(f"Unknown transform: {transform}")
    if month_from is not None and month_to is not None and month_from > month_to:
        raise ValueError("month_from must not exceed month_to.")
    if len(hard_snapshots) != len(political_snapshots):
        raise RuntimeError("Hard and political histories are misaligned.")

    payload = catalog_payload()
    low = -10**9 if month_from is None else month_from
    high = 10**9 if month_to is None else month_to
    months = [int(snapshot["month_tick"]) for snapshot in hard_snapshots]
    rows = []
    for spec in (CATALOG[series_id] for series_id in series_ids):
        if spec.selector:
            selector_ids = selectors.get(spec.selector) or [item["id"] for item in payload["selectors"][spec.selector]]
        else:
            selector_ids = [None]
        for selector_id in selector_ids:
            values: List[float] = []
            for hard_snapshot, politics_snapshot in zip(hard_snapshots, political_snapshots):
                source = hard_snapshot if spec.source == "hard" else politics_snapshot
                try:
                    values.append(resolve_value(source, spec, selector_id))
                except (KeyError, TypeError, ValueError):
                    values.append(float("nan"))
            output_values, unit = _transform(values, transform, spec.unit)
            rows.append({
                "series_id": spec.series_id,
                "label": spec.label,
                "group": spec.group,
                "subgroup": spec.subgroup,
                "unit": unit,
                "unit_kind": spec.unit_kind,
                "value_kind": spec.value_kind,
                "source": spec.source,
                "transform": transform,
                "selector": spec.selector,
                "selector_id": None if selector_id is None else str(selector_id),
                "selector_label": None if selector_id is None else payload["selector_names"].get(spec.selector or "", {}).get(str(selector_id), str(selector_id)),
                "description": spec.description,
                "points": [
                    {"month": month, "value": value}
                    for month, value in zip(months, output_values)
                    if _finite(value) and low <= month <= high
                ],
            })
    return rows


def rows_to_csv(rows: List[Dict[str, Any]]) -> str:
    lines = ["series_id,label,selector_id,selector_label,unit,transform,month,value"]
    for row in rows:
        label = str(row["label"]).replace('"', '""')
        selector_label = str(row.get("selector_label") or "").replace('"', '""')
        for point in row["points"]:
            lines.append(
                f'"{row["series_id"]}","{label}","{row.get("selector_id") or ""}","{selector_label}",'
                f'"{row["unit"]}","{row["transform"]}",{point["month"]},{point["value"]:.10g}'
            )
    return "\n".join(lines) + "\n"
