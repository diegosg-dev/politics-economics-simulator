"""Phase 2A invariants: accounting closure, nominal fiscal flows and automatic PGE rules."""

from __future__ import annotations

import math
import unittest

from src.hard_layer import (
    BUDGET_SPENDING_KEYS,
    HardLayerEngine,
    SectorId,
)


class TestPhase2AccountingInvariants(unittest.TestCase):
    def test_io_clearing_and_intermediate_demand_use_gross_output(self) -> None:
        for stochastic in (False, True):
            engine = HardLayerEngine(seed=42, enable_stochastic_shocks=stochastic)
            for month in range(1, 25):
                state, _ = engine.step_month()
                final = state.final_demand_real
                self.assertEqual(len(final), 7)

                gross = [state.sectors[SectorId(i)].actual_gross_output_x for i in range(1, 8)]
                implied_orders = engine.current_leontief_inv @ final
                recorded_orders = [
                    state.sectors[SectorId(i)].gross_output_demand_x for i in range(1, 8)
                ]
                for got, expected in zip(recorded_orders, implied_orders):
                    self.assertAlmostEqual(got, float(expected), places=8)

                implied_intermediate = engine.current_a_io @ gross
                for i in (1, 2, 3, 4, 5, 6, 7):
                    self.assertAlmostEqual(
                        state.sectors[SectorId(i)].intermediate_demand_monthly,
                        float(implied_intermediate[i - 1]),
                        places=8,
                    )

                # Final demand is built from categorised components, including
                # investment by supplying sector rather than own-sector capex.
                for i in (1, 2, 3, 4, 5, 6, 7):
                    sec = state.sectors[SectorId(i)]
                    expected_final = (
                        sec.consumption_demand_monthly
                        + sec.investment_demand_by_origin
                        + sec.gov_purchases_monthly
                        + sec.net_exports_monthly
                    )
                    self.assertAlmostEqual(final[i - 1], expected_final, places=8)

    def test_labor_market_closes_without_hidden_factors(self) -> None:
        engine = HardLayerEngine(seed=7, enable_stochastic_shocks=True)
        for _ in range(36):
            state, _ = engine.step_month()
            formal = sum(sec.formal_labor for sec in state.sectors.values())
            erte = sum(sec.labor_erte for sec in state.sectors.values())
            shadow = sum(sec.labor_shadow for sec in state.sectors.values())
            self.assertAlmostEqual(state.formal_employment_millions, formal, places=10)
            self.assertAlmostEqual(state.total_erte_furloughed_millions, erte, places=10)
            self.assertAlmostEqual(
                state.total_employed_millions,
                formal + erte + shadow,
                places=10,
            )
            self.assertAlmostEqual(
                state.active_labor_force_millions,
                state.total_employed_millions + state.unemployed_millions,
                places=10,
            )
            self.assertAlmostEqual(
                state.unemployment_rate,
                state.unemployed_millions / max(0.1, state.active_labor_force_millions),
                places=12,
            )
            self.assertLess(
                abs(state.accounting_diagnostics["labor_market_residual_millions"]),
                1e-9,
            )
            self.assertLess(
                abs(state.accounting_diagnostics["population_flow_residual_millions"]),
                1e-6,
            )

    def test_current_price_income_partition_is_exact(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        for month in range(1, 25):
            state, _ = engine.step_month()
            total_decomposition = 0.0
            total_output = 0.0
            for sec in state.sectors.values():
                decomposed = (
                    sec.formal_labor_cost_nom
                    + sec.shadow_income_nom
                    + sec.operating_surplus_nom
                    + sec.housing_rental_pool_nom
                )
                self.assertAlmostEqual(sec.nominal_output, decomposed, places=8)
                total_decomposition += decomposed
                total_output += sec.nominal_output
            self.assertAlmostEqual(total_decomposition, total_output, places=8)
            self.assertLess(
                abs(state.accounting_diagnostics["income_decomposition_residual_bn"]),
                1e-6,
            )
            # The public operating balance is explicitly retained rather than
            # forced to zero or absorbed by an arbitrary surplus floor.
            public = state.sectors[SectorId.PUBLIC_SECTOR]
            self.assertAlmostEqual(
                state.public_operating_surplus_bn,
                public.operating_surplus_nom,
                places=8,
            )

    def test_treasury_and_debt_flow_identity(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        prev_debt = engine.state.fiscal.sovereign_debt_bn
        prev_tca = engine.state.fiscal.treasury_cash_account_bn
        for _ in range(60):
            state, _ = engine.step_month()
            cash_deficit = (
                state.fiscal.seasonal_primary_deficit_bn
                + state.fiscal.debt_interest_service_bn
            )
            realized = (
                state.fiscal.sovereign_debt_bn
                - prev_debt
                - (state.fiscal.treasury_cash_account_bn - prev_tca)
            )
            self.assertAlmostEqual(realized, cash_deficit, places=8)
            self.assertLess(
                abs(state.accounting_diagnostics["treasury_flow_residual_bn"]),
                1e-8,
            )
            self.assertGreaterEqual(
                state.fiscal.treasury_cash_account_bn,
                state.fiscal.treasury_cash_min_buffer_bn - 1e-9,
            )
            prev_debt = state.fiscal.sovereign_debt_bn
            prev_tca = state.fiscal.treasury_cash_account_bn

    def test_nominal_fiscal_cash_uses_explicit_deflator(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.state.exogenous.oil_price = engine.state.exogenous.oil_price_bar * 3.0
        max_deflator = 1.0
        for _ in range(24):
            state, _ = engine.step_month()
            fiscal = state.fiscal
            max_deflator = max(max_deflator, fiscal.government_expenditure_deflator)
            self.assertAlmostEqual(
                fiscal.primary_expenditure_bn - fiscal.ss_budget_transfer_bn,
                fiscal.real_primary_expenditure_bn
                * fiscal.government_expenditure_deflator,
                places=8,
            )
        self.assertGreater(max_deflator, 1.01)

    def test_automatic_budget_rolls_projection_and_accounts_ytd(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(6)
        state = engine.state
        projection = state.budget.projection
        self.assertEqual(projection.months_elapsed, 6)
        self.assertEqual(projection.months_remaining, 6)
        self.assertGreater(projection.ytd_revenue_bn, 0.0)
        self.assertGreater(projection.ytd_primary_expenditure_bn, 0.0)
        self.assertAlmostEqual(
            projection.ytd_balance_bn,
            projection.ytd_revenue_bn
            - projection.ytd_primary_expenditure_bn
            - projection.ytd_interest_bn,
            places=8,
        )
        for value in (
            projection.forecast_revenue_bn,
            projection.forecast_primary_expenditure_bn,
            projection.forecast_interest_bn,
            projection.forecast_balance_bn,
            projection.forecast_debt_gdp,
        ):
            self.assertTrue(math.isfinite(value))


class TestAutomaticBudgetLifecycle(unittest.TestCase):
    def test_october_proposal_december_approval_january_activation(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(9)
        self.assertIsNone(engine.state.budget.proposal)

        engine.run_simulation(1)  # October
        proposal = engine.state.budget.proposal
        self.assertIsNotNone(proposal)
        assert proposal is not None
        self.assertEqual(proposal.status, "DRAFT")
        self.assertEqual(proposal.proposed_year, 2)
        proposed_health = proposal.spending_real_bn["spend_healthcare_bn"]

        engine.run_simulation(1)  # November
        self.assertEqual(engine.state.budget.proposal.status, "DRAFT")
        engine.run_simulation(1)  # December
        self.assertEqual(engine.state.budget.proposal.status, "APPROVED")

        engine.run_simulation(1)  # January -> activation
        state = engine.state
        self.assertEqual(state.budget.active_budget_year, 2)
        self.assertFalse(state.budget.prorogued)
        self.assertAlmostEqual(
            state.fiscal.spend_healthcare_bn,
            proposed_health,
            places=10,
        )

    def test_rejection_causes_prorogation_and_rolls_over_baseline(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(10)
        baseline_health = engine.budget._snapshot_spending(engine.state)[
            "spend_healthcare_bn"
        ]
        engine.state.fiscal.spend_healthcare_bn = baseline_health + 1.5
        engine.budget.sync_proposal(engine.state)
        engine.budget.vote(engine.state, False, note="Parliament rejects the PGE")

        engine.run_simulation(3)  # November, December, January
        state = engine.state
        self.assertTrue(state.budget.prorogued)
        self.assertEqual(state.budget.phase, "PROROGUED")
        self.assertEqual(state.budget.active_budget_year, 1)
        self.assertEqual(state.budget.years_prorogued, 1)
        self.assertTrue(state.fiscal.budget_prorogued)
        self.assertAlmostEqual(
            state.fiscal.spend_healthcare_bn,
            baseline_health,
            places=10,
        )
        self.assertTrue(engine.budget.is_policy_locked(state))

    def test_no_vote_without_auto_approval_prorogues(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.state.budget.auto_approve = False
        engine.run_simulation(13)
        state = engine.state
        self.assertTrue(state.budget.prorogued)
        self.assertEqual(state.budget.phase, "PROROGUED")
        self.assertEqual(state.budget.active_budget_year, 1)

    def test_approved_proposal_applies_amended_real_appropriations(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(10)
        engine.state.fiscal.spend_healthcare_bn = 9.25
        engine.state.fiscal.vat_general = 0.22
        engine.budget.sync_proposal(engine.state)
        engine.budget.vote(engine.state, True, note="Amended PGE approved")
        engine.run_simulation(3)
        state = engine.state
        self.assertEqual(state.budget.active_budget_year, 2)
        self.assertAlmostEqual(state.fiscal.spend_healthcare_bn, 9.25, places=10)
        self.assertAlmostEqual(state.fiscal.vat_general, 0.22, places=10)

    def test_troika_bounds_discretionary_cuts_and_locks_levers(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        entry = {
            key: float(getattr(engine.state.fiscal, key))
            for key in BUDGET_SPENDING_KEYS
        }
        engine.state.fiscal.troika_memorandum_active = True
        engine.run_simulation(1)
        state = engine.state
        self.assertEqual(state.budget.phase, "TROIKA")
        self.assertAlmostEqual(state.budget.troika_cut_factor, 0.995, places=10)
        self.assertAlmostEqual(
            state.fiscal.spend_healthcare_bn,
            entry["spend_healthcare_bn"] * 0.995,
            places=10,
        )
        self.assertTrue(engine.budget.is_policy_locked(state))

        for _ in range(40):
            # Keep the crisis conditions binding so the test exercises the
            # full bounded adjustment path rather than a quick recovery.
            engine.state.fiscal.troika_memorandum_active = True
            engine.state.fiscal.sovereign_spread_bps = 600.0
            engine.state.annualized_deficit_to_gdp = 0.10
            state, _ = engine.step_month()
        self.assertEqual(state.budget.phase, "TROIKA")
        self.assertEqual(state.budget.active_budget_year, 1)
        self.assertGreaterEqual(state.budget.troika_cut_factor, 0.85 - 1e-12)
        self.assertAlmostEqual(state.budget.troika_cut_factor, 0.85, places=10)

    def test_preventive_fiscal_stability_rule_is_bounded_and_reversible(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.state.annualized_deficit_to_gdp = 0.10
        for _ in range(30):
            engine.budget._update_fiscal_stability_rule(engine.state)
        surcharge = engine.state.fiscal.automatic_fiscal_surcharge_gdp
        self.assertGreater(surcharge, 0.03)
        self.assertLessEqual(surcharge, 0.05)

        engine.state, _ = engine.step_month()
        fiscal = engine.state.fiscal
        self.assertAlmostEqual(
            fiscal.automatic_fiscal_surcharge_revenue_bn,
            fiscal.automatic_fiscal_surcharge_gdp
            * engine.state.monthly_nominal_gdp_bn,
            places=10,
        )
        self.assertGreater(fiscal.automatic_fiscal_surcharge_revenue_bn, 0.0)

        # Below the release threshold the temporary surcharge unwinds.
        engine.state.annualized_deficit_to_gdp = 0.01
        for _ in range(120):
            engine.budget._update_fiscal_stability_rule(engine.state)
        self.assertEqual(engine.state.fiscal.automatic_fiscal_surcharge_gdp, 0.0)

        # The Troika programme suspends the domestic rule.
        engine.state.fiscal.automatic_fiscal_surcharge_gdp = 0.02
        engine.state.budget.phase = "TROIKA"
        engine.state.annualized_deficit_to_gdp = 0.15
        engine.budget._update_fiscal_stability_rule(engine.state)
        self.assertAlmostEqual(
            engine.state.fiscal.automatic_fiscal_surcharge_gdp, 0.02, places=12
        )

    def test_one_hundred_twenty_month_deterministic_regression(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        history = engine.run_simulation(120)
        state = history[-1]
        for snap in history:
            for attr in (
                "monthly_gdp_bn",
                "unemployment_rate",
                "debt_to_gdp_ratio",
                "headline_cpi_annual",
                "total_household_net_wealth_bn",
            ):
                self.assertTrue(math.isfinite(float(getattr(snap, attr))))
            self.assertLess(
                abs(snap.accounting_diagnostics["treasury_flow_residual_bn"]),
                1e-7,
            )
            self.assertLess(
                abs(snap.accounting_diagnostics["income_decomposition_residual_bn"]),
                1e-6,
            )
            self.assertLess(
                abs(snap.accounting_diagnostics["labor_market_residual_millions"]),
                1e-8,
            )
        self.assertEqual(state.budget.phase, "ACTIVE")
        self.assertFalse(state.budget.prorogued)
        self.assertGreaterEqual(state.budget.active_budget_year, 2)
        self.assertGreater(state.annualized_gdp_bn, 1000.0)
        self.assertLess(state.annualized_gdp_bn, 1800.0)
        self.assertGreater(state.unemployment_rate, 0.04)
        self.assertLess(state.unemployment_rate, 0.25)
        self.assertGreater(state.debt_to_gdp_ratio, 0.20)
        self.assertLess(state.debt_to_gdp_ratio, 1.40)


if __name__ == "__main__":
    unittest.main()
