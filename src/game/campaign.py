"""Campaign: the single owner of one economy and one political world.

Everything that advances time or spans both layers goes through here, so the
monthly ordering (and anything a bookmark must capture) lives in one place.
Transports such as ``src/web/app.py`` should call these methods rather than
reach into the engines.
"""

from __future__ import annotations

import copy
from typing import Dict, List, Optional, Tuple

from src.dmaster.dialogue import DialogueMessage, DialogueTurnOutput
from src.dmaster.drafting import DraftedBillAnalysis, LegislativeDraftingDesk
from src.hard_layer import DiegeticDiagnosticClue, HardLayerEngine, MacroState
from src.soft_layer import BillState, PoliticalEngine


class Campaign:
    """Own one economy and one political world for a complete presidential term."""

    def __init__(self, seed: int = 42, enable_stochastic_shocks: bool = True) -> None:
        self.seed = seed
        self.hard = HardLayerEngine(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks)
        self.politics = PoliticalEngine(seed=seed)
        self.bookmarks: Dict[str, Tuple[HardLayerEngine, PoliticalEngine]] = {}

    @property
    def month(self) -> int:
        return self.hard.state.month_tick

    @property
    def is_over(self) -> bool:
        """The term ended (election held) or the government fell to censure."""
        return not self.politics.is_active

    # ------------------------------------------------------------------ time

    def step_month(self) -> Tuple[MacroState, List[DiegeticDiagnosticClue]]:
        """Advance one month: politics resolves due institutions, the economy
        ticks, then politics reacts to the completed tick.

        Raises ``ValueError`` once the campaign is over: the election result and
        legacy are final, so the world must not keep moving underneath them.
        """
        if self.is_over:
            raise ValueError("The campaign is over; start a new one to keep playing.")
        previous = self.hard.state.clone()
        next_month = self.hard.state.month_tick + 1
        self.politics.prepare_month(next_month, self.hard.state, self.hard)
        snapshot, clues = self.hard.step_month()
        self.politics.finalize_month(snapshot, previous)
        return snapshot, clues

    def step(self, months: int = 1) -> int:
        """Advance up to ``months`` months, stopping early if the campaign ends.

        Returns the number of months actually simulated.
        """
        done = 0
        for _ in range(months):
            if self.is_over:
                break
            self.step_month()
            done += 1
        return done

    # ------------------------------------------------- cross-layer commands

    def analyze_bill_text(self, title: str, text: str, route: str) -> DraftedBillAnalysis:
        """Map free text to a bill. The result is already clamped (``sanitize_analysis``)."""
        title = (title or "").strip()[:120]
        text = (text or "").strip()[:4000]
        if not title or not text:
            raise ValueError("A bill needs a title and some text.")
        if route not in {"ordinary", "decree"}:
            raise ValueError("Route must be ordinary or decree.")
        return LegislativeDraftingDesk.analyze_bill_text(
            title=title,
            text=text,
            route=route,
            macro=self.hard.state,
            politics=self.politics.state,
        )

    def introduce_custom_bill(self, title: str, text: str, route: str) -> BillState:
        self.politics._require_active()
        analysis = self.analyze_bill_text(title, text, route)
        return self.politics.introduce_drafted_bill(analysis, self.hard.state, self.hard)

    def converse(
        self,
        stakeholder_id: str,
        message: str,
        history: Optional[List[DialogueMessage]] = None,
    ) -> DialogueTurnOutput:
        return self.politics.converse(stakeholder_id, message, history or [], self.hard.state)

    def whip_budget(self) -> None:
        self.politics.whip_budget(self.hard.state)

    def budget_vote_preview(self):
        proposal = self.politics.open_budget_proposal(self.hard.state)
        if proposal is None:
            return None
        return self.politics.preview_budget_vote(proposal, self.hard.state)

    def withdraw_budget(self) -> None:
        """The executive pulls its PGE: January brings constitutional prorogation."""
        self.politics._require_active()
        st = self.hard.state
        proposal = self.politics.open_budget_proposal(st)
        if proposal is None:
            raise ValueError("There is no budget proposal to withdraw.")
        self.hard.budget.vote(st, False, note="Withdrawn by the executive")
        st.budget.last_outcome = f"Year {proposal.proposed_year} budget withdrawn; prorogation follows in January"
        self.politics.state.government_cohesion = max(0.0, self.politics.state.government_cohesion - 3.0)
        self.politics._news(
            "The Parliamentary Wire",
            f"Government withdraws the Year {proposal.proposed_year} budget",
            "Without a PGE, last year's accounts will be rolled over in January.",
            "WARNING",
        )

    # ------------------------------------------------------------ bookmarks

    def create_bookmark(self, name: str) -> None:
        """Snapshot both engines for counterfactual branching.

        The engines carry state outside ``MacroState``/``PoliticalState`` (RNG
        streams, rolling fiscal windows, the time-varying Leontief matrix, the
        Clamped Bridge schedules, bill counters), so the whole objects are copied.
        """
        self.bookmarks[name] = (copy.deepcopy(self.hard), copy.deepcopy(self.politics))

    def restore_bookmark(self, name: str) -> None:
        """Restore a saved bookmark; the bookmark itself stays reusable."""
        if name not in self.bookmarks:
            raise ValueError(f"Bookmark '{name}' does not exist.")
        hard, politics = self.bookmarks[name]
        self.hard = copy.deepcopy(hard)
        self.politics = copy.deepcopy(politics)
