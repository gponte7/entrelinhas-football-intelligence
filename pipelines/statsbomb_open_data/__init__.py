"""Contracts and pure transformations for StatsBomb Open Data."""

from pipelines.statsbomb_open_data.contracts import (
    NormalizationResult,
    NormalizedCompetition,
    NormalizedSeason,
    StatsBombCompetitionSeasonRecord,
)
from pipelines.statsbomb_open_data.normalization import (
    NormalizationError,
    normalize_competitions,
)

__all__ = [
    "NormalizationError",
    "NormalizationResult",
    "NormalizedCompetition",
    "NormalizedSeason",
    "StatsBombCompetitionSeasonRecord",
    "normalize_competitions",
]
