"""Decisions from draft to measured result."""

import copy
from functools import partial
import unittest
from unittest import mock

import numpy as np

from src.game.campaign import Campaign
from src.game.dilemmas import DILEMMAS
from src.game.foresight import read_all, run_futures
from src.game.translator import translate
from src.hard_layer.levers import read_lever


def game(seed=5, story=False):
    return Campaign(seed=seed, story=story)


def draft(c, text):
    return c.desk.fit(translate(text, c.hard.state, c.politics.state))


# Parties vote as counted, except in the test about votes.
@mock.patch("src.soft_layer.engine.VOTE_SWING", 0.0)
class TestDecisions(unittest.TestCase):
    def test_looking_ahead_changes_nothing_and_can_be_repeated(self) -> None:
        c = game()
        before, rng = c.hard.state.clone(), str(c.hard.rng.bit_generator.state)
        politics = copy.deepcopy(c.politics.state)
        d = draft(c, "Raise the minimum wage by €80")
        first = c.desk.envision(d)
        self.assertEqual(first, c.desk.envision(d))
        self.assertEqual(before, c.hard.state)
        self.assertEqual(rng, str(c.hard.rng.bit_generator.state))
        self.assertEqual(politics, c.politics.state)
        marta = next(p for p in first["people"] if p["key"] == "marta")
        self.assertGreater(marta["end_low"], 5)

    def test_a_forecast_is_a_range_and_the_truth_is_another_draw(self) -> None:
        results = set()
        for luck in range(4):
            c = game()
            c.desk.rng = np.random.default_rng(luck)
            d = draft(c, "Freeze rents")
            if luck == 0:
                rents = c.desk.envision(d, "decree")["metrics"]["rents"]
                self.assertLess(rents["diff_low"][-1], rents["diff"][-1] - 0.3)
                self.assertGreater(rents["diff_high"][-1], rents["diff"][-1] + 0.3)
                self.assertLess(rents["chance_up"], 0.05)
            with mock.patch("src.game.decisions.run_futures", partial(run_futures, futures=1)):
                record = c.desk.decide(d, "decree")
            c.step(9)
            results.add(round(record.impact["rents"][-1], 2))
        self.assertEqual(len(results), 4)

    def test_the_vote_can_surprise_and_the_odds_say_how_often(self) -> None:
        swing = mock.patch("src.soft_layer.engine.VOTE_SWING", 8.0)
        swing.start()
        self.addCleanup(swing.stop)
        c = game()
        politics = c.politics
        for party in politics.state.blocs.values():
            party.support = 60.0 if party.government else 50.0
        politics.state.blocs["national"].support = 45.0
        bill = c.desk._bill(draft(c, "Raise the minimum wage by €80"), "bill")
        bill.custom_alignment = {}
        preview = politics.preview_vote(bill)
        odds = politics.odds(preview)
        self.assertEqual(odds, politics.odds(preview))
        self.assertLess(odds["ayes_low"], odds["ayes_high"])
        self.assertTrue(0.05 < odds["chance"] < 1.0)
        passed = sum(politics.cast(preview).passes for _ in range(400)) / 400
        self.assertAlmostEqual(passed, odds["chance"], delta=0.12)

    def test_the_court_can_go_either_way(self) -> None:
        for chance, status in ((1.0, "ANNULLED"), (0.0, "IN_FORCE")):
            with self.subTest(status), mock.patch("src.soft_layer.engine.COURT_ANNULS", chance):
                c = game()
                record = c.desk.decide(draft(c, "Raise the minimum wage by €80"), "decree")
                record.bill.court_challenge_month = 2
                events = []
                for _ in range(3):
                    c.step(1)
                    events += c.desk.report["events"]
                self.assertEqual(record.status, status)
                self.assertTrue(any(("struck down" if chance else "upheld") in e for e in events), events)

    def test_measured_effect_is_actual_minus_the_same_country_without_it(self) -> None:
        c, untouched = game(), game()
        c.desk.decide(draft(c, "Raise the minimum wage by €80"), "decree")
        record = c.desk.records[0]
        # Same luck, so the twin must track a game in which nothing was decided.
        c.step(1), untouched.step(1)
        self.assertAlmostEqual(read_all(record.shadow.state)["unemployment"], read_all(untouched.hard.state)["unemployment"], delta=0.02)
        c.step(5)
        self.assertEqual(len(record.impact["inflation"]), 6)
        self.assertGreater(record.impact["person:marta"][-1], 0)
        self.assertAlmostEqual(record.impact["inflation"][-1],
                               read_all(c.hard.state)["inflation"] - read_all(record.shadow.state)["inflation"], places=3)

    def test_report_adds_up(self) -> None:
        c = game()
        c.desk.decide(draft(c, "Raise the minimum wage by €80"), "decree")
        c.step(4)
        for row in c.desk.report["rows"]:
            self.assertAlmostEqual(row["yours"] + row["world"], row["since_start"], delta=0.0021)

    def test_bill_waits_for_its_vote_and_the_result_is_reported(self) -> None:
        c = game()
        key = next(iter(draft(c, "Raise the minimum wage by €80").lever_deltas))
        start = read_lever(c.hard.state, key)
        record = c.desk.decide(draft(c, "Raise the minimum wage by €80"), "bill")
        self.assertEqual(record.status, "IN_PARLIAMENT")
        self.assertIsNone(record.shadow)
        expected = c.desk.envision(record.draft, "bill")
        self.assertEqual(read_lever(c.hard.state, key), start)
        reported = ""
        for _ in range(4):
            c.step(1)
            reported += " ".join(c.desk.report["events"])
        self.assertIn(record.status, {"IN_FORCE", "REJECTED"})
        self.assertIn(record.title, reported)
        if record.status == "IN_FORCE":
            # The forecast starts to move in the month the law really starts.
            first = next(m for m, gap in enumerate(expected["metrics"]["inflation"]["diff"]) if gap)
            self.assertEqual(first, record.effective_month)

    def test_a_decree_that_falls_puts_the_law_back(self) -> None:
        c = game()
        d = draft(c, "Introduce a 2% levy on bank profits")
        key = next(iter(d.lever_deltas))
        before = read_lever(c.hard.state, key)
        record = c.desk.decide(d, "decree")
        self.assertGreater(read_lever(c.hard.state, key), before)
        record.bill.court_challenge_month = 2
        events = []
        with mock.patch("src.soft_layer.engine.COURT_ANNULS", 1.0):
            for _ in range(3):
                c.step(1)
                events += c.desk.report["events"]
        self.assertIn(record.status, {"ANNULLED", "REJECTED"})
        self.assertAlmostEqual(read_lever(c.hard.state, key), before, places=6)
        self.assertTrue(any("struck down" in e for e in events), events)

    def test_blocked_routes_give_a_reason_and_refuse(self) -> None:
        c = game()
        d = draft(c, "Introduce a 2% levy on bank profits")
        routes = {r["id"]: r for r in c.desk.routes(d)}
        self.assertFalse(routes["executive"]["available"])
        self.assertTrue(routes["executive"]["reason"])
        with self.assertRaises(ValueError):
            c.desk.decide(d, "executive")
        self.assertFalse(c.desk.records)

    def test_budget_route_starts_in_january(self) -> None:
        c = game()
        c.step(10)
        d = draft(c, "Spend €2bn more on hospitals")
        self.assertTrue({r["id"]: r for r in c.desk.routes(d)}["budget"]["available"])
        record = c.desk.decide(d, "budget")
        self.assertEqual(record.status, "IN_BUDGET")
        c.step(3)
        self.assertIn(record.status, {"IN_FORCE", "REJECTED"})
        self.assertEqual(record.effective_month is not None, record.status == "IN_FORCE")

    def test_decisions_survive_a_bookmark(self) -> None:
        c = game()
        c.desk.decide(draft(c, "Raise the minimum wage by €80"), "decree")
        c.create_bookmark("here")
        c.step(3)
        c.restore_bookmark("here")
        self.assertIs(c.desk.campaign, c)
        self.assertEqual(c.desk.records[0].impact_months, [])
        c.step(1)
        self.assertEqual(c.desk.records[0].impact_months, [1])


# One future instead of four: these tests play many games and do not check the forecast.
@mock.patch("src.game.decisions.run_futures", partial(run_futures, futures=1))
class TestCrises(unittest.TestCase):
    def test_a_whole_term(self) -> None:
        c = game(seed=11, story=True)
        c.desk.choose_programme(["jobs", "homes", "deficit"])
        orders = {1: "Build public homes", 6: "Raise the minimum wage by €60", 14: "Spend €3bn more on hospitals", 20: "Lower VAT on food"}
        faced = 0
        while c.politics.state.campaign_status == "ACTIVE" and c.desk.month < 49:
            if c.desk.active:
                faced += 1
                options = DILEMMAS[c.desk.active.key].options
                index = next(i for i, o in enumerate(options) if not c.desk.option_problem(o, c.desk.option_draft(o)))
                c.desk.answer(c.desk.active.key, index)
            if c.desk.month in orders:
                d = draft(c, orders[c.desk.month])
                if next(r for r in c.desk.routes(d) if r["id"] == "bill")["available"]:
                    c.desk.decide(d, "bill")
            c.step(1)
        self.assertNotEqual(c.politics.state.campaign_status, "ACTIVE")
        self.assertGreater(faced, 8)
        self.assertLessEqual(sum(r.shadow is not None for r in c.desk.records), 10)
        c.desk.payload()

    def test_every_option_of_every_crisis_can_be_chosen(self) -> None:
        fresh = game(story=True)
        for key, dilemma in DILEMMAS.items():
            for index, option in enumerate(dilemma.options):
                with self.subTest(f"{key} {index}"):
                    c = copy.deepcopy(fresh)
                    c.desk._open(key)
                    if c.desk.option_problem(option, c.desk.option_draft(option)):
                        continue
                    self.assertTrue(c.desk.answer(key, index))
                    self.assertIsNone(c.desk.active)
                    c.step(1)

    def test_ignoring_a_crisis_is_an_answer(self) -> None:
        c = game(story=True)
        self.assertIsNotNone(c.desk.active)
        c.step(1)
        self.assertTrue(c.desk.report["events"])

    def test_pledges(self) -> None:
        c = game(story=True)
        with self.assertRaises(ValueError):
            c.desk.choose_programme(["jobs"])
        c.desk.choose_programme(["jobs", "taxes", "deficit"])
        c.desk.decide(draft(c, "Raise VAT by 1 point"), "decree")
        taxes = next(p for p in c.desk.payload()["programme"] if p["key"] == "taxes")
        self.assertEqual(taxes["progress"], "broken")


if __name__ == "__main__":
    unittest.main()
