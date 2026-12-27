"""Congress rules for Mandate's fictional Spanish legislature."""

from collections import Counter
from typing import Dict

from src.i18n import ListByCountry

from .state import ParliamentaryBloc, PoliticalState, VoteBreakdown


def count_party(result: VoteBreakdown, party: ParliamentaryBloc, support: float) -> None:
    """The party decides a line first. Only the undisciplined minority votes individually."""
    support = min(100, max(0, support))
    line = "Yes" if support >= 55 else "No" if support < 45 else "Abstain"
    free = round(party.seats * (1 - party.discipline))
    bound = party.seats - free
    ayes = round(free * support / 100) + (bound if line == "Yes" else 0)
    abstentions = bound if line == "Abstain" else 0
    key = party.bloc_id
    result.bloc_line[key] = line
    result.bloc_ayes[key] = ayes
    result.bloc_abstentions[key] = abstentions
    result.bloc_support[key] = support
    result.ayes += ayes
    result.abstentions += abstentions
    result.nays += party.seats - ayes - abstentions


# District magnitudes grouped by autonomous community. The regional vote weights
# are scenario assumptions, not polling. Each party competes only on its own lists.
SPANISH_DISTRICTS = (
    ((6, 8, 6, 7, 5, 5, 11, 12), {"south": 11}),  # Andalucía
    ((3, 3, 7, 7, 8, 5), {}),  # Aragón, Asturias, Balears, Cantabria
    ((8, 7), {"islands": 14}),
    ((3, 4, 4, 3, 4, 3, 2, 5, 3), {}),  # Castilla y León
    ((4, 5, 3, 3, 6), {}),  # Castilla-La Mancha
    ((32, 6, 4, 6), {"horizon": 17, "catalan": 16}),
    ((12, 5, 16), {"levant": 10}),
    ((5, 4), {}),  # Extremadura
    ((8, 4, 4, 7), {"galicia": 15}),
    ((38,), {"neighbours": 4}),  # Madrid
    ((10,), {}),  # Murcia
    ((5,), {"basque_left": 19, "navarre": 24}),  # Navarra
    ((4, 6, 8), {"basque": 26, "basque_left": 27}),
    ((4, 1, 1), {}),  # La Rioja, Ceuta, Melilla
)


def _french_districts():
    from src.french.politics import DISTRICTS as french
    return french


DISTRICTS = ListByCountry(SPANISH_DISTRICTS, _french_districts)


def allocate_seats(weights: Dict[str, float], magnitude: int) -> Counter:
    """Apply the 3% constituency threshold and D'Hondt highest averages."""
    threshold = sum(weights.values()) * .03
    eligible = {key: value for key, value in weights.items() if value >= threshold}
    seats = Counter()
    for _ in range(magnitude):
        winner = max(eligible, key=lambda k: (eligible[k] / (seats[k] + 1), eligible[k]))
        seats[winner] += 1
    return seats


def general_election(state: PoliticalState, intention: float, youth_approval: float):
    """Approximate electorate size by district magnitude in the absence of turnout data."""
    national = {
        "government_core": max(12, min(48, intention + .12 * (state.government_approval - 50))),
        "common": max(3, 7 + .08 * (youth_approval - 50) + .05 * (state.government_cohesion - 65)),
        "social": 29 + .12 * (50 - state.government_approval),
        "national": 16 + .05 * (70 - state.government_cohesion),
    }
    chamber = sum(sum(sizes) for sizes, _ in DISTRICTS)
    seats = dict.fromkeys(state.blocs, 0)
    shares = dict.fromkeys(state.blocs, 0.0)
    for magnitudes, local in DISTRICTS:
        weights = national.copy()
        for key, base in local.items():
            delegate = state.stakeholders[state.blocs[key].negotiator or "neighbours_whip"]
            weights[key] = base * (1 + .002 * delegate.ideological_satisfaction)
        total = sum(weights.values())
        for size in magnitudes:
            won = allocate_seats(weights, size)
            for key, votes in weights.items():
                seats[key] += won[key]
                shares[key] += 100 * votes / total * size / chamber
    return shares, seats
