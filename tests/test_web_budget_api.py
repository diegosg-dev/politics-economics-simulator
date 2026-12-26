"""API-level checks for the automatic budget panel and prorogation locks."""

from __future__ import annotations

import unittest

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover - optional web dependency
    TestClient = None  # type: ignore[assignment]

from src.web.app import app


@unittest.skipIf(TestClient is None, "FastAPI TestClient is not installed")
class TestBudgetAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        response = self.client.post(
            "/api/reset",
            json={"seed": 42, "enable_stochastic_shocks": False, "story": False},
        )
        self.assertEqual(response.status_code, 200)

    def test_october_proposal_rejection_prorogation_and_lever_lock(self) -> None:
        response = self.client.post("/api/step", json={"months": 10})
        self.assertEqual(response.status_code, 200)
        budget = response.json()["current"]["budget"]
        self.assertEqual(budget["proposal"]["status"], "DRAFT")
        self.assertEqual(budget["phase"], "ACTIVE")

        response = self.client.post(
            "/api/budget/action",
            json={"action": "reject", "note": "Test rejection"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["current"]["budget"]["proposal"]["status"], "REJECTED"
        )

        response = self.client.post("/api/step", json={"months": 3})
        budget = response.json()["current"]["budget"]
        self.assertEqual(budget["phase"], "PROROGUED")
        self.assertTrue(budget["prorogued"])
        self.assertTrue(budget["policy_locked"])

        response = self.client.post(
            "/api/levers", json={"spend_healthcare_bn": 9.9}
        )
        self.assertEqual(response.status_code, 409)
        detail = response.json()["detail"]
        self.assertIn("spend_healthcare_bn", detail["locked_fields"])

        # Emergency toggles remain available during prorogation.
        response = self.client.post(
            "/api/levers", json={"erte_decree_active": True}
        )
        self.assertEqual(response.status_code, 200)

    def test_automatic_december_approval_and_january_activation(self) -> None:
        response = self.client.post("/api/step", json={"months": 12})
        budget = response.json()["current"]["budget"]
        self.assertEqual(budget["proposal"]["status"], "APPROVED")

        response = self.client.post("/api/step", json={"months": 1})
        budget = response.json()["current"]["budget"]
        self.assertEqual(budget["active_budget_year"], 2)
        self.assertFalse(budget["prorogued"])
        self.assertEqual(budget["phase"], "ACTIVE")

    def test_budget_toggles_round_trip_through_api(self) -> None:
        response = self.client.post(
            "/api/budget/action",
            json={"action": "set_auto_approve", "auto_approve": False},
        )
        self.assertFalse(response.json()["current"]["budget"]["auto_approve"])

        response = self.client.post(
            "/api/budget/action",
            json={"action": "set_enabled", "enabled": False},
        )
        self.assertFalse(response.json()["current"]["budget"]["enabled"])

        response = self.client.get("/api/budget")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["enabled"])


if __name__ == "__main__":
    unittest.main()
