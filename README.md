# 🌙 Artemis — Agents

### Sistema multiagentes LLM e modelos de IA do Artemis 💜

Este repositório contém a **inteligência** do Artemis: o sistema multiagentes que interpreta o perfil da usuária, consulta a base de conhecimento e gera orientações de carreira fundamentadas, além dos modelos de Machine Learning de apoio.

> 🚧 Em desenvolvimento. O primeiro sistema multiagentes está previsto para a **semana 4** e os agentes multimodais para a **semana 5** do roadmap.

## 🤖 Agentes previstos

Proposta inicial, a ser refinada pela equipe:

| Agente | Papel |
|---|---|
| **Orquestrador** | Escolhe o destino da pergunta por uma tabela em código, decide quais agentes acionar e consolida a resposta final. O LLM só classifica a intenção (opcional, `INTENCAO_LLM`); quem decide é o código. |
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
    BE[artemishub_backend] --> GR[Guardrail]
    GR --> CLA[Classificador de intenção]
    CLA --> ORQ[Orquestrador]
    CLA -.-> LLM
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
uv run python -m src.agentes.chat    # conversa com os agentes pelo terminal (/negociar, /passos, /esquecer, /ajuda, /sair)
```

### LLM de reserva (opcional)

Desligada por padrão. Com `LLM_RESERVA_API_KEY`, `LLM_RESERVA_BASE_URL` e `LLM_RESERVA_MODEL` (as três; sem alguma, não há reserva) e, se quiser, `LLM_RESERVA_TIMEOUT_S` (padrão 10), o redator e o analista de currículo passam a ter a cadeia **principal → reserva → rascunho padrão** (no currículo, a última etapa é a mensagem de "indisponível"). Qualquer erro do provedor principal (limite de uso, timeout, 5xx, conexão, chave inválida) aciona a reserva; o log leva só o tipo do erro. A resposta da reserva passa pela mesma Validação, e o prompt é o mesmo do Langfuse (`artemis/analise-resposta`), sem texto de prompt no repo.

- **Tempo (honesto):** por tentativa do redator, até 20 s no principal + 10 s na reserva = 30 s. Com os 8 s do classificador, o caminho "principal e reserva falham, rascunho padrão" leva cerca de 38 s. Mas quando a Validação reprova um rascunho e o redator tenta de novo, o pior caso é 8 + 30 + 30 = 68 s, acima dos 60 s do backend (ele desiste e mostra "indisponível"; antes da reserva o pior caso era 48 s). No analista de currículo, o pior caso é 20 + 10 = 30 s por pedido. O timeout do httpx vale por fase (conexão, leitura etc.), não pelo pedido inteiro, então esses números são nominais. Os 30 s são também o teto de `LLM_RESERVA_TIMEOUT_S` (valor fora de 0 a 30, não numérico, `inf` ou `nan` volta ao padrão de 10 s, com aviso que cita só o nome da variável).
- **Classificador de intenção:** não tem reserva de LLM; a reserva dele são as regras.
- **Privacidade (LGPD):** com a reserva ligada, o texto da pergunta e, no analista, o texto do currículo (já mascarado) também chegam ao provedor da reserva. Antes de ligar em produção, o provedor precisa constar no texto de consentimento e no ADR de LGPD (a [agents#60](https://github.com/ArtemisHubApp/artemishub_agents/issues/60) registra os dados do Groq, por exemplo: servidores nos EUA e logs por até 30 dias).
- **Requisito do provedor:** API de chat compatível com a da OpenAI e, para o analista de currículo, também modo JSON (`response_format` `json_object`); sem ele o analista cai na mensagem de "indisponível".

### API para o backend

```bash
uv run uvicorn src.agentes.adapters.api:app --port 8011
curl http://127.0.0.1:8011/health     # {"status":"ok","rag":true,"llm":true,"rastreio":true,"modelo_faixa":true}
```

### Imagens Docker e GHCR

O [agents.Dockerfile](agents.Dockerfile) empacota a API dos agentes com as tabelas agregadas da RAIS (`data/agregados/`), o modelo de faixa salarial (`models/faixa_salarial_2025/`, baixado via DVC), a tabela do IPCA (`config/ipca_numero_indice.csv`), o índice do RAG pré-construído (revisão pinada em `uv.lock`) e o cache do modelo MiniLM, executando como usuário não-root `agentes` (código, `.venv` e cache somente leitura; escrita restrita a `/app/indice` para o SQLite do ChromaDB). No `push` para `main`, pelo workflow `Release` (com tags `X.Y.Z` e `X.Y`) ou por `workflow_dispatch`, [.github/workflows/image.yml](.github/workflows/image.yml) baixa o modelo pelo DVC, verifica `"modelo_faixa": true` no `/health` da imagem dos agents e publica `ghcr.io/artemishubapp/artemis-agents` e `ghcr.io/artemishubapp/artemis-leitor` (`linux/amd64`); em `pull_request` sobre os arquivos de build, apenas valida as imagens sem publicar:

```bash
uv run dvc pull models/faixa_salarial_2025.dvc
docker build -f agents.Dockerfile -t artemis-agents .
docker run --rm --env-file .env -p 8011:8011 artemis-agents
```

Precisa de `ARTEMIS_AGENTS_TOKEN` (16 caracteres ou mais), o mesmo do backend. No `.env` do backend, aponte `ARTEMIS_AGENTS_URL` para `http://127.0.0.1:8011`. `POST /v1/responder` segue [contratos/responder.v1.schema.json](contratos/responder.v1.schema.json), e `GET /v1/mercado/ocupacoes` e `GET /v1/mercado/faixa` (faixa da RAIS para a tela Salários & Mercado) seguem [contratos/mercado.v1.schema.json](contratos/mercado.v1.schema.json); a API não guarda nada entre pedidos. Os campos `pergunta_pendente` e `salario_informado` da `lembranca` só saem na resposta com `ARTEMIS_LEMBRANCA_ESTENDIDA=1` (padrão: desligada); só ligue depois que o backend aceitar os dois campos, porque ele recusa chave desconhecida. O pedido já aceita os campos sempre. `rag`, `llm`, `rastreio` ou `modelo_faixa` em `false` mostram o que subiu desligado (`modelo_faixa` falso: sem a pasta `models/faixa_salarial_<ano>/` ou com um pacote de versão anterior, e as respostas saem só com a RAIS). A subida leva uns 20 s, porque carrega o modelo do RAG. Detalhes: [docs/multiagentes.md](docs/multiagentes.md#api-para-o-backend).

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
- **Validação de saída (`validar_saida`):** a tarefa final garante que a tabela agregada não está vazia, contém apenas o `ano` da execução, respeita `n >= N_MINIMO` e possui ao menos uma UF válida.

```bash
# 1. Instalar o ambiente isolado do Airflow (Python 3.12)
uv sync --directory pipelines --locked --dev

# 2. Gerar entrada sintética local (6 regiões + tabelas CBO, >= 30 vínculos por recorte)
PYTHONPATH="$PWD" uv run --directory pipelines python -m pipelines.fixtures_rais

# 3. Inicializar o SQLite local do Airflow e rodar a dag_rais pela CLI
AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --directory pipelines airflow db migrate

AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --directory pipelines airflow dags test dag_rais

# 4. (Opcional) Abrir a interface web local em http://127.0.0.1:8080
AIRFLOW_HOME="$PWD/.airflow" \
AIRFLOW__CORE__DAGS_FOLDER="$PWD/pipelines/dags" \
AIRFLOW__CORE__LOAD_EXAMPLES=False \
PYTHONPATH="$PWD" \
uv run --directory pipelines airflow standalone

# 5. Rodar os testes isolados das DAGs (sem afetar `uv run pytest` da raiz)
uv run --directory pipelines pytest -q          # rápidos; pula o E2E
uv run --directory pipelines pytest -q -m e2e   # só o E2E (Airflow de verdade; o CI roda os dois)
```

### Classificador de intenção

A chave `INTENCAO_LLM` da API escolhe como a pergunta é lida: `desligada` (padrão, só regras), `sombra` (o LLM lê e o rastreio guarda a divergência, mas a resposta segue as regras; cada pedido espera o LLM até 8 s, então não use na demonstração) ou `ligada` (o LLM lê; qualquer falha cai nas regras). Valor desconhecido vale `desligada`. O prompt `artemis/intencao` mora só no Langfuse (label de `LANGFUSE_PROMPT_LABEL`; teste em `staging`, `production` só depois da avaliação), nunca no repo. Contrato, tabela de destinos e avaliação (`avaliacao/intencao/`): [docs/multiagentes.md](docs/multiagentes.md#leitura-da-intenção).

Outra chave da API: `ARTEMIS_LEMBRANCA_ESTENDIDA` (ver acima).

### Modelo salarial

Precisa do parquet da RAIS (seção acima) e do grupo de dependências `ml`, que traz o MLflow e o LazyPredict:

```bash
uv sync --dev --group ml
uv run python -m src.modelo_salarial baseline        # mede os baselines no teste e registra no MLflow
uv run python -m src.modelo_salarial comparar --saida comparacao_modelos.md   # compara ~35 famílias de modelos numa amostra
uv run python -m src.modelo_salarial treinar         # treina, calibra, avalia e decide o go/no-go (~5 min)
uv run python -m src.modelo_salarial estimar --cbo 212405 --uf DF --escolaridade superior_completo --experiencia 5   # faixa para um perfil
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db   # abre os experimentos em http://127.0.0.1:5000 (modo "Model training")
```

`treinar --amostra-treino 200000` faz um ensaio rápido. O modelo treinado vai para `models/faixa_salarial_<ano>/`, e o `estimar` lê de lá (`--ano`, padrão 2025); `--horas`, `--tempo-empresa`, `--setor`, `--porte` e `--mes` são opcionais. Sem `MLFLOW_TRACKING_URI` no `.env`, os experimentos ficam em `mlflow.db` e `mlruns/` locais; os três ficam fora do git. Detalhes e resultados: [docs/modelo_salarial.md](docs/modelo_salarial.md).

Os prompts da Análise (`artemis/analise-resposta`) e da simulação de negociação (`artemis/negociacao-recrutador` e `artemis/negociacao-feedback`, label `production`) moram só no Langfuse, nunca no repo. Por isso o LLM só é usado com as chaves do LLM e do Langfuse; sem elas, a Análise usa um rascunho padrão (sem LLM), a simulação `/negociar` informa indisponibilidade e não há rastreio, e a demo roda mesmo assim. Detalhes, fluxo e o que aparece no Langfuse: [docs/multiagentes.md](docs/multiagentes.md).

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
