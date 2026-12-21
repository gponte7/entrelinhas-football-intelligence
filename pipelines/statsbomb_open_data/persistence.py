"""Transactional persistence for the normalized StatsBomb catalog."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import Connection, Engine, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from app.db.engine import get_engine
from app.db.schema import metadata
from pipelines.statsbomb_open_data.contracts import (
    NormalizationResult,
    NormalizedCompetition,
    NormalizedSeason,
)
from pipelines.statsbomb_open_data.normalization import (
    NormalizationError,
    normalize_competitions,
)


SOURCE_KEY = "statsbomb.open-data"
SOURCE_NAME = "StatsBomb Open Data"
SOURCE_PROVIDER = "StatsBomb"

_EXTERNAL_TARGETS = {
    "competition": "competition_id",
    "season": "season_id",
}
_URL_CREDENTIALS = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^@\s/]+@")
_SECRET_ASSIGNMENTS = re.compile(
    r"(?i)([\"']?\b[\w.-]*(?:password|passwd|pwd|token|secret|api[_-]?key)"
    r"[\w.-]*[\"']?)"
    r"(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)"
)
_ERROR_MESSAGE_MAX_LENGTH = 2000


@dataclass(frozen=True, slots=True)
class CatalogPersistenceResult:
    source_id: int
    run_id: int
    records_read: int
    records_inserted: int
    records_updated: int
    records_rejected: int

    @property
    def records_written(self) -> int:
        return self.records_inserted + self.records_updated


class CatalogPersistenceError(RuntimeError):
    """Raised when the normalized catalog cannot be persisted consistently."""


def _sanitize_error(error: Exception) -> str:
    detail = " ".join(str(error).split())
    detail = _URL_CREDENTIALS.sub(r"\1[REDACTED]@", detail)
    detail = _SECRET_ASSIGNMENTS.sub(r"\1\2[REDACTED]", detail)
    message = f"{type(error).__name__}: {detail or 'No error details available.'}"
    return message[:_ERROR_MESSAGE_MAX_LENGTH]


def _get_or_create_source(connection: Connection) -> int:
    sources = metadata.tables["data_sources"]
    statement = (
        postgres_insert(sources)
        .values(
            source_key=SOURCE_KEY,
            name=SOURCE_NAME,
            provider=SOURCE_PROVIDER,
        )
        .on_conflict_do_nothing(index_elements=[sources.c.source_key])
        .returning(sources.c.id)
    )
    source_id = connection.execute(statement).scalar_one_or_none()
    if source_id is None:
        source_id = connection.execute(
            select(sources.c.id).where(sources.c.source_key == SOURCE_KEY)
        ).scalar_one()
    return int(source_id)


def _create_running_run(engine: Engine, records_read: int) -> tuple[int, int]:
    runs = metadata.tables["data_ingestion_runs"]
    with engine.begin() as connection:
        source_id = _get_or_create_source(connection)
        run_id = connection.execute(
            insert(runs)
            .values(
                source_id=source_id,
                status="running",
                started_at=func.now(),
                records_read=records_read,
            )
            .returning(runs.c.id)
        ).scalar_one()
    return source_id, int(run_id)


def _mark_run_failed(
    engine: Engine,
    *,
    source_id: int,
    run_id: int,
    error: Exception,
    records_rejected: int,
) -> None:
    runs = metadata.tables["data_ingestion_runs"]
    with engine.begin() as connection:
        result = connection.execute(
            update(runs)
            .where(
                runs.c.id == run_id,
                runs.c.source_id == source_id,
                runs.c.status == "running",
            )
            .values(
                status="failed",
                finished_at=func.now(),
                records_written=0,
                records_inserted=0,
                records_updated=0,
                records_rejected=records_rejected,
                error_message=_sanitize_error(error),
            )
        )
        if result.rowcount != 1:
            raise CatalogPersistenceError(
                f"Could not mark ingestion run {run_id} as failed."
            )


def _mark_run_failed_and_build_exception(
    engine: Engine,
    *,
    source_id: int,
    run_id: int,
    error: Exception,
    records_rejected: int,
) -> Exception:
    try:
        _mark_run_failed(
            engine,
            source_id=source_id,
            run_id=run_id,
            error=error,
            records_rejected=records_rejected,
        )
    except Exception as status_error:
        return ExceptionGroup(
            "Catalog persistence failed and its ingestion run could not be finalized.",
            [
                CatalogPersistenceError(_sanitize_error(error)),
                CatalogPersistenceError(_sanitize_error(status_error)),
            ],
        )
    return CatalogPersistenceError(_sanitize_error(error))


def _find_external_target(
    connection: Connection,
    *,
    source_id: int,
    entity_type: Literal["competition", "season"],
    external_id: str,
) -> int | None:
    external_ids = metadata.tables["external_ids"]
    target_column = _EXTERNAL_TARGETS[entity_type]
    row = connection.execute(
        select(external_ids.c[target_column]).where(
            external_ids.c.source_id == source_id,
            external_ids.c.entity_type == entity_type,
            external_ids.c.external_id == external_id,
        )
    ).mappings().one_or_none()
    if row is None:
        return None
    target_id = row[target_column]
    if not isinstance(target_id, int):
        raise CatalogPersistenceError(
            f"External ID {external_id!r} has no {entity_type} target."
        )
    return target_id


def _insert_external_id(
    connection: Connection,
    *,
    source_id: int,
    entity_type: Literal["competition", "season"],
    external_id: str,
    target_id: int,
) -> None:
    external_ids = metadata.tables["external_ids"]
    target_column = _EXTERNAL_TARGETS[entity_type]
    connection.execute(
        insert(external_ids).values(
            source_id=source_id,
            entity_type=entity_type,
            external_id=external_id,
            **{target_column: target_id},
        )
    )


def _persist_competition(
    connection: Connection,
    *,
    source_id: int,
    run_id: int,
    competition: NormalizedCompetition,
) -> tuple[int, bool, bool]:
    competitions = metadata.tables["competitions"]
    external_target = _find_external_target(
        connection,
        source_id=source_id,
        entity_type="competition",
        external_id=competition.external_id,
    )
    if external_target is None:
        competition_id = connection.execute(
            insert(competitions)
            .values(
                source_id=source_id,
                ingestion_run_id=run_id,
                name=competition.name,
                country=competition.country,
                gender=competition.gender,
                competition_youth=competition.competition_youth,
                competition_international=competition.competition_international,
            )
            .returning(competitions.c.id)
        ).scalar_one()
        _insert_external_id(
            connection,
            source_id=source_id,
            entity_type="competition",
            external_id=competition.external_id,
            target_id=int(competition_id),
        )
        return int(competition_id), True, False

    existing = connection.execute(
        select(competitions).where(
            competitions.c.id == external_target,
            competitions.c.source_id == source_id,
        )
    ).mappings().one_or_none()
    if existing is None:
        raise CatalogPersistenceError(
            f"Competition external ID {competition.external_id!r} points "
            "to a missing or differently sourced competition."
        )

    candidate_values: dict[str, object] = {
        "name": competition.name,
        "competition_youth": competition.competition_youth,
        "competition_international": competition.competition_international,
    }
    if competition.country is not None:
        candidate_values["country"] = competition.country
    if competition.gender is not None:
        candidate_values["gender"] = competition.gender

    changes = {
        field: value
        for field, value in candidate_values.items()
        if existing[field] != value
    }
    if changes:
        connection.execute(
            update(competitions)
            .where(competitions.c.id == external_target)
            .values(**changes, ingestion_run_id=run_id)
        )
    return external_target, False, bool(changes)


def _persist_season(
    connection: Connection,
    *,
    source_id: int,
    run_id: int,
    season: NormalizedSeason,
    competition_id: int,
) -> tuple[int, bool, bool]:
    seasons = metadata.tables["seasons"]
    external_ids = metadata.tables["external_ids"]
    expected_external_id = f"{season.competition_external_id}:{season.statsbomb_season_id}"
    if season.external_id != expected_external_id:
        raise CatalogPersistenceError(
            f"Season external ID {season.external_id!r} does not match "
            f"its composite StatsBomb identity {expected_external_id!r}."
        )

    external_target = _find_external_target(
        connection,
        source_id=source_id,
        entity_type="season",
        external_id=season.external_id,
    )
    if external_target is not None:
        existing = connection.execute(
            select(seasons).where(
                seasons.c.id == external_target,
                seasons.c.source_id == source_id,
            )
        ).mappings().one_or_none()
        if existing is None or existing["competition_id"] != competition_id:
            raise CatalogPersistenceError(
                f"Season external ID {season.external_id!r} points to a "
                "missing season or the wrong competition."
            )
        season_id, updated = _update_season(
            connection,
            existing=existing,
            season=season,
            run_id=run_id,
        )
        return season_id, False, updated

    existing = connection.execute(
        select(seasons).where(
            seasons.c.competition_id == competition_id,
            seasons.c.label == season.label,
        )
    ).mappings().one_or_none()
    if existing is not None:
        if existing["source_id"] != source_id:
            raise CatalogPersistenceError(
                f"Season label {season.label!r} already belongs to a "
                "different data source for this competition."
            )
        conflicting_external_id = connection.execute(
            select(external_ids.c.external_id)
            .where(
                external_ids.c.source_id == source_id,
                external_ids.c.entity_type == "season",
                external_ids.c.season_id == existing["id"],
                external_ids.c.external_id != season.external_id,
            )
            .limit(1)
        ).scalar_one_or_none()
        if conflicting_external_id is not None:
            raise CatalogPersistenceError(
                f"Season identity {season.external_id!r} conflicts with a different "
                f"StatsBomb identity {conflicting_external_id!r} for label "
                f"{season.label!r}."
            )
        season_id, updated = _update_season(
            connection,
            existing=existing,
            season=season,
            run_id=run_id,
        )
        _insert_external_id(
            connection,
            source_id=source_id,
            entity_type="season",
            external_id=season.external_id,
            target_id=season_id,
        )
        return season_id, False, updated

    season_id = connection.execute(
        insert(seasons)
        .values(
            source_id=source_id,
            ingestion_run_id=run_id,
            competition_id=competition_id,
            label=season.label,
            start_date=season.start_date,
            end_date=season.end_date,
        )
        .returning(seasons.c.id)
    ).scalar_one()
    _insert_external_id(
        connection,
        source_id=source_id,
        entity_type="season",
        external_id=season.external_id,
        target_id=int(season_id),
    )
    return int(season_id), True, False


def _update_season(
    connection: Connection,
    *,
    existing: Mapping[str, object],
    season: NormalizedSeason,
    run_id: int,
) -> tuple[int, bool]:
    seasons = metadata.tables["seasons"]
    candidate_values: dict[str, object] = {"label": season.label}
    if season.start_date is not None:
        candidate_values["start_date"] = season.start_date
    if season.end_date is not None:
        candidate_values["end_date"] = season.end_date
    changes = {
        field: value
        for field, value in candidate_values.items()
        if existing[field] != value
    }
    season_id = int(existing["id"])
    if changes:
        connection.execute(
            update(seasons)
            .where(seasons.c.id == season_id)
            .values(**changes, ingestion_run_id=run_id)
        )
    return season_id, bool(changes)


def _persist_domain_entities(
    connection: Connection,
    *,
    source_id: int,
    run_id: int,
    result: NormalizationResult,
) -> tuple[int, int]:
    competition_ids: dict[str, int] = {}
    seen_season_ids: set[str] = set()
    inserted = 0
    updated = 0

    for competition in result.competitions:
        if competition.external_id in competition_ids:
            raise CatalogPersistenceError(
                f"Duplicate normalized competition ID {competition.external_id!r}."
            )
        competition_id, was_inserted, was_updated = _persist_competition(
            connection,
            source_id=source_id,
            run_id=run_id,
            competition=competition,
        )
        competition_ids[competition.external_id] = competition_id
        if was_inserted:
            inserted += 1
        elif was_updated:
            updated += 1

    for season in result.seasons:
        if season.external_id in seen_season_ids:
            raise CatalogPersistenceError(
                f"Duplicate normalized season ID {season.external_id!r}."
            )
        seen_season_ids.add(season.external_id)
        competition_id = competition_ids.get(season.competition_external_id)
        if competition_id is None:
            raise CatalogPersistenceError(
                f"Season {season.external_id!r} references an absent normalized "
                f"competition {season.competition_external_id!r}."
            )
        _, was_inserted, was_updated = _persist_season(
            connection,
            source_id=source_id,
            run_id=run_id,
            season=season,
            competition_id=competition_id,
        )
        if was_inserted:
            inserted += 1
        elif was_updated:
            updated += 1

    return inserted, updated


def _persist_normalized_run(
    engine: Engine,
    *,
    source_id: int,
    run_id: int,
    result: NormalizationResult,
) -> CatalogPersistenceResult:
    runs = metadata.tables["data_ingestion_runs"]
    try:
        with engine.begin() as connection:
            locked_source_id = connection.execute(
                select(metadata.tables["data_sources"].c.id)
                .where(metadata.tables["data_sources"].c.source_key == SOURCE_KEY)
                .with_for_update()
            ).scalar_one_or_none()
            if locked_source_id != source_id:
                raise CatalogPersistenceError(
                    "The StatsBomb data source changed before catalog persistence."
                )

            inserted, updated = _persist_domain_entities(
                connection,
                source_id=source_id,
                run_id=run_id,
                result=result,
            )
            written = inserted + updated
            finalized = connection.execute(
                update(runs)
                .where(
                    runs.c.id == run_id,
                    runs.c.source_id == source_id,
                    runs.c.status == "running",
                )
                .values(
                    status="succeeded",
                    finished_at=func.now(),
                    records_read=result.records_read,
                    records_inserted=inserted,
                    records_updated=updated,
                    records_rejected=0,
                    records_written=written,
                    error_message=None,
                )
            )
            if finalized.rowcount != 1:
                raise CatalogPersistenceError(
                    f"Could not mark ingestion run {run_id} as succeeded."
                )
    except Exception as error:
        failure = _mark_run_failed_and_build_exception(
            engine,
            source_id=source_id,
            run_id=run_id,
            error=error,
            records_rejected=0,
        )
    else:
        return CatalogPersistenceResult(
            source_id=source_id,
            run_id=run_id,
            records_read=result.records_read,
            records_inserted=inserted,
            records_updated=updated,
            records_rejected=0,
        )
    raise failure


def persist_competitions(
    result: NormalizationResult,
    *,
    engine: Engine | None = None,
) -> CatalogPersistenceResult:
    """Persist a normalized catalog and record its transactional ingestion run.

    The operation counters count competition and season rows only. Data source,
    ingestion-run, and external-ID rows are bookkeeping and are not counted.
    """
    if not isinstance(result, NormalizationResult):
        raise TypeError("result must be a NormalizationResult.")
    if (
        isinstance(result.records_read, bool)
        or not isinstance(result.records_read, int)
        or result.records_read < 0
    ):
        raise ValueError("records_read must be a non-negative integer.")

    try:
        database_engine = get_engine() if engine is None else engine
        source_id, run_id = _create_running_run(
            database_engine, result.records_read
        )
    except Exception as error:
        failure = CatalogPersistenceError(_sanitize_error(error))
    else:
        return _persist_normalized_run(
            database_engine,
            source_id=source_id,
            run_id=run_id,
            result=result,
        )
    raise failure


def _count_input_records(records: object) -> int:
    if isinstance(records, Sequence) and not isinstance(
        records, (str, bytes, bytearray)
    ):
        return len(records)
    return 0


def normalize_and_persist_competitions(
    records: Sequence[Mapping[str, object]],
    *,
    engine: Engine | None = None,
) -> CatalogPersistenceResult:
    """Track normalization failures, then persist the resulting catalog.

    Because normalization aborts the entire batch by exception, a
    ``NormalizationError`` marks every received source record as rejected.
    """
    records_read = _count_input_records(records)
    try:
        database_engine = get_engine() if engine is None else engine
        source_id, run_id = _create_running_run(database_engine, records_read)
    except Exception as error:
        failure = CatalogPersistenceError(_sanitize_error(error))
    else:
        failure = None
    if failure is not None:
        raise failure

    try:
        result = normalize_competitions(records)
        if result.records_read != records_read:
            raise CatalogPersistenceError(
                "The normalizer returned an inconsistent records_read count."
            )
    except Exception as error:
        rejected = records_read if isinstance(error, NormalizationError) else 0
        failure = _mark_run_failed_and_build_exception(
            database_engine,
            source_id=source_id,
            run_id=run_id,
            error=error,
            records_rejected=rejected,
        )
    else:
        return _persist_normalized_run(
            database_engine,
            source_id=source_id,
            run_id=run_id,
            result=result,
        )
    raise failure
