# ENTRELINHAS - Football Intelligence

Monorepo para análise de futebol baseada em dados.

## Estrutura

- `apps/frontend`: interface web Next.js.
- `apps/backend`: API Python com FastAPI.
- `pipelines`: preparação e processamento de dados.
- `data_science`: análises e experimentos.
- `ml`: treinamento e serviços de machine learning.
- `docs`: documentação técnica e de produto.
- `infra`: infraestrutura e automação.
- `data`: diretórios reservados para dados locais.
- `models`: diretórios reservados para artefatos de modelos.

Esta primeira fase contém apenas a estrutura inicial. Não inclui banco de dados,
dados simulados, integrações externas ou funcionalidades de negócio.

## Pré-requisitos

- Node.js 20 ou superior
- npm
- Python 3.12 ou 3.13 recomendado

## Frontend

```powershell
cd apps/frontend
npm install
npm run dev
```

A aplicação fica disponível em `http://localhost:3000`.

## Backend

```powershell
cd apps/backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e .
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

A API fica disponível em `http://127.0.0.1:8000`, e a documentação em
`http://127.0.0.1:8000/docs`.
