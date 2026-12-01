# Spec: DAGs de Airflow para aprendizado (ambiente local + `dag_rais`)

- **Issue:** [artemishub_agents#78](https://github.com/ArtemisHubApp/artemishub_agents/issues/78) (recorte incremental ligado a [artemishub_rag#25](https://github.com/ArtemisHubApp/artemishub_rag/issues/25); documentação acompanhada em [artemishub_docs#63](https://github.com/ArtemisHubApp/artemishub_docs/issues/63))
- **Data:** 01/12/2026
- **Classificação SDD:** **S2 / R1** — funcionalidade nova com decisões de estrutura/isolamento (fluxo completo de spec, plano e testes); risco R1 por ser execução local e interna sobre código já testado da RAIS, reversível, sem dados pessoais, segredos ou deploy em produção.
- **Status:** revisada com decisões da equipe; pronta para aprovação antes do plano (`writing-plans`), sem código implementado

---

## 1. Intenção, objetivos e o que fica de fora

### Por quê
O [ADR-012](https://github.com/ArtemisHubApp/artemishub_docs/blob/staging/docs/adr/012-implantacao-e-pipelines-de-dados.md) propõe separar o Artemis em **Plano de serviço** (online, sem Airflow) e **Plano de dados** (batch, com **Airflow 3 efêmero** e **DAGs finas** que apenas chamam pacotes Python já existentes e testáveis sem Airflow). Antes de automatizar execuções em CI ou expandir para outras DAGs, a equipe precisa de um ambiente local reproduzível e da primeira DAG (`dag_rais`) para aprender Airflow 3 na prática com baixo risco.

### Objetivos
1. Estabelecer a estrutura inicial de DAGs finas no Artemis e o isolamento limpo das dependências do Airflow 3.
2. Permitir que qualquer integrante rode e inspecione a `dag_rais` localmente com `uv` (em macOS/Linux direto ou Windows via WSL2), sem depender de nuvem, rede externa ou credenciais.
3. Exercitar explicitamente na `dag_rais` três recursos centrais do Airflow 3:
   - **Parâmetro `ano`** (`Param`);
   - **Uma tarefa por região com Dynamic Task Mapping** (`.expand(...)` sobre as regiões da RAIS);
   - **Declaração de `Asset` de saída**, preparando o encadeamento futuro com a `dag_salarial` (ADR-012).
4. Manter todo o código de dados da RAIS (`src/rais_dataset.py`, `src/rais_brasil.py`, `src/salarios.py`) 100% testável sem Airflow instalado.

### Fora de escopo (não-objetivos)
- Docker / compose para o Airflow (adiado para possível issue futura, avaliando relação com o `docker-compose.yml` do ADR-007 no orquestrador).
- CI rodando testes de DAGs no GitHub Actions (fica para issue própria futura).
- Agendamento ou execução em produção / Azure (continuidade de `artemishub_rag#25`).
- Implementação de `dag_salarial`, `dag_rag` ou `dag_oportunidades` (issues futuras).
- Validação de schema da RAIS antes do `dvc push` (tratada em `artemishub_agents#64`).
- Reescrever lógica de filtro, junção ou agregação da RAIS dentro da DAG.
- Download de microdados da RAIS: a `dag_rais` **não baixa microdados** (parte de arquivos de entrada já presentes em disco); o download automatizado da RAIS fica para issue futura.
- Baixar ou enviar dados ao DagsHub (`dvc pull` / `dvc push`) nesta fase.
- Criar `artemishub_agents/AGENTS.md` (mudança cirúrgica: documentar no `README.md` por enquanto).

---

## 2. Estado atual conferido no repositório

Leitura de `artemishub_agents` (`origin/staging`) em 01/12/2026:

| Elemento | Estado atual | Impacto nesta spec |
|---|---|---|
| `pyproject.toml` | `requires-python = ">=3.12"`; `pythonpath = ["."]`; `testpaths = ["tests"]`; depende de `artemishub-rag` via Git (ChromaDB/embeddings/torch), `langgraph`, `pandas>=3.1.1`, `pyarrow>=26.0.1`; CI testa Python `3.12` e `3.13` com `uv sync --locked --dev`. | Misturar Airflow no mesmo `uv.lock` geraria conflitos e contaminaria o Plano de serviço; além disso, `testpaths = ["tests"]` exige manter os testes de DAG fora de `tests/`, e nomear a pasta como `airflow/` traria risco de confusão e de shadowing caso alguém criasse `airflow/__init__.py`. |
| `src/rais_dataset.py` | `construir(arquivo, ano, saida_dir=SAIDA, tamanho_bloco=500_000)` chama `nomes_cbo()`, que hoje lê caminhos fixos `data/raw/cbo/cbo2002-*.csv` (ausentes no Git). | Mudança cirúrgica necessária: permitir injetar caminhos opcionais de CBO (`cbo_ocupacao`, `cbo_familia`) em `nomes_cbo()` e `construir()`, preservando defaults e retrocompatibilidade. |
| `src/rais_brasil.py` | `REGIOES = ["norte", "nordeste", "centro_oeste", "mg_es_rj", "sp", "sul"]`; `juntar(ano, pasta=SAIDA, regioes=REGIOES)` já é parametrizável. | Pronto para ser chamado após o Dynamic Task Mapping por região. |
| `src/salarios.py` | `gerar(ano, parquet=None, destino=AGREGADOS, n_minimo=N_MINIMO)` (`N_MINIMO = 30`) já aceita caminhos; `carregar_tabela`/`consultar` leem os CSVs já no Git. | Permite executar agregação em pasta temporária mantendo `n_minimo=30` de produção e validar os CSVs versionados no Git. |
| Arquivos no Git | `config/stem_cbo.csv`, `data/agregados/salarios_rais_2025.csv`, `data/agregados/ocupacoes_cbo.csv`, e ponteiros `data/processed/rais_stem_2025_brasil.{parquet,json}.dvc`. | Os microdados brutos (`data/raw/`) e o Parquet de 50 MB não estão no Git. |
| `.dvc/config` e `README.md` | O remote `dagshub` (`s3://dvc`, conta pessoal `CamilaSilvaC/artemishub-rais-dvc.s3`, sem credenciais) **já está configurado** em `.dvc/config`, e o `README.md` documenta `dvc pull`, que exige `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` de leitura. | **Decisão desta fase:** manter a DAG offline para não depender de credencial pessoal nem de rede durante o aprendizado; toda execução e teste roda com arquivos do Git + dados sintéticos gerados por código. |

---

## 3. Decisões de arquitetura (alternativas e recomendações)

### 3.1 Onde ficam as DAGs e nome da pasta (pergunta aberta do ADR-012 + risco de shadowing)

**Avaliação do risco de nomear a pasta `airflow/` na raiz:**
Em Python 3, sem `__init__.py`, o pacote `airflow` instalado em `site-packages` (pacote regular) vence mesmo com `pythonpath = ["."]`; o shadowing só ocorre se alguém criar `airflow/__init__.py`. Ainda assim, manter uma pasta chamada `airflow/` na raiz cria **risco de confusão e de shadowing se alguém criar `__init__.py`** no futuro, por isso a escolha continua sendo **`pipelines/`**.

| Alternativa | Prós | Contras / Trade-offs |
|---|---|---|
| **A. Pasta `pipelines/` dentro de cada repositório dono dos dados** (`artemishub_agents/pipelines/` contendo `pyproject.toml`, `uv.lock`, `dags/dag_rais.py` e `tests/test_dag_rais.py`; futuramente `artemishub_rag/pipelines/`) — **Escolhida** | Zero risco de confusão ou shadowing com `import airflow`; separa `pipelines/dags/` (escaneado pelo DagBag) de `pipelines/tests/` e `pipelines/.venv/` (fora do DagBag e fora do `testpaths = ["tests"]` do `pytest` principal); a DAG vive ao lado de `src/rais_*` e `src/salarios.py`; zero código de aplicação no orquestrador (ADR-003); não cria um 7º repo. | Quando houver DAGs em dois repos (`agents` e `rag`), cada repo roda sua própria pasta `pipelines/` (alinhado ao modelo efêmero do ADR-012). |
| **B. Pasta `dags/` na raiz com `pyproject.toml` e `tests/` dentro** | Nome mais curto. | Se `AIRFLOW__CORE__DAGS_FOLDER=dags`, o DagBag escaneia recursivamente `dags/`, exigindo `.airflowignore` para não tentar importar `dags/tests/` nem `dags/.venv/`. |
| **C. Repositório próprio de pipelines** (ex.: `artemishub_pipelines`) | Centraliza todas as DAGs num único lugar. | Cria um 7º repo (CI, releases, submódulo, permissões) e acopla versões de `agents` e `rag` por git ref. |
| **D. Pasta `airflow/` na raiz** ou **DAGs no `artemishub_orchestration`** | — | **Descartadas:** `airflow/` traz risco de confusão e de shadowing caso alguém crie `airflow/__init__.py`; código no orquestrador viola o `AGENTS.md` e o ADR-003. |

**Estrutura escolhida no `artemishub_agents`:**
```text
pipelines/
├── pyproject.toml       # ambiente uv isolado do Airflow 3.4.0 (Python 3.12)
├── uv.lock
├── fixtures_rais.py     # gerador de microdados e CBOs sintéticos (>= 30 linhas/recorte, sem dados reais)
├── dags/
│   └── dag_rais.py
└── tests/
    └── test_dag_rais.py
```

---

### 3.2 Isolamento das dependências do Airflow e versão oficial

**Verificação oficial (PyPI e repositório `apache/airflow`, 01/12/2026):**
- Versão estável atual: **`apache-airflow == 3.4.0`** (`requires-python: !=3.15, >=3.11`; suporta Python 3.11, 3.12, 3.13 e 3.14).
- Python alvo desta spec: **Python 3.12** (Python base definido no ADR-006 e compatível com `requires-python = ">=3.12"` do `artemishub_agents`).
- Constraints file oficial verificado (HTTP 200):
  `https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt`

| Alternativa | Prós | Contras / Trade-offs |
|---|---|---|
| **A. Projeto `uv` separado em `pipelines/`** (`pipelines/pyproject.toml` + `pipelines/uv.lock`, `requires-python = ">=3.12,<3.13"`) com `apache-airflow==3.4.0`, constraints file oficial 3.4.0/Python 3.12 e apenas as libs mínimas usadas pela RAIS (`pandas`, `pyarrow`, `pytest` em dev) — **Escolhida** | Zero impacto no `pyproject.toml`/`uv.lock` do Plano de serviço (`agents` continua sem Airflow na imagem de produção); evita conflitos entre constraints do Airflow e `artemishub-rag`/`torch`/`langgraph`; respeita ADR-006 (`uv` + `uv.lock`). | Mantém um segundo `pyproject.toml`/`uv.lock` em `pipelines/`, sincronizado com `uv sync --project pipelines --locked --dev`. |
| **B. Grupo opcional no mesmo `pyproject.toml` do `agents`** | Um único `uv.lock`. | Alto risco de conflitos de versão (SQLAlchemy, Pydantic, FastAPI, `pandas>=3.1.1`, `pyarrow>=26.0.1` vs constraints 3.4.0) e mistura do plano de dados com o plano de serviço. |
| **C. `pip` + `requirements.txt` avulso** | Padrão simples da doc do Airflow. | **Descartada:** viola o ADR-006 (`uv` + `uv.lock` como única fonte de versões). |

> **Nota técnica para a etapa de plano:** validar na geração do `pipelines/uv.lock` que as versões de `pandas` e `pyarrow` compatíveis com `constraints-3.4.0/constraints-3.12.txt` executam `src/rais_dataset.py`, `src/rais_brasil.py` e `src/salarios.py` sem divergência de comportamento.

---

### 3.3 Como rodar localmente (macOS/Linux direto com `uv`, Windows via WSL2; Docker adiado)

O Apache Airflow não suporta Windows nativamente (depende de chamadas POSIX).

| Alternativa | Prós | Contras / Trade-offs |
|---|---|---|
| **A. Execução local direta com `uv` em macOS/Linux e Windows via WSL2 (sem Docker/compose neste PR)** — **Escolhida** | PR enxuto (alinhado ao limite de ~400 linhas do `AGENTS.md`); iteração rápida em segundos com `uv run --project pipelines airflow dags test dag_rais ...` ou `airflow standalone` (SQLite local, efêmero); não foge do padrão do ADR-007 (que concentra o compose de desenvolvimento no orquestrador). | Colegas em Windows precisam usar WSL2 enquanto não houver serviço Docker dedicado. |
| **B. `compose.airflow.yml` dentro do `artemishub_agents`** | Evita WSL2 manual no Windows. | **Adiada:** foge do padrão do ADR-007 (compose de desenvolvimento fica no orquestrador) e aumenta o tamanho deste PR. |
| **C. Serviço `airflow` no `docker-compose.yml` do orquestrador (ADR-007)** | Mantém o padrão do ADR-007 com `profiles: ["airflow"]`. | **Adiada para possível issue futura:** exigiria PR paralelo no orquestrador nesta primeira rodada de aprendizado. |

**Execução local prevista (documentada no `README.md` do `artemishub_agents`):**
- macOS / Linux / Windows (WSL2):
  - `uv sync --project pipelines --locked --dev`
  - Definir `AIRFLOW__CORE__DAGS_FOLDER=pipelines/dags`, `AIRFLOW_HOME=.airflow` (ignorado no `.gitignore`) e `PYTHONPATH=.` (ou encapsulado na invocação documentada).
  - Testar via CLI (`uv run --project pipelines airflow dags test dag_rais ...`) ou abrir a UI local (`uv run --project pipelines airflow standalone`, em `http://127.0.0.1:8080`).
- **Possível issue futura:** adicionar serviço opcional `airflow` atrás de `profiles: ["airflow"]` no `docker-compose.yml` do orquestrador (ADR-007), caso integrantes em Windows precisem rodar sem WSL2.

---

### 3.4 Como as tarefas chamam o código existente (sem caminhos absolutos nem symlinks)

Seguindo o **ADR-010 (clean architecture / hexagonal)** e a portabilidade (sem caminhos absolutos nem links simbólicos):

- `pipelines/dags/` atua como **adapter de entrada (orquestração)**: importa funções de `src/`, nunca o contrário (`src/` jamais importa `airflow`).
- Resolução de imports: `PYTHONPATH` aponta para a raiz relativa do repositório (`..` a partir de `pipelines/` no `pyproject.toml`, ou `.` na raiz), permitindo `from src.rais_dataset import construir`, `from src.rais_brasil import REGIOES, juntar` e `from src.salarios import gerar, carregar_tabela, consultar`.
- Resolução de caminhos de dados: sempre relativos à raiz do repositório (`Path(__file__).resolve().parents[2]` a partir de `pipelines/dags/dag_rais.py`) ou passados como caminhos relativos via `Param`, nunca caminhos absolutos da máquina nem symlinks.
- **Adaptação cirúrgica em `src/rais_dataset.py`:** adicionar parâmetros opcionais `cbo_ocupacao=CBO_OCUPACAO` e `cbo_familia=CBO_FAMILIA` em `nomes_cbo()` e `construir()`, mantendo os defaults atuais e 100% da retrocompatibilidade.

---

### 3.5 Desenho da `dag_rais` (critérios de aprendizado)

```mermaid
flowchart LR
    P["Params: ano (int, default 2025)<br/>entrada_dir / saida_dir (relativos)"] --> T1[listar_regioes]
    T1 -- "Dynamic Task Mapping<br/>.expand(regiao=...)" --> T2["processar_regiao [0..5]<br/>src.rais_dataset.construir"]
    T2 --> T3["juntar_brasil<br/>src.rais_brasil.juntar"]
    T3 --> T4["gerar_agregados<br/>src.salarios.gerar (n_minimo=30)"]
    T4 --> T5["validar_saida<br/>src.salarios.carregar_tabela/consultar<br/>outlets=[Asset('artemis://rais/agregados')]"]
```

- **Parâmetros (`Params`):**
  - `ano` (`int`, padrão `2025`): repassado a todas as etapas (`construir`, `juntar`, `gerar`, `carregar_tabela`).
  - `entrada_dir` (`str`, padrão `"data/airflow_local/entrada"` — ignorado no `.gitignore`): diretório relativo onde estão os arquivos regionais (`RAIS_VINC_PUB_<REGIAO>.COMT`) e as tabelas CBO (`cbo2002-ocupacao.csv`, `cbo2002-familia.csv`).
  - `saida_dir` (`str`, padrão `"data/airflow_local/saida"` — ignorado no `.gitignore`): diretório relativo onde a execução local grava Parquets, JSONs e CSVs agregados, **sem sobrescrever `data/agregados/` versionado no Git**.
  - **Sem `Param` só para testes:** `n_minimo` **não** é exposto como parâmetro de teste; a DAG sempre chama `src.salarios.gerar(...)` com o `N_MINIMO = 30` real de produção.
- **Dynamic Task Mapping:**
  - `listar_regioes` retorna as regiões válidas presentes em `entrada_dir` na ordem de `src.rais_brasil.REGIOES` (6 regiões na entrada sintética: `norte`, `nordeste`, `centro_oeste`, `mg_es_rj`, `sp`, `sul`).
  - `processar_regiao.expand(regiao=regioes)` executa uma tarefa por região chamando `src.rais_dataset.construir(...)`.
- **`Asset` de saída (Airflow 3):**
  - A tarefa final declara `outlets=[Asset("artemis://rais/agregados")]` (usando `from airflow.sdk import Asset, Param, dag, task`), preparando o gatilho por Asset para a futura `dag_salarial` (ADR-012).
- **Agendamento:** `schedule=None` (disparo manual / `airflow dags test`, sem backfill).

---

### 3.6 Insumos (Git + dados sintéticos gerados por código) e DVC nesta fase

#### O que a DAG executa de verdade sem DagsHub
1. **Dados sintéticos gerados por código (sem dados pessoais reais — LGPD; sem arquivos grandes commitados no Git):**
   - Um módulo gerador pequeno (`pipelines/fixtures_rais.py`) cria, sob demanda em um diretório temporário (nos testes via `tmp_path` e no uso local via comando rápido em `data/airflow_local/entrada/`), os 6 CSVs regionais no formato exato da RAIS + os 2 mini CSVs de CBO (`cbo2002-ocupacao.csv`, `cbo2002-familia.csv`), com **≥ 30 linhas por recorte** (por exemplo, ≥ 30 registros femininos e ≥ 30 masculinos numa família STEM presente no `config/stem_cbo.csv` real do Git).
   - Com isso, a `dag_rais` exercita **100% do pipeline real com `n_minimo=30` de produção** (`construir` → `juntar` → `gerar` → `consultar`) sem commitar arquivos sintéticos grandes no Git e sem depender de dados reais.
2. **Conferência dos artefatos reais já no Git (`data/agregados/*.csv`):**
   - Continua possível validar diretamente os CSVs reais já versionados no Git (`data/agregados/salarios_rais_2025.csv` e `data/agregados/ocupacoes_cbo.csv`) com `src.salarios.carregar_tabela(2025)` e `src.salarios.consultar(...)`, sem precisar baixar o Parquet de 50 MB do DagsHub.

#### DVC nesta fase
- **Fato conferido:** em `origin/staging`, `.dvc/config` já configura o remote `dagshub` (`s3://dvc`, conta pessoal `CamilaSilvaC/artemishub-rais-dvc.s3`, sem credenciais) e o `README.md` documenta `dvc pull` (que exige `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` de leitura).
- **Decisão desta fase:** a DAG **não executa `dvc pull` nem `dvc push`** — apenas confere os artefatos produzidos localmente. O motivo é manter a fase de aprendizado 100% offline, sem depender de credencial pessoal nem correr risco de alterar artefatos remotos antes da validação de schema (`artemishub_agents#64`). Credenciais permanecem sempre locais ou em GitHub Secrets, nunca no repositório.
- **Pendência humana registrada:** **obter credencial de leitura do DagsHub com a Camila e definir acesso compartilhado** (migrando para organização ou documentando o acesso para as quatro integrantes e configurando os secrets no CI, conforme risco #2 do ADR-012).

---

### 3.7 Estratégia de testes (sem rede e sem dados reais) e isolamento do `pytest` principal

**Resolução do risco de coleta pelo `pytest` principal:**
Como `pyproject.toml` na raiz define `testpaths = ["tests"]` e roda no CI sem Airflow instalado, os testes das DAGs ficam em **`pipelines/tests/`** (fora de `tests/`). Assim:
1. **`uv run pytest -q` (ambiente principal + CI atual, Python 3.12 e 3.13):** coleta apenas `tests/`, roda sem Airflow instalado e inclui testes unitários cobrindo a parametrização opcional de `cbo_ocupacao`/`cbo_familia` em `src/rais_dataset.py`.
2. **`uv run --project pipelines pytest -q` (ambiente isolado do Airflow, local nesta fase):** tem `testpaths = ["tests"]` e `pythonpath = ["..", "."]` no `pipelines/pyproject.toml`, coletando apenas `pipelines/tests/`:
   - **Parse e integridade (`DagBag`):** carrega `pipelines/dags/` com `include_examples=False` e verifica `import_errors == {}`, presença de `dag_rais` e ausência de ciclos.
   - **Estrutura e requisitos de aprendizado:** verifica a ordem das tarefas (`listar_regioes >> processar_regiao >> juntar_brasil >> gerar_agregados >> validar_saida`), presença do `Param` `ano`, Dynamic Task Mapping (`.expand(...)`) e declaração de `Asset("artemis://rais/agregados")` em `outlets`.
   - **Execução ponta a ponta em `tmp_path` (sem rede, sem dados reais):** gera entrada sintética por código com ≥ 30 linhas por recorte para as 6 regiões, executa a `dag_rais` mantendo `n_minimo=30` (via `dag.test(run_conf=...)` e/ou invocação das funções) e valida os Parquets, JSONs, CSVs agregados e o retorno de `src.salarios.consultar(...)`.
3. **CI das DAGs:** fica fora desta rodada, em issue própria futura (um job separado em `.github/workflows/ci.yml` usando `pipelines/uv.lock`, sem afetar os jobs existentes do `agents`).

---

## 4. Impacto em docs e ADR

### ADR: editar o ADR-012
- **Decisão confirmada:** **editar o [ADR-012](https://github.com/ArtemisHubApp/artemishub_docs/blob/staging/docs/adr/012-implantacao-e-pipelines-de-dados.md)** na issue [artemishub_docs#63](https://github.com/ArtemisHubApp/artemishub_docs/issues/63), sem criar ADR-014. O ADR-012 ainda está `proposto` e já lista a localização das DAGs como item aberto para aceitação.

### Páginas e arquivos que ficam desatualizados após a implementação

#### Em `artemishub_docs` (coberto por [artemishub_docs#63](https://github.com/ArtemisHubApp/artemishub_docs/issues/63), PR cruzado com `artemishub_agents#78`)
1. `docs/adr/012-implantacao-e-pipelines-de-dados.md` — fechar a pendência sobre localização das DAGs (`pipelines/dags/` no repositório dono dos dados), registrar o isolamento em `pipelines/pyproject.toml` (`apache-airflow==3.4.0` + constraints 3.12) e o fluxo local com `uv`/WSL2 (com Docker/compose adiado).
2. `docs/arquitetura/implantacao.md` — atualizar na tabela **Stack** a linha *Dados e MLOps* (Airflow 3 em uso local / aprendizado) e na tabela **Plano de dados** diferenciar `dag_rais` (implementada localmente com dados sintéticos) de `dag_rag`, `dag_salarial`, `dag_oportunidades` e GitHub Actions (ainda planejados).
3. `docs/arquitetura/visoes-c4.md` — atualizar o aviso `!!! info "Planejado e existente"` (que hoje afirma que todas as DAGs ainda não existem) e a nota da fronteira `dag_rais → agents` na seção **6. Contratos de dados**.
4. `docs/arquitetura/index.md` — atualizar o parágrafo de **Decisões de arquitetura (ADRs)** se refletir o status das DAGs/ADR-012.
5. `docs/arquitetura/consulta-salarial.md` — opcional: citar que a reconstrução local das tabelas da RAIS pode ser exercitada pela `dag_rais`.
6. `docs/guias/airflow-local.md` *(novo guia opcional "Rodar o Airflow local")* + entrada em `mkdocs.yml` (ou seção em `docs/guias/reproduzir.md`) — passo a passo para macOS/Linux com `uv` e Windows via WSL2.

#### Em `artemishub_agents` (atualizado no mesmo PR da issue `#78`)
1. `README.md` — nova seção documentando `pipelines/` (`dags/`, `pyproject.toml`, `fixtures_rais.py`), como gerar a entrada sintética e rodar `dag_rais` localmente (macOS/Linux com `uv` e Windows via WSL2) e como rodar os testes das DAGs (`uv run --project pipelines pytest`). *(Não criar `artemishub_agents/AGENTS.md` neste PR — mudança cirúrgica; se a equipe quiser depois, vira issue própria.)*

#### Em `artemishub_orchestration`
- **Nenhum arquivo alterado nesta issue** (o `docker-compose.yml` do ADR-007 só entra se a equipe abrir issue futura para rodar Airflow via Docker no orquestrador).
