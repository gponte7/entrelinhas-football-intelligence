"""Test a small excerpt from the official StatsBomb Open Data catalog.

Source: https://github.com/statsbomb/open-data/blob/master/data/competitions.json
"""

import json
from copy import deepcopy
from pathlib import Path
from typing import cast

import pytest

from pipelines.statsbomb_open_data import NormalizationError, normalize_competitions


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "competitions.sample.json"


def _load_sample() -> list[dict[str, object]]:
    records = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert isinstance(records, list)
    return cast(list[dict[str, object]], records)


def test_competitions_are_unique_across_multiple_seasons() -> None:
    result = normalize_competitions(_load_sample())

    assert len(result.competitions) == 4
    assert [competition.external_id for competition in result.competitions] == [
        "9",
        "16",
        "1267",
        "1470",
    ]
    assert len(result.seasons) == 5


def test_seasons_use_composite_ids_and_link_to_the_correct_competition() -> None:
    result = normalize_competitions(_load_sample())
    seasons = {season.external_id: season for season in result.seasons}

    assert seasons["9:27"].statsbomb_season_id == "27"
    assert seasons["9:27"].competition_external_id == "9"
    assert seasons["16:27"].statsbomb_season_id == "27"
    assert seasons["16:27"].competition_external_id == "16"
    assert seasons["9:27"].external_id != seasons["16:27"].external_id


def test_optional_null_values_are_preserved() -> None:
    records = _load_sample()
    for record in records:
        if record["competition_id"] == 9:
            record["country_name"] = None
            record["competition_gender"] = None

    result = normalize_competitions(records)
    competition = next(
        item for item in result.competitions if item.external_id == "9"
    )
    season = next(item for item in result.seasons if item.external_id == "9:27")

    assert competition.country is None
    assert competition.gender is None
    assert season.match_updated_360 is None
    assert season.match_available_360 is None


def test_youth_and_international_flags_remain_independent() -> None:
    result = normalize_competitions(_load_sample())
    competitions = {item.external_id: item for item in result.competitions}

    assert competitions["1267"].competition_youth is False
    assert competitions["1267"].competition_international is True
    assert competitions["1470"].competition_youth is True
    assert competitions["1470"].competition_international is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("competition_id", None),
        ("competition_id", True),
        ("competition_id", "9"),
        ("competition_id", 0),
        ("season_id", -1),
    ],
)
def test_invalid_ids_are_rejected(field: str, value: object) -> None:
    record = _load_sample()[0]
    record[field] = value

    with pytest.raises(NormalizationError, match=field):
        normalize_competitions([record])


@pytest.mark.parametrize("field", ["competition_id", "season_id"])
def test_missing_ids_are_rejected(field: str) -> None:
    record = _load_sample()[0]
    del record[field]

    with pytest.raises(NormalizationError, match=field):
        normalize_competitions([record])


def test_identical_duplicate_records_are_detected_and_deduplicated() -> None:
    record = _load_sample()[0]
    result = normalize_competitions([record, deepcopy(record)])

    assert result.records_read == 2
    assert result.identical_duplicates == 1
    assert len(result.competitions) == 1
    assert len(result.seasons) == 1


def test_conflicting_duplicate_season_records_are_rejected() -> None:
    first = _load_sample()[0]
    conflicting = deepcopy(first)
    conflicting["match_updated"] = "2025-01-01T00:00:00"

    with pytest.raises(NormalizationError, match="Conflicting duplicate season"):
        normalize_competitions([first, conflicting])


def test_conflicting_competition_metadata_is_rejected_across_seasons() -> None:
    first, second = _load_sample()[:2]
    second["competition_name"] = "Unexpected name"

    with pytest.raises(NormalizationError, match="Conflicting competition metadata"):
        normalize_competitions([first, second])


def test_dates_are_not_inferred_from_season_labels() -> None:
    result = normalize_competitions(_load_sample())

    assert all(season.start_date is None for season in result.seasons)
    assert all(season.end_date is None for season in result.seasons)


def test_source_fields_relevant_to_competition_and_season_are_preserved() -> None:
    record = _load_sample()[1]
    result = normalize_competitions([record])
    competition = result.competitions[0]
    season = result.seasons[0]

    assert competition.name == record["competition_name"]
    assert competition.country == record["country_name"]
    assert competition.gender == record["competition_gender"]
    assert competition.competition_youth is record["competition_youth"]
    assert (
        competition.competition_international
        is record["competition_international"]
    )
    assert season.label == record["season_name"]
    assert season.match_updated == record["match_updated"]
    assert season.match_updated_360 == record["match_updated_360"]
    assert season.match_available_360 == record["match_available_360"]
    assert season.match_available == record["match_available"]


def test_unknown_source_fields_are_not_silently_discarded() -> None:
    record = _load_sample()[0]
    record["new_upstream_field"] = "unmapped"

    with pytest.raises(NormalizationError, match="unsupported fields"):
        normalize_competitions([record])


def test_normalization_does_not_mutate_input_records() -> None:
    records = _load_sample()
    original = deepcopy(records)

    normalize_competitions(records)

    assert records == original
