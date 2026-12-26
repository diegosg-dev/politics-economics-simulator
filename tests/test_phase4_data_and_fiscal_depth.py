"""Phase 4: Data Explorer registry, fiscal indexation, distribution and banking depth."""

from __future__ import annotations

import math
import unittest

from fastapi.testclient import TestClient

from src.hard_layer import HardLayerEngine
from src.web.app import app
from src.web.data_catalog import CATALOG, resolve_value


class TestDataExplorer(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        response = self.client.post(
            "/api/reset", json={"seed": 42, "enable_stochastic_shocks": False}
        )
        self.assertEqual(response.status_code, 200)

    def test_every_registered_series_resolves_on_the_baseline_snapshot(self) -> None:
        state = self.client.get("/api/state").json()
        politics = state["politics"]
        hard = state["current"]
        selectors = {
            "cohorts": ["2"],
            "sectors": ["3"],
            "blocs": ["government_core"],
            "stakeholders": ["regional_baron"],
        }
        self.assertGreaterEqual(len(CATALOG), 400)
        failures = []
        for spec in CATALOG.values():
            source = politics if spec.source == "politics" else hard
            selector = None
            if spec.selector:
                selector = selectors[spec.selector][0]
            try:
                value = resolve_value(source, spec, selector)
                self.assertTrue(math.isfinite(value))
            except Exception as exc:  # The registry test intentionally fails loudly here.
                failures.append((spec.series_id, repr(exc)))
        self.assertEqual(failures, [])

    def test_filtered_series_and_transforms_round_trip(self) -> None:
        self.client.post("/api/step", json={"months": 4})
        request = {
            "series_ids": [
                "hard.unemployment_rate",
                "hard.cohorts.2.disposable_income",
                "politics.government_approval",
            ],
            "selectors": {"cohorts": ["2"]},
            "month_from": 2,
            "month_to": 4,
            "transform": "PCT_CHANGE",
        }
        response = self.client.post("/api/data/series", json=request)
        self.assertEqual(response.status_code, 200)
        rows = response.json()["rows"]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["points"] for row in rows))
        self.assertTrue(all(row["unit"] == "% change / month" for row in rows))

        export = self.client.post("/api/data/export", json=request)
        self.assertEqual(export.status_code, 200)
        self.assertTrue(export.text.startswith("series_id,label,selector_id"))
        self.assertGreater(len(export.text.splitlines()), 4)

    def test_unknown_series_is_rejected_without_path_access(self) -> None:
        response = self.client.post(
            "/api/data/series",
            json={"series_ids": ["accounting.not_a_real_field"], "transform": "LEVEL"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("unknown_series", response.json()["detail"])

    def test_explorer_page_is_served_and_linked(self) -> None:
        page = self.client.get("/explorer")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Data Explorer", page.text)
        self.assertIn("/api/data/catalog", page.text)
        dashboard = self.client.get("/")
        self.assertIn('href="/explorer"', dashboard.text)


class TestFiscalIndexation(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})

    def test_nine_explicit_program_rules_are_active(self) -> None:
        payload = self.client.get("/api/budget/indexation").json()
        self.assertEqual(len(payload["rules"]), 9)
        self.assertTrue(all(rule["enabled"] for rule in payload["rules"]))
        self.assertIn("spend_healthcare_bn", payload["approved_spending_real_bn"])

    def test_rule_update_changes_real_driver_and_nominal_premium(self) -> None:
        before = self.client.get("/api/state").json()
        initial_health = before["current"]["fiscal"]["spend_healthcare_bn"]
        response = self.client.post(
            "/api/budget/indexation",
            json={
                "program": "spend_healthcare_bn",
                "real_driver": "fixed_real",
                "real_elasticity": 0.0,
                "cost_inflation_premium": 0.15,
                "enabled": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        rule = next(rule for rule in payload["current"]["budget_indexation"]["rules"] if rule["program"] == "spend_healthcare_bn")
        self.assertEqual(rule["real_driver"], "fixed_real")
        self.assertEqual(rule["cost_inflation_premium"], 0.15)
        # A fixed real rule preserves the authorized real level.
        self.assertAlmostEqual(
            payload["current"]["fiscal"]["spend_healthcare_bn"], initial_health, places=10
        )
        # The cost premium raises nominal conversion relative to the raw GDP deflator.
        self.assertGreater(
            payload["current"]["fiscal"]["government_expenditure_deflator"],
            payload["current"]["gdp_price_deflator"] * 0.999,
        )

    def test_invalid_rule_and_locked_rules_are_rejected(self) -> None:
        response = self.client.post(
            "/api/budget/indexation", json={"program": "not_a_program"}
        )
        self.assertEqual(response.status_code, 400)
        self.client.post(
            "/api/budget/action", json={"action": "force_prorogation"}
        )
        response = self.client.post(
            "/api/budget/indexation",
            json={"program": "spend_healthcare_bn", "real_elasticity": 0.2},
        )
        self.assertEqual(response.status_code, 409)

    def test_approved_baseline_is_preserved_across_prorogation(self) -> None:
        self.client.post("/api/step", json={"months": 10})
        state = self.client.get("/api/state").json()["current"]
        indexed_health = state["fiscal"]["spend_healthcare_bn"]
        self.client.post("/api/budget/action", json={"action": "reject", "note": "Prorogation test"})
        response = self.client.post("/api/step", json={"months": 3})
        budget = response.json()["current"]["budget"]
        self.assertTrue(budget["prorogued"])
        self.assertAlmostEqual(
            response.json()["current"]["fiscal"]["spend_healthcare_bn"],
            indexed_health,
            places=10,
        )


class TestEconomicDepth(unittest.TestCase):
    def test_income_distribution_measures_are_finite_and_ordered(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        initial = engine.state.income_distribution
        self.assertAlmostEqual(initial.disposable_income_gini, 0.34, places=6)
        engine.run_simulation(30)
        dist = engine.state.income_distribution
        for value in (
            dist.disposable_income_gini,
            dist.relative_poverty_rate,
            dist.relative_poverty_gap_pct,
            dist.palma_ratio,
            dist.housing_cost_overburden_rate,
            dist.mortgage_service_stress_rate,
        ):
            self.assertTrue(math.isfinite(value))
        self.assertGreaterEqual(dist.top_10_income_share, dist.bottom_50_income_share)
        self.assertGreater(dist.palma_ratio, 0.4)
        self.assertLess(dist.disposable_income_gini, 0.75)

    def test_credit_supply_penalty_propagates_to_household_credit(self) -> None:
        healthy = HardLayerEngine(seed=17, enable_stochastic_shocks=False)
        healthy.run_simulation(2)
        healthy_supply = healthy.state.banking.credit_supply_index
        healthy_household_credit = sum(
            cohort.new_credit_monthly_bn for cohort in healthy.state.cohorts.values()
        )

        stressed = HardLayerEngine(seed=17, enable_stochastic_shocks=False)
        stressed.run_simulation(2)
        stressed.state.bank_car_ratio = 0.070
        stressed.state.bank_npl_ratio = 0.120
        stressed.step_month()
        stressed_supply = stressed.state.banking.credit_supply_index
        stressed_household_credit = sum(
            cohort.new_credit_monthly_bn for cohort in stressed.state.cohorts.values()
        )
        self.assertLess(stressed_supply, healthy_supply)
        self.assertLess(stressed_household_credit, healthy_household_credit)

    def test_banking_balance_sheet_is_consistent_with_car_and_rwa(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(24)
        state = engine.state
        bank = state.banking
        expected_rwa = (
            0.35 * bank.household_loans_bn
            + 0.90 * bank.corporate_loans_bn
            + 0.25 * bank.sovereign_exposure_bn
        )
        self.assertAlmostEqual(bank.risk_weighted_assets_bn, expected_rwa, places=8)
        self.assertAlmostEqual(
            bank.bank_equity_bn,
            state.bank_car_ratio * expected_rwa,
            places=8,
        )
        self.assertTrue(math.isfinite(bank.net_bank_profit_bn))
        self.assertGreater(bank.total_private_loans_bn, 1000.0)

    def test_cyclically_adjusted_fiscal_aggregates_are_closed(self) -> None:
        engine = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
        engine.run_simulation(18)
        state = engine.state
        fiscal = state.fiscal
        expected_primary = (
            (fiscal.total_tax_revenue_bn - fiscal.primary_expenditure_bn)
            / max(1.0, state.monthly_nominal_gdp_bn)
        )
        self.assertAlmostEqual(fiscal.primary_balance_gdp, expected_primary, places=10)
        self.assertTrue(math.isfinite(fiscal.structural_balance_gdp))
        self.assertTrue(math.isfinite(fiscal.cyclically_adjusted_balance_gdp))
        self.assertLess(abs(fiscal.output_gap_gdp), 0.12)
        # Interest costs about 3% of GDP, so a near-balanced primary budget is a real deficit.
        self.assertLess(fiscal.structural_balance_gdp, 0.0)

    def test_long_integrated_campaign_remains_finite(self) -> None:
        engine = HardLayerEngine(seed=88, enable_stochastic_shocks=True)
        for state in engine.run_simulation(120):
            dist = state.income_distribution
            bank = state.banking
            for value in (
                state.monthly_gdp_bn,
                state.unemployment_rate,
                dist.disposable_income_gini,
                dist.relative_poverty_rate,
                bank.credit_supply_index,
                bank.net_bank_profit_bn,
            ):
                self.assertTrue(math.isfinite(value))


class TestIndexationAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})

    def test_indexation_rules_round_trip_through_payload(self) -> None:
        response = self.client.post(
            "/api/budget/indexation",
            json={
                "program": "spend_regional_transfers_bn",
                "real_driver": "fixed_real",
                "real_elasticity": 0.0,
                "cost_inflation_premium": 0.2,
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        rule = next(rule for rule in payload["current"]["budget_indexation"]["rules"] if rule["program"] == "spend_regional_transfers_bn")
        self.assertEqual(rule["real_driver"], "fixed_real")
        self.assertEqual(rule["cost_inflation_premium"], 0.2)
        self.assertIn("budget_indexation", payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
