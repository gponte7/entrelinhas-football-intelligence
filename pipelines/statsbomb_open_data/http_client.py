"""HTTP client for the StatsBomb Open Data competition catalog."""

from typing import cast
from urllib.parse import urlsplit

import httpx


DEFAULT_COMPETITIONS_URL = (
    "https://raw.githubusercontent.com/statsbomb/open-data/master/"
    "data/competitions.json"
)
DEFAULT_TIMEOUT_SECONDS = 10.0


class StatsBombCatalogFetchError(RuntimeError):
    """Raised when the StatsBomb competition catalog cannot be retrieved."""


def fetch_competitions_catalog(
    url: str = DEFAULT_COMPETITIONS_URL,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, object]]:
    """Fetch and validate the raw competition catalog without transforming it."""
    parsed_url = urlsplit(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
        raise ValueError("url must be an absolute HTTP(S) URL.")
    if parsed_url.username is not None or parsed_url.password is not None:
        raise ValueError("url must not contain credentials.")
    if timeout <= 0:
        raise ValueError("timeout must be greater than zero.")

    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.get(
                url,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
    except httpx.TimeoutException:
        raise StatsBombCatalogFetchError(
            "Timed out while fetching the StatsBomb competitions catalog."
        ) from None
    except httpx.HTTPStatusError as error:
        raise StatsBombCatalogFetchError(
            "StatsBomb competitions catalog returned "
            f"HTTP {error.response.status_code}."
        ) from None
    except httpx.RequestError as error:
        raise StatsBombCatalogFetchError(
            "Could not fetch the StatsBomb competitions catalog "
            f"({type(error).__name__})."
        ) from None

    try:
        payload = response.json()
    except ValueError:
        raise StatsBombCatalogFetchError(
            "StatsBomb competitions catalog response is not valid JSON."
        ) from None

    if not isinstance(payload, list):
        raise StatsBombCatalogFetchError(
            "StatsBomb competitions catalog must be a JSON list."
        )
    if any(not isinstance(record, dict) for record in payload):
        raise StatsBombCatalogFetchError(
            "Every StatsBomb competition catalog item must be a JSON object."
        )

    return cast(list[dict[str, object]], payload)
