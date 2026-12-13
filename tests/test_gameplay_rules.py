"""Gameplay rules: campaign end, the parliamentary PGE, decree convalidation,
drafted bills, LLM clamping and the anti-exploit limits on player actions."""

from __future__ import annotations

import unittest
from unittest import mock

from fastapi.testclient import TestClient

from src.dmaster.dialogue import ConversationalDialogueEngine, DialogueTurnOutput
from src.dmaster.drafting import MAX_DRAFTED_PAYLOADS, DraftedBillAnalysis, sanitize_analysis
from src.dmaster.proxies import BatchProxyEngines, StakeholderInboxItem, WorldPulseOutput
from src.game import Campaign
from src.game.scenarios import SCENARIOS, apply_scenario
from src.hard_layer import ClampedPolicyPayload, HardLayerEngine, ImpactTier, LagArchetype, TargetVariable
from src.soft_layer.engine import MAX_AMENDMENTS_PER_BILL
from src.soft_layer.state import VoteBreakdown
from src.web import app as web


def _payload(target: TargetVariable, policy_id: str = "custom_bill:x") -> ClampedPolicyPayload:
    return ClampedPolicyPayload(
        source_agent="Test_Agent",
        policy_id=policy_id,
        target_variable=target,
        impact_tier=ImpactTier.MINOR_INCREASE,
        lag_archetype=LagArchetype.PERSISTENT,
    )


def _failing_vote(*_args, **_kwargs) -> VoteBreakdown:
    return VoteBreakdown(ayes=150, nays=180, abstentions=20)


class TestCampaignEnd(unittest.TestCase):
    def test_campaign_stops_at_the_election(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        self.assertEqual(camp.step(60), 48)
        self.assertTrue(camp.is_over)
        self.assertEqual(camp.politics.state.campaign_status, "TERM_COMPLETE")
        self.assertIsNotNone(camp.politics.state.election)
        with self.assertRaises(ValueError):
            camp.step_month()
        with self.assertRaises(ValueError):
            camp.politics.meet_stakeholder("employers", "listen")

    def test_censure_ends_the_campaign_with_a_legacy(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        pol = camp.politics.state
        for _ in range(6):
            for baron in ("technocrat_baron", "oldguard_baron", "regional_baron"):
                pol.stakeholders[baron].ideological_satisfaction = -90.0
            pol.government_approval = 10.0
            if camp.is_over:
                break
            camp.step_month()
        self.assertEqual(pol.campaign_status, "OUSTED_BY_CENSURE")
        self.assertIn("historical_legacy", pol.legacy)
        self.assertTrue(camp.is_over)

    def test_web_refuses_to_step_after_the_end(self) -> None:
        client = TestClient(web.app)
        client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})
        state = client.post("/api/step", json={"months": 60}).json()
        self.assertEqual(state["current"]["month_tick"], 48)
        self.assertTrue(state["politics"]["campaign_over"])
        self.assertEqual(client.post("/api/step", json={"months": 1}).status_code, 409)


class TestParliamentaryBudget(unittest.TestCase):
    def test_congress_not_auto_approval_decides_the_pge(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        self.assertTrue(camp.hard.state.budget.auto_approve)  # the sandbox default stays on
        with mock.patch.object(type(camp.politics), "preview_budget_vote", _failing_vote):
            camp.step(12)
        budget = camp.hard.state.budget
        self.assertEqual(budget.proposal.status, "REJECTED")
        self.assertFalse(camp.politics.state.budget_votes[-1]["passed"])
        camp.step(1)
        self.assertTrue(budget.prorogued)
        self.assertEqual(budget.phase, "PROROGUED")

    def test_baseline_pge_passes_and_is_recorded(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        camp.step(12)
        vote = camp.politics.state.budget_votes[-1]
        self.assertTrue(vote["passed"])
        self.assertEqual(vote["month"], 12)
        self.assertEqual(camp.hard.state.budget.proposal.status, "APPROVED")

    def test_regional_transfers_buy_regional_votes(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        camp.step(10)
        before = camp.budget_vote_preview().bloc_ayes["regional_allies"]
        camp.hard.state.fiscal.spend_regional_transfers_bn *= 1.10
        camp.hard.budget.sync_proposal(camp.hard.state)
        after = camp.budget_vote_preview().bloc_ayes["regional_allies"]
        self.assertGreater(after, before)

    def test_budget_whip_is_once_per_budget(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        camp.step(10)
        before = camp.budget_vote_preview().ayes
        camp.whip_budget()
        self.assertGreaterEqual(camp.budget_vote_preview().ayes, before)
        with self.assertRaises(ValueError):
            camp.whip_budget()

    def test_web_budget_actions_respect_congress(self) -> None:
        client = TestClient(web.app)
        client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})
        state = client.post("/api/step", json={"months": 10}).json()
        self.assertIsNotNone(state["politics"]["budget_vote_preview"])
        self.assertEqual(client.post("/api/budget/action", json={"action": "approve"}).status_code, 409)
        res = client.post("/api/budget/action", json={"action": "withdraw"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["current"]["budget"]["proposal"]["status"], "REJECTED")


class TestDecreesAndBills(unittest.TestCase):
    def test_failed_convalidation_repeals_the_decree(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        analysis = DraftedBillAnalysis(
            title="Unpopular Decree",
            summary="Nobody likes it.",
            route="decree",
            is_urgent_necessity=True,
            bloc_alignment={bloc: -30.0 for bloc in camp.politics.state.blocs},
            payloads=[_payload(TargetVariable.STATE_CAPACITY_XI)],
        )
        bill = camp.politics.introduce_drafted_bill(
            sanitize_analysis(analysis, "Unpopular Decree", "decree"), camp.hard.state, camp.hard
        )
        self.assertEqual(bill.status, "ENACTED")
        self.assertTrue(any(s.payload.policy_id.startswith(bill.bill_id) for s in camp.hard.bridge.active_schedules))
        camp.step(1)
        self.assertEqual(bill.status, "DEROGATED")
        self.assertFalse(bill.convalidated)
        self.assertFalse(any(s.payload.policy_id.startswith(bill.bill_id) for s in camp.hard.bridge.active_schedules))

    def test_drafted_bill_alignment_drives_the_whip_count(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)

        def table(alignment: float):
            analysis = DraftedBillAnalysis(
                title=f"Bill {alignment}",
                summary="",
                bloc_alignment={bloc: alignment for bloc in camp.politics.state.blocs},
                payloads=[_payload(TargetVariable.INSTITUTIONAL_CREDIBILITY)],
            )
            bill = camp.politics.introduce_drafted_bill(
                sanitize_analysis(analysis, "x", "ordinary"), camp.hard.state, camp.hard
            )
            return camp.politics.preview_vote(bill).ayes

        self.assertGreater(table(25.0), table(-25.0))

    def test_amendments_are_capped_and_cost_capital(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        bill = camp.politics.introduce_bill("social_pact", "ordinary", camp.hard.state, camp.hard)
        capital = camp.politics.state.political_capital
        for i in range(MAX_AMENDMENTS_PER_BILL):
            camp.politics.amend_bill(bill.bill_id, f"Amendment number {i}")
        self.assertLess(camp.politics.state.political_capital, capital)
        with self.assertRaises(ValueError):
            camp.politics.amend_bill(bill.bill_id, "One amendment too many")

    def test_labour_reform_lowers_the_temporary_share(self) -> None:
        def temp_share(reform: bool) -> float:
            engine = HardLayerEngine(seed=1, enable_stochastic_shocks=False)
            if reform:
                engine.apply_clamped_policy(ClampedPolicyPayload(
                    source_agent="Test_Agent",
                    policy_id="bill-test:temp",
                    target_variable=TargetVariable.TEMP_CONTRACT_SUBSTITUTION,
                    impact_tier=ImpactTier.MINOR_DECREASE,
                    lag_archetype=LagArchetype.PERSISTENT,
                ))
            engine.run_simulation(12)
            sectors = [s for j, s in engine.state.sectors.items() if int(j) != 7]
            return sum(s.labor_temporales for s in sectors) / sum(s.formal_labor for s in sectors)

        self.assertLess(temp_share(True), temp_share(False) - 0.005)


class TestGeneratedOutputIsClamped(unittest.TestCase):
    def test_sanitize_analysis_bounds_everything(self) -> None:
        targets = list(TargetVariable)
        wild = DraftedBillAnalysis(
            title="Everything Act",
            summary="x" * 5000,
            route="decree",
            political_cost=0.0,
            controversy=9.0,
            constitutional_challenge_risk="apocalyptic",
            bloc_alignment={"government_core": 500.0, "martians": 40.0},
            payloads=[_payload(t) for t in targets] + [_payload(targets[0])],
        )
        clean = sanitize_analysis(wild, "Everything Act", "ordinary")
        self.assertEqual(clean.route, "ordinary")
        self.assertEqual(len(clean.payloads), MAX_DRAFTED_PAYLOADS)
        self.assertEqual(len({p.target_variable for p in clean.payloads}), MAX_DRAFTED_PAYLOADS)
        self.assertGreaterEqual(clean.political_cost, 6.0 + 2.0 * MAX_DRAFTED_PAYLOADS)
        self.assertLessEqual(clean.controversy, 0.95)
        self.assertEqual(clean.bloc_alignment["government_core"], 30.0)
        self.assertNotIn("martians", clean.bloc_alignment)
        self.assertEqual(clean.constitutional_challenge_risk, "MODERATE")
        self.assertLessEqual(len(clean.summary), 600)

    def test_repeated_chat_has_diminishing_returns(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        actor = camp.politics.state.stakeholders["regional_baron"]
        bloc = camp.politics.state.blocs["regional_allies"]
        trust0, support0 = actor.trust_score, bloc.support
        flattering = DialogueTurnOutput(spoken_reply="Yes.", trust_delta=12.0, bloc_support_delta=8.0)
        with mock.patch.object(ConversationalDialogueEngine, "converse", return_value=flattering):
            for _ in range(6):
                camp.converse("regional_baron", "Transfers are safe.")
        self.assertAlmostEqual(actor.trust_score - trust0, 12.0 * (1.0 + 0.5 + 0.25))
        self.assertAlmostEqual(bloc.support - support0, 8.0)

    def test_commitments_are_validated_and_judged_by_direction(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        actor = camp.politics.state.stakeholders["employers"]
        bogus = DialogueTurnOutput(
            spoken_reply="Deal.",
            extracted_commitment="Abolish gravity",
            commitment_key="__class__",
            commitment_threshold=1.0,
            commitment_due_month=999,
        )
        with mock.patch.object(ConversationalDialogueEngine, "converse", return_value=bogus):
            camp.converse("employers", "Deal?")
        entry = actor.memory[-1]
        self.assertIsNone(entry.verifiable_key)
        self.assertLessEqual(entry.due_month, camp.month + 18)

        rate = camp.hard.state.fiscal.corporate_tax_rate
        keep_low = DialogueTurnOutput(
            spoken_reply="Deal.",
            extracted_commitment="Do not raise corporate tax",
            commitment_key="corporate_tax_rate",
            commitment_threshold=rate,
            commitment_direction="at_most",
            commitment_due_month=camp.month + 2,
        )
        with mock.patch.object(ConversationalDialogueEngine, "converse", return_value=keep_low):
            camp.converse("employers", "Deal?")
        # The informal assurance can be honoured with capital; the fiscal one cannot.
        camp.politics.honor_promise("employers")
        with self.assertRaisesRegex(ValueError, "policy target"):
            camp.politics.honor_promise("employers")
        camp.step(4)
        self.assertTrue(any(m.kind == "PROMISE_KEPT" for m in actor.memory))

    def test_inbox_drops_unknown_senders_and_duplicates(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        pulse = WorldPulseOutput(inbox_items=[
            StakeholderInboxItem(stakeholder_id="ghost", kind="WARNING", subject="Boo", body="..."),
            StakeholderInboxItem(stakeholder_id="brussels", kind="NONSENSE", subject="A", body="..."),
            StakeholderInboxItem(stakeholder_id="brussels", kind="WARNING", subject="B", body="..."),
        ])
        with mock.patch.object(BatchProxyEngines, "run_world_pulse", return_value=pulse):
            camp.step(1)
        letters = camp.politics.state.correspondence
        self.assertEqual([c.sender_id for c in letters], ["brussels"])
        self.assertEqual(letters[0].kind, "INQUIRY")


class TestScenarios(unittest.TestCase):
    def test_every_scenario_starts_and_unknown_ones_are_rejected(self) -> None:
        for scenario_id in SCENARIOS:
            camp = Campaign(enable_stochastic_shocks=False)
            apply_scenario(camp, scenario_id)
            camp.step(2)
        with self.assertRaises(ValueError):
            apply_scenario(Campaign(enable_stochastic_shocks=False), "zombie_apocalypse")
        client = TestClient(web.app)
        self.assertEqual(client.post("/api/reset", json={"scenario": "zombie_apocalypse"}).status_code, 400)

    def test_sovereign_crisis_does_not_defuse_itself(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        apply_scenario(camp, "sovereign_spread_crisis")
        camp.step(24)
        self.assertGreater(camp.hard.state.fiscal.sovereign_spread_bps, 250.0)


if __name__ == "__main__":
    unittest.main()
