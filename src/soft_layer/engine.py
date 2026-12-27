"""Deterministic and Generative stakeholder, parliamentary, media and campaign dynamics.

Integrates:
- Real 350-seat December PGE budget votes.
- Smallville-style episodic memory with verifiable commitments.
- Committee amendments and free-form natural language bills.
- Cabinet Reshuffles (Crisis de Gobierno), Ministerial Audits, and Constructive Censure.
- Batch Proxy LLM generation for inbox, news stories, and briefings.
"""

from __future__ import annotations

import math
from statistics import fmean
from typing import Dict, List, Optional, Tuple

import numpy as np

from src.i18n import ByCountry, country, number, tr
from src.hard_layer import CohortId, HardLayerEngine, MacroState, SectorId
from src.hard_layer.levers import apply_lever, shift_lever
from src.hard_layer.state import BudgetProposal

from src.dmaster.proxies import BatchProxyEngines
from src.dmaster.memory import CommitmentTracker, EpisodicMemoryNode

from .congress import count_party, general_election
from .presidency import PresidencyPowers
from .catalog import BILL_CATALOG, create_initial_political_state, payloads_for_bill
from .state import (
    BillState,
    Correspondence,
    MemoryEntry,
    NewsStory,
    PoliticalState,
    VoteBreakdown,
)


# One optional use of the executive's time between monthly settlements.
ENGLISH_PRIORITIES = {
    "coalition": ("Convene the cabinet", {"political_capital": -4, "government_cohesion": 5}),
    "public": ("Hold a public forum", {"political_capital": -3, "government_approval": 2}),
    "party": ("Rally the party", {"government_cohesion": -3, "political_capital": 5}),
    "oversight": ("Open a public inquiry", {"political_capital": -4, "institutional_legitimacy": 4}),
}


def _french_priorities():
    from src.french.texts import PRIORITIES as titles
    return {key: (titles[key], effects) for key, (_, effects) in ENGLISH_PRIORITIES.items()}


PRIORITIES = ByCountry(ENGLISH_PRIORITIES, _french_priorities)


def _clip(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def _log_ratio(value: float, baseline: float) -> float:
    return math.log(max(0.05, value) / max(0.05, baseline))


VOTE_SWING = 8.0      # Points of support a party can move between the last count and the vote
COURT_ANNULS = 0.7    # Chance that a decree without a real emergency falls in court


class PoliticalEngine(PresidencyPowers):
    """Soft Layer and Political Orchestrator."""

    def __init__(self, seed: int = 42) -> None:
        self.state = create_initial_political_state()
        self.rng = np.random.default_rng(seed + 7919)
        self.vote_rng = np.random.default_rng(seed + 15013)
        self._bill_sequence = 0
        # Measures that started (+1) or ended (-1) since the last reset. The
        # decision desk replays them on its "what if we had not" economies.
        self.policy_events: List[Tuple[BillState, int]] = []
        self.assume_budget_passes = False  # Only for forecasts
        self.episodic_memories: Dict[str, List[EpisodicMemoryNode]] = {
            sid: [] for sid in self.state.stakeholders
        }

    def _log(self, text: str) -> None:
        self.state.action_log.append(f"M{self.state.month_tick}: {text}")
        del self.state.action_log[:-100]

    def _news(self, outlet: str, headline: str, body: str, sentiment: str = "NEUTRAL") -> None:
        self.state.news.append(NewsStory(self.state.month_tick, outlet, headline, body, sentiment))
        del self.state.news[:-120]

    def set_priority(self, month: int, priority: str) -> None:
        s = self.state
        if s.campaign_status != "ACTIVE" or month != s.month_tick:
            raise ValueError(tr("This month is closed."))
        if s.monthly_priority is not None:
            raise ValueError(tr("You already chose a priority this month."))
        if priority not in PRIORITIES:
            raise ValueError(tr("Unknown priority."))
        title, effects = PRIORITIES[priority]
        if any(getattr(s, key) + change < 0 for key, change in effects.items()):
            raise ValueError(tr("Insufficient resources for this priority."))
        if all(getattr(s, key) >= 100 for key, change in effects.items() if change > 0):
            raise ValueError(tr("This indicator is already at its maximum."))
        for key, change in effects.items():
            setattr(s, key, _clip(getattr(s, key) + change, 0, 100))
        s.monthly_priority = priority
        self._log(title + ".")

    def prepare_month(self, next_month: int, macro: MacroState, hard: HardLayerEngine) -> None:
        """Resolve due institutions and December budget votes, then publish bounded inputs."""
        self.state.monthly_priority = None
        self.state.month_tick = next_month
        self._process_due_legislation(macro, hard)
        self._process_annual_budget_vote(macro)
        self._apply_routine_institutional_inputs(macro)

    def finalize_month(self, macro: MacroState, previous: MacroState) -> None:
        """Read the completed economic tick and update people, press, commitments and campaign."""
        s = self.state
        self._update_stakeholders(macro)
        self._update_parliament(macro)
        self._update_promises(macro)
        self._generate_correspondence(macro)
        self._generate_press(macro, previous)
        self._check_constructive_censure()

        # Capital drifts towards what the government's standing can sustain, so
        # it is worth spending but never piles up on its own.
        sustainable = 14.0 + 0.6 * s.government_approval + 0.25 * s.government_cohesion
        s.political_capital = _clip(s.political_capital + 0.12 * (sustainable - s.political_capital), 0.0, 100.0)
        self._run_presidency(macro)
        if macro.month_tick >= s.election_month and s.election is None and s.campaign_status == "ACTIVE":
            if s.presidency:
                self._resolve_presidential_election(macro)
            else:
                self._resolve_election(macro)
        self._update_briefing(macro)

    def enact(self, bill: BillState, macro: MacroState, hard: HardLayerEngine, start_month: int) -> None:
        """Put a measure into force: laws, money, first reactions and what nobody has noticed yet."""
        active = hard.bridge.active_schedules
        ended = [s for s in active if any(s.payload.policy_id.startswith(f"{p}:") for p in bill.replaces)]
        if ended:
            bill.replaced_schedules = ended
            hard.bridge.active_schedules = [s for s in active if not any(s is old for old in ended)]
        for payload in payloads_for_bill(bill):
            hard.bridge.register_payload(payload, current_month=start_month, strength=bill.strengths.get(payload.policy_id, 1.0))
        for delay, payload in bill.hidden_payloads:
            hard.bridge.register_payload(payload, current_month=start_month + delay, strength=bill.strengths.get(payload.policy_id, 1.0))
        bill.applied_levers = {}
        for change in bill.lever_changes:
            bill.applied_levers[change.key] = bill.applied_levers.get(change.key, 0.0) + apply_lever(macro, change)
        self.shift_mood(macro, bill.mood, 1.0)
        self.policy_events.append((bill, 1))

    def withdraw(self, bill: BillState, macro: MacroState, hard: HardLayerEngine) -> None:
        """Undo a measure that a court or Congress has struck down."""
        hard.bridge.revoke_policy(bill.bill_id)
        hard.bridge.active_schedules.extend(bill.replaced_schedules)
        for key, delta in bill.applied_levers.items():
            shift_lever(macro, key, -delta)
        self.policy_events.append((bill, -1))

    @staticmethod
    def shift_mood(macro: MacroState, mood: Dict[int, float], scale: float) -> None:
        for cohort_id, points in mood.items():
            cohort = macro.cohorts[CohortId(cohort_id)]
            cohort.approval_rating = _clip(cohort.approval_rating + scale * points, 10.0, 88.0)

    def _apply_routine_institutional_inputs(self, macro: MacroState) -> None:
        s = self.state
        unions = [s.stakeholders["industrial_unions"], s.stakeholders["service_unions"]]
        union_alienation = -fmean(actor.ideological_satisfaction for actor in unions)
        youth = macro.cohorts[CohortId.YOUTH_PRECARIAT]
        prime = macro.cohorts[CohortId.PRIME_WORKING]
        real_income_loss = fmean([
            max(0.0, 100.0 - youth.per_capita_real_disposable_index),
            max(0.0, 100.0 - prime.per_capita_real_disposable_index),
        ])
        unrest = _clip(
            0.06 + union_alienation / 115.0
            + max(0.0, macro.headline_cpi_annual - 0.025) * 4.0
            + real_income_loss / 180.0,
            0.0,
            1.0,
        )
        disruption = 0.20 * unrest * unrest
        macro.sectors[SectorId.HEAVY_INDUSTRY_AUTO].strike_disruption = disruption
        macro.sectors[SectorId.TOURISM_HOSPITALITY].strike_disruption = 0.85 * disruption
        macro.sectors[SectorId.PUBLIC_SECTOR].strike_disruption = 0.65 * disruption

        # Initial satisfaction (10) is neutral. Routine cooperation elsewhere
        # should not cancel a breakdown in one territory.
        regional_pressure = .025 * fmean(
            s.stakeholders[b.negotiator].ideological_satisfaction - 10
            for b in s.blocs.values() if b.territory
        ) / 100
        macro.fiscal.regional_execution_multiplier = _clip(
            macro.fiscal.regional_execution_multiplier + regional_pressure, 0.65, 1.15
        )

        credibility_target = _clip(
            0.25 + 0.50 * s.institutional_legitimacy / 100.0
            + 0.10 * s.government_cohesion / 100.0
            - 0.012 * max(0, s.decrees_issued - 3),
            0.15,
            0.95,
        )
        macro.expectations.institutional_credibility = _clip(
            0.88 * macro.expectations.institutional_credibility + 0.12 * credibility_target,
            0.10,
            0.98,
        )
        business_target = _clip(
            50.0 + 0.22 * s.stakeholders["employers"].ideological_satisfaction
            + 0.12 * s.stakeholders["tech_ceo"].ideological_satisfaction
            - 0.025 * max(0.0, macro.fiscal.sovereign_spread_bps - 100.0),
            15.0,
            85.0,
        )
        macro.expectations.business_confidence_index = _clip(
            0.82 * macro.expectations.business_confidence_index + 0.18 * business_target,
            0.0,
            100.0,
        )

    def introduce_bill(
        self,
        definition_id: str,
        route: str,
        macro: MacroState,
        hard: HardLayerEngine,
        urgent_necessity: bool = False,
    ) -> BillState:
        s = self.state
        if s.campaign_status != "ACTIVE":
            raise ValueError(tr("The presidential term has ended."))
        if definition_id not in BILL_CATALOG:
            raise ValueError(tr("Unknown legislation definition."))
        if route not in {"ordinary", "decree"}:
            raise ValueError(tr("Route must be ordinary or decree."))
        if any(b.definition_id == definition_id and b.status in {"IN_PARLIAMENT", "ENACTED"} for b in s.bills):
            raise ValueError(tr("An active or enacted version of this measure already exists."))
        definition = BILL_CATALOG[definition_id]
        cost = definition.political_cost * (1.15 if route == "decree" else 1.0)
        if s.political_capital < cost:
            raise ValueError(tr("Insufficient political capital: {cost:.1f} required.", cost=cost))

        self._bill_sequence += 1
        bill = BillState(
            bill_id=f"bill-{macro.month_tick + 1}-{self._bill_sequence}",
            definition_id=definition_id,
            title=definition.title,
            route=route,
            introduced_month=macro.month_tick,
            vote_month=macro.month_tick + (1 if route == "decree" else 3),
            status="ENACTED" if route == "decree" else "IN_PARLIAMENT",
            political_cost=cost,
            controversy=definition.controversy,
            urgent_necessity=urgent_necessity,
            court_challenge_month=(macro.month_tick + 7 if route == "decree" and not urgent_necessity else None),
        )
        s.bills.append(bill)
        s.political_capital = _clip(s.political_capital - cost, 0.0, 100.0)
        s.government_cohesion = _clip(s.government_cohesion - 1.5 * definition.controversy, 0.0, 100.0)
        if route == "decree":
            s.decrees_issued += 1
            s.laws_enacted += 1
            s.institutional_legitimacy = _clip(
                s.institutional_legitimacy - (3.0 if urgent_necessity else 7.0), 0.0, 100.0
            )
            self.enact(bill, macro, hard, macro.month_tick + 1)
            self._news(
                "The Establishment Center-Left Daily",
                tr("Government bypasses committee stage with {title}", title=definition.title),
                tr("The decree takes effect immediately; constitutional scrutiny will follow.") if not urgent_necessity else tr("Ministers cite documented extraordinary and urgent necessity."),
                "WARNING" if not urgent_necessity else "NEUTRAL",
            )
        else:
            self._news(
                "The Establishment Center-Left Daily",
                tr("Government tables {title}", title=definition.title),
                tr("Congress will vote in month {vote_month}; negotiations are now open.", vote_month=bill.vote_month),
            )
        self._log(tr("Introduced {title} via {route}; spent {cost:.1f} political capital.", title=definition.title, route=route, cost=cost))
        return bill

    def whip_bill(self, bill_id: str) -> BillState:
        s = self.state
        bill = self._get_bill(bill_id)
        if s.campaign_status != "ACTIVE" or bill.status != "IN_PARLIAMENT":
            raise ValueError(tr("Only bills awaiting a vote can be whipped."))
        if bill.whip_used:
            raise ValueError(tr("The parliamentary whip has already been used on this bill."))
        if s.political_capital < 8.0:
            raise ValueError(tr("Whipping the vote requires 8 political capital."))
        s.political_capital -= 8.0
        s.government_cohesion = _clip(s.government_cohesion - 3.0 * bill.controversy, 0.0, 100.0)
        bill.whip_used = True
        self._log(tr("Whipped the vote on {title}; faction goodwill was spent.", title=bill.title))
        return bill

    def negotiate_pact(self, bill_id: str, bloc_id: str) -> None:
        s = self.state
        bill = self._get_bill(bill_id)
        party = s.blocs.get(bloc_id)
        if not party or not party.territory:
            raise ValueError(tr("Choose a regional party."))
        if s.campaign_status != "ACTIVE" or bill.status != "IN_PARLIAMENT":
            raise ValueError(tr("Negotiations are closed."))
        if bloc_id in bill.territorial_pacts:
            raise ValueError(tr("This party already has an agreement on this bill."))
        actor = s.stakeholders[party.negotiator]
        if actor.trust_score < 15:
            raise ValueError(tr("Rebuild trust with {name} to 15 before negotiating.", name=actor.name))
        if s.political_capital < 4:
            raise ValueError(tr("Negotiations require 4 political capital."))
        s.political_capital -= 4
        # The confidence partner opposes bilateral exceptions to national policy.
        partner = s.blocs["national"]
        partner.support = max(0, partner.support - 2)
        bill.territorial_pacts.append(bloc_id)
        actor.last_contacted_month = s.month_tick
        actor.memory.append(MemoryEntry(s.month_tick, "PROMISE", f"{bill.title} — {party.demand}.",
                                        due_month=bill.vote_month))
        self._log(tr("{short_name} secured a consultation on {title}. Follow up by month {vote_month}.", short_name=party.short_name, title=bill.title, vote_month=bill.vote_month))
        self._news("The Parliamentary Wire", tr("{name} reaches a deal on {title}", name=actor.name, title=bill.title),
                   tr("{short_name} won a concession for {territory}. {demand}.", short_name=party.short_name, territory=party.territory, demand=party.demand))

    def preview_vote(self, bill: BillState) -> VoteBreakdown:
        definition = BILL_CATALOG.get(bill.definition_id)
        alignments = definition.alignment if definition else bill.custom_alignment
        result = VoteBreakdown()
        for key, party in self.state.blocs.items():
            score = party.support + alignments.get(key, 0) + party.lobbying_bonus
            score += min(6, len(bill.amendments) * (2 if party.government else 1))
            if party.government and bill.whip_used:
                score += 12
            if key in bill.territorial_pacts:
                score += 12
            count_party(result, party, score)
        return result

    def preview_budget_vote(self, proposal: BudgetProposal, macro: MacroState) -> VoteBreakdown:
        result = VoteBreakdown()
        spending, base = proposal.spending_real_bn, macro.base

        def extra(key: str, usual: float) -> float:
            """Money added since the start, next to the size of the country."""
            return (spending.get(key, usual) - usual) / base.money

        transfer = extra("spend_regional_transfers_bn", base.regional_bn)
        works = extra("spend_infrastructure_bn", base.infrastructure_bn)
        care = extra("spend_healthcare_bn", base.health_bn)
        schools = extra("spend_basic_ed_bn", base.basic_ed_bn)
        tax = proposal.tax_parameters.get("corporate_tax_rate", base.corporate_tax) - base.corporate_tax
        offsets = {
            "government_core": 0, "common": 9 * (care + schools) + 35 * tax,
            "south": 12 * care, "levant": 10 * works, "navarre": 8 * transfer,
            "neighbours": 15 * (schools + care),
            "basque_left": 4 + 12 * care, "horizon": 3 + 15 * transfer + 8 * schools,
            "galicia": 2 + 20 * works, "basque": 1 + 18 * transfer,
            "catalan": 16 * transfer - 30 * tax, "islands": 3 + 12 * works + 10 * transfer,
            "social": 10 * (care + schools), "national": 3 - 10 * transfer - 50 * tax,
        }
        for key, party in self.state.blocs.items():
            count_party(result, party, party.support + party.lobbying_bonus + offsets[key])
        return result

    def cast(self, preview: VoteBreakdown, signed=(), rng=None) -> VoteBreakdown:
        """The vote itself. Parties waver until the day, except those that signed a pact."""
        rng = self.vote_rng if rng is None else rng
        result = VoteBreakdown()
        for key, party in self.state.blocs.items():
            swing = rng.normal(0.0, VOTE_SWING * (0.3 if party.government or key in signed else 1.0))
            count_party(result, party, preview.bloc_support[key] + swing)
        return result

    def odds(self, preview: VoteBreakdown, signed=()) -> Dict[str, float]:
        """What the whips can honestly say today: the chance of passing and the likely range of yes votes."""
        rng = np.random.default_rng(1)
        votes = [self.cast(preview, signed, rng) for _ in range(100)]
        ayes = sorted(v.ayes for v in votes)
        return {"chance": sum(v.passes for v in votes) / 100, "ayes_low": ayes[10], "ayes_high": ayes[89]}

    def _process_annual_budget_vote(self, macro: MacroState) -> None:
        """Evaluates annual PGE vote in December."""
        calendar_month = ((self.state.month_tick - 1) % 12) + 1
        budget = macro.budget
        if calendar_month == 12 and budget.enabled and budget.auto_approve and budget.phase != "TROIKA":
            proposal = budget.proposal
            if proposal is not None and proposal.status in {"DRAFT", "SUBMITTED"}:
                vote_res = self.cast(self.preview_budget_vote(proposal, macro))
                passes = vote_res.passes or self.assume_budget_passes
                if not passes and self.state.force_budget:
                    self._force_budget(proposal, macro)
                    return
                proposal.status = "APPROVED" if passes else "REJECTED"
                proposal.vote_month = self.state.month_tick
                budget.last_outcome = (
                    tr("Year {proposed_year} budget approved by Congress ({ayes}–{nays})", proposed_year=proposal.proposed_year, ayes=vote_res.ayes, nays=vote_res.nays) if passes
                    else tr("Year {proposed_year} budget rejected by Congress ({ayes}–{nays})", proposed_year=proposal.proposed_year, ayes=vote_res.ayes, nays=vote_res.nays))
                self._log(budget.last_outcome)
                if passes:
                    self._news(
                        "The Parliamentary Wire",
                        tr("Congress approves Year {proposed_year} State Budget ({ayes} Ayes)", proposed_year=proposal.proposed_year, ayes=vote_res.ayes),
                        tr("The minority government secures enough support for the budget.", ),
                        "POSITIVE",
                    )
                else:
                    self._news(
                        "The Parliamentary Wire",
                        tr("Year {proposed_year} Budget defeated in Congress ({ayes} yes, {nays} no)", proposed_year=proposal.proposed_year, ayes=vote_res.ayes, nays=vote_res.nays),
                        tr("Failure to pass the budget will trigger Constitutional Prorogation in January.", ),
                        "WARNING",
                    )

    def _process_due_legislation(self, macro: MacroState, hard: HardLayerEngine) -> None:
        for bill in self.state.bills:
            if bill.status == "REFERENDUM" and bill.vote_month <= self.state.month_tick:
                self._hold_referendum(bill, macro, hard)
            if bill.status == "IN_PARLIAMENT" and bill.vote_month <= self.state.month_tick:
                result = self.cast(self.preview_vote(bill), bill.territorial_pacts)
                bill.result = result
                if result.passes:
                    bill.status = "ENACTED"
                    self.state.laws_enacted += 1
                    self.enact(bill, macro, hard, macro.month_tick)
                    self._shift_parties(bill)
                    self.state.government_cohesion = _clip(
                        self.state.government_cohesion - 2.0 * bill.controversy, 0.0, 100.0
                    )
                    self._news(
                        "The Parliamentary Wire",
                        tr("{title} passes Congress, {ayes}–{nays}", title=bill.title, ayes=result.ayes, nays=result.nays),
                        tr("With {abstentions} abstentions, the bill becomes law.", abstentions=result.abstentions),
                        "POSITIVE",
                    )
                    self._log(tr("{title} approved {ayes}–{nays}.", title=bill.title, ayes=result.ayes, nays=result.nays))
                else:
                    bill.status = "REJECTED"
                    self.state.laws_rejected += 1
                    self.state.political_capital = _clip(self.state.political_capital - 5.0, 0.0, 100.0)
                    self.state.government_cohesion = _clip(self.state.government_cohesion - 4.0, 0.0, 100.0)
                    self._news(
                        "The Parliamentary Wire",
                        tr("Government defeated on {title}", title=bill.title),
                        tr("The vote split {ayes} for and {nays} against, with {abstentions} abstentions.", ayes=result.ayes, nays=result.nays, abstentions=result.abstentions),
                        "WARNING",
                    )
                    self._log(tr("{title} rejected {ayes}–{nays}.", title=bill.title, ayes=result.ayes, nays=result.nays))
            if bill.needs_ratification and bill.status == "ENACTED" and bill.vote_month <= self.state.month_tick:
                bill.needs_ratification = False
                self._ratify_decree(bill, macro, hard)
            if bill.needs_censure_vote and bill.status == "ENACTED" and bill.vote_month <= self.state.month_tick:
                self._answer_for(bill, macro, hard)
            if (
                bill.route == "decree"
                and bill.status == "ENACTED"
                and bill.court_challenge_month is not None
                and bill.court_challenge_month <= self.state.month_tick
            ):
                if self.vote_rng.random() > COURT_ANNULS:
                    bill.court_challenge_month, bill.court_upheld = None, True
                    self._news("The Establishment Center-Left Daily", tr("Constitutional Court upholds {title}", title=bill.title),
                               tr("A divided Court accepts that the matter could not wait."), "POSITIVE")
                    self._log(tr("{title} upheld by the Constitutional Court.", title=bill.title))
                    continue
                bill.status = "ANNULLED"
                self.withdraw(bill, macro, hard)
                self.state.laws_enacted = max(0, self.state.laws_enacted - 1)
                self.state.institutional_legitimacy = _clip(self.state.institutional_legitimacy - 10.0, 0.0, 100.0)
                macro.expectations.institutional_credibility = _clip(
                    macro.expectations.institutional_credibility - 0.08, 0.10, 0.98
                )
                self._news(
                    "The Establishment Center-Left Daily",
                    tr("Constitutional Court annuls {title}", title=bill.title),
                    tr("The Court finds no extraordinary and urgent necessity; all bridge schedules are withdrawn."),
                    "WARNING",
                )
                self._log(tr("{title} annulled by the Constitutional Court.", title=bill.title))

    # -------------------------------------------------- without a vote (France)

    def censure_preview(self, alignment: Dict[str, float], controversy: float) -> Dict[str, float]:
        """How willing each party outside the government is to let it live, from 0 to 100."""
        return {key: party.support + party.lobbying_bonus + 0.6 * alignment.get(key, 0.0) - 10.0 * controversy
                for key, party in self.state.blocs.items() if not party.government and key not in self._opposition}

    def censure_votes(self, patience: Dict[str, float], rng) -> int:
        votes = sum(self.state.blocs[key].seats for key in self._opposition)
        for key, value in patience.items():
            if value + rng.normal(0.0, VOTE_SWING) < 40.0:
                votes += self.state.blocs[key].seats
        return votes

    def censure_odds(self, alignment: Dict[str, float], controversy: float) -> Dict[str, float]:
        """The chance of falling if the government adopts this without a vote."""
        rng = np.random.default_rng(2)
        patience = self.censure_preview(alignment, controversy)
        votes = sorted(self.censure_votes(patience, rng) for _ in range(200))
        return {"chance": sum(v >= country().majority for v in votes) / 200, "votes_low": votes[20], "votes_high": votes[179],
                "needed": country().majority}

    def _censure(self, title: str, alignment: Dict[str, float], controversy: float) -> Tuple[bool, int]:
        """Hold the motion. Returns whether the government survives, and the votes against it."""
        votes = self.censure_votes(self.censure_preview(alignment, controversy), self.vote_rng)
        s = self.state
        if votes >= country().majority:
            if s.presidency:
                self.government_falls()
            else:
                s.campaign_status = "OUSTED_BY_CENSURE"
            self._news("The Parliamentary Wire", tr("The government falls over {title}", title=title),
                       tr("{votes} deputies voted for the motion of censure. {needed} were enough.", votes=votes, needed=country().majority), "WARNING")
            self._log(tr("The motion of censure on {title} passed with {votes} votes.", title=title, votes=votes))
            return False, votes
        self._news("The Parliamentary Wire", tr("The motion of censure fails, {title} is adopted", title=title),
                   tr("{votes} deputies voted to bring the government down. It needed {needed}.", votes=votes, needed=country().majority))
        self._log(tr("The motion of censure on {title} failed with {votes} votes.", title=title, votes=votes))
        return True, votes

    def _force_budget(self, proposal: BudgetProposal, macro: MacroState) -> None:
        s = self.state
        s.force_budget = False
        s.political_capital = _clip(s.political_capital - 12.0, 0.0, 100.0)
        s.institutional_legitimacy = _clip(s.institutional_legitimacy - 5.0, 0.0, 100.0)
        for cohort in macro.cohorts.values():
            cohort.approval_rating = _clip(cohort.approval_rating - 1.5, 10.0, 88.0)
        lines = self.preview_budget_vote(proposal, macro).bloc_support
        lean = {key: (lines[key] - party.support) for key, party in s.blocs.items()}
        name = tr("the Year {proposed_year} budget", proposed_year=proposal.proposed_year)
        survives, votes = self._censure(name, lean, 0.4)
        proposal.status, proposal.vote_month = ("APPROVED" if survives else "REJECTED"), s.month_tick
        macro.budget.last_outcome = (
            tr("Year {proposed_year} budget adopted without a vote; the censure motion won {votes} votes", proposed_year=proposal.proposed_year, votes=votes) if survives
            else tr("Year {proposed_year} budget fell with the government; the censure motion won {votes} votes", proposed_year=proposal.proposed_year, votes=votes))

    def _answer_for(self, bill: BillState, macro: MacroState, hard: HardLayerEngine) -> None:
        """The month after a law is adopted without a vote, the opposition moves its censure."""
        bill.needs_censure_vote = False
        if self.assume_budget_passes:  # A forecast looks at the measure, not at the fall of the government
            return
        survives, bill.censure_votes = self._censure(bill.title, bill.custom_alignment, bill.controversy)
        if survives:
            bill.survived_censure = True
            for party in self.state.blocs.values():
                if not party.government:
                    party.support = _clip(party.support - 2.5, 0.0, 100.0)
            return
        bill.status = "REJECTED"
        self.withdraw(bill, macro, hard)
        self.state.laws_enacted = max(0, self.state.laws_enacted - 1)

    def _ratify_decree(self, bill: BillState, macro: MacroState, hard: HardLayerEngine) -> None:
        """Congress has one month to confirm a decree-law or it falls."""
        result = self.cast(self.preview_vote(bill), bill.territorial_pacts)
        bill.result = result
        s = self.state
        if result.passes:
            self._shift_parties(bill)
            self._news("The Parliamentary Wire", tr("Congress confirms the decree on {title}, {ayes}–{nays}", title=bill.title, ayes=result.ayes, nays=result.nays),
                       tr("{abstentions} deputies abstained. The measure stays in force.", abstentions=result.abstentions))
            self._log(tr("Decree ratified: {title} ({ayes}–{nays}).", title=bill.title, ayes=result.ayes, nays=result.nays))
            return
        bill.status = "REJECTED"
        self.withdraw(bill, macro, hard)
        s.laws_enacted = max(0, s.laws_enacted - 1)
        s.laws_rejected += 1
        s.political_capital = _clip(s.political_capital - 6.0, 0.0, 100.0)
        s.government_cohesion = _clip(s.government_cohesion - 5.0, 0.0, 100.0)
        s.institutional_legitimacy = _clip(s.institutional_legitimacy - 2.0, 0.0, 100.0)
        self._news("The Parliamentary Wire", tr("Congress strikes down the decree on {title}", title=bill.title),
                   tr("Deputies voted {nays} against and {ayes} for. The measure ends today.", nays=result.nays, ayes=result.ayes), "WARNING")
        self._log(tr("Decree defeated: {title} ({ayes}–{nays}).", title=bill.title, ayes=result.ayes, nays=result.nays))

    def _shift_parties(self, bill: BillState) -> None:
        """Parties remember what became law."""
        for key, points in bill.custom_alignment.items():
            party = self.state.blocs.get(key)
            if party and not party.government:
                party.support = _clip(party.support + 0.12 * points, 0.0, 100.0)

    def amend_bill(self, bill_id: str, amendment_text: str) -> BillState:
        bill = self._get_bill(bill_id)
        if self.state.campaign_status != "ACTIVE" or bill.status != "IN_PARLIAMENT":
            raise ValueError(tr("Only bills awaiting a vote can be amended in committee."))
        bill.amendments.append(amendment_text)
        self.state.political_capital = _clip(self.state.political_capital - 2.0, 0.0, 100.0)
        self._log(tr("Adopted committee amendment on {title}: '{amendment_text}...'.", title=bill.title, amendment_text=amendment_text[:40]))
        return bill

    def reshuffle_cabinet(self, portfolio: str, new_minister_faction: str) -> None:
        """Executes a Crisis de Gobierno, replacing a minister."""
        s = self.state
        ministers = [m for m in s.stakeholders.values() if m.is_minister and m.ministry_portfolio == portfolio]
        if not ministers:
            raise ValueError(tr("No minister found for portfolio {portfolio}.", portfolio=portfolio))
        old_minister = ministers[0]

        if s.political_capital < 10.0:
            raise ValueError(tr("A Cabinet Reshuffle requires 10 political capital."))

        s.political_capital -= 10.0
        old_minister.faction = new_minister_faction
        old_minister.ideological_satisfaction = 20.0
        old_minister.trust_score = 15.0
        old_minister.leak_propensity = 0.05
        s.government_cohesion = _clip(s.government_cohesion - 4.0, 0.0, 100.0)

        self._news(
            "The Establishment Center-Left Daily",
            tr("Prime Minister executes Cabinet Reshuffle in {portfolio}", portfolio=portfolio.title()),
            tr("The appointment realigns the ministry with the {new_minister_faction} wing.", new_minister_faction=new_minister_faction),
            "NEUTRAL",
        )
        self._log(tr("Reshuffled cabinet: {name} appointed to {portfolio} ({new_minister_faction}).", name=old_minister.name, portfolio=portfolio, new_minister_faction=new_minister_faction))

    def meet_stakeholder(self, stakeholder_id: str, approach: str) -> None:
        s = self.state
        actor = self._get_actor(stakeholder_id)
        costs = {"listen": 3.0, "conciliate": 6.0, "pressure": 9.0}
        if approach not in costs:
            raise ValueError(tr("Approach must be listen, conciliate or pressure."))
        cost = costs[approach]
        if s.political_capital < cost:
            raise ValueError(tr("This meeting requires {cost:.0f} political capital.", cost=cost))
        s.political_capital -= cost
        actor.last_contacted_month = s.month_tick
        if approach == "listen":
            actor.trust_score = _clip(actor.trust_score + 4.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 4.0, -100.0, 100.0)
            actor.memory.append(MemoryEntry(s.month_tick, "CONSULTATION", tr("The executive listened to stated red lines before drafting.")))
        elif approach == "conciliate":
            actor.trust_score = _clip(actor.trust_score + 8.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 10.0, -100.0, 100.0)
            actor.memory.append(MemoryEntry(
                s.month_tick,
                "PROMISE",
                tr("Consult {name} before changing policy on {red_lines}.", name=actor.name, red_lines=actor.red_lines[0].lower()),
                due_month=s.month_tick + 6,
            ))
            if actor.linked_bloc:
                bloc = s.blocs[actor.linked_bloc]
                bloc.support = _clip(bloc.support + 3.0, 0.0, 100.0)
        else:
            actor.trust_score = _clip(actor.trust_score - 8.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction - 12.0, -100.0, 100.0)
            s.government_cohesion = _clip(s.government_cohesion - 2.0, 0.0, 100.0)
            if actor.linked_bloc:
                bloc = s.blocs[actor.linked_bloc]
                bloc.support = _clip(bloc.support + 7.0, 0.0, 100.0)
            actor.memory.append(MemoryEntry(s.month_tick, "PRESSURE", tr("The executive demanded compliance despite stated objections.")))
            leak_probability = _clip(actor.leak_propensity * (1.0 - actor.ideological_satisfaction / 150.0), 0.0, 0.75)
            if self.rng.uniform() < leak_probability:
                s.government_approval = _clip(s.government_approval - 2.0, 0.0, 100.0)
                s.institutional_legitimacy = _clip(s.institutional_legitimacy - 1.0, 0.0, 100.0)
                self._news(
                    "The Conservative & Business Daily",
                    tr("Leaked account describes pressure on {name}", name=actor.name),
                    tr("A private negotiating account reaches the press within hours of the meeting."),
                    "WARNING",
                )
        # Long meeting histories must never erase outstanding obligations.
        actor.memory[:] = [entry for entry in actor.memory[:-30]
                           if entry.kind == "PROMISE" and not entry.resolved] + actor.memory[-30:]
        self._log(tr("Met {name} using a {approach} approach; cost {cost:.0f} capital.", name=actor.name, approach=approach, cost=cost))

    def honor_promise(self, stakeholder_id: str) -> None:
        actor = self._get_actor(stakeholder_id)
        promise = min(
            (m for m in actor.memory if m.kind == "PROMISE" and not m.resolved and not m.verifiable_key),
            key=lambda m: m.due_month if m.due_month is not None else float("inf"),
            default=None,
        )
        if promise is None:
            raise ValueError(tr("No open promise exists for this stakeholder."))
        if self.state.political_capital < 3.0:
            raise ValueError(tr("Honouring the commitment requires 3 political capital."))
        self.state.political_capital -= 3.0
        promise.resolved = True
        actor.memory.append(MemoryEntry(self.state.month_tick, "PROMISE_KEPT", tr("The executive honoured its earlier private assurance.")))
        if actor.linked_bloc and not self.state.blocs[actor.linked_bloc].government:
            party = self.state.blocs[actor.linked_bloc]
            party.support = _clip(party.support + 3, 0, 100)
        actor.trust_score = _clip(actor.trust_score + 10.0, -100.0, 100.0)
        actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 4.0, -100.0, 100.0)
        self._log(tr("Honoured a promise to {name}; trust increased.", name=actor.name))

    def respond_correspondence(self, correspondence_id: str, response: str) -> None:
        item = next((c for c in self.state.correspondence if c.correspondence_id == correspondence_id), None)
        if item is None:
            raise ValueError(tr("Correspondence not found."))
        if item.status != "UNREAD":
            raise ValueError(tr("This correspondence has already been handled."))
        actor = self._get_actor(item.sender_id)
        if response == "delegate":
            if self.state.political_capital < 1.0:
                raise ValueError(tr("A delegated reply requires 1 political capital."))
            self.state.political_capital -= 1.0
            actor.trust_score = _clip(actor.trust_score + 2.0, -100.0, 100.0)
            item.status = "REPLIED"
        elif response == "meeting":
            self.meet_stakeholder(item.sender_id, "listen")
            item.status = "MEETING_HELD"
        elif response == "dismiss":
            actor.trust_score = _clip(actor.trust_score - 3.0, -100.0, 100.0)
            item.status = "DISMISSED"
        else:
            raise ValueError(tr("Response must be delegate, meeting or dismiss."))

    def _update_stakeholders(self, macro: MacroState) -> None:
        s = self.state
        f, base = macro.fiscal, macro.base
        youth = macro.cohorts[CohortId.YOUTH_PRECARIAT]
        prime = macro.cohorts[CohortId.PRIME_WORKING]
        retirees = macro.cohorts[CohortId.RETIREES]
        real_income = fmean([youth.per_capita_real_disposable_index, prime.per_capita_real_disposable_index])
        social_target = _clip(
            1.3 * (real_income - 100.0)
            - 100.0 * (macro.unemployment_rate - base.unemployment)
            - 70.0 * (macro.headline_cpi_annual - 0.020)
            + 12.0 * _log_ratio(f.spend_healthcare_bn, f.baseline_spend_healthcare_bn),
            -75.0,
            75.0,
        )
        fiscal_target = _clip(
            120.0 * (base.usual_deficit - macro.annualized_deficit_to_gdp)
            - 0.055 * (f.sovereign_spread_bps - base.spread_bps),
            -75.0,
            75.0,
        )
        business_target = _clip(
            90.0 * (macro.real_gdp_growth_annual - 0.015)
            - 90.0 * (f.corporate_tax_rate - base.corporate_tax)
            - 0.025 * (f.sovereign_spread_bps - base.spread_bps),
            -75.0,
            75.0,
        )
        for actor in s.stakeholders.values():
            sid = actor.stakeholder_id
            target = 0.45 * (s.government_approval - 50.0)
            if sid in {"economy_minister", "technocrat_baron", "brussels", "bank_chair", "core_envoy"}:
                target = fiscal_target
            elif sid in {"industrial_unions", "service_unions", "labour_minister", "oldguard_baron", "welfare_minister"}:
                target = social_target
            elif sid == "pensioners":
                target = _clip(1.8 * (retirees.per_capita_real_disposable_index - 100.0) + social_target * 0.45, -75.0, 75.0)
            elif sid == "housing_movement":
                target = _clip(-2.0 * (macro.market_rent_index - 100.0) + 1.2 * (youth.per_capita_real_disposable_index - 100.0), -75.0, 75.0)
            elif sid in {"horizon_whip", "basque_left_whip"}:
                target = _clip(social_target + 15 * (f.spend_healthcare_bn - base.health_bn) / base.money, -75, 75)
            elif sid in {"galicia_whip", "islands_whip"}:
                target = _clip((20 * (f.spend_infrastructure_bn - base.infrastructure_bn)
                                + 12 * (f.spend_regional_transfers_bn - base.regional_bn)) / base.money, -75, 75)
            elif sid in {"regional_baron", "catalan_whip"}:
                target = _clip(45.0 * _log_ratio(f.spend_regional_transfers_bn, base.regional_bn) + 80.0 * (f.regional_execution_multiplier - 0.95), -75.0, 75.0)
            elif sid in {"employers", "infra_ceo", "retail_ceo", "tech_ceo"}:
                target = business_target
            elif sid == "central_banker":
                target = _clip(-100.0 * (macro.headline_cpi_annual - 0.020), -75.0, 75.0)
            elif sid in {"court_president", "interior_minister"}:
                target = _clip(1.5 * (s.institutional_legitimacy - 80.0) - 2.0 * s.decrees_issued, -75.0, 75.0)
            elif sid == "opposition_leader":
                target = _clip(45.0 - s.government_approval, -75.0, 75.0)
            actor.ideological_satisfaction = _clip(
                0.84 * actor.ideological_satisfaction + 0.16 * target, -100.0, 100.0
            )
            if s.month_tick - actor.last_contacted_month > 6:
                actor.trust_score = _clip(0.995 * actor.trust_score + 0.005 * 10.0, -100.0, 100.0)

    def _update_parliament(self, macro: MacroState) -> None:
        s = self.state
        government_satisfaction = fmean(
            a.ideological_satisfaction for a in s.stakeholders.values() if a.linked_bloc and s.blocs[a.linked_bloc].government
        )
        cohort_approval = fmean(c.approval_rating for c in macro.cohorts.values())
        targets = {
            "government_core": 69 + .25 * (s.government_approval - 50) + .3 * (s.government_cohesion - 60),
            "common": 29 + .20 * s.stakeholders["industrial_unions"].ideological_satisfaction,
            "neighbours": 21 + .25 * s.stakeholders["housing_movement"].ideological_satisfaction,
            "social": 32 + .15 * (s.government_approval - 50),
            "national": 55 + .22 * (s.government_cohesion - 70)
                        + .18 * (s.stakeholders["national_whip"].trust_score - 20)
                        + .22 * s.stakeholders["national_whip"].ideological_satisfaction,
        }
        regional_base = {"horizon": 33, "catalan": 41, "basque": 47, "basque_left": 28,
                         "galicia": 38, "islands": 51, "south": 33, "levant": 37, "navarre": 60}
        for bloc_id, bloc in s.blocs.items():
            if bloc.territory:
                delegate = s.stakeholders[bloc.negotiator]
                targets[bloc_id] = (regional_base[bloc_id] + .28 * delegate.ideological_satisfaction
                                    + .24 * (delegate.trust_score - 20))
            bloc.support = _clip(0.90 * bloc.support + 0.10 * (targets[bloc_id] + self.pm_points(bloc_id)), 0.0, 100.0)
            bloc.lobbying_bonus *= 0.72
        cohesion_target = _clip(
            45.0 + self.pm_cohesion() + 0.20 * government_satisfaction + 0.20 * s.political_capital + 0.15 * s.institutional_legitimacy,
            0.0,
            100.0,
        )
        s.government_cohesion = _clip(0.90 * s.government_cohesion + 0.10 * cohesion_target, 0.0, 100.0)
        approval_target = 0.85 * cohort_approval + 0.15 * (0.60 * s.institutional_legitimacy)
        s.government_approval = _clip(0.88 * s.government_approval + 0.12 * approval_target, 0.0, 100.0)
        s.institutional_legitimacy = _clip(s.institutional_legitimacy + 0.08, 0.0, 100.0)

    def _update_promises(self, macro: MacroState) -> None:
        for actor in self.state.stakeholders.values():
            for memory in actor.memory:
                if memory.kind == "PROMISE" and not memory.resolved and memory.due_month is not None and memory.due_month < self.state.month_tick:
                    memory.resolved = True
                    # Check verifiable condition if present
                    if memory.verifiable_key and memory.target_threshold is not None:
                        val = getattr(macro.fiscal, memory.verifiable_key, None)
                        if val is not None and val >= memory.target_threshold:
                            actor.memory.append(MemoryEntry(self.state.month_tick, "PROMISE_KEPT", tr("The executive kept its commitment on {verifiable_key}.", verifiable_key=memory.verifiable_key)))
                            actor.trust_score = _clip(actor.trust_score + 12.0, -100.0, 100.0)
                            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 8.0, -100.0, 100.0)
                            self._log(tr("Kept commitment on {verifiable_key} to {name}; trust surged.", verifiable_key=memory.verifiable_key, name=actor.name))
                            continue

                    if actor.linked_bloc and not self.state.blocs[actor.linked_bloc].government:
                        party = self.state.blocs[actor.linked_bloc]
                        party.support = _clip(party.support - 9, 0, 100)
                    memory.is_broken = True
                    actor.memory.append(MemoryEntry(self.state.month_tick, "PROMISE_BROKEN", tr("A private assurance expired without executive follow-through.")))
                    actor.trust_score = _clip(actor.trust_score - 10.0, -100.0, 100.0)
                    actor.ideological_satisfaction = _clip(actor.ideological_satisfaction - 6.0, -100.0, 100.0)
                    self._log(tr("An expired promise damaged trust with {name}.", name=actor.name))

    def _generate_correspondence(self, macro: MacroState) -> None:
        pulse = BatchProxyEngines.run_world_pulse(macro, self.state)
        for item in pulse.inbox_items:
            self.state.correspondence.append(Correspondence(
                correspondence_id=f"corr-{self.state.month_tick}-{item.stakeholder_id}",
                month=self.state.month_tick,
                sender_id=item.stakeholder_id,
                kind=item.kind,
                subject=item.subject,
                body=item.body,
            ))
        unread = [c for c in self.state.correspondence if c.status == "UNREAD"]
        if len(unread) > 18:
            for itm in unread[:-18]:
                itm.status = "ARCHIVED"
        del self.state.correspondence[:-80]

    def _generate_press(self, macro: MacroState, previous: MacroState) -> None:
        polity = BatchProxyEngines.run_routine_polity(macro, previous, self.state)
        for story in polity.news_stories:
            self._news(story.outlet, story.headline, story.body, story.sentiment)

    def _update_briefing(self, macro: MacroState) -> None:
        s = self.state
        alerts: List[str] = self.presidency_alerts()
        partner = s.blocs["national"]
        if not macro.month_tick and not s.presidency:
            core = s.blocs["government_core"].seats
            total = core + partner.seats
            advice = (tr("You still need regional votes or abstentions.") if total < country().majority
                      else tr("{name} wants a say on taxes in return.", name=s.stakeholders['national_whip'].name))
            alerts.append(tr("{name} governs alone with {core} seats. {name2} backed your investiture. Together you have {total} votes. {advice}", name=s.blocs['government_core'].name, core=core, name2=partner.name, total=total, advice=advice))
            alerts.append(tr("{name} leads the {seats}-seat {name2}. He will negotiate on wages and housing if the unions have a seat at the table.", name=s.stakeholders['opposition_leader'].name, seats=s.blocs['social'].seats, name2=s.blocs['social'].name))
        elif partner.support < 45:
            alerts.append(tr("{name} has put {short_name}’s {seats} votes in doubt. Check the budget forecast before offering another regional deal.", name=s.stakeholders['national_whip'].name, short_name=partner.short_name, seats=partner.seats))
        if macro.fiscal.sovereign_spread_bps > 200.0:
            alerts.append(tr("MARKET RISK — sovereign spread at {sovereign_spread_bps:.0f} bp.", sovereign_spread_bps=macro.fiscal.sovereign_spread_bps))
        if macro.headline_cpi_annual > 0.04:
            alerts.append(tr("COST OF LIVING — headline inflation reached {headline_cpi_annual:.1f}%.", headline_cpi_annual=100.0 * macro.headline_cpi_annual))
        if macro.unemployment_rate > macro.base.unemployment + 0.025:
            alerts.append(tr("LABOUR — unemployment is {unemployment_rate:.1f}%; union patience is finite.", unemployment_rate=100.0 * macro.unemployment_rate))
        if macro.fiscal.pension_reserve_fund_bn < 5.0:
            alerts.append(tr("PENSIONS — La Hucha is close to depletion; general-budget transfers will follow."))
        due = [b for b in s.bills if b.status == "IN_PARLIAMENT"]
        for bill in due[:2]:
            preview = self.preview_vote(bill)
            alerts.append(tr("CONGRESS — {title}: vote M{vote_month}, about {ayes} yes and {nays} no if it were today.", title=bill.title, vote_month=bill.vote_month, ayes=preview.ayes, nays=preview.nays))
        if s.censure_risk > 0.40:
            alerts.append(tr("POLITICAL CRISIS — Constructive Censure Risk elevated ({censure_risk:.0f}%).", censure_risk=100.0 * s.censure_risk))
        if s.political_capital < 20.0:
            alerts.append(tr("CHIEF OF STAFF — political capital is low; defer new fights and rebuild consent."))
        if s.election is None:
            alerts.append(tr("TERM — {value} months remain before the general election.", value=max(0, s.election_month - macro.month_tick)))
        alerts.append(
            tr("FLASH — growth {real_gdp_growth_annual:.1f}%, CPI {headline_cpi_annual:.1f}%, cohesion {government_cohesion:.0f}, capital {political_capital:.0f}.", real_gdp_growth_annual=100.0 * macro.real_gdp_growth_annual, headline_cpi_annual=100.0 * macro.headline_cpi_annual, government_cohesion=s.government_cohesion, political_capital=s.political_capital)
        )
        s.briefing = alerts[:7]

    def _check_constructive_censure(self) -> None:
        s = self.state
        alienated_barons = 0
        for bid in ["technocrat_baron", "oldguard_baron", "labour_minister"]:
            if s.stakeholders[bid].ideological_satisfaction < -30.0:
                alienated_barons += 1

        if alienated_barons >= 2 and s.government_approval < 32.0:
            s.censure_risk = min(1.0, s.censure_risk + 0.25)
            # A constructive motion requires an alternative majority, not just low polls.
            alternative = sum(b.seats for b in s.blocs.values()
                              if not b.government and (b.support < 35 or not (b.territory or b.confidence_partner)))
            if s.censure_risk >= 1.0 and alternative >= country().majority and not (s.presidency and not s.presidency.prime_minister):
                if s.presidency:
                    self.government_falls()
                else:
                    s.campaign_status = "OUSTED_BY_CENSURE"
                self._news(
                    "The Parliamentary Wire",
                    tr("Government falls in Constructive Vote of No Confidence"),
                    tr("A cross-party motion in Congress unseats the Prime Minister after the investiture agreement collapses."),
                    "WARNING",
                )
                self._log(tr("The government fell in a Constructive Vote of No Confidence (Moción de Censura)."))
        else:
            s.censure_risk = max(0.0, s.censure_risk - 0.15)

    def _resolve_election(self, macro: MacroState) -> None:
        s = self.state
        shares, seats = general_election(s, macro.headline_voting_intention_gov,
                                         macro.cohorts[CohortId.YOUTH_PRECARIAT].approval_rating)
        coalition_seats = sum(seats[key] for key, party in s.blocs.items() if party.government)
        partners = sum(seats[key] for key, party in s.blocs.items()
                       if (party.confidence_partner and party.support >= 45)
                       or (party.territory and party.support >= 50 and s.stakeholders[party.negotiator].trust_score >= 10))
        if coalition_seats >= country().majority:
            outcome = "RE_ELECTED"
        elif coalition_seats + partners >= country().majority:
            outcome = "COALITION_REQUIRED"
        else:
            outcome = "DEFEATED"
        from .state import ElectionResult
        s.election = ElectionResult(macro.month_tick, shares, seats, coalition_seats, outcome, partners)
        s.campaign_status = "TERM_COMPLETE"
        s.legacy = self._compute_legacy(macro)
        self._news(
            "The Parliamentary Wire",
            tr({"RE_ELECTED": "Election night: Re Elected", "COALITION_REQUIRED": "Election night: Coalition Required",
             "DEFEATED": "Election night: Defeated"}[outcome]),
            tr("{name} won {coalition_seats} of {seats} seats. Potential partners hold {partners}.", name=s.blocs['government_core'].name, coalition_seats=coalition_seats, seats=country().seats, partners=partners),
            "POSITIVE" if outcome == "RE_ELECTED" else "WARNING",
        )
        self._log(tr("The 48-month term ended: {outcome}; legacy assessment published.", outcome=outcome))

    def _compute_legacy(self, macro: MacroState) -> Dict[str, float]:
        s, base = self.state, macro.base
        prosperity = _clip(
            55.0 + 500.0 * (macro.real_gdp_growth_annual - 0.015)
            - 220.0 * (macro.unemployment_rate - base.unemployment)
            - 100.0 * max(0.0, macro.net_wealth_gini - 0.585),
            0.0,
            100.0,
        )
        stability = _clip(
            90.0 - 500.0 * abs(macro.headline_cpi_annual - 0.020)
            - 0.05 * max(0.0, macro.fiscal.sovereign_spread_bps - base.spread_bps)
            - 150.0 * max(0.0, macro.annualized_deficit_to_gdp - (base.usual_deficit - 0.005)),
            0.0,
            100.0,
        )
        institutions = _clip(
            0.45 * s.institutional_legitimacy + 45.0 * macro.expectations.institutional_credibility
            - 8.0 * macro.budget.years_prorogued - (15.0 if macro.fiscal.troika_memorandum_active else 0.0),
            0.0,
            100.0,
        )
        future = _clip(
            50.0 + 80.0 * (macro.active_human_capital_h - 1.0)
            + 60.0 * (macro.green_energy_share - base.green_share)
            + 0.08 * (macro.public_infra_grid_rail_bn / base.money - 780.0),
            0.0,
            100.0,
        )
        mandate = _clip(0.55 * s.government_approval + 0.45 * s.government_cohesion, 0.0, 100.0)
        overall = 0.25 * prosperity + 0.25 * stability + 0.20 * institutions + 0.20 * future + 0.10 * mandate
        return {
            "shared_prosperity": prosperity,
            "economic_stability": stability,
            "institutional_strength": institutions,
            "future_foundations": future,
            "political_mandate": mandate,
            "historical_legacy": overall,
        }

    def _get_actor(self, stakeholder_id: str):
        try:
            return self.state.stakeholders[stakeholder_id]
        except KeyError as exc:
            raise ValueError(tr("Unknown stakeholder.")) from exc

    def _get_bill(self, bill_id: str) -> BillState:
        bill = next((b for b in self.state.bills if b.bill_id == bill_id), None)
        if bill is None:
            raise ValueError(tr("Bill not found."))
        return bill
