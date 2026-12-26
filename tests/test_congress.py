"""Political rules for the fictional Spanish legislature."""

import unittest

from fastapi.testclient import TestClient

from src.game import Campaign
from src.game.scenarios import apply_scenario
from src.soft_layer import VoteBreakdown
from src.soft_layer.congress import DISTRICTS, allocate_seats, count_party, general_election
from src.web.app import app


class TestCongress(unittest.TestCase):
    def setUp(self):
        self.game = Campaign(enable_stochastic_shocks=False)
        self.engine = self.game.politics
        self.state = self.engine.state

    def table(self, key):
        return self.engine.introduce_bill(key, "ordinary", self.game.hard.state, self.game.hard)

    def test_minority_cabinet_and_external_support(self):
        parties = self.state.blocs
        self.assertEqual(len(parties), 14)
        self.assertEqual({b.short_name: b.seats for b in parties.values() if b.government}, {"UC": 133})
        self.assertEqual({b.short_name: b.seats for b in parties.values() if b.confidence_partner}, {"RN": 52})
        self.assertEqual(parties["social"].seats, 117)
        ministers = [a.linked_bloc for a in self.state.stakeholders.values() if a.is_minister]
        self.assertEqual(ministers, ["government_core"] * 4)
        regional = [b for b in parties.values() if b.territory]
        self.assertEqual(len({b.negotiator for b in regional}), 9)
        for party in regional:
            self.assertEqual(self.state.stakeholders[party.negotiator].linked_bloc, party.bloc_id)

    def test_disciplined_abstention_and_simple_majority(self):
        vote = VoteBreakdown()
        count_party(vote, self.state.blocs["social"], 50)
        self.assertEqual(vote.abstentions, 116)
        self.assertFalse(VoteBreakdown(140, 140, 70).passes)
        self.assertTrue(VoteBreakdown(140, 139, 71).passes)

    def test_whip_only_affects_own_party_and_bill(self):
        bill = self.table("rent_cap")
        other = self.table("social_pact")
        before = self.engine.preview_vote(other)
        scores = self.engine.preview_vote(bill).bloc_support
        self.engine.whip_bill(bill.bill_id)
        scores["government_core"] += 12
        self.assertEqual(self.engine.preview_vote(bill).bloc_support, scores)
        self.assertEqual(self.engine.preview_vote(other), before)

    def test_amendment_and_consultation_follow_the_bill_deadline(self):
        bill = self.table("housing_supply")
        self.engine.amend_bill(bill.bill_id, "Consult councils before rezoning")
        self.assertEqual(len(bill.amendments), 1)
        self.engine.meet_stakeholder("south_whip", "conciliate")
        other = self.table("social_pact")
        support = self.engine.preview_vote(other).bloc_support["south"]
        self.engine.negotiate_pact(bill.bill_id, "south")
        self.assertEqual(self.engine.preview_vote(other).bloc_support["south"], support)
        self.engine.honor_promise("south_whip")
        promises = self.state.stakeholders["south_whip"].memory
        self.assertEqual({m.due_month: m.resolved for m in promises if m.kind == "PROMISE"},
                         {3: True, 6: False})
        self.game.step(3)
        with self.assertRaises(ValueError):
            self.engine.amend_bill(bill.bill_id, "Late change")

    def test_invalid_deals_do_not_cost_capital(self):
        bill = self.table("housing_supply")
        self.state.stakeholders["south_whip"].trust_score = 14
        capital = self.state.political_capital
        for key in ["national", "south", "missing"]:
            with self.assertRaises(ValueError):
                self.engine.negotiate_pact(bill.bill_id, key)
        self.assertEqual(self.state.political_capital, capital)

    def test_regional_abstention_flips_vote(self):
        client = TestClient(app)
        client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False, "story": False})
        p = client.post("/api/politics/bill", json={"definition_id": "housing_supply", "route": "ordinary"}).json()["politics"]
        key = p["bills"][0]["bill_id"]
        before = p["vote_previews"][key]
        self.assertFalse(before["passes"])
        deal = {"bill_id": key, "bloc_id": "south"}
        after = client.post("/api/politics/pact", json=deal).json()["politics"]
        vote = after["vote_previews"][key]
        self.assertTrue(vote["passes"])
        self.assertEqual(vote["nays"], before["nays"] - 4)
        self.assertEqual(vote["bloc_line"]["south"], "Abstain")
        self.assertEqual(after["blocs"]["national"]["support"], p["blocs"]["national"]["support"] - 2)
        self.assertEqual(client.post("/api/politics/pact", json=deal).status_code, 409)
        result = client.post("/api/step", json={"months": 3}).json()["politics"]["bills"][0]
        self.assertEqual(result["status"], "ENACTED")
        self.assertEqual(result["result"]["bloc_abstentions"]["south"], 4)

    def test_fragmented_congress_rejects_budget(self):
        apply_scenario(self.game, "fragmented_cortes")
        self.assertEqual(sum(b.seats for b in self.state.blocs.values()), 350)
        self.game.step(12)
        self.assertEqual(self.game.hard.state.budget.proposal.status, "REJECTED")
        self.game.step(1)
        self.assertTrue(self.game.hard.state.budget.prorogued)

    def test_censure_needs_alternative_majority(self):
        self.state.government_approval = 25
        for key in ["technocrat_baron", "oldguard_baron"]:
            self.state.stakeholders[key].ideological_satisfaction = -50
        self.state.censure_risk = 1
        self.engine._check_constructive_censure()
        self.assertEqual(self.state.campaign_status, "ACTIVE")
        self.state.blocs["national"].support = 30
        self.engine._check_constructive_censure()
        self.assertEqual(self.state.campaign_status, "OUSTED_BY_CENSURE")

    def test_constituency_limits_and_threshold(self):
        self.assertEqual(sum(len(sizes) for sizes, _ in DISTRICTS), 52)
        self.assertEqual(allocate_seats({"a": 98, "b": 2}, 50), {"a": 50})
        _, seats = general_election(self.state, 34, 50)
        self.assertEqual(sum(seats.values()), 350)
        self.assertGreater(seats["horizon"], 0)
        for key, party in self.state.blocs.items():
            if party.territory:
                self.assertLessEqual(seats[key], sum(sum(sizes) for sizes, local in DISTRICTS if key in local))
