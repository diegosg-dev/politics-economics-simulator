"""The writer in the room. It turns measured results into scenes and headlines.

It never decides anything: every figure comes from the simulation, and what it
returns is text that the game shows and does not calculate with.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from src.hard_layer import MacroState
from src.soft_layer.state import PoliticalState

from src.i18n import country, language_note

from .llm_client import CLIENT


class Scene(BaseModel):
    title: str = Field(max_length=70)
    text: str = Field(max_length=700)


class Vision(BaseModel):
    scenes: List[Scene] = Field(min_length=2, max_length=4)


class Story(BaseModel):
    outlet: Literal["The Establishment Center-Left Daily", "The Conservative & Business Daily",
                    "The Financial & Market Daily", "The Populist Broadcast & Social Feed"]
    headline: str = Field(max_length=140)
    body: str = Field(max_length=420)


class Letter(BaseModel):
    sender: str = Field(max_length=90)
    text: str = Field(max_length=800)


class Month(BaseModel):
    press: List[Story] = Field(min_length=1, max_length=4)
    letter: Letter
    chief_of_staff: str = Field(max_length=420)


def _country(macro: MacroState, politics: PoliticalState) -> str:
    return (f"Month {macro.month_tick} of {politics.election_month}. Approval {politics.government_approval:.0f}%. "
            f"Unemployment {100 * macro.unemployment_rate:.1f}%, inflation {100 * macro.headline_cpi_annual:.1f}%.")


def imagine(draft, forecast: Dict[str, Any], macro: MacroState, politics: PoliticalState) -> Optional[List[Dict[str, str]]]:
    figures = {m["label"]: {"from": round(m["diff_low"][-1], m["digits"]), "to": round(m["diff_high"][-1], m["digits"])}
               for m in forecast["metrics"].values() if m["notable"]}
    people = [{"name": p["name"], "who": p["who"], "euros_a_month_vs_without": {"from": p["end_low"], "to": p["end_high"]}} for p in forecast["people"]]
    prompt = (
        f"DECISION\n{json.dumps({'title': draft.title, 'measures': [c.text for c in draft.changes], 'words': draft.text}, ensure_ascii=False)}"
        f"\n\nFORECAST, two years ahead, likely range of the difference against not deciding it\n{json.dumps(figures, ensure_ascii=False)}"
        f"\n\nPEOPLE\n{json.dumps(people, ensure_ascii=False)}\n\nKNOWN WORRY\n{json.dumps(draft.risks[:2], ensure_ascii=False)}"
        f"\n\nTODAY\n{_country(macro, politics)}"
    )
    result = CLIENT.generate_structured(
        prompt=prompt, response_model=_MaybeVision, fallback_fn=lambda: _MaybeVision(vision=None), timeout=35.0,
        system_instruction=(
            f"Help the {'President' if country().president else 'Prime Minister'} picture {country().name} two years from now if this decision is taken. Write three short scenes, each a "
            "concrete moment in one place with one or two people: a kitchen, a queue, a building site, a council meeting. Show who gains "
            "and who pays. One scene must be uncomfortable for the government. The figures are ranges: let the scenes differ, one near each end, and let people be unsure. Use only the figures given, and only where a person would "
            "notice them. If an effect is small, let it feel small. No slogans, no summary, no moral at the end. Write in the language of "
            "the player's own words. Answer with {\"vision\": {\"scenes\": [...]}}. " + language_note()),
    )
    return [s.model_dump() for s in result.vision.scenes] if result.vision else None


class _MaybeVision(BaseModel):
    vision: Optional[Vision]


class _MaybeMonth(BaseModel):
    month: Optional[Month]


def narrate(report: Dict[str, Any], timeline: List[Dict[str, Any]], macro: MacroState,
            politics: PoliticalState) -> Optional[Dict[str, Any]]:
    rows = [{"what": r["label"], "now": r["now"], "change_this_month": r["month_change"], "since_taking_office": r["since_start"],
             "caused_by_your_decisions": r["decisions"]} for r in report["rows"]]
    prompt = (
        f"TODAY\n{_country(macro, politics)}\n\nFIGURES\n{json.dumps(rows, ensure_ascii=False)}"
        f"\n\nWHAT HAPPENED\n{json.dumps(report['events'] + [t['text'] for t in timeline], ensure_ascii=False)}"
    )
    result = CLIENT.generate_structured(
        prompt=prompt, response_model=_MaybeMonth, fallback_fn=lambda: _MaybeMonth(month=None), timeout=35.0,
        system_instruction=(
            "Write what lands on the Prime Minister's desk at the end of this month. press: three stories from different outlets that "
            "disagree about the same events, with specific headlines. letter: from an ordinary person in a named town of the country whose life "
            "one of these events touched; plain, personal, not a policy argument. chief_of_staff: " + politics.stakeholders["chief_staff"].name + " says, in two sentences, "
            "the one thing to worry about next. Use only the figures given. Answer with {\"month\": {...}}. " + language_note()),
    )
    return result.month.model_dump() if result.month else None
