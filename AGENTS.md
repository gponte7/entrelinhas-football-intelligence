# Regras permanentes do projeto ENTRELINHAS

## Objetivo

Construir uma plataforma de inteligência de dados de futebol de forma incremental,
reprodutível e separando claramente frontend, backend, dados e infraestrutura.

## Regras de implementação

- Trabalhar em etapas pequenas e verificáveis.
- Não implementar funcionalidades de negócio nesta fase inicial.
- Não criar dashboards fictícios ou dados simulados.
- Não criar banco de dados sem uma solicitação explícita.
- Não configurar integrações externas desnecessárias.
- Não iniciar importação de dados da StatsBomb sem instrução explícita.
- Preferir APIs tipadas, validações explícitas e configurações por variáveis de ambiente.
- Não versionar segredos, dados brutos ou artefatos de modelos.
- Manter documentação e configuração alinhadas com o código.

## Estrutura

- `apps/frontend`: aplicação web.
- `apps/backend`: API.
- `pipelines`: ingestão e transformação de dados.
- `data_science`: notebooks e análises exploratórias.
- `ml`: experimentos e artefatos de machine learning.
- `docs`: documentação.
- `infra`: infraestrutura como código.
- `data`: dados locais não versionados.
- `models`: modelos locais não versionados.

## Convenções

- Frontend: Next.js, React, TypeScript e Tailwind CSS.
- Backend: Python e FastAPI.
- Usar nomes em inglês para código e comandos.
- Manter linguagem do usuário em português apenas em documentação voltada ao produto.
