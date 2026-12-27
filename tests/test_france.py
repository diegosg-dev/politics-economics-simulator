"""The French campaign: its country, its language, article 49.3 and saved games."""

import ast
import os
from pathlib import Path
import pickle
import string
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import src.web.app as web
from src.french.dilemmas import DILEMMAS as FRENCH_CRISES, PLEDGES as FRENCH_PLEDGES
from src.french.instruments import INSTRUMENTS as FRENCH
from src.french.texts import TEXTS
from src.game import save
from src.game.campaign import Campaign
from src.game.dilemmas import DILEMMAS, PLEDGES
from src.game.instruments import SPANISH_INSTRUMENTS
from src.game.translator import translate
from src.i18n import country, set_country, tr

ROOT = Path(__file__).resolve().parents[1]


def fields(text: str) -> set:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class FrenchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(set_country, "es")
        self.game = Campaign(seed=1, country="fr")

    def read(self, text: str):
        return translate(text, self.game.hard.state, self.game.politics.state)


class TestFrance(FrenchTest):
    def test_the_assembly_adds_up(self) -> None:
        blocs = self.game.politics.state.blocs
        self.assertEqual(sum(b.seats for b in blocs.values()), 577)
        self.assertEqual(country().majority, 289)
        self.assertEqual(blocs["government_core"].seats, 188)

    def test_the_economy_starts_near_france_and_stays_there(self) -> None:
        state = self.game.hard.state
        self.assertAlmostEqual(sum(c.population_millions for c in state.cohorts.values()), 68.6, delta=0.5)
        for _ in range(12):
            self.game.step()
        state = self.game.hard.state
        self.assertTrue(0.05 < state.unemployment_rate < 0.11, state.unemployment_rate)

    def test_every_english_text_in_the_code_has_french(self) -> None:
        missing = []
        for path in (ROOT / "src").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args and isinstance(node.args[0], ast.Constant):
                    if node.args[0].value not in TEXTS:
                        missing.append(f"{path.name}:{node.lineno} {node.args[0].value}")
        self.assertEqual(missing, [])
        for english, french in TEXTS.items():
            self.assertLessEqual(fields(french), fields(english), english)

    def test_language_follows_the_country(self) -> None:
        self.assertEqual(tr("Your term has ended."), TEXTS["Your term has ended."])
        Campaign(seed=1)
        self.assertEqual(tr("Your term has ended."), "Your term has ended.")

    def test_measures_and_crises_match_spain(self) -> None:
        self.assertEqual(set(FRENCH), set(SPANISH_INSTRUMENTS))
        self.assertGreaterEqual(len(FRENCH_CRISES), 24)
        self.assertEqual(len(FRENCH_PLEDGES), 9)
        self.assertEqual(set(DILEMMAS), set(FRENCH_CRISES))
        self.assertEqual(set(PLEDGES), set(FRENCH_PLEDGES))


class TestFrenchReader(FrenchTest):
    def test_every_example_is_understood(self) -> None:
        for key, item in FRENCH.items():
            with self.subTest(item.example):
                self.assertIn(key, [c.key for c in self.read(item.example).changes])

    def test_figures_directions_and_missing_accents(self) -> None:
        for text, key, delta in (
            ("Augmenter le SMIC de 80 €", "minimum_wage", 80),
            ("augmenter le smic de 80 euros", "minimum_wage", 80),
            ("Baisser la TVA d’un point", "vat", -1),
            ("Mettre 3 milliards de plus dans la santé", "healthcare", 3),
            ("mettre 3 milliards de plus dans la sante", "healthcare", 3),
        ):
            with self.subTest(text):
                changes = {c.key: c for c in self.read(text).changes}
                self.assertEqual(list(changes), [key])
                self.assertAlmostEqual(changes[key].delta, delta, places=1)

    def test_nonsense_is_not_a_measure(self) -> None:
        self.assertFalse(self.read("bonjour tout le monde").changes)


class TestArticle493(FrenchTest):
    TEXT = "Taxer les banques"

    def route(self):
        return next(r for r in self.game.desk.routes(self.read(self.TEXT)) if r["id"] == "force")

    def force(self, votes: int):
        self.game.desk.decide(self.read(self.TEXT), "force")
        with patch.object(self.game.politics, "censure_votes", return_value=votes):
            self.game.step()
        return self.game.politics.state

    def test_only_france_has_it(self) -> None:
        odds = self.route()["censure"]
        self.assertEqual(odds["needed"], 289)
        self.assertTrue(0 <= odds["chance"] <= 1)
        spain = Campaign(seed=1)
        draft = translate("Raise the bank levy", spain.hard.state, spain.politics.state)
        self.assertNotIn("force", [r["id"] for r in spain.desk.routes(draft)])

    def test_the_government_falls_at_289_votes(self) -> None:
        self.assertEqual(self.force(289).campaign_status, "OUSTED_BY_CENSURE")

    def test_the_law_stands_below_289_and_the_article_rests_a_year(self) -> None:
        state = self.force(288)
        self.assertEqual(state.campaign_status, "ACTIVE")
        bill = next(b for b in state.bills if b.route == "force")
        self.assertEqual((bill.status, bill.censure_votes), ("ENACTED", 288))
        state.political_capital = 100
        self.assertFalse(self.route()["available"])

    def test_a_budget_can_be_forced(self) -> None:
        state = self.game.politics.state
        for party in state.blocs.values():
            if not party.government:
                party.support = 5
        state.force_budget = True
        with patch.object(self.game.politics, "censure_votes", return_value=200):
            for _ in range(12):
                self.game.step()
        self.assertFalse(state.force_budget)
        self.assertEqual(state.campaign_status, "ACTIVE")
        self.assertIn("200", self.game.hard.state.budget.last_outcome)


class TestPresidentAsCharacter(FrenchTest):
    """The player is the Prime Minister. The President watches."""

    def test_he_signs_only_for_those_he_trusts(self) -> None:
        draft, president = self.read("Taxer les banques"), self.game.politics.state.stakeholders["president"]
        decree = lambda: next(r for r in self.game.desk.routes(draft) if r["id"] == "decree")
        self.assertTrue(decree()["available"])
        president.trust_score = -1
        self.assertIn(president.name, decree()["reason"])

    def test_he_dissolves_under_a_government_he_has_given_up_on(self) -> None:
        state = self.game.politics.state
        for _ in range(16):
            state.stakeholders["president"].trust_score = -40
            state.government_approval = 25
            for cohort in self.game.hard.state.cohorts.values():
                cohort.approval_rating = 20
            if state.campaign_status == "ACTIVE":
                self.game.step()
        self.assertLess(state.election_month, 48)
        self.assertIsNotNone(state.election)


class TestPresident(unittest.TestCase):
    """The player is the President."""

    def setUp(self) -> None:
        self.addCleanup(set_country, "es")
        self.game = Campaign(seed=1, country="fr-president")
        self.politics, self.state = self.game.politics, self.game.politics.state

    def routes(self, text: str = "Taxer les banques"):
        draft = translate(text, self.game.hard.state, self.state)
        return draft, {r["id"]: r for r in self.game.desk.routes(draft)}

    def win(self, **seats):
        """An Assembly election with a known result."""
        result = dict.fromkeys(self.state.blocs, 0) | seats
        return patch.object(self.politics, "_assembly_vote", return_value=({}, result))

    def test_nothing_happens_without_a_government(self) -> None:
        self.assertFalse(any(r["available"] for r in self.routes()[1].values()))
        self.politics.appoint("economy_minister")
        self.assertTrue(self.routes()[1]["bill"]["available"])
        self.assertEqual(self.state.political_capital, 72)
        with self.assertRaises(ValueError):
            self.politics.appoint("welfare_minister")  # Too soon
        with self.assertRaises(ValueError):
            self.politics.appoint("bank_chair")

    def test_the_prime_minister_changes_who_supports_you(self) -> None:
        before = self.state.blocs["national"].support
        role = self.state.stakeholders["interior_minister"].role
        self.politics.appoint("interior_minister")
        self.assertGreater(self.state.blocs["national"].support, before)
        self.game.step(4)
        self.politics.appoint("welfare_minister")
        self.assertEqual(self.state.stakeholders["interior_minister"].role, role)

    def test_censure_brings_down_the_government_and_not_the_president(self) -> None:
        self.politics.appoint("economy_minister")
        self.game.desk.decide(self.routes()[0], "force")
        with patch.object(self.politics, "censure_votes", return_value=300):
            self.game.step()
        self.assertEqual(self.state.campaign_status, "ACTIVE")
        self.assertEqual(self.state.presidency.prime_minister, "")
        self.assertEqual(self.state.bills[-1].status, "REJECTED")
        self.game.step(2)  # The staff ends up proposing somebody
        self.assertTrue(self.state.presidency.prime_minister)

    def test_dissolution_and_cohabitation(self) -> None:
        self.politics.appoint("economy_minister")
        with self.assertRaises(ValueError):
            self.politics.dissolve()  # Not in the first year
        self.game.step(12)
        self.state.political_capital = 80
        self.politics.dissolve()
        self.assertFalse(self.routes()[1]["bill"]["available"])
        with self.win(social=300, government_core=277):
            self.game.step()
        presidency = self.state.presidency
        self.assertTrue(presidency.cohabitation)
        self.assertEqual(presidency.prime_minister, "opposition_leader")
        self.assertTrue(self.routes("Porter le SMIC à 1 950 €")[1]["bill"]["available"])
        self.assertFalse(self.routes("Baisser l’impôt sur les sociétés à 22 %")[1]["bill"]["available"])
        self.game.step(4)
        self.assertTrue(presidency.enacted)
        self.game.step(8)
        self.state.political_capital = 80
        self.politics.dissolve()
        with self.win(government_core=300, social=277):
            self.game.step()
        self.assertFalse(presidency.cohabitation)
        self.assertEqual(self.state.blocs["government_core"].seats, 300)

    def test_a_referendum_answers_the_question_and_the_president(self) -> None:
        self.politics.appoint("economy_minister")
        liked, hated = self.routes("Baisser l’impôt sur le revenu des salariés de 2 points")[1], self.routes("Augmenter la TVA de 2 points")[1]
        self.assertGreater(liked["referendum"]["referendum"]["chance"], hated["referendum"]["referendum"]["chance"])
        self.state.government_approval = 95
        record = self.game.desk.decide(self.routes()[0], "referendum")
        self.assertEqual(record.status, "REFERENDUM")
        self.game.step(2)
        self.assertEqual(record.status, "IN_FORCE")
        self.assertGreater(record.bill.referendum_yes, 50)
        self.assertFalse(self.routes("Rétablir l’ISF")[1]["referendum"]["available"])

    def test_the_term_ends_in_two_rounds(self) -> None:
        for approval, outcome in ((85, "RE_ELECTED"), (22, "DEFEATED")):
            with self.subTest(outcome):
                game = Campaign(seed=2, country="fr-president")
                state = game.politics.state
                self.assertEqual(state.election_month, 60)
                state.election_month, state.government_approval = 1, approval
                game.step()
                self.assertEqual((state.campaign_status, state.election.outcome), ("TERM_COMPLETE", outcome))

    def test_words_for_his_own_powers(self) -> None:
        self.assertEqual([c.key for c in self.routes("Un référendum pour rétablir l’ISF")[0].changes], ["wealth_tax"])
        self.assertTrue(self.routes("Dissoudre l’Assemblée")[0].outside_power)

    def test_only_a_president_has_these_powers(self) -> None:
        for code in ("es", "fr"):
            game = Campaign(seed=1, country=code)
            with self.assertRaises(ValueError):
                game.politics.dissolve()
            self.assertNotIn("referendum", [r["id"] for r in game.desk.routes(translate("Raise the bank levy" if code == "es" else "Taxer les banques", game.hard.state, game.politics.state))])
            self.assertIsNone(game.desk.payload()["presidency"])

    def test_the_page(self) -> None:
        self.addCleanup(setattr, web, "SESSION", web.SESSION)
        web.SESSION = web.SandboxSession()
        page = TestClient(web.app)
        state = page.post("/api/reset", json={"seed": 3, "country": "fr-president"}).json()
        self.assertTrue(state["country"]["president"])
        self.assertIn("data-role=president", page.get("/").text)
        named = page.post("/api/politics/prime-minister", json={"person": "navarre_whip"}).json()
        self.assertEqual(named["desk"]["presidency"]["prime_minister"], "navarre_whip")
        self.assertEqual(page.post("/api/politics/dissolve").status_code, 409)


class TestSavedGames(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(set_country, "es")
        self.addCleanup(setattr, web, "SESSION", web.SESSION)
        web.SESSION = web.SandboxSession()
        env = patch.dict(os.environ, {"MANDATE_DATA_DIR": folder.name, "MANDATE_AUTOSAVE": "on"})
        env.start()
        self.addCleanup(env.stop)

    def test_a_french_game_survives_closing_the_app(self) -> None:
        with TestClient(web.app) as page:
            self.assertTrue(page.get("/api/state").json()["fresh"])
            page.post("/api/reset", json={"seed": 3, "country": "fr"})
            before = page.post("/api/step", json={"months": 2}).json()
        web.SESSION = web.SandboxSession()
        with TestClient(web.app) as page:
            after = page.get("/api/state").json()
            self.assertIn('<html lang="fr"', page.get("/").text)
            again = page.post("/api/reset", json={"seed": 4}).json()
        self.assertEqual(after, before)
        self.assertEqual(again["country"]["code"], "fr")

    def test_damaged_and_foreign_files_are_ignored(self) -> None:
        path = save.save_file()
        path.write_bytes(b"not a game")
        self.assertIsNone(save.read(path))
        path.write_bytes(pickle.dumps({"format": save.FORMAT, "shape": save.shape(), "game": os.system}))
        self.assertIsNone(save.read(path))
        save.write(path, {"month": 3})
        self.assertEqual(save.read(path), {"month": 3})


if __name__ == "__main__":
    unittest.main()
