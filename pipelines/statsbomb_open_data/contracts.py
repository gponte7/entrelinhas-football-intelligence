"""Typed contracts for the StatsBomb competition and season catalog."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class StatsBombCompetitionSeasonRecord:
    """One record from StatsBomb's ``data/competitions.json``."""

    competition_id: int
    season_id: int
    country_name: str | None
    competition_name: str
    competition_gender: str | None
    competition_youth: bool
    competition_international: bool
    season_name: str
    match_updated: str | None
    match_updated_360: str | None
    match_available_360: str | None
    match_available: str | None


@dataclass(frozen=True, slots=True)
class NormalizedCompetition:
    """A unique competition with its StatsBomb ID rendered as text."""

    external_id: str
    name: str
    country: str | None
    gender: str | None
    competition_youth: bool
    competition_international: bool


@dataclass(frozen=True, slots=True)
class NormalizedSeason:
    """A season keyed by its competition and StatsBomb season IDs."""

    external_id: str
    statsbomb_season_id: str
    competition_external_id: str
    label: str
    start_date: date | None
    end_date: date | None
    match_updated: str | None
    match_updated_360: str | None
    match_available_360: str | None
    match_available: str | None


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    """Normalized entities and counts for the supplied source records."""

    competitions: tuple[NormalizedCompetition, ...]
    seasons: tuple[NormalizedSeason, ...]
    records_read: int
    identical_duplicates: int
