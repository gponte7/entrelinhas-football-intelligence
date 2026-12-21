# Pipelines

Estrutura reservada para ingestão, validação e transformação de dados.

## StatsBomb Open Data catalog normalization

`statsbomb_open_data.normalize_competitions` is a pure transformation of records
from the official `data/competitions.json` catalog. It returns unique
competitions and competition-linked seasons without accessing the network or a
database.

Competition IDs are represented as decimal strings. Since StatsBomb reuses
`season_id` across competitions, season external IDs use
`competition_id:season_id`; the original season ID is retained separately.
Optional source metadata is preserved, season dates remain `None`, identical
duplicate records are counted, and conflicting or unsupported data raises
`NormalizationError`.

The small test fixture is an excerpt from
[StatsBomb Open Data](https://github.com/statsbomb/open-data/blob/master/data/competitions.json).
Run its unit tests from the repository root with:

```powershell
apps\backend\.venv\Scripts\python.exe -m pytest -q pipelines\statsbomb_open_data\tests
```

## StatsBomb catalog HTTP client

`statsbomb_open_data.http_client.fetch_competitions_catalog` retrieves the raw
`competitions.json` response, enforces an explicit timeout, and validates that
the JSON value is a list of objects. It does not normalize or persist records.
The URL and synchronous HTTP transport can be injected for tests. The client
does not accept authentication settings and rejects URLs containing user
credentials.

## StatsBomb catalog persistence

`statsbomb_open_data.persistence.persist_competitions` accepts a
`NormalizationResult` and writes only data sources, ingestion runs,
competitions, seasons, and their external IDs. The source is identified by the
stable key `statsbomb.open-data`. Repeated catalogs reuse that source and the
existing domain rows; unchanged rows are not counted as updates.

The `running` ingestion-run row is committed before the domain transaction.
Domain changes and successful run finalization share one atomic transaction.
If persistence fails, that transaction is rolled back and the run is marked
`failed` separately with a sanitized error message.
When an unmapped StatsBomb season matches an existing label, it is reused only
if that season has no other StatsBomb external identity; otherwise persistence
fails rather than creating an implicit alias. Propagated failures use sanitized
messages. If recording the `failed` status also fails, both sanitized failures
are surfaced together; the run may remain `running` until the database is
available again.

`records_read` counts source catalog objects. `records_inserted` and
`records_updated` count competition and season entities only; source, run, and
`external_ids` rows are bookkeeping and are excluded. `records_written` is the
sum of those entity counters. If normalization raises `NormalizationError`, it
rejects the entire received batch because normalization does not return partial
results; a persistence failure is not counted as rejected source data.

PostgreSQL integration tests use a unique temporary schema inside the local
`entrelinhas_test` database and require the test connection settings; missing
or invalid test database configuration is reported as a test failure rather
than silently skipping the integration tests. Run the persistence tests with:

```powershell
apps\backend\.venv\Scripts\python.exe -m pytest -q apps\backend\tests\integration\test_statsbomb_persistence.py
```
