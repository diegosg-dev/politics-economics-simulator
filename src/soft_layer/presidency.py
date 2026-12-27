"""The two heads of the French executive.

When the player is the Prime Minister, the President is a character: he signs the
decrees, and dissolves the Assembly under a government he has given up on. When
the player is the President, the government is a tool that can break: he names
the Prime Minister, survives motions of censure, dissolves the Assembly, asks
voters directly, and may have to share power with the opposition.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.hard_layer import CohortId, HardLayerEngine, MacroState
from src.i18n import country, is_french, tr

from .congress import general_election
from .state import BillState, ElectionResult, Presidency

LEFT = ("social", "common", "neighbours")
RIGHT = ("government_core", "national", "navarre")
ASSEMBLY_REST = 12        # Article 12: no second dissolution within a year
REFERENDUM_REST = 18
TENURE = 3                # Months before a Prime Minister can be replaced
VACANCY_LIMIT = 2
NEW_COST, REPLACE_COST, DISSOLVE_COST = 4.0, 8.0, 10.0
POLL_ERROR = 3.0
REFERENDUM_ERROR = 5.0
VOTERS = {2: 0.22, 3: 0.34, 4: 0.12, 5: 0.03, 6: 0.29}  # Share of the ballots by age and income group


def _clip(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def _candidates() -> Dict[str, Dict[str, Any]]:
    from src.french.politics import PRIME_MINISTERS
    return PRIME_MINISTERS


class PresidencyPowers:
    """Mixed into ``PoliticalEngine``. Does nothing in a game without a President."""

    # ------------------------------------------------- the player is President

    @property
    def _opposition(self) -> Tuple[str, ...]:
        """The parties that sign every motion of censure."""
        presidency = self.state.presidency
        return LEFT[1:] if presidency and presidency.prime_minister == "opposition_leader" else LEFT

    def pm_points(self, bloc_id: str) -> float:
        presidency = self.state.presidency
        if not presidency or not presidency.prime_minister:
            return 0.0
        return _candidates()[presidency.prime_minister]["parties"].get(bloc_id, 0.0)

    def pm_cohesion(self) -> float:
        presidency = self.state.presidency
        if not presidency or not presidency.prime_minister:
            return 0.0
        return _candidates()[presidency.prime_minister]["cohesion"]

    def _presidency(self) -> Presidency:
        if self.state.presidency is None:
            raise ValueError(tr("Only the President can do this."))
        if self.state.campaign_status != "ACTIVE":
            raise ValueError(tr("Your term has ended."))
        return self.state.presidency

    def appointment_cost(self) -> float:
        presidency = self.state.presidency
        if presidency.prime_minister:
            return REPLACE_COST
        return NEW_COST if presidency.governments else 0.0

    def appointment_problem(self, person: str) -> str:
        """Why this person cannot be named today, or nothing."""
        s = self.state
        presidency, actor = s.presidency, s.stakeholders[person]
        if presidency.assembly_election_month is not None:
            return tr("Wait for the new Assembly.")
        if presidency.prime_minister == person:
            return tr("Already in office.")
        if presidency.cohabitation:
            if person != "opposition_leader":
                return tr("The new majority would bring this government down the same day.")
        elif person == "opposition_leader" and actor.trust_score < 30:
            return tr("{name} refuses. Earn a trust of 30 first.", name=actor.name)
        elif person == "navarre_whip" and s.blocs["navarre"].support < 45:
            return tr("{name} refuses: the party no longer supports you.", name=actor.name)
        elif actor.trust_score < 0:
            return tr("{name} refuses to serve under you.", name=actor.name)
        if presidency.prime_minister and s.month_tick - presidency.appointed_month < TENURE:
            return tr("You have only just named a Prime Minister. Wait until month {month}.", month=presidency.appointed_month + TENURE)
        if s.political_capital < self.appointment_cost():
            return tr("You need {capital:.0f} political capital.", capital=self.appointment_cost())
        return ""

    def appoint(self, person: str) -> None:
        presidency = self._presidency()
        if person not in _candidates():
            raise ValueError(tr("Choose one of the listed people."))
        problem = self.appointment_problem(person)
        if problem:
            raise ValueError(problem)
        s = self.state
        s.political_capital = _clip(s.political_capital - self.appointment_cost(), 0, 100)
        # A new face buys some patience, a little less each time.
        s.government_approval = _clip(s.government_approval + max(0.0, 3.0 - presidency.governments), 0, 100)
        self._install(person)

    def _install(self, person: str) -> None:
        s = self.state
        presidency, actor, choice = s.presidency, s.stakeholders[person], _candidates()[person]
        self._leave_office()
        presidency.prime_minister, presidency.appointed_month, presidency.vacant_since = person, s.month_tick, None
        presidency.governments += 1
        presidency.usual_role, actor.role = actor.role, choice["role"]
        actor.trust_score = _clip(actor.trust_score + 10, -100, 100)
        for key, points in choice["parties"].items():
            s.blocs[key].support = _clip(s.blocs[key].support + 0.6 * points, 0, 100)
        s.government_cohesion = _clip(s.government_cohesion + 0.6 * choice["cohesion"], 0, 100)
        self._news("The Parliamentary Wire", tr("{name} named Prime Minister", name=actor.name), choice["news"])
        self._log(tr("{name} named Prime Minister.", name=actor.name))

    def _leave_office(self) -> None:
        presidency = self.state.presidency
        if presidency.prime_minister:
            self.state.stakeholders[presidency.prime_minister].role = presidency.usual_role
        presidency.prime_minister, presidency.usual_role = "", ""
        presidency.vacant_since = self.state.month_tick

    def government_falls(self) -> None:
        """A motion of censure ends the government. The President stays, weaker."""
        s = self.state
        self._leave_office()
        s.censure_risk = 0.0
        s.government_cohesion = _clip(s.government_cohesion - 6, 0, 100)
        s.government_approval = _clip(s.government_approval - 3, 0, 100)

    # ------------------------------------------------------------ dissolution

    def dissolution_problem(self) -> str:
        s = self.state
        presidency, month = s.presidency, s.month_tick
        if presidency.assembly_election_month is not None:
            return tr("Voters are already on their way to the polls.")
        if month < presidency.last_assembly_election + ASSEMBLY_REST:
            return tr("The Constitution forbids it for a year after an election. Possible from month {month}.",
                      month=presidency.last_assembly_election + ASSEMBLY_REST)
        if (month + 1) % 12 == 0:
            return tr("The Assembly votes on the budget next month. Wait until January.")
        if month + 2 >= s.election_month:
            return tr("The presidential election is too close.")
        if s.political_capital < DISSOLVE_COST:
            return tr("You need {capital:.0f} political capital.", capital=DISSOLVE_COST)
        return ""

    def dissolve(self) -> None:
        presidency = self._presidency()
        problem = self.dissolution_problem()
        if problem:
            raise ValueError(problem)
        s = self.state
        s.political_capital = _clip(s.political_capital - DISSOLVE_COST, 0, 100)
        s.institutional_legitimacy = _clip(s.institutional_legitimacy - 2, 0, 100)
        presidency.assembly_election_month = s.month_tick + 1
        for bill in s.bills:  # Whatever was waiting for deputies now waits for new ones
            if bill.status == "IN_PARLIAMENT" or bill.needs_ratification or bill.needs_censure_vote:
                bill.vote_month = max(bill.vote_month, s.month_tick + 2)
        self._news("The Establishment Center-Left Daily", tr("The President dissolves the Assembly"),
                   tr("Voters elect 577 deputies next month. Nobody, not even in your party, was told before this morning."), "WARNING")
        self._log(tr("Assembly dissolved."))

    def _assembly_vote(self, macro: MacroState, rng) -> Tuple[Dict[str, float], Dict[str, int]]:
        """A snap election is a verdict on the President, sharper than one at the end of a term."""
        s = self.state
        intention = macro.headline_voting_intention_gov + 0.6 * (s.government_approval - 50) + rng.normal(0, POLL_ERROR)
        return general_election(s, intention, macro.cohorts[CohortId.YOUTH_PRECARIAT].approval_rating)

    @staticmethod
    def _left_wins(seats: Dict[str, int]) -> bool:
        return sum(seats[k] for k in LEFT) > sum(seats[k] for k in RIGHT)

    def dissolution_outlook(self, macro: MacroState) -> Dict[str, Any]:
        """What polls can honestly say about an election held now."""
        rng = np.random.default_rng(3)
        draws = [self._assembly_vote(macro, rng)[1] for _ in range(40)]
        own = sorted(d["government_core"] for d in draws)
        return {"low": own[4], "high": own[35], "now": self.state.blocs["government_core"].seats,
                "cohabitation": sum(map(self._left_wins, draws)) / len(draws)}

    def _hold_assembly_election(self, macro: MacroState) -> None:
        s = self.state
        presidency = s.presidency
        _, seats = self._assembly_vote(macro, self.vote_rng)
        before = s.blocs["government_core"].seats
        for key, count in seats.items():
            s.blocs[key].seats = count
        was, presidency.cohabitation = presidency.cohabitation, self._left_wins(seats)
        presidency.assembly_election_month, presidency.last_assembly_election = None, s.month_tick
        s.institutional_legitimacy = _clip(s.institutional_legitimacy + 3, 0, 100)
        own, left = seats["government_core"], sum(seats[k] for k in LEFT)
        name = s.blocs["government_core"].name
        if presidency.cohabitation:
            self._install("opposition_leader")
            title = tr("The left wins the Assembly: cohabitation begins")
            body = tr("{left} seats for the left, {own} for {name}. You must govern with {pm}.", left=left, own=own, name=name,
                      pm=s.stakeholders["opposition_leader"].name)
        else:
            if was:
                self._leave_office()
            title = tr("{name} wins {own} seats", name=name, own=own)
            body = (tr("An absolute majority. You no longer need anyone else’s votes.") if own >= country().majority
                    else tr("It had {before}. An absolute majority takes {needed}.", before=before, needed=country().majority))
            if own >= country().majority:
                s.government_cohesion = _clip(s.government_cohesion + 6, 0, 100)
        self._news("The Parliamentary Wire", title, body, "WARNING" if own < before else "POSITIVE")
        self._log(f"{title}. {body}")
        presidency.news.append(f"{title}. {body}")

    # ------------------------------------------------------------- referendum

    def referendum_problem(self) -> str:
        s = self.state
        last = s.presidency.last_referendum
        if any(b.status == "REFERENDUM" for b in s.bills):
            return tr("A referendum is already being organised.")
        if last is not None and s.month_tick < last + REFERENDUM_REST:
            return tr("Voters will not be called back so soon. Possible from month {month}.", month=last + REFERENDUM_REST)
        if s.month_tick + 2 >= s.election_month:
            return tr("The presidential election is too close.")
        return ""

    def _yes(self, mood: Dict[int, float], controversy: float) -> float:
        """Half of the voters answer the question. The other half answer the person asking."""
        liking = sum(weight * mood.get(group, 0.0) for group, weight in VOTERS.items())
        return 50 + 0.6 * (self.state.government_approval - 48) + 7 * liking - 4 * (controversy - 0.4)

    def referendum_odds(self, mood: Dict[int, float], controversy: float) -> Dict[str, float]:
        rng = np.random.default_rng(4)
        middle = self._yes(mood, controversy)
        draws = sorted(_clip(middle + rng.normal(0, REFERENDUM_ERROR), 5, 95) for _ in range(200))
        return {"chance": sum(d > 50 for d in draws) / 200, "low": round(draws[20]), "high": round(draws[179])}

    def _hold_referendum(self, bill: BillState, macro: MacroState, hard: HardLayerEngine) -> None:
        s = self.state
        yes = bill.referendum_yes = round(_clip(self._yes(bill.mood, bill.controversy) + self.vote_rng.normal(0, REFERENDUM_ERROR), 5, 95), 1)
        if yes > 50:
            bill.status = "ENACTED"
            s.laws_enacted += 1
            self.enact(bill, macro, hard, macro.month_tick)
            s.government_approval = _clip(s.government_approval + 2, 0, 100)
            s.institutional_legitimacy = _clip(s.institutional_legitimacy + 4, 0, 100)
            title, body = tr("Yes wins with {yes:.1f}%", yes=yes), tr("“{title}” becomes law without passing through the Assembly.", title=bill.title)
        else:
            bill.status = "REJECTED"
            s.laws_rejected += 1
            s.government_approval = _clip(s.government_approval - 4, 0, 100)
            s.political_capital = _clip(s.political_capital - 12, 0, 100)
            title, body = tr("No wins with {no:.1f}%", no=100 - yes), tr("Many voters say they were answering you, not the question about “{title}”.", title=bill.title)
        self._news("The Establishment Center-Left Daily", title, body, "POSITIVE" if yes > 50 else "WARNING")
        self._log(f"{bill.title} : {title}.")

    # -------------------------------------------------------------- the month

    def _run_presidency(self, macro: MacroState) -> None:
        s = self.state
        if self.assume_budget_passes or s.campaign_status != "ACTIVE" or not is_french():
            return  # Forecasts look at a measure, not at the fate of governments
        if s.presidency is None:
            self._president_watches(macro)
            return
        presidency = s.presidency
        if presidency.assembly_election_month is not None and s.month_tick >= presidency.assembly_election_month:
            self._hold_assembly_election(macro)
        elif presidency.vacant_since is not None:
            s.government_approval = _clip(s.government_approval - 1, 0, 100)
            if s.month_tick - presidency.vacant_since >= VACANCY_LIMIT and presidency.assembly_election_month is None:
                self._install("opposition_leader" if presidency.cohabitation else "economy_minister")
                presidency.news.append(tr("Nobody was governing. Your staff put forward {name}, and you signed.",
                                          name=s.stakeholders[presidency.prime_minister].name))
        if presidency.cohabitation:  # Voters blame the one who governs
            s.government_approval = _clip(s.government_approval + 0.4, 0, 100)

    def _president_watches(self, macro: MacroState) -> None:
        """The President judges his Prime Minister every month."""
        s = self.state
        actor = s.stakeholders.get("president")
        if actor is None:
            return
        mood = -1.5 if s.government_approval < 40 else 0.5 if s.government_approval > 52 else 0.0
        actor.trust_score = _clip(actor.trust_score + mood, -100, 100)
        if s.month_tick + 3 >= s.election_month:
            return
        if s.month_tick >= ASSEMBLY_REST and s.government_approval < 34 and actor.trust_score < -10:
            s.president_impatience += 1
        else:
            s.president_impatience = 0
        if s.president_impatience >= 3:
            s.election_month = s.month_tick + 2
            self._news("The Parliamentary Wire", tr("{name} dissolves the Assembly", name=actor.name),
                       tr("The President no longer believes in your government. Voters decide in month {month}.", month=s.election_month), "WARNING")
            self._log(tr("The President dissolved the Assembly. Election in month {month}.", month=s.election_month))

    def presidency_alerts(self) -> List[str]:
        s, alerts = self.state, []
        presidency = s.presidency
        if presidency is None:
            actor = s.stakeholders.get("president")
            if actor and s.president_impatience:
                alerts.append(tr("ÉLYSÉE — {name} is thinking of dissolving the Assembly. Rebuild trust or approval quickly.", name=actor.name))
            elif actor and actor.trust_score < 0:
                alerts.append(tr("ÉLYSÉE — {name} will not sign your decrees until trust is restored.", name=actor.name))
        elif presidency.assembly_election_month is not None:
            alerts.append(tr("ASSEMBLY — dissolved. Voters decide in month {month}.", month=presidency.assembly_election_month))
        elif not presidency.prime_minister:
            alerts.append(tr("MATIGNON — you have no Prime Minister. Nothing can be decided until you name one."))
        elif presidency.cohabitation:
            alerts.append(tr("COHABITATION — {name} governs. Only measures the left accepts will go through.",
                             name=s.stakeholders[presidency.prime_minister].name))
        return alerts

    # ---------------------------------------------------- presidential election

    def _resolve_presidential_election(self, macro: MacroState) -> None:
        """Two rounds. Only the first two candidates reach the second."""
        s, rng = self.state, self.vote_rng
        gap = s.government_approval - 50
        first = {
            "government_core": macro.headline_voting_intention_gov * 0.72 + 0.3 * gap,
            "social": 21 - 0.12 * gap, "national": 20 - 0.10 * gap,
            "common": 13 + 0.08 * (macro.cohorts[CohortId.YOUTH_PRECARIAT].approval_rating - 50), "navarre": 6.0,
        }
        first = {key: max(2.0, value + rng.normal(0, 1.5)) for key, value in first.items()}
        total = sum(first.values()) + 11  # Smaller candidates
        shares = {key: round(100 * value / total, 1) for key, value in first.items()}
        finalists = sorted(shares, key=lambda k: -shares[k])[:2]
        if "government_core" in finalists:
            rival = next(k for k in finalists if k != "government_core")
            own = 50 + 0.7 * (gap + 1) + 0.1 * (s.institutional_legitimacy - 80) + {"national": 5, "common": 4}.get(rival, 0) + rng.normal(0, 2)
            own = round(_clip(own, 20, 80), 1)
            second = {"government_core": own, rival: round(100 - own, 1)}
        else:
            own, second = 0.0, {}
        outcome = "RE_ELECTED" if own > 50 else "DEFEATED"
        seats = {key: bloc.seats for key, bloc in s.blocs.items()}
        s.election = ElectionResult(macro.month_tick, shares, seats, seats["government_core"], outcome, 0, second)
        s.campaign_status = "TERM_COMPLETE"
        s.legacy = self._compute_legacy(macro)
        if not second:
            text = tr("You came {place} with {share:.1f}%. The second round will be played without you.",
                      place=tr("third") if sorted(shares.values(), reverse=True)[2] == shares["government_core"] else tr("behind"), share=shares["government_core"])
        else:
            text = tr("{own:.1f}% in the second round, against {name}.", own=own, name=s.blocs[rival].name)
        self._news("The Parliamentary Wire", tr("You are re-elected President") if own > 50 else tr("You lose the Élysée"), text,
                   "POSITIVE" if own > 50 else "WARNING")
        self._log(text)


def presidency_payload(politics: PresidencyPowers, macro: MacroState) -> Optional[Dict[str, Any]]:
    s = politics.state
    presidency = s.presidency
    if presidency is None:
        return None
    problem = politics.dissolution_problem()
    return {
        "prime_minister": presidency.prime_minister, "since": presidency.appointed_month, "cohabitation": presidency.cohabitation,
        "governments": presidency.governments, "assembly_election_month": presidency.assembly_election_month,
        "cost": politics.appointment_cost(),
        "candidates": [{
            "id": key, "name": s.stakeholders[key].name, "title": c["title"], "detail": c["detail"], "cohesion": c["cohesion"],
            "parties": [{"name": s.blocs[b].short_name, "points": p} for b, p in c["parties"].items()],
            "problem": politics.appointment_problem(key),
        } for key, c in _candidates().items()],
        "dissolution": {"problem": problem, "cost": DISSOLVE_COST, "outlook": None if problem else politics.dissolution_outlook(macro)},
    }
