"""Serializable political state for the Soft Layer and DMaster.

The Soft Layer owns people and institutions, not macroeconomic quantities. It
reads Hard Layer snapshots and sends back only bounded institutional inputs or
validated Clamped Bridge payloads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MemoryEntry:
    month: int
    kind: str
    text: str
    due_month: Optional[int] = None
    resolved: bool = False
    verifiable_key: Optional[str] = None
    target_threshold: Optional[float] = None
    is_broken: bool = False


@dataclass
class ConversationTurn:
    month: int
    message: str
    reply: str
    leaked: bool = False


@dataclass
class StakeholderState:
    stakeholder_id: str
    name: str
    role: str
    faction: str
    trust_score: float = 20.0
    ideological_satisfaction: float = 10.0
    leverage_weight: float = 0.25
    leak_propensity: float = 0.10
    red_lines: List[str] = field(default_factory=list)
    linked_bloc: Optional[str] = None
    memory: List[MemoryEntry] = field(default_factory=list)
    last_contacted_month: int = 0
    is_minister: bool = False
    ministry_portfolio: Optional[str] = None
    conversation: List[ConversationTurn] = field(default_factory=list)


@dataclass
class ParliamentaryBloc:
    bloc_id: str
    name: str
    short_name: str
    seats: int
    government: bool
    discipline: float = 0.94
    support: float = 50.0
    lobbying_bonus: float = 0.0
    color: str = "#94a3b8"
    confidence_partner: bool = False
    territory: str = ""
    negotiator: str = ""
    demand: str = ""


@dataclass
class VoteBreakdown:
    ayes: int = 0
    nays: int = 0
    abstentions: int = 0
    bloc_line: Dict[str, str] = field(default_factory=dict)
    bloc_abstentions: Dict[str, int] = field(default_factory=dict)
    bloc_ayes: Dict[str, int] = field(default_factory=dict)
    bloc_support: Dict[str, float] = field(default_factory=dict)

    @property
    def passes(self) -> bool:
        return self.ayes > self.nays


@dataclass
class BillState:
    bill_id: str
    definition_id: str
    title: str
    route: str
    introduced_month: int
    vote_month: int
    status: str = "IN_PARLIAMENT"
    political_cost: float = 0.0
    controversy: float = 0.5
    urgent_necessity: bool = False
    court_challenge_month: Optional[int] = None
    result: Optional[VoteBreakdown] = None
    whip_used: bool = False
    amendments: List[str] = field(default_factory=list)
    territorial_pacts: List[str] = field(default_factory=list)
    custom_alignment: Dict[str, float] = field(default_factory=dict)
    custom_payloads: Optional[List[Any]] = None
    # Written by the decision desk (src/game/decisions.py)
    lever_changes: List[Any] = field(default_factory=list)     # LeverChange, in native units
    applied_levers: Dict[str, float] = field(default_factory=dict)
    strengths: Dict[str, float] = field(default_factory=dict)   # policy_id -> how well it works in practice
    court_upheld: bool = False
    hidden_payloads: List[Any] = field(default_factory=list)   # (delay in months, payload)
    mood: Dict[int, float] = field(default_factory=dict)       # Approval points by cohort
    replaces: List[str] = field(default_factory=list)          # Policy prefixes this measure ends
    replaced_schedules: List[Any] = field(default_factory=list)
    needs_ratification: bool = False
    needs_censure_vote: bool = False           # Adopted without a vote: the opposition may bring the government down
    censure_votes: Optional[int] = None        # Deputies who voted to bring it down
    survived_censure: bool = False             # News for the desk
    referendum_yes: Optional[float] = None     # Share of yes votes, in percent


@dataclass
class Correspondence:
    correspondence_id: str
    month: int
    sender_id: str
    kind: str
    subject: str
    body: str
    status: str = "UNREAD"


@dataclass
class NewsStory:
    month: int
    outlet: str
    headline: str
    body: str
    sentiment: str = "NEUTRAL"


@dataclass
class ElectionResult:
    month: int
    vote_shares: Dict[str, float]
    seats: Dict[str, int]
    government_coalition_seats: int
    outcome: str
    partner_seats: int = 0
    second_round: Dict[str, float] = field(default_factory=dict)  # Presidential elections only


@dataclass
class Presidency:
    """What the player holds when they are the President and not the Prime Minister."""

    prime_minister: str = ""                       # A stakeholder, or nobody
    usual_role: str = ""                           # What that person did before
    appointed_month: int = 0
    vacant_since: Optional[int] = 0
    governments: int = 0
    cohabitation: bool = False                     # The opposition holds the Assembly and governs
    last_assembly_election: int = 0
    assembly_election_month: Optional[int] = None  # Set while the Assembly is dissolved
    last_referendum: Optional[int] = None
    news: List[str] = field(default_factory=list)  # For the desk to announce
    enacted: set = field(default_factory=set)      # What an opposition government has already done


@dataclass
class PoliticalState:
    month_tick: int = 0
    election_month: int = 48
    campaign_status: str = "ACTIVE"
    political_capital: float = 72.0
    government_cohesion: float = 76.0
    government_approval: float = 50.0
    institutional_legitimacy: float = 88.0
    decrees_issued: int = 0
    laws_enacted: int = 0
    laws_rejected: int = 0
    censure_risk: float = 0.0
    force_budget: bool = False                 # France: adopt the December budget without a vote if it would fail
    stakeholders: Dict[str, StakeholderState] = field(default_factory=dict)
    blocs: Dict[str, ParliamentaryBloc] = field(default_factory=dict)
    bills: List[BillState] = field(default_factory=list)
    correspondence: List[Correspondence] = field(default_factory=list)
    news: List[NewsStory] = field(default_factory=list)
    briefing: List[str] = field(default_factory=list)
    action_log: List[str] = field(default_factory=list)
    election: Optional[ElectionResult] = None
    monthly_priority: Optional[str] = None
    legacy: Dict[str, float] = field(default_factory=dict)
    presidency: Optional[Presidency] = None        # Set when the player is the President
    president_impatience: int = 0                  # Months the President has wanted to dissolve the Assembly
