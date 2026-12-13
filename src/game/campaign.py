"""Thin orchestrator that gives monthly ticks one unambiguous ordering."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import copy

from src.hard_layer import DiegeticDiagnosticClue, HardLayerEngine, MacroState
from src.soft_layer import PoliticalEngine


class Campaign:
    """Own one economy and one political world for a complete presidential term."""

    def __init__(self, seed: int = 42, enable_stochastic_shocks: bool = True) -> None:
        self.hard = HardLayerEngine(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks)
        self.politics = PoliticalEngine(seed=seed)
        self.bookmarks: Dict[str, Dict[str, Any]] = {}

    def step_month(self) -> Tuple[MacroState, List[DiegeticDiagnosticClue]]:
        previous = self.hard.state.clone()
        next_month = self.hard.state.month_tick + 1
        self.politics.prepare_month(next_month, self.hard.state, self.hard)
        snapshot, clues = self.hard.step_month()
        self.politics.finalize_month(snapshot, previous)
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
        }

    def restore_bookmark(self, name: str) -> None:
        """Restores a saved bookmark for testing counterfactual decisions."""
        if name not in self.bookmarks:
            raise ValueError(f"Bookmark '{name}' does not exist.")
        bm = self.bookmarks[name]
        self.hard.state = copy.deepcopy(bm["hard_state"])
        self.politics.state = copy.deepcopy(bm["politics_state"])
        self.hard.bridge.active_schedules = copy.deepcopy(bm["active_schedules"])
