"""Pure parsing and normalization for StatsBomb's competition catalog."""

from collections.abc import Mapping, Sequence
from dataclasses import fields

from pipelines.statsbomb_open_data.contracts import (
    NormalizationResult,
    NormalizedCompetition,
    NormalizedSeason,
    StatsBombCompetitionSeasonRecord,
)


class NormalizationError(ValueError):
    """Raised when a source record is invalid or conflicts with another record."""


_REQUIRED_FIELDS = {
    "competition_id",
    "season_id",
    "competition_name",
    "competition_youth",
    "competition_international",
    "season_name",
}
_OPTIONAL_TEXT_FIELDS = {
    "country_name",
    "competition_gender",
    "match_updated",
    "match_updated_360",
    "match_available_360",
    "match_available",
}
_SUPPORTED_FIELDS = _REQUIRED_FIELDS | _OPTIONAL_TEXT_FIELDS


def _read_id(record: Mapping[str, object], field_name: str, index: int) -> int:
    value = record.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise NormalizationError(
            f"Record {index}: {field_name} must be a positive integer."
        )
    return value


def _read_text(
    record: Mapping[str, object],
    field_name: str,
    index: int,
    *,
    optional: bool = False,
) -> str | None:
    value = record.get(field_name)
    if optional and value is None:
        return None
    if not isinstance(value, str) or (not optional and not value.strip()):
        qualifier = "string or null" if optional else "non-empty string"
        raise NormalizationError(
            f"Record {index}: {field_name} must be a {qualifier}."
        )
    return value


def _read_bool(record: Mapping[str, object], field_name: str, index: int) -> bool:
    value = record.get(field_name)
    if not isinstance(value, bool):
        raise NormalizationError(f"Record {index}: {field_name} must be a boolean.")
    return value


def _parse_record(
    value: Mapping[str, object], index: int
) -> StatsBombCompetitionSeasonRecord:
    if not all(isinstance(key, str) for key in value):
        raise NormalizationError(f"Record {index}: field names must be strings.")

    missing_fields = _REQUIRED_FIELDS.difference(value)
    if missing_fields:
        missing = ", ".join(sorted(missing_fields))
        raise NormalizationError(f"Record {index}: missing required fields: {missing}.")

    unknown_fields = set(value).difference(_SUPPORTED_FIELDS)
    if unknown_fields:
        unknown = ", ".join(sorted(unknown_fields))
        raise NormalizationError(f"Record {index}: unsupported fields: {unknown}.")

    return StatsBombCompetitionSeasonRecord(
        competition_id=_read_id(value, "competition_id", index),
        season_id=_read_id(value, "season_id", index),
        country_name=_read_text(value, "country_name", index, optional=True),
        competition_name=_read_text(value, "competition_name", index),
        competition_gender=_read_text(
            value, "competition_gender", index, optional=True
        ),
        competition_youth=_read_bool(value, "competition_youth", index),
        competition_international=_read_bool(
            value, "competition_international", index
        ),
        season_name=_read_text(value, "season_name", index),
        match_updated=_read_text(value, "match_updated", index, optional=True),
        match_updated_360=_read_text(
            value, "match_updated_360", index, optional=True
        ),
        match_available_360=_read_text(
            value, "match_available_360", index, optional=True
        ),
        match_available=_read_text(value, "match_available", index, optional=True),
    )


def _normalized_competition(
    record: StatsBombCompetitionSeasonRecord,
) -> NormalizedCompetition:
    return NormalizedCompetition(
        external_id=str(record.competition_id),
        name=record.competition_name,
        country=record.country_name,
        gender=record.competition_gender,
        competition_youth=record.competition_youth,
        competition_international=record.competition_international,
    )


def _changed_competition_fields(
    existing: NormalizedCompetition, candidate: NormalizedCompetition
) -> tuple[str, ...]:
    return tuple(
        item.name
        for item in fields(NormalizedCompetition)
        if getattr(existing, item.name) != getattr(candidate, item.name)
    )


def normalize_competitions(
    records: Sequence[Mapping[str, object]],
) -> NormalizationResult:
    """Normalize source records into unique competitions and linked seasons.

    Season external IDs use ``competition_id:season_id`` because StatsBomb
    reuses season IDs across competitions in the current catalog.
    """
    if isinstance(records, (str, bytes, bytearray)) or not isinstance(
        records, Sequence
    ):
        raise NormalizationError("The competition catalog must be a sequence.")

    competitions: dict[str, NormalizedCompetition] = {}
    seasons: dict[str, NormalizedSeason] = {}
    source_season_records: dict[str, StatsBombCompetitionSeasonRecord] = {}
    identical_duplicates = 0

    for index, value in enumerate(records, start=1):
        if not isinstance(value, Mapping):
            raise NormalizationError(f"Record {index} must be a JSON object.")

        record = _parse_record(value, index)
        competition = _normalized_competition(record)
        existing_competition = competitions.get(competition.external_id)
        if existing_competition is not None:
            changed_fields = _changed_competition_fields(
                existing_competition, competition
            )
            if changed_fields:
                changed = ", ".join(changed_fields)
                raise NormalizationError(
                    "Conflicting competition metadata for competition_id "
                    f"{competition.external_id}: {changed}."
                )
        else:
            competitions[competition.external_id] = competition

        season_id = str(record.season_id)
        season_external_id = f"{competition.external_id}:{season_id}"
        existing_record = source_season_records.get(season_external_id)
        if existing_record is not None:
            if existing_record != record:
                raise NormalizationError(
                    "Conflicting duplicate season record for external_id "
                    f"{season_external_id}."
                )
            identical_duplicates += 1
            continue

        seasons[season_external_id] = NormalizedSeason(
            external_id=season_external_id,
            statsbomb_season_id=season_id,
            competition_external_id=competition.external_id,
            label=record.season_name,
            start_date=None,
            end_date=None,
            match_updated=record.match_updated,
            match_updated_360=record.match_updated_360,
            match_available_360=record.match_available_360,
            match_available=record.match_available,
        )
        source_season_records[season_external_id] = record

    return NormalizationResult(
        competitions=tuple(competitions.values()),
        seasons=tuple(seasons.values()),
        records_read=len(records),
        identical_duplicates=identical_duplicates,
    )
