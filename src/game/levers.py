"""Registry of the player-adjustable sandbox levers.

Each ``Lever`` names a request field and knows how to read and write the
matching value on a ``MacroState``. The web layer builds its request model
from ``LEVERS``, so adding a lever is a one-line change here.

``budget_locked`` levers are frozen while the budget is prorogued or a Troika
programme is active (see ``AutomaticBudgetEngine.is_policy_locked``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping

from src.hard_layer import BUDGET_SPENDING_KEYS, BUDGET_TAX_KEYS, CohortId, MacroState, SectorId


@dataclass(frozen=True)
class Lever:
    name: str
    kind: type  # float or bool
    get: Callable[[MacroState], Any]
    set: Callable[[MacroState, Any], None]
    budget_locked: bool = False


def _attr(name: str, owner: Callable[[MacroState], Any], kind: type = float, *, budget_locked: bool = False) -> Lever:
    return Lever(
        name=name,
        kind=kind,
        get=lambda st: getattr(owner(st), name),
        set=lambda st, value: setattr(owner(st), name, value),
        budget_locked=budget_locked,
    )


def _fiscal(st: MacroState):
    return st.fiscal


def _exogenous(st: MacroState):
    return st.exogenous


def _expectations(st: MacroState):
    return st.expectations


def _macro(st: MacroState):
    return st


def _set_irpf(cohort: CohortId) -> Callable[[MacroState, Any], None]:
    def setter(st: MacroState, value: Any) -> None:
        st.cohorts[cohort].irpf_effective_rate = value
        st.cohorts[cohort].irpf_statutory_base = value
    return setter


def _set_strike(sector: SectorId) -> Callable[[MacroState, Any], None]:
    def setter(st: MacroState, value: Any) -> None:
        st.sectors[sector].strike_disruption = float(max(0.0, min(0.35, value)))
    return setter


def _set_debt_total(st: MacroState, value: Any) -> None:
    f = st.fiscal
    f.sovereign_debt_bn = value
    f.sovereign_debt_long_bonos_bn = float(max(50.0, value - f.sovereign_debt_short_letras_bn))


def _set_debt_component(name: str) -> Callable[[MacroState, Any], None]:
    def setter(st: MacroState, value: Any) -> None:
        f = st.fiscal
        setattr(f, name, value)
        f.sovereign_debt_bn = float(f.sovereign_debt_short_letras_bn + f.sovereign_debt_long_bonos_bn)
    return setter


_BUDGET_LOCKED_FISCAL = set(BUDGET_SPENDING_KEYS) | set(BUDGET_TAX_KEYS) | {
    "corporate_rd_tax_credit_bn",
    "payroll_tax_employee_share",
    "minimum_wage_smi_k",
    "firing_cost_indef_months",
}

_FISCAL_FIELDS: Dict[str, type] = {
    # Bucket 1: Social Security, pensions & ERTE
    "payroll_tax_rate_ss": float,
    "payroll_tax_employee_share": float,
    "pension_reserve_fund_bn": float,
    "monthly_pension_per_retiree_k": float,
    "min_pension_per_retiree_k": float,
    "pension_replacement_rate_rho": float,
    "pension_sustainability_factor_psi": float,
    "monthly_unemp_benefit_k": float,
    "retirement_age": float,
    "cpi_pension_indexation": bool,
    "erte_decree_active": bool,
    "enable_intra_year_seasonality": bool,
    # Bucket 2: taxes & labour regulation
    "corporate_tax_rate": float,
    "corporate_rd_tax_credit_bn": float,
    "wealth_tax_rate": float,
    "inheritance_tax_rate": float,
    "bank_windfall_tax_rate": float,
    "vat_general": float,
    "vat_reduced": float,
    "vat_super_reduced": float,
    "minimum_wage_smi_k": float,
    "firing_cost_indef_months": float,
    # Bucket 2: real monthly spending (EUR Bn / month)
    "spend_healthcare_bn": float,
    "spend_basic_ed_bn": float,
    "spend_higher_ed_fp_bn": float,
    "spend_rd_subsidies_bn": float,
    "spend_infrastructure_bn": float,
    "water_infra_share_theta": float,
    "spend_energy_subsidies_bn": float,
    "spend_youth_hiring_bn": float,
    "spend_public_admin_bn": float,
    "spend_regional_transfers_bn": float,
    # Treasury, debt & spread parameters
    "treasury_cash_account_bn": float,
    "treasury_cash_min_buffer_bn": float,
    "debt_to_gdp_target_bar": float,
    "spread_theta_1": float,
    "spread_theta_2": float,
    "spread_theta_3": float,
    "spread_max_bps": float,
    "spread_corp_passthrough_chi": float,
    "regional_execution_multiplier": float,
    "state_capacity_xi": float,
}

_EXOGENOUS_FIELDS = (
    "oil_price", "oil_price_bar", "oil_vartheta", "oil_sigma", "oil_jump_lambda",
    "ez_output_gap", "ez_inflation_annual", "ez_inflation_target", "climate_drought_index",
    "ecb_rate", "ecb_rho", "ecb_r_star", "ecb_phi_pi", "ecb_phi_y", "ecb_omega_dom",
)
_EXPECTATION_FIELDS = ("expected_inflation_12m", "expected_deficit_gdp_12m", "institutional_credibility")
_MACRO_FIELDS = (
    "housing_stock_index", "tourist_rental_share", "market_rent_index", "house_price_index",
    "green_energy_share", "public_infra_grid_rail_bn", "public_infra_water_bn",
    "bank_car_ratio", "bank_npl_ratio",
)
_COHORT_KEYS = {
    "youth": CohortId.YOUTH_PRECARIAT,
    "prime_working": CohortId.PRIME_WORKING,
    "high_skill": CohortId.HIGH_SKILL,
    "capitalists": CohortId.CAPITALISTS,
    "retirees": CohortId.RETIREES,
}


def _build_levers() -> List[Lever]:
    levers: List[Lever] = [
        _attr(name, _fiscal, kind, budget_locked=name in _BUDGET_LOCKED_FISCAL)
        for name, kind in _FISCAL_FIELDS.items()
    ]
    levers.append(Lever("sovereign_debt_bn", float, lambda st: st.fiscal.sovereign_debt_bn, _set_debt_total))
    for name in ("sovereign_debt_short_letras_bn", "sovereign_debt_long_bonos_bn"):
        levers.append(Lever(name, float, lambda st, n=name: getattr(st.fiscal, n), _set_debt_component(name)))

    for key, cohort in _COHORT_KEYS.items():
        levers.append(Lever(
            f"irpf_{key}", float,
            lambda st, c=cohort: st.cohorts[c].irpf_effective_rate,
            _set_irpf(cohort),
            budget_locked=True,
        ))
    for key, cohort in _COHORT_KEYS.items():
        levers.append(Lever(
            f"mpc_{key}", float,
            lambda st, c=cohort: st.cohorts[c].mpc,
            lambda st, value, c=cohort: setattr(st.cohorts[c], "mpc", value),
        ))

    levers += [_attr(name, _exogenous) for name in _EXOGENOUS_FIELDS]
    levers += [_attr(name, _expectations) for name in _EXPECTATION_FIELDS]
    levers += [_attr(name, _macro) for name in _MACRO_FIELDS]

    for sector in SectorId:
        levers.append(Lever(
            f"strike_s{int(sector)}", float,
            lambda st, s=sector: st.sectors[s].strike_disruption,
            _set_strike(sector),
        ))
    return levers


LEVERS: Dict[str, Lever] = {lever.name: lever for lever in _build_levers()}
_DEBT_COMPONENTS = {"sovereign_debt_short_letras_bn", "sovereign_debt_long_bonos_bn"}


def locked_lever_violations(state: MacroState, updates: Mapping[str, Any]) -> List[str]:
    """Names of budget-locked levers that ``updates`` would actually change."""
    return [
        name
        for name, value in updates.items()
        if value is not None
        and LEVERS[name].budget_locked
        and float(value) != float(LEVERS[name].get(state))
    ]


def apply_lever_updates(state: MacroState, updates: Mapping[str, Any]) -> None:
    """Apply every non-None update. Unknown names raise ``KeyError``.

    An explicit Letras/Bonos split takes precedence over a debt total sent in
    the same request (the total is then derived from the components).
    """
    present = {name: value for name, value in updates.items() if value is not None}
    if present.keys() & _DEBT_COMPONENTS:
        present.pop("sovereign_debt_bn", None)
    for name, value in present.items():
        LEVERS[name].set(state, value)
