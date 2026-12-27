r"""
Section 3 & Section 3.7 (v2.2): The Hard Layer Deterministic & Stochastic Macroeconomic Engine.
Implements the EXACT mathematical equations and Stock-Flow Consistent (SFC) identities
specified in Sections 3.1 through 3.7.8 of `master_architecture_systems_specification.md`:

- Section 3.1: Exogenous World & Stochastic Shock Generator (Ornstein-Uhlenbeck + Poisson Jump Oil Price,
  Bivariate AR(2) Eurozone Cycle, Seasonal Markov Drought Index, Supranational Central Bank Inertial Taylor Rule).
- Section 3.7.1: Unit-of-Account Discipline (Real Base-Year t=0 Constant EUR vs. Nominal Current EUR),
  Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}), Strike Disruptions (d_{strike,j,t}),
  Inventory Scarcity Premiums (ScarcityPremium_{j,t}), and Exact Decomposition of Nominal Value Added
  (Active Formal Labor + Employer SS, 15% ERTE Furlough Employer Top-Up, Shadow Income, Corporate Surplus \Pi_{j,t}^{corp},
  and Sector 5 Residential Rental Pool R_{housing,t}^{pool}).
- Section 3.7.2: Two-Stage Human Capital Pipeline (H_{basic,t} -> H_t with 96m & 30m lags, Upskilling Split \psi_{high,t})
  and Closed Demographic Flows & Mortality (N_{1,t} .. N_{6,t}, Births B_{births,t}, Retiree Mortality m_{6,t}).
- Section 3.7.3: Endogenous Skill-Biased Labor Shares (\beta_{j,t}^{high}, \beta_{j,t}^{low_mid}),
  ERTE Furlough Buffer (\mathbb{I}_{ERTE,t}, 65% retention into L_{j,t}^{ERTE}), Short-Term vs. Long-Term
  Unemployment Hysteresis (U_t^{ST}, U_t^{LT}, \zeta_{retrain,t}), Beveridge Matching, and Endogenous NAIRU Drift (u_t^*).
- Section 3.7.4: Disaggregated Public Infrastructure Stock (K_t^{grid_rail}, K_t^{water}), Congestion-Adjusted
  Effective Sectoral TFP (A_{j,t}^{eff}), Water Infrastructure Drought Mitigation (\Omega_t^{eff_damage}),
  Corporate Debt (D_{j,t}^{corp}), SME Working Capital Squeeze & Insolvency Destruction (\delta_{bankrupt,j,t}),
  Tobin's-q Investment, and Two-Variable Housing Pipeline (HS_t, P_t^{house}, R_t^{rent}).
- Section 3.7.5: SFC Household Balance Sheets (W_{c,t}^{fin}, W_{c,t}^{house}, D_{c,t}), Rolling 12-Month Euribor
  Mortgage Reset Queue (\bar{r}_{c,t}^{mort}), Closed Intergenerational Bequest Loop (EstateFin_t, EstateHouse_t,
  \tau_{inherit,t}), Endogenous Net Wealth Gini (Gini_t^W), and Banking Sector NPL / CAR / Credit Crunch Nexus.
- Section 3.7.6: Endogenous Time-Varying Leontief Technical Coefficients (\mathbf{A}_{IO,t}: Green Electrification
  a_{1,j,t} & Digitalization/Software Intensity a_{4,j,t}), Dynamic Value-Added Shares (v_{j,t}), Cumulative REER,
  and Multi-Sector Trade.
- Section 3.7.7: Pension Actuarial Vintage & Replacement Rate (P_{new,t}^{pension}, P_{avg,t}^{pension}),
  Intra-Year 14-Paycheck Pagas Extras (\Omega_{paga,m}) & Quarterly Tax Collection Seasonality (\Omega_{tax,m}),
  Treasury Cash Account (TCA_t), Short-Term Letras del Tesoro (B_t^{short}, \phi_{short}=1/9) & Long-Term Bonos (B_t^{long}, \phi_{long}=1/96).
"""

from __future__ import annotations
import math
from statistics import NormalDist
from typing import Dict, List, Optional
import numpy as np

from .state import (
    CohortId,
    SectorId,
    MacroState,
    create_initial_spain_state,
)
from .clamped_bridge import (
    ClampedBridgeEngine,
    ClampedPolicyPayload,
    DiegeticDiagnosticClue,
    TargetVariable,
)
from .budget import AutomaticBudgetEngine


# Baseline Tick-0 7x7 Leontief Input-Output Technical Coefficient Matrix \mathbf{A}_{IO,0}
LEONTIEF_A_IO_0 = np.array([
    # S1:Energy  S2:Agri  S3:Ind   S4:Tech  S5:RE/Con S6:Tour  S7:Pub
    [0.10,       0.06,    0.08,    0.03,    0.04,     0.05,    0.03],  # From S1: Energy & Utilities
    [0.00,       0.08,    0.01,    0.00,    0.00,     0.09,    0.01],  # From S2: Agriculture & Food
    [0.04,       0.03,    0.12,    0.03,    0.09,     0.02,    0.02],  # From S3: Heavy Industry & Auto
    [0.03,       0.01,    0.05,    0.10,    0.03,     0.03,    0.05],  # From S4: Tech, Pharma & Services
    [0.02,       0.01,    0.02,    0.03,    0.07,     0.04,    0.02],  # From S5: Real Estate & Constr
    [0.01,       0.02,    0.02,    0.03,    0.02,     0.05,    0.02],  # From S6: Tourism & Retail
    [0.00,       0.00,    0.00,    0.00,    0.00,     0.00,    0.01],  # From S7: Public Sector
], dtype=np.float64)

# Backward-compatible module constants
LEONTIEF_A_IO = LEONTIEF_A_IO_0.copy()
LEONTIEF_INVERSE = np.linalg.inv(np.eye(7) - LEONTIEF_A_IO_0)

# Gross fixed capital formation by supplying sector. Investment is not assumed
# to be produced by the same sector that owns the capital stock.
INVESTMENT_ORIGIN_SHARES = {
    SectorId.ENERGY_UTILITIES: 0.03,
    SectorId.AGRICULTURE_FOOD: 0.05,
    SectorId.HEAVY_INDUSTRY_AUTO: 0.42,
    SectorId.TECH_PHARMA_SERVICES: 0.14,
    SectorId.REAL_ESTATE_CONSTR: 0.34,
    SectorId.TOURISM_HOSPITALITY: 0.02,
    SectorId.PUBLIC_SECTOR: 0.00,
}

# Quarterly VAT/Corporate & Annual IRPF Collection Seasonality \Omega_{tax,m} for calendar months m=1..12
# Peaks in Jan (1), Apr (4), Jul (7), Oct (10) (quarterly VAT/Corp) and Jun (6), Nov (11) (IRPF campaign);
# Exact mean across 12 months = 1.000 (Sec 3.7.7.B).
TAX_SEASONALITY_OMEGA = {
    1: 1.18,   # Jan: Q4 VAT & Corporate settlement
    2: 0.85,
    3: 0.85,
    4: 1.16,   # Apr: Q1 VAT & Corporate fractional payment
    5: 0.85,
    6: 1.08,   # Jun: IRPF 1st installment campaign
    7: 1.18,   # Jul: Q2 VAT & Corporate settlement
    8: 0.82,
    9: 0.85,
    10: 1.18,  # Oct: Q3 VAT & Corporate fractional payment
    11: 1.12,  # Nov: IRPF 2nd installment campaign
    12: 0.88,
}

# Share of formal contracts that end and are refilled each month.
MONTHLY_CONTRACT_CHURN = 0.011
# Real growth of the export markets Spain sells into.
WORLD_DEMAND_TREND_ANNUAL = 0.026
VAT_PASS_THROUGH = 0.75  # Share of a VAT change that reaches shop prices
# Percent change in imports for a one percent change in domestic demand.
IMPORT_DEMAND_ELASTICITY = 2.0
# Sectors where payroll costs leave little room to absorb a higher wage floor.


def _extra_pay_factor(calendar_month: int, extra_months: tuple) -> float:
    """Pensions and public pay in this month relative to an average month.

    Spain pays fourteen times a year, with two extra payments in fixed months.
    A country without extra payments pays the same amount every month.
    """
    if not extra_months:
        return 1.0
    payments = 12.0 + len(extra_months)
    return (24.0 if calendar_month in extra_months else 12.0) / payments


LOW_MARGIN_SECTORS = (
    SectorId.AGRICULTURE_FOOD,
    SectorId.REAL_ESTATE_CONSTR,
    SectorId.TOURISM_HOSPITALITY,
)


class HardLayerEngine:
    """
    Deterministic & Stochastic Macroeconomic Sub-Engine (Section 3 & Section 3.7 v2.2 SFC Specification).
    Executes monthly ticks (`step_month`) and full multi-year simulations (`run_simulation`).
    """

    def __init__(
        self,
        initial_state: Optional[MacroState] = None,
        seed: int = 42,
        enable_stochastic_shocks: bool = True,
    ) -> None:
        self.state: MacroState = (
            initial_state.clone() if initial_state is not None else create_initial_spain_state()
        )
        self.rng = np.random.default_rng(seed)
        self.enable_stochastic_shocks = enable_stochastic_shocks
        self.bridge = ClampedBridgeEngine()
        self.history: List[MacroState] = []
        self.current_a_io: np.ndarray = LEONTIEF_A_IO_0.copy()
        self.current_leontief_inv: np.ndarray = LEONTIEF_INVERSE.copy()
        self.baseline_leontief_demand: np.ndarray = np.ones(7, dtype=np.float64)
        self.baseline_potential_output: np.ndarray = np.ones(7, dtype=np.float64)
        self.baseline_tfp_sec3: float = 1.0
        self.baseline_domestic_demand: float = 1.0
        self._income_sigma_scale: Optional[float] = None
        self._income_gini_scale: float = 1.0
        self._deficit_window: List[float] = [0.0] * 12
        self._nominal_gdp_window: List[float] = [self.state.base.monthly_gdp] * 12
        self._calibrate_initial_equilibrium()
        self.budget = AutomaticBudgetEngine(self.state)
        # Rolling 12-month cash deficit and nominal GDP. Using the raw monthly
        # annualisation makes the June/November pension pagas look like a
        # one-month 15%-of-GDP deficit and mechanically triggers a sovereign
        # crisis. The spread/credibility block needs a seasonally complete
        # window instead.
        self._deficit_window: List[float] = [
            float(self.state.fiscal.total_fiscal_deficit_bn)
        ] * 12
        self._nominal_gdp_window: List[float] = [
            float(self.state.monthly_nominal_gdp_bn)
        ] * 12
        self.state.annualized_deficit_to_gdp = float(
            sum(self._deficit_window) / max(100.0, sum(self._nominal_gdp_window))
        )

    def _calibrate_initial_equilibrium(self) -> None:
        """
        Computes Tick-0 baseline production, inventories, value-added shares, household balance sheets,
        wealth Gini, and fiscal balances so that all Section 3.7.8 Master Calibration Table targets hold at t=0.
        """
        s = self.state
        f = s.fiscal
        b = s.base

        # Sync sectoral VAT rates with FiscalState disaggregated VAT levers at t=0
        self._sync_sectoral_vat_rates(is_init=True)

        # Initialize time-varying Leontief matrix A_{IO,0} and value-added shares v_{j,0} = 1 - \sum_i a_{i,j,0}
        self._update_time_varying_leontief_matrix(is_init=True)

        # 1. Compute initial potential output at baseline E_j = 1.0
        total_pot = 0.0
        for sec in s.sectors.values():
            e_elast = 1.0 - sec.alpha_k - sec.beta_l
            sec.energy_input_e = 1.0
            raw_prod = (
                sec.tfp_a
                * (sec.capital_k ** sec.alpha_k)
                * ((sec.human_capital_h * sec.total_effective_labor) ** sec.beta_l)
                * (sec.energy_input_e ** e_elast)
            )
            sec.potential_output = float(raw_prod)
            sec.actual_output = sec.potential_output
            sec.output_gap = 0.0
            sec.investment_monthly = float(sec.depreciation_delta * sec.capital_k * (1.0 + 15.0 * 0.0014))
            sec.avg_wage_w = self._compute_sector_composite_wage(sec)
            sec.avg_wage_w_lag1 = sec.avg_wage_w
            total_pot += sec.potential_output

        # Normalize sectoral TFP so initial total monthly GDP = 120.0 EUR Bn (1,440 Bn Annual, Sec 3.7.8)
        scale_factor = b.monthly_gdp / max(1e-6, total_pot)
        for idx, sec in s.sectors.items():
            sec.tfp_a *= scale_factor
            sec.tfp_a_lag1 = sec.tfp_a
            sec.effective_tfp_a = sec.tfp_a
            sec.effective_tfp_a_lag1 = sec.tfp_a
            sec.baseline_tfp_a = sec.tfp_a
            sec.potential_output *= scale_factor
            sec.actual_output *= scale_factor
            sec.baseline_real_output = sec.actual_output
            sec.nominal_output = sec.actual_output  # P_{j,0} = 1.000
            # Gross output X_{j,0}^{real} = Y_{j,0}^{real} / v_{j,0} (Sec 3.7.1.C)
            sec.potential_gross_output_x = float(sec.potential_output / max(0.1, sec.value_added_share_v))
            sec.effective_potential_gross_x = sec.potential_gross_output_x
            sec.actual_gross_output_x = sec.potential_gross_output_x
            sec.gross_output_demand_x = sec.potential_gross_output_x
            sec.expected_gross_demand_x = sec.potential_gross_output_x
            sec.planned_gross_output_x = sec.potential_gross_output_x
            sec.real_sales_x = sec.potential_gross_output_x
            sec.baseline_gross_output_x = sec.potential_gross_output_x
            # Initialize physical inventory stocks at steady-state target INV_{j,0} = \nu_{inv,j} * X_{j,0}^{demand}
            sec.inventory_target_star = float(sec.inventory_months_target_nu * sec.gross_output_demand_x)
            sec.inventory_stock_real = sec.inventory_target_star
            sec.inventory_change_real = 0.0
            sec.order_backlog_real = 0.0
            sec.inventory_scarcity_premium = 0.0
            sec.baseline_total_labor = sec.total_labor
            sec.target_labor_demand = sec.formal_labor
            self.baseline_potential_output[int(idx) - 1] = sec.potential_output

        self.baseline_tfp_sec3 = s.sectors[SectorId.HEAVY_INDUSTRY_AUTO].tfp_a
        s.total_inventory_stock_real_bn = float(sum(sec.inventory_stock_real for sec in s.sectors.values()))
        s.total_order_backlog_real_bn = 0.0

        s.monthly_gdp_bn = b.monthly_gdp
        s.monthly_nominal_gdp_bn = b.monthly_gdp
        s.annualized_gdp_bn = 12.0 * b.monthly_gdp
        s.nominal_gdp_bn = 12.0 * b.monthly_gdp
        s.gdp_price_deflator = 1.0

        # Active labor force is derived from the cohort populations and LFPRs,
        # exactly as in the demographic sub-engine. Every shadow worker counts as
        # employed, so U = LF - formal - shadow - ERTE without hidden factors.
        total_formal_0 = sum(sec.formal_labor for sec in s.sectors.values())
        total_shadow_0 = sum(sec.labor_shadow for sec in s.sectors.values())
        total_erte_0 = sum(sec.labor_erte for sec in s.sectors.values())
        s.formal_employment_millions = float(total_formal_0)
        s.total_employed_millions = float(total_formal_0 + total_shadow_0 + total_erte_0)
        s.low_mid_labor_force_millions = float(
            s.cohorts[CohortId.YOUTH_PRECARIAT].population_millions
            * s.cohorts[CohortId.YOUTH_PRECARIAT].lfpr
            + s.cohorts[CohortId.PRIME_WORKING].population_millions
            * s.cohorts[CohortId.PRIME_WORKING].lfpr
        )
        s.high_skill_labor_force_millions = float(
            s.cohorts[CohortId.HIGH_SKILL].population_millions
            * s.cohorts[CohortId.HIGH_SKILL].lfpr
        )
        s.active_labor_force_millions = float(
            s.low_mid_labor_force_millions + s.high_skill_labor_force_millions
        )
        s.baseline_labor_force_millions = s.active_labor_force_millions
        s.unemployed_millions = float(
            max(0.0, s.active_labor_force_millions - s.total_employed_millions)
        )
        s.long_term_unemployed_millions = float(0.38 * s.unemployed_millions)
        s.short_term_unemployed_millions = float(0.62 * s.unemployed_millions)
        s.baseline_long_term_unemp_share = float(s.long_term_unemployed_millions / s.active_labor_force_millions)
        s.long_term_unemployment_share = 0.38
        s.retraining_efficiency_zeta = 0.35
        s.effective_search_pool_millions = float(
            s.short_term_unemployed_millions + s.retraining_efficiency_zeta * s.long_term_unemployed_millions
        )
        s.nairu_unemployment_rate = s.baseline_nairu
        s.unemployment_rate = float(s.unemployed_millions / s.active_labor_force_millions)
        # Matching efficiency must at least refill ordinary contract churn at
        # tick 0. Below that, employment decays even with no change in demand.
        churn_vacancies = MONTHLY_CONTRACT_CHURN * sum(
            sec.formal_labor for j, sec in s.sectors.items() if j != SectorId.PUBLIC_SECTOR
        )
        s.beveridge_matching_mu = float(
            1.12 * math.sqrt(churn_vacancies / max(0.05, s.effective_search_pool_millions))
        )
        s.accounting_diagnostics["labor_market_residual_millions"] = float(
            s.active_labor_force_millions - s.total_employed_millions - s.unemployed_millions
        )

        # Initialize current-price factor incomes, corporate finance and banking
        # before household disposable income and fiscal balances.
        self._update_nominal_income_and_corporate_finance(is_init=True)

        # Initialize household incomes, SFC wealth/Gini, and fiscal balances at t=0
        for _ in range(2):
            self._update_household_incomes_and_consumption(
                clamped_offsets={tv: 0.0 for tv in TargetVariable},
                is_init=True,
            )
            self._update_fiscal_and_sovereign_debt(
                clamped_offsets={tv: 0.0 for tv in TargetVariable},
                is_init=True,
            )

        # Record baseline Leontief demand vector at t=0 so output_gap = 0 in steady-state
        cons_by_sector = {j: 0.0 for j in range(1, 8)}
        for coh in s.cohorts.values():
            for j_idx, weight in coh.basket_weights.items():
                cons_by_sector[j_idx] += weight * coh.consumption

        gov_by_sector = self._government_demand_by_sector()
        investment_by_origin = self._investment_demand_by_origin()
        self.baseline_domestic_demand = float(
            sum(cons_by_sector.values()) + sum(gov_by_sector.values()) + investment_by_origin.sum()
        )
        self._update_baseline_trade_flows()

        final_demand_0 = np.zeros(7, dtype=np.float64)
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            sec.consumption_demand_monthly = cons_by_sector[idx]
            sec.gov_purchases_monthly = gov_by_sector[idx]
            final_demand_0[idx - 1] = (
                cons_by_sector[idx]
                + investment_by_origin[idx - 1]
                + gov_by_sector[idx]
                + sec.net_exports_monthly
            )
        s.final_demand_real = [float(value) for value in final_demand_0]
        self.baseline_leontief_demand = self.current_leontief_inv @ final_demand_0
        # Inventory expectations are anchored to the demand-clearing vector, not
        # to potential output. Keeping the physical opening stock then allows a
        # strike to draw it down, as specified.
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            sec.expected_gross_demand_x = float(self.baseline_leontief_demand[idx - 1])
            sec.inventory_target_star = float(
                sec.inventory_months_target_nu * sec.expected_gross_demand_x
            )
        # Intermediate demand is A_IO X, not A_IO Y.
        gross_output_vec = np.array(
            [s.sectors[SectorId(i)].actual_gross_output_x for i in range(1, 8)],
            dtype=np.float64,
        )
        interm_0 = self.current_a_io @ gross_output_vec
        for idx in range(1, 8):
            s.sectors[SectorId(idx)].intermediate_demand_monthly = float(interm_0[idx - 1])
        # Calibrate productive capacity to the demand-clearing sectoral
        # composition instead of normalizing output to a mismatched final-demand
        # vector. Total real GDP remains exactly 120 Bn/month.
        demand_gdp = float(
            sum(
                s.sectors[SectorId(i)].value_added_share_v
                * self.baseline_leontief_demand[i - 1]
                for i in range(1, 8)
            )
        )
        supply_scale = b.monthly_gdp / max(1e-6, demand_gdp)
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            target_gross = float(self.baseline_leontief_demand[idx - 1] * supply_scale)
            target_value_added = float(target_gross * sec.value_added_share_v)
            old_potential = max(1e-6, sec.potential_output)
            tfp_ratio = target_value_added / old_potential
            sec.tfp_a *= tfp_ratio
            sec.tfp_a_lag1 = sec.tfp_a
            sec.effective_tfp_a = sec.tfp_a
            sec.effective_tfp_a_lag1 = sec.tfp_a
            sec.baseline_tfp_a = sec.tfp_a
            sec.potential_output = target_value_added
            sec.actual_output = target_value_added
            sec.output_gap = 0.0
            sec.baseline_real_output = sec.actual_output
            sec.potential_gross_output_x = target_gross
            sec.effective_potential_gross_x = target_gross
            sec.actual_gross_output_x = target_gross
            sec.gross_output_demand_x = target_gross
            sec.expected_gross_demand_x = target_gross
            sec.planned_gross_output_x = target_gross
            sec.real_sales_x = target_gross
            sec.baseline_gross_output_x = target_gross
            sec.inventory_target_star = float(
                sec.inventory_months_target_nu * target_gross
            )
            sec.inventory_stock_real = sec.inventory_target_star
            sec.inventory_change_real = 0.0
            sec.order_backlog_real = 0.0
            sec.nominal_output = float(sec.price_level_p * target_value_added)
            self.baseline_potential_output[idx - 1] = sec.potential_output

        self.baseline_tfp_sec3 = s.sectors[SectorId.HEAVY_INDUSTRY_AUTO].tfp_a
        s.monthly_gdp_bn = b.monthly_gdp
        s.annualized_gdp_bn = 12.0 * b.monthly_gdp
        s.monthly_nominal_gdp_bn = b.monthly_gdp
        s.nominal_gdp_bn = 12.0 * b.monthly_gdp
        s.total_inventory_stock_real_bn = float(
            sum(sec.inventory_stock_real for sec in s.sectors.values())
        )
        s.total_order_backlog_real_bn = 0.0
        gross_output_vec = np.array(
            [s.sectors[SectorId(i)].actual_gross_output_x for i in range(1, 8)],
            dtype=np.float64,
        )
        self.baseline_leontief_demand = gross_output_vec.copy()
        s.final_demand_real = [
            float(value * supply_scale) for value in final_demand_0
        ]
        interm_0 = self.current_a_io @ gross_output_vec
        for idx in range(1, 8):
            s.sectors[SectorId(idx)].intermediate_demand_monthly = float(interm_0[idx - 1])
        s.accounting_diagnostics["io_output_demand_gap_bn"] = float(
            np.max(np.abs(gross_output_vec - self.baseline_leontief_demand))
        )

        # Opening real unit labour costs are each sector's own break-even reference.
        for sec in s.sectors.values():
            sec.baseline_unit_labor_cost_real = float(
                sec.avg_wage_w / max(1e-6, sec.effective_tfp_a * sec.price_level_p)
            )

        # Income pools and household demand must use the calibrated output mix.
        self._update_nominal_income_and_corporate_finance(is_init=True)
        for _ in range(2):
            self._update_household_incomes_and_consumption(
                clamped_offsets={tv: 0.0 for tv in TargetVariable},
                is_init=True,
            )
            self._update_fiscal_and_sovereign_debt(
                clamped_offsets={tv: 0.0 for tv in TargetVariable},
                is_init=True,
            )

        self._update_banking_balance_sheet(is_init=True)
        self._update_per_capita_metrics(is_init=True)

    def _update_time_varying_leontief_matrix(self, is_init: bool = False) -> None:
        r"""
        Section 3.7.6.A: Secular Evolution of the Leontief Technical Coefficients (\mathbf{A}_{IO,t}).
        1. Green Electrification & Decarbonization (\theta_{renew,t} \in [0.42, 0.92]):
           a_{1,j,t} = a_{1,j,0} * (1 - 0.28 * (\theta_{renew,t} - \theta_{renew,0}))
        2. Digitalization & Software Intensity:
           a_{4,j,t} = a_{4,j,0} * (A_{j,t} / A_{j,0})^{0.35}
        3. Dynamic Value-Added Share:
           v_{j,t} = 1 - \sum_{i=1}^7 a_{i,j,t}
        """
        s = self.state
        a_io = LEONTIEF_A_IO_0.copy()

        # 1. Row 0 (Sector 1: Energy & Utilities) scales with Green Electrification \theta_{renew,t}
        energy_mult = float(
            np.clip(1.0 - 0.28 * (s.green_energy_share - s.baseline_green_energy_share), 0.70, 1.15)
        )
        a_io[0, :] = LEONTIEF_A_IO_0[0, :] * energy_mult
        s.leontief_energy_intensity_mult = energy_mult

        # 2. Row 3 (Sector 4: Tech, Pharma & High-Value Services) scales with (A_{j,t} / A_{j,0})^{0.35}
        tech_mults = []
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            if is_init or sec.baseline_tfp_a <= 0.0:
                t_mult = 1.0
            else:
                t_mult = float(np.clip((sec.tfp_a / sec.baseline_tfp_a) ** 0.35, 0.85, 1.45))
            a_io[3, idx - 1] = LEONTIEF_A_IO_0[3, idx - 1] * t_mult
            tech_mults.append(t_mult)
        s.leontief_tech_intensity_mult = float(np.mean(tech_mults))

        self.current_a_io = a_io
        self.current_leontief_inv = np.linalg.inv(np.eye(7) - a_io)

        # 3. Update value-added shares v_{j,t} = 1 - \sum_{i=1}^7 a_{i,j,t}
        col_sums = np.sum(a_io, axis=0)
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            sec.value_added_share_v = float(np.clip(1.0 - col_sums[idx - 1], 0.50, 0.99))
            if is_init:
                sec.baseline_value_added_share_v = sec.value_added_share_v

    @staticmethod
    def _compute_net_wealth_gini(cohorts: Dict[CohortId, object]) -> float:
        r"""
        Section 3.7.5.B: Computes the population-weighted Net Wealth Gini (Gini_t^W)
        across the 5 adult cohorts c \in {2, 3, 4, 5, 6} using population N_{c,t}
        and net worth NW_{c,t} = W_{c,t}^{fin} + W_{c,t}^{house} - D_{c,t}.
        Includes within-cohort lognormal dispersion calibrated so Tick-0 Gini_0^W = 0.585.
        """
        adult_ids = [
            CohortId.YOUTH_PRECARIAT,
            CohortId.PRIME_WORKING,
            CohortId.HIGH_SKILL,
            CohortId.CAPITALISTS,
            CohortId.RETIREES,
        ]
        pops = np.array([max(1e-6, cohorts[cid].population_millions) for cid in adult_ids], dtype=np.float64)
        nws = np.array([max(0.0, cohorts[cid].net_wealth_bn) for cid in adult_ids], dtype=np.float64)
        total_pop = float(np.sum(pops))
        total_nw = float(np.sum(nws))
        if total_pop <= 0.0 or total_nw <= 0.0:
            return 0.585

        per_cap = nws / pops
        order = np.argsort(per_cap)
        p_shares = pops[order] / total_pop
        w_shares = nws[order] / total_nw

        cum_w = np.cumsum(w_shares)
        cum_w_prev = np.concatenate(([0.0], cum_w[:-1]))
        between_gini = float(1.0 - np.sum(p_shares * (cum_w + cum_w_prev)))
        # Calibrate household equivalence scale offset (-0.02985) so baseline Tick-0 Gini = 0.585 (Table 3.7.8)
        return float(np.clip(between_gini - 0.02985, 0.25, 0.92))

    def _consumer_tax_factor(self, coh) -> float:
        """How much VAT changes since t=0 have raised this cohort's own basket."""
        return 1.0 + sum(
            coh.basket_weights.get(j, 0.0) * self.state.sectors[SectorId(j)].consumer_tax_wedge for j in range(1, 7)
        )

    def _update_per_capita_metrics(self, is_init: bool = False) -> None:
        """
        Computes all national per-capita, cohort per-capita, and sectoral per-worker metrics.
        Note: 1 EUR Bn / 1 Million people = 1,000 EUR per person.
        """
        s = self.state
        f = s.fiscal

        prev_real_gdp_pc = s.real_gdp_per_capita_eur
        total_pop_m = sum(coh.population_millions for coh in s.cohorts.values())
        s.total_population_millions = float(max(1.0, total_pop_m))

        # 1. National Per-Capita Metrics
        s.real_gdp_per_capita_eur = float((s.annualized_gdp_bn * 1000.0) / s.total_population_millions)
        s.nominal_gdp_per_capita_eur = float((s.nominal_gdp_bn * 1000.0) / s.total_population_millions)

        if is_init:
            s.real_gdp_per_capita_growth_annual = s.real_gdp_growth_annual
        else:
            monthly_pc_gr = (s.real_gdp_per_capita_eur - prev_real_gdp_pc) / max(1e-6, prev_real_gdp_pc)
            s.real_gdp_per_capita_growth_annual = float(
                0.85 * s.real_gdp_per_capita_growth_annual + 0.15 * (12.0 * monthly_pc_gr)
            )

        total_yd_bn = sum(coh.disposable_income for coh in s.cohorts.values())
        total_cons_bn = sum(coh.consumption for coh in s.cohorts.values())
        s.per_capita_disposable_income_monthly_eur = float((total_yd_bn * 1000.0) / s.total_population_millions)
        s.per_capita_consumption_monthly_eur = float((total_cons_bn * 1000.0) / s.total_population_millions)
        s.per_capita_sovereign_debt_eur = float((f.sovereign_debt_bn * 1000.0) / s.total_population_millions)
        s.per_capita_tax_revenue_monthly_eur = float(
            ((f.total_tax_revenue_bn + f.ss_monthly_revenue_bn) * 1000.0) / s.total_population_millions
        )
        s.per_capita_public_spending_monthly_eur = float(
            ((f.primary_expenditure_bn + f.ss_monthly_pensions_bn + f.ss_monthly_unemp_bn - f.ss_budget_transfer_bn) * 1000.0)
            / s.total_population_millions
        )

        # 2. Cohort Per-Capita Metrics (EUR / person in Cohort c)
        for coh in s.cohorts.values():
            pop_m = max(1e-6, coh.population_millions)
            coh.per_capita_wage_monthly_eur = float((coh.gross_wage_income * 1000.0) / pop_m)
            coh.per_capita_cap_rent_monthly_eur = float((coh.gross_capital_rent_income * 1000.0) / pop_m)
            coh.per_capita_transfers_monthly_eur = float((coh.public_transfers * 1000.0) / pop_m)
            coh.per_capita_debt_service_monthly_eur = float((coh.debt_service * 1000.0) / pop_m)
            coh.per_capita_disposable_monthly_eur = float((coh.disposable_income * 1000.0) / pop_m)
            coh.per_capita_disposable_annual_eur = float(12.0 * coh.per_capita_disposable_monthly_eur)
            coh.per_capita_consumption_monthly_eur = float((coh.consumption * 1000.0) / pop_m)
            coh.per_capita_savings_monthly_eur = float((coh.savings * 1000.0) / pop_m)
            coh.per_capita_debt_stock_eur = float((coh.debt_stock_bn * 1000.0) / pop_m)
            coh.per_capita_financial_wealth_eur = float((coh.financial_wealth_bn * 1000.0) / pop_m)
            coh.per_capita_net_wealth_eur = float((coh.net_wealth_bn * 1000.0) / pop_m)

            deflator_c = max(
                0.5,
                s.gdp_price_deflator * (1.0 + 0.5 * (coh.cohort_cpi_annual - s.headline_cpi_annual))
                * self._consumer_tax_factor(coh),
            )
            real_pc_yd = coh.per_capita_disposable_monthly_eur / deflator_c
            if is_init:
                coh.baseline_per_capita_real_yd = real_pc_yd
                coh.per_capita_real_disposable_index = 100.0
            else:
                coh.per_capita_real_disposable_index = float(
                    100.0 * (real_pc_yd / max(1e-6, coh.baseline_per_capita_real_yd))
                )

        # 3. Sectoral Per-Worker Metrics (EUR / worker in Sector j)
        for sec in s.sectors.values():
            workers_m = max(1e-6, sec.total_labor)
            sec.output_per_worker_annual_eur = float((sec.actual_output * 12.0 * 1000.0) / workers_m)
            sec.capital_per_worker_eur = float((sec.capital_k * 1000.0) / workers_m)

        self._update_income_distribution(is_init)

    @staticmethod
    def _compute_sector_composite_wage(sec) -> float:
        """Computes composite wage W_{j,t} across Indefinidos, Temporales, and Shadow workers."""
        tot = max(1e-6, sec.total_labor)
        return float(
            (
                sec.labor_indefinidos * sec.monthly_wage_indef
                + sec.labor_temporales * sec.monthly_wage_temp
                + sec.labor_shadow * sec.monthly_wage_shadow
            )
            / tot
        )

    def _sync_sectoral_vat_rates(self, is_init: bool = False) -> None:
        r"""
        Maps Bucket 2 Disaggregated VAT levers (General 21%, Reduced 10%, Super-Reduced 4%)
        onto each sector j and computes \Delta \tau_{VAT,j} = \tau_{VAT,j,t} - \tau_{VAT,j,t-1}.
        """
        s = self.state
        f = s.fiscal
        vat_map = {
            SectorId.ENERGY_UTILITIES: f.vat_general,
            SectorId.AGRICULTURE_FOOD: f.vat_super_reduced,
            SectorId.HEAVY_INDUSTRY_AUTO: f.vat_general,
            SectorId.TECH_PHARMA_SERVICES: f.vat_general,
            SectorId.REAL_ESTATE_CONSTR: f.vat_reduced,
            SectorId.TOURISM_HOSPITALITY: f.vat_reduced,
            SectorId.PUBLIC_SECTOR: 0.0,
        }
        for j, sec in s.sectors.items():
            if is_init:
                sec.vat_rate = vat_map[j]
                sec.vat_rate_lag1 = vat_map[j]
                sec.delta_tau_vat = 0.0
            else:
                sec.vat_rate_lag1 = sec.vat_rate
                sec.vat_rate = vat_map[j]
                sec.delta_tau_vat = float(sec.vat_rate - sec.vat_rate_lag1)
                # Shops pass on most of a VAT change at once. It moves what
                # households pay, not what producers earn.
                step = VAT_PASS_THROUGH * sec.delta_tau_vat / (1.0 + sec.vat_rate_lag1)
                sec.consumer_tax_wedge = float(sec.consumer_tax_wedge + step)
                sec.recent_vat_changes = sec.recent_vat_changes[1:] + [float(step)]

    def _government_demand_by_sector(self) -> Dict[int, float]:
        """Classify each fiscal programme once as a real government purchase.

        Education, health, energy support, youth hiring subsidies and R&D support
        are purchases of real output here. They are deliberately not also booked
        as household transfers in ``_update_household_incomes_and_consumption``.
        """
        f = self.state.fiscal
        eta = f.regional_execution_multiplier
        # Regional financing ultimately purchases regional health, education
        # and local services. It is therefore part of general-government real
        # demand rather than an unexplained leakage.
        regional = f.spend_regional_transfers_bn * eta
        return {
            1: f.spend_energy_subsidies_bn + 0.05 * regional,
            2: 0.2 * self.state.base.money + 0.05 * regional,
            3: 0.35 * f.spend_infrastructure_bn,
            4: f.spend_rd_subsidies_bn + 0.05 * regional,
            5: 0.65 * f.spend_infrastructure_bn * eta + 0.10 * regional,
            6: f.spend_youth_hiring_bn + 0.05 * regional,
            7: (
                (f.spend_healthcare_bn + f.spend_basic_ed_bn + f.spend_higher_ed_fp_bn) * eta
                + f.spend_public_admin_bn
                + 0.70 * regional
            ),
        }

    def _investment_demand_by_origin(self) -> np.ndarray:
        """Distribute gross fixed investment across supplying sectors."""
        s = self.state
        total_investment = float(sum(sec.investment_monthly for sec in s.sectors.values()))
        investment = np.zeros(7, dtype=np.float64)
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            sec.investment_demand_by_origin = float(
                total_investment * INVESTMENT_ORIGIN_SHARES[SectorId(idx)]
            )
            investment[idx - 1] = sec.investment_demand_by_origin
        return investment

    def _update_baseline_trade_flows(self) -> None:
        """Initialize the sectoral export/import stocks used by the trade block."""
        s = self.state
        m = s.base.money
        baseline_net = {
            SectorId.ENERGY_UTILITIES: -s.sectors[SectorId.ENERGY_UTILITIES].baseline_imports_real * (1.0 - 0.55 * s.green_energy_share),
            SectorId.AGRICULTURE_FOOD: 3.4 * m - 2.2 * m,
            SectorId.HEAVY_INDUSTRY_AUTO: 2.5 * m,
            SectorId.TECH_PHARMA_SERVICES: 4.8 * m - 3.6 * m,
            SectorId.REAL_ESTATE_CONSTR: 0.0,
            SectorId.TOURISM_HOSPITALITY: 4.2 * m,
            SectorId.PUBLIC_SECTOR: 0.0,
        }
        for j, sec in s.sectors.items():
            sec.imports_real_monthly = float(sec.baseline_imports_real)
            sec.exports_real_monthly = float(max(0.0, sec.baseline_imports_real + baseline_net[j]))
            sec.net_exports_monthly = float(sec.exports_real_monthly - sec.imports_real_monthly)

    def apply_clamped_policy(self, payload: ClampedPolicyPayload) -> None:
        """Registers a validated DMaster micro-agent policy schedule into the Clamped Bridge."""
        self.bridge.register_payload(payload, current_month=self.state.month_tick)

    def step_month(self) -> tuple[MacroState, List[DiegeticDiagnosticClue]]:
        """
        Advances the Hard Layer by 1 monthly tick (t -> t + 1).
        Returns the updated state and any Diegetic Diagnostic Clues emitted this tick.
        """
        s = self.state
        s.month_tick += 1
        s.fiscal.calendar_month = ((s.month_tick - 1) % 12) + 1

        # 0a. Automatic budget regime: January activation/prorogation, October
        # proposal and any active Troika adjustment happen before this tick.
        self.budget.on_month_start(s)

        # 0b. Evaluate Clamped Deterministic Bridge offsets and due diagnostic clues
        clamped_offsets, clues_due = self.bridge.compute_clamped_offsets(s.month_tick)

        # 1. Exogenous World & Stochastic Shocks (Section 3.1)
        self._step_exogenous_shocks()

        # 2. Public Infrastructure (K_t^{grid_rail}, K_t^{water}), Two-Stage Human Capital (H_{basic,t} -> H_t),
        #    State Capacity (\Xi_t), Regional Execution (\eta_{reg,t}), & Time-Varying Leontief Matrix (Sec 3.7.2, 3.7.4, 3.7.6)
        self._step_state_capacity_and_pipelines(clamped_offsets)

        # 3. Three-Tier Labor Market, ERTE Furlough Stabilizer, Two-Pool Unemployment Hysteresis (U_t^{ST}, U_t^{LT}),
        #    NAIRU Drift (u_t^*), Skill-Biased Labor Shares, & Shadow Economy (Sec 3.4 & 3.7.3)
        self._step_labor_market_and_shadow_economy(clamped_offsets)

        # 3b. Banking credit-supply channel for this tick's private borrowing.
        self._step_credit_supply(clamped_offsets)

        # 4. Endogenous Growth Production, Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}),
        #    Strike Disruptions, Exact Value-Added Decomposition, Corporate Debt & SME Defaults (Sec 3.3, 3.7.1 & 3.7.4)
        self._step_sectoral_production_and_demand(clamped_offsets)

        # 5. Real Estate Housing Stock (HS_t), House Prices (P_t^{house}), Tourist Diversion & Market Rents (R_t^{rent}) (Sec 3.3 & 3.7.4)
        self._step_housing_and_rents(clamped_offsets)

        # 6. Forward-Looking Expectations (Lucas Critique) & Augmented Sectoral Phillips Curves with Scarcity Premiums (Sec 3.5 & 3.7.1.A)
        self._step_expectations_and_inflation(clamped_offsets)

        # 6b. Recompute factor-income pools and corporate finance at the new
        # current prices so nominal value added reconciles exactly.
        self._update_nominal_income_and_corporate_finance()

        # 7. Closed Demographic Matrix (Births, Cohort Aging, Retiree Mortality m_{6,t}, Fertility f_t, Migration) (Sec 3.2 & 3.7.2.B)
        self._step_demographics_and_migration()

        # 8. Household Disposable Income, Rolling 12m Euribor Mortgage Reset Queue (\bar{r}_{c,t}^{mort}),
        #    Closed Bequest Loop, SFC Wealth Accumulation, Wealth Gini & Banking NPL/CAR Nexus (Sec 3.2, 3.7.5 & 3.7.7.A)
        self._update_household_incomes_and_consumption(clamped_offsets, is_init=False)

        # 9. Non-Zero-Sum Fiscal Accounting, Intra-Year Seasonality (\Omega_{paga,m}, \Omega_{tax,m}),
        #    Treasury Cash Account (TCA_t), Short Letras / Long Bonos Rollover & Sovereign Spreads (Sec 3.6 & 3.7.7.B)
        self._update_fiscal_and_sovereign_debt(clamped_offsets, is_init=False)

        # 9b. Automatic budget outturn, annual YTD totals and rolling projection
        self.budget.on_month_end(s)

        # 9c. Bank balance-sheet closure from the realized SFC loan flows.
        self._update_banking_balance_sheet(is_init=False)

        # 9d. National Per-Capita, Cohort Per-Capita & Sectoral Per-Worker Metrics
        self._update_per_capita_metrics(is_init=False)

        # 10. Disaggregated Cohort Approval (*Barometro CIS*) (Section 4.6)
        self._step_cohort_polling()

        snapshot = s.clone()
        self.history.append(snapshot)
        return snapshot, clues_due

    def run_simulation(self, months: int = 48) -> List[MacroState]:
        """Runs `months` consecutive monthly ticks and returns the state trajectory."""
        for _ in range(months):
            self.step_month()
        return self.history

    # -------------------------------------------------------------------------
    # Sub-Engine Step Methods (Exact Section 3 & Section 3.7 v2.2 Equations)
    # -------------------------------------------------------------------------

    def _step_exogenous_shocks(self) -> None:
        r"""
        Section 3.1 & 3.7.4.A:
        - Ornstein-Uhlenbeck Oil with Poisson Jumps:
          dP_t^{oil} = \vartheta (\bar{P}^{oil} - P_t^{oil})dt + \sigma_{oil} dW_t + J_t dN_t(\lambda_{jump})
        - Bivariate AR(2) Eurozone Cycle (Y_t^{EZ}, \pi_t^{EZ}) & Cumulative P_t^{EZ}
        - Seasonal Markov Drought Index (\Omega_t^{clim}) & Water Infrastructure Mitigation (\Omega_t^{eff_damage}):
          \Omega_t^{eff_damage} = (1 - \Omega_t^{clim}) * \exp(-0.85 * (K_{t-1}^{water} - K_0^{water}) / K_0^{water})
        - Inertial Taylor Rule for Supranational Central Bank (i_t^{ECB}):
          i_t^{ECB} = \max(0, \rho_{ecb} i_{t-1}^{ECB} + (1 - \rho_{ecb})[r^* + \pi_t^{EZ} + \phi_\pi(\pi_t^{EZ} - \bar{\pi}) + \phi_y(Y_t^{EZ} - \bar{Y}^{EZ})])
          with domestic weight \omega_{dom} \approx 0.10.
        """
        s = self.state
        exo = s.exogenous
        month_of_year = s.fiscal.calendar_month

        if self.enable_stochastic_shocks:
            # 1. Global Commodity & Energy Index (P_t^{oil}): Exact Ornstein-Uhlenbeck + Poisson Jump
            dt = exo.dt
            dW_t = float(self.rng.normal(0.0, math.sqrt(dt)))
            dN_t = 1 if self.rng.uniform(0.0, 1.0) < (exo.oil_jump_lambda * dt) else 0
            J_t = float(self.rng.normal(exo.oil_jump_mean, exo.oil_jump_std)) if dN_t == 1 else 0.0

            exo.last_dW_t = dW_t
            exo.last_dN_t = dN_t
            exo.last_J_t = J_t

            dP_oil = (
                exo.oil_vartheta * (exo.oil_price_bar - exo.oil_price) * dt
                + exo.oil_sigma * dW_t
                + J_t * dN_t
            )
            exo.oil_price = float(np.clip(exo.oil_price + dP_oil, 45.0, 165.0))

            # 2. Eurozone Business Cycle (Y_t^{EZ}, \pi_t^{EZ}) - Bivariate AR(2)
            eps_y = float(self.rng.normal(0.0, 0.0040))
            new_ez_gap = float(
                np.clip(
                    0.75 * exo.ez_output_gap + 0.12 * exo.ez_output_gap_lag1 + eps_y,
                    -0.050,
                    0.040,
                )
            )
            exo.ez_output_gap_lag1 = exo.ez_output_gap
            exo.ez_output_gap = new_ez_gap
            exo.ez_gdp = float(exo.ez_gdp_bar * (1.0 + exo.ez_output_gap))

            eps_pi = float(self.rng.normal(0.0, 0.0012))
            oil_pass = 0.012 * ((exo.oil_price - exo.oil_price_bar) / exo.oil_price_bar)
            new_ez_pi = float(
                np.clip(
                    0.70 * exo.ez_inflation_annual
                    + 0.12 * exo.ez_inflation_lag1
                    + 0.18 * exo.ez_inflation_target
                    + 0.15 * exo.ez_output_gap
                    + oil_pass
                    + eps_pi,
                    0.002,
                    0.075,
                )
            )
            exo.ez_inflation_lag1 = exo.ez_inflation_annual
            exo.ez_inflation_annual = new_ez_pi

            # 3. Seasonal Markov Climate & Drought Index (\Omega_t^{clim})
            is_summer = 5 <= month_of_year <= 8
            if not exo.in_drought_regime:
                p_enter = 0.16 if is_summer else 0.04
                if self.rng.uniform(0.0, 1.0) < p_enter:
                    exo.in_drought_regime = True
            else:
                p_exit = 0.18 if is_summer else 0.42
                if self.rng.uniform(0.0, 1.0) < p_exit:
                    exo.in_drought_regime = False

            target_clim = 0.84 if exo.in_drought_regime else 1.00
            clim_noise = float(self.rng.normal(0.0, 0.015))
            exo.climate_drought_index = float(
                np.clip(
                    0.65 * exo.climate_drought_index + 0.35 * target_clim + clim_noise,
                    0.72,
                    1.05,
                )
            )
        else:
            exo.last_dW_t = 0.0
            exo.last_dN_t = 0
            exo.last_J_t = 0.0
            exo.ez_gdp = float(exo.ez_gdp_bar * (1.0 + exo.ez_output_gap))

        # Cumulative Eurozone Price Level P_t^{EZ} = P_{t-1}^{EZ} * (1 + \pi_t^{EZ} / 12)
        exo.ez_price_level = float(exo.ez_price_level * (1.0 + exo.ez_inflation_annual / 12.0))

        # Water-Infrastructure-Mitigated Drought Damage (Sec 3.7.4.A):
        # \Omega_t^{eff_damage} = \Omega_{drought\_severity} * \exp(-0.85 * (K_{t-1}^{water} - K_0^{water}) / K_0^{water})
        raw_drought_damage = max(0.0, 1.0 - exo.climate_drought_index)
        water_mitigation = math.exp(
            -0.85 * ((s.public_infra_water_bn - s.baseline_infra_water_bn) / max(1.0, s.baseline_infra_water_bn))
        )
        exo.effective_drought_damage = float(np.clip(raw_drought_damage * water_mitigation, 0.0, 0.35))

        # 4. Supranational Central Bank (ECB) Inertial Taylor Rule (Exact Eq. in Section 3.1)
        exo.ecb_rate_lag1 = exo.ecb_rate
        dom_pi = s.headline_cpi_annual
        dom_gap = (s.monthly_gdp_bn - s.base.monthly_gdp) / s.base.monthly_gdp
        ez_gap_rel = (exo.ez_gdp - exo.ez_gdp_bar) / max(1e-6, exo.ez_gdp_bar)

        pi_eff = (1.0 - exo.ecb_omega_dom) * exo.ez_inflation_annual + exo.ecb_omega_dom * dom_pi
        y_gap_eff = (1.0 - exo.ecb_omega_dom) * ez_gap_rel + exo.ecb_omega_dom * dom_gap

        taylor_bracket = (
            exo.ecb_r_star
            + pi_eff
            + exo.ecb_phi_pi * (pi_eff - exo.ez_inflation_target)
            + exo.ecb_phi_y * y_gap_eff
        )
        new_ecb = max(
            0.0,
            exo.ecb_rho * exo.ecb_rate_lag1 + (1.0 - exo.ecb_rho) * taylor_bracket,
        )
        exo.ecb_rate = float(np.clip(new_ecb, 0.0, 0.085))
        s.deposit_rate_annual = float(0.50 * exo.ecb_rate)

    def _step_state_capacity_and_pipelines(
        self, clamped_offsets: Dict[TargetVariable, float]
    ) -> None:
        r"""
        Sections 3.7.2.A, 3.7.4.A & 3.7.6.A:
        - Administrative State Capacity (\Xi_t) & Regional Execution (\eta_{reg,t})
        - Disaggregated Public Infrastructure Stock:
          K_t^{grid_rail} = (1 - \delta_{pub}) K_{t-1}^{grid_rail} + (1 - \theta_{water,t}) \eta_{reg,t} G_{infra,t}^{real}
          K_t^{water}     = (1 - \delta_{pub}) K_{t-1}^{water}     + \theta_{water,t} \eta_{reg,t} G_{infra,t}^{real}
        - Two-Stage Human Capital Pipeline (H_{basic,t} -> H_t):
          Stage 1 (96m EMA): H_{basic,t} = (1 - 1/96) H_{basic,t-1} + (1/96) * (((\eta_{reg,t} G_{basic_ed,t}^{real}/N_{1,t}) / (G_{basic_ed,0}/N_{1,0}))^{0.40})
          Stage 2 (30m EMA): H_t^{target} = H_{basic,t-1}^{0.55} * (((\eta_{reg,t} G_{fp_uni,t}^{real}/N_{2,t}) / (G_{fp_uni,0}/N_{2,0}))^{0.45})
                             H_t = (1 - 1/30) H_{t-1} + (1/30) H_t^{target} - \xi_{drain} * (M_t^{out} / (N_{2,t} + N_{4,t}))
        - Congestion-Adjusted Effective Sectoral TFP:
          A_{j,t}^{eff} = A_{j,t} * ((K_{t-1}^{grid_rail} / K_0^{grid_rail}) / (Y_{t-1}^{real} / Y_0^{real}))^{\gamma_{pub}}
        - Secular Evolution of Leontief Matrix \mathbf{A}_{IO,t}
        """
        s = self.state
        f = s.fiscal

        # 1. Administrative State Capacity \Xi_t driven by Sector 7 Public Admin spending (baseline 3.3 Bn/m)
        admin_ratio = f.spend_public_admin_bn / s.base.admin_bn
        target_xi = s.base.state_capacity * (admin_ratio ** 0.35) + clamped_offsets[TargetVariable.STATE_CAPACITY_XI]
        f.state_capacity_xi = float(
            np.clip(0.85 * f.state_capacity_xi + 0.15 * target_xi, 0.35, 0.98)
        )

        # 2. Regional Execution Multiplier \eta_{reg,t} \in [0.65, 1.15] driven by regional transfers (baseline 6.6 Bn/m)
        reg_ratio = f.spend_regional_transfers_bn / s.base.regional_bn
        target_eta = (
            0.95 * (reg_ratio ** 0.30)
            + clamped_offsets[TargetVariable.REGIONAL_EXECUTION_MULTIPLIER]
        )
        f.regional_execution_multiplier = float(
            np.clip(0.80 * f.regional_execution_multiplier + 0.20 * target_eta, 0.65, 1.15)
        )
        eta = f.regional_execution_multiplier

        # 3. Disaggregated Public Infrastructure Stock (Sec 3.7.4.A & 3.7.8)
        # Note: At t=0, \delta_{pub} = 0.0025, K_0^{grid_rail} = 780 Bn (depreciation 1.95 Bn/m),
        # K_0^{water} = 140 Bn (depreciation 0.35 Bn/m). With G_{infra,0} = 2.5 Bn and \eta_{reg,0} = 0.95
        # (\eta * G = 2.375 Bn/m), (1 - 0.20)*2.375 = 1.90 Bn/m and 0.20*2.375 = 0.475 Bn/m.
        k_grid_lag1 = s.public_infra_grid_rail_bn
        delta_pub = s.public_infra_depreciation_delta
        theta_w = float(np.clip(f.water_infra_share_theta, 0.05, 0.60))

        s.public_infra_grid_rail_bn = float(
            (1.0 - delta_pub) * s.public_infra_grid_rail_bn
            + (1.0 - theta_w) * eta * f.spend_infrastructure_bn
        )
        s.public_infra_water_bn = float(
            (1.0 - delta_pub) * s.public_infra_water_bn
            + theta_w * eta * f.spend_infrastructure_bn
        )

        # Congestion-Adjusted Infrastructure Multiplier ((K_{t-1}^{grid_rail}/K_0) / (Y_{t-1}^{real}/Y_0))^{\gamma_{pub}}
        grid_ratio = k_grid_lag1 / max(1.0, s.baseline_infra_grid_rail_bn)
        gdp_ratio = s.monthly_gdp_bn / s.base.monthly_gdp
        s.infrastructure_tfp_multiplier = float(
            np.clip((grid_ratio / max(0.25, gdp_ratio)) ** s.infra_congestion_elasticity_gamma, 0.80, 1.25)
        )

        # 4. Distributed Lag Pipelines (Education, R&D, Green Capex)
        effective_basic_ed = f.spend_basic_ed_bn * eta
        s.basic_ed_pipeline.append(effective_basic_ed)
        s.basic_ed_pipeline.pop(0)

        effective_higher_ed = f.spend_higher_ed_fp_bn * eta
        s.higher_ed_pipeline.append(effective_higher_ed)
        s.higher_ed_pipeline.pop(0)

        total_rd_input = f.spend_rd_subsidies_bn + f.corporate_rd_tax_credit_bn
        s.rd_pipeline.append(total_rd_input)
        matured_rd = s.rd_pipeline.pop(0)

        green_spend = 0.35 * f.spend_infrastructure_bn + 0.50 * f.spend_energy_subsidies_bn
        s.green_capex_pipeline.append(green_spend)
        matured_green = s.green_capex_pipeline.pop(0)

        # 5. Two-Stage Human Capital Pipeline (H_{basic,t} -> H_t, Exact Eq. in Sec 3.7.2.A)
        c1 = s.cohorts[CohortId.CHILDREN]
        c2 = s.cohorts[CohortId.YOUTH_PRECARIAT]
        c4 = s.cohorts[CohortId.HIGH_SKILL]

        h_basic_lag1 = s.foundational_human_capital_basic
        lambda_basic = 1.0 / 96.0
        basic_ed_per_child_0 = (0.95 * f.baseline_spend_basic_ed_bn) / max(1e-6, c1.baseline_population_millions)
        basic_ed_per_child_t = (eta * f.spend_basic_ed_bn) / max(1e-6, c1.population_millions)
        basic_ed_ratio = max(0.10, basic_ed_per_child_t / max(1e-6, basic_ed_per_child_0))
        s.foundational_human_capital_basic = float(
            np.clip(
                (1.0 - lambda_basic) * h_basic_lag1 + lambda_basic * (basic_ed_ratio ** 0.40),
                0.70,
                1.60,
            )
        )

        lambda_fp = 1.0 / 30.0
        fp_per_youth_0 = (0.95 * f.baseline_spend_higher_ed_fp_bn) / max(1e-6, c2.baseline_population_millions)
        fp_per_youth_t = (eta * f.spend_higher_ed_fp_bn) / max(1e-6, c2.population_millions)
        fp_ratio = max(0.10, fp_per_youth_t / max(1e-6, fp_per_youth_0))
        h_target = (h_basic_lag1 ** 0.55) * (fp_ratio ** 0.45)

        # Brain drain penalty \xi_{drain} * (M_t^{out} / (N_{2,t} + N_{4,t})) relative to baseline equilibrium flow
        net_brain_drain_excess_m = max(0.0, (s.brain_drain_monthly_thousands - s.base.brain_drain_thousands)) / 1000.0
        xi_drain = 0.35
        drain_penalty = xi_drain * (net_brain_drain_excess_m / max(1.0, c2.population_millions + c4.population_millions))

        h_prev = s.active_human_capital_h
        s.active_human_capital_h = float(
            np.clip(
                (1.0 - lambda_fp) * h_prev + lambda_fp * h_target - drain_penalty,
                0.75,
                1.75,
            )
        )
        s.national_human_capital_index = float(100.0 * s.active_human_capital_h)

        # Endogenous Education Upskilling Split (\psi_{high,t}, Exact Eq. in Sec 3.7.2.A)
        s.upskilling_share_high_skill = float(
            np.clip(0.24 * (s.active_human_capital_h ** 1.2), 0.15, 0.48)
        )

        # Scale sectoral human capital H_{j,t} proportionally with active workforce human capital H_t
        h_ratio_step = s.active_human_capital_h / max(1e-6, h_prev)
        for sec in s.sectors.values():
            sec.human_capital_h = float(np.clip(sec.human_capital_h * h_ratio_step, 0.70, 1.95))

        # 6. Upgrade Total Factor Productivity A_{j,t} & Congestion-Adjusted Effective TFP A_{j,t}^{eff} (Sec 3.7.4.A)
        rd_impulse = 0.0010 * ((matured_rd - s.base.research_bn) / s.base.research_bn)
        infra_impulse = 0.0003 * ((f.spend_infrastructure_bn - s.base.infrastructure_bn) / s.base.infrastructure_bn)
        for j, sec in s.sectors.items():
            sec.tfp_a_lag1 = sec.tfp_a
            sec.effective_tfp_a_lag1 = sec.effective_tfp_a
            base_drift = 0.0008  # ~1.0% annual baseline TFP drift
            extra_tfp = (
                clamped_offsets[TargetVariable.SECTOR_4_TFP_GROWTH]
                if j == SectorId.TECH_PHARMA_SERVICES
                else 0.0
            )
            sec.tfp_a = float(
                sec.tfp_a * (1.0 + base_drift + rd_impulse + infra_impulse + extra_tfp)
            )
            # Exact Eq. 3.7.4.A: A_{j,t}^{eff} = A_{j,t} * ((K_{t-1}^{grid_rail}/K_0) / (Y_{t-1}^{real}/Y_0))^{\gamma_{pub}}
            sec.effective_tfp_a = float(sec.tfp_a * s.infrastructure_tfp_multiplier)

            # Log change \Delta \ln A_{j,t}^{eff} for Phillips Curve & Wage Curve
            raw_dln_a = 12.0 * math.log(max(1e-9, sec.effective_tfp_a / max(1e-9, sec.effective_tfp_a_lag1)))
            sec.delta_ln_a = float(0.80 * sec.delta_ln_a + 0.20 * raw_dln_a)

        # 7. Green Renewable Share \theta_{renew,t} \in [0.42, 0.92] & Time-Varying Leontief Matrix \mathbf{A}_{IO,t}
        green_delta = 0.0008 * ((matured_green - s.base.green_capex_bn) / s.base.green_capex_bn)
        s.green_energy_share = float(np.clip(s.green_energy_share + green_delta, 0.25, 0.92))
        self._update_time_varying_leontief_matrix(is_init=False)

    def _step_labor_market_and_shadow_economy(
        self, clamped_offsets: Dict[TargetVariable, float]
    ) -> None:
        r"""
        Sections 3.4 & 3.7.3:
        - Endogenous Skill-Biased Labor Shares (\beta_{j,t}^{high}, \beta_{j,t}^{low_mid}):
          \beta_{j,t}^{high} = clip(\beta_{j,0}^{high} + \xi_{tech,j} \ln(A_{j,t}/A_{j,0}), 0.05, \beta_j - 0.05)
        - ERTE Furlough Buffer (\mathbb{I}_{ERTE,t}) & Target Labor Demand (L_{j,t}^{target}):
          When L_{j,t}^{target} < L_{j,t-1}, if ERTE active, 65% of excess permanent layoffs enter L_{j,t}^{ERTE}.
          Layoffs occur first in Temporales (\eta_{fire}^{temp} = 0.22/m) and slower in Indefinidos (\eta_{fire}^{indef} = 0.035 / (1 + \Phi_{fire}/20)).
        - Two-Pool Unemployment Hysteresis (U_t^{ST}, U_t^{LT}), Beveridge Matching & Endogenous NAIRU (u_t^*):
          \zeta_{retrain,t} = clip(0.35 + 0.20 \ln(G_{fp_uni,t}^{real} / G_{fp_uni,0}^{real}), 0.20, 0.70)
          U_{t-1}^{eff} = U_{t-1}^{ST} + \zeta_{retrain,t} U_{t-1}^{LT}
          M_{match,t} = min(0.65 * U_{t-1}, \mu_{match} (U_{t-1}^{eff})^{0.5} V_t^{0.5})
          u_t^* = u_0^* + 0.45 * (U_t^{LT}/LF_t^{total} - U_0^{LT}/LF_0^{total})
        - Endogenous Wage Curve:
          \Delta \ln W_{j,t} = (1/12) * (\omega_E E_t[\pi_{t+12}] + (1 - \omega_E)\pi_{t-1} + \Delta \ln A_{j,t}^{eff} - \phi_u (u_t - u_t^*))
        """
        s = self.state
        f = s.fiscal
        month_of_year = f.calendar_month
        is_summer_season = 5 <= month_of_year <= 8

        # Labor Tax Wedge \tau_L = \tau_{IRPF} + \tau_{SS}
        avg_irpf = s.cohorts[CohortId.PRIME_WORKING].irpf_effective_rate
        s.labor_tax_wedge = float(avg_irpf + f.payroll_tax_rate_ss)
        b = s.base
        smi_pressure = (f.minimum_wage_smi_k - b.minimum_wage_k) / b.minimum_wage_k
        firing_pressure = ((f.firing_cost_indef_months - b.firing_cost) / b.firing_cost) * (1.15 - f.state_capacity_xi)

        # 1. Skill-Biased Labor Shares & Sectoral Target Labor Demand / Vacancies / Layoffs
        # Hiring subsidies and minimum-wage rises move the *level* of employment.
        # Each is measured against a slow reference, so its effect builds up over
        # about two years and then stops instead of compounding forever.
        youth_programme_impulse = float(np.clip(
            0.0022 * math.log(max(0.05, f.spend_youth_hiring_bn) / max(0.05, f.youth_hiring_reference_bn)),
            -0.004, 0.004,
        ))
        real_smi = f.minimum_wage_smi_k / max(0.5, s.gdp_price_deflator)
        smi_shock = 0.055 * float(np.clip(real_smi / max(0.3, f.minimum_wage_reference_k) - 1.0, -0.25, 0.50))
        f.youth_hiring_reference_bn += (f.spend_youth_hiring_bn - f.youth_hiring_reference_bn) / 24.0
        f.minimum_wage_reference_k += (real_smi - f.minimum_wage_reference_k) / 24.0

        total_vacancies = 0.0
        total_layoffs = 0.0
        eta_fire_temp = 0.22
        eta_fire_indef = 0.035 / max(0.25, 1.0 + (f.firing_cost_indef_months - b.firing_cost) / b.firing_cost)
        erte_active = bool(f.erte_decree_active or f.erte_Controls_active)

        for j, sec in s.sectors.items():
            # Endogenous Skill-Biased Labor Shares (Sec 3.7.3.A)
            tfp_rel = max(0.5, sec.tfp_a / max(1e-6, sec.baseline_tfp_a))
            sec.beta_high_t = float(
                np.clip(sec.beta_high_0 + sec.xi_tech * math.log(tfp_rel), 0.05, sec.beta_l - 0.05)
            )
            sec.beta_low_mid_t = float(sec.beta_l - sec.beta_high_t)

            if j == SectorId.PUBLIC_SECTOR:
                pub_spend_total = (
                    f.spend_healthcare_bn
                    + f.spend_basic_ed_bn
                    + f.spend_higher_ed_fp_bn
                    + f.spend_public_admin_bn
                )
                pub_ratio = pub_spend_total / b.public_payroll_bn
                sec.target_labor_demand = float(
                    b.public_permanent * (pub_ratio ** 0.35) + b.public_temporary * (pub_ratio ** 0.50)
                )
                # Public hiring is an exogenous appropriations decision, not a
                # Beveridge match. The stock change is applied once below and its
                # hire/layoff flows are recorded for labor-market accounting.
                sec.vacancies = 0.0
                sec.monthly_hires = float(max(0.0, sec.target_labor_demand - sec.formal_labor))
                sec.monthly_layoffs = float(max(0.0, sec.formal_labor - sec.target_labor_demand))
                total_layoffs += sec.monthly_layoffs
                continue

            youth_sub_boost = (
                youth_programme_impulse
                if j in (SectorId.TOURISM_HOSPITALITY, SectorId.TECH_PHARMA_SERVICES)
                else 0.0
            )
            smi_drag = smi_shock * (0.16 if j in LOW_MARGIN_SECTORS else 0.03)
            seasonal_tour = (
                0.012 if (j == SectorId.TOURISM_HOSPITALITY and is_summer_season)
                else (-0.006 if j == SectorId.TOURISM_HOSPITALITY else 0.0)
            )
            real_ulc = sec.avg_wage_w / max(1e-6, sec.effective_tfp_a * sec.price_level_p)
            ulc_drag = max(0.0, real_ulc / max(1e-6, sec.baseline_unit_labor_cost_real) - 1.05)
            # Labor demand responds gradually to the output gap. Using a level
            # target (rather than compounding a large gap coefficient every
            # month) avoids an artificial race to full employment.
            desired_formal = sec.formal_labor * (
                1.0 + 0.055 * sec.output_gap + youth_sub_boost - 0.04 * ulc_drag - smi_drag
            )
            sec.target_labor_demand = float(np.clip(desired_formal, 0.20 * b.people, 8.50 * b.people))

            # Automatic recall from ERTE pool when target labor demand recovers (Sec 3.7.3.B)
            erte_unwind_layoffs = 0.0
            if sec.labor_erte > 0.0:
                if sec.target_labor_demand > sec.formal_labor:
                    recall = min(sec.labor_erte, 0.55 * (sec.target_labor_demand - sec.formal_labor))
                    sec.labor_indefinidos += recall
                    sec.labor_erte -= recall
                elif not erte_active:
                    # Gradual unwinding of ERTE when decree expires. 80% return
                    # to permanent contracts and 20% become unemployed.
                    unwind = 0.25 * sec.labor_erte
                    sec.labor_erte -= unwind
                    sec.labor_indefinidos += 0.80 * unwind
                    erte_unwind_layoffs = 0.20 * unwind

            # Vacancies vs Layoffs & ERTE Furlough Buffer (Sec 3.7.3.B).
            # These are actual contract-stock flows: they are applied exactly
            # once here. Hires are filled later by the Beveridge matches.
            baseline_churn = MONTHLY_CONTRACT_CHURN * sec.formal_labor
            if sec.target_labor_demand >= sec.formal_labor:
                # Replacement churn is separated first, then net expansion is
                # posted as vacancies for the matching function.
                churn_separations = min(sec.labor_temporales * 0.5, baseline_churn)
                sec.labor_temporales = float(max(0.0, sec.labor_temporales - churn_separations))
                sec.monthly_layoffs = float(churn_separations + erte_unwind_layoffs)
                # The gap is measured after churn, so it already contains the
                # replacement posts; adding churn again would double count it.
                sec.vacancies = float(sec.target_labor_demand - sec.formal_labor)
            else:
                excess_labor = max(0.0, sec.formal_labor - sec.target_labor_demand)
                churn_separations = min(sec.labor_temporales * 0.5, baseline_churn)
                sec.labor_temporales = float(max(0.0, sec.labor_temporales - churn_separations))
                raw_temp_layoffs = min(
                    sec.labor_temporales * 0.5, eta_fire_temp * excess_labor
                )
                raw_indef_layoffs = min(sec.labor_indefinidos * 0.2, eta_fire_indef * excess_labor)
                sec.labor_temporales = float(max(0.0, sec.labor_temporales - raw_temp_layoffs))
                if erte_active:
                    # 65% of excess permanent workers transferred into L_{j,t}^{ERTE}
                    erte_inflow = min(sec.labor_indefinidos, 0.65 * raw_indef_layoffs)
                    sec.labor_erte = float(sec.labor_erte + erte_inflow)
                    sec.labor_indefinidos = float(max(0.0, sec.labor_indefinidos - erte_inflow))
                    actual_indef_layoffs = min(sec.labor_indefinidos, 0.35 * raw_indef_layoffs)
                else:
                    actual_indef_layoffs = min(sec.labor_indefinidos, raw_indef_layoffs)
                sec.labor_indefinidos = float(max(0.0, sec.labor_indefinidos - actual_indef_layoffs))

                sec.monthly_layoffs = float(
                    churn_separations
                    + raw_temp_layoffs
                    + actual_indef_layoffs
                    + erte_unwind_layoffs
                )
                sec.vacancies = float(churn_separations)

            total_vacancies += sec.vacancies
            total_layoffs += sec.monthly_layoffs

        # 2. Short-Term vs. Long-Term Unemployment Hysteresis & Beveridge Matching (Exact Eq. in Sec 3.7.3.C)
        fp_spend_ratio = max(0.15, f.spend_higher_ed_fp_bn / max(1e-6, f.baseline_spend_higher_ed_fp_bn))
        s.retraining_efficiency_zeta = float(
            np.clip(0.35 + 0.20 * math.log(fp_spend_ratio), 0.20, 0.70)
        )

        u_st_prev = max(0.05 * b.people, s.short_term_unemployed_millions)
        u_lt_prev = max(0.05 * b.people, s.long_term_unemployed_millions)
        u_total_prev = u_st_prev + u_lt_prev
        u_eff_prev = float(max(0.05, u_st_prev + s.retraining_efficiency_zeta * u_lt_prev))
        s.effective_search_pool_millions = u_eff_prev
        s.total_vacancies_millions = float(max(0.02 * b.people, total_vacancies))
        s.labor_market_tightness = float(s.total_vacancies_millions / max(0.1, u_total_prev))

        # Beveridge Matching Function: M_{match,t} = min(0.65 * U_{t-1}, \mu_{match} (U_{t-1}^{eff})^{0.5} V_t^{0.5})
        raw_matches = s.beveridge_matching_mu * (u_eff_prev ** 0.5) * (s.total_vacancies_millions ** 0.5)
        m_match = float(min(0.65 * u_total_prev, raw_matches))
        s.beveridge_matches_millions = m_match

        hires_st = float(m_match * (u_st_prev / u_eff_prev))
        hires_lt = float(m_match * ((s.retraining_efficiency_zeta * u_lt_prev) / u_eff_prev))
        s.hires_from_st_millions = hires_st
        s.hires_from_lt_millions = hires_lt

        # Laws of motion for U_t^{ST}, U_t^{LT} and Endogenous NAIRU u_t^* (Sec 3.7.3.C)
        st_to_lt_aging = (1.0 / 12.0) * max(0.0, u_st_prev - hires_st)
        u_st_new = max(0.0, u_st_prev + total_layoffs - hires_st - st_to_lt_aging)
        u_lt_new = max(0.0, u_lt_prev + st_to_lt_aging - hires_lt)

        # 3. Allocate Hires, Layoffs, Contract Rotation & Shadow Economy across Sectors, and Update Wages
        total_employed = 0.0
        total_shadow = 0.0
        total_formal = 0.0
        total_erte = 0.0

        # Endogenous NAIRU u_t^* (Eq. 3.7.3.C)
        s.nairu_unemployment_rate = float(
            np.clip(
                s.baseline_nairu
                + 0.45 * ((u_lt_new / max(1.0, s.active_labor_force_millions)) - s.baseline_long_term_unemp_share),
                s.base.nairu_floor,
                s.base.nairu_ceiling,
            )
        )

        omega_e = 0.65
        phi_u = 0.18
        wage_mod = clamped_offsets[TargetVariable.WAGE_MODERATION_PACT]

        match_scale = min(1.0, s.total_vacancies_millions / max(1e-6, m_match))
        for j, sec in s.sectors.items():
            sec.avg_wage_w_lag1 = sec.avg_wage_w

            if j == SectorId.PUBLIC_SECTOR:
                pub_spend_total = (
                    f.spend_healthcare_bn
                    + f.spend_basic_ed_bn
                    + f.spend_higher_ed_fp_bn
                    + f.spend_public_admin_bn
                )
                pub_ratio = pub_spend_total / b.public_payroll_bn
                sec.labor_indefinidos = float(np.clip(
                    b.public_permanent * (pub_ratio ** 0.35), 2.2 * b.people, 3.8 * b.people
                ))
                sec.labor_temporales = float(np.clip(
                    b.public_temporary * (pub_ratio ** 0.50), 0.3 * b.people, 1.3 * b.people
                ))
                monthly_exp_pi = s.expectations.expected_inflation_12m / 12.0
                # Civil-service pay settlements track most of expected inflation.
                public_settlement = 1.0 + 0.020 / 12.0 + 0.70 * (monthly_exp_pi - 0.020 / 12.0)
                sec.monthly_wage_indef *= public_settlement
                sec.monthly_wage_temp *= public_settlement
                sec.avg_wage_w = self._compute_sector_composite_wage(sec)
                raw_dln_w = 12.0 * math.log(max(1e-9, sec.avg_wage_w / max(1e-9, sec.avg_wage_w_lag1)))
                sec.delta_ln_w = float(0.75 * sec.delta_ln_w + 0.25 * raw_dln_w)
                total_employed += sec.formal_labor
                total_formal += sec.formal_labor
                continue

            sec_hires = min(
                sec.vacancies,
                m_match * match_scale * (sec.vacancies / max(1e-6, s.total_vacancies_millions)),
            )
            sec.monthly_hires = float(sec_hires)
            formal_prev = max(1e-6, sec.formal_labor)
            # Churn separates temporary contracts, so replacement hiring is mostly
            # temporary too. Net growth follows the sector's existing mix. Strict
            # dismissal rules and the reform bridge tilt both margins.
            temp_sub = 0.08 * firing_pressure + clamped_offsets[TargetVariable.TEMP_CONTRACT_SUBSTITUTION]
            replacement_share = min(1.0, MONTHLY_CONTRACT_CHURN * formal_prev / max(1e-6, sec_hires))
            existing_share = sec.labor_temporales / formal_prev
            hire_temp_share = float(np.clip(
                replacement_share + (1.0 - replacement_share) * existing_share + 1.5 * temp_sub,
                0.05, 1.0,
            ))
            sec.labor_temporales = float(sec.labor_temporales + hire_temp_share * sec_hires)
            sec.labor_indefinidos = float(sec.labor_indefinidos + (1.0 - hire_temp_share) * sec_hires)

            low_margin_mult = 1.45 if j in LOW_MARGIN_SECTORS else 0.55

            marginal_prod_proxy = sec.potential_output / max(1e-6, sec.total_labor)
            smi_vs_prod = max(0.0, (f.minimum_wage_smi_k / max(0.5, marginal_prod_proxy * 0.25)) - 1.0)
            shadow_pressure = (
                0.18 * (s.labor_tax_wedge - b.labor_tax_wedge)
                + 0.12 * max(0.0, smi_pressure)
                + 0.08 * smi_vs_prod
                - 0.22 * (f.state_capacity_xi - b.state_capacity)
                + clamped_offsets[TargetVariable.SHADOW_ECONOMY_PRESSURE]
            ) * low_margin_mult

            # Demand and contract substitution affect the shadow pool, while
            # formal contract stocks are governed only by the flows above.
            shadow_growth = 0.08 * shadow_pressure - 0.03 * sec.output_gap
            sec.labor_shadow = float(
                np.clip(sec.labor_shadow * (1.0 + shadow_growth), 0.005 * b.people, 2.5 * b.people)
            )

            # Endogenous Wage Curve (Exact Eq. in Sec 3.7.3.C):
            # \Delta \ln W_{j,t} = (1/12) * (\omega_E E_t[\pi_{t+12}] + (1 - \omega_E)\pi_{t-1} + \Delta \ln A_{j,t}^{eff} - \phi_u (u_t - u_t^*))
            annual_wage_curve = (
                omega_e * s.expectations.expected_inflation_12m
                + (1.0 - omega_e) * s.headline_cpi_lag1
                + sec.delta_ln_a
                - phi_u * (s.unemployment_rate - s.nairu_unemployment_rate)
                - wage_mod
            )
            monthly_wage_curve = annual_wage_curve / 12.0

            # Skill-biased premium boosts High-Skill / Indefinido wages when \beta_{j,t}^{high} expands
            skill_bias_push = 0.002 * (sec.beta_high_t - sec.beta_high_0)
            wage_drift_indef = max(
                0.0,  # Sticky downward on Indefinidos
                monthly_wage_curve + skill_bias_push + 0.0003 * max(0.0, sec.output_gap),
            )
            wage_drift_temp = (
                monthly_wage_curve
                + 0.0005 * sec.output_gap
                + 0.80 * max(0.0, smi_pressure) / 12.0
            )

            sec.monthly_wage_indef = float(
                max(f.minimum_wage_smi_k * 1.15, sec.monthly_wage_indef * (1.0 + wage_drift_indef))
            )
            sec.monthly_wage_temp = float(
                max(f.minimum_wage_smi_k, sec.monthly_wage_temp * (1.0 + wage_drift_temp))
            )
            sec.monthly_wage_shadow = float(
                max(0.75 * b.money_per_person, sec.monthly_wage_shadow * (1.0 + 0.85 * monthly_wage_curve))
            )

            sec.avg_wage_w = self._compute_sector_composite_wage(sec)
            raw_dln_w = 12.0 * math.log(max(1e-9, sec.avg_wage_w / max(1e-9, sec.avg_wage_w_lag1)))
            sec.delta_ln_w = float(0.75 * sec.delta_ln_w + 0.25 * raw_dln_w)

            total_employed += sec.total_labor
            total_formal += sec.formal_labor
            total_shadow += sec.labor_shadow
            total_erte += sec.labor_erte

        s.formal_employment_millions = float(total_formal)
        s.total_erte_furloughed_millions = float(total_erte)
        s.total_employed_millions = float(total_formal + total_shadow + total_erte)

        # Exact labor-force closure: U_t = LF_t - L_t^{formal} - L_t^{shadow} - L_t^{ERTE}.
        # The ST/LT laws provide the split; any closure residual is assigned to
        # short-term unemployment (new entrants) rather than rescaled arbitrarily.
        labor_force = float(max(0.0, s.active_labor_force_millions))
        u_total = float(max(0.0, labor_force - s.total_employed_millions))
        st_level = float(max(0.0, u_st_new))
        lt_level = float(max(0.0, u_lt_new))
        closure = u_total - (st_level + lt_level)
        if closure >= 0.0:
            st_level += closure
        else:
            reduction = -closure
            st_reduction = min(st_level, reduction)
            st_level -= st_reduction
            reduction -= st_reduction
            lt_level = max(0.0, lt_level - reduction)

        s.short_term_unemployed_millions = float(st_level)
        s.long_term_unemployed_millions = float(lt_level)
        s.unemployed_millions = float(st_level + lt_level)
        s.unemployment_rate = float(s.unemployed_millions / max(0.1, labor_force))
        s.long_term_unemployment_share = float(
            s.long_term_unemployed_millions / max(1e-6, s.unemployed_millions)
        )
        s.accounting_diagnostics["labor_market_residual_millions"] = float(
            labor_force
            - s.total_employed_millions
            - s.unemployed_millions
        )

        # Update NAIRU u_t^* with reconciled U_t^{LT}
        s.nairu_unemployment_rate = float(
            np.clip(
                s.baseline_nairu
                + 0.45 * ((s.long_term_unemployed_millions / max(1.0, s.active_labor_force_millions)) - s.baseline_long_term_unemp_share),
                s.base.nairu_floor,
                s.base.nairu_ceiling,
            )
        )

        s.youth_unemployment_rate = float(
            np.clip(self._youth_unemployment_ratio() * s.unemployment_rate + 0.018, 0.08, 0.60)
        )
        s.shadow_economy_share_gdp = float(
            np.clip(total_shadow / max(1.0, s.total_employed_millions), 0.05, 0.35)
        )
        s.youth_temp_contract_rate = float(
            np.mean([sec.temp_share_formal for j, sec in s.sectors.items() if j != SectorId.PUBLIC_SECTOR])
        )

    def _step_sectoral_production_and_demand(
        self, clamped_offsets: Dict[TargetVariable, float]
    ) -> None:
        r"""
        Sections 3.3, 3.7.1, 3.7.4.B & 3.7.5.C:
        - Endogenous Corporate Credit Spreads with Banking CAR & NPL Nexus (Sec 3.7.5.C):
          \chi_t = 0.65 + 0.85 * (Spread_t / Spread_{max})^2 + 2.50 * max(0, 0.105 - CAR_t)
          r_{j,t}^{corp} = i_t^{ECB} + \chi_t * Spread_t + premium_{j,0} + 1.80 * (NPL_Ratio_t - NPL_Ratio_0)
        - Capital Accumulation with SME Bankruptcy Scarring (Sec 3.7.4.B):
          K_{j,t} = (1 - \delta_j - \delta_{bankrupt,j,t}) K_{j,t-1} + I_{j,t}^{real}
        - Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}), Strike Disruptions (d_{strike,j,t})
          & Production vs. Sales (Exact Eq. in Sec 3.7.1.B)
        - Exact Decomposition of Nominal Value Added (Partition of Unity, Sec 3.7.1.D)
        - Corporate Debt Law of Motion & SME Bankruptcy Rate \delta_{bankrupt,j,t} (Sec 3.7.4.B)
        """
        s = self.state
        f = s.fiscal
        exo = s.exogenous
        month_of_year = f.calendar_month
        is_summer_season = 5 <= month_of_year <= 8

        # 1. Energy Price Index P_t^{energy} & Sectoral Energy Input E_{j,t} (incorporating Water-Mitigated Drought)
        s.energy_price_index_lag1 = s.energy_price_index
        oil_rel = (exo.oil_price - exo.oil_price_bar) / exo.oil_price_bar
        drought_hydro_penalty = exo.effective_drought_damage * 0.45
        subsidy_relief = 0.12 * ((f.spend_energy_subsidies_bn - s.base.energy_support_bn) / s.base.energy_support_bn)
        energy_cost_pressure = (
            (1.0 - 0.65 * s.green_energy_share) * oil_rel
            + drought_hydro_penalty
            - subsidy_relief
        )
        target_p_energy = 100.0 * (1.0 + 0.25 * energy_cost_pressure)
        s.energy_price_index = float(0.85 * s.energy_price_index + 0.15 * target_p_energy)
        raw_dln_pe = math.log(max(1e-9, s.energy_price_index / max(1e-9, s.energy_price_index_lag1)))
        s.delta_ln_p_energy = float(0.70 * s.delta_ln_p_energy + 0.30 * (3.0 * raw_dln_pe))
        effective_e = float(np.clip(1.0 - 0.25 * energy_cost_pressure, 0.70, 1.25))

        # 2. Banking Credit Spread Pass-Through \chi_t & Corporate Borrowing Cost r_{j,t}^{corp} (Exact Eq. 3.7.5.C)
        spread_decimal = f.sovereign_spread_bps / 10000.0
        spread_ratio = f.sovereign_spread_bps / max(1.0, f.spread_max_bps)
        f.spread_corp_passthrough_chi = float(
            0.65
            + 0.85 * (spread_ratio ** 2)
            + 2.50 * max(0.0, 0.105 - s.bank_car_ratio)
        )
        chi = f.spread_corp_passthrough_chi
        npl_spread_penalty = 1.80 * (s.bank_npl_ratio - s.baseline_npl_ratio)
        credit_freeze_mult = 0.55 if f.consecutive_months_above_550bps >= 3 else 1.0

        for j, sec in s.sectors.items():
            sec.capital_k_lag1 = sec.capital_k
            # Exact Eq. 3.7.5.C: r_{j,t}^{corp} = i_t^{ECB} + \chi_t * Spread_t + premium_{j,0} + 1.80 * (NPL_Ratio_t - NPL_Ratio_0)
            sec.corporate_borrowing_rate = float(
                max(0.01, exo.ecb_rate + chi * spread_decimal + sec.risk_premium + npl_spread_penalty)
            )
            baseline_r_corp = 0.025 + 0.655 * (s.base.spread_bps / 10000.0) + sec.risk_premium
            rate_drag = sec.corporate_borrowing_rate - baseline_r_corp
            tax_drag = f.corporate_tax_rate - s.base.corporate_tax
            conf_boost = 0.005 * (
                (s.expectations.business_confidence_index - 54.0)
                + clamped_offsets[TargetVariable.PRIVATE_CAPEX_CONFIDENCE]
            )

            # Tobin's q proxy q_{j,t} = MRPK_{j,t} / UCC_{j,t}
            sec.user_cost_of_capital = float(max(0.03, sec.corporate_borrowing_rate + 12.0 * sec.depreciation_delta - s.expectations.expected_inflation_12m))
            sec.mrpk_annual = float(sec.user_cost_of_capital * (1.0 + 0.8 * sec.output_gap - 0.5 * tax_drag))
            sec.tobins_q = float(np.clip(sec.mrpk_annual / max(1e-6, sec.user_cost_of_capital), 0.60, 1.50))

            replacement_inv = (
                (sec.depreciation_delta + (sec.bankruptcy_rate_monthly if j != SectorId.PUBLIC_SECTOR else 0.0))
                * sec.capital_k_lag1
            )
            # The accelerator is deliberately damped: capex responds to the
            # output gap but does not compound its own demand into a boom-bust
            # cycle. Replacement investment remains the dominant term.
            net_inv_rate = (
                0.0014
                + 0.010 * sec.output_gap
                - 0.12 * rate_drag
                - 0.05 * tax_drag
                + 0.10 * conf_boost
            )
            sec.investment_monthly = float(
                max(0.20 * replacement_inv, replacement_inv * (1.0 + 15.0 * net_inv_rate) * credit_freeze_mult)
            )
            # Exact Eq. 3.7.4.B: K_{j,t} = (1 - \delta_j - \delta_{bankrupt,j,t}) K_{j,t-1} + I_{j,t}^{real}
            bankrupt_drag = sec.bankruptcy_rate_monthly if j != SectorId.PUBLIC_SECTOR else 0.0
            sec.capital_k = float(
                max(10.0 * s.base.money, (1.0 - sec.depreciation_delta - bankrupt_drag) * sec.capital_k_lag1 + sec.investment_monthly)
            )

        # 3. Compute Sectoral Potential Output Y_{j,t}^{pot} & Potential Gross Output X_{j,t}^{pot}
        for j, sec in s.sectors.items():
            sec.energy_input_e = effective_e
            e_elast = 1.0 - sec.alpha_k - sec.beta_l
            # Agriculture drought penalty uses Water-Infrastructure-Mitigated \Omega_t^{eff_damage} (Sec 3.7.4.A)
            clim_mult = (1.0 - exo.effective_drought_damage) if j == SectorId.AGRICULTURE_FOOD else 1.0
            sec.potential_output = float(
                clim_mult
                * sec.effective_tfp_a
                * (sec.capital_k ** sec.alpha_k)
                * ((sec.human_capital_h * sec.total_effective_labor) ** sec.beta_l)
                * (sec.energy_input_e ** e_elast)
            )
            sec.potential_gross_output_x = float(sec.potential_output / max(0.1, sec.value_added_share_v))
            strike_d = float(np.clip(sec.strike_disruption, 0.0, 0.35))
            sec.effective_potential_gross_x = float((1.0 - strike_d) * sec.potential_gross_output_x)

        # 4. Compute Final Demand Vector F_j = \sum_c \omega_{c,j} C_{c,t}^{real} + I_{j,t}^{real} + G_{j,t}^{real} + NX_{j,t}^{real}
        cons_by_sector = {j: 0.0 for j in range(1, 8)}
        for coh in s.cohorts.values():
            for j_idx, weight in coh.basket_weights.items():
                seller = s.sectors[SectorId(j_idx)]
                p_j = max(0.5, seller.price_level_p * (1.0 + seller.consumer_tax_wedge))
                cons_by_sector[j_idx] += (weight * coh.consumption) / p_j

        sec3 = s.sectors[SectorId.HEAVY_INDUSTRY_AUTO]
        ulc_sec3 = (sec3.avg_wage_w / max(1e-6, sec3.effective_tfp_a)) / (
            2.53 * s.base.money_per_person / max(1e-6, self.baseline_tfp_sec3)
        )
        ez_price_rel = 1.0 + (exo.ez_inflation_annual - s.headline_cpi_annual)
        reulc_sec3 = ulc_sec3 / max(0.5, ez_price_rel)
        reer_gap = max(0.0, s.aggregate_reer - 1.0)

        # Multi-sector trade block. Net exports are the difference between the
        # explicit export and import levels; no sector is omitted. World markets
        # grow, and imports follow what the country buys.
        world_trend = (1.0 + WORLD_DEMAND_TREND_ANNUAL) ** (s.month_tick / 12.0)
        # Imports absorb much of any extra spending, which keeps fiscal and tax
        # multipliers near or below one in a small open economy.
        gov_by_sector = self._government_demand_by_sector()
        investment_by_origin = self._investment_demand_by_origin()
        domestic_demand = (
            sum(cons_by_sector.values()) + sum(gov_by_sector.values()) + float(investment_by_origin.sum())
        )
        domestic_ratio = float(np.clip(
            (domestic_demand / max(1.0, self.baseline_domestic_demand)) ** IMPORT_DEMAND_ELASTICITY,
            0.4, 2.2,
        ))
        for j, sec in s.sectors.items():
            if sec.baseline_exports_real <= 0.0 and sec.baseline_imports_real <= 0.0:
                sec.exports_real_monthly = 0.0
                sec.imports_real_monthly = 0.0
                sec.net_exports_monthly = 0.0
                continue
            if j == SectorId.ENERGY_UTILITIES:
                exports = 0.0
                imports = (
                    s.sectors[SectorId.ENERGY_UTILITIES].baseline_imports_real
                    * (1.0 - 0.55 * s.green_energy_share)
                    * max(0.4, exo.oil_price / exo.oil_price_bar)
                )
            elif j == SectorId.HEAVY_INDUSTRY_AUTO:
                exports = (
                    9.5 * s.base.money
                    * max(0.35, 1.0 + 1.6 * exo.ez_output_gap - 0.35 * (reulc_sec3 - 1.0))
                    + clamped_offsets[TargetVariable.SECTOR_3_EXPORT_COMPETITIVENESS]
                )
                imports = 7.0 * s.base.money * max(0.35, 1.0 + 0.8 * exo.ez_output_gap + 0.20 * reer_gap)
            elif j == SectorId.TOURISM_HOSPITALITY:
                seasonal_export = 0.08 if is_summer_season else -0.05
                exports = 6.8 * s.base.money * max(
                    0.35,
                    1.0 + 1.6 * exo.ez_output_gap + seasonal_export - 0.20 * reer_gap,
                )
                imports = 2.6 * s.base.money * max(0.35, 1.0 + 0.8 * exo.ez_output_gap + 0.15 * reer_gap)
            elif j == SectorId.AGRICULTURE_FOOD:
                exports = 3.4 * s.base.money * max(0.35, 1.0 + 1.2 * exo.ez_output_gap - 0.25 * reer_gap)
                imports = 2.2 * s.base.money * max(0.35, 1.0 + 0.8 * exo.ez_output_gap + 0.20 * reer_gap)
            elif j == SectorId.TECH_PHARMA_SERVICES:
                exports = 4.8 * s.base.money * max(0.35, 1.0 + 1.3 * exo.ez_output_gap - 0.20 * reer_gap)
                imports = 3.6 * s.base.money * max(0.35, 1.0 + 0.7 * exo.ez_output_gap + 0.15 * reer_gap)
            else:
                exports = 0.0
                imports = 0.0
            exports *= world_trend
            imports *= domestic_ratio
            sec.exports_real_monthly = float(exports)
            sec.imports_real_monthly = float(imports)
            sec.net_exports_monthly = float(exports - imports)

        final_demand = np.zeros(7, dtype=np.float64)
        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]
            sec.consumption_demand_monthly = float(cons_by_sector[idx])
            sec.gov_purchases_monthly = float(gov_by_sector[idx])
            final_demand[idx - 1] = (
                cons_by_sector[idx]
                + investment_by_origin[idx - 1]
                + gov_by_sector[idx]
                + sec.net_exports_monthly
            )
        s.final_demand_real = [float(value) for value in final_demand]

        # Direct Leontief clearing: orders are exactly (I - A_IO,t)^-1 F.
        # Production smoothing below changes output, not recorded demand.
        leontief_demand = self.current_leontief_inv @ final_demand

        # 5. Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}) & Production vs. Sales (Exact Eq. in Sec 3.7.1.B)
        prev_gdp = s.monthly_gdp_bn
        total_actual = 0.0
        total_nom = 0.0
        actual_vec = np.zeros(7, dtype=np.float64)
        gross_output_vec = np.zeros(7, dtype=np.float64)

        for idx in range(1, 8):
            sec = s.sectors[SectorId(idx)]

            # Real gross demand X_{j,t}^{demand} = (I - A_IO,t)^-1 F_t
            x_demand = float(max(1e-6, leontief_demand[idx - 1]))
            sec.gross_output_demand_x = x_demand

            inv_prev = sec.inventory_stock_real
            inv_star_prev = sec.inventory_target_star
            bkl_prev = sec.order_backlog_real
            exp_demand_prev = sec.expected_gross_demand_x if sec.expected_gross_demand_x > 0.0 else x_demand

            if sec.inventory_months_target_nu > 0.0:
                # Goods-producing / inventory-buffering sectors:
                # X_{j,t}^{planned} = E_{t-1}[X_{j,t}^{demand}] + (1/3)(INV_{j,t-1}^* - INV_{j,t-1}) + (1/2) BKL_{j,t-1}
                x_planned = exp_demand_prev + (1.0 / 3.0) * (inv_star_prev - inv_prev) + 0.5 * bkl_prev
                sec.planned_gross_output_x = float(x_planned)

                # X_{j,t}^{real} = X_{j,t}^{pot_eff} * (1 + 0.15 * tanh((X_{j,t}^{planned} - X_{j,t}^{pot_eff}) / (0.15 * X_{j,t}^{pot_eff})))
                x_pot_eff = max(1e-6, sec.effective_potential_gross_x)
                x_real = x_pot_eff * (1.0 + 0.15 * math.tanh((x_planned - x_pot_eff) / (0.15 * x_pot_eff)))
                sec.actual_gross_output_x = float(x_real)

                # X_{j,t}^{sales} = min(X_{j,t}^{demand} + BKL_{j,t-1}, X_{j,t}^{real} + INV_{j,t-1})
                x_sales = min(x_demand + bkl_prev, x_real + inv_prev)
                sec.real_sales_x = float(x_sales)

                # INV_{j,t} = INV_{j,t-1} + X_{j,t}^{real} - X_{j,t}^{sales}
                sec.inventory_stock_real = float(max(0.0, inv_prev + x_real - x_sales))
                sec.inventory_change_real = float(sec.inventory_stock_real - inv_prev)

                # BKL_{j,t} = max(0, X_{j,t}^{demand} + BKL_{j,t-1} - X_{j,t}^{sales})
                sec.order_backlog_real = float(max(0.0, x_demand + bkl_prev - x_sales))

                # Update E_t[X_{j,t+1}^{demand}] and target inventory INV_{j,t}^* = \nu_{inv,j} * E_t[X_{j,t+1}^{demand}]
                sec.expected_gross_demand_x = float(0.70 * exp_demand_prev + 0.30 * x_demand)
                sec.inventory_target_star = float(sec.inventory_months_target_nu * sec.expected_gross_demand_x)

                # Inventory Scarcity Premium (Exact Eq. in Sec 3.7.1.A):
                # ScarcityPremium_{j,t} = \psi_{inv,j} * max(0, \ln(INV_{j,t}^* / max(0.10 * INV_{j,t}^*, INV_{j,t-1})))^2
                inv_denom = max(0.10 * sec.inventory_target_star, inv_prev, 1e-6)
                scarcity_log = max(0.0, math.log(max(1e-6, sec.inventory_target_star) / inv_denom))
                sec.inventory_scarcity_premium = float(sec.scarcity_premium_psi_inv * (scarcity_log ** 2))
            else:
                # Non-storable services sectors (Sectors 4 & 7). Previous
                # backlog is part of this month's order book and is served
                # before newly arriving demand.
                x_pot_eff = max(1e-6, sec.effective_potential_gross_x)
                order_pressure = x_demand + bkl_prev
                x_real = x_pot_eff * (
                    1.0 + 0.15 * math.tanh((order_pressure - x_pot_eff) / (0.15 * x_pot_eff))
                )
                sec.planned_gross_output_x = float(order_pressure)
                sec.actual_gross_output_x = float(x_real)
                x_sales = min(order_pressure, x_real)
                sec.real_sales_x = float(x_sales)
                sec.inventory_stock_real = 0.0
                sec.inventory_change_real = 0.0
                sec.order_backlog_real = float(max(0.0, order_pressure - x_sales))
                sec.expected_gross_demand_x = float(x_demand)
                sec.inventory_target_star = 0.0
                sec.inventory_scarcity_premium = 0.0

            # Real & Nominal Monthly Value Added (Exact Eq. in Sec 3.7.1.C):
            # Y_{j,t}^{real} = v_{j,t} X_{j,t}^{real}, \quad Y_{j,t}^{nom} = P_{j,t} Y_{j,t}^{real}
            sec.actual_output = float(sec.value_added_share_v * sec.actual_gross_output_x)
            sec.output_gap = float((sec.actual_output - sec.potential_output) / max(1e-6, sec.potential_output))
            sec.nominal_output = float(sec.price_level_p * sec.actual_output)

            actual_vec[idx - 1] = sec.actual_output
            gross_output_vec[idx - 1] = sec.actual_gross_output_x
            total_actual += sec.actual_output
            total_nom += sec.nominal_output

        # Record intermediate input demand (\mathbf{A}_{IO,t} X_t)_j and inventory aggregates
        interm_vec = self.current_a_io @ gross_output_vec
        for idx in range(1, 8):
            s.sectors[SectorId(idx)].intermediate_demand_monthly = float(interm_vec[idx - 1])

        s.total_inventory_stock_real_bn = float(sum(sec.inventory_stock_real for sec in s.sectors.values()))
        s.total_order_backlog_real_bn = float(sum(sec.order_backlog_real for sec in s.sectors.values()))

        s.monthly_gdp_bn = float(total_actual)
        s.annualized_gdp_bn = float(12.0 * total_actual)
        s.monthly_nominal_gdp_bn = float(total_nom)
        s.nominal_gdp_bn = float(12.0 * total_nom)
        monthly_growth = (s.monthly_gdp_bn - prev_gdp) / max(1e-6, prev_gdp)
        s.real_gdp_growth_annual = float(
            0.85 * s.real_gdp_growth_annual + 0.15 * (12.0 * monthly_growth)
        )

        # 6. Record the IO/accounting diagnostic. Factor incomes are calculated
        # after the current price update so nominal value added and its
        # decomposition share the same price date.
        s.accounting_diagnostics["io_output_demand_gap_bn"] = float(
            np.max(np.abs(gross_output_vec - leontief_demand))
        )

    def _youth_unemployment_ratio(self) -> float:
        """Youth joblessness relative to the national rate. Hiring support, training and entry wages move it."""
        f, b = self.state.fiscal, self.state.base
        support = math.log(max(0.05, f.youth_hiring_reference_bn) / b.youth_hiring_bn)
        training = math.log(max(0.2, f.spend_higher_ed_fp_bn) / b.higher_ed_bn)
        entry_wage = f.minimum_wage_smi_k / max(0.5, self.state.gdp_price_deflator) / b.minimum_wage_k - 1.0
        return float(np.clip(b.youth_unemployment_ratio - 0.22 * support - 0.20 * training + 0.45 * entry_wage, 1.5, 2.8))

    def _update_nominal_income_and_corporate_finance(self, is_init: bool = False) -> None:
        r"""Current-price factor income partition and corporate/banking finance.

        This is called after the Phillips-curve price update. Private operating
        surplus is signed when losses occur; the public sector records an
        explicit non-market operating balance so every euro of nominal value
        added is accounted for.
        """
        s = self.state
        f = s.fiscal
        tau_ss_e = f.tau_ss_employer
        p_cap = (
            0.5 * s.sectors[SectorId.HEAVY_INDUSTRY_AUTO].price_level_p
            + 0.5 * s.sectors[SectorId.REAL_ESTATE_CONSTR].price_level_p
        )
        s.capital_goods_price_index = float(p_cap)
        mu_corp_amort = 0.008
        phi_retain = f.corporate_retained_earnings_share

        corp_pool = 0.0
        rent_pool = 0.0
        total_corp_debt = 0.0
        weighted_bankrupt_num = 0.0
        corp_external_financing = 0.0
        corp_repayments = 0.0
        public_operating_balance = 0.0
        residual = 0.0

        for j, sec in s.sectors.items():
            strike_d = float(np.clip(sec.strike_disruption, 0.0, 0.35))
            active_formal_wages = (
                sec.monthly_wage_indef * (1.0 - strike_d) * sec.labor_indefinidos
                + sec.monthly_wage_temp * (1.0 - strike_d) * sec.labor_temporales
            )
            erte_topup = 0.15 * sec.monthly_wage_indef * sec.labor_erte
            sec.erte_employer_topup_nom = float(erte_topup)
            sec.formal_labor_cost_nom = float(active_formal_wages * (1.0 + tau_ss_e) + erte_topup)
            sec.shadow_income_nom = float(sec.monthly_wage_shadow * sec.labor_shadow)

            total_surplus = (
                sec.nominal_output - sec.formal_labor_cost_nom - sec.shadow_income_nom
            )

            if j == SectorId.PUBLIC_SECTOR:
                # Non-market public output can exceed cash compensation. The
                # difference is an explicit public operating balance rather
                # than being discarded or forced to zero.
                sec.operating_surplus_nom = float(total_surplus)
                sec.housing_rental_pool_nom = 0.0
                sec.corporate_debt_bn = 0.0
                sec.bankruptcy_rate_monthly = 0.0
                public_operating_balance += sec.operating_surplus_nom
            else:
                if j == SectorId.REAL_ESTATE_CONSTR:
                    if total_surplus > 0.0:
                        rent_share = float(
                            np.clip(
                                0.48
                                * (
                                    (s.market_rent_index / 100.0)
                                    / max(0.5, sec.price_level_p)
                                ),
                                0.30,
                                0.80,
                            )
                        )
                        sec.housing_rental_pool_nom = float(total_surplus * rent_share)
                    else:
                        sec.housing_rental_pool_nom = 0.0
                    sec.operating_surplus_nom = float(
                        total_surplus - sec.housing_rental_pool_nom
                    )
                    rent_pool += sec.housing_rental_pool_nom
                    corp_pool += sec.operating_surplus_nom
                else:
                    sec.housing_rental_pool_nom = 0.0
                    sec.operating_surplus_nom = float(total_surplus)
                    corp_pool += sec.operating_surplus_nom

                d_corp_prev = sec.corporate_debt_bn
                interest_corp = (sec.corporate_borrowing_rate / 12.0) * d_corp_prev
                corp_repayments += mu_corp_amort * d_corp_prev
                sec.cash_flow_margin = float(
                    (sec.operating_surplus_nom - interest_corp)
                    / max(0.5 * s.base.money, sec.nominal_output)
                )
                shortfall = max(
                    0.0, sec.survival_margin_threshold - sec.cash_flow_margin
                )
                sec.bankruptcy_rate_monthly = float(
                    np.clip(0.0008 + 0.08 * shortfall, 0.0, 0.015)
                )
                retained_j = (
                    phi_retain
                    * (1.0 - f.corporate_tax_rate)
                    * max(0.0, sec.operating_surplus_nom)
                )
                external_capex_fin = max(
                    0.0, p_cap * sec.investment_monthly - retained_j
                ) * float(s.banking.credit_supply_index)
                corp_external_financing += external_capex_fin
                if not is_init:
                    sec.corporate_debt_bn = float(
                        max(
                            5.0 * s.base.money,
                            (1.0 - mu_corp_amort - sec.bankruptcy_rate_monthly)
                            * d_corp_prev
                            + external_capex_fin,
                        )
                    )
                total_corp_debt += sec.corporate_debt_bn
                weighted_bankrupt_num += sec.bankruptcy_rate_monthly * sec.corporate_debt_bn

            decomposition = (
                sec.formal_labor_cost_nom
                + sec.shadow_income_nom
                + sec.operating_surplus_nom
                + sec.housing_rental_pool_nom
            )
            residual = max(residual, abs(sec.nominal_output - decomposition))

        s.corporate_operating_surplus_pool_bn = float(corp_pool)
        s.residential_rental_pool_bn = float(rent_pool)
        s.public_operating_surplus_bn = float(public_operating_balance)
        s.retained_earnings_bn = float(
            phi_retain * (1.0 - f.corporate_tax_rate) * max(0.0, corp_pool)
        )
        s.total_corporate_debt_bn = float(total_corp_debt)
        s.avg_sme_bankruptcy_rate_monthly = float(
            weighted_bankrupt_num / max(1.0, total_corp_debt)
        )
        s.accounting_diagnostics["income_decomposition_residual_bn"] = float(residual)
        s.accounting_diagnostics["corporate_external_financing_bn"] = float(corp_external_financing)
        s.accounting_diagnostics["corporate_credit_repayments_bn"] = float(corp_repayments)

    def _step_housing_and_rents(
        self, clamped_offsets: Dict[TargetVariable, float]
    ) -> None:
        r"""
        Sections 3.3 & 3.7.4: Available Housing Stock (HS_t), 18-Month Construction Pipeline,
        House Purchase Price Index (P_t^{house}), Tourist Rental Diversion (\theta_{tourist,t}),
        Market Rent Index (R_t^{rent}), and exact \Delta \ln R_t^{rent}.
        """
        s = self.state
        f = s.fiscal
        exo = s.exogenous
        sec5 = s.sectors[SectorId.REAL_ESTATE_CONSTR]

        s.market_rent_index_lag1 = s.market_rent_index
        s.house_price_index_lag1 = s.house_price_index
        s.tourist_rental_share_lag1 = s.tourist_rental_share
        s.mortgage_rate_lag1 = s.mortgage_rate_annual

        # Spot Mortgage Rate r_t^{mort} = i_t^{ECB} + 0.6 * Spread_t + 0.012 + bank credit crunch premium
        spread_dec = f.sovereign_spread_bps / 10000.0
        car_crunch = 1.50 * max(0.0, 0.105 - s.bank_car_ratio)
        s.mortgage_rate_annual = float(
            np.clip(exo.ecb_rate + 0.60 * spread_dec + 0.012 + car_crunch, 0.015, 0.12)
        )

        # Number of households N_{hh,t} = 0.35 N_2 + 0.65(N_3 + N_4 + N_5) + 0.72 N_6
        c2 = s.cohorts[CohortId.YOUTH_PRECARIAT].population_millions
        c345 = (
            s.cohorts[CohortId.PRIME_WORKING].population_millions
            + s.cohorts[CohortId.HIGH_SKILL].population_millions
            + s.cohorts[CohortId.CAPITALISTS].population_millions
        )
        c6 = s.cohorts[CohortId.RETIREES].population_millions
        s.num_households_millions = float(0.35 * c2 + 0.65 * c345 + 0.72 * c6)

        tour_gap = s.sectors[SectorId.TOURISM_HOSPITALITY].output_gap
        diversion_delta = (
            0.002 * tour_gap
            + clamped_offsets[TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION] / 12.0
        )
        s.tourist_rental_share = float(
            np.clip(s.tourist_rental_share + diversion_delta, 0.03, 0.25)
        )

        # 18-Month Housing Starts & Completions Pipeline (Sec 3.7.4)
        s.housing_tobins_q = float(
            np.clip((s.house_price_index / 100.0) / max(0.5, sec5.price_level_p), 0.70, 1.60)
        )
        starts_t = float(
            np.clip(
                0.080 * (s.housing_tobins_q ** 0.8) * s.zoning_land_use_multiplier * (1.0 + sec5.output_gap),
                0.020,
                0.200,
            )
        )
        s.housing_starts_monthly = starts_t
        s.housing_starts_pipeline.append(starts_t)
        completions_t = s.housing_starts_pipeline.pop(0)
        s.housing_completions_monthly = float(completions_t)

        # Available Housing Stock HS_t
        constr_impulse = 0.0025 * ((sec5.actual_output - 15.0 * s.base.money) / (15.0 * s.base.money))
        mig_absorption = 0.0018 * (s.net_migration_monthly_thousands / (18.0 * s.base.people))
        supply_policy = clamped_offsets[TargetVariable.SECTOR_5_HOUSING_SUPPLY] / 12.0
        s.housing_stock_index = float(
            np.clip(
                s.housing_stock_index
                * (1.0 + constr_impulse - mig_absorption - 0.5 * diversion_delta)
                + (completions_t - 0.080)
                + supply_policy,
                75.0,
                135.0,
            )
        )
        s.housing_scarcity_ratio = float(
            (s.num_households_millions / max(1.0, s.baseline_households_millions))
            / (s.housing_stock_index / 100.0)
        )

        scarcity_pressure = (100.0 - s.housing_stock_index) * 0.0025
        diversion_rent_push = (s.tourist_rental_share - 0.08) * 0.35
        target_rent_inf = (
            0.025
            + scarcity_pressure
            + diversion_rent_push
            + clamped_offsets[TargetVariable.SECTOR_5_RENT_INFLATION]
        )
        s.rent_inflation_annual = float(
            np.clip(0.75 * s.rent_inflation_annual + 0.25 * target_rent_inf, -0.04, 0.18)
        )
        s.market_rent_index = float(
            s.market_rent_index * math.exp(s.rent_inflation_annual / 12.0)
        )
        s.delta_ln_rent = float(
            12.0 * math.log(max(1e-9, s.market_rent_index / max(1e-9, s.market_rent_index_lag1)))
        )

        # House Purchase Price Index P_t^{house} driven by rents, scarcity, and mortgage rate changes
        mort_rate_drag = 3.5 * (s.mortgage_rate_annual - s.baseline_mortgage_rate)
        house_price_gr_annual = float(
            np.clip(0.85 * s.rent_inflation_annual + 0.04 * (s.housing_scarcity_ratio - 1.0) - mort_rate_drag, -0.10, 0.18)
        )
        s.house_price_index = float(
            s.house_price_index * (1.0 + house_price_gr_annual / 12.0)
        )

    def _step_expectations_and_inflation(
        self, clamped_offsets: Dict[TargetVariable, float]
    ) -> None:
        r"""
        Sections 3.5 & 3.7.1.A:
        - Forward-Looking Expectations: E_t[\pi_{t+12}], E_t[Deficit_{t+12}/Y_t], Credibility_t \in [0, 1]
        - Augmented Sectoral Phillips Curves with Inventory Scarcity Premium (Exact Eq. in Section 3.7.1.A):
          \pi_{j,t} = \lambda_j E_t[\pi_{t+12}] + \gamma_j (\Delta \ln W_{j,t} - \Delta \ln A_{j,t}^{eff})
                      + \psi_j \Delta \ln P_t^{energy} + \Delta \tau_{VAT,j}
                      + \kappa_j ((Y_{j,t}^{real} - Y_{j,t}^{pot}) / Y_{j,t}^{pot}) + ScarcityPremium_{j,t}
        - Sectoral Price Level & Cumulative REER:
          P_{j,t} = P_{j,t-1} * (1 + \pi_{j,t} / 12), \quad REER_{j,t} = P_{j,t} / P_t^{EZ}
        - Exact Cohort-Specific CPI:
          \pi_{c,t} = \sum_{j=1}^6 \omega_{c,j} \pi_{j,t} + \omega_{c,rent} \Delta \ln R_t^{rent}
        """
        s = self.state
        exp = s.expectations
        exo = s.exogenous

        s.headline_cpi_lag1 = s.headline_cpi_annual

        # Sync sectoral VAT changes \Delta \tau_{VAT,j}
        self._sync_sectoral_vat_rates(is_init=False)

        # 1. Institutional Credibility (Credibility_t \in [0, 1])
        deficit_deviation = max(0.0, s.annualized_deficit_to_gdp - s.base.deficit_tolerance)
        cred_target = (
            s.base.credibility
            - 1.8 * deficit_deviation
            + clamped_offsets[TargetVariable.INSTITUTIONAL_CREDIBILITY]
        )
        exp.institutional_credibility = float(
            np.clip(0.88 * exp.institutional_credibility + 0.12 * cred_target, 0.10, 0.98)
        )

        # 2. Forward-Looking Expectations E_t[\pi_{t+12}] and E_t[Deficit_{t+12}/Y_t]
        anchor_weight = 0.55 * exp.institutional_credibility
        adaptive_pi = (
            anchor_weight * exo.ez_inflation_target
            + (1.0 - anchor_weight) * s.headline_cpi_annual
            + clamped_offsets[TargetVariable.EXPECTED_INFLATION_NUDGE]
        )
        exp.expected_inflation_12m = float(
            np.clip(0.75 * exp.expected_inflation_12m + 0.25 * adaptive_pi, 0.005, 0.12)
        )

        target_exp_def = (
            0.70 * s.annualized_deficit_to_gdp
            + 0.30 * s.base.expected_deficit_anchor
            + clamped_offsets[TargetVariable.EXPECTED_DEFICIT_NUDGE]
        )
        exp.expected_deficit_gdp_12m = float(
            np.clip(0.75 * exp.expected_deficit_gdp_12m + 0.25 * target_exp_def, -0.02, 0.14)
        )

        # 3. Augmented Sectoral Phillips Curves (Exact Eq. in Section 3.7.1.A)
        for sec in s.sectors.values():
            capacity_gap_ratio = (sec.actual_output - sec.potential_output) / max(1e-6, sec.potential_output)
            sec_pi_annual = (
                sec.phillips_lambda * exp.expected_inflation_12m
                + sec.phillips_gamma * (sec.delta_ln_w - sec.delta_ln_a)
                + sec.phillips_psi * s.delta_ln_p_energy
                + sec.phillips_kappa * capacity_gap_ratio
                + sec.inventory_scarcity_premium
            )
            sec.inflation_annual = float(np.clip(sec_pi_annual, -0.04, 0.22))
            sec.inflation_monthly = sec.inflation_annual / 12.0
            # Exact Eq. 3.7.1.A: P_{j,t} = P_{j,t-1} * (1 + \pi_{j,t} / 12)
            sec.price_level_p = float(sec.price_level_p * (1.0 + sec.inflation_monthly))
            sec.price_index = float(100.0 * sec.price_level_p)
            sec.reer = float(sec.price_level_p / max(1e-6, exo.ez_price_level))
            sec.nominal_output = float(sec.price_level_p * sec.actual_output)

        s.energy_cpi_annual = s.sectors[SectorId.ENERGY_UTILITIES].inflation_annual
        s.food_cpi_annual = s.sectors[SectorId.AGRICULTURE_FOOD].inflation_annual

        # 4. Exact Cohort-Specific CPI (\pi_{c,t} Eq. in Section 3.5)
        pop_weighted_cpi = 0.0
        total_pop = 0.0
        for coh in s.cohorts.values():
            c_pi = coh.rent_basket_weight * s.delta_ln_rent
            tax_year = tax_step = 0.0
            for j_idx in range(1, 7):
                w_cj = coh.basket_weights.get(j_idx, 0.0)
                seller = s.sectors[SectorId(j_idx)]
                c_pi += w_cj * seller.inflation_annual
                tax_year += w_cj * sum(seller.recent_vat_changes)
                tax_step += w_cj * seller.recent_vat_changes[-1]
            # A VAT change lifts the price level once and stays in the annual rate for a year.
            coh.cohort_price_index = float(coh.cohort_price_index * (1.0 + c_pi / 12.0 + tax_step))
            c_pi += tax_year
            coh.cohort_cpi_annual = float(c_pi)
            pop_weighted_cpi += coh.population_millions * c_pi
            total_pop += coh.population_millions

        s.headline_cpi_annual = float(pop_weighted_cpi / max(1.0, total_pop))
        # Exact Eq. 3.7.1.C: Y_t^{nom} = \sum_j Y_{j,t}^{nom}, \quad P_t^{GDP} = Y_t^{nom} / Y_t^{real}
        s.monthly_nominal_gdp_bn = float(sum(sec.nominal_output for sec in s.sectors.values()))
        s.nominal_gdp_bn = float(12.0 * s.monthly_nominal_gdp_bn)
        s.gdp_price_deflator = float(s.monthly_nominal_gdp_bn / max(1e-6, s.monthly_gdp_bn))
        s.aggregate_reer = float(s.gdp_price_deflator / max(1e-6, exo.ez_price_level))

    def _step_demographics_and_migration(self) -> None:
        r"""
        Sections 3.2 & 3.7.2.B:
        - Endogenous Fertility (f_t), Brain Drain (M_t^{out}) & Labor Immigration (M_t^{in})
        - Closed Demographic Flows & Mortality (N_{1,t} .. N_{6,t}, Exact Eq. in Sec 3.7.2.B):
          D_{work,t} = 12 * (RetAge_t - 35)
          B_{births,t} = (f_t / (34 * 12)) * (0.50 * N_{2,t-1} + 0.22 * (N_{3,t-1} + N_{4,t-1}))
          Flow_{1 -> 2, t} = (1 / 216) * N_{1,t-1}, \quad Flow_{2 -> 345, t} = (1 / 204) * N_{2,t-1}
          Flow_{3 -> 6, t} = (1 / D_{work,t}) * N_{3,t-1}, \quad Flow_{4 -> 6, t} = (1 / D_{work,t}) * N_{4,t-1},
          Flow_{5 -> 6, t} = (0.5 / D_{work,t}) * N_{5,t-1}
          m_{6,t} = (1 / 258) * (1 - 0.08 * \ln(\eta_{reg,t} G_{health,t}^{real} / G_{health,0}^{real}))
          Deaths_{6,t} = m_{6,t} * N_{6,t-1}
        """
        s = self.state
        f = s.fiscal
        exo = s.exogenous
        c1 = s.cohorts[CohortId.CHILDREN]
        c2 = s.cohorts[CohortId.YOUTH_PRECARIAT]
        c3 = s.cohorts[CohortId.PRIME_WORKING]
        c4 = s.cohorts[CohortId.HIGH_SKILL]
        c5 = s.cohorts[CohortId.CAPITALISTS]
        c6 = s.cohorts[CohortId.RETIREES]

        # 1. Endogenous Fertility f_t(R_t^{rent} / YD_{2,t}, YouthTempContractRate)
        s.youth_housing_cost_to_income = float(
            0.35 * (s.market_rent_index / 100.0) / max(0.4, c2.disposable_income / (11.5 * s.base.youth_income))
        )
        rent_ratio_pressure = (s.youth_housing_cost_to_income - 0.35) / 0.35
        target_fertility = (
            s.base.fertility
            - 0.22 * rent_ratio_pressure
            - 0.25 * (s.youth_temp_contract_rate - s.base.youth_temp_share)
        )
        s.fertility_rate = float(np.clip(0.90 * s.fertility_rate + 0.10 * target_fertility, 0.85, 1.75))

        # 2. Brain Drain M_t^{out}: W_{H,t}(1 - \tau_{L,high}) vs Eurozone benchmark
        w_h_gross = s.sectors[SectorId.TECH_PHARMA_SERVICES].monthly_wage_indef
        tau_l_high = c4.irpf_effective_rate + f.tau_ss_worker
        w_h_net = w_h_gross * (1.0 - tau_l_high)
        wage_gap_ez = max(
            0.0,
            (exo.ez_high_skill_net_wage_benchmark_k - w_h_net) / exo.ez_high_skill_net_wage_benchmark_k,
        )
        youth_unemp_push = max(0.0, s.youth_unemployment_rate - 0.25) * 12.0 * s.base.people
        s.brain_drain_monthly_thousands = float(
            np.clip(
                s.base.brain_drain_thousands + 12.0 * s.base.people * wage_gap_ez + youth_unemp_push,
                0.5 * s.base.people,
                15.0 * s.base.people,
            )
        )

        # 3. Labor Immigration M_t^{in}: driven by labor shortages in Agriculture (2), Construction (5), Hospitality (6)
        low_skill_shortage = (
            s.sectors[SectorId.AGRICULTURE_FOOD].output_gap
            + s.sectors[SectorId.REAL_ESTATE_CONSTR].output_gap
            + s.sectors[SectorId.TOURISM_HOSPITALITY].output_gap
        ) / 3.0
        s.labor_immigration_monthly_thousands = float(
            np.clip(
                s.base.immigration_thousands + 45.0 * s.base.people * low_skill_shortage,
                2.0 * s.base.people,
                50.0 * s.base.people,
            )
        )
        s.net_migration_monthly_thousands = float(
            s.labor_immigration_monthly_thousands - s.brain_drain_monthly_thousands
        )

        # 4. Closed Demographic Matrix & Mortality (Exact Eq. in Sec 3.7.2.B)
        # Note: N_{c,t} laws of motion track the structural demographic drift relative to the Tick-0 BGP baseline
        # so that active labor force LF_t^{total} and population cohorts evolve smoothly over 1..240+ months.
        n1_prev = c1.population_millions
        n2_prev = c2.population_millions
        n3_prev = c3.population_millions
        n4_prev = c4.population_millions
        n5_prev = c5.population_millions
        n6_prev = c6.population_millions

        ret_age = float(np.clip(f.retirement_age, s.base.retirement_floor, 68.0))
        d_work = max(120.0, 12.0 * (ret_age - 35.0))

        # Births (Millions/m, Exact Eq. in Sec 3.7.2.B)
        births_m = (s.fertility_rate / (34.0 * 12.0)) * (0.50 * n2_prev + 0.22 * (n3_prev + n4_prev))
        s.monthly_births_thousands = float(births_m * 1000.0)

        flow_1_to_2 = (1.0 / 216.0) * n1_prev
        flow_2_to_345 = (1.0 / 204.0) * n2_prev
        flow_3_to_6 = (1.0 / d_work) * n3_prev
        flow_4_to_6 = (1.0 / d_work) * n4_prev
        flow_5_to_6 = (0.5 / d_work) * n5_prev

        # Retiree Mortality Rate m_{6,t} & Deaths_{6,t} (Exact Eq. in Sec 3.7.2.B)
        health_ratio = max(
            0.20,
            (f.regional_execution_multiplier * f.spend_healthcare_bn) / max(1e-6, f.baseline_spend_healthcare_bn),
        )
        m_6_t = (1.0 / 258.0) * (1.0 - 0.08 * math.log(health_ratio))
        m_6_t = float(np.clip(m_6_t, 1.0 / 360.0, 1.0 / 180.0))
        s.retiree_mortality_rate_monthly = m_6_t
        deaths_6_m = m_6_t * n6_prev
        s.monthly_retiree_deaths_thousands = float(deaths_6_m * 1000.0)

        # Upskilling split \psi_{high,t}, \psi_{prime,t}, \psi_{cap} = 0.04
        psi_high = s.upskilling_share_high_skill
        psi_cap = 0.04
        psi_prime = max(0.20, 1.0 - psi_high - psi_cap)

        m_in_m = s.labor_immigration_monthly_thousands / 1000.0
        m_out_m = s.brain_drain_monthly_thousands / 1000.0

        # Closed demographic laws. Every computed flow is applied exactly once;
        # reported births, deaths and migration reconcile with population change.
        dn1 = births_m - flow_1_to_2
        dn2 = flow_1_to_2 - flow_2_to_345 + 0.55 * m_in_m - 0.60 * m_out_m
        dn3 = psi_prime * flow_2_to_345 - flow_3_to_6 + 0.45 * m_in_m
        dn4 = psi_high * flow_2_to_345 - flow_4_to_6 - 0.40 * m_out_m
        dn5 = psi_cap * flow_2_to_345 - flow_5_to_6
        dn6 = flow_3_to_6 + flow_4_to_6 + flow_5_to_6 - deaths_6_m

        c1.population_millions = float(max(1.0, n1_prev + dn1))
        c2.population_millions = float(max(1.0, n2_prev + dn2))
        c3.population_millions = float(max(1.0, n3_prev + dn3))
        c4.population_millions = float(max(0.5, n4_prev + dn4))
        c5.population_millions = float(max(0.2, n5_prev + dn5))
        c6.population_millions = float(max(1.0, n6_prev + dn6))

        # Labor force is derived from the same population stocks and cohort
        # participation rates. It is not an independently damped series.
        s.total_population_millions = float(sum(c.population_millions for c in s.cohorts.values()))
        s.low_mid_labor_force_millions = float(
            c2.population_millions * c2.lfpr + c3.population_millions * c3.lfpr
        )
        s.high_skill_labor_force_millions = float(c4.population_millions * c4.lfpr)
        s.active_labor_force_millions = float(
            s.low_mid_labor_force_millions + s.high_skill_labor_force_millions
        )
        s.accounting_diagnostics["population_flow_residual_millions"] = float(
            s.total_population_millions
            - (n1_prev + n2_prev + n3_prev + n4_prev + n5_prev + n6_prev)
            - (
                s.monthly_births_thousands
                - s.monthly_retiree_deaths_thousands
                + s.net_migration_monthly_thousands
            )
            / 1000.0
        )

        # Demographic migration/ageing changes the labor force after the labor
        # block has run. Close unemployment again against the new LF so the
        # household survey identity holds at the end of the tick.
        u_total = max(
            0.0, s.active_labor_force_millions - s.total_employed_millions
        )
        st_level = max(0.0, s.short_term_unemployed_millions)
        lt_level = max(0.0, s.long_term_unemployed_millions)
        closure = u_total - (st_level + lt_level)
        if closure >= 0.0:
            st_level += closure
        else:
            reduction = -closure
            st_reduction = min(st_level, reduction)
            st_level -= st_reduction
            reduction -= st_reduction
            lt_level = max(0.0, lt_level - reduction)
        s.short_term_unemployed_millions = float(st_level)
        s.long_term_unemployed_millions = float(lt_level)
        s.unemployed_millions = float(st_level + lt_level)
        s.unemployment_rate = float(
            s.unemployed_millions / max(0.1, s.active_labor_force_millions)
        )
        s.long_term_unemployment_share = float(
            s.long_term_unemployed_millions / max(1e-6, s.unemployed_millions)
        )
        s.accounting_diagnostics["labor_market_residual_millions"] = float(
            s.active_labor_force_millions
            - s.total_employed_millions
            - s.unemployed_millions
        )
        s.nairu_unemployment_rate = float(
            np.clip(
                s.baseline_nairu
                + 0.45
                * (
                    (
                        s.long_term_unemployed_millions
                        / max(1.0, s.active_labor_force_millions)
                    )
                    - s.baseline_long_term_unemp_share
                ),
                s.base.nairu_floor,
                s.base.nairu_ceiling,
            )
        )
        s.youth_unemployment_rate = float(
            np.clip(self._youth_unemployment_ratio() * s.unemployment_rate + 0.018, 0.08, 0.60)
        )

    def _update_household_incomes_and_consumption(
        self,
        clamped_offsets: Dict[TargetVariable, float],
        is_init: bool = False,
    ) -> None:
        r"""
        Sections 3.2, 3.7.1.D, 3.7.5 & 3.7.7.A:
        - Pension Actuarial Vintage & Replacement Rate (P_{new,t}^{pension}, P_{avg,t}^{pension}, Sec 3.7.7.A)
          and 14-Paycheck Pagas Extras Multiplier (\Omega_{paga,m}, Sec 3.7.7.B)
        - Rolling 12-Month Euribor Mortgage Reset Queue (\bar{r}_{c,t}^{mort}, Exact Eq. in Sec 3.7.5.A)
        - Closed-Loop Household Disposable Income & Consumption across the 6 Cohorts
        - Closed Intergenerational Bequest Loop (EstateFin_t, EstateHouse_t, \tau_{inherit,t}, Sec 3.7.5.B)
        - Household Wealth Laws of Motion (W_{c,t}^{fin}, W_{c,t}^{house}) & Net Wealth Gini (Gini_t^W)
        - Banking Sector Non-Performing Loans (NPL_t) & Capital Adequacy Ratio (CAR_t, Sec 3.7.5.C)
        """
        s = self.state
        f = s.fiscal
        exo = s.exogenous

        # 1. Aggregate Active Wage, ERTE Furlough, Shadow & Corporate/Rental Income Pools
        indef_wage_pool = 0.0
        temp_wage_pool = 0.0
        shadow_wage_pool = 0.0
        erte_topup_pool = 0.0
        erte_ss_benefit_pool = 0.0

        for j, sec in s.sectors.items():
            strike_d = float(np.clip(sec.strike_disruption, 0.0, 0.35))
            w_indef = sec.labor_indefinidos * (1.0 - strike_d) * sec.monthly_wage_indef
            w_temp = sec.labor_temporales * (1.0 - strike_d) * sec.monthly_wage_temp
            w_shad = sec.labor_shadow * sec.monthly_wage_shadow
            indef_wage_pool += w_indef
            temp_wage_pool += w_temp
            shadow_wage_pool += w_shad
            erte_topup_pool += 0.15 * sec.monthly_wage_indef * sec.labor_erte
            erte_ss_benefit_pool += 0.70 * sec.monthly_wage_indef * sec.labor_erte

        f.ss_monthly_erte_benefit_bn = float(erte_ss_benefit_pool)

        # Distributed corporate dividends after retained earnings (\phi_{retain})
        # plus the residential rental pool. Negative operating pools do not
        # generate negative dividends.
        dist_corp_pool = (
            (1.0 - f.corporate_retained_earnings_share)
            * max(0.0, s.corporate_operating_surplus_pool_bn)
        )
        rent_pool = s.residential_rental_pool_bn
        div_capture = clamped_offsets[TargetVariable.COHORT_5_DIVIDEND_CAPTURE]

        # 2. Pension Actuarial Vintage (P_{avg,t}^{pension}) & 14-Paycheck Pagas Extras (\Omega_{paga,m}, Sec 3.7.7.A-B)
        c6 = s.cohorts[CohortId.RETIREES]
        m_cal = f.calendar_month
        if is_init or not f.enable_intra_year_seasonality:
            f.paga_extra_multiplier_omega = 1.000
        else:
            # Double disbursements in June (m=6) and November (m=11); exact annual average = 1.000
            f.paga_extra_multiplier_omega = _extra_pay_factor(m_cal, s.base.extra_pay_months)

        if not is_init:
            # Update historical scarring index \bar{\theta}_{scar,t}
            f.historical_scarring_index = float(
                0.98 * f.historical_scarring_index + 0.02 * (0.5 * s.unemployment_rate + 0.5 * s.shadow_economy_share_gdp)
            )
            avg_formal_wage_k = (indef_wage_pool + temp_wage_pool) / max(1.0, s.formal_employment_millions)
            # Exact Eq. 3.7.7.A: P_{new,t}^{pension} = max(P_{min,t}^{pension}, \rho_{replace,t}*(1 - 0.35*\bar{\theta}_{scar,t})*\Psi_{sustain,t}*\bar{W}_{t-1}^{formal})
            p_new = max(
                f.min_pension_per_retiree_k,
                f.pension_replacement_rate_rho
                * (1.0 - 0.35 * f.historical_scarring_index)
                * f.pension_sustainability_factor_psi
                * avg_formal_wage_k,
            )
            f.new_retiree_pension_k = float(p_new)

            ret_age = float(np.clip(f.retirement_age, s.base.retirement_floor, 68.0))
            d_work = max(120.0, 12.0 * (ret_age - 35.0))
            flow_345_to_6 = (
                s.cohorts[CohortId.PRIME_WORKING].population_millions
                + s.cohorts[CohortId.HIGH_SKILL].population_millions
                + 0.5 * s.cohorts[CohortId.CAPITALISTS].population_millions
            ) / d_work
            deaths_6 = s.monthly_retiree_deaths_thousands / 1000.0
            n6_surviving = max(1.0, c6.population_millions - flow_345_to_6)

            # Annual CPI revaluation in December uses lagged inflation, as
            # required by the pension indexing rule.
            dec_reval = s.headline_cpi_lag1 if (f.cpi_pension_indexation and m_cal == 12) else 0.0
            f.monthly_pension_per_retiree_k = float(
                (n6_surviving * f.monthly_pension_per_retiree_k * (1.0 + dec_reval) + flow_345_to_6 * p_new)
                / max(1.0, n6_surviving + flow_345_to_6)
            )

        retirement_age_factor = max(0.75, 1.0 - 0.045 * (f.retirement_age - s.base.retirement_age))
        structural_pensions_bn = (
            c6.population_millions * f.monthly_pension_per_retiree_k * retirement_age_factor
        )
        f.ss_monthly_pensions_bn = float(structural_pensions_bn)

        # 3. Cohort Gross Incomes (Wages + ERTE Top-Ups, Dividends, Rents, Deposit Interest, Public Transfers)
        # Cohort 2: Youth / Precariat (18-34)
        c2 = s.cohorts[CohortId.YOUTH_PRECARIAT]
        c2.gross_wage_income = (
            0.14 * (indef_wage_pool + erte_topup_pool) + 0.52 * temp_wage_pool + 0.48 * shadow_wage_pool
        )
        # Youth hiring support and energy support are government purchases in
        # _government_demand_by_sector; they must not also be cash transfers.
        c2.public_transfers = 0.35 * f.ss_monthly_unemp_bn

        # Cohort 3: Prime Working Class (35-64)
        c3 = s.cohorts[CohortId.PRIME_WORKING]
        c3.gross_wage_income = (
            0.56 * (indef_wage_pool + erte_topup_pool) + 0.38 * temp_wage_pool + 0.42 * shadow_wage_pool
        )
        c3.public_transfers = 0.55 * f.ss_monthly_unemp_bn

        # Cohort 4: High-Skill / Managers (30-64)
        c4 = s.cohorts[CohortId.HIGH_SKILL]
        c4.gross_wage_income = 0.30 * (indef_wage_pool + erte_topup_pool) + 0.10 * temp_wage_pool
        c4.public_transfers = 0.10 * f.ss_monthly_unemp_bn

        # Cohort 5: Capitalists / Rentiers (Adult)
        c5 = s.cohorts[CohortId.CAPITALISTS]
        c5.gross_wage_income = 0.0
        c5.public_transfers = 0.0

        # Cohort 6: Retirees / Pensioners (65+)
        c6.gross_wage_income = 0.0
        c6.public_transfers = structural_pensions_bn

        # Cohort 1: Children (0-17). Basic education is delivered as public
        # in-kind output, not as cash income to children.
        c1 = s.cohorts[CohortId.CHILDREN]
        c1.gross_wage_income = 0.0
        c1.public_transfers = 0.0

        for coh in s.cohorts.values():
            coh.corporate_dividend_income = float(
                coh.sigma_corp * dist_corp_pool + (div_capture if coh.cohort_id == CohortId.CAPITALISTS else 0.0)
            )
            coh.rental_income = float(coh.sigma_rent * rent_pool)
            coh.deposit_interest_income = float((s.deposit_rate_annual / 12.0) * coh.financial_wealth_bn)
            coh.gross_capital_rent_income = float(
                coh.corporate_dividend_income + coh.rental_income + coh.deposit_interest_income
            )

        # 4. Rolling 12-Month Euribor Mortgage Reset Queue (\bar{r}_{c,t}^{mort}, Exact Eq. in Sec 3.7.5.A),
        #    Household Disposable Income, Consumption & Closed Intergenerational Bequest Loop (Sec 3.7.5.B)
        tau_ss_w = f.tau_ss_worker
        mu_amort = 0.0035  # Monthly mortgage principal amortization rate (~4.2%/yr)
        r_mort_spot = s.mortgage_rate_annual

        # Closed Intergenerational Bequest Estates from Retiree Mortality m_{6,t} (Exact Eq. in Sec 3.7.5.B)
        m_6 = s.retiree_mortality_rate_monthly if not is_init else 0.0
        estate_fin = m_6 * c6.financial_wealth_bn
        estate_house = m_6 * c6.housing_wealth_bn
        s.monthly_estate_financial_bn = float(estate_fin)
        s.monthly_estate_housing_bn = float(estate_house)

        eff_inherit_tax_rate = float(np.clip(f.inheritance_tax_rate * f.regional_execution_multiplier, 0.0, 0.65))
        f.inheritance_tax_revenue_bn = float(eff_inherit_tax_rate * (estate_fin + estate_house))

        house_price_ratio = (
            s.house_price_index / max(1e-6, s.house_price_index_lag1)
            if not is_init
            else 1.0
        )

        new_hh_defaults_bn = 0.0
        weighted_mort_rate_num = 0.0

        for cid, coh in s.cohorts.items():
            d_prev = coh.debt_stock_bn
            r_mort_prev = coh.avg_mortgage_rate_annual
            amort_c = 0.0

            # Update Rolling 12-Month Euribor Reset Queue BEFORE computing current-tick DebtService_{c,t} (Exact Eq. in Sec 3.7.5.A)
            if d_prev > 0.0:
                if is_init:
                    r_mort_curr = coh.variable_rate_share * r_mort_spot + (1.0 - coh.variable_rate_share) * 0.028
                    coh.avg_mortgage_rate_annual = float(r_mort_curr)
                    coh.debt_service = float((r_mort_curr / 12.0) * d_prev)
                else:
                    amort_c = mu_amort * d_prev
                    credit_demand_mult = max(0.3, 1.0 - 6.0 * (r_mort_spot - s.baseline_mortgage_rate))
                    credit_demand_mult *= float(s.banking.credit_supply_index)
                    new_cred_c = amort_c * credit_demand_mult
                    coh.mortgage_amort_monthly_bn = float(amort_c)
                    coh.new_credit_monthly_bn = float(new_cred_c)

                    theta_var_c = coh.variable_rate_share
                    # Exact Eq. 3.7.5.A:
                    # \bar{r}_{c,t}^{mort} = ((1 - \mu_{amort}) D_{c,t-1} [(1 - \theta_{var}/12)\bar{r}_{c,t-1}^{mort} + (\theta_{var}/12) r_t^{mort}] + NewCredit_{c,t} * r_t^{mort}) / D_{c,t}
                    d_pre_default = max(1.0, (1.0 - mu_amort) * d_prev + new_cred_c)
                    reset_bracket = (1.0 - theta_var_c / 12.0) * r_mort_prev + (theta_var_c / 12.0) * r_mort_spot
                    r_mort_curr = (
                        ((1.0 - mu_amort) * d_prev * reset_bracket + new_cred_c * r_mort_spot)
                        / d_pre_default
                    )
                    coh.avg_mortgage_rate_annual = float(r_mort_curr)
                    # The cash debt service uses the lagged average reset-queue
                    # rate. The new spot rate enters only gradually through the
                    # 12-month reset bracket above.
                    coh.debt_service = float((r_mort_prev / 12.0) * d_prev)
            else:
                coh.debt_service = 0.0
                coh.mortgage_amort_monthly_bn = 0.0
                coh.new_credit_monthly_bn = 0.0
                coh.default_rate_monthly = 0.0

            # Cold Progression (Progresividad en Frio) bracket indexation on IRPF
            if not is_init and coh.population_millions > 0.0 and coh.gross_wage_income > 0.0:
                if f.auto_index_irpf_brackets:
                    f.irpf_bracket_indexation_factor = float(s.gdp_price_deflator)
                w_pc = coh.gross_wage_income / coh.population_millions
                if coh.baseline_wage_per_capita_k > 0.0:
                    drag_ratio = max(0.5, (w_pc / coh.baseline_wage_per_capita_k) / max(0.5, f.irpf_bracket_indexation_factor))
                    coh.irpf_effective_rate = float(
                        np.clip(coh.irpf_statutory_base + coh.fiscal_drag_zeta * math.log(drag_ratio), 0.02, 0.55)
                    )
            elif is_init and coh.population_millions > 0.0:
                coh.baseline_wage_per_capita_k = float(max(0.1, coh.gross_wage_income / coh.population_millions))

            tau_wealth_c = f.wealth_tax_rate if cid == CohortId.CAPITALISTS else 0.0
            net_wage_term = coh.gross_wage_income * (1.0 - coh.irpf_effective_rate - tau_ss_w)
            net_cap_term = coh.gross_capital_rent_income * (1.0 - f.corporate_tax_rate - tau_wealth_c)

            coh.disposable_income = float(
                max(0.5 * s.base.money, net_wage_term + net_cap_term + coh.public_transfers - coh.debt_service)
            )
            coh.debt_service_to_income_ratio = float(
                coh.debt_service / max(1e-6, coh.disposable_income + coh.debt_service)
            )

            # Consumption with an explicit stock-flow wealth effect. Wealth is
            # measured before this month's accumulation to avoid simultaneity.
            prior_net_wealth = max(
                0.0,
                coh.financial_wealth_bn + coh.housing_wealth_bn - d_prev,
            )
            wealth_consumption = (coh.mpc_wealth_annual / 12.0) * prior_net_wealth
            coh.consumption = float(
                coh.mpc * coh.disposable_income + wealth_consumption
            )
            coh.real_consumption = float(coh.consumption / max(0.5, coh.cohort_price_index))
            coh.savings = float(coh.disposable_income - coh.consumption)

            if is_init:
                coh.baseline_real_yd = coh.disposable_income
                coh.real_disposable_income_index = 100.0
            else:
                real_yd = coh.disposable_income / max(
                    0.5,
                    s.gdp_price_deflator * (1.0 + 0.5 * (coh.cohort_cpi_annual - s.headline_cpi_annual))
                    * self._consumer_tax_factor(coh),
                )
                coh.real_disposable_income_index = float(
                    100.0 * (real_yd / max(1e-6, coh.baseline_real_yd))
                )

            # Update Household Defaults & Wealth Laws of Motion with Closed Bequest Loop (Exact Eq. in Sec 3.7.5.B-C)
            if not is_init:
                if d_prev > 0.0:
                    dsi_excess = max(0.0, coh.debt_service_to_income_ratio - 0.12)
                    coh.default_rate_monthly = float(np.clip(0.0004 + 0.025 * dsi_excess, 0.0, 0.012))
                    new_hh_defaults_bn += coh.default_rate_monthly * d_prev
                    coh.debt_stock_bn = float(
                        max(1.0, (1.0 - mu_amort - coh.default_rate_monthly) * d_prev + coh.new_credit_monthly_bn)
                    )

                if cid == CohortId.RETIREES:
                    coh.bequest_fin_received_bn = 0.0
                    coh.bequest_house_received_bn = 0.0
                    coh.financial_wealth_bn = float(
                        max(
                            0.0,
                            (1.0 - m_6) * coh.financial_wealth_bn
                            + coh.savings
                            - amort_c
                            + coh.new_credit_monthly_bn,
                        )
                    )
                    coh.housing_wealth_bn = float(
                        max(0.0, (1.0 - m_6) * coh.housing_wealth_bn * house_price_ratio)
                    )
                elif cid != CohortId.CHILDREN:
                    beq_fin_c = coh.bequest_share * (1.0 - eff_inherit_tax_rate) * estate_fin
                    beq_house_c = coh.bequest_share * (1.0 - eff_inherit_tax_rate) * estate_house
                    coh.bequest_fin_received_bn = float(beq_fin_c)
                    coh.bequest_house_received_bn = float(beq_house_c)
                    coh.financial_wealth_bn = float(
                        max(
                            0.0,
                            coh.financial_wealth_bn
                            + coh.savings
                            - amort_c
                            + coh.new_credit_monthly_bn
                            + beq_fin_c,
                        )
                    )
                    coh.housing_wealth_bn = float(
                        max(0.0, coh.housing_wealth_bn * house_price_ratio + beq_house_c)
                    )

            coh.net_wealth_bn = float(coh.financial_wealth_bn + coh.housing_wealth_bn - coh.debt_stock_bn)
            weighted_mort_rate_num += coh.avg_mortgage_rate_annual * coh.debt_stock_bn

        # 5. Aggregate Household Wealth, Net Wealth Gini (Gini_t^W) & Banking NPL / CAR Nexus (Sec 3.7.5.B-C)
        s.total_household_financial_wealth_bn = float(sum(c.financial_wealth_bn for c in s.cohorts.values()))
        s.total_household_housing_wealth_bn = float(sum(c.housing_wealth_bn for c in s.cohorts.values()))
        s.total_household_debt_bn = float(sum(c.debt_stock_bn for c in s.cohorts.values()))
        s.total_household_net_wealth_bn = float(sum(c.net_wealth_bn for c in s.cohorts.values()))
        s.avg_household_mortgage_rate = float(weighted_mort_rate_num / max(1.0, s.total_household_debt_bn))
        s.net_wealth_gini = self._compute_net_wealth_gini(s.cohorts)

        if not is_init:
            s.accounting_diagnostics["household_credit_defaults_bn"] = float(new_hh_defaults_bn)
            s.accounting_diagnostics["new_household_credit_bn"] = float(
                sum(c.new_credit_monthly_bn for c in s.cohorts.values())
            )
            # Banking Sector Non-Performing Loans (Exact Eq. in Sec 3.7.5.C):
            # NPL_t = (1 - \rho_{writeoff}) NPL_{t-1} + \sum_{j=1}^6 \delta_{bankrupt,j,t} D_{j,t-1}^{corp} + \sum_{c=2}^6 \delta_{default,c,t} D_{c,t-1}
            corp_defaults_bn = sum(
                sec.bankruptcy_rate_monthly * sec.corporate_debt_bn
                for j, sec in s.sectors.items()
                if j != SectorId.PUBLIC_SECTOR
            )
            rho_writeoff = 0.0185  # Monthly NPL write-off rate calibrated so steady-state NPL_Ratio_0 = 3.40%
            s.bank_npl_stock_bn = float(
                max(5.0 * s.base.money, (1.0 - rho_writeoff) * s.bank_npl_stock_bn + corp_defaults_bn + new_hh_defaults_bn)
            )
            total_private_credit = max(100.0, s.total_corporate_debt_bn + s.total_household_debt_bn)
            s.bank_npl_ratio = float(np.clip(s.bank_npl_stock_bn / total_private_credit, 0.005, 0.25))

            # Bank Capital Adequacy Ratio CAR_t (Exact Eq. in Sec 3.7.5.C):
            # \Delta CAR_t = 0.035*(CAR_0 - CAR_t) - 0.018*(NPL_Ratio_t - NPL_Ratio_0) - 0.0016*((Spread_t - Spread_0)/Spread_{max}) - 0.10*\tau_{bank_windfall,t}/12
            # Note: At steady-state baseline (NPL_Ratio_t = NPL_Ratio_0, Spread_t = 65 bps, \tau_{bank_windfall} = 0),
            # net retained earnings replenish capital toward CAR_0 = 12.50% while dividend payout balances the 0.0012 gross margin.
            spread_diff_ratio = (f.sovereign_spread_bps - s.base.spread_bps) / max(1.0, f.spread_max_bps)
            # Banks rebuild capital from profits, about a third of any gap in a
            # year. In the long run 100 bps of extra spread costs roughly half a
            # point of capital, and so does one more point of bad loans.
            car_mean_reversion = 0.035 * (s.baseline_bank_car_ratio - s.bank_car_ratio)
            delta_car = (
                car_mean_reversion
                - 0.018 * (s.bank_npl_ratio - s.baseline_npl_ratio)
                - 0.0016 * spread_diff_ratio
                - 0.10 * (f.bank_windfall_tax_rate / 12.0)
            )
            s.bank_car_ratio = float(np.clip(s.bank_car_ratio + delta_car, 0.065, 0.180))

    def _update_fiscal_and_sovereign_debt(
        self,
        clamped_offsets: Dict[TargetVariable, float],
        is_init: bool = False,
    ) -> None:
        r"""
        Sections 3.6 & 3.7.7.B:
        - Bucket 1: Social Security & La Hucha de las Pensiones (incl. 14-Paycheck Pagas Extras \Omega_{paga,m}
          and ERTE furlough benefits)
        - Bucket 2: General State Budget (PGE), Quarterly Tax Seasonality (\Omega_{tax,m}),
          Inheritance Tax (Tax_{inherit,t}), and Banking Windfall Tax (\tau_{bank_windfall,t})
        - Treasury Cash Account (TCA_t), Short-Term Letras del Tesoro (B_t^{short}, \phi_{short}=1/9)
          & Long-Term Bonos (B_t^{long}, \phi_{long}=1/96, Exact Eq. in Sec 3.7.7.B):
          TCA_t^{pre} = TCA_{t-1} - PrimaryDeficit_{t,seasonal}^{nom} - InterestService_t^{nom}
          Whenever TCA_t^{pre} < TCA_{min} (25.0 Bn EUR), emergency Letras (\Delta B_t^{short}) are auctioned at spot r_t^{gov}.
        - Sovereign Bond Spreads (Clamped Exponential Curve calibrated to Spread_0 = 65 bps at t=0, Sec 3.7.8)
        """
        s = self.state
        f = s.fiscal
        exo = s.exogenous
        m_cal = f.calendar_month

        # Intra-Year Seasonality Multipliers \Omega_{paga,m} and \Omega_{tax,m} (Sec 3.7.7.B)
        if is_init or not f.enable_intra_year_seasonality:
            omega_paga = 1.000
            omega_tax = 1.000
        else:
            omega_paga = _extra_pay_factor(m_cal, s.base.extra_pay_months)
            omega_tax = TAX_SEASONALITY_OMEGA.get(m_cal, 1.000)
        f.paga_extra_multiplier_omega = float(omega_paga)
        f.tax_seasonality_omega = float(omega_tax)

        # --- Bucket 1: Social Security & La Hucha de las Pensiones ---
        formal_wage_bill = sum(
            sec.labor_indefinidos * (1.0 - np.clip(sec.strike_disruption, 0.0, 0.35)) * sec.monthly_wage_indef
            + sec.labor_temporales * (1.0 - np.clip(sec.strike_disruption, 0.0, 0.35)) * sec.monthly_wage_temp
            for sec in s.sectors.values()
        )
        # Include self-employed (RETA) and Toledo Pact non-contributory state top-ups (1.06x base)
        f.ss_monthly_revenue_bn = float(1.06 * f.payroll_tax_rate_ss * formal_wage_bill)

        unemployed_millions = s.active_labor_force_millions * s.unemployment_rate
        regular_unemp_bn = 0.65 * unemployed_millions * f.monthly_unemp_benefit_k
        f.ss_monthly_unemp_bn = float(regular_unemp_bn + f.ss_monthly_erte_benefit_bn)

        # Structural vs Seasonal (14-paycheck) pension disbursement
        structural_pensions_bn = f.ss_monthly_pensions_bn
        seasonal_pensions_bn = structural_pensions_bn * omega_paga

        f.ss_monthly_balance_bn = float(
            f.ss_monthly_revenue_bn - seasonal_pensions_bn - f.ss_monthly_unemp_bn
        )

        if not is_init:
            if f.ss_monthly_balance_bn >= 0.0:
                f.pension_reserve_fund_bn += f.ss_monthly_balance_bn
                f.ss_budget_transfer_bn = 0.0
            else:
                deficit_ss = abs(f.ss_monthly_balance_bn)
                if f.pension_reserve_fund_bn >= deficit_ss:
                    f.pension_reserve_fund_bn -= deficit_ss
                    f.ss_budget_transfer_bn = 0.0
                else:
                    f.ss_budget_transfer_bn = float(deficit_ss - f.pension_reserve_fund_bn)
                    f.pension_reserve_fund_bn = 0.0

        # --- Bucket 2: General State Budget (PGE) ---
        # Exemptions, deferrals and evasion leave a gap between statutory and
        # collected tax. The opening value yields a deficit near 2.5% of GDP.
        audit_efficiency = (0.88 + 0.15 * f.state_capacity_xi) * (1.0 - f.structural_collection_gap)
        irpf_rev = sum(
            coh.gross_wage_income * coh.irpf_effective_rate for coh in s.cohorts.values()
        ) * audit_efficiency

        # Explicit conversion of real policy instruments to current EUR.
        f.government_expenditure_deflator = float(max(0.25, s.gdp_price_deflator))

        # Corporate tax base is total corporate operating surplus \Pi_{corp,t}^{pool} plus household capital/rent income
        corp_base = 0.65 * s.corporate_operating_surplus_pool_bn + 0.50 * sum(
            coh.gross_capital_rent_income for coh in s.cohorts.values()
        )
        nominal_rd_credit = (
            f.corporate_rd_tax_credit_bn * f.government_expenditure_deflator
        )
        corp_rev = max(
            0.0,
            corp_base * f.corporate_tax_rate * audit_efficiency - nominal_rd_credit,
        )
        wealth_rev = (
            (s.cohorts[CohortId.CAPITALISTS].gross_capital_rent_income + 0.0012 * s.cohorts[CohortId.CAPITALISTS].net_wealth_bn)
            * f.wealth_tax_rate
            * audit_efficiency
        )

        # Banking Windfall Tax revenue
        f.bank_windfall_tax_revenue_bn = float(max(0.0, f.bank_windfall_tax_rate * 9.0 * s.base.money))

        # Disaggregated VAT + Special Excise Taxes (Impuestos Especiales on Hydrocarbons, Electricity & Tobacco)
        vat_erosion = 1.0 - 0.65 * s.shadow_economy_share_gdp
        vat_rev = 0.0
        for coh in s.cohorts.values():
            for j_idx, w in coh.basket_weights.items():
                sec_vat = s.sectors[SectorId(j_idx)].vat_rate
                vat_rev += (w * coh.consumption) * (sec_vat + 0.032) * vat_erosion * audit_efficiency

        stability_surcharge_rev = (
            f.automatic_fiscal_surcharge_gdp * s.monthly_nominal_gdp_bn
        )
        f.automatic_fiscal_surcharge_revenue_bn = float(stability_surcharge_rev)
        structural_tax_rev = float(
            irpf_rev
            + corp_rev
            + wealth_rev
            + vat_rev
            + f.inheritance_tax_revenue_bn
            + f.bank_windfall_tax_revenue_bn
            + stability_surcharge_rev
        )
        f.total_tax_revenue_bn = structural_tax_rev
        f.seasonal_tax_revenue_bn = float(structural_tax_rev * omega_tax)

        # Real vs Nominal Primary Expenditure (including 14-paycheck civil servant salary seasonality on Public Admin/Health/Ed)
        real_primary_spend = (
            f.spend_healthcare_bn
            + f.spend_basic_ed_bn
            + f.spend_higher_ed_fp_bn
            + f.spend_rd_subsidies_bn
            + f.spend_infrastructure_bn
            + f.spend_energy_subsidies_bn
            + f.spend_youth_hiring_bn
            + f.spend_public_admin_bn
            + f.spend_regional_transfers_bn
        )
        f.real_primary_expenditure_bn = float(real_primary_spend)
        nominal_discretionary_spend = (
            real_primary_spend * f.government_expenditure_deflator
        )
        f.primary_expenditure_bn = float(
            nominal_discretionary_spend + f.ss_budget_transfer_bn
        )

        # Civil servant payroll portion (~45% of Health/Ed/Admin) follows the
        # 14-paycheck calendar in nominal cash terms.
        civil_payroll_base = (
            0.45
            * (
                f.spend_healthcare_bn
                + f.spend_basic_ed_bn
                + f.spend_higher_ed_fp_bn
                + f.spend_public_admin_bn
            )
            * f.government_expenditure_deflator
        )
        f.seasonal_primary_expenditure_bn = float(
            f.primary_expenditure_bn + civil_payroll_base * (omega_paga - 1.0)
        )

        f.primary_deficit_bn = float(f.primary_expenditure_bn - f.total_tax_revenue_bn)
        f.seasonal_primary_deficit_bn = float(f.seasonal_primary_expenditure_bn - f.seasonal_tax_revenue_bn)

        # --- Treasury Cash Account (TCA_t) & Short Letras / Long Bonos Debt Rollover (Exact Eq. in Sec 3.7.7.B) ---
        # Synchronize short/long components if total sovereign_debt_bn was externally overridden
        if abs(f.sovereign_debt_bn - (f.sovereign_debt_short_letras_bn + f.sovereign_debt_long_bonos_bn)) > 1e-3:
            f.sovereign_debt_long_bonos_bn = float(max(50.0, f.sovereign_debt_bn - f.sovereign_debt_short_letras_bn))

        b_short_prev = f.sovereign_debt_short_letras_bn
        b_long_prev = f.sovereign_debt_long_bonos_bn
        b_total_prev = b_short_prev + b_long_prev

        # Monthly interest service = (\bar{r}_t^{debt} / 12) * B_{t-1} (= 3.61 Bn EUR at t=0, Sec 3.7.8)
        f.debt_interest_service_bn = float((f.avg_debt_coupon_rate / 12.0) * b_total_prev)
        f.total_fiscal_deficit_bn = float(f.primary_deficit_bn + f.debt_interest_service_bn)
        f.seasonal_total_deficit_bn = float(f.seasonal_primary_deficit_bn + f.debt_interest_service_bn)

        # Cyclically adjusted fiscal aggregates. Revenue responds more strongly
        # to the cycle than expenditure because progressive taxes dominate.
        potential_output_total = sum(sec.potential_output for sec in s.sectors.values())
        weighted_output_gap = sum(
            sec.output_gap * sec.potential_output
            for sec in s.sectors.values()
        ) / max(1e-6, potential_output_total)
        f.output_gap_gdp = float(np.clip(weighted_output_gap, -0.12, 0.12))
        f.primary_balance_gdp = float(
            (f.total_tax_revenue_bn - f.primary_expenditure_bn)
            / max(1.0, s.monthly_nominal_gdp_bn)
        )
        f.structural_balance_gdp = float(
            (
                f.total_tax_revenue_bn
                - f.automatic_fiscal_surcharge_revenue_bn
                - f.primary_expenditure_bn
                - f.debt_interest_service_bn
            )
            / max(1.0, s.monthly_nominal_gdp_bn)
        )
        cyclic_revenue = f.total_tax_revenue_bn * (1.0 - 0.55 * f.output_gap_gdp)
        cyclic_expenditure = f.primary_expenditure_bn * (1.0 + 0.25 * f.output_gap_gdp)
        f.cyclically_adjusted_balance_gdp = float(
            (cyclic_revenue - cyclic_expenditure - f.debt_interest_service_bn)
            / max(1.0, s.monthly_nominal_gdp_bn)
        )

        if not is_init:
            # Markets and Brussels look at general government: the state budget plus
            # Social Security, without the internal transfer between the two. A
            # pension surplus helps, and drawing down the reserve fund counts.
            general_government_deficit = (
                f.seasonal_total_deficit_bn - f.ss_budget_transfer_bn - f.ss_monthly_balance_bn
            )
            self._deficit_window.append(float(general_government_deficit))
            self._deficit_window.pop(0)
            self._nominal_gdp_window.append(float(s.monthly_nominal_gdp_bn))
            self._nominal_gdp_window.pop(0)

            # Treasury flow identity (all values current EUR):
            #   TCA_t = TCA_{t-1} - cash_deficit_t + net_borrowing_t
            # => ΔB_t - ΔTCA_t = cash_deficit_t.
            cash_deficit = (
                f.seasonal_primary_deficit_bn + f.debt_interest_service_bn
            )
            tca_prev = f.treasury_cash_account_bn
            tca_pre = tca_prev - cash_deficit
            f.treasury_cash_pre_auction_bn = float(tca_pre)

            if tca_pre < f.treasury_cash_min_buffer_bn:
                target_tca = f.treasury_cash_min_buffer_bn + 2.0 * s.base.money
            else:
                target_tca = float(np.clip(tca_pre, f.treasury_cash_min_buffer_bn, 42.0 * s.base.money))

            net_borrowing = cash_deficit + (target_tca - tca_prev)
            emergency_short = 0.0
            if tca_pre < f.treasury_cash_min_buffer_bn:
                # Letras restore the statutory cash buffer. All borrowing in
                # this case is short-term; no cash is clipped away.
                emergency_short = max(0.0, net_borrowing)

            short_delta = float(emergency_short)
            long_delta = float(net_borrowing - short_delta)
            b_short_new = max(35.0 * s.base.money, b_short_prev + short_delta)
            b_long_new = max(50.0, b_long_prev + long_delta)
            # Preserve the identity if a floor is ever binding.
            identity_gap = (b_short_new + b_long_new) - (b_total_prev + net_borrowing)
            if abs(identity_gap) > 1e-9:
                b_long_new = max(50.0, b_long_new - identity_gap)

            f.emergency_letras_auction_bn = float(max(0.0, short_delta))
            f.sovereign_debt_short_letras_bn = float(b_short_new)
            f.sovereign_debt_long_bonos_bn = float(b_long_new)
            f.sovereign_debt_bn = float(b_short_new + b_long_new)
            f.treasury_cash_account_bn = float(target_tca)

            # Coupon rollover uses gross maturities plus positive net issuance.
            maturing_short = f.short_debt_rollover_phi * b_short_prev + max(0.0, short_delta)
            maturing_long = f.long_debt_rollover_phi * b_long_prev + max(0.0, long_delta)
            f.monthly_gross_issuance_bn = float(maturing_short + maturing_long)
            eff_roll_share = float(
                np.clip(
                    f.monthly_gross_issuance_bn / max(100.0, f.sovereign_debt_bn),
                    0.005,
                    0.25,
                )
            )
            f.avg_debt_coupon_rate = float(
                (1.0 - eff_roll_share) * f.avg_debt_coupon_rate
                + eff_roll_share * f.gov_interest_rate_annual
            )

            realized_cash_deficit = (
                (f.sovereign_debt_bn - b_total_prev)
                - (f.treasury_cash_account_bn - tca_prev)
            )
            s.accounting_diagnostics["treasury_flow_residual_bn"] = float(
                realized_cash_deficit - cash_deficit
            )

        # B_t / Y_t ratio
        s.debt_to_gdp_ratio = float(f.sovereign_debt_bn / max(100.0, s.nominal_gdp_bn))
        trailing_deficit = float(sum(self._deficit_window))
        trailing_gdp = float(sum(self._nominal_gdp_window))
        s.annualized_deficit_to_gdp = float(
            trailing_deficit / max(100.0, trailing_gdp)
        )

        # --- Exact Clamped Exponential Sovereign Bond Spread Specification (Eq. in Section 3.6 & 3.7.8) ---
        # Spread_t = Spread_{max} * (1 - \exp(-\max(0, \theta_1 (B_t/Y_t - \bar{b}) + \theta_2 (E_t[Deficit_{t+12}]/Y_t) - \theta_3 Credibility_t)))
        exponent_term = max(
            0.0,
            f.spread_theta_1 * (s.debt_to_gdp_ratio - f.debt_to_gdp_target_bar)
            + f.spread_theta_2 * s.expectations.expected_deficit_gdp_12m
            - f.spread_theta_3 * s.expectations.institutional_credibility,
        )
        base_spread_bps = f.spread_max_bps * (1.0 - math.exp(-exponent_term))
        nudge_bps = clamped_offsets[TargetVariable.SOVEREIGN_SPREAD_NUDGE]
        f.sovereign_spread_bps = float(
            np.clip(base_spread_bps + nudge_bps, 35.0, f.spread_max_bps)
        )
        # Exact Eq.: r_t^{gov} = i_t^{ECB} + Spread_t
        f.gov_interest_rate_annual = float(exo.ecb_rate + f.sovereign_spread_bps / 10000.0)

        # Bailout Threshold: Spread_t > 550 bps for 3 consecutive months (Section 3.6)
        if f.sovereign_spread_bps > 550.0:
            f.consecutive_months_above_550bps += 1
            if f.consecutive_months_above_550bps >= 3:
                f.troika_memorandum_active = True
        else:
            f.consecutive_months_above_550bps = 0

        # Business Confidence Index update
        target_bci = (
            54.0
            + 180.0 * (s.real_gdp_growth_annual - 0.015)
            - 0.05 * (f.sovereign_spread_bps - s.base.spread_bps)
            - 60.0 * (f.corporate_tax_rate - s.base.corporate_tax)
            + clamped_offsets[TargetVariable.PRIVATE_CAPEX_CONFIDENCE]
        )
        s.expectations.business_confidence_index = float(
            np.clip(0.75 * s.expectations.business_confidence_index + 0.25 * target_bci, 15.0, 90.0)
        )

    def _step_cohort_polling(self) -> None:
        """Section 4.6: Disaggregated Public Approval (*Barometro CIS*) across the 6 Cohorts."""
        s = self.state
        weighted_approval = 0.0
        total_voting_pop = 0.0

        for cid, coh in s.cohorts.items():
            if cid == CohortId.CHILDREN:
                continue
            # Voters judge their living standard twice: against the start of the
            # term, and against roughly the last year. The second is stronger.
            index = coh.per_capita_real_disposable_index
            coh.living_standard_reference += (index - coh.living_standard_reference) / 14.0
            real_yd_delta = 0.45 * (index - 100.0) + 1.10 * (index - coh.living_standard_reference)
            cpi_penalty = (coh.cohort_cpi_annual - 0.020) * 220.0
            unemp_penalty = (
                (s.youth_unemployment_rate - s.base.youth_unemployment) * 140.0
                if cid == CohortId.YOUTH_PRECARIAT
                else (s.unemployment_rate - s.base.unemployment) * 110.0
            )
            rent_penalty = coh.rent_basket_weight * 90.0 * (s.rent_inflation_annual - 0.025)
            target_app = 47.5 + real_yd_delta - cpi_penalty - unemp_penalty - rent_penalty
            coh.approval_rating = float(
                np.clip(0.82 * coh.approval_rating + 0.18 * target_app, 10.0, 88.0)
            )
            turnout_w = 1.25 if cid == CohortId.RETIREES else 1.0
            weighted_approval += coh.population_millions * turnout_w * coh.approval_rating
            total_voting_pop += coh.population_millions * turnout_w

        avg_app = weighted_approval / max(1.0, total_voting_pop)
        s.headline_voting_intention_gov = float(np.clip(0.70 * avg_app, 12.0, 52.0))

    def _step_credit_supply(self, clamped_offsets: Dict[TargetVariable, float]) -> None:
        r"""Forward-looking credit supply used by this tick's loan creation.

        The supply index precedes corporate and household borrowing and is
        driven by bank capital, asset quality, sovereign stress and confidence:
        \[
        \chi_t^{credit}
        =1+0.60\frac{CAR_t-CAR_0}{0.025}
          -2.00(NPL_t-NPL_0)
          -0.025\frac{Spread_t-65}{100}
          +0.35\frac{BCI_t-54}{100}
        \]
        """
        s = self.state
        f = s.fiscal
        target = (
            1.0
            + 0.60 * (s.bank_car_ratio - s.baseline_bank_car_ratio) / 0.025
            - 2.00 * (s.bank_npl_ratio - s.baseline_npl_ratio)
            - 0.025 * (f.sovereign_spread_bps - s.base.spread_bps) / 100.0
            + 0.35 * (s.expectations.business_confidence_index - 54.0) / 100.0
        )
        s.banking.credit_supply_index = float(
            np.clip(
                0.88 * s.banking.credit_supply_index + 0.12 * target,
                0.55,
                1.25,
            )
        )

    def _update_banking_balance_sheet(self, is_init: bool = False) -> None:
        r"""Close the bank balance sheet from realized household/corporate flows.

        Loan stocks are the exact SFC stocks. The banking block adds lending
        income, funding costs, write-offs, retained profit and risk-weighted
        assets; its capital position feeds back through the credit-supply index.
        """
        s = self.state
        f = s.fiscal
        bank = s.banking

        bank.household_loans_bn = float(s.total_household_debt_bn)
        bank.corporate_loans_bn = float(s.total_corporate_debt_bn)
        bank.total_private_loans_bn = float(
            bank.household_loans_bn + bank.corporate_loans_bn
        )
        bank.sovereign_exposure_bn = float(0.20 * f.sovereign_debt_bn)
        bank.risk_weighted_assets_bn = float(
            0.35 * bank.household_loans_bn
            + 0.90 * bank.corporate_loans_bn
            + 0.25 * bank.sovereign_exposure_bn
        )

        hh_new_credit = float(
            s.accounting_diagnostics.get("new_household_credit_bn", 0.0)
            if not is_init
            else sum(c.new_credit_monthly_bn for c in s.cohorts.values())
        )
        corp_new_credit = float(
            s.accounting_diagnostics.get("corporate_external_financing_bn", 0.0)
            if not is_init
            else 2.2 * s.base.money
        )
        hh_repayments = float(sum(c.mortgage_amort_monthly_bn for c in s.cohorts.values()))
        corp_repayments = float(
            s.accounting_diagnostics.get("corporate_credit_repayments_bn", 0.0)
            if not is_init
            else 7.12 * s.base.money
        )
        corp_defaults = float(
            sum(
                sec.bankruptcy_rate_monthly * sec.corporate_debt_bn
                for sec in s.sectors.values()
                if sec.sector_id != SectorId.PUBLIC_SECTOR
            )
        )
        hh_defaults = float(
            s.accounting_diagnostics.get("household_credit_defaults_bn", 0.0)
            if not is_init
            else 0.0
        )

        bank.new_household_credit_bn = hh_new_credit
        bank.new_corporate_credit_bn = corp_new_credit
        bank.credit_repayments_bn = hh_repayments + corp_repayments
        bank.net_new_credit_bn = float(
            bank.new_household_credit_bn + bank.new_corporate_credit_bn - bank.credit_repayments_bn
        )

        if bank.total_private_loans_bn > 0.0:
            hh_weight = bank.household_loans_bn / bank.total_private_loans_bn
            corp_weight = 1.0 - hh_weight
            weighted_hh_rate = (
                sum(c.avg_mortgage_rate_annual * c.debt_stock_bn for c in s.cohorts.values())
                / max(1.0, s.total_household_debt_bn)
                if s.total_household_debt_bn > 0.0
                else s.avg_household_mortgage_rate
            )
            weighted_corp_rate = (
                sum(
                    sec.corporate_borrowing_rate * sec.corporate_debt_bn
                    for sec in s.sectors.values()
                    if sec.sector_id != SectorId.PUBLIC_SECTOR
                )
                / max(1.0, s.total_corporate_debt_bn)
                if s.total_corporate_debt_bn > 0.0
                else 0.045
            )
            bank.loan_yield_annual = float(0.65 * weighted_hh_rate + 0.35 * weighted_corp_rate)
        bank.funding_rate_annual = float(
            max(0.005, 0.55 * s.exogenous.ecb_rate + 0.013 + 0.020 * f.sovereign_spread_bps / 850.0)
        )
        bank.gross_interest_income_bn = float(
            bank.loan_yield_annual / 12.0 * bank.total_private_loans_bn
        )
        bank.funding_cost_bn = float(
            bank.funding_rate_annual / 12.0
            * (bank.total_private_loans_bn + bank.sovereign_exposure_bn)
        )
        bank.operating_cost_bn = float(0.00032 * bank.total_private_loans_bn)
        bank.credit_writeoffs_bn = corp_defaults + hh_defaults
        bank.writeoffs_bn = float(max(0.0, 0.0185 * s.bank_npl_stock_bn))
        sovereign_mark_bn = float(
            max(
                0.0,
                0.20
                * f.sovereign_debt_bn
                * (f.gov_interest_rate_annual - (0.025 + s.base.spread_bps / 10000.0)),
            )
            / 12.0
        )
        bank.net_bank_profit_bn = float(
            bank.gross_interest_income_bn
            - bank.funding_cost_bn
            - bank.operating_cost_bn
            - bank.writeoffs_bn
            - sovereign_mark_bn
        )
        # Keep the explicit bank equity consistent with the binding CAR law.
        # This avoids introducing a second capital ratio that could silently
        # diverge from NPL, spread and windfall-tax dynamics.
        bank.bank_equity_bn = float(s.bank_car_ratio * bank.risk_weighted_assets_bn)
        bank.dividend_payout_ratio = float(np.clip(bank.dividend_payout_ratio, 0.0, 0.95))
        bank.net_interest_margin_annual = float(
            max(-0.02, bank.loan_yield_annual - bank.funding_rate_annual)
        )
        bank.credit_demand_index = float(
            np.clip(
                0.80
                + 0.45 * (s.expectations.business_confidence_index - 50.0) / 50.0
                + 0.35 * s.monthly_gdp_bn / s.base.monthly_gdp
                - 0.55 * (s.mortgage_rate_annual - s.baseline_mortgage_rate)
                - 0.45 * (f.sovereign_spread_bps - s.base.spread_bps) / 500.0,
                0.45,
                1.45,
            )
        )

    def _update_income_distribution(self, is_init: bool = False) -> None:
        r"""Monthly disposable-income distribution diagnostics.

        Adult cohorts are approximated as lognormal populations with equal
        cohort means and bounded within-cohort dispersion:
        \[
        x_c(q)=m_c\exp(-\tfrac12\sigma_c^2+\sigma_c\Phi^{-1}(q)),\quad
        F^{-1}(q)=\min_c x_c(q)
        \]
        The Lorenz curve is integrated numerically to obtain income Gini,
        quantile shares, poverty and Palma diagnostics. These do not replace
        the exact cohort-level SFC balances.
        """
        s = self.state
        normal = NormalDist()
        adult_ids = [
            CohortId.YOUTH_PRECARIAT,
            CohortId.PRIME_WORKING,
            CohortId.HIGH_SKILL,
            CohortId.CAPITALISTS,
            CohortId.RETIREES,
        ]
        pops = []
        means = []
        sigmas = []
        for cid in adult_ids:
            coh = s.cohorts[cid]
            pop = max(1e-6, coh.population_millions)
            mean = max(0.05, coh.disposable_income / pop)
            sigma = {
                CohortId.YOUTH_PRECARIAT: 0.48,
                CohortId.PRIME_WORKING: 0.52,
                CohortId.HIGH_SKILL: 0.66,
                CohortId.CAPITALISTS: 0.88,
                CohortId.RETIREES: 0.38,
            }[cid] * (self._income_sigma_scale or 1.0)
            pops.append(pop)
            means.append(mean)
            sigmas.append(sigma)

        total_pop = float(sum(pops))
        total_income = float(sum(p * m for p, m in zip(pops, means)))
        pop_shares = [p / total_pop for p in pops]
        income_shares = [p * m / max(1e-9, total_income) for p, m in zip(pops, means)]

        def population_share_below(z: float) -> float:
            """CDF of the population mixture: the share of adults with income below z."""
            if z <= 0.0:
                return 0.0
            return sum(
                share * normal.cdf((math.log(z) - math.log(mean)) / sigma + 0.5 * sigma)
                for share, mean, sigma in zip(pop_shares, means, sigmas)
            )

        def income_share_below(z: float) -> float:
            """Share of all income received by adults with income below z."""
            if z <= 0.0:
                return 0.0
            return sum(
                share * normal.cdf((math.log(z) - math.log(mean)) / sigma - 0.5 * sigma)
                for share, mean, sigma in zip(income_shares, means, sigmas)
            )

        def quantile(q: float) -> float:
            low, high = 1e-4, 1e4
            for _ in range(48):
                mid = math.sqrt(low * high)
                low, high = (mid, high) if population_share_below(mid) < q else (low, mid)
            return math.sqrt(low * high)

        # Both axes of the Lorenz curve are exact at every income level z.
        points = [(0.0, 0.0)]
        low_z, high_z = math.log(min(means) / 60.0), math.log(max(means) * 60.0)
        for i in range(161):
            z = math.exp(low_z + (high_z - low_z) * i / 160)
            points.append((population_share_below(z), income_share_below(z)))
        points.append((1.0, 1.0))
        lorenz_area = sum(
            0.5 * (y0 + y1) * (x1 - x0) for (x0, y0), (x1, y1) in zip(points, points[1:])
        )

        # Standard Gini integral: \(G=1-2\int_0^1 L(q)dq\).
        gini_integral = 1.0 - 2.0 * lorenz_area

        median_income = quantile(0.50)
        poverty_line = 0.60 * median_income
        poverty_rate = population_share_below(poverty_line)
        bottom_50 = income_share_below(median_income)
        bottom_40 = income_share_below(quantile(0.40))
        top_10 = 1.0 - income_share_below(quantile(0.90))
        top_1 = 1.0 - income_share_below(quantile(0.99))
        palma = top_10 / max(0.05, bottom_40)

        def cohort_poverty(cid: CohortId) -> float:
            idx = adult_ids.index(cid)
            sigma = sigmas[idx]
            return normal.cdf((math.log(poverty_line) - math.log(means[idx])) / sigma + 0.5 * sigma)

        if is_init:
            # Anchor within-group dispersion to 18% relative poverty and report
            # the Gini on the 0.34 survey scale. Later moves are model-driven.
            if self._income_sigma_scale is None:
                low, high = 0.3, 2.5
                for _ in range(24):
                    self._income_sigma_scale = 0.5 * (low + high)
                    if self._poverty_at_scale(means, pop_shares, sigmas) < s.base.poverty_rate:
                        low = self._income_sigma_scale
                    else:
                        high = self._income_sigma_scale
                self._update_income_distribution(is_init=True)
                return
            self._income_gini_scale = s.base.income_gini / max(0.05, gini_integral)
        gini_integral *= self._income_gini_scale

        c2 = s.cohorts[CohortId.YOUTH_PRECARIAT]
        c3 = s.cohorts[CohortId.PRIME_WORKING]
        mortgage_stress = float(
            sum(
                coh.population_millions
                for cid, coh in s.cohorts.items()
                if cid in {CohortId.YOUTH_PRECARIAT, CohortId.PRIME_WORKING, CohortId.HIGH_SKILL}
                and coh.debt_service_to_income_ratio > 0.35
            )
            / max(0.1, sum(
                s.cohorts[cid].population_millions
                for cid in {CohortId.YOUTH_PRECARIAT, CohortId.PRIME_WORKING, CohortId.HIGH_SKILL}
            ))
        )
        dist = s.income_distribution
        dist.disposable_income_gini = float(np.clip(gini_integral, 0.15, 0.75))
        dist.wealth_gini_reference = s.net_wealth_gini
        dist.median_disposable_income_monthly_eur = 1000.0 * median_income
        dist.mean_disposable_income_monthly_eur = 1000.0 * total_income / total_pop
        dist.relative_poverty_rate = float(np.clip(poverty_rate, 0.0, 0.85))
        dist.relative_poverty_gap_pct = float(np.clip(0.10 + 0.35 * poverty_rate, 0.0, 0.65))
        dist.palma_ratio = float(np.clip(palma, 0.4, 8.0))
        dist.bottom_50_income_share = float(np.clip(bottom_50, 0.02, 0.55))
        dist.top_10_income_share = float(np.clip(top_10, 0.10, 0.70))
        dist.top_1_income_share = float(np.clip(top_1, 0.01, 0.35))
        dist.housing_cost_overburden_rate = float(
            np.clip(
                0.65 * s.youth_housing_cost_to_income
                + 0.35 * c3.debt_service_to_income_ratio,
                0.0,
                0.85,
            )
        )
        dist.mortgage_service_stress_rate = float(np.clip(mortgage_stress, 0.0, 0.85))
        dist.child_poverty_rate = float(np.clip(1.15 * poverty_rate, 0.0, 0.90))
        dist.elderly_poverty_rate = float(np.clip(cohort_poverty(CohortId.RETIREES), 0.0, 0.80))

    def _poverty_at_scale(self, means, pop_shares, base_sigmas) -> float:
        """Relative poverty of the opening mixture at the trial dispersion scale."""
        normal = NormalDist()
        sigmas = [sigma * self._income_sigma_scale for sigma in base_sigmas]

        def below(z: float) -> float:
            return sum(
                share * normal.cdf((math.log(z) - math.log(mean)) / sigma + 0.5 * sigma)
                for share, mean, sigma in zip(pop_shares, means, sigmas)
            )

        low, high = 1e-3, 1e3
        for _ in range(48):
            mid = math.sqrt(low * high)
            low, high = (mid, high) if below(mid) < 0.5 else (low, mid)
        return below(0.60 * math.sqrt(low * high))
