# ADR 0002 — Modelagem inicial do banco de dados

- **Status:** Aceito; migrations criadas, sem aplicação confirmada em PostgreSQL
- **Data:** 2026-12-18

## Contexto

A Fase 2 prepara o modelo lógico do PostgreSQL/Supabase antes de implementar
SQL, migrations ou acesso de aplicação. O domínio precisa distinguir entidades
esportivas, dados de partidas/eventos, estatísticas, proveniência e resultados
de modelos. As fontes podem apresentar IDs e atributos em formatos distintos;
eventos devem manter o payload original para preservar atributos ainda não
normalizados.

## Decisão

1. Usar tabelas plurais e nomes de tabela/coluna em inglês `snake_case`.
2. Todas as 14 tabelas usam `BIGINT GENERATED ALWAYS AS IDENTITY` como PK.
3. Registrar fonte e execução de ingestão (`source_id` e `ingestion_run_id`) nas
   tabelas de entidades/fatos: `competitions`, `seasons`, `teams`, `players`,
   `matches`, `lineups`, `events`, `player_match_stats` e `team_match_stats`.
4. Manter identificadores externos em `external_ids`, com `entity_type` e
   colunas FK anuláveis `competition_id`, `season_id`, `team_id`, `player_id` e
   `match_id`. Cada coluna referencia sua tabela; um CHECK exige que exatamente
   uma FK esteja preenchida e corresponda a `entity_type`.
5. Relacionar temporadas a competições. `seasons` declara a chave candidata
   `(competition_id, id)`; `matches` mantém a FK para competição e usa também
   `(competition_id, season_id) -> seasons(competition_id, id)`. A mesma FK
   composta é usada em `player_metrics` para impedir combinações inconsistentes.
   `matches.season_id` é obrigatório; o schema v0 não permite partidas sem
   temporada.
6. Em `data_ingestion_runs`, declarar `UNIQUE (source_id, id)`. Cada tabela com
   proveniência referencia `data_sources` por `source_id` e a execução pela FK
   composta `(source_id, ingestion_run_id) ->
   data_ingestion_runs(source_id, id)`. Assim, o banco exige que a execução
   pertença à fonte informada na própria linha.
7. Manter em `events` somente campos comuns normalizados e o objeto original
   completo em `raw JSONB NOT NULL`. Atributos específicos de um tipo de evento
   não viram colunas nesta versão.
8. Iniciar estatísticas de jogador e equipe com minutos, gols, assistências,
   finalizações, passes, passes completos e ações defensivas. Valores ausentes
   permanecem `NULL`, não zero. Expandir somente com base nos dados reais da
   StatsBomb e nos requisitos validados.
9. Registrar métricas derivadas em `player_metrics`, incluindo dimensões de
   jogador/temporada/competição, nome, valor, base de minutos e execução de
   modelo opcional.
10. Registrar configuração, avaliação, data e commit/hash em `model_runs`.
11. Propor somente índices vinculados às consultas da API já identificadas:
    partidas por temporada, eventos por partida/tipo, estatísticas por
    jogador/temporada e lookup por ID externo.
12. Não modelar tracking; permanece laboratório isolado.
13. Declarar em todas as FKs `ON DELETE NO ACTION ON UPDATE NO ACTION`, sem
    cascatas, para impedir a remoção ou alteração de chaves referenciadas.

O modelo detalhado está em [schema-v0.md](../data-dictionary/schema-v0.md) e o
diagrama em [er-diagram.md](../architecture/er-diagram.md).

## Implementação das migrations

As seis revisões Alembic iniciais implementam este modelo:

1. `0001_sources_runs`: `data_sources` e `data_ingestion_runs`, incluindo a
   chave candidata `(source_id, id)`.
2. `0002_core_entities`: `competitions`, `seasons`, `teams`, `players` e
   `model_runs`, incluindo proveniência e chave candidata de temporadas.
3. `0003_matches`: `matches`, FKs compostas para temporada/competição e fonte/
   execução, checks e nulabilidade obrigatória da temporada.
4. `0004_match_facts`: `external_ids`, `lineups`, `events`,
   `player_match_stats` e `team_match_stats`.
5. `0005_player_metrics`: métricas derivadas e os dois índices únicos parciais.
6. `0006_api_query_indexes`: índices de consulta da API definidos no dicionário.

As revisões seguintes fazem alterações aditivas:

7. `0007_canonical_check_names`: padroniza os nomes de constraints CHECK.
8. `0008_statsbomb_catalog`: adiciona chave estável à fonte, flags do catálogo
   StatsBomb e contadores de inserção, atualização e rejeição. O backfill de
   `source_key` reconhece somente o par exato `provider='StatsBomb'` e
   `name='StatsBomb Open Data'`; registros legados sem mapeamento único abortam
   a migration para resolução explícita.

`apps/backend/app/db/schema.py` mantém a metadata SQLAlchemy usada pelo
Alembic. A configuração requer `DATABASE_URL`; não há credenciais embutidas.
Os testes de integração PostgreSQL usam apenas `TEST_DATABASE_URL` de loopback,
com nome terminado em `_test`, e executam as verificações em schema temporário
transacional. A geração offline de SQL e os testes de metadata não substituem a
aplicação e verificação em um servidor PostgreSQL.

## Resolução técnica dos pontos em aberto

### 1. IDs externos polimórficos

- **Problema:** uma coluna `entity_id` não consegue ter uma FK convencional
  condicional a cinco tabelas, então o banco não impediria IDs órfãos.
- **Solução recomendada:** manter `entity_type` e substituir `entity_id` por
  cinco colunas opcionais com FKs (`competition_id`, `season_id`, `team_id`,
  `player_id`, `match_id`), mais CHECK que exige exatamente a coluna
  correspondente ao tipo.
- **Justificativa:** as FKs e o CHECK são declarativos, verificáveis pelo
  PostgreSQL em cada escrita e sem dependência de trigger ou validação externa.
  Cinco tipos conhecidos justificam a pequena duplicação. A integração de
  novas fontes continua sendo por `source_id`/`external_id`, sem mudar o modelo;
  um novo tipo de entidade exigirá DDL para nova FK e alteração do CHECK.
  Triggers, uma tabela de associação por tipo e um supertipo `entities` foram
  descartados pelas razões descritas em Alternativas.
- **Unicidade:** `UNIQUE (source_id, entity_type, external_id)` evita duplicação
  do mesmo ID dentro de uma fonte e tipo, permitindo valores iguais em tipos ou
  fontes diferentes.

### 2. Competição e temporada

- **Problema:** FKs independentes para `matches.competition_id` e
  `matches.season_id` permitem uma temporada que pertence a outra competição.
- **Solução recomendada:** manter `seasons.competition_id` e declarar
  `UNIQUE (competition_id, id)` em `seasons`. Adicionar em `matches` a FK
  composta `(competition_id, season_id) -> seasons(competition_id, id)`, além
  da FK direta `competition_id -> competitions.id`. Aplicar a mesma FK
  composta a `player_metrics`.
- **Justificativa:** a FK composta verifica a combinação na própria escrita e
  impede inconsistências inclusive em inserções concorrentes, sem trigger.
  `UNIQUE (competition_id, id)` é a chave candidata exigida pelo PostgreSQL
  para ser alvo da FK composta, embora `id` isoladamente já seja PK.
- **Obrigatoriedade:** `matches.season_id` permanece `NOT NULL`, conforme o
  schema v0; partidas sem temporada não são aceitas. Alterar isso exige decisão
  e revisão das regras de associação em outra etapa.

### 3. Fonte e execução de ingestão

- **Problema:** FKs independentes para `source_id` e `ingestion_run_id` aceitam
  uma linha atribuída à fonte A e a uma execução pertencente à fonte B.
- **Solução recomendada:** manter `data_ingestion_runs.source_id` como FK para
  `data_sources`, declarar `UNIQUE (source_id, id)` e, nas nove tabelas com
  proveniência, manter a FK `source_id -> data_sources.id` mais a FK composta
  `(source_id, ingestion_run_id) ->
  data_ingestion_runs(source_id, id)`.
- **Justificativa:** a execução passa a ser vinculada à mesma fonte registrada
  no fato/entidade, garantido pelo PostgreSQL. A chave candidata composta em
  `data_ingestion_runs` é o alvo necessário para a constraint. Isso preserva
  IDs internos independentes e permite que cada nova fonte tenha suas próprias
  execuções e IDs externos.

### 4. Exclusão e atualização de registros referenciados

- **Problema:** deixar as ações referenciais implícitas pode levar a migrations
  com políticas distintas entre relações ou a exclusões em cascata indesejadas.
- **Solução recomendada:** declarar `ON DELETE NO ACTION ON UPDATE NO ACTION`
  em todas as FKs, simples e compostas.
- **Justificativa:** o PostgreSQL rejeita a remoção/alteração de uma chave
  enquanto houver dependentes, preservando entidades, fatos e proveniência.
  Remoções devem ser explícitas e ordenadas; nenhuma relação apaga dados em
  cascata.

### 5. Unicidade de métricas com execução opcional

- **Problema:** `UNIQUE` parcial não pode ser declarada como constraint de
  tabela no PostgreSQL; além disso, uma única constraint comum não impediria
  duplicatas quando `model_run_id` é nulo.
- **Solução recomendada:** criar dois índices únicos parciais em
  `player_metrics`: um com `model_run_id` não nulo, incluindo essa coluna na
  chave, e outro com `model_run_id IS NULL`, sem ela.
- **Justificativa:** os índices parciais são suportados pelo PostgreSQL e
  garantem unicidade nos dois casos sem alterar a nulabilidade definida para
  `model_run_id`.

## Alternativas descartadas

- **UUID como PK:** descartado porque a decisão do projeto é usar identity
  `BIGINT` em todas as tabelas.
- **Nome de jogador/equipe como chave ou único:** descartado; nomes mudam, podem
  repetir e não identificam entidades.
- **Colunas para atributos de cada evento:** descartadas nesta versão; criariam
  acoplamento ao esquema específico da fonte e colunas esparsas. `raw JSONB`
  preserva o original sem perder campos.
- **Uma tabela de estatísticas com JSONB:** descartada para o conjunto inicial;
  colunas numéricas tipadas permitem ausência explícita com `NULL` e consultas
  relacionais previsíveis.
- **FK polimórfica por trigger:** tecnicamente possível, mas exige lógica
  procedural para validar inserts/updates e impedir exclusões órfãs em cada
  tabela; aumenta o acoplamento, a superfície de testes e a manutenção.
- **Tabela de associação separada por tipo de entidade:** preservaria FKs
  convencionais, mas duplicaria o formato e as consultas de lookup em cinco
  tabelas.
- **Registro central `entities` com tabelas de subtipo:** facilita acrescentar
  novos tipos, mas exige identidade compartilhada entre registro e subtipo,
  alteração do esquema das entidades atuais e uma tabela adicional. É
  desproporcional para os cinco tipos já definidos nesta fase.
- **Modelagem de tracking:** explicitamente fora desta entrega.
- **Índices especulativos ou sobre todas as FKs:** descartados; serão avaliados
  quando existirem consultas reais e medições.

## Consequências

- IDs internos são simples e compactos; IDs externos podem coexistir sem
  contaminar as PKs.
- `external_ids` tem FKs nativas e não aceita IDs internos órfãos. Um novo tipo
  de entidade exige adicionar uma coluna/FK e ampliar o CHECK; esse custo
  explícito foi aceito para manter um único contrato de lookup sem triggers nem
  tabela adicional.
- As FKs compostas fazem a consistência competição-temporada e fonte-execução
  ser verificada pelo PostgreSQL, não depender de validação de pipeline.
- As chaves candidatas `UNIQUE (competition_id, id)` em `seasons` e
  `UNIQUE (source_id, id)` em `data_ingestion_runs` são necessárias como alvos
  das FKs compostas, embora os IDs já sejam PKs.
- O vínculo de ingestão em entidades/fatos dá proveniência auditável, mas
  aumenta as FKs obrigatórias no carregamento.
- A política referencial sem cascata exige que dependentes sejam removidos ou
  tratados antes de excluir um registro pai.
- Estatísticas ausentes não são confundidas com observações de valor zero.
- `raw JSONB` preserva os dados originais, mas requer disciplina para promover
  novos atributos comuns somente após validação.
- A unicidade com `model_run_id` opcional requer dois índices únicos parciais
  (não constraints `UNIQUE` parciais, que o PostgreSQL não oferece), pois a
  unicidade padrão permite múltiplos `NULL`.

## Pontos em aberto

- Definir se uma execução de ingestão pode alterar registros gravados por outra
  fonte; não há regra de precedência/merge nesta entrega.
- Definir a política de retenção e atualização de execuções, eventos e
  snapshots de estatísticas.
- Especificar a lista canônica de status de partidas e ingestões em conjunto com
  os dados reais das fontes.
- Refinar nomes/definições de métricas após inspeção autorizada dos dados reais;
  nenhuma importação está incluída nesta entrega.
- Decidir a estratégia futura de exclusão/arquivamento das entidades
  referenciadas.

## Decisões tecnicamente problemáticas ou com ressalvas

- Não há ressalva de integridade conhecida para os três pontos tratados: as
  relações são representadas por FKs convencionais ou compostas e por CHECKs.
- A manutenção de `external_ids` cresce com o número de tipos suportados, pois
  cada novo tipo requer DDL. Com os cinco tipos atuais, o custo é explícito e
  menor do que manter triggers ou migrar as PKs para um supertipo. Reavaliar
  somente se o domínio passar a exigir muitos tipos novos.

## Checklist de completude

- [x] As 14 tabelas obrigatórias estão presentes.
- [x] Toda FK física documentada aparece no diagrama.
- [x] Toda tabela tem PK `BIGINT GENERATED ALWAYS AS IDENTITY`.
- [x] Toda tabela de entidade/fato indicada tem `source_id` e
      `ingestion_run_id`.
- [x] Cada ID de entidade em `external_ids` é protegido por FK convencional e
      CHECK de correspondência com `entity_type`.
- [x] Partida e métrica usam FK composta para temporada/competição consistentes.
- [x] Proveniência usa FK composta para impedir fonte diferente da execução.
- [x] Todas as FKs têm ações `ON DELETE` e `ON UPDATE` explícitas e sem cascata.
- [x] O schema v0 declara `matches.season_id NOT NULL`; partidas sem temporada
      não são permitidas.
- [x] Índices parciais únicos de `player_metrics` estão identificados como
      índices, não como constraints.
- [x] Tracking, código de aplicação e importação de dados não foram incluídos.
- [x] As seis migrations e os testes automatizados foram criados sem alterar o
      modelo aprovado.
- [ ] Aplicar upgrade/downgrade e validar constraints em PostgreSQL de
      desenvolvimento; depende de um servidor de teste disponível.
