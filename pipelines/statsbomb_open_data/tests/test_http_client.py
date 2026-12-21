import httpx
import pytest

from pipelines.statsbomb_open_data.http_client import (
    StatsBombCatalogFetchError,
    fetch_competitions_catalog,
)


def _transport_for(response: httpx.Response) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: response)


def test_fetches_valid_catalog_without_transforming_response() -> None:
    url = "https://example.test/data/competitions.json"
    payload = [
        {
            "competition_id": 9,
            "season_id": 27,
            "competition_name": "Example Cup",
            "season_name": "2023/2024",
        }
    ]
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload)

    result = fetch_competitions_catalog(
        url,
        transport=httpx.MockTransport(handler),
    )

    assert result == payload
    assert len(requests) == 1
    assert str(requests[0].url) == url
    assert requests[0].headers["accept"] == "application/json"


def test_empty_catalog_is_valid() -> None:
    result = fetch_competitions_catalog(
        "https://example.test/competitions.json",
        transport=_transport_for(httpx.Response(200, json=[])),
    )

    assert result == []


def test_timeout_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated timeout", request=request)

    with pytest.raises(StatsBombCatalogFetchError, match="Timed out"):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=httpx.MockTransport(handler),
        )


def test_connection_failure_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("simulated connection failure", request=request)

    with pytest.raises(
        StatsBombCatalogFetchError,
        match="Could not fetch.*ConnectError",
    ):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=httpx.MockTransport(handler),
        )


@pytest.mark.parametrize("status_code", [404, 500])
def test_http_error_status_is_reported(status_code: int) -> None:
    with pytest.raises(
        StatsBombCatalogFetchError,
        match=f"HTTP {status_code}",
    ):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=_transport_for(httpx.Response(status_code)),
        )


def test_invalid_json_is_reported() -> None:
    with pytest.raises(StatsBombCatalogFetchError, match="not valid JSON"):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=_transport_for(
                httpx.Response(200, content=b'{"invalid":')
            ),
        )


@pytest.mark.parametrize("payload", [{"competition_id": 9}, "not a list", 9])
def test_non_list_json_is_rejected(payload: object) -> None:
    with pytest.raises(StatsBombCatalogFetchError, match="must be a JSON list"):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=_transport_for(httpx.Response(200, json=payload)),
        )


@pytest.mark.parametrize("payload", [[None], [1], ["competition"], [{} , 1]])
def test_non_object_list_items_are_rejected(payload: object) -> None:
    with pytest.raises(
        StatsBombCatalogFetchError,
        match="Every StatsBomb competition catalog item",
    ):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            transport=_transport_for(httpx.Response(200, json=payload)),
        )


def test_url_with_credentials_is_rejected() -> None:
    with pytest.raises(ValueError, match="must not contain credentials"):
        fetch_competitions_catalog("https://user:password@example.test/catalog.json")


def test_non_positive_timeout_is_rejected() -> None:
    with pytest.raises(ValueError, match="timeout must be greater than zero"):
        fetch_competitions_catalog(
            "https://example.test/competitions.json",
            timeout=0,
        )
