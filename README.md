# 🌙 Artemis — Agents

### Sistema multiagentes LLM e modelos de IA do Artemis 💜

Este repositório contém a **inteligência** do Artemis: o sistema multiagentes que interpreta o perfil da usuária, consulta a base de conhecimento e gera orientações de carreira fundamentadas, além dos modelos de Machine Learning de apoio.

> 🚧 Em desenvolvimento. O primeiro sistema multiagentes está previsto para a **semana 4** e os agentes multimodais para a **semana 5** do roadmap.

## 🤖 Agentes previstos

Proposta inicial, a ser refinada pela equipe:

| Agente | Papel |
|---|---|
| **Orquestrador** | Entende a solicitação, decide quais agentes acionar e consolida a resposta final. |
| **Perfil e currículo** | Extrai competências, experiências e pontos fortes a partir do currículo. |
| **Inteligência salarial** | Fornece referências de remuneração e dados sobre desigualdade salarial. |
| **Oportunidades** | Recomenda vagas e caminhos de carreira alinhados ao perfil. |
| **Desenvolvimento** | Identifica lacunas de habilidades e sugere trilhas de aprendizado. |
| **Negociação** | Conduz simulações de negociação salarial e dá feedback. |
| **Orientação (RAG)** | Responde sobre direitos e carreira com citações, usando o `artemishub_rag`. |

## 🖼️ Multimodalidade

Na semana 5 os agentes passarão a lidar com entradas além de texto, por exemplo:

- 📄 Currículos em PDF ou imagem: **feito**, no serviço `leitor` (imagem própria, sem internet e sem banco). PDF com texto pelo PyMuPDF; PDF escaneado e foto pelo Tesseract 5 em português, depois de achar a folha, endireitar e tirar a sombra. Modalidades, limitações e casos de falha em [docs/leitor-de-curriculo.md](docs/leitor-de-curriculo.md); teste comparativo em [avaliacao/leitor](avaliacao/leitor/README.md).
- 🎙️ Áudio nas simulações de negociação.
- 📊 Gráficos e tabelas na apresentação dos dados salariais.

```bash
# leitor (precisa de tesseract-ocr e tesseract-ocr-por instalados)
ARTEMIS_LEITOR_TOKEN=<16+ caracteres> uv run uvicorn src.leitor.adapters.api:app --port 8002 --no-access-log
uv run python avaliacao/leitor/demo.py <arquivo.pdf|.jpg|.png>   # sem servidor: chama a API em memória
docker build -f leitor.Dockerfile -t artemis-leitor .              # imagem isolada
```

## 🔌 Integrações

```mermaid
flowchart LR
    BE[artemishub_backend] --> ORQ[Orquestrador]
    ORQ --> A1[Agentes especialistas]
    A1 --> RAG[artemishub_rag]
    A1 --> LLM[(Provedor de LLM)]
```

A arquitetura do primeiro protótipo, as responsabilidades de cada agente e o fluxo de colaboração estão em [docs/multiagentes.md](docs/multiagentes.md).

## 🛡️ Princípios

- **Respostas fundamentadas:** sempre que possível, citar as fontes recuperadas pelo RAG.
- **Abstenção:** quando não houver evidência suficiente, dizer que não sabe em vez de inventar.
- **Privacidade:** dados pessoais da usuária não são usados para treinar modelos.
- **Avaliação contínua:** métricas e conjuntos de teste versionados junto com o código.

## 🧰 Stack

LangGraph para orquestrar os agentes (ADR-002), Gemini pelo endpoint compatível com OpenAI (`langchain-openai`) e Langfuse para rastreio. As decisões ficam como ADR no [artemishub_docs](https://github.com/ArtemisHubApp/artemishub_docs).

## ▶️ Como executar

Pré-requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/) e o índice do [artemishub_rag](https://github.com/ArtemisHubApp/artemishub_rag) publicado.

```bash
uv sync --dev
cp .env.example .env                 # LLM (Gemini) e Langfuse; opcionais
uv run pytest -q                     # testes, sem LLM, RAG nem Langfuse
uv run python -m src.agentes.demo    # protótipo multiagente com a pergunta da demonstração
uv run python -m src.agentes.chat    # conversa com os agentes pelo terminal (/passos, /esquecer, /ajuda, /sair)
```

### API para o backend

```bash
uv run uvicorn src.agentes.adapters.api:app --port 8011
curl http://127.0.0.1:8011/health     # {"status":"ok","rag":true,"llm":true,"rastreio":true}
```

Precisa de `ARTEMIS_AGENTS_TOKEN` (16 caracteres ou mais), o mesmo do backend. No `.env` do backend, aponte `ARTEMIS_AGENTS_URL` para `http://127.0.0.1:8011`. `POST /v1/responder` segue [contratos/responder.v1.schema.json](contratos/responder.v1.schema.json); a API não guarda nada entre pedidos. `rag`, `llm` ou `rastreio` em `false` mostram o que subiu desligado. A subida leva uns 20 s, porque carrega o modelo do RAG. Detalhes: [docs/multiagentes.md](docs/multiagentes.md#api-para-o-backend).

### Baixar os dados da RAIS

O remote S3 do DVC aponta para o DagsHub e já está configurado em `.dvc/config`, sem credenciais. Para baixar os arquivos detalhados, configure localmente `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` com acesso de leitura e execute:

```bash
uv run dvc pull data/processed/rais_stem_2025_brasil.parquet.dvc data/processed/rais_stem_2025_brasil.json.dvc
```

Para reproduzir as tabelas agregadas de 2025, execute `uv run python -m src.salarios gerar --ano 2025`. Nunca grave credenciais em `.dvc/config` nem as versione.

### Pipelines locais com Airflow 3 (`dag_rais`)

A pasta `pipelines/` isola o ambiente do **Apache Airflow 3.4.0** (Python 3.12, travado contra o constraints file oficial em `pipelines/pyproject.toml` e `pipelines/uv.lock`) para não misturar dependências do plano de dados no ambiente principal dos agentes. A `dag_rais` (`pipelines/dags/dag_rais.py`) é uma DAG fina que chama `src/rais_dataset.py`, `src/rais_brasil.py` e `src/salarios.py`, exercitando o parâmetro `ano`, *dynamic task mapping* por região e `Asset("artemis://rais/agregados")`.

- **Pré-requisitos:** `uv` em macOS ou Linux; no Windows, rode dentro do **WSL2** (o Airflow não suporta Windows nativamente; suporte em Docker fica para issue futura).
- **Offline e sem DagsHub nesta fase:** a `dag_rais` não baixa microdados (parte de entrada já em disco); os comandos abaixo usam dados sintéticos gerados localmente (sem dados pessoais reais e sem `dvc pull`/`dvc push`), gravando em `data/airflow_local/` (ignorado no Git) sem tocar em `data/agregados/`.
- **Validação de saída (`validar_saida`):** a tarefa final consulta a família `2124` em `DF` (`src.salarios.consultar("2124", "DF", ...)`); ao executar a DAG com dados reais, esse recorte precisa existir na tabela gerada.

```bash
# 1. Instalar o ambiente isolado do Airflow (Python 3.12)
uv sync --project pipelines --locked --dev

# 2. Gerar entrada sintética local (6 regiões + tabelas CBO, >= 30 vínculos por recorte)
PYTHONPATH=. uv run --project pipelines python -m pipelines.fixtures_rais

# 3. Inicializar o SQLite local do Airflow e rodar a dag_rais pela CLI
AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --project pipelines airflow db migrate

AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --project pipelines airflow dags test dag_rais

# 4. (Opcional) Abrir a interface web local em http://127.0.0.1:8080
AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --project pipelines airflow standalone

# 5. Rodar os testes isolados das DAGs (sem afetar `uv run pytest` da raiz)
uv run --directory pipelines pytest -q
```

O prompt da Análise mora só no Langfuse (`artemis/analise-resposta`, label `production`), nunca no repo. Por isso o LLM só é usado com as chaves do LLM e do Langfuse; sem elas, a Análise usa um rascunho padrão (sem LLM) e não há rastreio, e a demo roda mesmo assim. Detalhes, fluxo e o que aparece no Langfuse: [docs/multiagentes.md](docs/multiagentes.md).

O teste do leitor de currículo com OCR de verdade precisa do Tesseract com o português (`brew install tesseract tesseract-lang` ou `apt install tesseract-ocr tesseract-ocr-por`); sem ele, o teste é pulado.

## 🧠 Desenvolvimento orientado a spec (SDD)

As regras de SDD e as skills dos agentes de IA ficam só no [orquestrador](https://github.com/ArtemisHubApp/artemishub_orchestration): o `AGENTS.md` e a skill `artemis-sdd`, que classifica o tamanho e o risco da mudança, mais as skills do [superpowers](https://github.com/obra/superpowers), que conduzem o fluxo (brainstorming → spec → plano → TDD → revisão). Abra o agente na raiz do orquestrador para que ele leia as duas coisas. Specs e planos deste repositório vão para `docs/superpowers/`.

## 📋 Contribuindo

As tarefas são acompanhadas no [kanban do projeto](https://github.com/orgs/ArtemisHubApp/projects). Ao abrir um PR, inclua `Closes #<número>` na descrição para que a issue seja movida automaticamente.

## 🗂️ Repositórios do projeto

| Repositório | Responsabilidade |
|---|---|
| [artemishub_docs](https://github.com/ArtemisHubApp/artemishub_docs) | Documentação, decisões de arquitetura e kanban do projeto |
| [artemishub_frontend](https://github.com/ArtemisHubApp/artemishub_frontend) | Interface web da plataforma |
| [artemishub_backend](https://github.com/ArtemisHubApp/artemishub_backend) | API, regras de negócio, autenticação e persistência |
| [artemishub_agents](https://github.com/ArtemisHubApp/artemishub_agents) | Sistema multiagentes LLM, multimodalidade e modelos de ML |
| [artemishub_rag](https://github.com/ArtemisHubApp/artemishub_rag) | Base de conhecimento, indexação e recuperação com citações |

## 👩‍💻 Nossa equipe

Desenvolvido pelo **Grupo 11**. Todas somos **AI Builders**, cada uma com uma frente principal de atuação:

<table>
  <tr>
    <td align="center">
      <a href="https://github.com/CamilaSilvaC">
        <img src="https://github.com/CamilaSilvaC.png" width="90" alt="Camila"/><br/>
        <b>Camila</b>
      </a>
      <br/><sub>Engenharia de Dados · DevOps</sub>
    </td>
    <td align="center">
      <a href="https://github.com/AmandaElisa">
        <img src="https://github.com/AmandaElisa.png" width="90" alt="Amanda"/><br/>
        <b>Amanda</b>
      </a>
      <br/><sub>Fullstack</sub>
    </td>
    <td align="center">
      <a href="https://github.com/anajbsouza">
        <img src="https://github.com/anajbsouza.png" width="90" alt="Ana Julia"/><br/>
        <b>Ana Julia</b>
      </a>
      <br/><sub>Ciência de Dados · Engenharia de Dados</sub>
    </td>
    <td align="center">
      <a href="https://github.com/eduardaoliveirazorg-jpg">
        <img src="https://github.com/eduardaoliveirazorg-jpg.png" width="90" alt="Eduarda"/><br/>
        <b>Eduarda</b>
      </a>
      <br/><sub>Ciência de Dados · Arquitetura de Software</sub>
    </td>
  </tr>
</table>

---

<p align="center">
  <i>Artemis — Mais conhecimento, confiança e oportunidades para mulheres em STEM.</i> 💜
</p>
