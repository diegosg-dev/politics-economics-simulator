"""Regression tests for the backbone cleanup (cross-layer commands, bookmarks, levers)."""

from __future__ import annotations

import inspect
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from src.dmaster.dialogue import ConversationalDialogueEngine, DialogueTurnOutput
from src.game import Campaign
from src.game.levers import LEVERS, apply_lever_updates, locked_lever_violations
from src.hard_layer import TargetVariable
from src.hard_layer import engine as hard_engine
from src.web import app as web


class TestCustomBills(unittest.TestCase):
    def test_custom_bill_endpoint_tables_a_bill(self) -> None:
        client = TestClient(web.app)
        client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})
        res = client.post("/api/dmaster/bill/introduce", json={
            "title": "Housing Supply Acceleration Act",
            "text": "Fast-track building permits to expand housing supply.",
            "route": "ordinary",
        })
        self.assertEqual(res.status_code, 200, res.text)
        bills = res.json()["politics"]["bills"]
        self.assertEqual(bills[-1]["definition_id"], "custom_bill")
        self.assertEqual(bills[-1]["status"], "IN_PARLIAMENT")

    def test_annulled_custom_decree_is_revoked_from_bridge(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        bill = camp.introduce_custom_bill(
            "Rent Freeze Decree", "Cap and freeze rent on all housing contracts.", "decree"
        )
        self.assertTrue(all(p.policy_id.startswith(f"{bill.bill_id}:") for p in bill.custom_payloads))
        self.assertIsNotNone(bill.court_challenge_month)
        live = [s for s in camp.hard.bridge.active_schedules if s.payload.policy_id.startswith(bill.bill_id)]
        self.assertTrue(live)

        camp.step(bill.court_challenge_month - camp.month + 1)

        self.assertEqual(bill.status, "ANNULLED")
        live = [s for s in camp.hard.bridge.active_schedules if s.payload.policy_id.startswith(bill.bill_id)]
        self.assertEqual(live, [])


class TestBookmarks(unittest.TestCase):
    def test_restored_branch_replays_identically(self) -> None:
        camp = Campaign(seed=7, enable_stochastic_shocks=True)
        camp.step(3)
        camp.create_bookmark("m3")
        camp.step(6)
        first = (camp.hard.state.annualized_gdp_bn, camp.hard.state.fiscal.sovereign_spread_bps,
                 camp.politics.state.government_approval)

        camp.restore_bookmark("m3")
        self.assertEqual(camp.month, 3)
        camp.step(6)
        second = (camp.hard.state.annualized_gdp_bn, camp.hard.state.fiscal.sovereign_spread_bps,
                  camp.politics.state.government_approval)
        self.assertEqual(first, second)

    def test_web_restore_truncates_history(self) -> None:
        client = TestClient(web.app)
        client.post("/api/reset", json={"seed": 42, "enable_stochastic_shocks": False})
        client.post("/api/step", json={"months": 2})
        client.post("/api/campaign/bookmark", json={"name": "m2"})
        client.post("/api/step", json={"months": 3})
        state = client.post("/api/campaign/restore", json={"name": "m2"}).json()
        self.assertEqual([s["month_tick"] for s in state["history"]], [0, 1, 2])
        self.assertEqual(len(state["political_history"]), 3)


class TestLevers(unittest.TestCase):
    def test_debt_split_takes_precedence_over_total(self) -> None:
        st = Campaign(enable_stochastic_shocks=False).hard.state
        apply_lever_updates(st, {"sovereign_debt_bn": 9999.0, "sovereign_debt_short_letras_bn": 150.0})
        f = st.fiscal
        self.assertEqual(f.sovereign_debt_short_letras_bn, 150.0)
        self.assertAlmostEqual(f.sovereign_debt_bn, f.sovereign_debt_short_letras_bn + f.sovereign_debt_long_bonos_bn)

    def test_locked_levers_only_flag_real_changes(self) -> None:
        st = Campaign(enable_stochastic_shocks=False).hard.state
        unchanged = {"corporate_tax_rate": st.fiscal.corporate_tax_rate}
        self.assertEqual(locked_lever_violations(st, unchanged), [])
        self.assertEqual(locked_lever_violations(st, {"corporate_tax_rate": 0.30, "oil_price": 120.0}), ["corporate_tax_rate"])
        self.assertTrue(LEVERS["irpf_youth"].budget_locked)

    def test_strike_lever_is_clamped(self) -> None:
        st = Campaign(enable_stochastic_shocks=False).hard.state
        apply_lever_updates(st, {"strike_s3": 0.9})
        self.assertEqual(LEVERS["strike_s3"].get(st), 0.35)


class TestConversation(unittest.TestCase):
    def test_generated_deltas_are_clamped_and_commitments_recorded(self) -> None:
        camp = Campaign(enable_stochastic_shocks=False)
        actor = camp.politics.state.stakeholders["employers"]
        trust_before = actor.trust_score
        wild = DialogueTurnOutput(
            spoken_reply="Fine.",
            trust_delta=500.0,
            satisfaction_delta=-500.0,
            extracted_commitment="Keep corporate tax at 23%",
            commitment_key="corporate_tax_rate",
            commitment_threshold=0.23,
        )
        with mock.patch.object(ConversationalDialogueEngine, "converse", return_value=wild):
            camp.converse("employers", "Will you back the reform?")
        self.assertLessEqual(actor.trust_score - trust_before, 12.0)
        self.assertEqual(actor.memory[-1].kind, "PROMISE")
        self.assertEqual(actor.memory[-1].verifiable_key, "corporate_tax_rate")

    def test_unknown_stakeholder_is_404(self) -> None:
        client = TestClient(web.app)
        res = client.post("/api/dmaster/meeting/chat", json={"stakeholder_id": "nobody", "message": "hi"})
        self.assertEqual(res.status_code, 404)


class TestBridgeWiring(unittest.TestCase):
    # Targets the DMaster/bills can emit but no Hard Layer equation reads yet.
    # Wiring one in should remove it from this set.
    KNOWN_UNWIRED: set = set()

    def test_every_bridge_target_is_consumed_by_the_engine(self) -> None:
        source = inspect.getsource(hard_engine)
        unwired = {tv for tv in TargetVariable if f"TargetVariable.{tv.name}]" not in source}
        self.assertEqual(unwired, self.KNOWN_UNWIRED)


if __name__ == "__main__":
    unittest.main()
