"""The Prime Minister's desk: decide, live with it, and see what it really did.

A decision starts as plain words, becomes a ``Draft`` in the translator, and
takes one of the routes a Spanish government has. Once in force, the desk keeps
a second economy in which that one decision was never taken. It receives the
same shocks and every other choice, so the gap between the two is what the
decision did, measured and not guessed.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.hard_layer import (
    ClampedPolicyPayload, DiagnosticChannel, DiegeticDiagnosticClue, HardLayerEngine, ImpactTier, LagArchetype,
    TargetVariable,
)
from src.hard_layer.levers import LeverChange, shift_lever, shift_proposal
from src.hard_layer.state import BUDGET_SPENDING_KEYS, BUDGET_TAX_KEYS, MacroState
from src.soft_layer.state import BillState

from .dilemmas import DILEMMAS, PLEDGES, Dilemma, Option, facts
from .foresight import HORIZON, METRICS, PEOPLE, compare, describe, fork_engine, read_all, run_futures
from .instruments import INSTRUMENTS
from .translator import Draft, draft_from_changes

MAX_SHADOWS = 10
MEASURED_MONTHS = 30
EXECUTIVE_LIMIT_BN = 1.0
PLEDGE_COUNT = 3
REVIEW_MONTH = 45

# How far reality can stray from the plan. The forecast draws from the same odds.
STRENGTH_DOUBT = 0.50      # Spread of how well a reform works, 1.0 being as designed
MOOD_DOUBT = 0.6           # Spread of how warmly each group takes it
ANSWERS = (                # How firms, households and lenders may react to anything big
    (TargetVariable.PRIVATE_CAPEX_CONFIDENCE, 0.25),
    (TargetVariable.EXPECTED_INFLATION_NUDGE, 0.04),
    (TargetVariable.WAGE_MODERATION_PACT, 0.28),
    (TargetVariable.SHADOW_ECONOMY_PRESSURE, 0.45),
    (TargetVariable.SOVEREIGN_SPREAD_NUDGE, 0.12),
)

ROUTE_LABELS = {
    "executive": "Government order", "decree": "Decree-law", "bill": "Bill in Congress",
    "budget": "Next year's budget", "statement": "Public act", "dilemma": "Answer to a crisis",
}


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class Record:
    """One decision from the first draft to its measured results."""

    decision_id: str
    month: int
    title: str
    text: str
    route: str
    status: str                      # IN_FORCE, IN_PARLIAMENT, IN_BUDGET, REJECTED, ANNULLED, DONE
    draft: Draft
    bill: BillState
    effective_month: Optional[int] = None
    forecast: Optional[Dict[str, Any]] = None
    impact_months: List[int] = field(default_factory=list)
    impact: Dict[str, List[float]] = field(default_factory=dict)
    revealed: List[Dict[str, Any]] = field(default_factory=list)
    frozen: bool = False
    shadow: Optional[HardLayerEngine] = None

    @property
    def keys(self) -> set:
        return {f"{c.key}{'+' if c.increase else '-'}" for c in self.draft.changes}


@dataclass
class ActiveDilemma:
    key: str
    month: int
    body: str


class Desk:
    """Everything the player decides goes through here."""

    def __init__(self, campaign, seed: int = 42, story: bool = False) -> None:
        self.campaign = campaign
        self.story = story
        self.seed = seed
        self.rng = np.random.default_rng(seed + 40507)
        self.sequence = 0
        self.records: List[Record] = []
        self.programme: List[str] = []
        self.broken: List[str] = []
        self.ever: set = set()
        self.active: Optional[ActiveDilemma] = None
        self.used: set = set()
        self.quiet_months = 0
        self.follow_ups: List[Tuple[int, str]] = []
        self.timeline: List[Dict[str, Any]] = []
        self.fresh: List[str] = []  # What happened while this month was being played
        self.report: Optional[Dict[str, Any]] = None
        self.start = read_all(campaign.hard.state)
        self.narration: Optional[Dict[str, Any]] = None
        if story:
            self._next_dilemma()

    # ------------------------------------------------------------- helpers

    @property
    def macro(self) -> MacroState:
        return self.campaign.hard.state

    @property
    def politics(self):
        return self.campaign.politics.state

    @property
    def month(self) -> int:
        return self.macro.month_tick

    def note(self, kind: str, text: str, **extra) -> None:
        self.timeline.append({"month": self.month, "kind": kind, "text": text, **extra})
        if kind in {"vote", "crisis", "pledge"}:
            self.fresh.append(text)
        del self.timeline[:-160]

    def in_force(self) -> set:
        keys: set = set()
        for record in self.records:
            if record.status == "IN_FORCE":
                for change in record.draft.changes:
                    keys.discard(f"{change.key}{'-' if change.increase else '+'}")
                    keys.add(f"{change.key}{'+' if change.increase else '-'}")
        return keys | {f"ever:{key}" for key in self.ever}

    # ------------------------------------------------------------- drafting

    def fit(self, draft: Draft) -> Draft:
        """Check a draft against what this government has already done."""
        kept = []
        live = self.in_force()
        pending = {k for r in self.records if r.status in {"IN_PARLIAMENT", "IN_BUDGET"} for k in r.keys}
        for change in draft.changes:
            item = change.instrument
            if item.is_reform:
                same = f"{change.key}{'+' if change.increase else '-'}"
                opposite = f"{change.key}{'-' if change.increase else '+'}"
                if same in live or same in pending:
                    where = "already in force" if same in live else "already waiting for a vote"
                    draft.not_understood.append(f"“{change.text}” is {where}.")
                    continue
                if not change.increase and item.needs_existing and opposite not in live:
                    draft.not_understood.append(f"There is nothing to undo: “{item.up_name}” is not in force.")
                    continue
            kept.append(change)
        if len(kept) != len(draft.changes):
            wishes = [(c.key, c.increase, None if c.instrument.is_reform else c.delta, c.size) for c in kept]
            smaller = draft_from_changes(draft.text, wishes, self.macro, self.politics)
            smaller.not_understood = draft.not_understood
            smaller.outside_power, smaller.reader, smaller.urgent = draft.outside_power, draft.reader, draft.urgent
            smaller.title = ""
            if kept:
                from .translator import _title
                smaller.title = _title(kept)
            return smaller
        return draft

    def capital_cost(self, draft: Draft, route: str) -> float:
        if draft.symbolic:
            return 3.0
        base = 5.0 + 13.0 * draft.controversy + 1.2 * max(0, len(draft.changes) - 1)
        return round(base * {"executive": 0.7, "decree": 1.3, "bill": 1.0, "budget": 0.5, "statement": 0.4}[route], 1)

    def routes(self, draft: Draft) -> List[Dict[str, Any]]:
        """What the Constitution allows for this decision, now."""
        if draft.symbolic:
            return [self._route(draft, "statement", "Today", "", "No law is needed. People will judge the gesture.")]
        fiscal = self.macro.fiscal
        locked = bool(self.macro.budget.prorogued)
        rescue = bool(fiscal.troika_memorandum_active)
        block = ""
        if rescue and draft.yearly_cost_bn > 0.05:
            block = "The rescue programme does not allow new spending or tax cuts."
        needs_law = [c.instrument.label for c in draft.changes if c.instrument.authority == "law"]
        big = [c for c in draft.changes if c.instrument.authority == "budget" and abs(c.delta) > EXECUTIVE_LIMIT_BN + 1e-6]
        result = []

        reason = block
        if not reason and needs_law:
            reason = f"{needs_law[0]} can only be changed by law."
        elif not reason and big:
            reason = f"A minister can move up to €{EXECUTIVE_LIMIT_BN:.0f}bn a year without Congress."
        elif not reason and locked and any(c.instrument.authority == "budget" for c in draft.changes):
            reason = "Last year's budget was rolled over, so ministers cannot move money."
        result.append(self._route(draft, "executive", "Today", reason, "No vote. It starts this month."))

        vote = self._vote(draft, "decree")
        risk = 0 if draft.urgent else 1
        result.append(self._route(
            draft, "decree", "Today", block,
            "It starts now. Congress must confirm it next month or it falls."
            + ("" if draft.urgent else " Without a real emergency, the Constitutional Court will probably strike it down, about 7 times in 10."),
            vote=vote, court_risk=risk, legitimacy=-3 if draft.urgent else -6))

        result.append(self._route(draft, "bill", f"After a vote in month {self.month + 3}", block,
                                  "Slow and solid. You have three months to find the votes.", vote=self._vote(draft, "bill")))

        proposal = self.macro.budget.proposal
        lever_keys = {c.instrument.lever for c in draft.changes}
        open_budget = proposal is not None and proposal.status in {"DRAFT", "SUBMITTED"}
        if not open_budget:
            reason = "The budget is only open from October to December."
        elif "" in lever_keys or not lever_keys <= set(BUDGET_SPENDING_KEYS) | set(BUDGET_TAX_KEYS):
            reason = "The budget can only carry spending and tax rates."
        else:
            reason = block
        vote = None
        if not reason:
            trial = copy.deepcopy(self.macro)
            for change in self._lever_changes(draft):
                shift_proposal(trial, change.key, change.delta)
            vote = self._vote_dict(self.campaign.politics.preview_budget_vote(trial.budget.proposal, trial), self.campaign.politics)
        result.append(self._route(draft, "budget", "In January, if Congress passes the budget", reason,
                                  "Cheapest. It stands or falls with the whole budget in December.", vote=vote))
        return result

    def _route(self, draft: Draft, route: str, when: str, reason: str, note: str, vote=None, court_risk=0,
               legitimacy=0) -> Dict[str, Any]:
        cost = self.capital_cost(draft, route)
        if not reason and self.politics.campaign_status != "ACTIVE":
            reason = "Your term has ended."
        if not reason and self.politics.political_capital < cost:
            reason = f"You need {cost:.0f} political capital and have {self.politics.political_capital:.0f}."
        return {"id": route, "label": ROUTE_LABELS[route], "when": when, "available": not reason, "reason": reason, "note": note,
                "cost": cost, "vote": vote, "court_risk": court_risk, "legitimacy": legitimacy}

    def _vote(self, draft: Draft, route: str) -> Dict[str, Any]:
        bill = BillState("preview", "custom_bill", draft.title, route, self.month, self.month,
                         controversy=draft.controversy, custom_alignment=draft.alignment)
        return self._vote_dict(self.campaign.politics.preview_vote(bill), self.campaign.politics)

    @staticmethod
    def _vote_dict(result, politics) -> Dict[str, Any]:
        return {"ayes": result.ayes, "nays": result.nays, "abstentions": result.abstentions, "passes": result.passes,
                "lines": dict(result.bloc_line), **politics.odds(result)}

    @staticmethod
    def _lever_changes(draft: Draft) -> List[LeverChange]:
        limits = {c.instrument.lever: (c.instrument.low * c.instrument.scale, c.instrument.high * c.instrument.scale)
                  for c in draft.changes if c.instrument.lever}
        result = []
        for key, delta in draft.lever_deltas.items():
            low, high = limits.get(key, (0.0, 1e9))
            result.append(LeverChange(key, delta=delta, low=low, high=high))
        return result

    # ------------------------------------------------------------- deciding

    def _bill(self, draft: Draft, route: str, hidden: bool = True) -> BillState:
        """Everything the engines need to carry out the decision."""
        self.sequence += 1
        bill_id = f"act-{self.month + 1}-{self.sequence}"
        live = self.in_force()
        undone = {c.key for c in draft.changes if c.instrument.is_reform and f"{c.key}{'-' if c.increase else '+'}" in live}
        payloads = [
            ClampedPolicyPayload(source_agent="Decision_Desk", policy_id=f"{bill_id}:{key}:{target}",
                                 target_variable=TargetVariable(target), impact_tier=ImpactTier(tier), lag_archetype=LagArchetype(lag))
            for key, target, tier, lag in draft.effects if key not in undone
        ]
        unseen = []
        if hidden:
            for change in draft.changes:
                side = change.instrument.side_up if change.increase else change.instrument.side_down
                if side is None or change.size < 0.6 or change.key in undone or self.rng.random() > 0.75:
                    continue
                for number, (target, tier, lag) in enumerate(side.effects):
                    clue = DiegeticDiagnosticClue(
                        channel=DiagnosticChannel.INVESTIGATIVE_PRESS, source_agent="Unseen_Consequence",
                        headline_or_memo=side.discovery, trigger_delay_months=1) if number == 0 else None
                    unseen.append((side.delay, ClampedPolicyPayload(
                        source_agent="Unseen_Consequence", policy_id=f"{bill_id}:side-{change.key}:{target.value}",
                        target_variable=target, impact_tier=tier, lag_archetype=lag, diegetic_diagnostic_clue=clue)))
        replaces = [f"{record.decision_id}:{key}" for record in self.records if record.status == "IN_FORCE" for key in undone]
        replaces += [prefix.replace(":", ":side-", 1) for prefix in replaces]
        vote_month = self.month + {"decree": 1, "bill": 3}.get(route, 0)
        bill = BillState(
            bill_id=bill_id, definition_id="custom_bill", title=draft.title, route="ordinary" if route == "bill" else route,
            introduced_month=self.month, vote_month=vote_month, status="IN_PARLIAMENT" if route == "bill" else "ENACTED",
            controversy=draft.controversy, urgent_necessity=draft.urgent,
            court_challenge_month=self.month + 7 if route == "decree" and not draft.urgent else None,
            custom_alignment=dict(draft.alignment), custom_payloads=payloads, lever_changes=self._lever_changes(draft),
            hidden_payloads=unseen, mood=dict(draft.mood), replaces=replaces, needs_ratification=route == "decree",
        )
        if hidden:
            self._draw(bill, draft, self.rng)
        return bill

    @staticmethod
    def _draw(bill: BillState, draft: Draft, rng) -> None:
        """Decide how this measure will really work out. Nobody is told."""
        well = {c.key: _clip(rng.lognormal(-0.5 * STRENGTH_DOUBT ** 2, STRENGTH_DOUBT), 0.25, 2.2) for c in draft.changes}
        bill.strengths = {p.policy_id: well[p.policy_id.split(":")[1]] for p in bill.custom_payloads}
        bill.mood = {group: points * _clip(rng.normal(1.0, MOOD_DOUBT), -0.5, 2.5) for group, points in bill.mood.items()}
        # Small measures pass without much reaction. Otherwise a term of small fixes would drift by chance alone.
        weight = min(1.4, 0.8 * sum(min(2.0, c.size) for c in draft.changes))
        for target, spread in ANSWERS:
            policy_id = f"{bill.bill_id}:answer:{target.value}"
            bill.custom_payloads.append(ClampedPolicyPayload(
                source_agent="How_People_React", policy_id=policy_id, target_variable=target,
                impact_tier=ImpactTier.HIGH_INCREASE, lag_archetype=LagArchetype.RAMP_UP_3_TO_9M))
            bill.strengths[policy_id] = weight * rng.normal(0.0, spread)

    def decide(self, draft: Draft, route: str, forecast: Optional[Dict[str, Any]] = None, answers: bool = False) -> Record:
        """Take the decision. Raises ValueError with a reason the player can act on."""
        if not draft.usable:
            raise ValueError("There is no measure here yet that the government could carry out.")
        choice = next((r for r in self.routes(draft) if r["id"] == route), None)
        if choice is None:
            raise ValueError("Choose one of the listed ways to decide this.")
        if not choice["available"]:
            raise ValueError(choice["reason"])
        if answers and self.active is None:
            raise ValueError("That situation has already been settled.")
        politics, state = self.campaign.politics, self.politics
        if forecast is None and draft.changes:
            forecast = self.envision(draft, route)
        state.political_capital = _clip(state.political_capital - choice["cost"], 0, 100)
        bill = self._bill(draft, route)
        bill.political_cost = choice["cost"]
        record = Record(bill.bill_id, self.month, draft.title, draft.text, route, "DONE", draft, bill, forecast=forecast)
        self.records.append(record)
        self._react(draft, 1.0 if route != "bill" else 0.6)
        if route == "statement":
            politics.shift_mood(self.macro, draft.mood, 1.0)
            state.government_approval = _clip(state.government_approval + 0.4 * sum(draft.mood.values()) / max(1, len(draft.mood)), 0, 100)
            politics._news("The Establishment Center-Left Daily", draft.title, draft.summary or draft.text)
        elif route in {"executive", "decree"}:
            state.government_cohesion = _clip(state.government_cohesion - 1.5 * draft.controversy, 0, 100)
            if route == "decree":
                state.bills.append(bill)
                state.decrees_issued += 1
                state.laws_enacted += 1
                state.institutional_legitimacy = _clip(state.institutional_legitimacy + choice["legitimacy"], 0, 100)
            self._start(record, self.month + 1)
            politics._news("The Establishment Center-Left Daily", f"Government orders: {draft.title}",
                           draft.summary + (" Congress votes on it next month." if route == "decree" else ""))
        elif route == "bill":
            record.status = "IN_PARLIAMENT"
            state.bills.append(bill)
            politics._news("The Parliamentary Wire", f"Government sends {draft.title} to Congress",
                           f"{draft.summary} Deputies vote in month {bill.vote_month}.")
        else:  # budget
            record.status = "IN_BUDGET"
            record.shadow = self._shadow()
            for change in bill.lever_changes:
                if shift_proposal(self.macro, change.key, change.delta):
                    bill.applied_levers[change.key] = bill.applied_levers.get(change.key, 0.0) + change.delta
            politics._news("The Financial & Market Daily", f"Budget draft now includes: {draft.title}", draft.summary)
        politics._log(f"Decided: {draft.title} ({ROUTE_LABELS[route].lower()}).")
        self.note("decision", draft.title, decision_id=record.decision_id, route=ROUTE_LABELS[route])
        if answers:
            self._settle_own_way(draft)
        return record

    def _shadow(self) -> Optional[HardLayerEngine]:
        """A copy of the economy as it stands before the decision bites."""
        running = [r for r in self.records if r.shadow is not None and not r.frozen]
        if len(running) >= MAX_SHADOWS:
            self._freeze(running[0])
        return fork_engine(self.campaign.hard)

    @staticmethod
    def _freeze(record: Record) -> None:
        record.frozen, record.shadow = True, None

    def _start(self, record: Record, start_month: int) -> None:
        """Put an immediate decision into force between two months."""
        politics = self.campaign.politics
        record.shadow = self._shadow()
        politics.policy_events.clear()
        politics.enact(record.bill, self.macro, self.campaign.hard, start_month)
        self._mirror_events()
        self._came_into_force(record, start_month)

    def _came_into_force(self, record: Record, month: int) -> None:
        record.status, record.effective_month = "IN_FORCE", month
        self.ever |= record.keys
        for key in self.programme:
            if key == "taxes" and key not in self.broken and not PLEDGES[key].check(self.macro, self.politics, self.in_force()):
                self.broken.append(key)
                for cohort in self.macro.cohorts.values():
                    cohort.approval_rating = _clip(cohort.approval_rating - 3.0, 10, 88)
                self.note("pledge", "You broke your promise not to raise taxes. Everyone has the poster.")
                self.campaign.politics._news("The Conservative & Business Daily", "“No new taxes,” the Prime Minister said",
                                             "The campaign poster is back on front pages today.", "WARNING")

    def _react(self, draft: Draft, scale: float) -> None:
        """People with a stake in the measure change their minds about you."""
        for change in draft.changes:
            sign = 1 if change.increase else -1
            force = _clip(change.size ** 0.5, 0.5, 1.5)
            for voice in change.instrument.voices:
                actor = self.politics.stakeholders.get(voice.stakeholder_id)
                if actor:
                    points = 9 * scale * force * sign * voice.likes_increase
                    actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + points, -100, 100)
                    actor.trust_score = _clip(actor.trust_score + 0.35 * points, -100, 100)

    # ------------------------------------------------------------- envision

    def envision(self, draft: Draft, route: str = "") -> Dict[str, Any]:
        """Two years with the decision against two years without it, as a range.

        The draws are fixed for the month, so asking again gives the same answer and
        no better one. Side effects nobody foresees stay out.
        """
        if not draft.changes:
            raise ValueError("There is no measure here to look ahead to.")
        # A bill is voted before its third month is played, so two months pass without it.
        delay = {"bill": 2, "budget": (12 - self.month % 12) % 12}.get(route, 0)
        probe = copy.copy(self)
        probe.rng = np.random.default_rng(0)
        bill = Desk._bill(probe, draft, "executive", hidden=False)

        def apply(twin, number: int) -> None:
            law = copy.deepcopy(bill)
            Desk._draw(law, draft, np.random.default_rng([self.seed, self.month, number, 8]))
            twin.politics.enact(law, twin.hard.state, twin.hard, twin.hard.state.month_tick + 1)

        seed = 1000 * self.seed + self.month
        without = run_futures(self.campaign, None, seed=seed)
        with_it = run_futures(self.campaign, apply, delay=delay, seed=seed)
        result = compare(without, with_it, delay)
        result["from_month"] = self.month
        return result

    # ------------------------------------------------------------- the month

    def before_month(self) -> Optional[HardLayerEngine]:
        """Called first. Returns a copy of the economy if a vote may change it this month."""
        self.fresh = []
        if self.active is not None:
            dilemma = DILEMMAS[self.active.key]
            self._apply_option(dilemma, dilemma.ignored, ignored=True)
        self.campaign.politics.policy_events.clear()
        self.report = None
        due = any(r.status == "IN_PARLIAMENT" and r.bill.vote_month <= self.month + 1 for r in self.records)
        return self._shadow() if due else None

    def _mirror_events(self, before: Optional[HardLayerEngine] = None) -> None:
        """Repeat what just started or ended in every economy that should have it."""
        hard = self.campaign.hard
        by_id = {r.decision_id: r for r in self.records}
        events = self.campaign.politics.policy_events
        for bill, sign in events:
            record = by_id.get(bill.bill_id)
            if record and sign > 0 and record.shadow is None and before is not None and not record.frozen:
                record.shadow = fork_engine(before)
        for record in self.records:
            if record.shadow is None:
                continue
            twin = record.shadow.state
            for bill, sign in events:
                if bill.bill_id == record.decision_id:
                    continue
                for key, delta in bill.applied_levers.items():
                    shift_lever(twin, key, sign * delta)
                if sign > 0:
                    self.campaign.politics.shift_mood(twin, bill.mood, 1.0)
            own = f"{record.decision_id}:"
            schedules = [s for s in hard.bridge.active_schedules if not s.payload.policy_id.startswith(own)]
            if record.status not in {"REJECTED", "ANNULLED"}:
                schedules += record.bill.replaced_schedules
            record.shadow.bridge.active_schedules = [s.model_copy() for s in schedules]
        events.clear()

    @staticmethod
    def _inputs(state: MacroState) -> Tuple[float, float, float]:
        return (state.fiscal.regional_execution_multiplier, state.expectations.institutional_credibility,
                state.expectations.business_confidence_index)

    def after_politics(self, before: Optional[HardLayerEngine], inputs: Tuple[float, float, float]) -> None:
        """Politics has acted on the real economy. Pass everything but the decision itself to its twin."""
        for record in self.records:
            if record.status == "IN_PARLIAMENT" and record.bill.status == "ENACTED":
                self._mirror_pending(record, before)
            elif record.status in {"IN_PARLIAMENT", "IN_FORCE"} and record.bill.status in {"REJECTED", "ANNULLED"}:
                if record.status == "IN_PARLIAMENT":
                    self.note("vote", f"Congress rejected “{record.title}”.", decision_id=record.decision_id)
                else:
                    who = "Congress" if record.bill.status == "REJECTED" else "The Constitutional Court"
                    self.note("vote", f"{who} struck down “{record.title}”.", decision_id=record.decision_id)
                record.status = record.bill.status
            if record.bill.court_upheld:
                record.bill.court_upheld = False
                self.note("vote", f"The Constitutional Court upheld “{record.title}”.", decision_id=record.decision_id)
        self._mirror_events(before)
        state = self.macro
        now = self._inputs(state)
        proposal = state.budget.proposal
        for record in self.records:
            if record.shadow is None:
                continue
            twin = record.shadow.state
            twin.fiscal.regional_execution_multiplier = _clip(
                twin.fiscal.regional_execution_multiplier + now[0] - inputs[0], 0.65, 1.15)
            twin.expectations.institutional_credibility = _clip(
                twin.expectations.institutional_credibility + now[1] - inputs[1], 0.10, 0.98)
            twin.expectations.business_confidence_index = _clip(
                twin.expectations.business_confidence_index + now[2] - inputs[2], 0, 100)
            for sector_id, sector in state.sectors.items():
                twin.sectors[sector_id].strike_disruption = sector.strike_disruption
            twin.budget.enabled, twin.budget.auto_approve = state.budget.enabled, state.budget.auto_approve
            twin.budget.indexation_rules = copy.deepcopy(state.budget.indexation_rules)
            twin.budget.proposal = copy.deepcopy(proposal)
            if record.status in {"IN_FORCE", "IN_BUDGET"}:
                for key, delta in record.bill.applied_levers.items():
                    shift_proposal(twin, key, -delta)
        if proposal is not None and proposal.status == "REJECTED":
            for record in self.records:
                if record.status == "IN_BUDGET":
                    record.status = "REJECTED"
                    self._freeze(record)
                    self.note("vote", f"The budget fell in Congress, and “{record.title}” fell with it.", decision_id=record.decision_id)

    def _mirror_pending(self, record: Record, before: Optional[HardLayerEngine]) -> None:
        if record.shadow is None and before is not None:
            record.shadow = fork_engine(before)
        self._came_into_force(record, self.month + 1)
        result = record.bill.result
        self.note("vote", f"Congress passed “{record.title}”, {result.ayes} to {result.nays}.", decision_id=record.decision_id)

    def step_shadows(self, luck: Dict[str, Any]) -> None:
        """Play the same month, with the same luck, in the economies without each decision."""
        for record in self.records:
            if record.shadow is None:
                continue
            record.shadow.rng.bit_generator.state = copy.deepcopy(luck)
            record.shadow.enable_stochastic_shocks = self.campaign.hard.enable_stochastic_shocks
            record.shadow.step_month()
            record.shadow.history.clear()

    def after_month(self, previous: MacroState) -> None:
        events: List[str] = []
        now = read_all(self.macro)
        politics = self.campaign.politics
        for record in self.records:
            if record.status == "IN_BUDGET" and self.month % 12 == 1:
                self._came_into_force(record, self.month)
                politics.shift_mood(self.macro, record.bill.mood, 1.0)
                events.append(f"“{record.title}” is now in force with the new budget.")
            if record.shadow is None or record.effective_month is None:
                continue
            twin = read_all(record.shadow.state)
            record.impact_months.append(self.month)
            for key, value in now.items():
                record.impact.setdefault(key, []).append(round(value - twin[key], 4))
            events += self._discover(record)
            age = self.month - record.effective_month + 1
            if age == 12 and record.status == "IN_FORCE":
                verdict = self.verdict(record)
                if verdict:
                    events.append(f"One year of “{record.title}”: {verdict} than without it.")
                    self.note("anniversary", f"One year of “{record.title}”: {verdict} than without it.", decision_id=record.decision_id)
            if age >= MEASURED_MONTHS or (record.status in {"REJECTED", "ANNULLED"} and age >= 18):
                self._freeze(record)
        events += self._world(previous)
        if self.programme and self.month == REVIEW_MONTH:
            events += self._judge_programme()
        self.narration = None
        self.report = self._report(previous, now, list(dict.fromkeys(self.fresh + events)))
        if self.story and self.politics.campaign_status == "ACTIVE" and self.month < self.politics.election_month:
            self._next_dilemma()

    def _discover(self, record: Record) -> List[str]:
        found = []
        known = {r["text"] for r in record.revealed}
        for schedule in self.campaign.hard.bridge.active_schedules:
            payload = schedule.payload
            if schedule.clue_emitted and payload.policy_id.startswith(f"{record.decision_id}:side-"):
                text = payload.diegetic_diagnostic_clue.headline_or_memo
                if text not in known:
                    record.revealed.append({"month": self.month, "text": text})
                    self.note("discovery", text, decision_id=record.decision_id)
                    self.campaign.politics._news("The Parliamentary Wire", f"The side of “{record.title}” nobody mentioned", text, "WARNING")
                    found.append(f"{text} (an effect of “{record.title}”)")
        return found

    def verdict(self, record: Record, limit: int = 2) -> str:
        """The clearest measured results, in words."""
        rows = []
        for key, metric in METRICS.items():
            series = record.impact.get(key)
            if series and key != "output" and abs(series[-1]) >= metric.notice:
                rows.append((abs(series[-1]) / metric.notice, describe({"label": metric.label, "digits": metric.digits, "diff": series})))
        rows.sort(reverse=True)
        words = [text for _, text in rows[:limit]]
        return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)

    @staticmethod
    def held(record: Record) -> Optional[Dict[str, Any]]:
        """Did the figure this decision was mostly about stay inside its forecast range?"""
        if not record.forecast or len(record.impact_months) < 6 or record.status != "IN_FORCE":
            return None
        metrics = record.forecast["metrics"]
        key = max((k for k in METRICS if k != "output"), key=lambda k: max(map(abs, metrics[k]["diff"])) / METRICS[k].notice)
        at = min(record.impact_months[-1] - record.forecast["from_month"], record.forecast["months"])
        real = record.impact[key][at - record.impact_months[0] + record.forecast["from_month"]]
        low, high, slack = metrics[key]["diff_low"][at], metrics[key]["diff_high"][at], 0.5 * METRICS[key].notice
        side = "below" if real < low - slack else "above" if real > high + slack else "inside"
        return {"key": key, "label": METRICS[key].label, "side": side}

    def _world(self, previous: MacroState) -> List[str]:
        lines = []
        old, new = previous.exogenous, self.macro.exogenous
        change = new.oil_price / max(1.0, old.oil_price) - 1
        if abs(change) > 0.12:
            lines.append(f"Oil {'jumped' if change > 0 else 'fell'} {abs(change):.0%} in a month, to ${new.oil_price:.0f} a barrel.")
        if abs(new.ecb_rate - old.ecb_rate) >= 0.0020:
            lines.append(f"The European Central Bank {'raised' if new.ecb_rate > old.ecb_rate else 'cut'} rates to {100 * new.ecb_rate:.2f}%.")
        if new.climate_drought_index > 0.55 >= old.climate_drought_index:
            lines.append("Drought: reservoirs have fallen to emergency levels.")
        if new.ez_output_gap < -0.02 <= old.ez_output_gap:
            lines.append("The rest of the eurozone has slipped into recession and buys less from Spain.")
        if self.macro.budget.prorogued and not previous.budget.prorogued:
            lines.append("There is no new budget. Last year's figures roll over.")
        return lines

    def _report(self, previous: MacroState, now: Dict[str, float], events: List[str]) -> Dict[str, Any]:
        """What changed since you took office, and how much of it is yours."""
        before = read_all(previous)
        rows = []
        for key in ("approval", "unemployment", "inflation", "rents", "deficit", "spread"):
            metric = METRICS[key]
            shares = [
                {"title": r.title, "decision_id": r.decision_id, "effect": round(r.impact[key][-1], 3)}
                for r in self.records if r.impact.get(key) and not (r.frozen and r.status != "IN_FORCE")
                and abs(r.impact[key][-1]) >= metric.notice
            ]
            shares.sort(key=lambda s: -abs(s["effect"]))
            total = now[key] - self.start[key]
            yours = sum(s["effect"] for s in shares)
            rows.append({
                "key": key, "label": metric.label, "unit": metric.unit, "good": metric.good, "digits": metric.digits,
                "now": round(now[key], 3), "month_change": round(now[key] - before[key], 3), "since_start": round(total, 3),
                "yours": round(yours, 3), "world": round(total - yours, 3), "decisions": shares[:5],
            })
        return {"month": self.month, "rows": rows, "events": events[:8]}

    # ------------------------------------------------------------- crises

    def _next_dilemma(self) -> None:
        self.active = None
        due = next((f for f in self.follow_ups if f[0] <= self.month), None)
        if due:
            self.follow_ups.remove(due)
            self._open(due[1])
            return
        self.quiet_months += 1
        if self.month and self.quiet_months < 2 and self.rng.random() > 0.45:
            return
        choices = [d for d in DILEMMAS.values()
                   if not d.follow_only and d.key not in self.used and d.when(self.macro, self.politics)]
        if choices:
            weights = np.array([d.weight for d in choices])
            self._open(str(choices[int(self.rng.choice(len(choices), p=weights / weights.sum()))].key))

    def _open(self, key: str) -> None:
        dilemma = DILEMMAS[key]
        self.used.add(key)
        self.quiet_months = 0
        self.active = ActiveDilemma(key, self.month, dilemma.body.format(**facts(self.macro)))
        self.note("opened", dilemma.title)

    def option_draft(self, option: Option) -> Draft:
        return draft_from_changes(option.label, list(option.wishes), self.macro, self.politics)

    def option_problem(self, option: Option, draft: Draft) -> str:
        if self.politics.political_capital < option.capital:
            return f"You need {option.capital:.0f} political capital."
        if self.macro.fiscal.troika_memorandum_active and draft.yearly_cost_bn > 0.05:
            return "The rescue programme does not allow new spending."
        return ""

    def answer(self, key: str, index: int) -> str:
        if self.active is None or self.active.key != key:
            raise ValueError("That situation has already been settled.")
        dilemma = DILEMMAS[key]
        if not 0 <= index < len(dilemma.options):
            raise ValueError("Choose one of the options.")
        option = dilemma.options[index]
        problem = self.option_problem(option, self.option_draft(option))
        if problem:
            raise ValueError(problem)
        return self._apply_option(dilemma, option)

    def _apply_option(self, dilemma: Dilemma, option: Option, ignored: bool = False) -> str:
        state = self.politics
        if option.wishes:
            draft = self.fit(self.option_draft(option))
            if draft.changes:
                draft.title = option.label
                draft.mood = {}  # The option already says how people take it.
                forecast = self.envision(draft)
                bill = self._bill(draft, "dilemma")
                record = Record(bill.bill_id, self.month, option.label, option.detail, "dilemma", "DONE", draft, bill, forecast=forecast)
                self.records.append(record)
                self._start(record, self.month + 1)
        state.political_capital = _clip(state.political_capital - option.capital, 0, 100)
        state.government_cohesion = _clip(state.government_cohesion + option.cohesion, 0, 100)
        state.institutional_legitimacy = _clip(state.institutional_legitimacy + option.legitimacy, 0, 100)
        state.government_approval = _clip(state.government_approval + 0.5 * option.approval, 0, 100)
        for cohort in self.macro.cohorts.values():
            cohort.approval_rating = _clip(cohort.approval_rating + 1.5 * option.approval, 10, 88)
        for twin in (r.shadow.state for r in self.records if r.shadow is not None):
            for cohort in twin.cohorts.values():
                cohort.approval_rating = _clip(cohort.approval_rating + 1.5 * option.approval, 10, 88)
        for person, points in option.people.items():
            actor = state.stakeholders[person]
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 1.6 * points, -100, 100)
            actor.trust_score = _clip(actor.trust_score + points, -100, 100)
        for party, points in option.parties.items():
            state.blocs[party].support = _clip(state.blocs[party].support + points, 0, 100)
        if option.follow_up and option.follow_up not in self.used:
            self.follow_ups.append((self.month + option.follow_in, option.follow_up))
        self.active = None
        choice = "You did not decide." if ignored else f"You chose: {option.label}."
        self.note("crisis", f"{dilemma.title}. {choice} {option.outcome}")
        self.campaign.politics._log(f"{dilemma.title}: {'left unanswered' if ignored else option.label}.")
        self.campaign.politics._news("The Parliamentary Wire", dilemma.title, option.outcome, "WARNING" if ignored else "NEUTRAL")
        return option.outcome

    def _settle_own_way(self, draft: Draft) -> None:
        dilemma = DILEMMAS[self.active.key]
        for person, _ in dilemma.speakers:
            actor = self.politics.stakeholders[person]
            actor.trust_score = _clip(actor.trust_score + 4, -100, 100)
        self.active = None
        self.note("crisis", f"{dilemma.title}. You answered in your own way: {draft.title}.")

    # ------------------------------------------------------------- programme

    def choose_programme(self, keys: List[str]) -> None:
        if self.programme:
            raise ValueError("Your programme is already public.")
        if self.month > 1:
            raise ValueError("The campaign is over. You can no longer change your promises.")
        if len(set(keys)) != PLEDGE_COUNT or any(k not in PLEDGES for k in keys):
            raise ValueError(f"Choose {PLEDGE_COUNT} promises.")
        self.programme = list(dict.fromkeys(keys))
        self.note("pledge", "Your promises: " + "; ".join(PLEDGES[k].label for k in self.programme) + ".")

    def _judge_programme(self) -> List[str]:
        lines = []
        for key in self.programme:
            kept = key not in self.broken and PLEDGES[key].check(self.macro, self.politics, self.in_force())
            for cohort in self.macro.cohorts.values():
                cohort.approval_rating = _clip(cohort.approval_rating + (4.0 if kept else -3.0), 10, 88)
            lines.append(f"Promise {'kept' if kept else 'not kept'}: {PLEDGES[key].label}.")
            self.note("pledge", lines[-1])
        return lines

    # ------------------------------------------------------------- raw edits

    def mirror_edit(self, before: MacroState) -> None:
        """Repeat a direct edit from the laboratory in every twin economy."""
        now = self.macro
        for record in self.records:
            if record.shadow is None:
                continue
            twin = record.shadow.state
            pairs = [(before, now, twin), (before.fiscal, now.fiscal, twin.fiscal),
                     (before.exogenous, now.exogenous, twin.exogenous), (before.expectations, now.expectations, twin.expectations)]
            pairs += [(before.cohorts[c], now.cohorts[c], twin.cohorts[c]) for c in now.cohorts]
            pairs += [(before.sectors[s], now.sectors[s], twin.sectors[s]) for s in now.sectors]
            for old, new, target in pairs:
                for name, value in vars(new).items():
                    was = getattr(old, name)
                    if isinstance(value, bool):
                        if value != was:
                            setattr(target, name, value)
                    elif isinstance(value, (int, float)) and value != was:
                        setattr(target, name, getattr(target, name) + value - was)

    # ------------------------------------------------------------- for the UI

    def draft_payload(self, draft: Draft) -> Dict[str, Any]:
        return {
            "title": draft.title, "summary": draft.summary, "text": draft.text, "usable": draft.usable, "symbolic": draft.symbolic,
            "changes": [{"key": c.key, "text": c.text, "note": c.note, "increase": c.increase} for c in draft.changes],
            "not_understood": draft.not_understood, "suggestions": draft.suggestions, "outside_power": draft.outside_power,
            "risks": draft.risks, "voices": draft.voices, "yearly_cost_bn": round(draft.yearly_cost_bn, 2),
            "mood": {str(k): round(v, 1) for k, v in draft.mood.items()}, "controversy": round(draft.controversy, 2),
            "urgent": draft.urgent, "reader": draft.reader, "routes": self.routes(draft) if draft.usable else [],
        }

    def payload(self) -> Dict[str, Any]:
        active = None
        if self.active is not None:
            dilemma = DILEMMAS[self.active.key]
            options = []
            for index, option in enumerate(dilemma.options):
                draft = self.option_draft(option)
                options.append({
                    "index": index, "label": option.label, "detail": option.detail, "cost": option.capital,
                    "changes": [c.text for c in draft.changes], "yearly_cost_bn": round(draft.yearly_cost_bn, 1),
                    "can_envision": bool(draft.changes), "problem": self.option_problem(option, draft),
                })
            active = {"key": self.active.key, "title": dilemma.title, "body": self.active.body, "scene": dilemma.scene,
                      "speakers": [{"stakeholder_id": s, "line": line} for s, line in dilemma.speakers], "options": options}
        done = self.in_force()
        return {
            "month": self.month,
            "dilemma": active,
            "programme": [{
                "key": k, "label": PLEDGES[k].label, "progress": PLEDGES[k].progress(self.macro, self.politics, done),
                "on_track": k not in self.broken and PLEDGES[k].check(self.macro, self.politics, done), "broken": k in self.broken,
            } for k in self.programme],
            "pledges": [{"key": p.key, "label": p.label, "detail": p.detail} for p in PLEDGES.values()] if not self.programme else [],
            "can_pledge": not self.programme and self.month <= 1,
            "report": self.report,
            "narration": self.narration,
            "timeline": self.timeline[-60:],
            "decisions": [self.record_payload(r) for r in reversed(self.records)],
            "metrics": {k: {"label": m.label, "unit": m.unit, "good": m.good, "digits": m.digits, "notice": m.notice}
                        for k, m in METRICS.items()},
            "people": [{"key": p.key, "name": p.name, "who": p.who, "cohort": p.cohort} for p in PEOPLE],
        }

    def record_payload(self, record: Record) -> Dict[str, Any]:
        forecast = None
        if record.forecast:
            forecast = {
                "from_month": record.forecast["from_month"],
                **{part: {k: m[part] for k, m in record.forecast["metrics"].items()} for part in ("diff", "diff_low", "diff_high")},
                "people": {p["key"]: p["diff"] for p in record.forecast["people"]},
            }
        return {
            "decision_id": record.decision_id, "month": record.month, "title": record.title, "text": record.text,
            "route": ROUTE_LABELS[record.route], "status": record.status, "effective_month": record.effective_month,
            "vote_month": record.bill.vote_month if record.status == "IN_PARLIAMENT" else None,
            "changes": [c.text for c in record.draft.changes], "yearly_cost_bn": round(record.draft.yearly_cost_bn, 1),
            "voices": record.draft.voices, "revealed": record.revealed, "frozen": record.frozen,
            "months": record.impact_months, "impact": record.impact, "forecast": forecast,
            "verdict": self.verdict(record, 3) if record.impact else "", "held": self.held(record),
        }


__all__ = ["Desk", "HORIZON", "INSTRUMENTS", "Record", "ROUTE_LABELS"]
