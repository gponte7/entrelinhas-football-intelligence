import json
import traceback
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import cast

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.engine import Engine

from app.db.schema import metadata
from pipelines.statsbomb_open_data.contracts import NormalizationResult
from pipelines.statsbomb_open_data.normalization import normalize_competitions
from pipelines.statsbomb_open_data.persistence import (
    CatalogPersistenceError,
    normalize_and_persist_competitions,
    persist_competitions,
)


FIXTURE_PATH = (
    Path(__file__).resolve().parents[4]
    / "pipelines"
    / "statsbomb_open_data"
    / "tests"
    / "fixtures"
    / "competitions.sample.json"
)


def _load_sample() -> list[dict[str, object]]:
    records = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert isinstance(records, list)
    return cast(list[dict[str, object]], records)


def _catalog_result() -> NormalizationResult:
    return normalize_competitions(_load_sample())


def _count_rows(engine: Engine, table_name: str) -> int:
    table = metadata.tables[table_name]
    with engine.connect() as connection:
        return connection.execute(
            select(func.count()).select_from(table)
        ).scalar_one()


def test_first_persistence_creates_catalog_and_correct_external_id_targets(
    catalog_engine: Engine,
) -> None:
    normalized = _catalog_result()

    outcome = persist_competitions(normalized, engine=catalog_engine)

    assert outcome.records_read == len(_load_sample())
    assert outcome.records_inserted == len(normalized.competitions) + len(
        normalized.seasons
    )
    assert outcome.records_updated == 0
    assert outcome.records_written == outcome.records_inserted
    assert outcome.records_rejected == 0
    assert _count_rows(catalog_engine, "competitions") == len(
        normalized.competitions
    )
    assert _count_rows(catalog_engine, "seasons") == len(normalized.seasons)
    assert _count_rows(catalog_engine, "external_ids") == (
        len(normalized.competitions) + len(normalized.seasons)
    )

    sources = metadata.tables["data_sources"]
    runs = metadata.tables["data_ingestion_runs"]
    external_ids = metadata.tables["external_ids"]
    with catalog_engine.connect() as connection:
        source = connection.execute(
            select(sources).where(sources.c.source_key == "statsbomb.open-data")
        ).mappings().one()
        run = connection.execute(
            select(runs).where(runs.c.id == outcome.run_id)
        ).mappings().one()
        mappings = connection.execute(
            select(external_ids).where(external_ids.c.source_id == source["id"])
        ).mappings().all()

    assert source["id"] == outcome.source_id
    assert _count_rows(catalog_engine, "data_sources") == 1
    assert run["status"] == "succeeded"
    assert run["records_inserted"] == outcome.records_inserted
    assert run["records_updated"] == 0
    assert run["records_rejected"] == 0
    assert run["records_written"] == outcome.records_written
    competition_mappings = {
        row["external_id"]: row
        for row in mappings
        if row["entity_type"] == "competition"
    }
    season_mappings = {
        row["external_id"]: row
        for row in mappings
        if row["entity_type"] == "season"
    }
    assert set(competition_mappings) == {
        item.external_id for item in normalized.competitions
    }
    assert set(season_mappings) == {item.external_id for item in normalized.seasons}
    assert all(
        row["competition_id"] is not None
        and row["season_id"] is None
        and row["team_id"] is None
        and row["player_id"] is None
        and row["match_id"] is None
        for row in competition_mappings.values()
    )
    assert all(
        row["competition_id"] is None
        and row["season_id"] is not None
        and row["team_id"] is None
        and row["player_id"] is None
        and row["match_id"] is None
        for row in season_mappings.values()
    )


def test_repeated_catalog_reuses_source_and_does_not_duplicate_entities(
    catalog_engine: Engine,
) -> None:
    normalized = _catalog_result()

    first = persist_competitions(normalized, engine=catalog_engine)
    second = persist_competitions(normalized, engine=catalog_engine)

    assert first.source_id == second.source_id
    assert first.records_inserted == len(normalized.competitions) + len(
        normalized.seasons
    )
    assert second.records_inserted == 0
    assert second.records_updated == 0
    assert second.records_written == 0
    assert _count_rows(catalog_engine, "data_sources") == 1
    assert _count_rows(catalog_engine, "data_ingestion_runs") == 2
    assert _count_rows(catalog_engine, "competitions") == len(
        normalized.competitions
    )
    assert _count_rows(catalog_engine, "seasons") == len(normalized.seasons)
    assert _count_rows(catalog_engine, "external_ids") == (
        len(normalized.competitions) + len(normalized.seasons)
    )


def test_changed_competition_updates_only_supplied_non_null_metadata(
    catalog_engine: Engine,
) -> None:
    normalized = _catalog_result()
    persist_competitions(normalized, engine=catalog_engine)

    original = next(
        item for item in normalized.competitions if item.external_id == "9"
    )
    replacement = replace(
        original,
        name="Updated Bundesliga",
        country=None,
        gender=None,
        competition_youth=True,
    )
    changed = replace(
        normalized,
        competitions=tuple(
            replacement if item.external_id == "9" else item
            for item in normalized.competitions
        ),
    )

    outcome = persist_competitions(changed, engine=catalog_engine)

    competitions = metadata.tables["competitions"]
    external_ids = metadata.tables["external_ids"]
    with catalog_engine.connect() as connection:
        competition_id = connection.execute(
            select(external_ids.c.competition_id).where(
                external_ids.c.entity_type == "competition",
                external_ids.c.external_id == "9",
            )
        ).scalar_one()
        row = connection.execute(
            select(competitions).where(competitions.c.id == competition_id)
        ).mappings().one()

    assert outcome.records_inserted == 0
    assert outcome.records_updated == 1
    assert outcome.records_written == 1
    assert row["name"] == "Updated Bundesliga"
    assert row["country"] == original.country
    assert row["gender"] == original.gender
    assert row["competition_youth"] is True
    assert row["competition_international"] is original.competition_international


def test_changed_season_updates_label_without_overwriting_unknown_dates(
    catalog_engine: Engine,
) -> None:
    normalized = _catalog_result()
    persist_competitions(normalized, engine=catalog_engine)

    original = next(item for item in normalized.seasons if item.external_id == "9:27")
    seasons = metadata.tables["seasons"]
    external_ids = metadata.tables["external_ids"]
    with catalog_engine.begin() as connection:
        season_id = connection.execute(
            select(external_ids.c.season_id).where(
                external_ids.c.entity_type == "season",
                external_ids.c.external_id == "9:27",
            )
        ).scalar_one()
        connection.execute(
            update(seasons)
            .where(seasons.c.id == season_id)
            .values(start_date=date(2015, 7, 1), end_date=date(2016, 6, 30))
        )

    replacement = replace(original, label="Revised 2015/2016")
    changed = replace(
        normalized,
        seasons=tuple(
            replacement if item.external_id == "9:27" else item
            for item in normalized.seasons
        ),
    )
    outcome = persist_competitions(changed, engine=catalog_engine)

    with catalog_engine.connect() as connection:
        row = connection.execute(
            select(seasons).where(seasons.c.id == season_id)
        ).mappings().one()

    assert outcome.records_inserted == 0
    assert outcome.records_updated == 1
    assert outcome.records_written == 1
    assert row["label"] == "Revised 2015/2016"
    assert row["start_date"] == date(2015, 7, 1)
    assert row["end_date"] == date(2016, 6, 30)


def test_different_season_ids_with_same_label_conflict_and_roll_back_domain(
    catalog_engine: Engine,
) -> None:
    records = _load_sample()
    existing_record = next(
        record
        for record in records
        if record["competition_id"] == 9 and record["season_id"] == 27
    )
    unrelated_record = next(
        record
        for record in records
        if record["competition_id"] == 16 and record["season_id"] == 27
    )
    persist_competitions(
        normalize_competitions([existing_record]),
        engine=catalog_engine,
    )

    conflicting_record = dict(existing_record)
    conflicting_record["season_id"] = 28
    conflicting_catalog = normalize_competitions(
        [conflicting_record, unrelated_record]
    )

    with pytest.raises(CatalogPersistenceError, match="different StatsBomb identity"):
        persist_competitions(conflicting_catalog, engine=catalog_engine)

    external_ids = metadata.tables["external_ids"]
    runs = metadata.tables["data_ingestion_runs"]
    with catalog_engine.connect() as connection:
        season_mappings = connection.execute(
            select(external_ids.c.external_id, external_ids.c.season_id).where(
                external_ids.c.entity_type == "season"
            )
        ).mappings().all()
        competition_mappings = connection.execute(
            select(external_ids.c.external_id).where(
                external_ids.c.entity_type == "competition"
            )
        ).scalars().all()
        failed_run = connection.execute(
            select(runs).order_by(runs.c.id.desc()).limit(1)
        ).mappings().one()

    assert _count_rows(catalog_engine, "competitions") == 1
    assert _count_rows(catalog_engine, "seasons") == 1
    assert _count_rows(catalog_engine, "external_ids") == 2
    assert {row["external_id"] for row in season_mappings} == {"9:27"}
    assert season_mappings[0]["season_id"] is not None
    assert set(competition_mappings) == {"9"}
    assert failed_run["status"] == "failed"
    assert failed_run["records_inserted"] == 0
    assert failed_run["records_updated"] == 0
    assert failed_run["records_written"] == 0


def test_shared_statsbomb_season_id_resolves_to_distinct_competitions(
    catalog_engine: Engine,
) -> None:
    shared_season_records = [
        record
        for record in _load_sample()
        if record["competition_id"] in {9, 16} and record["season_id"] == 27
    ]
    normalized = normalize_competitions(shared_season_records)

    outcome = persist_competitions(normalized, engine=catalog_engine)

    assert outcome.records_inserted == 4
    competitions = metadata.tables["competitions"]
    seasons = metadata.tables["seasons"]
    external_ids = metadata.tables["external_ids"]
    with catalog_engine.connect() as connection:
        competition_targets = dict(
            connection.execute(
                select(external_ids.c.external_id, external_ids.c.competition_id)
                .where(external_ids.c.entity_type == "competition")
            ).all()
        )
        season_targets = dict(
            connection.execute(
                select(external_ids.c.external_id, external_ids.c.season_id).where(
                    external_ids.c.entity_type == "season"
                )
            ).all()
        )
        season_competitions = dict(
            connection.execute(
                select(seasons.c.id, seasons.c.competition_id)
            ).all()
        )
        assert connection.execute(
            select(func.count()).select_from(competitions)
        ).scalar_one() == 2

    assert set(season_targets) == {"9:27", "16:27"}
    assert season_targets["9:27"] != season_targets["16:27"]
    assert season_competitions[season_targets["9:27"]] == competition_targets["9"]
    assert season_competitions[season_targets["16:27"]] == competition_targets["16"]


@pytest.mark.parametrize(
    ("unsafe_message", "secrets"),
    [
        ("forced failure password='fake-password'", ("fake-password",)),
        (
            "forced failure postgresql+psycopg://fake-user:fake-password"
            "@localhost/entrelinhas_test",
            ("fake-user", "fake-password"),
        ),
    ],
)
def test_domain_failure_rolls_back_and_persists_sanitized_failed_run(
    catalog_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    unsafe_message: str,
    secrets: tuple[str, ...],
) -> None:
    import pipelines.statsbomb_open_data.persistence as persistence

    normalized = _catalog_result()
    original_persist = persistence._persist_domain_entities

    def persist_then_fail(connection, **kwargs):
        original_persist(connection, **kwargs)
        raise RuntimeError(unsafe_message)

    monkeypatch.setattr(persistence, "_persist_domain_entities", persist_then_fail)

    with pytest.raises(CatalogPersistenceError) as error:
        persist_competitions(normalized, engine=catalog_engine)

    assert error.value.__context__ is None
    propagated_message = "".join(traceback.format_exception(error.value))
    sources = metadata.tables["data_sources"]
    runs = metadata.tables["data_ingestion_runs"]
    with catalog_engine.connect() as connection:
        source_id = connection.execute(
            select(sources.c.id).where(sources.c.source_key == "statsbomb.open-data")
        ).scalar_one()
        run = connection.execute(
            select(runs).where(runs.c.source_id == source_id)
        ).mappings().one()

    assert _count_rows(catalog_engine, "competitions") == 0
    assert _count_rows(catalog_engine, "seasons") == 0
    assert _count_rows(catalog_engine, "external_ids") == 0
    assert run["status"] == "failed"
    assert run["records_read"] == normalized.records_read
    assert run["records_inserted"] == 0
    assert run["records_updated"] == 0
    assert run["records_rejected"] == 0
    assert run["records_written"] == 0
    assert run["finished_at"] is not None
    assert "RuntimeError" in run["error_message"]
    assert "[REDACTED]" in run["error_message"]
    assert "RuntimeError" in propagated_message
    assert "forced failure" in propagated_message
    assert all(secret not in run["error_message"] for secret in secrets)
    assert all(secret not in propagated_message for secret in secrets)


def test_failed_status_write_raises_sanitized_exception_group(
    catalog_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pipelines.statsbomb_open_data.persistence as persistence

    def fail_domain_persistence(_connection, **_kwargs):
        del _connection, _kwargs
        raise RuntimeError("domain failure password='domain-secret'")

    def fail_run_finalization(_engine, **_kwargs):
        del _engine, _kwargs
        raise OSError(
            "status write failed for "
            "postgresql+psycopg://status-user:status-password@localhost/entrelinhas_test"
        )

    monkeypatch.setattr(
        persistence,
        "_persist_domain_entities",
        fail_domain_persistence,
    )
    monkeypatch.setattr(
        persistence,
        "_mark_run_failed",
        fail_run_finalization,
    )

    with pytest.raises(ExceptionGroup) as error:
        persist_competitions(_catalog_result(), engine=catalog_engine)

    assert error.value.__context__ is None
    propagated_message = "".join(traceback.format_exception(error.value))
    assert "RuntimeError" in propagated_message
    assert "OSError" in propagated_message
    assert "domain failure" in propagated_message
    assert "status write failed" in propagated_message
    for secret in ("domain-secret", "status-user", "status-password"):
        assert secret not in propagated_message
    assert _count_rows(catalog_engine, "competitions") == 0
    assert _count_rows(catalog_engine, "seasons") == 0
    assert _count_rows(catalog_engine, "external_ids") == 0

    runs = metadata.tables["data_ingestion_runs"]
    with catalog_engine.connect() as connection:
        run = connection.execute(select(runs)).mappings().one()
    assert run["status"] == "running"


def test_run_creation_error_is_propagated_sanitized(
    catalog_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pipelines.statsbomb_open_data.persistence as persistence

    def fail_run_creation(_engine, _records_read):
        del _engine, _records_read
        raise RuntimeError(
            "could not connect to "
            "postgresql+psycopg://run-user:run-password@localhost/entrelinhas_test"
        )

    monkeypatch.setattr(persistence, "_create_running_run", fail_run_creation)

    with pytest.raises(CatalogPersistenceError) as error:
        persist_competitions(_catalog_result(), engine=catalog_engine)

    assert error.value.__context__ is None
    message = "".join(traceback.format_exception(error.value))
    assert "RuntimeError" in message
    assert "could not connect" in message
    assert "run-user" not in message
    assert "run-password" not in message
    assert _count_rows(catalog_engine, "data_ingestion_runs") == 0


def test_normalization_failure_rejects_received_batch_and_records_failed_run(
    catalog_engine: Engine,
) -> None:
    with pytest.raises(CatalogPersistenceError, match="missing required fields"):
        normalize_and_persist_competitions(
            [{"competition_id": 9}],
            engine=catalog_engine,
        )

    runs = metadata.tables["data_ingestion_runs"]
    with catalog_engine.connect() as connection:
        run = connection.execute(select(runs)).mappings().one()

    assert run["status"] == "failed"
    assert run["records_read"] == 1
    assert run["records_inserted"] == 0
    assert run["records_updated"] == 0
    assert run["records_rejected"] == 1
    assert run["records_written"] == 0
    assert _count_rows(catalog_engine, "competitions") == 0
    assert _count_rows(catalog_engine, "seasons") == 0
    assert _count_rows(catalog_engine, "external_ids") == 0
