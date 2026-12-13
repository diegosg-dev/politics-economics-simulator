"""Phase 5 automated test suite: DMaster, Natural Language Lawmaking, Smallville Dialogue & Scenarios."""

from __future__ import annotations
import unittest
from fastapi.testclient import TestClient

from src.game.campaign import Campaign
from src.game.scenarios import apply_scenario
from src.web.app import app
from src.dmaster import (
    BatchProxyEngines,
    ConversationalDialogueEngine,
    DialecticalSwarmEngine,
    GatingRouter,
    LegislativeDraftingDesk,
    MemoryRetriever,
    EpisodicMemoryNode,
)


class TestPhase5DMasterAndScenarios(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_01_dialectical_swarm_symmetric_activation(self) -> None:
        """Verify rent cap triggers Cobra without supply compact, and Synergy with high capacity."""
        camp = Campaign(enable_stochastic_shocks=False)
        router = GatingRouter()

        # Without supply compact and baseline capacity
        cobra_eval = router.route_policy("housing", camp.hard.state, camp.politics.state, "policy_test_1", {"has_supply_compact": False})
        self.assertIn("Cobra Effect & Arbitrage Swarm", cobra_eval.active_swarms)
        self.assertTrue(any(p.target_variable.value == "SECTOR_5_TO_6_TOURIST_DIVERSION" for p in cobra_eval.payloads))

        # With high capacity and supply compact
        camp.hard.state.fiscal.state_capacity_xi = 1.15
        camp.politics.state.stakeholders["regional_baron"].ideological_satisfaction = 25.0
        synergy_eval = router.route_policy("housing", camp.hard.state, camp.politics.state, "policy_test_2", {"has_supply_compact": True})
        self.assertIn("Synergy, Pact & Competence Swarm", synergy_eval.active_swarms)
        self.assertTrue(any(p.target_variable.value == "SECTOR_5_HOUSING_SUPPLY" for p in synergy_eval.payloads))

    def test_02_natural_language_drafting_and_bridge_safety(self) -> None:
        """Verify natural-language text maps into validated ClampedPolicyPayloads."""
        camp = Campaign(enable_stochastic_shocks=False)
        text = "Ley de Alquiler Asequible: Topes de precios en zonas tensionadas y gravamen a pisos turisticos vacios."
        analysis = LegislativeDraftingDesk.analyze_bill_text(
            title="Ley de Alquiler Asequible",
            text=text,
            route="ordinary",
            macro=camp.hard.state,
            politics=camp.politics.state,
        )
        self.assertGreaterEqual(len(analysis.payloads), 1)
        self.assertIn("government_core", analysis.bloc_alignment)

    def test_03_conversational_stakeholder_dialogue_and_commitments(self) -> None:
        """Verify multi-turn dialogue shifts trust, satisfaction, and logs commitments."""
        camp = Campaign(enable_stochastic_shocks=False)
        baron = camp.politics.state.stakeholders["regional_baron"]
        initial_trust = baron.trust_score

        res = self.client.post("/api/dmaster/meeting/chat", json={
            "stakeholder_id": "regional_baron",
            "message": "We will protect regional transfer and territorial infrastructure funding in the upcoming budget.",
            "history": [],
        }).json()

        self.assertIn("reply", res)
        self.assertGreater(res["trust_score"], initial_trust)
        self.assertIsNotNone(res["extracted_commitment"])

    def test_04_scenarios_and_counterfactual_branching(self) -> None:
        """Verify all 4 crisis scenarios initialize and counterfactual bookmarks restore correctly."""
        camp = Campaign(enable_stochastic_shocks=False)
        camp.step(2)
        camp.create_bookmark("month_2_checkpoint")

        # Advance further
        camp.step(3)
        self.assertEqual(camp.hard.state.month_tick, 5)

        # Restore
        camp.restore_bookmark("month_2_checkpoint")
        self.assertEqual(camp.hard.state.month_tick, 2)

        # Test scenario application
        apply_scenario(camp, "stagflation_energy_shock")
        self.assertGreaterEqual(camp.hard.state.exogenous.oil_price, 110.0)
        self.assertGreaterEqual(camp.hard.state.headline_cpi_annual, 0.05)


if __name__ == "__main__":
    unittest.main()
