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
    # How the verifiable value is judged against ``target_threshold``:
    # "at_least" (value >= threshold) or "at_most" (value <= threshold).
    comparison: str = "at_least"
    is_broken: bool = False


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
    # Conversational turns held this month: later turns carry less weight,
    # so repeating the same pitch cannot farm trust or bloc support.
    dialogue_month: int = -1
    dialogue_turns: int = 0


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


@dataclass
class VoteBreakdown:
    ayes: int = 0
    nays: int = 0
    abstentions: int = 0
    bloc_ayes: Dict[str, int] = field(default_factory=dict)
    bloc_support: Dict[str, float] = field(default_factory=dict)

    @property
    def passes(self) -> bool:
        return self.ayes >= 176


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
    custom_payloads: Optional[List[Any]] = None
    # Bloc alignment for bills outside ``BILL_CATALOG`` (drafted bills).
    alignment: Dict[str, float] = field(default_factory=dict)
    summary: Optional[str] = None
    # Decree-laws must be validated by Congress (convalidacion) at ``vote_month``:
    # None while pending, then True/False. Ordinary bills leave it None.
    convalidated: Optional[bool] = None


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
    stakeholders: Dict[str, StakeholderState] = field(default_factory=dict)
    blocs: Dict[str, ParliamentaryBloc] = field(default_factory=dict)
    bills: List[BillState] = field(default_factory=list)
    correspondence: List[Correspondence] = field(default_factory=list)
    news: List[NewsStory] = field(default_factory=list)
    briefing: List[str] = field(default_factory=list)
    action_log: List[str] = field(default_factory=list)
    election: Optional[ElectionResult] = None
    legacy: Dict[str, float] = field(default_factory=dict)
    # Annual PGE votes in Congress (most recent last) and the whip state of
    # the proposal currently on the order paper.
    budget_votes: List[Dict[str, Any]] = field(default_factory=list)
    budget_whip_year: Optional[int] = None
