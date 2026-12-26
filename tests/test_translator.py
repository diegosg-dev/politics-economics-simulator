"""The built-in reader: words in, policy changes out."""

import unittest

from src.game.campaign import Campaign
from src.game.instruments import INSTRUMENTS
from src.game.translator import translate


class TestTranslator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.campaign = Campaign(seed=1)

    def read(self, text):
        draft = translate(text, self.campaign.hard.state, self.campaign.politics.state)
        return draft, {c.key: c for c in draft.changes}

    def test_figures_directions_and_both_languages(self) -> None:
        for text, key, delta in (
            ("Raise the minimum wage by €80", "minimum_wage", 80),
            ("Subir el salario mínimo 80 euros", "minimum_wage", 80),
            ("Bajar el IRPF un punto", "income_tax_workers", -1),
            ("Lower income tax by half a point", "income_tax_workers", -0.5),
            ("Spend €3bn more on hospitals", "healthcare", 3),
        ):
            with self.subTest(text):
                _, changes = self.read(text)
                self.assertEqual(list(changes), [key])
                self.assertAlmostEqual(changes[key].delta, delta, places=1)

    def test_several_measures_in_one_sentence(self) -> None:
        draft, changes = self.read("Raise the minimum wage by €80 and make the banks pay for it")
        self.assertEqual(set(changes), {"minimum_wage", "bank_levy"})
        self.assertFalse(draft.not_understood)

    def test_nothing_the_player_said_disappears(self) -> None:
        draft, changes = self.read("Tax the banks to hire more nurses and colonise Mars")
        self.assertEqual(set(changes), {"bank_levy", "healthcare"})
        self.assertEqual(draft.not_understood, ["colonise mars"])
        self.assertIn("figure was not used", self.read("Build 50,000 public homes")[1]["public_housing"].note)
        for text in ("Fix everything", "asdf qwer", "I want to abolish the monarchy"):
            with self.subTest(text):
                draft, changes = self.read(text)
                self.assertFalse(changes)
                self.assertTrue(draft.not_understood or draft.suggestions or draft.outside_power)

    def test_reasons_are_not_reported_as_failed_measures(self) -> None:
        draft, changes = self.read("Freeze rents because young people cannot leave home")
        self.assertEqual(set(changes), {"rent_cap"})
        self.assertFalse(draft.not_understood)

    def test_tax_fraud_is_not_a_tax(self) -> None:
        for text, fight in (("Crack down on tax fraud", True), ("Luchar contra el fraude fiscal", True),
                            ("End tax havens", True), ("Cut tax inspections", False)):
            with self.subTest(text):
                _, changes = self.read(text)
                self.assertEqual({k: c.increase for k, c in changes.items()}, {"tax_fraud": fight})
        self.assertEqual(set(self.read("Tax the banks and end tax havens")[1]), {"bank_levy", "tax_fraud"})

    def test_words_inside_words_do_not_match(self) -> None:
        self.assertNotIn("ports", " ".join(self.read("Support poor families")[1]))

    def test_every_example_is_understood(self) -> None:
        for key, item in INSTRUMENTS.items():
            if item.example:
                with self.subTest(item.example):
                    self.assertIn(key, self.read(item.example)[1])


if __name__ == "__main__":
    unittest.main()
