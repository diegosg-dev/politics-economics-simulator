"""Thin orchestrator that gives monthly ticks one unambiguous ordering."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

from src.dmaster.llm_client import offline
from src.i18n import is_french, set_country, tr
from src.hard_layer import DiegeticDiagnosticClue, HardLayerEngine, MacroState, create_initial_france_state
from src.soft_layer import PoliticalEngine

from .decisions import Desk
from .foresight import fork_engine


class Campaign:
    """Own one economy and one political world for a complete presidential term."""

    def __init__(self, seed: int = 42, enable_stochastic_shocks: bool = True, story: bool = False,
                 country: str = "es") -> None:
        self.country = set_country(country).code  # Everything below is written for this country
        self.hard = HardLayerEngine(create_initial_france_state() if is_french() else None, seed=seed, enable_stochastic_shocks=enable_stochastic_shocks)
        self.politics = PoliticalEngine(seed=seed)
        self.bookmarks: Dict[str, Dict[str, Any]] = {}
        self.desk: Optional[Desk] = Desk(self, seed=seed, story=story)

    def fork(self) -> "Campaign":
        """A light copy for looking ahead: no history, no crises, and budgets that pass."""
        twin = object.__new__(Campaign)
        twin.hard = fork_engine(self.hard)
        state = self.politics.state
        twin.politics = copy.deepcopy(self.politics, {id(state.news): [], id(state.correspondence): []})
        twin.politics.assume_budget_passes = True
        twin.country = self.country
        twin.bookmarks = {}
        twin.desk = None
        return twin

    def step_month(self) -> Tuple[MacroState, List[DiegeticDiagnosticClue]]:
        # The simulation itself never waits for a language model.
        with offline():
            desk = self.desk
            before = desk.before_month() if desk else None
            previous = self.hard.state.clone()
            next_month = self.hard.state.month_tick + 1
            inputs = Desk._inputs(self.hard.state)
            self.politics.prepare_month(next_month, self.hard.state, self.hard)
            if desk:
                desk.after_politics(before, inputs)
            luck = copy.deepcopy(self.hard.rng.bit_generator.state)
            snapshot, clues = self.hard.step_month()
            if desk:
                desk.step_shadows(luck)
            self.politics.finalize_month(snapshot, previous)
            if desk:
                desk.after_month(previous)
        return snapshot, clues

    def step(self, months: int = 1) -> None:
        for _ in range(months):
            self.step_month()

    def create_bookmark(self, name: str) -> None:
        """Saves current state for counterfactual branching."""
        self.bookmarks[name] = {
            "hard_state": copy.deepcopy(self.hard.state),
            "politics_state": copy.deepcopy(self.politics.state),
            "active_schedules": copy.deepcopy(self.hard.bridge.active_schedules),
            "desk": self._copy_desk(self.desk),
        }

    def restore_bookmark(self, name: str) -> None:
        """Restores a saved bookmark for testing counterfactual decisions."""
        if name not in self.bookmarks:
            raise ValueError(tr("Bookmark '{name}' does not exist.", name=name))
        bm = self.bookmarks[name]
        self.hard.state = copy.deepcopy(bm["hard_state"])
        self.politics.state = copy.deepcopy(bm["politics_state"])
        self.hard.bridge.active_schedules = copy.deepcopy(bm["active_schedules"])
        self.desk = self._copy_desk(bm["desk"])
        if self.desk:
            # Decisions waiting in Congress must point at the restored bills.
            bills = {b.bill_id: b for b in self.politics.state.bills}
            for record in self.desk.records:
                record.bill = bills.get(record.decision_id, record.bill)

    def _copy_desk(self, desk: Optional[Desk]) -> Optional[Desk]:
        return copy.deepcopy(desk, {id(self): self}) if desk else None
