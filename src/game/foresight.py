"""Look ahead: the same country, the same luck, with and without a decision.

A forecast copies the running game and plays several possible futures twice.
Each pair shares its oil prices, droughts and European demand, so the difference
between the two runs is the decision itself and not the weather.

Nobody knows how well a measure will work. Every future draws its own answer
from the same odds the real decision will face, so a forecast is a range and the
truth is one more draw. It falls outside the range about one time in five.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
import math
from statistics import fmean, median, stdev
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from src.dmaster.llm_client import offline
from src.hard_layer import HardLayerEngine, MacroState
from src.i18n import ByCountry, ListByCountry, number, tr

HORIZON = 24
FUTURES = 10
SPREAD = 1.4   # Standard deviations each side. Gives roughly four in five with ten futures.


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str
    read: Callable[[MacroState], float]
    good: int          # 1 when more is better, -1 when less is better
    notice: float      # Smallest difference worth mentioning
    digits: int = 1


ENGLISH_METRICS: Dict[str, Metric] = {
    "approval": Metric("Voter mood", "of 100", lambda m: fmean(c.approval_rating for c in m.cohorts.values() if c.cohort_id != 1), 1, 0.3),
    "unemployment": Metric("Unemployment", "%", lambda m: 100 * m.unemployment_rate, -1, 0.05),
    "youth": Metric("Youth unemployment", "%", lambda m: 100 * m.youth_unemployment_rate, -1, 0.15),
    "inflation": Metric("Inflation", "%", lambda m: 100 * m.headline_cpi_annual, -1, 0.05),
    "rents": Metric("Rents", "index", lambda m: m.market_rent_index, -1, 0.2),
    "deficit": Metric("Deficit", "% of GDP", lambda m: 100 * m.annualized_deficit_to_gdp, -1, 0.05),
    "spread": Metric("Bond spread", "points", lambda m: m.fiscal.sovereign_spread_bps, -1, 2.0, 0),
    "poverty": Metric("People at risk of poverty", "%", lambda m: 100 * m.income_distribution.relative_poverty_rate, -1, 0.05),
    "output": Metric("Size of the economy", "index", lambda m: m.real_gdp_per_capita_eur * m.total_population_millions / (120.0 * m.base.monthly_gdp), 1, 0.05),
}


def _french_metrics() -> Dict[str, Metric]:
    from src.french.texts import METRICS as names
    return {key: replace(metric, label=names[key][0], unit=names[key][1]) for key, metric in ENGLISH_METRICS.items()}


METRICS = ByCountry(ENGLISH_METRICS, _french_metrics)


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    who: str
    cohort: int
    income: float   # Typical spending money a month at the start, in euros


SPANISH_PEOPLE = (
    Person("marta", "Marta, 24", "waits tables in Málaga and shares a rented flat", 2, 1150),
    Person("family", "The Rubio family", "a bus driver and a care worker in Zaragoza, two children", 3, 2750),
    Person("adrian", "Adrián, 37", "a software engineer in Valencia", 4, 2650),
    Person("pilar", "Pilar, 55", "owns a hardware shop and rents out two flats in Bilbao", 5, 4200),
    Person("carmen", "Carmen, 78", "a widow in Ourense who lives on her pension", 6, 1080),
)


def _french_people():
    from src.french.texts import PEOPLE as french
    return tuple(Person(*row) for row in french)


PEOPLE = ListByCountry(SPANISH_PEOPLE, _french_people)


def read_all(macro: MacroState) -> Dict[str, float]:
    values = {key: float(metric.read(macro)) for key, metric in METRICS.items()}
    for person in PEOPLE:
        values[f"person:{person.key}"] = person.income * macro.cohorts[person.cohort].per_capita_real_disposable_index / 100
    return values


def fork_engine(engine: HardLayerEngine) -> HardLayerEngine:
    """An independent copy of the economy that leaves its long history behind."""
    return copy.deepcopy(engine, {id(engine.history): []})


def run_futures(campaign, apply: Optional[Callable[[Any, int], None]], delay: int = 0, months: int = HORIZON,
                futures: int = FUTURES, seed: int = 0) -> List[List[Dict[str, float]]]:
    """Play ``futures`` runs. ``apply`` changes the copy after ``delay`` months."""
    runs = []
    with offline():
        for number in range(futures):
            twin = campaign.fork()
            twin.hard.rng = np.random.default_rng([seed, number, 5])
            twin.politics.rng = np.random.default_rng([seed, number, 6])
            twin.politics.vote_rng = np.random.default_rng([seed, number, 7])
            path = [read_all(twin.hard.state)]
            for month in range(months):
                if apply is not None and month == delay:
                    apply(twin, number)
                twin.step_month()
                path.append(read_all(twin.hard.state))
            runs.append(path)
    return runs


def compare(without: List[List[Dict[str, float]]], with_it: List[List[Dict[str, float]]], delay: int) -> Dict[str, Any]:
    months = len(without[0])
    futures = range(len(without))

    def middle(runs, key, month):
        return median(runs[i][month][key] for i in futures)

    def difference(key, month):
        return median(with_it[i][month][key] - without[i][month][key] for i in futures)

    def doubt(key, month):
        gaps = [with_it[i][month][key] - without[i][month][key] for i in futures]
        return stdev(gaps) if len(gaps) > 1 else 0.0

    def chance_up(centre, spread):
        """Chance that the figure ends higher than without the decision."""
        if spread < 1e-9:
            return 0.5 if abs(centre) < 1e-9 else float(centre > 0)
        return round(0.5 * (1 + math.erf(centre / spread / math.sqrt(2))), 2)

    metrics = {}
    for key, metric in METRICS.items():
        diff = [round(difference(key, m), 3) for m in range(months)]
        spread = [doubt(key, m) for m in range(months)]
        low = [round(d - SPREAD * s, 3) for d, s in zip(diff, spread)]
        high = [round(d + SPREAD * s, 3) for d, s in zip(diff, spread)]
        base = [middle(without, key, m) for m in range(months)]
        metrics[key] = {
            "key": key, "label": metric.label, "unit": metric.unit, "good": metric.good, "digits": metric.digits,
            "without": [round(v, 3) for v in base],
            # Drawn from the same middle path, so the gap between the lines is the effect.
            "with": [round(b + d, 3) for b, d in zip(base, diff)],
            "diff": diff, "diff_low": low, "diff_high": high,
            "low": [round(b + d, 3) for b, d in zip(base, low)],
            "high": [round(b + d, 3) for b, d in zip(base, high)],
            "chance_up": chance_up(diff[-1], spread[-1]),
            "notable": max(max(abs(a), abs(b)) for a, b in zip(low, high)) >= 1.5 * metric.notice,
        }
    people = []
    for person in PEOPLE:
        key = f"person:{person.key}"
        end, spread = difference(key, months - 1), doubt(key, months - 1)
        people.append({
            "key": person.key, "name": person.name, "who": person.who, "cohort": person.cohort,
            "end": round(end), "end_low": round(end - SPREAD * spread), "end_high": round(end + SPREAD * spread),
            "diff": [round(difference(key, m), 1) for m in range(months)],
        })
    return {"months": months - 1, "delay": delay, "futures": len(without), "metrics": metrics, "people": people}


def scenes(draft_title: str, forecast: Dict[str, Any], risks: List[str], voices: List[dict], names: Dict[str, str]) -> List[Dict[str, str]]:
    """A short offline picture of the country two years on, written from the forecast."""
    people = sorted(forecast["people"], key=lambda p: -abs(p["end"]))
    result = []
    for person in people[:2]:
        low, high = person["end_low"], person["end_high"]
        if low > 2:
            text = tr("Two years on they probably have between €{low} and €{high} more a month because of this.", low=low, high=high)
        elif high < -2:
            text = tr("Two years on they probably have between €{value} and €{value2} less a month because of this.", value=-high, value2=-low)
        elif max(-low, high) < 5:
            text = tr("Two years on, this decision has hardly changed their month.")
        else:
            text = tr("This could leave them €{value} a month worse off or €{value2} better off. Nobody can say which.", value=max(0, -low), value2=max(0, high))
        result.append({"title": tr("At home"), "text": f"{person['name']}, {person['who']}. {text}"})
    moved = [(m["diff"][-1] * m["good"], key, m) for key, m in forecast["metrics"].items() if m["notable"] and key != "output"]
    if moved:
        best, worst = max(moved, key=_weight), min(moved, key=_weight)
        if best[0] > 0:
            result.append({"title": tr("What you hope for"), "text": f"{likely(best[2])}."})
        if worst[0] < 0:
            result.append({"title": tr("What the opposition hopes for"), "text": f"{likely(worst[2])}."})
    if risks:
        result.append({"title": tr("What the ministry cannot promise"), "text": risks[0]})
    against = next((v for v in voices if not v["supports"]), None)
    if against:
        result.append({"title": names.get(against["stakeholder_id"], ""), "text": f"“{against['quote']}”"})
    return result


def _weight(item) -> float:
    signed, key, _ = item
    return signed / METRICS[key].notice


def describe(metric: Dict[str, Any], month: int = -1) -> str:
    """'unemployment 0.4 points lower'"""
    diff = metric["diff"][month]
    size = number(abs(diff), f".{metric['digits']}f")
    if metric["key"] == "rents":
        return tr("rents {size}% higher", size=size) if diff > 0 else tr("rents {size}% lower", size=size)
    name = metric["label"].lower()
    if size in {"1.0", "1,0", "1"}:
        return tr("{name} {size} point higher", name=name, size=size) if diff > 0 else tr("{name} {size} point lower", name=name, size=size)
    return tr("{name} {size} points higher", name=name, size=size) if diff > 0 else tr("{name} {size} points lower", name=name, size=size)


def likely(metric: Dict[str, Any]) -> str:
    """'Inflation will probably be higher'"""
    up = metric["chance_up"]
    sure, name = max(up, 1 - up), metric["label"]
    if sure < 0.7:
        return tr("{name} could go either way", name=name)
    if sure >= 0.95:
        return (tr("{name} will almost certainly be higher than without it", name=name) if up >= 0.5
                else tr("{name} will almost certainly be lower than without it", name=name))
    return (tr("{name} will probably be higher than without it", name=name) if up >= 0.5
            else tr("{name} will probably be lower than without it", name=name))
