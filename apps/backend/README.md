# ENTRELINHAS Backend

API inicial construída com Python e FastAPI.

## Banco de dados e migrations

As migrations usam Alembic e SQLAlchemy. A URL é lida de `DATABASE_URL`; o
Alembic carrega essa variável do `.env` na raiz do repositório, sem sobrescrever
uma variável já definida no processo. Copie `.env.example` para `.env` e
preencha `DATABASE_URL` com a URL copiada do painel do projeto Supabase. O
formato esperado é:

```text
postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require
```

Use os valores de host, porta, usuário e banco fornecidos pelo Supabase.
Caracteres especiais na senha devem estar codificados para URL. Antes de
executar uma migration, confirme que o host corresponde ao projeto Supabase e
que não há um `DATABASE_URL` antigo definido no PowerShell; para usar o arquivo
`.env` como fonte:

```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
```

Não execute migrations até que a URL real tenha sido preenchida e o destino
confirmado. O comando de upgrade, quando autorizado, é:

```powershell
python -m alembic -c alembic.ini upgrade head
```

O comando `downgrade base` remove as tabelas gerenciadas por estas migrations;
não o use no projeto Supabase. Para conferir SQL sem estabelecer conexão, use:

```powershell
python -m alembic -c alembic.ini upgrade head --sql
```

## Testes de integração PostgreSQL (Windows)

O ambiente de teste dedicado usa Docker Compose, cria somente o banco
`entrelinhas_test`, publica a porta apenas em `127.0.0.1` e não monta volumes.
O diretório de dados do PostgreSQL usa somente `tmpfs`, sem persistência em
disco. Assim, não reutiliza nem sobrescreve dados de outros projetos e
`docker compose down` descarta os dados temporários.

Instale o Docker Desktop para Windows, inicie-o e aguarde o mecanismo ficar
disponível. Em um novo PowerShell, confirme a instalação:

```powershell
docker version
docker compose version
```

Na raiz do repositório, defina as variáveis do container e inicie o serviço:

```powershell
$env:TEST_POSTGRES_USER = "entrelinhas_test"
$securePassword = Read-Host "Senha local exclusiva para testes" -AsSecureString
$env:TEST_POSTGRES_PASSWORD = (New-Object System.Net.NetworkCredential("", $securePassword)).Password
$env:TEST_POSTGRES_PORT = "55432"

docker compose -f infra\compose.postgres-test.yml up -d --wait
docker compose -f infra\compose.postgres-test.yml ps
docker compose -f infra\compose.postgres-test.yml exec -T postgres-test psql -U $env:TEST_POSTGRES_USER -d entrelinhas_test -Atc "SELECT current_database();"
```

Confirme que `docker compose ps` mostra o serviço saudável e que a consulta
retorna `entrelinhas_test`. Só então configure a URL de teste na mesma sessão
do PowerShell. A senha é codificada para URL sem ser escrita no código ou
exibida:

```powershell
$escapedPassword = [Uri]::EscapeDataString($env:TEST_POSTGRES_PASSWORD)
$env:TEST_DATABASE_URL = "postgresql+psycopg://$($env:TEST_POSTGRES_USER):$escapedPassword@127.0.0.1:$($env:TEST_POSTGRES_PORT)/entrelinhas_test"
Remove-Variable escapedPassword
```

Com o container confirmado como saudável pelo `docker compose ps`, execute os
testes a partir da raiz:

```powershell
Push-Location apps\backend
python -m pytest tests\integration\test_postgres_migrations.py
Pop-Location
```

O fixture valida que a URL usa `psycopg`, loopback e um banco terminado em
`_test`. Ele cria um schema aleatório, aplica e testa as migrations usando a
mesma conexão e transação externa, com `search_path` local ao schema; ao final,
o rollback remove o schema, as migrations e os dados de teste.

Para encerrar e remover somente este ambiente:

```powershell
docker compose -f infra\compose.postgres-test.yml down
Remove-Item Env:TEST_DATABASE_URL, Env:TEST_POSTGRES_USER, Env:TEST_POSTGRES_PASSWORD, Env:TEST_POSTGRES_PORT -ErrorAction SilentlyContinue
```

Não use `docker compose down -v`: esta configuração não cria volumes.

## Desenvolvimento local

Os comandos abaixo são independentes do ambiente de testes PostgreSQL e usam
`DATABASE_URL`; mantenha-a apontada somente para um banco local descartável.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m alembic -c alembic.ini upgrade head
python -m pytest
```

O endpoint `GET /health` serve como verificação inicial da configuração.

## Camada de acesso ao banco

A aplicação e o Alembic compartilham a leitura e validação de `DATABASE_URL` em
`app.db.config`. O valor é carregado do `.env` da raiz apenas quando não está
definido no ambiente do processo. Não registre a URL nem a envie ao frontend.

O engine PostgreSQL é criado sob demanda por `app.db.engine.get_engine()`, com
pool limitado, verificação de conexões e parâmetros SQL ocultos em logs. A
fábrica `app.db.session.get_session_factory()` atende rotinas de ingestão; em
rotas FastAPI, use `Depends(get_db_session)`. A dependência fecha a sessão, mas
não confirma transações automaticamente. Controle gravações explicitamente com
`with session.begin():`.

O pool é criado sob demanda e encerrado no shutdown da aplicação. Os limites
configurados são por processo; ajuste-os considerando o número de workers e o
limite de conexões do PostgreSQL/Supavisor.

O schema existente usa SQLAlchemy Core (`MetaData` e `Table`), não classes ORM
declarativas. Os repositórios devem receber as tabelas de `app.db.schema` para
evitar duplicar a modelagem aprovada. `TableRepository` fornece operações
básicas sem confirmar transações; regras de negócio e transações pertencem aos
serviços chamadores. O driver e a sessão são síncronos, então mantenha operações
de banco em rotas síncronas ou mova a camada inteira para async antes de usá-la
em rotas `async`.
