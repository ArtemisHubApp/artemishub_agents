# Endpoints de faixa salarial para a tela Salários & Mercado: plano

> **Para agentes:** use superpowers:executing-plans. Passos em checkbox.

**Issue:** #103 (S2, R2: contrato novo com o backend). **Spec:** `artemishub_frontend/docs/superpowers/specs/2026-12-04-salarios-e-mercado-design.md` (seção "Fluxo e contrato"). Backend: artemishub_backend#44.

**Objetivo:** expor a consulta à RAIS agregada, que hoje só o grafo usa, em duas rotas somente leitura da API dos agents.

## Restrições

- Mesmo token de serviço do `POST /v1/responder`; sem token, 401.
- Nada de salário da usuária: as rotas não aceitam esse parâmetro.
- Recorte abaixo de `N_MINIMO` (30 vínculos) nunca aparece; isso já é garantido pelos agregados.
- Contrato em `contratos/mercado.v1.schema.json`, cópia idêntica do backend.

## Tarefa 1: contrato e rotas

**Arquivos:** `contratos/mercado.v1.schema.json` (novo), `src/agentes/adapters/api.py`, `tests/agentes/test_api_mercado.py` (novo).

- `criar_app(..., mercado: ConsultaSalarial | None = None)`; `montar_app` passa a mesma `ConsultaRais` do grafo.
- `GET /v1/mercado/ocupacoes?termo=` → `{"ocupacoes": [{cbo, cbo_nome, cbo_familia, cbo_familia_nome}]}` (até 5). `termo` com 2 a 60 caracteres, senão 422.
- `GET /v1/mercado/faixa?cbo_familia=&uf=` → a saída de `salarios.consultar` sem `salario_informado`. `cbo_familia` com 4 dígitos e `uf` entre as 27 UFs ou `BR`, senão 422.
- Sem `mercado` montado: 503.

- [ ] Testes: 401 sem token; ocupações dentro do contrato; faixa dentro do contrato com a tabela real (2124 / BA); UF que cai para o Brasil traz o aviso; família desconhecida → `suficiente: false`; validação 422; 503 sem consulta.
- [ ] Rodar e ver falhar; implementar; rodar `uv run pytest -q`.
- [ ] README (seção da API) e `docs/multiagentes.md`.
