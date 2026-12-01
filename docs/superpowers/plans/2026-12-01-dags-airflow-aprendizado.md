# DAGs de Airflow para aprendizado (ambiente local + `dag_rais`) — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ])` syntax for tracking.

**Goal:** Criar um ambiente local isolado de Apache Airflow 3.4.0 em `pipelines/` dentro de `artemishub_agents` e implementar a primeira DAG fina (`dag_rais`) com `Param` `ano`, *dynamic task mapping* por região e `Asset` de saída, 100% testável offline com dados sintéticos gerados por código.

**Architecture:** `pipelines/` é um projeto `uv` independente (`pipelines/pyproject.toml` + `pipelines/uv.lock`) que funciona como adapter de entrada (ADR-010): `pipelines/dags/dag_rais.py` apenas orquestra as funções existentes em `src/rais_dataset.py`, `src/rais_brasil.py` e `src/salarios.py`, mantendo `src/` e o ambiente principal do `agents` completamente desacoplados do Airflow. Testes de DAG vivem em `pipelines/tests/` (fora de `tests/` da raiz) para não quebrar o `pytest` principal.

**Tech Stack:** Python 3.12, `uv`, `apache-airflow==3.4.0` (com `constraints-3.4.0/constraints-3.12.txt`), `pandas`, `pyarrow`, `pytest`, `ruff`.

**Spec:** `docs/superpowers/specs/2026-12-01-dags-airflow-aprendizado-design.md`

---

## Global Constraints

- **Versão do Airflow:** `apache-airflow==3.4.0` com constraints file oficial `https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt` e `requires-python = ">=3.12,<3.13"` em `pipelines/pyproject.toml`.
- **Isolamento:** não adicionar Airflow ao `pyproject.toml` / `uv.lock` da raiz; `uv run pytest -q` na raiz precisa continuar passando sem Airflow instalado.
- **Sem risco de confusão/shadowing:** a pasta do projeto Airflow chama-se `pipelines/` (em vez de `airflow/` na raiz, evitando confusão e risco de shadowing caso alguém crie `airflow/__init__.py`).
- **Portabilidade:** zero caminhos absolutos e zero links simbólicos; resolver caminhos relativos à raiz do repositório (`Path(__file__).resolve().parents[2]` a partir de `pipelines/dags/dag_rais.py`).
- **Sem Docker/compose nem CI de DAGs neste PR** (adiados para issues futuras) e **sem criar `artemishub_agents/AGENTS.md`** (documentar no `README.md`).
- **Offline e LGPD:** zero rede nos testes, zero dados pessoais reais, sem `dvc pull`/`dvc push`, sem credenciais nem `.env`.
- **Sem `Param` só para testes:** a `dag_rais` usa `N_MINIMO = 30` real de `src/salarios.py`; o gerador sintético produz ≥ 30 linhas por recorte.
- **Critério de aprendizado da `dag_rais`:** `Param` `ano` (int, default `2025`), *dynamic task mapping* (`.expand(regiao=...)`) sobre as 6 regiões da RAIS e `outlets=[Asset("artemis://rais/agregados")]` via API do Airflow 3 (`airflow.sdk`).

## Review Focus

1. **Entrada vazia ou faltando regiões:** se `entrada_dir` não existir ou faltar alguma das 6 regiões de `REGIOES`, `listar_regioes` falha explicitamente com `FileNotFoundError` listando o que falta (nunca passa lista vazia para `.expand(...)`). Coberto em `Task 3`.
2. **`Param` `ano` diferente de `2025`:** rodar a DAG com `ano=2024` gera `rais_stem_2024_*.parquet`, `salarios_rais_2024.csv` e coluna `ano == 2024`, sem nenhum `2025` hardcoded. Coberto em `Task 3`.
3. **Independência de `cwd`:** caminhos relativos em `entrada_dir` e `saida_dir` funcionam tanto rodando da raiz do repo quanto de dentro de `pipelines/`, sempre ancorados na raiz do repo (e caminhos absolutos de `tmp_path` nos testes também funcionam). Coberto em `Task 3`.
4. **Proteção de `data/agregados/` e independência de `data/raw/cbo/`:** executar a `dag_rais` sobre entrada sintética nunca exige `data/raw/cbo/` e nunca modifica `data/agregados/salarios_rais_2025.csv` versionado no Git. Coberto em `Task 2` e `Task 3`.
5. **Isolamento do ambiente principal e lint:** `uv run pytest -q` na raiz ignora `pipelines/tests/` e passa sem Airflow; `uv run ruff check .` passa sem erros sobre `src/`, `tests/` e `pipelines/`. Coberto em `Task 1` e `Task 4`.

---

## File Structure

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `.gitignore` | Modify | Ignorar `.airflow/`, `data/airflow_local/` e `pipelines/.venv/`. |
| `pipelines/pyproject.toml` | Create | Projeto `uv` isolado para Airflow 3.4.0 (Python 3.12) com `constraints-3.12.txt`, `pandas`, `pyarrow` e `pytest` em dev. |
| `pipelines/uv.lock` | Create | Lockfile travado gerado por `uv lock --project pipelines`. |
| `src/rais_dataset.py` | Modify | Parametrizar `cbo_ocupacao` e `cbo_familia` (opcionais, defaults preservados) em `nomes_cbo()` e `construir()`. |
| `tests/test_rais_dataset.py` | Modify | Teste unitário provando que `construir()` funciona com CSVs de CBO parametrizados sem `data/raw/cbo/`. |
| `pipelines/fixtures_rais.py` | Create | Gerador determinístico de 6 CSVs regionais da RAIS + 2 CSVs de CBO sintéticos (≥ 30 linhas/recorte por sexo, sem dados reais), com CLI simples para uso local. |
| `pipelines/dags/dag_rais.py` | Create | DAG fina `dag_rais` (Airflow 3 `airflow.sdk`): `listar_regioes` → `processar_regiao.expand(regiao=...)` → `juntar_brasil` → `gerar_agregados` → `validar_saida` (`Asset`). |
| `pipelines/tests/test_dag_rais.py` | Create | Testes de `DagBag`, topologia/params/mapping/`Asset`, erro com entrada incompleta e execução ponta a ponta com `ano=2024` e `n_minimo=30`. |
| `README.md` | Modify | Documentar `pipelines/`, comandos locais (`uv` em macOS/Linux e WSL2 no Windows), geração de entrada sintética, `airflow dags test` / `airflow standalone` e `uv run --project pipelines pytest`. |

---

### Task 1: Ambiente `uv` isolado do Airflow 3.4.0 em `pipelines/` e `.gitignore`

**Files:**
- Modify: `.gitignore`
- Create: `pipelines/pyproject.toml`
- Create: `pipelines/uv.lock`

**Interfaces:**
- Produces: ambiente `uv` travado em `pipelines/` com Python 3.12, `apache-airflow==3.4.0`, `pandas`, `pyarrow` e `pytest` (`dev`), com `pythonpath = ["..", "."]` e `testpaths = ["tests"]`.

- [ ] **Step 1: Atualizar `.gitignore` para artefatos locais do Airflow**

Adicionar ao final de `.gitignore`:
```gitignore
# Ambiente local de aprendizado do Airflow (pipelines/)
.airflow/
data/airflow_local/
pipelines/.venv/
```

- [ ] **Step 2: Criar `pipelines/pyproject.toml`**

Criar `pipelines/pyproject.toml` com:
- `name = "artemishub-agents-pipelines"`, `version = "0.1.0"`, `requires-python = ">=3.12,<3.13"`
- `dependencies`: `apache-airflow==3.4.0`, `pandas`, `pyarrow`
- `[dependency-groups] dev`: `pytest>=8.0`
- `[tool.uv]`: `package = false` e `constraint-dependencies` (ou lock gerado via `--constraint`) apontando para o constraints file oficial `https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt` (verificar se `uv lock --project pipelines` aceita constraints por URL ou se salvamos as versões travadas diretamente no `pipelines/uv.lock` passando `--constraint` — documentar o comando exato no `README.md`).
- `[tool.pytest.ini_options]`: `pythonpath = ["..", "."]` e `testpaths = ["tests"]`.

- [ ] **Step 3: Gerar `pipelines/uv.lock` e sincronizar o ambiente isolado**

Run:
```bash
uv lock --project pipelines
uv sync --project pipelines --locked --dev
```
*(Se o `uv` não suportar URL direta em `constraint-dependencies` no `pyproject.toml`, passar o arquivo baixado temporariamente via `uv lock --project pipelines --constraint ...` e conferir `uv sync --project pipelines --locked --dev`.)*
Expected: resolução limpa sem erros de conflito; `pipelines/uv.lock` criado.

- [ ] **Step 4: Validar imports sem shadowing e compatibilidade com `src/` e ambiente raiz**

Run:
```bash
uv run --project pipelines python -c "from airflow.sdk import Asset, Param, dag, task; import pandas, pyarrow; from src.rais_brasil import REGIOES; print('OK:', pandas.__version__, pyarrow.__version__, len(REGIOES))"
uv run pytest -q
uv run ruff check .
```
Expected:
- primeiro comando imprime `OK: <pandas> <pyarrow> 6` (prova zero shadowing de `airflow` e importação de `src.*`);
- `uv run pytest -q` (raiz, sem Airflow) passa 100%;
- `uv run ruff check .` sai com código `0`.

- [ ] **Step 5: Commit (incluindo a spec aprovada e este plano)**

```bash
git add docs/superpowers/specs/2026-12-01-dags-airflow-aprendizado-design.md docs/superpowers/plans/2026-12-01-dags-airflow-aprendizado.md .gitignore pipelines/pyproject.toml pipelines/uv.lock
git commit -m "chore: adiciona spec, plano e ambiente uv isolado do Airflow em pipelines/"
```

---

### Task 2: Parametrizar caminhos de CBO em `src/rais_dataset.py` (TDD)

**Files:**
- Modify: `src/rais_dataset.py:136-233`
- Test: `tests/test_rais_dataset.py`

**Interfaces:**
- Consumes: `src.rais_dataset.COLUNAS`, `src.rais_dataset.construir`, `src.rais_dataset.nomes_cbo`
- Produces:
  - `nomes_cbo(ocupacao=CBO_OCUPACAO, familia=CBO_FAMILIA) -> tuple[dict[str, str], dict[str, str]]`
  - `construir(arquivo, ano, saida_dir=SAIDA, tamanho_bloco=500_000, cbo_ocupacao=CBO_OCUPACAO, cbo_familia=CBO_FAMILIA) -> tuple[Path, dict]`

- [ ] **Step 1: Escrever o teste que falha em `tests/test_rais_dataset.py`**

Adicionar teste `test_construir_aceita_cbo_personalizado_sem_data_raw(tmp_path)`:
- Grava em `tmp_path`:
  - `RAIS_VINC_PUB_CENTRO_OESTE.COMT` com 2 linhas (usando `PADRAO`, CBO `212405`, uma válida e uma descartada).
  - `cbo2002-ocupacao.csv` (`CODIGO;TITULO` em `latin-1`, linha `212405;Analista de desenvolvimento de sistemas`).
  - `cbo2002-familia.csv` (`CODIGO;TITULO` em `latin-1`, linha `2124;Analistas de tecnologia da informacao`).
- Chama `construir(arquivo, 2024, saida_dir=tmp_path / "out", cbo_ocupacao=..., cbo_familia=...)`.
- Asserts:
  - `destino == tmp_path / "out" / "rais_stem_2024_centro_oeste.parquet"` e `destino.exists()` e `destino.with_suffix(".json").exists()`;
  - `relatorio["ano"] == 2024`, `relatorio["regiao"] == "centro_oeste"`, `relatorio["linhas_finais"] == 1`;
  - `df = pd.read_parquet(destino)` tem `cbo_nome == "Analista de desenvolvimento de sistemas"` e `cbo_familia_nome == "Analistas de tecnologia da informacao"`.

- [ ] **Step 2: Rodar o teste e verificar que falha (RED)**

Run: `uv run pytest tests/test_rais_dataset.py::test_construir_aceita_cbo_personalizado_sem_data_raw -v`
Expected: FAIL (`TypeError: construir() got an unexpected keyword argument 'cbo_ocupacao'`).

- [ ] **Step 3: Implementar os parâmetros opcionais em `src/rais_dataset.py`**

Alterar apenas as assinaturas e chamadas internas:
- `def nomes_cbo(ocupacao=CBO_OCUPACAO, familia=CBO_FAMILIA):` lendo `ocupacao` e `familia`.
- `def construir(arquivo, ano, saida_dir=SAIDA, tamanho_bloco=500_000, cbo_ocupacao=CBO_OCUPACAO, cbo_familia=CBO_FAMILIA):` chamando `nomes_cbo(cbo_ocupacao, cbo_familia)`.

- [ ] **Step 4: Rodar a suíte completa do `agents` e ruff (GREEN)**

Run:
```bash
uv run pytest -q
uv run ruff check src/rais_dataset.py tests/test_rais_dataset.py
```
Expected: todos os testes da suíte principal passam sem avisos; ruff sai com código `0`.

- [ ] **Step 5: Commit**

```bash
git add src/rais_dataset.py tests/test_rais_dataset.py
git commit -m "refactor: parametriza caminhos de CBO em src.rais_dataset.construir"
```

---

### Task 3: Gerador sintético (`pipelines/fixtures_rais.py`) e `dag_rais` (`pipelines/dags/dag_rais.py`) via TDD

**Files:**
- Create: `pipelines/tests/test_dag_rais.py`
- Create: `pipelines/fixtures_rais.py`
- Create: `pipelines/dags/dag_rais.py`

**Interfaces:**
- Consumes:
  - `src.rais_dataset.COLUNAS`, `src.rais_dataset.construir`
  - `src.rais_brasil.REGIOES`, `src.rais_brasil.juntar`
  - `src.salarios.N_MINIMO`, `src.salarios.gerar`, `src.salarios.carregar_tabela`, `src.salarios.consultar`
- Produces:
  - `pipelines/fixtures_rais.py`:
    - `CBO_OCUPACAO_NOME = "cbo2002-ocupacao.csv"`, `CBO_FAMILIA_NOME = "cbo2002-familia.csv"`
    - `gerar_entrada_sintetica(destino: Path, linhas_por_sexo: int = 30) -> Path` (cria os 6 arquivos `RAIS_VINC_PUB_<REGIAO_UPPER>.COMT` + 2 CSVs de CBO em `destino`, com ≥ 30 registros femininos e ≥ 30 masculinos por região em família STEM real `2124`, municípios válidos por região — `AM/130260`, `BA/292740`, `DF/530010`, `MG/310620`, `SP/355030`, `RS/431490` — zero dados pessoais reais)
    - `main()` CLI (`uv run --project pipelines python -m pipelines.fixtures_rais --destino data/airflow_local/entrada`)
  - `pipelines/dags/dag_rais.py`:
    - `ASSET_RAIS_AGREGADOS = Asset("artemis://rais/agregados")`
    - `DAG` com `dag_id="dag_rais"`, `schedule=None`, `catchup=False`, `params={"ano": Param(2025, type="integer"), "entrada_dir": Param("data/airflow_local/entrada", type="string"), "saida_dir": Param("data/airflow_local/saida", type="string")}`
    - Cadeia de tarefas (`@task`): `listar_regioes` → `processar_regiao.expand(regiao=regioes)` → `juntar_brasil` → `gerar_agregados` → `validar_saida` (`outlets=[ASSET_RAIS_AGREGADOS]`).

- [ ] **Step 1: Escrever a suíte de testes que falha em `pipelines/tests/test_dag_rais.py`**

Criar `pipelines/tests/test_dag_rais.py` com 5 testes objetivos cobrindo a spec e todo o Review Focus:
1. `test_gerar_entrada_sintetica_cria_seis_regioes_e_cbo_com_minimo_30_por_recorte(tmp_path)`:
   - Chama `gerar_entrada_sintetica(tmp_path)`.
   - Confirma que existem os 6 arquivos `RAIS_VINC_PUB_<REGIAO.upper()>.COMT` para todas as regiões em `REGIOES`, `cbo2002-ocupacao.csv` e `cbo2002-familia.csv`, e que cada CSV regional tem ≥ 60 linhas (≥ 30 por sexo).
2. `test_dagbag_carrega_dag_rais_sem_erros()`:
   - Carrega `DagBag(dag_folder=str(REPO_ROOT / "pipelines" / "dags"), include_examples=False)`.
   - Asserts: `dagbag.import_errors == {}` e `"dag_rais" in dagbag.dags`.
3. `test_dag_rais_define_ordem_param_ano_mapping_e_asset()`:
   - Carrega `dag = dagbag.dags["dag_rais"]`.
   - Verifica `dag.params["ano"] == 2025`.
   - Verifica ordem das tarefas: `listar_regioes` → `processar_regiao` → `juntar_brasil` → `gerar_agregados` → `validar_saida`.
   - Verifica que `processar_regiao` é um `MappedOperator` (dynamic task mapping).
   - Verifica que `validar_saida.outlets` contém `Asset("artemis://rais/agregados")`.
4. `test_dag_rais_falha_quando_entrada_vazia_ou_incompleta(tmp_path)`:
   - Passa um diretório vazio em `entrada_dir` para `listar_regioes` (ou `dag.test(run_conf=...)`) e verifica que falha com `FileNotFoundError` explícito (não passa lista vazia ao mapping).
5. `test_dag_rais_executa_ponta_a_ponta_com_ano_parametrizado_e_n_minimo_30(tmp_path)`:
   - Gera entrada sintética em `entrada = tmp_path / "entrada"` e define `saida = tmp_path / "saida"`.
   - Salva o hash/conteúdo de `data/agregados/salarios_rais_2025.csv` antes da execução.
   - Executa `dag.test(run_conf={"ano": 2024, "entrada_dir": str(entrada), "saida_dir": str(saida)})` com `AIRFLOW_HOME` isolado em `tmp_path / "airflow_home"` (ou DB em `tmp_path`).
   - Asserts:
     - estado final da DagRun é `"success"`;
     - todos os 6 Parquets regionais `rais_stem_2024_<r>.parquet` e `rais_stem_2024_brasil.parquet` existem em `saida / "processed"`;
     - `saida / "agregados" / "salarios_rais_2024.csv"` e `ocupacoes_cbo.csv` existem;
     - `tabela = carregar_tabela(2024, caminho=saida / "agregados" / "salarios_rais_2024.csv")` tem `(tabela["ano"] == 2024).all()` e `(tabela["n"] >= 30).all()`;
     - `consultar("2124", "DF", tabela=tabela, ano=2024)["suficiente"] is True`;
     - `data/agregados/salarios_rais_2025.csv` da raiz permanece inalterado.

- [ ] **Step 2: Rodar os testes em `pipelines/` e confirmar RED**

Run: `uv run --project pipelines pytest -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'pipelines.fixtures_rais'` / `dag_rais` ausente).

- [ ] **Step 3: Implementar `pipelines/fixtures_rais.py`**

Implementar `gerar_entrada_sintetica(destino: Path, linhas_por_sexo: int = 30) -> Path` e `main()` CLI:
- Mapa explícito `MUNICIPIO_POR_REGIAO` (1 município válido por região de `REGIOES`: `norte="130260"`, `nordeste="292740"`, `centro_oeste="530010"`, `mg_es_rj="310620"`, `sp="355030"`, `sul="431490"`).
- Para cada região, gera `linhas_por_sexo` registros sintéticos femininos (`Sexo = "2"`) e `linhas_por_sexo` masculinos (`Sexo = "1"`), todos CBO `212405` (família `2124` em `config/stem_cbo.csv`), setor privado (`Tipo Vínculo = "10"`), 40h, remunerações determinísticas > 0,3 SM, sem nenhum dado pessoal real.
- Grava `cbo2002-ocupacao.csv` e `cbo2002-familia.csv` em `latin-1` separados por `;`.

- [ ] **Step 4: Implementar `pipelines/dags/dag_rais.py`**

Implementar DAG fina usando `from airflow.sdk import Asset, Param, dag, task`:
- Função auxiliar `_resolver_caminho(valor: str) -> Path`: se `Path(valor).is_absolute()`, usa direto (para `tmp_path` nos testes); se relativo, ancora em `REPO_ROOT = Path(__file__).resolve().parents[2]`.
- `listar_regioes(entrada_dir: str) -> list[str]`: valida que `entrada_dir` existe, os dois CSVs de CBO existem e todas as 6 regiões de `REGIOES` têm arquivo `RAIS_VINC_PUB_<REGIAO.upper()>.COMT`; levanta `FileNotFoundError` claro se faltar algo; retorna `list(REGIOES)`.
- `processar_regiao(regiao: str, ano: int, entrada_dir: str, saida_dir: str) -> str`: chama `src.rais_dataset.construir(arquivo, ano, saida_dir=processed_dir, cbo_ocupacao=..., cbo_familia=...)` e retorna `str(destino)`.
- `juntar_brasil(arquivos_regiao: list[str], ano: int, saida_dir: str) -> str`: chama `src.rais_brasil.juntar(ano, pasta=processed_dir, regioes=REGIOES)` e retorna `str(destino)`.
- `gerar_agregados(parquet_brasil: str, ano: int, saida_dir: str) -> str`: chama `src.salarios.gerar(ano, parquet=Path(parquet_brasil), destino=agregados_dir)` (mantendo `N_MINIMO = 30` padrão!) e retorna `str(caminho_tabela)`.
- `validar_saida(caminho_tabela: str, ano: int)` com `outlets=[ASSET_RAIS_AGREGADOS]`: chama `carregar_tabela(ano, caminho=Path(caminho_tabela))`, confere tabela não vazia e `consultar("2124", "DF", tabela=tabela, ano=ano)["suficiente"]`, levantando `ValueError` se inválido.

- [ ] **Step 5: Rodar os testes de DAG e validar GREEN + execução real via CLI do Airflow**

Run:
```bash
uv run --project pipelines pytest -v
uv run --project pipelines python -m pipelines.fixtures_rais --destino data/airflow_local/entrada
AIRFLOW_HOME=.airflow AIRFLOW__CORE__DAGS_FOLDER=pipelines/dags AIRFLOW__CORE__LOAD_EXAMPLES=False PYTHONPATH=. uv run --project pipelines airflow dags test dag_rais
```
Expected:
- Todos os 5 testes de `pipelines/tests/test_dag_rais.py` passam;
- `airflow dags test dag_rais` conclui com sucesso e grava os artefatos em `data/airflow_local/saida/`.
*(Depois do teste manual, remover `data/airflow_local/` e `.airflow/` se quiser conferir `git status` limpo, embora ambos estejam no `.gitignore`.)*

- [ ] **Step 6: Commit**

```bash
git add pipelines/fixtures_rais.py pipelines/dags/dag_rais.py pipelines/tests/test_dag_rais.py
git commit -m "feat: adiciona dag_rais fina em pipelines/ com mapping por região e Asset"
```

---

### Task 4: Documentação no `README.md` e verificação final completa

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: comandos validados nas Tasks 1–3.
- Produces: seção "Pipelines locais com Airflow 3 (aprendizado)" no `README.md` do `artemishub_agents`.

- [ ] **Step 1: Atualizar `README.md` do `artemishub_agents`**

Adicionar seção concisa após "Baixar os dados da RAIS" explicando:
- Estrutura de `pipelines/` (`dags/`, `fixtures_rais.py`, `tests/`, ambiente `uv` isolado com Airflow `3.4.0` e `constraints-3.12.txt`).
- Pré-requisitos: macOS/Linux direto com `uv`, ou Windows via **WSL2** (Docker/compose adiado para issue futura; ver ADR-007/ADR-012).
- Passo a passo testado para:
  1. `uv sync --project pipelines --locked --dev`
  2. gerar entrada sintética (`uv run --project pipelines python -m pipelines.fixtures_rais --destino data/airflow_local/entrada`)
  3. rodar a DAG pela CLI (`AIRFLOW_HOME=.airflow AIRFLOW__CORE__DAGS_FOLDER=pipelines/dags AIRFLOW__CORE__LOAD_EXAMPLES=False PYTHONPATH=. uv run --project pipelines airflow dags test dag_rais`)
  4. abrir a UI local (`... uv run --project pipelines airflow standalone`, acessando `http://127.0.0.1:8080`)
  5. rodar os testes das DAGs (`uv run --project pipelines pytest -q`)
- Nota clara de que esta fase roda 100% offline com dados sintéticos (sem `dvc pull`/`dvc push`), mantendo a seção de `dvc pull` para uso com credenciais locais.

- [ ] **Step 2: Verificação final completa (todas as suítes + lint + higiene de PR)**

Run:
```bash
uv run ruff check .
uv run pytest -q
uv run --project pipelines pytest -q
git status --short
git diff --stat origin/staging -- ':!pipelines/uv.lock'
```
Expected:
- `ruff check .`: 0 erros;
- `uv run pytest -q` (raiz, sem Airflow): 100% verde;
- `uv run --project pipelines pytest -q`: 100% verde;
- `git status --short`: limpo após commit; diff de código/doc abaixo de ~400 linhas (excluindo `pipelines/uv.lock`).

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: documenta execução local e testes da dag_rais no README"
```
