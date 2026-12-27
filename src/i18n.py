"""The country being played, and the language it is played in.

Spain is played in English and France in French. One server runs one game at a
time, so the active country is a single value that ``Campaign`` sets when a game
starts. English text is the key: ``tr("{ayes} votes", ayes=12)`` looks the
template up in the French table and fills it in with French number formatting.
Larger content (parties, people, crises, measures) is written for each country
in its own module and served through ``ByCountry``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
import string
from typing import Any, Callable, Dict


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    language: str
    seats: int
    president: bool = False  # The player is the head of state and names the government

    @property
    def majority(self) -> int:
        return self.seats // 2 + 1


COUNTRIES: Dict[str, Country] = {
    "es": Country("es", "Spain", "en", 350),
    "fr": Country("fr", "France", "fr", 577),
    "fr-president": Country("fr-president", "France", "fr", 577, president=True),
}

_active = COUNTRIES["es"]


def country() -> Country:
    return _active


def is_french() -> bool:
    return _active.language == "fr"


def is_president() -> bool:
    return _active.president


def set_country(code: str) -> Country:
    global _active
    if code not in COUNTRIES:
        raise ValueError("Unknown country.")
    _active = COUNTRIES[code]
    return _active


class _French(string.Formatter):
    """1,234.5 becomes 1 234,5 and 12% becomes 12 %."""

    def format_field(self, value: Any, spec: str) -> str:
        text = format(value, spec)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            text = text.replace(",", "\u202f").replace(".", ",").replace("%", "\u00a0%")
        return text


_french = _French()


@lru_cache(maxsize=1)
def french_table() -> Dict[str, str]:
    from src.french.texts import TEXTS
    return TEXTS


def tr(text: str, **values: Any) -> str:
    """The text in the language of the active country, with its values filled in."""
    if is_french():
        text = french_table().get(text, text)
        return _french.vformat(text, (), values) if values else text
    return text.format(**values) if values else text


def number(value: float, spec: str) -> str:
    """A number written the way the active language writes it."""
    return _french.format_field(value, spec) if is_french() else format(value, spec)


class ByCountry(Mapping):
    """A read-only dictionary whose content follows the active country."""

    def __init__(self, default: Mapping, french: Callable[[], Mapping]) -> None:
        self._default, self._load, self._french = default, french, None

    def _now(self) -> Mapping:
        if not is_french():
            return self._default
        if self._french is None:
            self._french = self._load()
        return self._french

    def __getitem__(self, key):
        return self._now()[key]

    def __iter__(self):
        return iter(self._now())

    def __len__(self) -> int:
        return len(self._now())


class ListByCountry(Sequence):
    """The same for a sequence."""

    def __init__(self, default: Sequence, french: Callable[[], Sequence]) -> None:
        self._default, self._load, self._french = default, french, None

    _now = ByCountry._now

    def __getitem__(self, index):
        return self._now()[index]

    def __len__(self) -> int:
        return len(self._now())


def inner(text: str) -> str:
    """A label as it reads in the middle of a sentence. French keeps its acronyms and proper names."""
    return text[:1].lower() + text[1:] if is_french() else text.lower()


def language_note() -> str:
    """One line for every AI prompt whose answer the player reads."""
    return "Write every text the player reads in natural French, with French typography." if is_french() else ""
