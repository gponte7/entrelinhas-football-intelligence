# Dicionário de dados — schema v0

Modelo lógico documentado para PostgreSQL. `PK` indica chave primária; `FK`
indica chave estrangeira. Todas as tabelas têm `id BIGINT GENERATED ALWAYS AS
IDENTITY PRIMARY KEY`. Salvo indicação em contrário, `created_at` é
`TIMESTAMPTZ NOT NULL DEFAULT now()`.

Todas as FKs usam `ON DELETE NO ACTION ON UPDATE NO ACTION`. As migrations
devem declarar essas ações explicitamente, em vez de depender dos defaults do
PostgreSQL: registros pais referenciados não podem ser apagados ou ter suas
chaves alteradas enquanto houver dependentes. Não há exclusão em cascata.

Métricas de jogador e equipe começam com um conjunto enxuto. As colunas de
estatística serão expandidas quando os dados reais da StatsBomb e os requisitos
de consulta forem confirmados. Métrica ausente deve permanecer `NULL`; não
representa zero.

## `data_sources`

**Finalidade:** catálogo das fontes de dados e proveniência.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_key` | `TEXT` | Não | Chave estável e única da fonte, independente do nome de exibição. |
| `name` | `TEXT` | Não | Nome legível da fonte. Não é identificador de entidades esportivas. |
| `provider` | `TEXT` | Sim | Organização ou provedor que publica a fonte. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** PK em `id`; `UNIQUE (source_key)`.
**Índices de consulta:** nenhum índice adicional previsto; a PK atende à
referência por ID e a constraint única atende à identificação estável da fonte.

## `data_ingestion_runs`

**Finalidade:** registrar cada execução de ingestão e seu resultado.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte processada (FK `data_sources.id`). |
| `status` | `TEXT` | Não | Estado: `running`, `succeeded` ou `failed`. |
| `started_at` | `TIMESTAMPTZ` | Não | Início da execução. |
| `finished_at` | `TIMESTAMPTZ` | Sim | Fim; nulo enquanto estiver em execução ou se não houver término registrado. |
| `source_version` | `TEXT` | Sim | Versão ou commit da fonte/conjunto de dados processado. |
| `records_read` | `BIGINT` | Não | Objetos de origem lidos; padrão `0`. |
| `records_written` | `BIGINT` | Não | Soma de entidades inseridas e atualizadas; padrão `0`. Mantida por compatibilidade histórica. |
| `records_inserted` | `BIGINT` | Não | Entidades inseridas; padrão `0`. |
| `records_updated` | `BIGINT` | Não | Entidades atualizadas; padrão `0`. |
| `records_rejected` | `BIGINT` | Não | Objetos de origem rejeitados; padrão `0`. |
| `error_message` | `TEXT` | Sim | Resumo do erro, quando a execução falhar. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FK `source_id`; `UNIQUE (source_id, id)` como chave candidata
necessária para a FK composta de proveniência; `CHECK (status IN ('running',
'succeeded', 'failed'))`; CHECKs de não negatividade das contagens; CHECK de que
`finished_at` é nulo ou não anterior a `started_at`. As contagens de leitura e
rejeição são objetos de origem; inserções e atualizações contam entidades. Em
novas execuções, `records_written = records_inserted + records_updated`; não se
impõe essa igualdade aos registros históricos.
**Índices de consulta:** nenhum adicional proposto nesta entrega; não foi
especificada consulta da API para histórico de ingestões.

## `external_ids`

**Finalidade:** mapear identificadores publicados pelas fontes para IDs
internos.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte que emitiu o ID (FK `data_sources.id`). |
| `entity_type` | `TEXT` | Não | Tipo da entidade: `competition`, `season`, `team`, `player` ou `match`. |
| `competition_id` | `BIGINT` | Sim | FK `competitions.id`; preenchida somente para `entity_type = 'competition'`. |
| `season_id` | `BIGINT` | Sim | FK `seasons.id`; preenchida somente para `entity_type = 'season'`. |
| `team_id` | `BIGINT` | Sim | FK `teams.id`; preenchida somente para `entity_type = 'team'`. |
| `player_id` | `BIGINT` | Sim | FK `players.id`; preenchida somente para `entity_type = 'player'`. |
| `match_id` | `BIGINT` | Sim | FK `matches.id`; preenchida somente para `entity_type = 'match'`. |
| `external_id` | `TEXT` | Não | Identificador externo, mantido como texto. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `competition_id`, `season_id`, `team_id`,
`player_id` e `match_id`; `UNIQUE (source_id, entity_type, external_id)`;
`CHECK` restringindo `entity_type` aos cinco valores acima; CHECK que exige
exatamente uma coluna de entidade preenchida e que ela corresponda a
`entity_type`. As cinco colunas opcionais mantêm FKs convencionais e tornam
impossíveis IDs órfãos. Adicionar um novo tipo exige incluir sua coluna/FK e
ampliar o CHECK. A condição de correspondência pode ser implementada como:

```sql
CHECK (
  (entity_type = 'competition' AND competition_id IS NOT NULL
    AND season_id IS NULL AND team_id IS NULL AND player_id IS NULL AND match_id IS NULL)
  OR (entity_type = 'season' AND competition_id IS NULL AND season_id IS NOT NULL
    AND team_id IS NULL AND player_id IS NULL AND match_id IS NULL)
  OR (entity_type = 'team' AND competition_id IS NULL AND season_id IS NULL
    AND team_id IS NOT NULL AND player_id IS NULL AND match_id IS NULL)
  OR (entity_type = 'player' AND competition_id IS NULL AND season_id IS NULL
    AND team_id IS NULL AND player_id IS NOT NULL AND match_id IS NULL)
  OR (entity_type = 'match' AND competition_id IS NULL AND season_id IS NULL
    AND team_id IS NULL AND player_id IS NULL AND match_id IS NOT NULL)
)
```

Esse CHECK complementa, não substitui, o CHECK de domínio de `entity_type` e
as cinco FKs. A constraint `UNIQUE (source_id, entity_type, external_id)`
impede reutilizar um identificador externo dentro da mesma fonte e tipo; o
mesmo texto pode existir em outra fonte ou tipo, e uma entidade pode ter IDs
externos de várias fontes.

| `entity_type` | Obrigatoriamente preenchida | Obrigatoriamente nulas |
|---|---|---|
| `competition` | `competition_id` | `season_id`, `team_id`, `player_id`, `match_id` |
| `season` | `season_id` | `competition_id`, `team_id`, `player_id`, `match_id` |
| `team` | `team_id` | `competition_id`, `season_id`, `player_id`, `match_id` |
| `player` | `player_id` | `competition_id`, `season_id`, `team_id`, `match_id` |
| `match` | `match_id` | `competition_id`, `season_id`, `team_id`, `player_id` |

**Índices de consulta:** o índice implícito da constraint
`UNIQUE (source_id, entity_type, external_id)` atende ao lookup da API por ID
externo dentro de uma fonte e tipo. Nenhum índice adicional proposto.

## `competitions`

**Finalidade:** competições, como ligas e torneios.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `name` | `TEXT` | Não | Nome fornecido pela fonte. |
| `country` | `TEXT` | Sim | País ou região associado à competição. |
| `gender` | `TEXT` | Sim | Categoria de gênero, se informada pela fonte. |
| `competition_type` | `TEXT` | Sim | Tipo/classificação publicado pela fonte. |
| `competition_youth` | `BOOLEAN` | Sim | Indicador juvenil publicado pela fonte; `NULL` significa desconhecido/não informado. |
| `competition_international` | `BOOLEAN` | Sim | Indicador internacional publicado pela fonte; `NULL` significa desconhecido/não informado. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FK `source_id` e FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`; sem
unicidade por nome.
**Índices de consulta:** nenhum adicional proposto; os casos de consulta
especificados não exigem busca por nome de competição.

## `seasons`

**Finalidade:** temporadas associadas a uma competição, com período opcional.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `competition_id` | `BIGINT` | Não | Competição proprietária (FK `competitions.id`). |
| `label` | `TEXT` | Não | Rótulo de temporada fornecido pela fonte. |
| `start_date` | `DATE` | Sim | Início, quando conhecido. |
| `end_date` | `DATE` | Sim | Término, quando conhecido. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FK `source_id`, FK `competition_id` e FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`;
`UNIQUE (competition_id, label)` e `UNIQUE (competition_id, id)`; o segundo
fornece a chave candidata referenciada pelas FKs compostas em partidas e
métricas de jogador. CHECK de que, quando ambas as datas existirem,
`end_date >= start_date`.
**Índices de consulta:** nenhum adicional proposto; não há consulta de temporada
por rótulo entre os casos de API definidos.

## `teams`

**Finalidade:** cadastro de equipes.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `name` | `TEXT` | Não | Nome de exibição fornecido pela fonte; não identifica unicamente a equipe. |
| `country` | `TEXT` | Sim | País associado, se informado. |
| `gender` | `TEXT` | Sim | Categoria de gênero, se informada pela fonte. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FK `source_id` e FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`; nenhuma
unicidade por nome.
**Índices de consulta:** nenhum adicional proposto; buscas por nome não fazem
parte dos casos de API especificados.

## `players`

**Finalidade:** cadastro de jogadores.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `name` | `TEXT` | Não | Nome de exibição fornecido pela fonte; não identifica unicamente o jogador. |
| `birth_date` | `DATE` | Sim | Data de nascimento, quando disponível. |
| `country` | `TEXT` | Sim | País/nacionalidade, quando informado. |
| `gender` | `TEXT` | Sim | Categoria de gênero, se informada pela fonte. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FK `source_id` e FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`; nenhuma
unicidade por nome.
**Índices de consulta:** nenhum adicional proposto; buscas por nome não fazem
parte dos casos de API especificados.

## `matches`

**Finalidade:** partidas, participantes, início, estado e placar disponível.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `competition_id` | `BIGINT` | Não | Competição (FK `competitions.id` e parte da FK composta para validar a temporada). |
| `season_id` | `BIGINT` | Não | Temporada (parte da FK composta `(competition_id, season_id)` para `seasons(competition_id, id)`). |
| `home_team_id` | `BIGINT` | Não | Equipe mandante (FK `teams.id`). |
| `away_team_id` | `BIGINT` | Não | Equipe visitante (FK `teams.id`). |
| `kickoff` | `TIMESTAMPTZ` | Sim | Horário previsto/real de início; nulo se desconhecido. |
| `home_score` | `SMALLINT` | Sim | Placar do mandante; nulo se não disponível. |
| `away_score` | `SMALLINT` | Sim | Placar do visitante; nulo se não disponível. |
| `status` | `TEXT` | Não | Estado: `scheduled`, `live`, `completed`, `postponed`, `cancelled` ou `abandoned`. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `competition_id`, `home_team_id` e
`away_team_id`; FKs compostas
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)` e
`(competition_id, season_id) -> seasons(competition_id, id)`;
`CHECK (home_team_id <> away_team_id)`; CHECK de status entre os valores
documentados; CHECK de que placares, quando informados, são não negativos.
**Índices de consulta:**

- `ix_matches_season_kickoff_id` em
  `(season_id, kickoff DESC, id DESC)`: lista partidas de uma temporada em ordem
  cronológica e fornece desempate estável pela PK.

## `lineups`

**Finalidade:** associação de cada jogador à equipe e partida, com informações
de escalação.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `match_id` | `BIGINT` | Não | Partida (FK `matches.id`). |
| `team_id` | `BIGINT` | Não | Equipe na partida (FK `teams.id`). |
| `player_id` | `BIGINT` | Não | Jogador (FK `players.id`). |
| `jersey_number` | `SMALLINT` | Sim | Número da camisa, quando fornecido. |
| `starting_position` | `TEXT` | Sim | Posição inicial, conforme a fonte. |
| `is_starter` | `BOOLEAN` | Não | Indica se iniciou a partida. |
| `minutes_played` | `NUMERIC(6,2)` | Sim | Minutos jogados, quando disponíveis. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `match_id`, `team_id` e `player_id`; FK
composta `(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`;
`UNIQUE (match_id, player_id)`; CHECK de que número da camisa e minutos, quando
informados, não são negativos.
**Índices de consulta:** o índice implícito do `UNIQUE (match_id, player_id)`
preserva uma única escalação por jogador/partida e permite localizar jogadores
da escalação de uma partida. Nenhum índice adicional proposto.

## `events`

**Finalidade:** eventos de partida com campos comuns normalizados e payload
original completo. Atributos específicos de tipos de evento permanecem em
`raw`; não são criadas colunas por tipo.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno do evento (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `match_id` | `BIGINT` | Não | Partida (FK `matches.id`). |
| `team_id` | `BIGINT` | Não | Equipe associada (FK `teams.id`). |
| `player_id` | `BIGINT` | Sim | Jogador associado (FK `players.id`), se identificado. |
| `period` | `SMALLINT` | Não | Período da partida informado pela fonte. |
| `minute` | `SMALLINT` | Não | Minuto do evento. |
| `second` | `SMALLINT` | Sim | Segundo dentro do minuto, se disponível. |
| `event_type` | `TEXT` | Não | Tipo normalizado do evento. |
| `location_x` | `NUMERIC(8,3)` | Sim | Coordenada X normalizada, se disponível. |
| `location_y` | `NUMERIC(8,3)` | Sim | Coordenada Y normalizada, se disponível. |
| `possession` | `INTEGER` | Sim | Identificador/ordem de posse, se disponível. |
| `play_pattern` | `TEXT` | Sim | Padrão de jogo associado, se disponível. |
| `raw` | `JSONB` | Não | Objeto completo do evento original. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `match_id`, `team_id` e `player_id`; FK
composta `(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`;
CHECK de `period > 0`, `minute >= 0` e, quando informado,
`second BETWEEN 0 AND 59`.
**Índices de consulta:**

- `ix_events_match_type_time` em
  `(match_id, event_type, period, minute, second, id)`: filtra os eventos por
  partida e tipo e preserva a ordem temporal/estável do resultado.

## `player_match_stats`

**Finalidade:** estatísticas iniciais de um jogador em uma partida. Métrica não
fornecida fica `NULL`, nunca é substituída por zero.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `match_id` | `BIGINT` | Não | Partida (FK `matches.id`). |
| `player_id` | `BIGINT` | Não | Jogador (FK `players.id`). |
| `minutes_played` | `NUMERIC(6,2)` | Sim | Minutos jogados. |
| `goals` | `INTEGER` | Sim | Gols. |
| `assists` | `INTEGER` | Sim | Assistências. |
| `shots` | `INTEGER` | Sim | Finalizações. |
| `passes` | `INTEGER` | Sim | Passes tentados/registrados. |
| `passes_completed` | `INTEGER` | Sim | Passes completos. |
| `defensive_actions` | `INTEGER` | Sim | Ações defensivas no agregado inicial. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `match_id` e `player_id`; FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`;
`UNIQUE (match_id, player_id)`; CHECK de que métricas de contagem, quando
informadas, são não negativas; `passes_completed <= passes` quando ambas
estiverem disponíveis.
**Índices de consulta:**
- `UNIQUE (match_id, player_id)`: integridade de uma linha por jogador/partida e
  acesso dos registros de jogadores da partida.
- `ix_player_match_stats_player_match` em `(player_id, match_id)`: busca das
  estatísticas por jogador; a consulta por temporada associa `match_id` a
  `matches` e filtra `season_id`.

## `team_match_stats`

**Finalidade:** estatísticas iniciais de uma equipe em uma partida. Métrica não
fornecida fica `NULL`, nunca é substituída por zero.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `source_id` | `BIGINT` | Não | Fonte do registro (FK `data_sources.id` e parte da FK composta de proveniência). |
| `ingestion_run_id` | `BIGINT` | Não | Execução da mesma fonte (parte da FK composta `(source_id, ingestion_run_id)` para `data_ingestion_runs(source_id, id)`). |
| `match_id` | `BIGINT` | Não | Partida (FK `matches.id`). |
| `team_id` | `BIGINT` | Não | Equipe (FK `teams.id`). |
| `minutes_played` | `NUMERIC(6,2)` | Sim | Minutos contabilizados para a equipe. |
| `goals` | `INTEGER` | Sim | Gols. |
| `assists` | `INTEGER` | Sim | Assistências. |
| `shots` | `INTEGER` | Sim | Finalizações. |
| `passes` | `INTEGER` | Sim | Passes tentados/registrados. |
| `passes_completed` | `INTEGER` | Sim | Passes completos. |
| `defensive_actions` | `INTEGER` | Sim | Ações defensivas no agregado inicial. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `source_id`, `match_id` e `team_id`; FK composta
`(source_id, ingestion_run_id) -> data_ingestion_runs(source_id, id)`;
`UNIQUE (match_id, team_id)`; CHECK de que métricas de contagem, quando
informadas, são não negativas; `passes_completed <= passes` quando ambas
estiverem disponíveis.
**Índices de consulta:** o índice implícito de `UNIQUE (match_id, team_id)`
assegura uma linha por equipe/partida e permite recuperar estatísticas das
equipes de uma partida. Nenhum índice adicional proposto.

## `player_metrics`

**Finalidade:** métricas derivadas por jogador, temporada e competição, como
valores por 90 minutos ou percentis.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `player_id` | `BIGINT` | Não | Jogador (FK `players.id`). |
| `season_id` | `BIGINT` | Não | Temporada (parte da FK composta `(competition_id, season_id)` para `seasons(competition_id, id)`). |
| `competition_id` | `BIGINT` | Não | Competição (FK `competitions.id` e parte da FK composta para validar a temporada). |
| `model_run_id` | `BIGINT` | Sim | Execução que produziu a métrica (FK `model_runs.id`); nulo para cálculo sem execução registrada. |
| `metric_name` | `TEXT` | Não | Nome/versionamento semântico da métrica. |
| `value` | `NUMERIC` | Não | Valor derivado. |
| `minutes_basis` | `NUMERIC(8,2)` | Não | Minutos usados como base do cálculo. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** FKs `player_id`, `competition_id` e `model_run_id`; FK
composta `(competition_id, season_id) -> seasons(competition_id, id)`;
`CHECK (minutes_basis >= 0)`.
**Índices únicos parciais de integridade (não são constraints `UNIQUE`):**

- `player_metrics_model_run_unique_idx` em
  `(player_id, season_id, competition_id, metric_name, model_run_id)`,
  `WHERE model_run_id IS NOT NULL`.
- `player_metrics_no_model_unique_idx` em
  `(player_id, season_id, competition_id, metric_name)`,
  `WHERE model_run_id IS NULL`.

Os dois índices parciais evitam duplicatas em cada caso e são necessários
porque constraints `UNIQUE` comuns permitem múltiplos `NULL` no PostgreSQL.
**Índices de consulta:** esses índices também atendem à consulta de métricas do
jogador por temporada/competição, distinguindo execuções de modelo quando
existirem.

## `model_runs`

**Finalidade:** registrar versões e resultados de execuções de modelos.

| Coluna | Tipo PostgreSQL | Nulável | Descrição |
|---|---|---:|---|
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não | Identificador interno (PK). |
| `name` | `TEXT` | Não | Nome do modelo ou experimento. |
| `version` | `TEXT` | Não | Versão do modelo/experimento. |
| `parameters` | `JSONB` | Não | Parâmetros usados na execução. |
| `evaluation_metrics` | `JSONB` | Não | Métricas de avaliação produzidas. |
| `run_at` | `TIMESTAMPTZ` | Não | Data/hora da execução. |
| `commit_hash` | `TEXT` | Sim | Hash de commit associado ao código, quando disponível. |
| `created_at` | `TIMESTAMPTZ` | Não | Momento de cadastro; padrão `now()`. |

**Constraints:** PK em `id`; sem FK de commit, pois é uma referência textual ao
código. Sem índice adicional previsto.
**Índices de consulta:** nenhum; não foi especificada consulta da API para
pesquisa de execuções por nome, data ou conteúdo JSON.

## Índices propostos para as consultas de API

Além dos índices criados automaticamente pelas PKs, constraints `UNIQUE` e
chaves candidatas usadas por FKs compostas, os únicos índices de acesso
propostos são:

| Índice | Consulta atendida | Justificativa |
|---|---|---|
| `ix_matches_season_kickoff_id` em `(season_id, kickoff DESC, id DESC)` | Listar partidas por temporada | Filtra pela temporada e entrega a ordenação temporal com desempate estável. |
| `ix_events_match_type_time` em `(match_id, event_type, period, minute, second, id)` | Listar eventos de uma partida e tipo | Usa os filtros de partida e tipo como prefixo e permite ordenação temporal. |
| `ix_player_match_stats_player_match` em `(player_id, match_id)` | Estatísticas de jogador por temporada | Restringe registros do jogador e permite join com `matches` para filtrar a temporada. |
| Índices únicos parciais de `player_metrics` descritos acima | Métricas do jogador por temporada/competição | Fazem cumprir a unicidade e suportam lookup pelas dimensões da consulta. |
| `external_ids UNIQUE (source_id, entity_type, external_id)` | Lookup de identificador externo | Busca por fonte, tipo e ID externo; a unicidade é também regra de integridade. |

Não são propostos índices genéricos para JSONB, colunas de nome ou campos não
associados aos casos reais de consulta especificados.

As chaves candidatas `UNIQUE (competition_id, id)` em `seasons` e
`UNIQUE (source_id, id)` em `data_ingestion_runs` criam índices únicos exigidos
pelo PostgreSQL para referenciar essas combinações em FKs compostas. São
constraints de integridade, não índices de consulta da API.
