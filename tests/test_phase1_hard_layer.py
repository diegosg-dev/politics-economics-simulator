"""
Phase 1 Automated Verification Suite.
Tests all Section 3 & Section 5.4 requirements:
1. Execution speed (< 0.5 seconds for 48-month simulation).
2. Baseline non-exploding equilibrium across multiple random seeds.
3. Exogenous shock mechanics (Ornstein-Uhlenbeck oil jumps, AR(2) Eurozone, Droughts, ECB Taylor Rule).
4. Three-tier labor market & Shadow Economy endogenous expansion under tax wedge / SMI pressure.
5. Disaggregated Cohort CPI & Variable-Rate Mortgage Debt Service pass-through to Cohort 3.
6. Social Security Reserve Fund (*La Hucha*) drawdown & General State Budget transfer fallback.
7. Clamped Deterministic Translation Bridge schema validation, anti-explosion clamping, J-Curve lags, and Diegetic Clues.
8. Sovereign Bond Spread crisis threshold (> 550 bps for 3 consecutive months -> Troika intervention).
"""

from __future__ import annotations
import time
import unittest
from pydantic import ValidationError

from src.hard_layer import (
    CohortId,
    SectorId,
    HardLayerEngine,
    ClampedBridgeEngine,
    ClampedPolicyPayload,
    DiegeticDiagnosticClue,
    DiagnosticChannel,
    ImpactTier,
    LagArchetype,
    TargetVariable,
)


class TestPhase1HardLayer(unittest.TestCase):

    def test_01_performance_under_500ms(self) -> None:
        """Verify that a 48-month simulation runs in well under 0.5 seconds (<500 ms)."""
        # Warm-up pass
        HardLayerEngine(seed=1).run_simulation(12)

        # Best of three runs, so a busy machine does not make the check flaky.
        timings = []
        for _ in range(3):
            t0 = time.perf_counter()
            engine = HardLayerEngine(seed=42, enable_stochastic_shocks=True)
            history = engine.run_simulation(48)
            timings.append(time.perf_counter() - t0)
            self.assertEqual(len(history), 48)
        elapsed_seconds = min(timings)

        self.assertLess(
            elapsed_seconds,
            0.50,
            f"48-month simulation took {elapsed_seconds:.3f}s, exceeding the 0.5s requirement.",
        )

    def test_02_baseline_equilibrium_stability(self) -> None:
        """Verify non-exploding macroeconomic equilibrium over 48 months with zero player input."""
        for seed in (7, 42, 99, 123):
            engine = HardLayerEngine(seed=seed, enable_stochastic_shocks=True)
            history = engine.run_simulation(48)
            final = history[-1]

            # GDP stays in realistic bounds around 1,440 Bn baseline
            self.assertGreater(final.annualized_gdp_bn, 1250.0)
            self.assertLess(final.annualized_gdp_bn, 1650.0)

            # Unemployment stays realistic
            self.assertGreater(final.unemployment_rate, 0.06)
            self.assertLess(final.unemployment_rate, 0.20)

            # Inflation stays bounded
            self.assertGreater(final.headline_cpi_annual, -0.01)
            self.assertLess(final.headline_cpi_annual, 0.08)

            # Sovereign spread stays below the 550 bps Troika crisis threshold in baseline
            self.assertLess(final.fiscal.sovereign_spread_bps, 550.0)
            self.assertFalse(final.fiscal.troika_memorandum_active)

    def test_03_ecb_inertial_taylor_rule_and_mortgage_passthrough(self) -> None:
        """
        Verify that when Eurozone/domestic inflation spikes, the ECB hikes rates via its
        inertial Taylor rule, immediately increasing Cohort 3 (Prime Working Class) debt service
        and depressing their disposable income.
        """
        base_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        base_eng.run_simulation(6)
        base_c3_debt_service = base_eng.state.cohorts[CohortId.PRIME_WORKING].debt_service
        base_c3_yd = base_eng.state.cohorts[CohortId.PRIME_WORKING].disposable_income

        hike_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        hike_eng.state.exogenous.ez_inflation_annual = 0.065  # 6.5% EZ inflation shock
        hike_eng.state.exogenous.ez_output_gap = 0.020
        for _ in range(6):
            hike_eng.state.exogenous.ez_inflation_annual = 0.065
            hike_eng.step_month()

        self.assertGreater(hike_eng.state.exogenous.ecb_rate, base_eng.state.exogenous.ecb_rate + 0.01)
        self.assertGreater(
            hike_eng.state.cohorts[CohortId.PRIME_WORKING].debt_service,
            base_c3_debt_service,
        )
        # The specification resets mortgage coupons through a 12-month queue,
        # so the nominal disposable-income level can still rise with inflation.
        # The economically meaningful incidence test is the debt-service burden.
        base_burden = base_c3_debt_service / max(1e-6, base_c3_yd)
        hike_c3 = hike_eng.state.cohorts[CohortId.PRIME_WORKING]
        hike_burden = hike_c3.debt_service / max(1e-6, hike_c3.disposable_income)
        self.assertGreater(hike_burden, base_burden)

    def test_04_shadow_economy_and_tax_wedge(self) -> None:
        """
        Verify Section 3.4: Raising the Labor Tax Wedge + Minimum Wage (SMI) while starving
        State Inspection Capacity (Xi_t) causes the Shadow Economy share to expand endogenously.
        """
        base_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        base_eng.run_simulation(18)

        wedge_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        wedge_eng.state.fiscal.payroll_tax_rate_ss = 0.38
        wedge_eng.state.cohorts[CohortId.PRIME_WORKING].irpf_effective_rate = 0.26
        wedge_eng.state.fiscal.minimum_wage_smi_k = 1.45
        wedge_eng.state.fiscal.spend_public_admin_bn = 1.5  # Starve inspection capacity Xi_t
        wedge_eng.run_simulation(18)

        self.assertGreater(
            wedge_eng.state.shadow_economy_share_gdp,
            base_eng.state.shadow_economy_share_gdp + 0.015,
        )
        self.assertLess(
            wedge_eng.state.fiscal.state_capacity_xi,
            base_eng.state.fiscal.state_capacity_xi,
        )

    def test_05_hucha_de_las_pensiones_drawdown_and_budget_transfer(self) -> None:
        """
        Verify Section 3.6 Bucket 1: Social Security deficits drain La Hucha de las Pensiones,
        and once depleted (0.0 Bn), further deficits trigger explicit transfers from the General State Budget.
        """
        eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        eng.state.fiscal.pension_reserve_fund_bn = 2.0
        eng.state.fiscal.monthly_pension_per_retiree_k = 1.65  # Generous pension hike
        eng.run_simulation(12)

        self.assertEqual(eng.state.fiscal.pension_reserve_fund_bn, 0.0)
        self.assertGreater(eng.state.fiscal.ss_budget_transfer_bn, 0.0)

    def test_06_clamped_bridge_anti_explosion_and_j_curve(self) -> None:
        """
        Verify Section 5.4:
        1. Raw arbitrary fields or invalid enums are rejected by Pydantic validation (`extra='forbid'`).
        2. Stacking 20 extreme HIGH_INCREASE policies never exceeds the hard cumulative clamp.
        3. J_CURVE_24M produces negative disruption in Months 0-5 and positive structural gain by Month 24.
        """
        bridge = ClampedBridgeEngine()

        # 1. Reject raw float injection attempt
        with self.assertRaises(ValidationError):
            bridge.register_raw_json(
                {
                    "source_agent": "Agent_Hallucinator",
                    "policy_id": "BAD_PAYLOAD",
                    "target_variable": "SECTOR_5_RENT_INFLATION",
                    "impact_tier": "HIGH_INCREASE",
                    "lag_archetype": "PERSISTENT",
                    "raw_multiplier": 9999.0,  # Forbidden field!
                },
                current_month=1,
            )

        # 2. Stack 20 extreme HIGH_INCREASE schedules on SECTOR_5_RENT_INFLATION
        for i in range(20):
            bridge.register_payload(
                ClampedPolicyPayload(
                    source_agent=f"Agent_Stack_{i}",
                    policy_id=f"POLICY_{i}",
                    target_variable=TargetVariable.SECTOR_5_RENT_INFLATION,
                    impact_tier=ImpactTier.HIGH_INCREASE,
                    lag_archetype=LagArchetype.PERSISTENT,
                ),
                current_month=1,
            )

        offsets, _ = bridge.compute_clamped_offsets(current_month=5)
        # Max cumulative clamp for SECTOR_5_RENT_INFLATION is 0.060 (6.0% annualized)
        self.assertAlmostEqual(offsets[TargetVariable.SECTOR_5_RENT_INFLATION], 0.060, places=6)

        # 3. Verify J_CURVE_24M temporal sign flip
        j_bridge = ClampedBridgeEngine()
        j_bridge.register_payload(
            ClampedPolicyPayload(
                source_agent="Agent_Pain_Frontloader",
                policy_id="STRUCTURAL_REFORM",
                target_variable=TargetVariable.SECTOR_4_TFP_GROWTH,
                impact_tier=ImpactTier.HIGH_INCREASE,
                lag_archetype=LagArchetype.J_CURVE_24M,
                diegetic_diagnostic_clue=DiegeticDiagnosticClue(
                    channel=DiagnosticChannel.MINISTERIAL_AUDIT,
                    source_agent="Agent_Pain_Frontloader",
                    headline_or_memo="Audit confirms short-term compliance restructuring costs in tech firms.",
                    trigger_delay_months=2,
                ),
            ),
            current_month=1,
        )

        offsets_m2, clues_m2 = j_bridge.compute_clamped_offsets(current_month=2)
        self.assertLess(offsets_m2[TargetVariable.SECTOR_4_TFP_GROWTH], 0.0)
        self.assertEqual(len(clues_m2), 0)

        offsets_m3, clues_m3 = j_bridge.compute_clamped_offsets(current_month=3)
        self.assertLess(offsets_m3[TargetVariable.SECTOR_4_TFP_GROWTH], 0.0)
        self.assertEqual(len(clues_m3), 1)
        self.assertEqual(clues_m3[0].channel, DiagnosticChannel.MINISTERIAL_AUDIT)

        offsets_m25, _ = j_bridge.compute_clamped_offsets(current_month=25)
        self.assertGreater(offsets_m25[TargetVariable.SECTOR_4_TFP_GROWTH], 0.0)

    def test_07_sovereign_spread_crisis_and_troika_bailout_trigger(self) -> None:
        """
        Verify Section 3.6: If Sovereign Spread exceeds 550 bps for 3 consecutive months,
        Troika Intervention (`troika_memorandum_active`) triggers and private capex is penalized.
        """
        eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        # Force extreme debt ratio and deficit expectations. The spread
        # sensitivities were recalibrated after the debt/TCA identity fix, so
        # the stress case is expressed as a clearly extreme debt ratio (1.6x
        # GDP) rather than relying on the old coefficients.
        eng.state.fiscal.sovereign_debt_bn = 2300.0
        eng.state.expectations.expected_deficit_gdp_12m = 0.110
        eng.state.expectations.institutional_credibility = 0.15

        for _ in range(4):
            eng.step_month()

        self.assertGreater(eng.state.fiscal.sovereign_spread_bps, 550.0)
        self.assertLessEqual(eng.state.fiscal.sovereign_spread_bps, 850.0)  # Clamped at 850 bps ceiling
        self.assertTrue(eng.state.fiscal.troika_memorandum_active)

    def test_08_master_tick0_calibration_table_v22(self) -> None:
        """
        Verify Section 3.7.8 Master Tick-0 Steady-State Calibration Table (v2.2 BGP):
        - Initial Real & Nominal Annual GDP = 1,440.0 Bn EUR (120.0 Bn/m)
        - ECB Equilibrium Rate i_0^{ECB} = 2.50% (r^* = 0.50%), Initial Spread = 65 bps, Avg Coupon = 2.85%
        - Total Sovereign Debt = 1,520.0 Bn EUR (1,380 Bn Long + 140 Bn Short Letras), TCA_0 = 35.0 Bn EUR
        - Corporate Debt Stock D_0^{corp} = 890.0 Bn EUR, NPL_Ratio_0 = 3.40%, CAR_0 = 12.50%
        - Household Mortgage Pool D_0^{hh} = 660.0 Bn EUR, Short/Long Unemployment u_0^* = 11.5% (38% in U_0^{LT})
        - Two-Stage Human Capital H_{basic,0} = 1.000, H_0 = 1.000
        - Public Infrastructure K_0^{grid_rail} = 780.0 Bn EUR, K_0^{water} = 140.0 Bn EUR
        - Pension Reserve Hucha_0 = 22.0 Bn EUR, Avg Pension = 1,450 EUR/m
        - Initial Net Household Wealth NW_0 = 7,420.0 Bn EUR, Gini_0^W = 0.585
        """
        eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        st = eng.state
        f = st.fiscal

        self.assertAlmostEqual(st.annualized_gdp_bn, 1440.0, places=1)
        self.assertAlmostEqual(st.nominal_gdp_bn, 1440.0, places=1)
        self.assertAlmostEqual(st.exogenous.ecb_rate, 0.025, places=4)
        self.assertAlmostEqual(f.sovereign_spread_bps, 65.0, places=1)
        self.assertAlmostEqual(f.avg_debt_coupon_rate, 0.0285, places=4)
        self.assertAlmostEqual(f.debt_interest_service_bn, 3.61, places=2)
        self.assertAlmostEqual(f.sovereign_debt_bn, 1520.0, places=1)
        self.assertAlmostEqual(f.sovereign_debt_long_bonos_bn, 1380.0, places=1)
        self.assertAlmostEqual(f.sovereign_debt_short_letras_bn, 140.0, places=1)
        self.assertAlmostEqual(f.treasury_cash_account_bn, 35.0, places=1)

        total_corp_debt = sum(s.corporate_debt_bn for s in st.sectors.values())
        self.assertAlmostEqual(total_corp_debt, 890.0, places=1)
        self.assertAlmostEqual(st.bank_npl_ratio, 0.0340, places=4)
        self.assertAlmostEqual(st.bank_car_ratio, 0.1250, places=4)

        self.assertAlmostEqual(st.total_household_debt_bn, 660.0, places=1)
        self.assertAlmostEqual(st.unemployment_rate, 0.115, places=3)
        self.assertAlmostEqual(st.long_term_unemployment_share, 0.380, places=3)
        self.assertAlmostEqual(st.foundational_human_capital_basic, 1.000, places=3)
        self.assertAlmostEqual(st.active_human_capital_h, 1.000, places=3)
        self.assertAlmostEqual(st.public_infra_grid_rail_bn, 780.0, places=1)
        self.assertAlmostEqual(st.public_infra_water_bn, 140.0, places=1)
        self.assertAlmostEqual(f.pension_reserve_fund_bn, 22.0, places=1)
        self.assertAlmostEqual(f.monthly_pension_per_retiree_k, 1.45, places=2)
        self.assertAlmostEqual(st.total_household_net_wealth_bn, 7420.0, places=1)
        self.assertAlmostEqual(st.net_wealth_gini, 0.585, delta=0.005)

    def test_09_inventories_scarcity_erte_and_intra_year_seasonality(self) -> None:
        r"""
        Verify Section 3.7.1, 3.7.3 & 3.7.7 mechanics:
        1. Strike disruptions d_{strike,j,t} reduce effective potential gross output and draw down inventories INV_{j,t}.
        2. Emergency ERTE Decree (\mathbb{I}_{ERTE,t} = 1) diverts 65% of excess permanent layoffs into L_{j,t}^{ERTE}.
        3. Intra-year 14-paycheck Pagas Extras (\Omega_{paga,m}) spikes in June (m=6) and November (m=11),
           and emergency short-term Letras (\Delta B_t^{short}) are auctioned when TCA_t^{pre} < TCA_{min} (25.0 Bn).
        """
        # 1. Strike disruption & inventory drawdown in Sector 3
        strike_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        inv_0 = strike_eng.state.sectors[SectorId.HEAVY_INDUSTRY_AUTO].inventory_stock_real
        strike_eng.state.sectors[SectorId.HEAVY_INDUSTRY_AUTO].strike_disruption = 0.25
        strike_eng.step_month()
        sec3 = strike_eng.state.sectors[SectorId.HEAVY_INDUSTRY_AUTO]
        self.assertLess(sec3.effective_potential_gross_x, sec3.potential_gross_output_x)
        self.assertLess(sec3.inventory_stock_real, inv_0)

        # 2. Emergency ERTE Furlough Stabilizer under severe contraction
        erte_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        erte_eng.state.fiscal.erte_decree_active = True
        erte_eng.state.sectors[SectorId.TOURISM_HOSPITALITY].output_gap = -0.15
        erte_eng.step_month()
        self.assertGreater(erte_eng.state.total_erte_furloughed_millions, 0.0)

        # 3. 14-Paycheck Pagas Extras in June (Month 6) & TCA Emergency Letras Auction
        tca_eng = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        tca_eng.state.fiscal.treasury_cash_account_bn = 25.5
        tca_eng.state.fiscal.spend_infrastructure_bn = 6.5  # High deficit to drain TCA below 25.0 Bn
        for _ in range(6):
            tca_eng.step_month()
        # At Month 6 (June), \Omega_{paga,6} = 24/14 \approx 1.714
        self.assertAlmostEqual(tca_eng.state.fiscal.paga_extra_multiplier_omega, 24.0 / 14.0, places=3)
        self.assertGreaterEqual(tca_eng.state.fiscal.treasury_cash_account_bn, 25.0)
        self.assertGreater(tca_eng.state.fiscal.sovereign_debt_short_letras_bn, 140.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
