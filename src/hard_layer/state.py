r"""
Core State Data Structures & Spain Baseline Calibration (Section 3 & Section 3.7 SFC Upgrade v2.2).
Includes EVERY mathematical symbol and parameter defined in Sections 3.1 through 3.7.8:
- Two-Layer Unit-of-Account Discipline (Real Base-Year t=0 Constant EUR vs. Nominal Current EUR)
- Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}), Strike Disruptions (d_{strike,j,t}) & Scarcity Premiums
- Exact National Income Accounting & Partition of Unity (Active Labor, ERTE Furlough Top-Ups, Shadow, Corporate & Rental Pools)
- Two-Stage Human Capital Pipeline (H_{basic,t} -> H_t) & Closed Demographic / Mortality Matrix
- Two-Pool Unemployment Hysteresis (U_t^{ST}, U_t^{LT}), ERTE Furlough Stabilizers & Skill-Biased Labor Shares (\beta_{j,t}^{high}, \beta_{j,t}^{low_mid})
- Disaggregated Public Infrastructure Stock (K_t^{grid_rail}, K_t^{water}), SME Liquidity Defaults (\delta_{bankrupt,j,t}) & Two-Variable Housing Pipeline
- Stock-Flow Consistent (SFC) Household Balance Sheets, Rolling 12m Euribor Reset Queue (\bar{r}_{c,t}^{mort}), Closed Bequest Loop, Net Wealth Gini & Banking NPL/CAR Nexus
- Endogenous Time-Varying Leontief Matrix (\mathbf{A}_{IO,t}), Cumulative REER & Multi-Sector Trade
- Pension Actuarial Vintage (P_{avg,t}^{pension}), 14-Paycheck Pagas Extras (\Omega_{paga,m}), Tax Seasonality (\Omega_{tax,m}), Treasury Cash Account (TCA_t) & Short/Long Debt Rollover (B_t^{short}, B_t^{long})
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Dict, List, Optional
import copy


class CohortId(IntEnum):
    CHILDREN = 1            # 1. Children (0-17)
    YOUTH_PRECARIAT = 2     # 2. Youth / Precariat (18-34)
    PRIME_WORKING = 3       # 3. Prime Working Class (35-RetAge)
    HIGH_SKILL = 4          # 4. High-Skill / Managers (30-RetAge)
    CAPITALISTS = 5         # 5. Capitalists / Rentiers (Adult)
    RETIREES = 6            # 6. Retirees / Pensioners (>= RetAge)


class SectorId(IntEnum):
    ENERGY_UTILITIES = 1        # 1. Energy & Utilities
    AGRICULTURE_FOOD = 2        # 2. Agriculture & Food
    HEAVY_INDUSTRY_AUTO = 3     # 3. Heavy Industry & Auto (Tradables)
    TECH_PHARMA_SERVICES = 4    # 4. Tech, Pharma & High-Value Services
    REAL_ESTATE_CONSTR = 5      # 5. Real Estate & Construction
    TOURISM_HOSPITALITY = 6     # 6. Tourism, Hospitality & Retail
    PUBLIC_SECTOR = 7           # 7. Public Sector (Health, Ed, Admin)


@dataclass(frozen=True)
class CountryBase:
    """What is normal in the simulated country.

    The model was calibrated on Spain, so its behaviour is written as deviations
    from these levels. ``money`` and ``people`` are the size of the country next
    to Spain, for limits that are amounts rather than rates.
    """
    code: str = "es"
    money: float = 1.0
    people: float = 1.0
    monthly_gdp: float = 120.0
    unemployment: float = 0.115
    youth_unemployment: float = 0.265
    youth_unemployment_ratio: float = 2.15
    nairu_floor: float = 0.06
    nairu_ceiling: float = 0.24
    spread_bps: float = 65.0
    corporate_tax: float = 0.23
    minimum_wage_k: float = 1.134
    firing_cost: float = 20.0
    labor_tax_wedge: float = 0.497
    retirement_age: float = 65.0
    retirement_floor: float = 62.0
    extra_pay_months: tuple = (6, 11)
    public_payroll_bn: float = 8.1 + 3.7 + 1.8 + 3.3
    public_permanent: float = 3.05
    public_temporary: float = 0.68
    admin_bn: float = 3.3
    regional_bn: float = 6.6
    infrastructure_bn: float = 2.5
    research_bn: float = 1.45
    green_capex_bn: float = 1.075
    energy_support_bn: float = 0.4
    youth_hiring_bn: float = 0.3
    higher_ed_bn: float = 1.8
    health_bn: float = 8.1
    basic_ed_bn: float = 3.7
    brain_drain_thousands: float = 2.5
    immigration_thousands: float = 20.5
    fertility: float = 1.18
    youth_income: float = 1.0        # Money going to the young, next to Spain
    youth_temp_share: float = 0.24
    poverty_rate: float = 0.180
    income_gini: float = 0.340
    state_capacity: float = 0.78
    credibility: float = 0.78
    deficit_tolerance: float = 0.030
    expected_deficit_anchor: float = 0.020
    # The point where the automatic deficit surcharge starts, and where it stops.
    fiscal_rule_trigger: float = 0.035
    fiscal_rule_release: float = 0.025
    # Opening deficit that voters, partners and Brussels are used to.
    usual_deficit: float = 0.035
    green_share: float = 0.42

    @property
    def money_per_person(self) -> float:
        return self.money / self.people


@dataclass
class ExogenousState:
    r"""
    Section 3.1, 3.7.4 & 3.7.6: Exogenous World & Stochastic Shock Generator (Deterministic Math).
    - Global Commodity & Energy Index (P_t^{oil}):
      dP_t^{oil} = \vartheta (\bar{P}^{oil} - P_t^{oil})dt + \sigma_{oil} dW_t + J_t dN_t(\lambda_{jump})
    - Eurozone Business Cycle (Y_t^{EZ}, \pi_t^{EZ}) & Cumulative Price Level (P_t^{EZ}):
      P_t^{EZ} = P_{t-1}^{EZ} * (1 + \pi_t^{EZ} / 12)
    - Local Climate & Drought Index (\Omega_t^{clim}) & Water Infrastructure Mitigation (\Omega_t^{eff_damage}):
      \Omega_t^{eff_damage} = \Omega_t^{clim} * \exp(-0.85 * (K_{t-1}^{water} - K_0^{water}) / K_0^{water})
    - Supranational Central Bank (i_t^{ECB}): Inertial Taylor Rule anchored at i_0^{ECB} = 2.50% (r^* = 0.50%, \bar{\pi} = 2.00%)
    """
    # Global Oil/Energy Index P_t^{oil}
    oil_price: float = 80.0               # P_t^{oil}
    oil_price_bar: float = 80.0           # \bar{P}^{oil}
    oil_vartheta: float = 0.12            # \vartheta (mean reversion speed)
    oil_sigma: float = 3.5                # \sigma_{oil} (diffusion volatility)
    oil_jump_lambda: float = 0.04         # \lambda_{jump} (Poisson jump intensity)
    oil_jump_mean: float = 14.0           # E[J_t] (Jump size mean)
    oil_jump_std: float = 6.0             # Std[J_t] (Jump size std)
    dt: float = 1.0                       # Monthly time step dt = 1.0
    last_dW_t: float = 0.0                # Realized Wiener increment dW_t
    last_dN_t: int = 0                    # Realized Poisson counter dN_t \in {0, 1}
    last_J_t: float = 0.0                 # Realized jump magnitude J_t

    # Eurozone Business Cycle (Y_t^{EZ}, \pi_t^{EZ}) & Cumulative Price Level P_t^{EZ}
    ez_gdp: float = 100.0                 # Y_t^{EZ}
    ez_gdp_bar: float = 100.0             # \bar{Y}^{EZ} (Y_0^{EZ})
    ez_output_gap: float = 0.0            # (Y_t^{EZ} - \bar{Y}^{EZ}) / \bar{Y}^{EZ}
    ez_output_gap_lag1: float = 0.0       # Lag 1 of Eurozone output gap
    ez_inflation_annual: float = 0.020    # \pi_t^{EZ} (2.00%/yr)
    ez_inflation_lag1: float = 0.020      # \pi_{t-1}^{EZ}
    ez_inflation_target: float = 0.020    # \bar{\pi} (2.00% ECB target)
    ez_price_level: float = 1.000         # P_t^{EZ} (Cumulative Eurozone Price Index, base 1.000)
    ez_high_skill_net_wage_benchmark_k: float = 2.38  # Real Eurozone benchmark for Brain Drain M_t^{out}

    # Local Climate & Drought Index (\Omega_t^{clim}) & Mitigated Damage (\Omega_t^{eff_damage})
    climate_drought_index: float = 1.0    # \Omega_t^{clim} (1.0 = normal, <1.0 = drought)
    effective_drought_damage: float = 0.0 # \Omega_t^{eff_damage} (water-infrastructure-mitigated drought penalty)
    in_drought_regime: bool = False

    # Supranational Central Bank (i_t^{ECB}) Inertial Taylor Rule (Sec 3.7.8: i_0^{ECB} = 2.50%, r^* = 0.50%)
    ecb_rate: float = 0.025               # i_t^{ECB} (2.50%/yr)
    ecb_rate_lag1: float = 0.025          # i_{t-1}^{ECB}
    ecb_rho: float = 0.82                 # \rho_{ecb}
    ecb_r_star: float = 0.005             # r^* (0.50% real neutral rate)
    ecb_phi_pi: float = 1.50              # \phi_\pi
    ecb_phi_y: float = 0.50               # \phi_y
    ecb_omega_dom: float = 0.10           # \omega_{dom} \approx 0.10


@dataclass
class CohortState:
    r"""
    Section 3.2, 3.7.1, 3.7.2 & 3.7.5: Socio-Generational Cohort State (c in {1..6}).
    - Strict Partition of Unity ownership shares: \sigma_c^{corp}, \sigma_c^{rent}
    - Stock-Flow Consistent Balance Sheets: W_{c,t}^{fin}, W_{c,t}^{house}, D_{c,t}
    - Rolling 12-Month Euribor Mortgage Reset Queue (\bar{r}_{c,t}^{mort})
    - Closed Intergenerational Bequest Loop (\beta_c^{beq}) & Household Default Rate (\delta_{default,c,t})
    - Consumption Function with Stock-Flow Wealth Effect:
      C_{c,t}^{nom} = MPC_c^{YD} * YD_{c,t} + (MPC_c^{W} / 12) * max(0, W_{c,t-1}^{fin} + W_{c,t-1}^{house} - D_{c,t-1})
    - Cold Progression (Progresividad en Frio):
      \tau_{IRPF,c,t}^{eff} = \tau_{IRPF,c,0}^{stat} + \zeta_{drag,c} * \ln((W_{c,t}/W_{c,0}) / I_t^{brackets})
    """
    cohort_id: CohortId
    name: str
    population_millions: float            # N_{c,t}
    baseline_population_millions: float = 1.0  # N_{c,0}
    lfpr: float = 0.0                     # LFPR_c (Labor Force Participation Rate)

    # Consumption & Tax Parameters
    mpc: float = 0.75                     # MPC_c^{YD} (Marginal Propensity to Consume out of YD)
    mpc_wealth_annual: float = 0.015      # MPC_c^{W} (Annual wealth effect propensity)
    irpf_statutory_base: float = 0.15     # \tau_{IRPF,c,0}^{stat}
    irpf_effective_rate: float = 0.15     # \tau_{IRPF,c,t}^{eff}
    fiscal_drag_zeta: float = 0.035       # \zeta_{drag,c} \approx 0.035

    # Partition of Unity Ownership Shares (\sum_{c=2}^6 \sigma_c = 1.00) & Bequest Shares (\sum_{c=2}^5 \beta_c^{beq} = 1.00)
    sigma_corp: float = 0.0               # \sigma_c^{corp}
    sigma_rent: float = 0.0               # \sigma_c^{rent}
    bequest_share: float = 0.0            # \beta_c^{beq} \in [0.04, 0.24, 0.27, 0.45] for c \in {2, 3, 4, 5}

    # Stock-Flow Consistent (SFC) Household Balance Sheet Stocks (Nominal EUR Bn, Sec 3.7.5 & 3.7.8)
    financial_wealth_bn: float = 0.0      # W_{c,t}^{fin} (Bank deposits & financial assets)
    housing_wealth_bn: float = 0.0        # W_{c,t}^{house} (Residential property wealth)
    baseline_housing_wealth_bn: float = 0.0  # W_{c,0}^{house}
    debt_stock_bn: float = 0.0            # D_{c,t} (Household mortgage debt stock, sum D_0^{hh} = 660.0 Bn)
    baseline_debt_stock_bn: float = 0.0   # D_{c,0}
    variable_rate_share: float = 0.55     # \theta_{var} (Share of mortgage debt resetting to 12m Euribor)
    avg_mortgage_rate_annual: float = 0.0375  # \bar{r}_{c,t}^{mort} (Rolling 12m Euribor reset queue rate)
    mortgage_amort_monthly_bn: float = 0.0  # \mu_{amort} * D_{c,t-1}
    new_credit_monthly_bn: float = 0.0    # NewCredit_{c,t}
    default_rate_monthly: float = 0.0005  # \delta_{default,c,t} (Household mortgage default rate)
    bequest_fin_received_bn: float = 0.0  # \beta_c^{beq} (1 - \tau_{inherit}\eta_{reg}) EstateFin_t
    bequest_house_received_bn: float = 0.0  # \beta_c^{beq} (1 - \tau_{inherit}\eta_{reg}) EstateHouse_t
    net_wealth_bn: float = 0.0            # NW_{c,t} = W_{c,t}^{fin} + W_{c,t}^{house} - D_{c,t}

    # Consumption basket weights \omega_{c,j} across Sectors 1..6 + \omega_{c,rent} (sum = 1.0)
    basket_weights: Dict[int, float] = field(default_factory=dict)
    rent_basket_weight: float = 0.0       # \omega_{c,rent}

    # Exact Monthly Nominal Income & Expenditure Flows (Current EUR Bn / month)
    gross_wage_income: float = 0.0        # WageIncome_{c,t}
    corporate_dividend_income: float = 0.0  # Distributed corporate profits \sigma_c^{corp} * \Pi_{corp,t}^{dist}
    rental_income: float = 0.0            # Distributed housing rent \sigma_c^{rent} * R_{housing,t}^{pool}
    deposit_interest_income: float = 0.0  # (r_t^{dep} / 12) * W_{c,t-1}^{fin}
    gross_capital_rent_income: float = 0.0  # Total non-wage capital + rental + deposit income
    public_transfers: float = 0.0         # Transfers_{c,t} (incl. ERTE furlough benefits & 14-pay pensions)
    debt_service: float = 0.0             # DebtService_{c,t} = (\bar{r}_{c,t-1}^{mort} / 12) * D_{c,t-1}
    debt_service_to_income_ratio: float = 0.0  # DebtService_{c,t} / max(1e-6, YD_{c,t} + DebtService_{c,t})
    disposable_income: float = 0.0        # YD_{c,t} (Nominal)
    baseline_nominal_yd: float = 1.0      # YD_{c,0}
    baseline_wage_per_capita_k: float = 1.0  # W_{c,0}
    consumption: float = 0.0              # C_{c,t}^{nom} (Nominal consumption expenditure)
    real_consumption: float = 0.0         # C_{c,t}^{real} (Real consumption in t=0 constant EUR)
    savings: float = 0.0                  # S_{c,t} = YD_{c,t} - C_{c,t}^{nom}

    # Per-Capita Cohort Metrics (EUR / month or EUR / year per person in cohort c)
    per_capita_wage_monthly_eur: float = 0.0
    per_capita_cap_rent_monthly_eur: float = 0.0
    per_capita_transfers_monthly_eur: float = 0.0
    per_capita_debt_service_monthly_eur: float = 0.0
    per_capita_disposable_monthly_eur: float = 0.0
    per_capita_disposable_annual_eur: float = 0.0
    per_capita_consumption_monthly_eur: float = 0.0
    per_capita_savings_monthly_eur: float = 0.0
    per_capita_debt_stock_eur: float = 0.0
    per_capita_financial_wealth_eur: float = 0.0
    per_capita_net_wealth_eur: float = 0.0

    # Cohort-Specific CPI (\pi_{c,t}), Cumulative Price Index (P_{c,t}) & Welfare / Polling
    cohort_cpi_annual: float = 0.020      # \pi_{c,t}
    cohort_price_index: float = 1.000     # Cumulative cohort CPI deflator P_{c,t} (base 1.000)
    real_disposable_income_index: float = 100.0
    per_capita_real_disposable_index: float = 100.0
    baseline_real_yd: float = 1.0
    baseline_per_capita_real_yd: float = 1.0
    approval_rating: float = 50.0         # Disaggregated CIS approval (%)
    living_standard_reference: float = 100.0  # Real income that this group has grown used to


@dataclass
class SectorState:
    r"""
    Section 3.3, 3.4, 3.5 & 3.7: Production Sector, Inventories, ERTE, Skill-Biased Labor, Corporate Debt & Trade.
    - Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}), Sales (X_{j,t}^{sales}) & Strike Disruption (d_{strike,j,t})
    - Real Value Added: Y_{j,t}^{real} = v_{j,t} * X_{j,t}^{real}
    - Nominal Value Added: Y_{j,t}^{nom} = P_{j,t} * Y_{j,t}^{real}
    - Skill-Biased Labor Shares: \beta_{j,t}^{high}, \beta_{j,t}^{low_mid}
    - ERTE Furlough Pool (L_{j,t}^{ERTE}) & Cost-Minimizing Target Labor Demand (L_{j,t}^{target})
    - Congestion-Adjusted Effective TFP (A_{j,t}^{eff}), Corporate Debt (D_{j,t}^{corp}) & SME Bankruptcy (\delta_{bankrupt,j,t})
    - Tobin's-q Capital Accumulation: q_{j,t} = MRPK_{j,t} / UCC_{j,t}
    - Cumulative REER & Multi-Sector Trade: REER_{j,t} = P_{j,t} / P_t^{EZ}
    """
    sector_id: SectorId
    name: str
    alpha_k: float                        # \alpha_j (Capital elasticity)
    beta_l: float                         # \beta_j (Total labor elasticity = \beta_{j,t}^{high} + \beta_{j,t}^{low_mid})
    beta_high_0: float = 0.12             # \beta_{j,0}^{high} (Baseline high-skill labor elasticity)
    beta_high_t: float = 0.12             # \beta_{j,t}^{high}
    beta_low_mid_t: float = 0.30          # \beta_{j,t}^{low_mid} = \beta_j - \beta_{j,t}^{high}
    xi_tech: float = 0.08                 # \xi_{tech,j} (Skill-biased automation sensitivity)
    # Energy elasticity is exactly (1 - \alpha_j - \beta_j)

    tfp_a: float = 1.0                    # A_{j,t} (Raw Total Factor Productivity)
    tfp_a_lag1: float = 1.0               # A_{j,t-1}
    effective_tfp_a: float = 1.0          # A_{j,t}^{eff} (Infrastructure congestion-adjusted TFP, Sec 3.7.4.A)
    effective_tfp_a_lag1: float = 1.0     # A_{j,t-1}^{eff}
    baseline_tfp_a: float = 1.0           # A_{j,0}
    capital_k: float = 100.0              # K_{j,t} (Real Capital stock EUR Bn)
    capital_k_lag1: float = 100.0         # K_{j,t-1}
    baseline_capital_k: float = 100.0     # K_{j,0}
    human_capital_h: float = 1.0          # H_{j,t} (Sectoral Human Capital index)
    depreciation_delta: float = 0.0045    # \delta_j (Monthly physical depreciation rate)
    value_added_share_v: float = 0.80     # v_{j,t} = 1 - \sum_i a_{i,j,t} (Time-varying Leontief VA share)
    baseline_value_added_share_v: float = 0.80  # v_{j,0}

    # Three-Tier Labor Market L_{j,t}, ERTE Furlough Pool & Beveridge Vacancies (Millions of workers)
    labor_indefinidos: float = 1.0        # Permanent active contracts (protected by \Phi_{fire})
    labor_temporales: float = 0.5         # Temporary active contracts
    labor_shadow: float = 0.1             # Shadow / Informal workers
    labor_erte: float = 0.0               # L_{j,t}^{ERTE} (Furloughed permanent workers on ERTE)
    strike_disruption: float = 0.0        # d_{strike,j,t} \in [0, 0.35] (Union strike disruption fraction)
    baseline_total_labor: float = 1.6     # L_{j,0}
    target_labor_demand: float = 1.6      # L_{j,t}^{target}
    vacancies: float = 0.0                # V_{j,t} = max(0, L_{j,t}^{target} - L_{j,t-1})
    monthly_hires: float = 0.0            # H_{j,t}^{hires}
    monthly_layoffs: float = 0.0          # Layoffs_{j,t}
    wage_elasticity_sigma_l: float = 0.32 # \sigma_{L,j} \in [0.25, 0.45]

    # Wages & Pricing
    monthly_wage_indef: float = 2.5       # Gross monthly wage per Indefinido (EUR k)
    monthly_wage_temp: float = 1.8        # Gross monthly wage per Temporal (EUR k)
    monthly_wage_shadow: float = 1.2      # Monthly wage per Shadow worker (EUR k)
    avg_wage_w: float = 2.0               # Composite sectoral wage W_{j,t}
    avg_wage_w_lag1: float = 2.0          # W_{j,t-1} (for \Delta \ln W_{j,t})
    baseline_unit_labor_cost_real: float = 2.0  # W_{j,0}(1 + \tau_{SS,e,0})

    vat_rate: float = 0.21                # \tau_{VAT,j,t}
    vat_rate_lag1: float = 0.21           # \tau_{VAT,j,t-1} (for \Delta \tau_{VAT,j})
    risk_premium: float = 0.015           # premium_{j,0}
    corporate_borrowing_rate: float = 0.045  # r_{j,t}^{corp} = i_t^{ECB} + \chi_t * Spread_t + premium_{j,0} + 1.80 * (NPL_Ratio_t - NPL_Ratio_0)
    baseline_corp_borrowing_rate: float = 0.045  # r_{j,0}^{corp}

    # Corporate Debt Stock (D_{j,t}^{corp}), Cash Flow Margin & SME Insolvency (Sec 3.7.4.B & 3.7.8)
    corporate_debt_bn: float = 100.0      # D_{j,t}^{corp} (Nominal EUR Bn, sum D_0^{corp} = 890.0 Bn)
    baseline_corporate_debt_bn: float = 100.0  # D_{j,0}^{corp}
    cash_flow_margin: float = 0.12        # CashFlowMargin_{j,t} = (\Pi_{j,t}^{corp} - (r_{j,t}^{corp}/12)*D_{j,t-1}^{corp}) / Y_{j,t}^{nom}
    survival_margin_threshold: float = 0.04  # \underline{m}_j \approx 0.04
    bankruptcy_rate_monthly: float = 0.0008  # \delta_{bankrupt,j,t} \in [0.0, 0.015] (baseline 0.08%/m)

    # Tobin's-q Investment Parameters & State (Sec 3.7.4)
    mrpk_annual: float = 0.08             # MRPK_{j,t} (Annualized After-Tax Marginal Revenue Product of Capital)
    user_cost_of_capital: float = 0.08    # UCC_{j,t} (Annualized Real User Cost of Capital)
    tobins_q: float = 1.00                # q_{j,t} = MRPK_{j,t} / UCC_{j,t}
    capital_calibration_scale: float = 1.0  # Internal steady-state MRPK/UCC normalization factor

    # Physical Inventories (INV_{j,t}), Order Backlogs (BKL_{j,t}) & Scarcity Premium (Sec 3.7.1.A-B & 3.7.8)
    inventory_months_target_nu: float = 0.5  # \nu_{inv,j} \in [0.5, 0.8, 1.2, 0.0, 1.5, 0.3, 0.0] months
    inventory_target_star: float = 0.0    # INV_{j,t}^* = \nu_{inv,j} * E_t[X_{j,t+1}^{demand}]
    inventory_stock_real: float = 0.0     # INV_{j,t} (Physical inventory stock in base-year constant EUR Bn)
    inventory_change_real: float = 0.0    # \Delta INV_{j,t} = INV_{j,t} - INV_{j,t-1}
    order_backlog_real: float = 0.0       # BKL_{j,t} (Unfilled order backlog in constant EUR Bn)
    expected_gross_demand_x: float = 0.0  # E_t[X_{j,t+1}^{demand}]
    planned_gross_output_x: float = 0.0   # X_{j,t}^{planned}
    effective_potential_gross_x: float = 0.0  # X_{j,t}^{pot_eff} = (1 - d_{strike,j,t}) * X_{j,t}^{pot}
    real_sales_x: float = 0.0             # X_{j,t}^{sales}
    scarcity_premium_psi_inv: float = 0.04  # \psi_{inv,j}
    inventory_scarcity_premium: float = 0.0  # ScarcityPremium_{j,t}

    # Phillips Curve Parameters (\lambda_j, \gamma_j, \psi_j, \kappa_j)
    phillips_lambda: float = 0.80         # \lambda_j
    phillips_gamma: float = 0.30          # \gamma_j
    phillips_psi: float = 0.15            # \psi_j
    phillips_kappa: float = 0.18          # \kappa_j

    # Exact Log-Difference Phillips Curve Inputs
    delta_ln_w: float = 0.026             # \Delta \ln W_{j,t} (annualized rate)
    delta_ln_a: float = 0.006             # \Delta \ln A_{j,t}^{eff} (annualized rate)
    delta_tau_vat: float = 0.0            # \Delta \tau_{VAT,j}
    consumer_tax_wedge: float = 0.0       # Shelf-price effect of all VAT changes since t=0
    recent_vat_changes: List[float] = field(default_factory=lambda: [0.0] * 12)

    # Real & Nominal Monthly Outputs, Gross Output, Value Added & Prices
    potential_gross_output_x: float = 0.0 # X_{j,t}^{pot} (Real potential gross output)
    gross_output_demand_x: float = 0.0    # X_{j,t}^{demand} (Leontief gross demand)
    actual_gross_output_x: float = 0.0    # X_{j,t}^{real} (Real actual gross output)
    baseline_gross_output_x: float = 1.0  # X_{j,0}^{real}
    potential_output: float = 0.0         # Y_{j,t}^{pot} = v_{j,t} * X_{j,t}^{pot} (Real potential value added)
    actual_output: float = 0.0            # Y_{j,t}^{real} = v_{j,t} * X_{j,t}^{real} (Real actual value added)
    baseline_real_output: float = 1.0     # Y_{j,0}^{real}
    nominal_output: float = 0.0           # Y_{j,t}^{nom} = P_{j,t} * Y_{j,t}^{real} (Nominal value added)
    output_gap: float = 0.0               # (Y_{j,t}^{real} - Y_{j,t}^{pot}) / Y_{j,t}^{pot}
    energy_input_e: float = 1.0           # E_{j,t}

    # Sectoral Price Level P_{j,t} (base 1.000 and index 100.0) & REER_{j,t}
    price_level_p: float = 1.000          # P_{j,t} (base 1.000)
    price_index: float = 100.0            # 100.0 * P_{j,t}
    reer: float = 1.000                   # REER_{j,t} = P_{j,t} / P_t^{EZ}
    inflation_monthly: float = 0.00167    # \pi_{j,t} / 12
    inflation_annual: float = 0.020       # \pi_{j,t}

    # Real Final Demand Components (Constant t=0 EUR Bn / month)
    consumption_demand_monthly: float = 0.0  # \sum_c \omega_{c,j} (C_{c,t}^{nom} / P_{j,t})
    investment_monthly: float = 0.0       # I_{j,t}^{real} (Own-sector real gross capital formation)
    investment_demand_by_origin: float = 0.0  # I_{j,t}^{real,by_origin} supplied by sector j
    gov_purchases_monthly: float = 0.0    # G_{j,t}^{real}
    exports_real_monthly: float = 0.0     # EX_{j,t}^{real}
    imports_real_monthly: float = 0.0     # IM_{j,t}^{real}
    capacity_import_leakage: float = 0.0  # CapacityLeakage_{j,t}
    net_exports_monthly: float = 0.0      # NX_{j,t}^{real} = EX_{j,t}^{real} - IM_{j,t}^{real}
    intermediate_demand_monthly: float = 0.0  # (\mathbf{A}_{IO,t} X_t^{real})_j
    baseline_domestic_demand_real: float = 1.0  # D_{j,0}^{dom,real}

    # Trade Elasticity Parameters (Sec 3.7.6)
    baseline_exports_real: float = 0.0    # EX_{j,0}^{real}
    baseline_imports_real: float = 0.0    # IM_{j,0}^{real}
    trade_income_elasticity_ex: float = 1.2  # \eta_{Y,j}
    trade_income_elasticity_im: float = 1.1  # \eta_{M,j}
    trade_price_elasticity_ex: float = 0.85  # \epsilon_{X,j}
    trade_price_elasticity_im: float = 0.75  # \epsilon_{M,j}

    # Nominal Income Decomposition (Current EUR Bn / month, Sec 3.7.1.D)
    formal_labor_cost_nom: float = 0.0    # LaborCost_{j,t}^{formal} (incl. employer SS & 15% ERTE top-up)
    erte_employer_topup_nom: float = 0.0  # 0.15 * W_{j,t}^{indef} * L_{j,t}^{ERTE}
    shadow_income_nom: float = 0.0        # Y_{j,t}^{shadow} = W_{j,t}^{shad} * L_{j,t}^{shad}
    operating_surplus_nom: float = 0.0    # \Pi_{j,t}^{corp} (or \Pi_{5,t}^{total} in Sector 5)
    housing_rental_pool_nom: float = 0.0  # R_{housing,t}^{pool} (Sector 5 only)

    # Per-Worker Sectoral Metrics (EUR / year or EUR / worker in sector j)
    output_per_worker_annual_eur: float = 0.0
    capital_per_worker_eur: float = 0.0

    @property
    def energy_elasticity(self) -> float:
        return 1.0 - self.alpha_k - self.beta_l

    @property
    def formal_labor(self) -> float:
        """L_{j,t}^{formal} = Active Indefinidos + Active Temporales."""
        return self.labor_indefinidos + self.labor_temporales

    @property
    def total_labor(self) -> float:
        """L_{j,t} = Active Indefinidos + Active Temporales + Shadow."""
        return self.labor_indefinidos + self.labor_temporales + self.labor_shadow

    @property
    def total_effective_labor(self) -> float:
        return self.labor_indefinidos + 0.92 * self.labor_temporales + 0.78 * self.labor_shadow

    @property
    def shadow_share(self) -> float:
        r"""\theta_{shadow,j,t}"""
        return self.labor_shadow / max(1e-6, self.total_labor)

    @property
    def temp_share_formal(self) -> float:
        return self.labor_temporales / max(1e-6, self.formal_labor)


@dataclass
class FiscalState:
    r"""
    Section 3.6 & 3.7.7: Non-Zero-Sum Fiscal Accounting, Pension Vintage, Intra-Year Seasonality, TCA & Short/Long Debt Rollover.
    - Bucket 1: SS Balance_t = Payroll Taxes(\tau_{SS} * W_t L_t^{formal})
                               - Pensions_t(Vintage P_{avg,t}^{pension}, Pagas Extras \Omega_{paga,m}, N_{6,t})
                               - Unemployment Benefits_t - ERTE Benefits_t(0.70 * W^{indef} L^{ERTE})
    - Bucket 2: Real Baseline Spending Targets G_{k,t}^{real} (in constant t=0 EUR Bn),
      Inheritance Tax (\tau_{inherit,t}), Banking Windfall Tax (\tau_{bank_windfall,t}),
      Water Infrastructure Share (\theta_{water,t}), and Emergency ERTE Decree (\mathbb{I}_{ERTE,t}).
    - Intra-Year Seasonality (\Omega_{paga,m}, \Omega_{tax,m}), Treasury Cash Account (TCA_t),
      Short-Term T-Bills (Letras del Tesoro B_t^{short}, \phi_{short} = 1/9) & Long-Term Bonds (Bonos B_t^{long}, \phi_{long} = 1/96).
    """
    # Bucket 1: Social Security, Pension Actuarial Vintage & La Hucha de las Pensiones (Sec 3.7.7.A & 3.7.8)
    payroll_tax_rate_ss: float = 0.312        # \tau_{SS} (total payroll tax rate)
    payroll_tax_employee_share: float = 0.22  # Share of \tau_{SS} paid by worker (\tau_{SS,w} = share * \tau_{SS})
    pension_reserve_fund_bn: float = 22.0     # Hucha_0 = 22.0 Bn EUR (La Hucha de las Pensiones, Sec 3.7.8)
    monthly_pension_per_retiree_k: float = 1.45  # P_{avg,0}^{pension} = 1,450 EUR/m (14 pays, Sec 3.7.8)
    real_base_pension_per_retiree_k: float = 1.45  # Real base monthly pension per retiree (t=0 EUR k)
    min_pension_per_retiree_k: float = 0.98   # P_{min,t}^{pension} (Minimum statutory pension floor EUR k/m)
    new_retiree_pension_k: float = 1.48       # P_{new,t}^{pension} (Entry pension for new retirees Flow_{345 -> 6,t})
    pension_replacement_rate_rho: float = 0.78  # \rho_{replace,t} (Baseline 0.78 of average formal wage \bar{W}_t^{formal})
    pension_sustainability_factor_psi: float = 1.00  # \Psi_{sustain,t} (Legislated Sustainability Factor)
    historical_scarring_index: float = 0.12   # \bar{\theta}_{scar,t} (Historical shadow/unemployment scarring)
    monthly_unemp_benefit_k: float = 0.95     # Nominal unemployment benefit per unemployed worker (EUR k)
    real_base_unemp_benefit_k: float = 0.95   # Real base unemployment benefit (t=0 EUR k)
    retirement_age: float = 65.0              # Statutory Retirement Age RetAge_t (baseline 65.0, [62.0, 68.0])
    cpi_pension_indexation: bool = True       # CPI Indexation toggle
    erte_Controls_active: bool = False        # Legacy alias
    erte_decree_active: bool = False          # \mathbb{I}_{ERTE,t} \in {0, 1} (Emergency ERTE Furlough Decree)

    ss_monthly_revenue_bn: float = 0.0        # Payroll Taxes(\tau_{SS} * W_t L_t^{formal})
    ss_monthly_pensions_bn: float = 0.0       # Pensions_t(\Omega_{paga,m} * P_{avg,t}^{pension} * N_{6,t})
    ss_monthly_unemp_bn: float = 0.0          # Unemployment Benefits_t + ERTE Social Security Benefits (70% wage)
    ss_monthly_erte_benefit_bn: float = 0.0   # 0.70 * \sum_j W_{j,t}^{indef} L_{j,t}^{ERTE}
    ss_monthly_balance_bn: float = 0.0        # SS Balance_t
    ss_budget_transfer_bn: float = 0.0        # Explicit transfer from General State Budget when Hucha == 0

    # Bucket 2: General State Budget (PGE) Tax Levers, Bequest & Bank Windfall Taxes (Sec 3.7.5 & 3.7.7)
    corporate_tax_rate: float = 0.23          # \tau_K (Corporate Tax)
    corporate_retained_earnings_share: float = 0.22  # \phi_{retain} = 0.22
    corporate_rd_tax_credit_bn: float = 0.25  # Real corporate tax credits for R&D innovation (A_{j,t})
    wealth_tax_rate: float = 0.005            # \tau_{wealth} (Wealth Tax on Cohort 5)
    inheritance_tax_rate: float = 0.085       # \tau_{inherit,t} (Inheritance Tax on EstateFin_t + EstateHouse_t, Sec 3.7.5.B)
    inheritance_tax_revenue_bn: float = 0.0   # Tax_{inherit,t} = \tau_{inherit,t} * \eta_{reg,t} * (EstateFin_t + EstateHouse_t)
    bank_windfall_tax_rate: float = 0.000     # \tau_{bank_windfall,t} (Banking Windfall Tax eroding CAR_t, Sec 3.7.5.C)
    bank_windfall_tax_revenue_bn: float = 0.0 # Revenue collected from \tau_{bank_windfall,t}
    vat_general: float = 0.21                 # General VAT (21%) - Sectors 1, 3, 4
    vat_reduced: float = 0.10                 # Reduced VAT (10%) - Sectors 5, 6
    vat_super_reduced: float = 0.04           # Super-Reduced VAT (4%) - Sector 2
    minimum_wage_smi_k: float = 1.134         # Statutory Minimum Wage SMI (Nominal EUR k / month)
    real_minimum_wage_smi_k: float = 1.134    # Real baseline SMI (t=0 EUR k / month)
    firing_cost_indef_months: float = 20.0    # \Phi_{fire} (Severance/firing costs on Indefinidos)
    irpf_bracket_indexation_factor: float = 1.000  # I_t^{brackets} (Cumulative bracket indexation factor)
    auto_index_irpf_brackets: bool = True     # Neutral BGP baseline updates I_t^{brackets} with CPI
    automatic_fiscal_surcharge_gdp: float = 0.0  # EU-style stability-rule surcharge (annual % of GDP)
    automatic_fiscal_surcharge_revenue_bn: float = 0.0  # Monthly cash yield of the stability surcharge

    # Bucket 2: Real Monthly Spending Levers G_{k,t}^{real} (Constant t=0 EUR Bn / month)
    spend_healthcare_bn: float = 8.1          # Real Healthcare target G_{health,t}^{real}
    baseline_spend_healthcare_bn: float = 8.1 # G_{health,0}^{real}
    spend_basic_ed_bn: float = 3.7            # Real Basic Education (0-17) target G_{basic_ed,t}^{real}
    baseline_spend_basic_ed_bn: float = 3.7   # G_{basic_ed,0}^{real}
    spend_higher_ed_fp_bn: float = 1.8        # Real Higher Ed / FP (Vocational Training) target G_{fp_uni,t}^{real}
    baseline_spend_higher_ed_fp_bn: float = 1.8  # G_{fp_uni,0}^{real}
    spend_rd_subsidies_bn: float = 1.2        # Real R&D Subsidies target
    spend_infrastructure_bn: float = 2.5      # Real Public Infrastructure target G_{infra,t}^{real}
    water_infra_share_theta: float = 0.20     # \theta_{water,t} (Share of G_{infra,t}^{real} allocated to K_t^{water}, baseline 0.20)
    spend_energy_subsidies_bn: float = 0.4    # Real Energy Subsidies target
    spend_youth_hiring_bn: float = 0.3        # Real Youth Hiring Subsidies target
    youth_hiring_reference_bn: float = 0.3    # Slow reference: hiring support moves the level of jobs
    minimum_wage_reference_k: float = 1.134   # Slow reference for the real minimum wage
    structural_collection_gap: float = 0.130  # Statutory tax that is never collected
    spend_public_admin_bn: float = 3.3        # Real Public Administration target (drives \Xi_t)
    spend_regional_transfers_bn: float = 6.6  # Real Financiacion Autonomica target

    # Territorial Execution, Administrative State Capacity & Banking Nexus (\chi_t)
    regional_execution_multiplier: float = 0.95  # \eta_{reg,t} \in [0.65, 1.15]
    state_capacity_xi: float = 0.78              # \Xi_t \in [0.30, 1.00]
    spread_corp_passthrough_chi: float = 0.655   # \chi_t = 0.65 + 0.85 * (Spread_t / Spread_{max})^2 + 2.50 * max(0, 0.105 - CAR_t)

    # Intra-Year Seasonality, Treasury Cash Account (TCA_t) & Short/Long Sovereign Debt (Sec 3.7.7.B & 3.7.8)
    calendar_month: int = 1                   # m = ((t - 1) mod 12) + 1 \in {1..12}
    paga_extra_multiplier_omega: float = 1.0  # \Omega_{paga,m} (1.714 in June/Nov, 0.857 other months)
    tax_seasonality_omega: float = 1.0        # \Omega_{tax,m} (Peaks in Jan/Apr/Jul/Oct & Jun/Nov; mean 1.000)
    enable_intra_year_seasonality: bool = True  # Toggle for 14-paycheck & quarterly tax seasonality
    treasury_cash_account_bn: float = 35.0    # TCA_t (Treasury Cash Account EUR Bn, TCA_0 = 35.0 Bn)
    treasury_cash_min_buffer_bn: float = 25.0 # TCA_{min} = 25.0 Bn EUR statutory liquidity buffer
    treasury_cash_pre_auction_bn: float = 35.0  # TCA_t^{pre}
    sovereign_debt_short_letras_bn: float = 140.0  # B_t^{short} (Short-Term Letras del Tesoro, 140.0 Bn at t=0)
    sovereign_debt_long_bonos_bn: float = 1380.0   # B_t^{long} (Long-Term Bonos/Obligaciones, 1,380.0 Bn at t=0)
    sovereign_debt_bn: float = 1520.0         # B_t = B_t^{long} + B_t^{short} (1,520.0 Bn EUR, 105.6% GDP at t=0)
    short_debt_rollover_phi: float = 1.0 / 9.0   # \phi_{short} = 1/9 per month
    long_debt_rollover_phi: float = 1.0 / 96.0   # \phi_{long} = 1/96 per month
    emergency_letras_auction_bn: float = 0.0  # \Delta B_t^{short} issued when TCA_t^{pre} < TCA_{min}
    debt_to_gdp_target_bar: float = 0.95      # \bar{b} (Debt-to-GDP threshold)
    # Calibrated after the debt/TCA and income identities were corrected. The
    # earlier 1.80/6.80 combination turned a routine 4%-of-GDP deficit into a
    # self-fulfilling 850bp crisis and a debt-deflation spiral in most seeds.
    spread_theta_1: float = 1.50              # \theta_1 (Debt/GDP weight)
    spread_theta_2: float = 7.0              # \theta_2 (Expected Deficit/GDP weight)
    spread_theta_3: float = 0.28052            # \theta_3 (Credibility weight, re-solved for Spread_0 = 65 bps)
    sovereign_spread_bps: float = 65.0        # Spread_t in basis points (65 bps at t=0)
    spread_max_bps: float = 850.0             # Spread_{max} = 850 bps
    gov_interest_rate_annual: float = 0.0315  # Spot marginal yield r_t^{gov} = i_t^{ECB} + Spread_t (3.15% at t=0)
    avg_debt_coupon_rate: float = 0.0285      # \bar{r}_t^{debt} (2.85% at t=0 -> 3.61 Bn/m interest service)
    debt_rollover_rate_phi: float = 1.0 / 90.0  # Effective weighted rollover rate
    monthly_gross_issuance_bn: float = 29.93  # GrossIssuance_t (Short Letras + Long Bonos rollover + Deficit)

    # Monthly Nominal Fiscal Accounting Outcomes (Current EUR Bn / month)
    total_tax_revenue_bn: float = 0.0         # Structural monthly tax revenue (deseasonalized)
    seasonal_tax_revenue_bn: float = 0.0      # Cash tax collection incorporating \Omega_{tax,m}
    primary_expenditure_bn: float = 0.0       # Structural nominal primary expenditure G_t^{nom}
    seasonal_primary_expenditure_bn: float = 0.0  # Cash primary expenditure incorporating \Omega_{paga,m}
    real_primary_expenditure_bn: float = 0.0  # Real primary expenditure G_t^{real}
    government_expenditure_deflator: float = 1.0  # Explicit real-to-nominal conversion for fiscal cash flows
    primary_deficit_bn: float = 0.0           # Structural PrimaryDeficit_t^{nom}
    seasonal_primary_deficit_bn: float = 0.0  # Cash PrimaryDeficit_{t,seasonal}^{nom}
    debt_interest_service_bn: float = 3.61    # InterestService_t^{nom} = (\bar{r}_t^{debt} / 12) * B_{t-1}
    total_fiscal_deficit_bn: float = 0.0      # Structural TotalDeficit_t^{nom}
    seasonal_total_deficit_bn: float = 0.0    # Cash TotalDeficit_{t,seasonal}^{nom}
    primary_balance_gdp: float = -0.02        # (Revenue - primary spending)/nominal GDP
    structural_balance_gdp: float = -0.02     # Balance excluding temporary stability surcharge
    cyclically_adjusted_balance_gdp: float = -0.02  # CAB after output-gap elasticities
    output_gap_gdp: float = 0.0               # Weighted sectoral output gap used by fiscal rules

    # Bailout / Troika & Constitutional Prorogation Flags
    consecutive_months_above_550bps: int = 0
    troika_memorandum_active: bool = False
    budget_prorogued: bool = False

    @property
    def tau_ss_worker(self) -> float:
        r"""\tau_{SS,w}: Worker's employee social security contribution rate."""
        return self.payroll_tax_rate_ss * self.payroll_tax_employee_share

    @property
    def tau_ss_employer(self) -> float:
        r"""\tau_{SS,e}: Employer's social security contribution rate."""
        return self.payroll_tax_rate_ss * (1.0 - self.payroll_tax_employee_share)


@dataclass
class ExpectationsState:
    """Section 3.5 & 3.7.8: Forward-Looking Expectations (Lucas Critique) & Institutional Credibility."""
    expected_inflation_12m: float = 0.020     # E_t[\pi_{t+12}] (2.00%/yr baseline)
    expected_deficit_gdp_12m: float = 0.020   # E_t[Deficit_{t+12} / Y_t]
    institutional_credibility: float = 0.78   # Credibility_t \in [0, 1]
    business_confidence_index: float = 54.0   # Business Confidence Index (0..100)


@dataclass
class IncomeDistributionState:
    """Monthly household income distribution diagnostics computed from the six cohorts.

    Within-cohort inequality uses a bounded lognormal approximation. The
    measures are diagnostics and never feed back into the exact cohort-level
    SFC accounting, which remains closed at cohort resolution.
    """
    disposable_income_gini: float = 0.34
    wealth_gini_reference: float = 0.585
    median_disposable_income_monthly_eur: float = 1500.0
    mean_disposable_income_monthly_eur: float = 1650.0
    relative_poverty_rate: float = 0.18
    relative_poverty_gap_pct: float = 0.22
    palma_ratio: float = 1.35
    bottom_50_income_share: float = 0.24
    top_10_income_share: float = 0.28
    top_1_income_share: float = 0.085
    housing_cost_overburden_rate: float = 0.145
    mortgage_service_stress_rate: float = 0.115
    child_poverty_rate: float = 0.21
    elderly_poverty_rate: float = 0.11


@dataclass
class BankingState:
    """Bank balance-sheet flows and credit-supply channel.

    Loan stocks remain the exact sector/household SFC stocks. This state adds
    the banking profit/loss decomposition and makes credit conditions feed
    back into household and corporate borrowing.
    """
    household_loans_bn: float = 660.0
    corporate_loans_bn: float = 890.0
    total_private_loans_bn: float = 1550.0
    sovereign_exposure_bn: float = 304.0
    risk_weighted_assets_bn: float = 1107.0
    bank_equity_bn: float = 138.375
    gross_interest_income_bn: float = 0.0
    funding_cost_bn: float = 0.0
    operating_cost_bn: float = 0.0
    credit_writeoffs_bn: float = 0.0
    writeoffs_bn: float = 0.0
    net_bank_profit_bn: float = 0.0
    new_household_credit_bn: float = 0.0
    new_corporate_credit_bn: float = 0.0
    credit_repayments_bn: float = 0.0
    credit_supply_index: float = 1.000
    credit_demand_index: float = 1.000
    net_new_credit_bn: float = 0.0
    loan_yield_annual: float = 0.045
    funding_rate_annual: float = 0.0175
    net_interest_margin_annual: float = 0.0275
    dividend_payout_ratio: float = 0.55


@dataclass
class ProgramIndexationRule:
    """Explicit annual real appropriation indexation rule for PGE programme k.

    Real appropriations are in t=0 EUR. CPI is therefore applied as a program
    cost premium at the nominal conversion stage, never twice. The real driver
    may be fixed, population, a demographic cohort, real GDP, or real GDP per
    capita.
    """
    program: str
    enabled: bool = True
    real_driver: str = "fixed_real"        # fixed_real, population, cohort, gdp, gdp_per_capita, wage
    driver_cohort: Optional[int] = None
    real_elasticity: float = 1.0
    cost_inflation_premium: float = 0.0    # Annual cost inflation above the GDP deflator


@dataclass
class IndexationReference:
    """Tick-activation reference values used by program indexation rules."""
    month_tick: int = 0
    fiscal_year: int = 1
    total_population_millions: float = 48.0
    real_gdp_bn: float = 1440.0
    prime_wage_per_capita_monthly_eur: float = 2000.0
    cohort_population_millions: Dict[int, float] = field(default_factory=dict)


BUDGET_SPENDING_KEYS = (
    "spend_healthcare_bn",
    "spend_basic_ed_bn",
    "spend_higher_ed_fp_bn",
    "spend_rd_subsidies_bn",
    "spend_infrastructure_bn",
    "spend_energy_subsidies_bn",
    "spend_youth_hiring_bn",
    "spend_public_admin_bn",
    "spend_regional_transfers_bn",
)

BUDGET_TAX_KEYS = (
    "corporate_tax_rate",
    "wealth_tax_rate",
    "inheritance_tax_rate",
    "bank_windfall_tax_rate",
    "vat_general",
    "vat_reduced",
    "vat_super_reduced",
    "payroll_tax_rate_ss",
    "irpf_bracket_indexation_factor",
)


@dataclass
class BudgetProposal:
    """Annual PGE proposal. Values are real t=0 EUR Bn/month and statutory tax rates."""
    proposed_year: int = 0
    created_month: int = 0
    status: str = "NONE"  # DRAFT, SUBMITTED, APPROVED, REJECTED
    spending_real_bn: Dict[str, float] = field(default_factory=dict)
    tax_parameters: Dict[str, float] = field(default_factory=dict)
    vote_month: Optional[int] = None
    note: str = ""


@dataclass
class BudgetProjection:
    """Rolling forecast produced by the monthly automatic budget rules."""
    current_year: int = 1
    as_of_month: int = 0
    months_elapsed: int = 0
    months_remaining: int = 12
    ytd_revenue_bn: float = 0.0
    ytd_primary_expenditure_bn: float = 0.0
    ytd_interest_bn: float = 0.0
    ytd_balance_bn: float = 0.0
    forecast_revenue_bn: float = 0.0
    forecast_primary_expenditure_bn: float = 0.0
    forecast_interest_bn: float = 0.0
    forecast_balance_bn: float = 0.0
    forecast_deficit_gdp: float = 0.0
    forecast_debt_gdp: float = 0.0
    forecast_debt_bn: float = 0.0


@dataclass
class BudgetState:
    """Fiscal regime, annual appropriation lifecycle and automatic-budget diagnostics."""
    enabled: bool = True
    auto_approve: bool = True
    phase: str = "ACTIVE"  # ACTIVE, PROROGUED, TROIKA
    current_year: int = 1
    active_budget_year: int = 1
    prorogued: bool = False
    proposal: Optional[BudgetProposal] = None
    baseline_spending_real_bn: Dict[str, float] = field(default_factory=dict)
    baseline_tax_parameters: Dict[str, float] = field(default_factory=dict)
    approved_spending_real_bn: Dict[str, float] = field(default_factory=dict)
    indexation_reference: IndexationReference = field(default_factory=IndexationReference)
    indexation_rules: Dict[str, ProgramIndexationRule] = field(default_factory=dict)
    last_indexed_spending_real_bn: Dict[str, float] = field(default_factory=dict)
    indexation_diagnostics: List[Dict[str, float]] = field(default_factory=list)
    ytd_revenue_bn: float = 0.0
    ytd_primary_expenditure_bn: float = 0.0
    ytd_interest_bn: float = 0.0
    ytd_balance_bn: float = 0.0
    projection: BudgetProjection = field(default_factory=BudgetProjection)
    recent_revenue_bn: List[float] = field(default_factory=list)
    recent_primary_expenditure_bn: List[float] = field(default_factory=list)
    recent_interest_bn: List[float] = field(default_factory=list)
    last_outcome: str = ""
    years_prorogued: int = 0
    troika_started_month: int = 0
    troika_months_active: int = 0
    troika_cut_factor: float = 1.0
    troika_recovery_months: int = 0
    troika_entry_spending: Dict[str, float] = field(default_factory=dict)


@dataclass
class MacroState:
    """Complete Monthly Snapshot of the Stock-Flow Consistent (SFC) Hard Layer (v2.2)."""
    base: CountryBase = field(default_factory=CountryBase)
    month_tick: int = 0
    exogenous: ExogenousState = field(default_factory=ExogenousState)
    cohorts: Dict[CohortId, CohortState] = field(default_factory=dict)
    sectors: Dict[SectorId, SectorState] = field(default_factory=dict)
    fiscal: FiscalState = field(default_factory=FiscalState)
    expectations: ExpectationsState = field(default_factory=ExpectationsState)

    # Energy Price Index P_t^{energy} & Time-Varying Leontief Tracking (Sec 3.3, 3.5 & 3.7.6)
    energy_price_index: float = 100.0         # P_t^{energy}
    energy_price_index_lag1: float = 100.0    # P_{t-1}^{energy}
    delta_ln_p_energy: float = 0.020          # \Delta \ln P_t^{energy} (annualized)
    green_energy_share: float = 0.42          # \theta_{renew,t} \in [0.42, 0.92] (Sec 3.7.6.A)
    baseline_green_energy_share: float = 0.42 # \theta_{renew,0} = 0.42
    leontief_energy_intensity_mult: float = 1.000  # a_{1,j,t} / a_{1,j,0}
    leontief_tech_intensity_mult: float = 1.000    # mean(a_{4,j,t} / a_{4,j,0})

    # Disaggregated Public Infrastructure Stock (Sec 3.7.4.A & 3.7.8)
    public_infra_grid_rail_bn: float = 780.0  # K_t^{grid_rail} (780.0 Bn EUR at t=0)
    baseline_infra_grid_rail_bn: float = 780.0  # K_0^{grid_rail}
    public_infra_water_bn: float = 140.0      # K_t^{water} (140.0 Bn EUR at t=0)
    baseline_infra_water_bn: float = 140.0    # K_0^{water}
    public_infra_depreciation_delta: float = 0.0025  # \delta_{pub} = 0.0025/m (3.0%/yr)
    infra_congestion_elasticity_gamma: float = 0.12  # \gamma_{pub} = 0.12
    infrastructure_tfp_multiplier: float = 1.000     # ((K_{t-1}^{grid_rail}/K_0)/(Y_{t-1}^{real}/Y_0))^{\gamma_{pub}}

    # Two-Variable Housing Sub-Model (Section 3.7.4: HS_t, P_t^{house}, R_t^{rent}, 18m Pipeline)
    num_households_millions: float = 19.35    # N_{hh,t} = 0.35 N_2 + 0.65(N_3 + N_4 + N_5) + 0.72 N_6
    baseline_households_millions: float = 19.35  # N_{hh,0}
    housing_stock_index: float = 100.0        # Available Residential Housing Stock HS_t (base 100.0)
    housing_scarcity_ratio: float = 1.000     # S_{house,t} = (N_{hh,t}/N_{hh,0}) / (HS_t/HS_0)
    housing_tobins_q: float = 1.000           # q_{house,t}
    housing_starts_monthly: float = 0.080     # Starts_t (baseline \delta_{hs} * HS_0 = 0.080)
    housing_completions_monthly: float = 0.080  # Completions_t from 18m pipeline
    zoning_land_use_multiplier: float = 1.00  # \Lambda_{zoning,t}
    tourist_rental_share: float = 0.08        # \theta_{tourist,t} (Share of urban housing diverted to Sector 6)
    tourist_rental_share_lag1: float = 0.08   # \theta_{tourist,t-1}
    market_rent_index: float = 100.0          # Market Rent Index R_t^{rent} (base 100.0; R_t^{rent}/100 = 1.0)
    market_rent_index_lag1: float = 100.0     # R_{t-1}^{rent}
    house_price_index: float = 100.0          # House Purchase Price Index P_t^{house} (base 100.0)
    house_price_index_lag1: float = 100.0     # P_{t-1}^{house}
    mortgage_rate_annual: float = 0.0409      # Spot mortgage rate r_t^{mort} = i_t^{ECB} + 0.6 * Spread_t + 0.012
    mortgage_rate_lag1: float = 0.0409        # r_{t-1}^{mort}
    baseline_mortgage_rate: float = 0.0409    # r_0^{mort}
    avg_household_mortgage_rate: float = 0.0385  # Weighted \bar{r}_{c,t}^{mort} across cohorts
    deposit_rate_annual: float = 0.0125       # r_t^{dep} = 0.50 * i_t^{ECB}
    delta_ln_rent: float = 0.020              # \Delta \ln R_t^{rent} (annualized log change)
    rent_inflation_annual: float = 0.020      # \pi_t^{rent}

    # Two-Stage Human Capital, Demographic Flows & Two-Pool Unemployment Hysteresis (Sec 3.7.2, 3.7.3 & 3.7.8)
    foundational_human_capital_basic: float = 1.000  # H_{basic,t} (Stage 1 Childhood Cognitive Stock, base 1.000)
    active_human_capital_h: float = 1.000     # H_t (Stage 2 Active Workforce Human Capital, base 1.000)
    national_human_capital_index: float = 100.0  # 100.0 * H_t
    monthly_births_thousands: float = 31.0    # B_{births,t} (in thousands/month)
    monthly_retiree_deaths_thousands: float = 38.0  # Deaths_{6,t} (in thousands/month)
    retiree_mortality_rate_monthly: float = 1.0 / 258.0  # m_{6,t}
    upskilling_share_high_skill: float = 0.24 # \psi_{high,t} = clip(0.24 * H_t^{1.2}, 0.15, 0.48)
    low_mid_labor_force_millions: float = 19.10  # LF_t^{low_mid}
    high_skill_labor_force_millions: float = 4.42  # LF_t^{high}
    active_labor_force_millions: float = 23.52  # LF_t^{total}
    baseline_labor_force_millions: float = 23.52  # LF_0^{total}
    formal_employment_millions: float = 19.24 # L_t^{formal}
    total_erte_furloughed_millions: float = 0.0  # L_t^{ERTE} = \sum_j L_{j,t}^{ERTE}
    total_employed_millions: float = 20.81    # L_t^{total_employed} = L_t^{formal} + L_t^{shadow} + L_t^{ERTE}
    unemployed_millions: float = 2.71         # U_t = U_t^{ST} + U_t^{LT}
    short_term_unemployed_millions: float = 1.68  # U_t^{ST} (<12m unemployed, 62% of U_0)
    long_term_unemployed_millions: float = 1.03   # U_t^{LT} (>=12m unemployed, 38% of U_0, Sec 3.7.8)
    baseline_long_term_unemp_share: float = 1.03 / 23.52  # U_0^{LT} / LF_0^{total}
    effective_search_pool_millions: float = 2.04  # U_t^{eff} = U_t^{ST} + \zeta_{retrain,t} U_t^{LT}
    retraining_efficiency_zeta: float = 0.35  # \zeta_{retrain,t} \in [0.20, 0.70] (baseline 0.35)
    hires_from_st_millions: float = 0.22      # H_t^{hires,ST}
    hires_from_lt_millions: float = 0.05      # H_t^{hires,LT}
    total_vacancies_millions: float = 0.35    # V_t = \sum_j max(0, V_{j,t})
    beveridge_matches_millions: float = 0.27  # M_{match,t}
    labor_market_tightness: float = 0.13      # \theta_{labor,t} = V_t / U_{t-1}
    beveridge_matching_mu: float = 0.28       # \mu_{match} = 0.28
    baseline_nairu: float = 0.115             # u_0^* = 11.5%
    nairu_unemployment_rate: float = 0.115    # u_t^* = u_0^* + 0.45 * (U_t^{LT}/LF_t - U_0^{LT}/LF_0)
    unemployment_rate: float = 0.115          # u_t = U_t / LF_t^{total}
    long_term_unemployment_share: float = 0.380  # U_t^{LT} / U_t (38.0% at t=0, Sec 3.7.8)
    youth_unemployment_rate: float = 0.265    # Youth unemployment rate
    youth_temp_contract_rate: float = 0.320   # Youth temporary contract rate
    youth_housing_cost_to_income: float = 0.35  # R_t^{rent} / YD_{2,t} ratio
    shadow_economy_share_gdp: float = 0.116   # \theta_{shadow,t}
    labor_tax_wedge: float = 0.497            # \tau_L = \tau_{IRPF} + \tau_{SS}
    fertility_rate: float = 1.18              # f_t (Endogenous Fertility Rate)
    brain_drain_monthly_thousands: float = 2.5   # M_t^{out} (High-skill emigration)
    labor_immigration_monthly_thousands: float = 20.5  # M_t^{in} (Labor immigration in Sectors 2, 5, 6)
    net_migration_monthly_thousands: float = 18.0      # M_t^{in} - M_t^{out}

    # Banking Sector NPL/CAR Nexus, Corporate Debt & Household Wealth/Bequests (Sec 3.7.4.B, 3.7.5 & 3.7.8)
    total_corporate_debt_bn: float = 890.0    # D_t^{corp} = \sum_{j=1}^6 D_{j,t}^{corp} (890.0 Bn EUR, 61.8% GDP at t=0)
    bank_npl_stock_bn: float = 52.7           # NPL_t (3.40% of 890 + 660 = 1,550 Bn total private credit)
    bank_npl_ratio: float = 0.0340            # NPL_Ratio_t (3.40% at t=0, Sec 3.7.8)
    baseline_npl_ratio: float = 0.0340        # NPL_Ratio_0 = 3.40%
    bank_car_ratio: float = 0.1250            # CAR_t (12.50% at t=0, regulatory floor 10.50%, Sec 3.7.8)
    baseline_bank_car_ratio: float = 0.1250   # CAR_0 = 12.50%
    avg_sme_bankruptcy_rate_monthly: float = 0.0008  # Weighted \delta_{bankrupt,j,t} (0.08%/m at t=0)
    income_distribution: IncomeDistributionState = field(default_factory=IncomeDistributionState)
    banking: BankingState = field(default_factory=BankingState)
    monthly_estate_financial_bn: float = 0.0  # EstateFin_t = m_{6,t} W_{6,t-1}^{fin}
    monthly_estate_housing_bn: float = 0.0    # EstateHouse_t = m_{6,t} W_{6,t-1}^{house}
    corporate_operating_surplus_pool_bn: float = 0.0  # \Pi_{corp,t}^{pool} = \sum_{j=1..6} \Pi_{j,t}^{corp}
    residential_rental_pool_bn: float = 0.0           # R_{housing,t}^{pool}
    retained_earnings_bn: float = 0.0                 # \phi_{retain} * after-tax corporate surplus
    total_household_financial_wealth_bn: float = 1795.0  # \sum_c W_{c,t}^{fin}
    total_household_housing_wealth_bn: float = 6285.0    # \sum_c W_{c,t}^{house}
    total_household_debt_bn: float = 660.0               # \sum_c D_{c,t} (D_0^{hh} = 660.0 Bn EUR, Sec 3.7.8)
    total_household_net_wealth_bn: float = 7420.0        # NW_t = \sum_c NW_{c,t} (NW_0 = 7,420.0 Bn EUR, Sec 3.7.8)
    net_wealth_gini: float = 0.585                       # Gini_t^{W} (Gini_0^W = 0.585, Sec 3.7.8)
    total_inventory_stock_real_bn: float = 0.0           # \sum_j INV_{j,t}
    total_order_backlog_real_bn: float = 0.0             # \sum_j BKL_{j,t}
    aggregate_reer: float = 1.000                        # P_t^{GDP} / P_t^{EZ}
    final_demand_real: List[float] = field(default_factory=lambda: [0.0] * 7)
    public_operating_surplus_bn: float = 0.0
    accounting_diagnostics: Dict[str, float] = field(default_factory=dict)
    budget: BudgetState = field(default_factory=BudgetState)

    # Headline Macroeconomic & Per-Capita Aggregates
    total_population_millions: float = 48.0   # Total Population N_t = \sum_c N_{c,t}
    monthly_gdp_bn: float = 120.0             # Y_t^{real} (Monthly Real GDP in constant t=0 EUR Bn)
    monthly_nominal_gdp_bn: float = 120.0     # Y_t^{nom} (Monthly Nominal GDP in current EUR Bn)
    annualized_gdp_bn: float = 1440.0         # 12 * Y_t^{real} (Real Annualized GDP)
    nominal_gdp_bn: float = 1440.0            # 12 * Y_t^{nom} (Nominal Annualized GDP)
    gdp_price_deflator: float = 1.000         # P_t^{GDP} = Y_t^{nom} / Y_t^{real}
    capital_goods_price_index: float = 1.000  # P_t^{cap} = 0.5 P_{3,t} + 0.5 P_{5,t}
    real_gdp_growth_annual: float = 0.015     # ~1.5%/yr BGP real GDP growth
    real_gdp_per_capita_eur: float = 30000.0  # Real Annual GDP per capita (t=0 EUR / person)
    nominal_gdp_per_capita_eur: float = 30000.0  # Nominal Annual GDP per capita (Current EUR / person)
    real_gdp_per_capita_growth_annual: float = 0.013
    per_capita_disposable_income_monthly_eur: float = 1650.0
    per_capita_consumption_monthly_eur: float = 1280.0
    per_capita_sovereign_debt_eur: float = 31667.0
    per_capita_tax_revenue_monthly_eur: float = 550.0
    per_capita_public_spending_monthly_eur: float = 580.0
    headline_cpi_annual: float = 0.020        # \pi_t (2.00%/yr baseline)
    headline_cpi_lag1: float = 0.020          # \pi_{t-1}
    food_cpi_annual: float = 0.020
    energy_cpi_annual: float = 0.020
    debt_to_gdp_ratio: float = 1.0556         # B_t / (12 * Y_t^{nom})
    annualized_deficit_to_gdp: float = 0.020  # (12 * TotalDeficit_t^{nom}) / (12 * Y_t^{nom})
    headline_voting_intention_gov: float = 34.5

    # Distributed Lag Pipelines
    basic_ed_pipeline: List[float] = field(default_factory=lambda: [3.7 * 0.95] * 36)
    higher_ed_pipeline: List[float] = field(default_factory=lambda: [1.8 * 0.95] * 30)
    rd_pipeline: List[float] = field(default_factory=lambda: [1.45] * 24)
    green_capex_pipeline: List[float] = field(default_factory=lambda: [1.075] * 30)
    housing_starts_pipeline: List[float] = field(default_factory=lambda: [0.080] * 18)

    def clone(self) -> MacroState:
        return copy.deepcopy(self)


def create_initial_spain_state() -> MacroState:
    """
    Constructs the v2.2 Stock-Flow Consistent (SFC) baseline state for a Eurozone Member State
    modeled on Spain (~48M total population, 1,440 Bn EUR initial Real & Nominal Annual GDP),
    calibrated to match Section 3.7.8 Master Tick-0 Steady-State Table:
    - D_0^{hh} = 660.0 Bn EUR, \theta_{var} = 55.0%
    - NW_0 = 7,420.0 Bn EUR, Gini_0^W = 0.585
    - D_0^{corp} = 890.0 Bn EUR, NPL_Ratio_0 = 3.40%, CAR_0 = 12.50%
    - B_0 = 1,520.0 Bn EUR (1,380 Bn Long + 140 Bn Short Letras), TCA_0 = 35.0 Bn EUR
    - Hucha_0 = 22.0 Bn EUR, P_{avg,0}^{pension} = 1,450 EUR/m (14 pays)
    - K_0^{grid_rail} = 780.0 Bn EUR, K_0^{water} = 140.0 Bn EUR
    - \nu_{inv,j} = [0.5, 0.8, 1.2, 0.0, 1.5, 0.3, 0.0] months
    """
    state = MacroState()

    # 1. Initialize the 6 Socio-Generational Cohorts (Sections 3.2, 3.7.1, 3.7.2, 3.7.5, 3.7.8)
    # Note: Household debt sums to 660.0 Bn EUR (weighted variable_rate_share = 55.0%);
    # Total financial wealth (1,795 Bn) + housing wealth (6,285 Bn) - debt (660 Bn) = 7,420.0 Bn EUR Net Wealth,
    # with cohort net worth distribution calibrated so Tick-0 Net Wealth Gini = 0.585.
    state.cohorts = {
        CohortId.CHILDREN: CohortState(
            cohort_id=CohortId.CHILDREN,
            name="Children (0-17)",
            population_millions=7.8,
            baseline_population_millions=7.8,
            lfpr=0.00,
            mpc=1.00,
            mpc_wealth_annual=0.00,
            irpf_statutory_base=0.00,
            irpf_effective_rate=0.00,
            fiscal_drag_zeta=0.00,
            sigma_corp=0.00,
            sigma_rent=0.00,
            bequest_share=0.00,
            financial_wealth_bn=0.0,
            housing_wealth_bn=0.0,
            baseline_housing_wealth_bn=0.0,
            debt_stock_bn=0.0,
            baseline_debt_stock_bn=0.0,
            variable_rate_share=0.0,
            avg_mortgage_rate_annual=0.0,
            net_wealth_bn=0.0,
            basket_weights={1: 0.08, 2: 0.35, 3: 0.10, 4: 0.12, 5: 0.05, 6: 0.30},
            rent_basket_weight=0.0,
            approval_rating=50.0,
        ),
        CohortId.YOUTH_PRECARIAT: CohortState(
            cohort_id=CohortId.YOUTH_PRECARIAT,
            name="Youth / Precariat (18-34)",
            population_millions=8.6,
            baseline_population_millions=8.6,
            lfpr=0.68,
            mpc=0.95,
            mpc_wealth_annual=0.015,
            irpf_statutory_base=0.11,
            irpf_effective_rate=0.11,
            fiscal_drag_zeta=0.030,
            sigma_corp=0.01,
            sigma_rent=0.01,
            bequest_share=0.04,
            financial_wealth_bn=25.0,
            housing_wealth_bn=90.0,
            baseline_housing_wealth_bn=90.0,
            debt_stock_bn=60.0,
            baseline_debt_stock_bn=60.0,
            variable_rate_share=0.50,
            avg_mortgage_rate_annual=0.0385,
            net_wealth_bn=55.0,
            basket_weights={1: 0.10, 2: 0.22, 3: 0.08, 4: 0.10, 5: 0.05, 6: 0.20},
            rent_basket_weight=0.25,
            approval_rating=46.0,
        ),
        CohortId.PRIME_WORKING: CohortState(
            cohort_id=CohortId.PRIME_WORKING,
            name="Prime Working Class (35-64)",
            population_millions=15.4,
            baseline_population_millions=15.4,
            lfpr=0.86,
            mpc=0.86,
            mpc_wealth_annual=0.015,
            irpf_statutory_base=0.185,
            irpf_effective_rate=0.185,
            fiscal_drag_zeta=0.035,
            sigma_corp=0.06,
            sigma_rent=0.12,
            bequest_share=0.24,
            financial_wealth_bn=210.0,
            housing_wealth_bn=1270.0,
            baseline_housing_wealth_bn=1270.0,
            debt_stock_bn=380.0,
            baseline_debt_stock_bn=380.0,
            variable_rate_share=0.62,
            avg_mortgage_rate_annual=0.0390,
            net_wealth_bn=1100.0,
            basket_weights={1: 0.12, 2: 0.22, 3: 0.14, 4: 0.10, 5: 0.10, 6: 0.22},
            rent_basket_weight=0.10,
            approval_rating=49.0,
        ),
        CohortId.HIGH_SKILL: CohortState(
            cohort_id=CohortId.HIGH_SKILL,
            name="High-Skill / Managers (30-64)",
            population_millions=4.8,
            baseline_population_millions=4.8,
            lfpr=0.92,
            mpc=0.68,
            mpc_wealth_annual=0.015,
            irpf_statutory_base=0.31,
            irpf_effective_rate=0.31,
            fiscal_drag_zeta=0.040,
            sigma_corp=0.18,
            sigma_rent=0.17,
            bequest_share=0.27,
            financial_wealth_bn=360.0,
            housing_wealth_bn=1120.0,
            baseline_housing_wealth_bn=1120.0,
            debt_stock_bn=130.0,
            baseline_debt_stock_bn=130.0,
            variable_rate_share=0.45,
            avg_mortgage_rate_annual=0.0375,
            net_wealth_bn=1350.0,
            basket_weights={1: 0.07, 2: 0.13, 3: 0.18, 4: 0.22, 5: 0.12, 6: 0.23},
            rent_basket_weight=0.05,
            approval_rating=48.0,
        ),
        CohortId.CAPITALISTS: CohortState(
            cohort_id=CohortId.CAPITALISTS,
            name="Capitalists / Rentiers (Adult)",
            population_millions=1.6,
            baseline_population_millions=1.6,
            lfpr=0.00,
            mpc=0.42,
            mpc_wealth_annual=0.012,
            irpf_statutory_base=0.24,
            irpf_effective_rate=0.24,
            fiscal_drag_zeta=0.025,
            sigma_corp=0.65,
            sigma_rent=0.52,
            bequest_share=0.45,
            financial_wealth_bn=910.0,
            housing_wealth_bn=2190.0,
            baseline_housing_wealth_bn=2190.0,
            debt_stock_bn=75.0,
            baseline_debt_stock_bn=75.0,
            variable_rate_share=0.45,
            avg_mortgage_rate_annual=0.0370,
            net_wealth_bn=3025.0,
            basket_weights={1: 0.05, 2: 0.08, 3: 0.20, 4: 0.25, 5: 0.17, 6: 0.23},
            rent_basket_weight=0.02,
            approval_rating=45.0,
        ),
        CohortId.RETIREES: CohortState(
            cohort_id=CohortId.RETIREES,
            name="Retirees / Pensioners (65+)",
            population_millions=9.8,
            baseline_population_millions=9.8,
            lfpr=0.00,
            mpc=0.94,
            mpc_wealth_annual=0.015,
            irpf_statutory_base=0.10,
            irpf_effective_rate=0.10,
            fiscal_drag_zeta=0.020,
            sigma_corp=0.10,
            sigma_rent=0.18,
            bequest_share=0.00,
            financial_wealth_bn=290.0,
            housing_wealth_bn=1615.0,
            baseline_housing_wealth_bn=1615.0,
            debt_stock_bn=15.0,
            baseline_debt_stock_bn=15.0,
            variable_rate_share=0.35,
            avg_mortgage_rate_annual=0.0365,
            net_wealth_bn=1890.0,
            basket_weights={1: 0.14, 2: 0.28, 3: 0.08, 4: 0.14, 5: 0.06, 6: 0.24},
            rent_basket_weight=0.06,
            approval_rating=54.0,
        ),
    }

    # 2. Initialize the 7 Production Sectors (Sections 3.3, 3.4, 3.5, 3.7, 3.7.8)
    # Corporate debt across Sectors 1..6 sums to 890.0 Bn EUR (61.8% of GDP);
    # Inventory target months \nu_{inv,j} = [0.5, 0.8, 1.2, 0.0, 1.5, 0.3, 0.0].
    state.sectors = {
        SectorId.ENERGY_UTILITIES: SectorState(
            sector_id=SectorId.ENERGY_UTILITIES,
            name="Energy & Utilities",
            alpha_k=0.55,
            beta_l=0.25,
            beta_high_0=0.09,
            beta_high_t=0.09,
            beta_low_mid_t=0.16,
            xi_tech=0.06,
            tfp_a=2.15,
            tfp_a_lag1=2.15,
            effective_tfp_a=2.15,
            effective_tfp_a_lag1=2.15,
            capital_k=432.0,
            capital_k_lag1=432.0,
            baseline_capital_k=432.0,
            human_capital_h=1.15,
            depreciation_delta=0.0045,
            labor_indefinidos=0.35,
            labor_temporales=0.06,
            labor_shadow=0.01,
            wage_elasticity_sigma_l=0.28,
            monthly_wage_indef=3.40,
            monthly_wage_temp=2.20,
            monthly_wage_shadow=1.40,
            vat_rate=0.21,
            vat_rate_lag1=0.21,
            risk_premium=0.012,
            corporate_debt_bn=140.0,
            baseline_corporate_debt_bn=140.0,
            inventory_months_target_nu=0.5,
            scarcity_premium_psi_inv=0.04,
            phillips_lambda=0.80,
            phillips_gamma=0.25,
            phillips_psi=0.25,
            phillips_kappa=0.15,
            baseline_exports_real=0.0,
            baseline_imports_real=2.2,
        ),
        SectorId.AGRICULTURE_FOOD: SectorState(
            sector_id=SectorId.AGRICULTURE_FOOD,
            name="Agriculture & Food",
            alpha_k=0.32,
            beta_l=0.48,
            beta_high_0=0.07,
            beta_high_t=0.07,
            beta_low_mid_t=0.41,
            xi_tech=0.05,
            tfp_a=2.30,
            tfp_a_lag1=2.30,
            effective_tfp_a=2.30,
            effective_tfp_a_lag1=2.30,
            capital_k=228.0,
            capital_k_lag1=228.0,
            baseline_capital_k=228.0,
            human_capital_h=0.92,
            depreciation_delta=0.0050,
            labor_indefinidos=0.50,
            labor_temporales=0.48,
            labor_shadow=0.22,
            wage_elasticity_sigma_l=0.38,
            monthly_wage_indef=1.85,
            monthly_wage_temp=1.35,
            monthly_wage_shadow=1.05,
            vat_rate=0.04,
            vat_rate_lag1=0.04,
            risk_premium=0.018,
            corporate_debt_bn=65.0,
            baseline_corporate_debt_bn=65.0,
            inventory_months_target_nu=0.8,
            scarcity_premium_psi_inv=0.05,
            phillips_lambda=0.80,
            phillips_gamma=0.30,
            phillips_psi=0.18,
            phillips_kappa=0.22,
            baseline_exports_real=3.4,
            baseline_imports_real=2.2,
            trade_income_elasticity_ex=1.1,
            trade_income_elasticity_im=1.0,
            trade_price_elasticity_ex=0.75,
            trade_price_elasticity_im=0.65,
        ),
        SectorId.HEAVY_INDUSTRY_AUTO: SectorState(
            sector_id=SectorId.HEAVY_INDUSTRY_AUTO,
            name="Heavy Industry & Auto (Tradables)",
            alpha_k=0.42,
            beta_l=0.43,
            beta_high_0=0.14,
            beta_high_t=0.14,
            beta_low_mid_t=0.29,
            xi_tech=0.09,
            tfp_a=2.85,
            tfp_a_lag1=2.85,
            effective_tfp_a=2.85,
            effective_tfp_a_lag1=2.85,
            capital_k=624.0,
            capital_k_lag1=624.0,
            baseline_capital_k=624.0,
            human_capital_h=1.08,
            depreciation_delta=0.0055,
            labor_indefinidos=2.45,
            labor_temporales=0.55,
            labor_shadow=0.15,
            wage_elasticity_sigma_l=0.35,
            monthly_wage_indef=2.75,
            monthly_wage_temp=1.95,
            monthly_wage_shadow=1.35,
            vat_rate=0.21,
            vat_rate_lag1=0.21,
            risk_premium=0.014,
            corporate_debt_bn=195.0,
            baseline_corporate_debt_bn=195.0,
            inventory_months_target_nu=1.2,
            scarcity_premium_psi_inv=0.045,
            phillips_lambda=0.82,
            phillips_gamma=0.32,
            phillips_psi=0.15,
            phillips_kappa=0.18,
            baseline_exports_real=9.5,
            baseline_imports_real=7.0,
            trade_income_elasticity_ex=1.4,
            trade_income_elasticity_im=1.2,
            trade_price_elasticity_ex=1.10,
            trade_price_elasticity_im=0.90,
        ),
        SectorId.TECH_PHARMA_SERVICES: SectorState(
            sector_id=SectorId.TECH_PHARMA_SERVICES,
            name="Tech, Pharma & High-Value Services",
            alpha_k=0.35,
            beta_l=0.55,
            beta_high_0=0.34,
            beta_high_t=0.34,
            beta_low_mid_t=0.21,
            xi_tech=0.12,
            tfp_a=3.45,
            tfp_a_lag1=3.45,
            effective_tfp_a=3.45,
            effective_tfp_a_lag1=3.45,
            capital_k=528.0,
            capital_k_lag1=528.0,
            baseline_capital_k=528.0,
            human_capital_h=1.35,
            depreciation_delta=0.0060,
            labor_indefinidos=2.75,
            labor_temporales=0.42,
            labor_shadow=0.10,
            wage_elasticity_sigma_l=0.30,
            monthly_wage_indef=3.60,
            monthly_wage_temp=2.45,
            monthly_wage_shadow=1.80,
            vat_rate=0.21,
            vat_rate_lag1=0.21,
            risk_premium=0.015,
            corporate_debt_bn=120.0,
            baseline_corporate_debt_bn=120.0,
            inventory_months_target_nu=0.0,
            scarcity_premium_psi_inv=0.00,
            phillips_lambda=0.85,
            phillips_gamma=0.32,
            phillips_psi=0.06,
            phillips_kappa=0.16,
            baseline_exports_real=4.8,
            baseline_imports_real=3.6,
            trade_income_elasticity_ex=1.5,
            trade_income_elasticity_im=1.2,
            trade_price_elasticity_ex=0.95,
            trade_price_elasticity_im=0.80,
        ),
        SectorId.REAL_ESTATE_CONSTR: SectorState(
            sector_id=SectorId.REAL_ESTATE_CONSTR,
            name="Real Estate & Construction",
            alpha_k=0.45,
            beta_l=0.43,
            beta_high_0=0.08,
            beta_high_t=0.08,
            beta_low_mid_t=0.35,
            xi_tech=0.06,
            tfp_a=2.10,
            tfp_a_lag1=2.10,
            effective_tfp_a=2.10,
            effective_tfp_a_lag1=2.10,
            capital_k=696.0,
            capital_k_lag1=696.0,
            baseline_capital_k=696.0,
            human_capital_h=0.96,
            depreciation_delta=0.0040,
            labor_indefinidos=1.30,
            labor_temporales=0.85,
            labor_shadow=0.38,
            wage_elasticity_sigma_l=0.40,
            monthly_wage_indef=2.20,
            monthly_wage_temp=1.60,
            monthly_wage_shadow=1.20,
            vat_rate=0.10,
            vat_rate_lag1=0.10,
            risk_premium=0.020,
            corporate_debt_bn=215.0,
            baseline_corporate_debt_bn=215.0,
            inventory_months_target_nu=1.5,
            scarcity_premium_psi_inv=0.05,
            phillips_lambda=0.82,
            phillips_gamma=0.30,
            phillips_psi=0.10,
            phillips_kappa=0.25,
            baseline_exports_real=0.0,
            baseline_imports_real=0.0,
        ),
        SectorId.TOURISM_HOSPITALITY: SectorState(
            sector_id=SectorId.TOURISM_HOSPITALITY,
            name="Tourism, Hospitality & Retail",
            alpha_k=0.30,
            beta_l=0.58,
            beta_high_0=0.08,
            beta_high_t=0.08,
            beta_low_mid_t=0.50,
            xi_tech=0.05,
            tfp_a=2.55,
            tfp_a_lag1=2.55,
            effective_tfp_a=2.55,
            effective_tfp_a_lag1=2.55,
            capital_k=576.0,
            capital_k_lag1=576.0,
            baseline_capital_k=576.0,
            human_capital_h=0.94,
            depreciation_delta=0.0050,
            labor_indefinidos=3.70,
            labor_temporales=2.10,
            labor_shadow=0.71,
            wage_elasticity_sigma_l=0.42,
            monthly_wage_indef=1.90,
            monthly_wage_temp=1.42,
            monthly_wage_shadow=1.08,
            vat_rate=0.10,
            vat_rate_lag1=0.10,
            risk_premium=0.018,
            corporate_debt_bn=155.0,
            baseline_corporate_debt_bn=155.0,
            inventory_months_target_nu=0.3,
            scarcity_premium_psi_inv=0.03,
            phillips_lambda=0.82,
            phillips_gamma=0.30,
            phillips_psi=0.10,
            phillips_kappa=0.24,
            baseline_exports_real=6.8,
            baseline_imports_real=2.6,
            trade_income_elasticity_ex=1.6,
            trade_income_elasticity_im=1.1,
            trade_price_elasticity_ex=1.05,
            trade_price_elasticity_im=0.85,
        ),
        SectorId.PUBLIC_SECTOR: SectorState(
            sector_id=SectorId.PUBLIC_SECTOR,
            name="Public Sector (Health, Ed, Admin)",
            alpha_k=0.28,
            beta_l=0.64,
            beta_high_0=0.32,
            beta_high_t=0.32,
            beta_low_mid_t=0.32,
            xi_tech=0.04,
            tfp_a=2.45,
            tfp_a_lag1=2.45,
            effective_tfp_a=2.45,
            effective_tfp_a_lag1=2.45,
            capital_k=600.0,
            capital_k_lag1=600.0,
            baseline_capital_k=600.0,
            human_capital_h=1.18,
            depreciation_delta=0.0035,
            labor_indefinidos=3.05,
            labor_temporales=0.68,
            labor_shadow=0.00,
            wage_elasticity_sigma_l=0.15,
            monthly_wage_indef=2.65,
            monthly_wage_temp=2.05,
            monthly_wage_shadow=0.00,
            vat_rate=0.00,
            vat_rate_lag1=0.00,
            risk_premium=0.005,
            corporate_debt_bn=0.0,
            baseline_corporate_debt_bn=0.0,
            inventory_months_target_nu=0.0,
            scarcity_premium_psi_inv=0.00,
            phillips_lambda=0.80,
            phillips_gamma=0.35,
            phillips_psi=0.05,
            phillips_kappa=0.05,
            baseline_exports_real=0.0,
            baseline_imports_real=0.0,
        ),
    }

    return state

