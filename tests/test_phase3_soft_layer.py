"""Phase 3 political proxy, legislation, campaign and API verification."""

from __future__ import annotations

import unittest
from unittest import mock

from fastapi.testclient import TestClient

from src.game import Campaign
from src.hard_layer import SectorId, TargetVariable
from src.soft_layer import BILL_CATALOG
from src.web.app import app


class TestPoliticalEngine(unittest.TestCase):
    def test_initial_roster_and_parliament_are_complete(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        politics = campaign.politics.state
        self.assertEqual(len(politics.stakeholders), 36)
        self.assertEqual(sum(bloc.seats for bloc in politics.blocs.values()), 350)
        self.assertGreaterEqual(len(BILL_CATALOG), 7)

    @mock.patch("src.soft_layer.engine.VOTE_SWING", 0.0)  # Parties vote as counted
    def test_ordinary_bill_waits_three_months_then_uses_clamped_bridge(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        initial_capital = campaign.politics.state.political_capital
        bill = campaign.politics.introduce_bill(
            "social_pact", "ordinary", campaign.hard.state, campaign.hard
        )
        self.assertLess(campaign.politics.state.political_capital, initial_capital)
        self.assertEqual(bill.status, "IN_PARLIAMENT")
        self.assertEqual(bill.vote_month, 3)
        self.assertEqual(len(campaign.hard.bridge.active_schedules), 0)

        campaign.step(2)
        self.assertEqual(bill.status, "IN_PARLIAMENT")
        campaign.step(1)
        self.assertEqual(bill.status, "ENACTED")
        self.assertIsNotNone(bill.result)
        assert bill.result is not None
        self.assertGreaterEqual(bill.result.ayes, 176)
        self.assertEqual(
            bill.result.ayes + bill.result.nays + bill.result.abstentions,
            350,
        )
        offsets, _ = campaign.hard.bridge.compute_clamped_offsets(3)
        self.assertGreater(offsets[TargetVariable.WAGE_MODERATION_PACT], 0.0)
        self.assertEqual(len(campaign.hard.bridge.active_schedules), 2)

    @mock.patch("src.soft_layer.engine.COURT_ANNULS", 1.0)
    def test_nonurgent_decree_is_annulled_and_schedules_are_revoked(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        bill = campaign.politics.introduce_bill(
            "energy_relief", "decree", campaign.hard.state, campaign.hard, False
        )
        self.assertEqual(bill.status, "ENACTED")
        self.assertEqual(len(campaign.hard.bridge.active_schedules), 2)
        campaign.step(1)
        first_month_offsets, _ = campaign.hard.bridge.compute_clamped_offsets(1)
        self.assertLess(first_month_offsets[TargetVariable.EXPECTED_INFLATION_NUDGE], 0.0)
        campaign.step(6)
        self.assertEqual(bill.status, "ANNULLED")
        self.assertEqual(campaign.hard.bridge.active_schedules, [])
        self.assertLess(campaign.politics.state.institutional_legitimacy, 81.0)

    def test_meetings_create_persistent_promises_that_can_be_honoured(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        politics = campaign.politics
        actor = politics.state.stakeholders["regional_baron"]
        trust = actor.trust_score
        politics.meet_stakeholder(actor.stakeholder_id, "conciliate")
        promise = next(m for m in actor.memory if m.kind == "PROMISE")
        self.assertFalse(promise.resolved)
        self.assertEqual(promise.due_month, 6)
        politics.honor_promise(actor.stakeholder_id)
        self.assertTrue(promise.resolved)
        self.assertTrue(any(m.kind == "PROMISE_KEPT" for m in actor.memory))
        self.assertGreater(actor.trust_score, trust)

    def test_inbox_response_changes_actor_and_message_state(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        campaign.step(1)
        item = next(c for c in campaign.politics.state.correspondence if c.status == "UNREAD")
        campaign.politics.respond_correspondence(item.correspondence_id, "delegate")
        self.assertEqual(item.status, "REPLIED")
        with self.assertRaises(ValueError):
            campaign.politics.respond_correspondence(item.correspondence_id, "delegate")

    def test_alienation_creates_bounded_regional_and_union_friction(self) -> None:
        campaign = Campaign(enable_stochastic_shocks=False)
        campaign.politics.state.stakeholders["regional_baron"].ideological_satisfaction = -80.0
        campaign.politics.state.stakeholders["industrial_unions"].ideological_satisfaction = -80.0
        campaign.politics.state.stakeholders["service_unions"].ideological_satisfaction = -80.0
        campaign.politics.prepare_month(1, campaign.hard.state, campaign.hard)
        self.assertLess(campaign.hard.state.fiscal.regional_execution_multiplier, 0.95)
        self.assertGreater(
            campaign.hard.state.sectors[SectorId.HEAVY_INDUSTRY_AUTO].strike_disruption,
            0.0,
        )

    def test_month_48_election_and_legacy_close_the_campaign(self) -> None:
        campaign = Campaign(seed=7, enable_stochastic_shocks=True)
        campaign.step(48)
        politics = campaign.politics.state
        self.assertEqual(politics.campaign_status, "TERM_COMPLETE")
        self.assertIsNotNone(politics.election)
        assert politics.election is not None
        self.assertEqual(sum(politics.election.seats.values()), 350)
        self.assertAlmostEqual(sum(politics.election.vote_shares.values()), 100.0, places=8)
        self.assertIn(politics.election.outcome, {"RE_ELECTED", "COALITION_REQUIRED", "DEFEATED"})
        self.assertEqual(len(politics.legacy), 6)
        for value in politics.legacy.values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 100.0)
        for actor in politics.stakeholders.values():
            self.assertGreaterEqual(actor.trust_score, -100.0)
            self.assertLessEqual(actor.trust_score, 100.0)
            self.assertGreaterEqual(actor.ideological_satisfaction, -100.0)
            self.assertLessEqual(actor.ideological_satisfaction, 100.0)

    def test_campaign_is_deterministic_for_a_seed(self) -> None:
        first = Campaign(seed=19, enable_stochastic_shocks=True)
        second = Campaign(seed=19, enable_stochastic_shocks=True)
        first.step(12)
        second.step(12)
        self.assertAlmostEqual(first.hard.state.monthly_gdp_bn, second.hard.state.monthly_gdp_bn, places=10)
        self.assertAlmostEqual(first.politics.state.political_capital, second.politics.state.political_capital, places=10)
        self.assertEqual(
            [n.headline for n in first.politics.state.news[-4:]],
            [n.headline for n in second.politics.state.news[-4:]],
        )


class TestPoliticalAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        response = self.client.post(
            "/api/reset", json={"seed": 42, "enable_stochastic_shocks": False}
        )
        self.assertEqual(response.status_code, 200)

    def test_priority_is_optional_and_limited_to_current_month(self) -> None:
        url = "/api/politics/priority"
        choice = {"priority": "coalition", "month": 0}
        data = self.client.post(url, json=choice).json()
        self.assertEqual(data["politics"]["political_capital"], 68)
        self.assertEqual(data["politics"]["government_cohesion"], 81)
        self.assertEqual(self.client.post(url, json=choice).status_code, 409)
        data = self.client.post("/api/step", json={"months": 1}).json()
        self.assertIsNone(data["politics"]["monthly_priority"])
        self.assertEqual(data["political_history"][0]["monthly_priority"], "coalition")
        self.assertEqual(self.client.post(url, json=choice).status_code, 409)
        choice["month"] = 1
        self.assertEqual(self.client.post(url, json=choice).status_code, 200)

    def test_campaign_fast_forward_stops_at_election(self) -> None:
        data = self.client.post("/api/step", json={"months": 51, "stop_at_term": True}).json()
        self.assertEqual(data["politics"]["month_tick"], 48)
        response = self.client.post("/api/politics/priority", json={"priority": "party", "month": 48})
        self.assertEqual(response.status_code, 409)

    def test_custom_bill_reaches_the_floor(self) -> None:
        response = self.client.post("/api/dmaster/bill/introduce", json={
            "title": "Housing supply", "text": "Build more affordable housing.", "route": "ordinary"
        })
        self.assertEqual(response.status_code, 200)
        bill = response.json()["politics"]["bills"][0]
        self.assertEqual(bill["vote_month"], 3)
        data = self.client.post("/api/step", json={"months": 3}).json()
        self.assertIn(data["politics"]["bills"][0]["status"], ("ENACTED", "REJECTED"))

    def test_bill_meeting_inbox_and_election_payload_round_trip(self) -> None:
        response = self.client.post(
            "/api/politics/bill",
            json={"definition_id": "social_pact", "route": "ordinary"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        bill = payload["politics"]["bills"][0]
        self.assertIn(bill["bill_id"], payload["politics"]["vote_previews"])
        self.assertGreaterEqual(len(payload["bill_catalog"]), 7)

        response = self.client.post(
            "/api/politics/whip", json={"bill_id": bill["bill_id"]}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["politics"]["bills"][0]["whip_used"])

        response = self.client.post(
            "/api/politics/meeting",
            json={"stakeholder_id": "regional_baron", "approach": "conciliate"},
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            "/api/politics/promise", json={"stakeholder_id": "regional_baron"}
        )
        self.assertEqual(response.status_code, 200)
        memory = response.json()["politics"]["stakeholders"]["regional_baron"]["memory"]
        self.assertTrue(any(entry["kind"] == "PROMISE_KEPT" for entry in memory))

        response = self.client.post("/api/step", json={"months": 3})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["politics"]["bills"][0]["status"], "ENACTED")
        item = next(c for c in payload["politics"]["correspondence"] if c["status"] == "UNREAD")
        response = self.client.post(
            "/api/politics/correspondence",
            json={"correspondence_id": item["correspondence_id"], "response": "dismiss"},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post("/api/step", json={"months": 45})
        politics = response.json()["politics"]
        self.assertEqual(politics["campaign_status"], "TERM_COMPLETE")
        self.assertIsNotNone(politics["election"])
        self.assertTrue(politics["legacy"])

    def test_invalid_political_action_returns_conflict(self) -> None:
        response = self.client.post(
            "/api/politics/bill",
            json={"definition_id": "not-a-bill", "route": "ordinary"},
        )
        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
