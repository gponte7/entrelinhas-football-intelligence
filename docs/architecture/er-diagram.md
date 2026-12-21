# Diagrama entidade-relacionamento — schema v0

Modelo lógico inicial para a Fase 2. Os nomes de tabelas e colunas seguem
`snake_case` em inglês. Todas as tabelas usam uma PK `BIGINT GENERATED ALWAYS
AS IDENTITY`.

```mermaid
erDiagram
    data_sources {
        BIGINT id PK
        TEXT source_key UK
        TEXT name
        TEXT provider
        TIMESTAMPTZ created_at
    }

    data_ingestion_runs {
        BIGINT id PK
        BIGINT source_id FK
        TEXT status
        TIMESTAMPTZ started_at
        TIMESTAMPTZ finished_at
        TEXT source_version
        BIGINT records_read
        BIGINT records_written
        BIGINT records_inserted
        BIGINT records_updated
        BIGINT records_rejected
        TEXT error_message
    }

    external_ids {
        BIGINT id PK
        BIGINT source_id FK
        TEXT entity_type
        BIGINT competition_id FK
        BIGINT season_id FK
        BIGINT team_id FK
        BIGINT player_id FK
        BIGINT match_id FK
        TEXT external_id
    }

    competitions {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        TEXT name
        TEXT country
        TEXT gender
        TEXT competition_type
        BOOLEAN competition_youth
        BOOLEAN competition_international
    }

    seasons {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT competition_id FK
        TEXT label
        DATE start_date
        DATE end_date
    }

    teams {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        TEXT name
        TEXT country
        TEXT gender
    }

    players {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        TEXT name
        DATE birth_date
        TEXT country
        TEXT gender
    }

    matches {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT competition_id FK
        BIGINT season_id FK
        BIGINT home_team_id FK
        BIGINT away_team_id FK
        TIMESTAMPTZ kickoff
        SMALLINT home_score
        SMALLINT away_score
        TEXT status
    }

    lineups {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT match_id FK
        BIGINT team_id FK
        BIGINT player_id FK
        SMALLINT jersey_number
        TEXT starting_position
        BOOLEAN is_starter
        NUMERIC minutes_played
    }

    events {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT match_id FK
        BIGINT team_id FK
        BIGINT player_id FK
        SMALLINT period
        SMALLINT minute
        SMALLINT second
        TEXT event_type
        NUMERIC location_x
        NUMERIC location_y
        INTEGER possession
        TEXT play_pattern
        JSONB raw
    }

    player_match_stats {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT match_id FK
        BIGINT player_id FK
        NUMERIC minutes_played
        INTEGER goals
        INTEGER assists
        INTEGER shots
        INTEGER passes
        INTEGER passes_completed
        INTEGER defensive_actions
    }

    team_match_stats {
        BIGINT id PK
        BIGINT source_id FK
        BIGINT ingestion_run_id FK
        BIGINT match_id FK
        BIGINT team_id FK
        NUMERIC minutes_played
        INTEGER goals
        INTEGER assists
        INTEGER shots
        INTEGER passes
        INTEGER passes_completed
        INTEGER defensive_actions
    }

    player_metrics {
        BIGINT id PK
        BIGINT player_id FK
        BIGINT season_id FK
        BIGINT competition_id FK
        BIGINT model_run_id FK
        TEXT metric_name
        NUMERIC value
        NUMERIC minutes_basis
    }

    model_runs {
        BIGINT id PK
        TEXT name
        TEXT version
        JSONB parameters
        JSONB evaluation_metrics
        TIMESTAMPTZ run_at
        TEXT commit_hash
    }

    data_sources ||--o{ data_ingestion_runs : creates
    data_sources ||--o{ external_ids : identifies
    data_sources ||--o{ competitions : provides
    data_sources ||--o{ seasons : provides
    data_sources ||--o{ teams : provides
    data_sources ||--o{ players : provides
    data_sources ||--o{ matches : provides
    data_sources ||--o{ lineups : provides
    data_sources ||--o{ events : provides
    data_sources ||--o{ player_match_stats : provides
    data_sources ||--o{ team_match_stats : provides

    data_ingestion_runs ||--o{ competitions : records
    data_ingestion_runs ||--o{ seasons : records
    data_ingestion_runs ||--o{ teams : records
    data_ingestion_runs ||--o{ players : records
    data_ingestion_runs ||--o{ matches : records
    data_ingestion_runs ||--o{ lineups : records
    data_ingestion_runs ||--o{ events : records
    data_ingestion_runs ||--o{ player_match_stats : records
    data_ingestion_runs ||--o{ team_match_stats : records

    competitions ||--o{ external_ids : external_competition_id
    seasons ||--o{ external_ids : external_season_id
    teams ||--o{ external_ids : external_team_id
    players ||--o{ external_ids : external_player_id
    matches ||--o{ external_ids : external_match_id

    competitions ||--o{ seasons : contains
    competitions ||--o{ matches : schedules
    seasons ||--o{ matches : competition_season_fk
    teams ||--o{ matches : home_team
    teams ||--o{ matches : away_team

    matches ||--o{ lineups : has
    teams ||--o{ lineups : fields
    players ||--o{ lineups : appears_in
    matches ||--o{ events : contains
    teams ||--o{ events : performs_for
    players o|--o{ events : involved_in

    matches ||--o{ player_match_stats : summarizes
    players ||--o{ player_match_stats : has
    matches ||--o{ team_match_stats : summarizes
    teams ||--o{ team_match_stats : has

    players ||--o{ player_metrics : measured_by
    seasons ||--o{ player_metrics : competition_season_fk
    competitions ||--o{ player_metrics : scopes
    model_runs o|--o{ player_metrics : derives
```

## Observações sobre as relações

- `external_ids` mantém `entity_type` e cinco colunas de FK anuláveis. Um CHECK
  permite exatamente a FK correspondente ao tipo; as demais ficam nulas.
  Assim, cada ID referenciado é validado por uma FK convencional do PostgreSQL,
  sem trigger nem verificação no pipeline para a existência da entidade.
- `player_metrics.model_run_id` e `events.player_id` são opcionais; por isso a
  participação da linha correspondente nessas relações é opcional.
- `seasons` declara a chave candidata `(competition_id, id)`. As partidas usam
  uma FK composta `(competition_id, season_id)` para essa chave, além da FK
  direta para `competitions`; isso impede associar uma temporada à competição
  errada. `player_metrics` usa a mesma regra para sua competição e temporada.
- `matches.season_id` é obrigatório no schema v0; partidas sem temporada não
  são permitidas.
- Nas nove tabelas com proveniência, `source_id` referencia `data_sources` e
  `(source_id, ingestion_run_id)` referencia
  `data_ingestion_runs(source_id, id)`. A chave candidata composta na execução
  faz o banco rejeitar uma execução pertencente a outra fonte.
- Todas as FKs usam `ON DELETE NO ACTION ON UPDATE NO ACTION`; não há exclusão
  em cascata. As migrations devem declarar as ações explicitamente.
- Dados de tracking não fazem parte deste modelo.
