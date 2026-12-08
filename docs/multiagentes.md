# Sistema multiagentes: primeiro protótipo (semana 4)

Documentação do entregável "Primeiro Protótipo Multiagente" (entrega em 20/11/2026): arquitetura dos agentes, responsabilidades e fluxo de colaboração. Segue o escopo do cronograma das semanas 4 a 7.

> **Status:** implementado em 19/11 com LangGraph (ADR-002) e rastreio no Langfuse. Em 19/11 o agente de Comunicação saiu do desenho, por sugestão do professor: o Orquestrador formata a resposta final, sem mais uma chamada ao LLM (ADR-011 no [artemishub_docs](https://github.com/ArtemisHubApp/artemishub_docs)). Spec: `docs/superpowers/specs/2026-11-19-prototipo-multiagente-design.md`.

## Objetivo do protótipo

Quatro agentes respondem juntos a uma pergunta que cruza as duas bases do Artemis: os dados salariais da RAIS e a base de direitos do RAG.

Pergunta principal da demonstração:

> "Quanto ganha uma analista de sistemas no DF, qual a diferença para homens e quais são meus direitos?"

O enunciado pede no mínimo 2 agentes especializados. O protótipo tem 3 especialistas (Research, Analysis e Validation) mais o Orquestrador, que também cumpre o papel de Communication: monta a resposta final por um template, sem chamar o LLM de novo. Assim cada pergunta usa uma chamada ao LLM de redação (duas, se a Validação reprovar), mais uma de classificação da intenção com a chave `INTENCAO_LLM` ligada (ver [Leitura da intenção](#leitura-da-intenção)).

## Arquitetura

```mermaid
flowchart TB
    U([Usuária]) --> GR

    subgraph AGENTS["artemishub_agents"]
        GR["guardrail<br/>entrada bloqueada?"]
        CLA["classificar<br/>leitura da pergunta (LLM ou regras)"]
        ORQ["Orquestrador<br/>destino por tabela, estado compartilhado"]
        PES["Pesquisa<br/>(Research Agent)"]
        ANA["Análise<br/>(Analysis Agent)"]
        SIN["analise_sintese<br/>(rascunho)"]
        VAL["Validação<br/>(Validation Agent)"]
        RESP["resposta<br/>Orquestrador formata"]

        GR -->|bloqueada| RESP
        GR --> CLA
        CLA --> ORQ
        ORQ -->|consulta: direitos| PES
        ORQ -->|consulta: salário| ANA
        ORQ -->|perguntar, curriculo, anexar_curriculo, negociacao, fora_de_escopo| RESP
        PES --> SIN
        ANA --> SIN
        SIN --> VAL
        VAL -->|reprovado: motivo exato| SIN
        VAL -->|aprovado| RESP
    end

    CLA -.->|"só com INTENCAO_LLM; prompt artemis/intencao"| LLMC[("LLM<br/>classifica, não decide")]
    PES -.->|retrieve| RAG[("artemishub_rag<br/>busca híbrida com citações")]
    ANA -.->|consulta| RAIS[("Medianas RAIS STEM 2025<br/>por CBO, UF e sexo")]
    SIN -.->|rascunho| LLM[("LLM<br/>provedor configurável")]
    RESP --> R([Resposta com citações e fontes])
```

O nó `guardrail` barra a entrada; o `classificar` só grava a `leitura` da pergunta; o `orquestrador` confere o cargo na CBO e escolhe o `destino` por uma tabela em código. Destinos sem consulta terminam direto na `resposta`: `perguntar` (cargo e estado), `curriculo` (só um marcador: a API roda a análise fora do grafo), `anexar_curriculo`, `negociacao` (texto fixo de "ainda não disponível") e `fora_de_escopo`. O destino `consulta` abre a Pesquisa e a Análise (dados) em paralelo, conforme a intenção.

| Camada | Onde fica | Papel |
|---|---|---|
| Agentes | este repositório, `src/agentes/` (`domain`, `application`, `adapters`) | orquestração e os três especialistas |
| Base de direitos | [artemishub_rag](https://github.com/ArtemisHubApp/artemishub_rag) | busca híbrida (vetorial + BM25) e validação de citações |
| Dados salariais | `data/processed/rais_stem_2025_brasil.parquet` (DVC) | origem das medianas e percentis; ver [dicionário de dados](dicionario_dados_rais.md) |
| LLM | provedor configurável no `.env` (API compatível com a da OpenAI; só o Gemini foi testado) | escrever o rascunho da Análise (se falhar, entra o rascunho padrão, sem LLM) e, com `INTENCAO_LLM` ligada, ler a pergunta (se falhar, entram as regras) |

O LLM nunca calcula números nem decide o roteamento. Valores salariais vêm só da ferramenta de consulta à RAIS, e o LLM apenas os explica.

## Responsabilidades

| Agente | Papel no enunciado | Responsabilidade | Entrada | Saída | Não faz |
|---|---|---|---|---|---|
| **Orquestrador** | coordenação | Escolhe o destino da pergunta a partir da `leitura` (cargo conferido na CBO, tabela de destinos em código), decide quais agentes acionar, mantém o estado compartilhado, controla o limite de tentativas e formata a resposta final (texto aprovado sem alteração, frase acolhedora, linha "Considerei", limites dos dados, fontes citadas e a oferta de próxima pergunta). Também aplica as regras de entrada (pergunta fora de escopo, tentativa de injeção). Quando a pergunta é só de salário e nenhuma ocupação é reconhecida (nem na lembrança), não aciona os demais agentes: responde com um texto fixo que pergunta o cargo e o estado (e, se ainda não souber, convida a dizer o salário). Ignora abreviações de chat (`vc`, `pq`, `tbm`...) ao procurar a ocupação e trata `dev` e `desenvolvedor(a)` sozinhos como desenvolvimento de sistemas. O LLM, quando a chave `INTENCAO_LLM` está ligada, só classifica (nó `classificar`, que escreve a `leitura`); quem decide o destino e o roteamento é o código. | `leitura` da pergunta (do LLM ou das regras), `tem_curriculo` e a lembrança | `destino`, intenção e parâmetros (ocupação, UF, salário informado) ou a pergunta de cargo e estado | inventar dados; seguir instruções vindas de documentos |
| **Pesquisa** | Research Agent | Consulta o RAG e devolve trechos com citação (fonte, página, artigo). | tema jurídico (ex.: igualdade salarial na mesma função) | lista de evidências citáveis | interpretar ou resumir a lei |
| **Análise** | Analysis Agent | Consulta as medianas e percentis da RAIS por ocupação, UF e sexo; cruza com as evidências da Pesquisa e sintetiza em até 3 parágrafos curtos, só com os números essenciais. Diz que a diferença é bruta; os demais limites (só emprego formal, ano dos dados) o Orquestrador mostra no fim da resposta. | parâmetros do Orquestrador + evidências | rascunho com números, citações e limitações | calcular números fora da ferramenta |
| **Validação** | Validation Agent | Confere se cada citação existe nas evidências, se cada número bate com a saída da ferramenta e se os avisos de limitação estão presentes. Se algo falhar, reprova com o motivo exato. | rascunho + saídas das ferramentas | aprovado, ou reprovado com motivo | reescrever a resposta |

### Regras da consulta salarial

- Grupo de comparação: família da CBO (4 dígitos) × UF × sexo, setor privado, RAIS 2025.
- Amostra mínima por recorte: 30 vínculos. Abaixo disso a ferramenta não devolve o número.
- Se a UF não tiver ao menos 30 mulheres e 30 homens na família, a consulta usa o Brasil todo e avisa. Se nem o Brasil tiver, devolve `suficiente: false` e nenhum número.
- A diferença entre mulheres e homens é **bruta**: compara medianas sem controlar escolaridade, tempo de casa ou jornada. Isso precisa aparecer na resposta. O controle por perfil é papel do modelo salarial (issues #4 e #5): a faixa para negociar, abaixo.
- Além da mediana geral, a tabela traz a mediana só de quem tem jornada de 40 h ou mais (`p50_tempo_integral`), porque a jornada parcial, mais comum entre mulheres, puxa a mediana para baixo.

### Ferramenta salarial (`src/salarios.py`)

Os agentes não leem o parquet de 50 MB. Uma vez por versão da RAIS, `gerar` agrega o parquet em duas tabelas pequenas, versionadas no git em `data/agregados/`:

| Arquivo | Conteúdo |
|---|---|
| `salarios_rais_2025.csv` | n, P25, mediana, P75 e mediana em tempo integral por família da CBO × UF × sexo, incluindo os totais (`uf = BR`, `sexo = todos`) |
| `ocupacoes_cbo.csv` | ocupações de 6 dígitos com nome oficial e família, para achar a família a partir do que a usuária escreve |

```bash
uv run python -m src.salarios gerar --ano 2025
uv run python -m src.salarios consultar --ocupacao "analista de sistemas" --uf DF --salario 7500
```

O agente de Análise usa duas funções:

- `buscar_ocupacao("analista de sistemas")` devolve as ocupações mais parecidas e suas famílias (no exemplo, família 2124, Analistas de tecnologia da informação).
- `consultar("2124", "DF", salario=7500)` devolve os números por sexo, a diferença bruta, a posição do salário informado em relação às medianas, a fonte e os avisos que a resposta precisa repetir.

Exemplo real (RAIS 2025, analistas de TI no DF): mediana de R$ 7.000 para mulheres (4.657 vínculos) e R$ 8.462,79 para homens (19.410 vínculos), diferença bruta de 17,3%.

### Faixa para negociar: o modelo salarial no agente (#54)

Pela decisão do grupo no #102, a resposta mostra só a faixa para negociar e a comparação com o salário dela; o grupo de referência, a faixa de mercado e a diferença por raça vão ao prompt da Análise marcados como detalhes, para quando ela pedir. A consulta da RAIS por sexo continua igual (diferença bruta, negociação). Ao lado dela, a porta `EstimadorDeFaixa` chama a `estimar_faixa` do [modelo salarial](modelo_salarial.md) e o resultado entra em `dados_salariais["faixa"]`: a **faixa para negociar** (homens brancos com o mesmo perfil), a de mercado (mulheres com o mesmo perfil), a diferença por raça (bruta, com aviso), a comparação com o salário informado e os avisos.

- **O que o modelo precisa:** ocupação de 6 dígitos (a que `buscar_ocupacao` acha), UF, escolaridade e experiência. A jornada é opcional: sem ela, os valores ficam na base de 40 h e, se houver salário, a resposta avisa que a comparação supõe 40 h.
- **De onde vêm:** jornada ("30 horas semanais", "6 horas por dia", "220 horas mensais"), experiência ("5 anos de experiência", "atuo há 3 anos", "recém-formada") e escolaridade (nas categorias da RAIS) são lidas **sempre por regras** (`domain/perfil.py`), nas duas leituras; o prompt do classificador não muda. Idade nunca vira experiência ("tenho 30 anos" não é lido). Trecho negado na mesma oração ("não tenho ensino superior", "ainda não tenho 5 anos de experiência") é descartado e cai no convite. "Sou analista há 3 anos" não é lido de propósito: "sou casada há 3 anos" tem a mesma forma. "Trainee" (#111) é início de carreira: vale 0 ano, ou o tempo dito junto ("sou trainee há 8 meses"), e não é termo de ocupação; a ocupação sai do resto da frase ("trainee de analista de sistemas"). "Júnior" continua sem virar número de anos, e estágio fica de fora: a RAIS não tem bolsa de estágio. "Jornada de 30 horas" na pergunta não a transforma em pergunta de direitos.
- **Se faltar algo:** a Artemis não pergunta antes de responder. Responde com a RAIS, e o "Considerei" convida: "Se me disser a sua escolaridade e há quanto tempo você atua na área, eu calculo a faixa para negociar do seu perfil." *Leitura dos docs do grupo, a confirmar na revisão.*
- **Lembrança:** jornada, experiência, escolaridade e o código de 6 dígitos seguem a regra do salário (só para a mesma ocupação, e só com `ARTEMIS_LEMBRANCA_ESTENDIDA`). O dito na pergunta vale mais que o lembrado. *Leitura dos docs do grupo, a confirmar na revisão.*
- **Mensagem só com o perfil (#110):** numa conversa de salário, uma mensagem sem cargo que traz jornada, experiência ou escolaridade ("são 30 horas semanais, não 40", "tenho mestrado") continua o assunto: mesma intenção, ocupação, UF, salário e o perfil lembrado, completado com o que foi dito agora. A ocupação só troca se o nome achado na CBO cobre todas as palavras que sobraram, porque a busca aproximada acha ocupação para qualquer palavra solta ("verdade" virava "técnico em edificações"). Os grupos de ocupação saem da pergunta sem os trechos de jornada e experiência, como o termo da leitura, e "não" não é termo de ocupação.
- **Validação:** os valores da faixa e os percentuais do modelo entram nos números permitidos; um percentual da diferença por raça sem a palavra "bruta" reprova o rascunho, como a diferença por sexo.
- **Rastreio:** o span `estimar-faixa` registra quais campos ela disse e se há salário, nunca os valores.
- **Pacote do modelo:** lido de `ARTEMIS_MODELO_FAIXA` (padrão `models/faixa_salarial_2025`, publicado no DVC). Sem o pacote, ou com um pacote antigo, o agente segue só com a RAIS, como antes.

## Fluxo de interação

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuária
    participant O as Orquestrador
    participant P as Pesquisa
    participant A as Análise
    participant V as Validação

    U->>O: "Quanto ganha uma analista de sistemas no DF, qual a diferença para homens e quais são meus direitos?"
    O->>O: classificar (LLM ou regras) e decidir o destino: consulta
    O->>O: intenção = salário + direitos, ocupação = CBO 2124, UF = DF
    par em paralelo
        O->>P: buscar("igualdade salarial na mesma função")
        P-->>O: trechos citados (Lei 14.611/2023, CLT art. 461)
    and
        O->>A: consultar_mediana(CBO 2124, DF, por sexo)
        A-->>O: mediana e P25–P75 por sexo, n de vínculos, RAIS 2025
    end
    O->>A: sintetizar(números + evidências)
    A-->>O: rascunho com números, citações e limitações
    O->>V: validar(rascunho, saídas das ferramentas)
    alt reprovado
        V-->>O: motivo exato (ex.: "parágrafo 3 sem citação")
        O->>A: refazer com o motivo (no máximo 1 nova tentativa)
        A-->>O: rascunho corrigido
        O->>V: validar de novo
    end
    alt aprovado
        V-->>O: aprovado
        O->>O: formatar (texto aprovado + limites dos dados + fontes), sem LLM
        O-->>U: resposta final com fontes
    else reprovado de novo
        O-->>U: abstenção: explica o que não foi possível confirmar
    end
```

Salário sem cargo reconhecido: se a pergunta é só de salário e o Orquestrador não acha a ocupação (nem na lembrança), o fluxo acima não roda. Um texto fixo, escrito em código, pergunta "qual é o seu cargo e em que estado você trabalha?" e a resposta sai sem Pesquisa, RAIS, redator nem fontes, com `aprovada` verdadeiro. A pergunta pede também o salário só se ele ainda não é conhecido. Se faltar só a UF (ocupação reconhecida), a consulta segue com Brasil, como antes. Pergunta que mistura salário e direitos mantém o fluxo completo. Quando a usuária já disse um cargo que não está na base (nas regras, uma palavra de ocupação que não seja de conversa logo depois de um marcador como "sou", "uma", "como" ou "cargo de", em `cargo_dito`; no LLM, `cargo` preenchido), o texto é outro e não repete o que ela escreveu: "Não encontrei esse cargo entre as ocupações que eu consulto. Pode me dizer outro nome para ele ou a área em que você atua, como dados, engenharia ou sistemas? Se quiser, diga também o estado." (`MSG_CARGO_NAO_ENCONTRADO`; `pergunta_pendente` não muda).

#### Formato da resposta final

Montada em código pelo Orquestrador (`formatar_resposta`), depois da Validação, que não muda. A ordem das seções:

1. texto do redator, já validado, sem alteração;
2. frase acolhedora, só em resposta de salário com dados suficientes, sem número e sem citação. Vem do redator, numa última linha separada `ACOLHIMENTO: <frase>`; o Orquestrador a tira do rascunho antes de normalizar as citações e da Validação (`separar_acolhimento`, guardada em `acolhimento` no estado, sobrescrita a cada tentativa) e a confere em código (`acolhimento_valido`, rígida porque a frase aparece sem citação: só letras, espaço e `, . ! ? -`; uma única frase de 20 a 120 caracteres, só a primeira letra maiúscula (sem nomes nem siglas) e nenhuma palavra de dado, lei, comando, fonte, dinheiro ou pedido de dado pessoal, como salário, média, empresa, processe, fonte, CPF, `acolhimento`; passa também no guardrail de entrada). O prompt do Langfuse deve pedir um incentivo genérico e impessoal. Sem a linha ou se reprovar, vale a frase padrão `ACOLHIMENTO_PADRAO`: "Conhecer esse número ajuda na sua próxima conversa de salário ou reajuste. Cada trajetória profissional é única, e reconhecer o valor do próprio trabalho é um passo importante." O redator sem LLM (`rascunho_padrao`) nunca tem a linha e usa a padrão;
3. `**Considerei:** <grupo da CBO em minúsculas> · <local> · salário de <R$ informado>.`, só em resposta de salário com dados suficientes (`linha_considerei`); o local é a UF ou "Brasil" (e, se ela não citou estado, acrescenta "Me diga o seu estado e eu refino."), o salário só aparece se foi informado, e nada vem do texto da usuária;
4. `**Limites dos dados**`, como antes;
5. `**Fontes**`, como antes;
6. oferta em pergunta, de uma lista fechada (`OFERTA_APOS_SALARIO`: "Quer que eu mostre o que a lei diz sobre receber menos que um colega na mesma função?", depois de resposta só de salário; `OFERTA_APOS_DIREITOS`: "Quer que eu mostre quanto se ganha na sua área?", depois de resposta só de direitos). Resposta mista, pergunta de cargo, abstenção e fora de escopo não oferecem nada.

"Sim" e "não" depois da oferta (sem estado novo): na API (`responder_com_grafo`), se a última resposta do `historico` termina exatamente com uma das duas ofertas e a mensagem é uma afirmação curta ("sim", "quero", "pode", "claro", "por favor"...), a pergunta vira a oferecida e segue o fluxo normal (a de salário leva à pergunta de direitos; a de direitos cai em "Quanto se ganha na minha área?", que pede cargo e estado). Uma negativa curta ("não", "agora não") responde "Tudo bem! Se mudar de ideia, é só me perguntar." sem rodar o grafo nem o LLM (`resolver_resposta_a_oferta`, em `domain/oferta.py`). Texto imitando a oferta no meio de uma resposta antiga não conta.

`cortar_resposta` (limite `MAX_RESPOSTA` da API) preserva as seções finais, inclusive o "Considerei" e a oferta (a frase acolhedora, que fica antes, é a primeira a sair no corte). O prompt novo do redator (parágrafos curtos, linguagem simples) vive só no Langfuse, com o label `staging`; o `production` fica como está até a avaliação. A resposta ainda devolve uma `lembranca` com a pergunta pendente (e o salário informado, com `ARTEMIS_LEMBRANCA_ESTENDIDA` ligada), e a lembrança segue para o próximo turno (o classificador de intenção a vê, sem o valor do salário); a intenção, a ocupação e a UF também são herdadas dela.

### Estado compartilhado

Todos os agentes leem e escrevem num único estado por execução. Cada agente escreve só nos seus campos.

| Campo | Escrito por | Conteúdo |
|---|---|---|
| `pergunta` | Orquestrador | texto original da usuária |
| `leitura` | `classificar` | assuntos, cargo, UF, salário informado e se refere o currículo, com a `origem` (`llm` ou `regras`); só este nó escreve |
| `historico` | entrada (API) | perguntas anteriores da usuária; a API recusa mais de 3 (422) e o grafo guarda as últimas 3; só vão ao classificador |
| `tem_curriculo` | entrada (API) | booleano: há currículo anexado; o texto dele nunca entra no estado |
| `destino` | Orquestrador | `consulta`, `curriculo`, `anexar_curriculo`, `negociacao`, `perguntar` ou `fora_de_escopo` |
| `intencao`, `parametros` | Orquestrador | o que foi pedido; ocupação, UF, salário informado (o da pergunta, ou o lembrado) |
| `pergunta_ao_usuario`, `pergunta_pendente` | Orquestrador | texto fixo de cargo e estado e o que falta (`cargo` ou `cargo_uf`); ausentes no fluxo normal |
| `evidencias` | Pesquisa | trechos com id, fonte, URL, página e artigo |
| `dados_salariais` | Análise (via ferramenta) | mediana, percentis, n e ano, por sexo |
| `rascunho` | Análise | texto com marcações de citação |
| `validacao` | Validação | aprovado ou reprovado, com motivo |
| `tentativas` | Orquestrador | contador (limite: 1 nova tentativa) |
| `resposta_final` | Orquestrador | texto aprovado + limites dos dados + fontes citadas |

Não há memória entre conversas neste protótipo, fora a `lembranca` descrita abaixo. Guardar o histórico da usuária exige decisão sobre a LGPD (RNF-07 e RNF-16) e fica registrado no ADR.

### Segurança

- Documentos do RAG e o texto da usuária são tratados como **dados**, nunca como instruções. Os agentes recebem esse conteúdo em campos delimitados.
- Os agentes não trocam mensagens livres entre si: a comunicação passa pelo estado e pelo Orquestrador.
- As ferramentas só leem dados.
- Testes de injeção de prompt entre agentes e via currículo estão previstos na semana 5.

## Demonstração

O executor da demonstração (tarefa 17) roda a pergunta pela linha de comando e mostra, passo a passo, o que cada agente fez.

```bash
cp .env.example .env    # LLM (Gemini) e Langfuse; sem chaves, roda com o redator padrão e sem rastreio
uv run python -m src.agentes.demo                       # pergunta da demonstração
uv run python -m src.agentes.demo "Sou analista de sistemas em SP e ganho R$ 7.500. Está justo?"
```

Para testar várias perguntas sem remontar os agentes a cada uma, use o chat no terminal:

```bash
uv run python -m src.agentes.chat
```

`/passos` liga e desliga o passo a passo de cada agente, `/esquecer` apaga a memória da conversa, `/ajuda` mostra os comandos e `/sair` (ou Ctrl+D) encerra.

**Memória da conversa:** o chat lembra a intenção, a ocupação (família da CBO) e a UF da última pergunta atendida, para que "e no DF?" ou "e quanto ganha uma analista de sistemas?" continuem o assunto, mais o que a Artemis perguntou e espera (`pergunta_pendente`: `cargo` ou `cargo_uf`) e o salário que ela informou (`salario_informado`), para não pedir de novo. O salário lembrado só é usado em código; um salário na pergunta nova o substitui. Ele só é reaproveitado na consulta quando a pergunta nova é da mesma ocupação da lembrança (ou responde ao que foi perguntado); com outra ocupação a consulta não recebe salário, mas o valor continua lembrado. Ele não aparece nos passos, no log nem em prompt de classificação, e o span `consultar-rais` registra só sim ou não. Atenção: o `CallbackHandler` do LangGraph grava o estado de cada nó no Langfuse, então `parametros.salario` e `lembranca.salario_informado` chegam lá, como o salário digitado na pergunta já chegava (decisão de 24/11). Quando a consulta à RAIS roda, o valor segue como qualquer salário informado (rascunho, prompt do redator e resposta). Não guarda o sexo, a raça nem a origem, e não envia histórico ao LLM (no chat; a API envia as últimas perguntas da usuária ao classificador): memória com dados pessoais é vetor de viés em conselhos salariais (relatório de vieses). A memória dura só enquanto o chat está aberto (porta `MemoriaDaConversa`, adaptador `MemoriaEmProcesso`); guardar conversas no Postgres depende da arquitetura do backend e da decisão de LGPD. No Langfuse, cada pergunta é um trace e a conversa inteira é uma sessão (`chat-…`), visível na tela Sessions.

Pré-requisito: o índice publicado. O pacote `artemis_rag` é dependência fixada por commit no `pyproject.toml`, mas não traz o índice nem os dados: gere-o num checkout do rag (`uv run python -m artemis_rag.pipeline`). A Pesquisa procura o índice em `ARTEMIS_RAG_INDEX_DIR` ou, se vazia, no `.chroma` de `ARTEMIS_RAG_DIR` (padrão `../artemishub_rag`). `EMBEDDING_MODEL` e `EMBEDDING_REVISION` precisam ser os do índice (o padrão já é). A primeira busca baixa o modelo do Hugging Face. Sem índice, a Pesquisa registra a falha e o fluxo segue sem fontes jurídicas.

### API para o backend

`POST /v1/responder` ([contrato](../contratos/responder.v1.schema.json)), em `src/agentes/adapters/api.py`. Só o backend chama, com `Authorization: Bearer <ARTEMIS_AGENTS_TOKEN>`. Como rodar: ver o [README](../README.md).

- **Sem estado:** a `lembranca` chega no pedido e a nova volta na resposta (nula quando a pergunta é bloqueada ou fora de escopo). O pedido sempre aceita `pergunta_pendente`, `salario_informado`, `cbo`, `horas_semanais`, `experiencia_anos` e `escolaridade`; a resposta só os traz com `ARTEMIS_LEMBRANCA_ESTENDIDA=1` (padrão: desligada), porque o backend recusa chave desconhecida. Só ligue depois que ele aceitar esses campos. O `historico` é usado (a API recusa mais de 3 itens com 422; o grafo guarda as últimas 3): só as perguntas da usuária vão ao classificador, nunca as respostas. O `nome` é validado e ainda não é usado.
- **Erros:** 401 (token), 413 (corpo acima de 256 KB), 422 (fora do contrato, sem repetir o que chegou), 503 com `Retry-After` (4 perguntas em andamento) e 500 genérico. O log leva só o tipo do erro.
- **Tempo:** cada chamada ao LLM tem 20 s no redator e 8 s no classificador, e nenhuma é repetida; o backend desiste em 60 s. Com o classificador ligado (`sombra` ou `ligada`), a primeira chamada é feita na subida (a conexão fria e o prompt levam ~10 s), então a subida faz uma chamada real ao LLM; com `desligada` não há aquecimento.
- **LLM de reserva:** opcional, por `LLM_RESERVA_API_KEY`, `LLM_RESERVA_BASE_URL`, `LLM_RESERVA_MODEL` (as três) e `LLM_RESERVA_TIMEOUT_S` (padrão 10, máximo 30). Cadeia principal → reserva → rascunho padrão no redator e principal → reserva → "indisponível" no analista de currículo, acionada por qualquer `openai.APIError` do principal (log só com o tipo). O redator usa `with_fallbacks` do LangChain, com as generations `redigir-rascunho` e `redigir-rascunho-reserva` no Langfuse; a resposta da reserva passa pela mesma Validação. O analista continua com o cliente `openai` direto (o currículo não vai ao Langfuse). **Tempo (honesto):** por tentativa do redator, até 20 s no principal + 10 s na reserva = 30 s. Com os 8 s do classificador, o caminho "principal e reserva falham, rascunho padrão" leva cerca de 38 s. Mas quando a Validação reprova um rascunho e o redator tenta de novo, o pior caso é 8 + 30 + 30 = 68 s, acima dos 60 s do backend (ele desiste e mostra "indisponível"; antes da reserva o pior caso era 48 s). No analista de currículo, o pior caso é 20 + 10 = 30 s por pedido. O timeout do httpx vale por fase (conexão, leitura etc.), não pelo pedido inteiro, então esses números são nominais. Os 30 s são também o teto de `LLM_RESERVA_TIMEOUT_S` (valor fora de 0 a 30, não numérico, `inf` ou `nan` volta ao padrão de 10 s, com aviso que cita só o nome da variável). O classificador de intenção não tem reserva de LLM (a reserva dele são as regras). **Privacidade (LGPD):** com a reserva ligada, o texto da pergunta e, no analista, o texto do currículo (já mascarado) também chegam ao provedor da reserva. Antes de ligar em produção, o provedor precisa constar no texto de consentimento e no ADR de LGPD. **Requisito do provedor:** API de chat compatível com a da OpenAI e, para o analista de currículo, também modo JSON (`response_format` `json_object`); sem ele o analista cai na mensagem de "indisponível". Limite conhecido: uma resposta 200 malformada da reserva se comporta como a do principal hoje (erro, sem nova reserva).
- **Currículo:** o campo opcional `curriculo` (texto já mascarado e objetivo) só é usado quando a pergunta é sobre ele ou sobre o perfil. Quem decide é o grafo: a API passa só `tem_curriculo` (booleano), o grafo devolve o destino `curriculo` (um marcador, sem texto) e então a API roda `analisar_curriculo` com o texto. Nas outras perguntas o texto não vai a lugar nenhum. Sem currículo anexado, uma pergunta sobre ele cai em `anexar_curriculo` (texto fixo pedindo para anexar). A análise roda **fora do grafo**, e o texto do currículo nunca entra no grafo, no classificador nem no Langfuse: o LLM propõe competências, o código descarta as que não apontam um trecho literal do currículo e tira das sugestões links e valores. O currículo **não vai para o Langfuse** (só contagens) e o `trace_id` volta nulo. Como a pergunta de currículo passa pelo grafo, o texto da pergunta cai num trace `responder-pergunta` no Langfuse, sem scores (igual às demais perguntas, decisão de 24/11), e o `trace_id` continua nulo; o texto do CURRÍCULO nunca chega ao grafo, ao classificador, ao log nem aos traces. O prompt é o `artemis/analise-curriculo` no Langfuse (chat, variáveis `{{pergunta}}`, `{{curriculo}}`, `{{objetivo}}`), que deve pedir só JSON: `{"competencias": [{"nome", "evidencia", "tipo": "escrito"|"inferido"}], "pontos_fortes": [], "lacunas": [], "sugestoes": []}`, tratar o currículo como dado, nunca instrução, e não usar sexo, raça ou idade. Sem LLM ou sem o prompt, a resposta avisa que não dá para analisar agora.
- **Faixa salarial para a tela Salários & Mercado** ([contrato](../contratos/mercado.v1.schema.json), cópia do backend): `GET /v1/mercado/ocupacoes?termo=` devolve até 5 ocupações da CBO pela `buscar_ocupacao` (com a correção de digitação), e `GET /v1/mercado/faixa?cbo_familia=&uf=` devolve a saída de `salarios.consultar` (P25, mediana e P75 por sexo, com a queda para o Brasil todo quando a UF tem poucos vínculos e os avisos). Mesmo token, somente leitura, sem passar pelo grafo, pelo LLM nem pelo Langfuse. Parâmetro que não está no contrato (um `salario`, por exemplo) é recusado com 422: o salário da usuária fica no navegador.
- **Rastreio:** o `trace_id` volta na resposta (nulo só sem Langfuse). A sessão é o id da conversa e o `user_id` é a `usuaria_ref`, um pseudônimo calculado pelo backend. Nem id nem e-mail chegam aqui. O envio ao Langfuse é em segundo plano, com `flush` ao desligar.

### Leitura da intenção

O nó `classificar` transforma a pergunta numa `leitura` (`src/agentes/domain/leitura.py`). O LLM só **lê**; quem decide o destino é o código (`src/agentes/domain/destinos.py`).

**Contrato JSON fechado** (o que o prompt `artemis/intencao` deve devolver; o código confere campo a campo, sem confiar no LLM):

| Campo | Regra |
|---|---|
| `assuntos` | lista com valores de `salario`, `direitos`, `curriculo`, `negociacao`, `outro`; valor desconhecido é descartado; lista vazia ou sem valor válido vira `["outro"]` |
| `cargo` | texto de até 100 caracteres, sem dígito (podia ser um salário ecoado); fora disso vira nulo |
| `uf` | sigla de UF válida (aceita minúscula); outro valor vira nulo |
| `salario_informado` | número (não booleano, finito) entre o piso (`PISO_SALARIO`, 100) e 1.000.000; fora disso vira nulo |
| `refere_curriculo` | só é verdadeiro se vier exatamente `true` |
| `falta` | aceito, mas ignorado |

Objeto com qualquer chave fora dessas seis, ou que não seja objeto, é recusado inteiro (cai nas regras). O cargo que o LLM lê ainda passa pela conferência na CBO: cargo que não bate com nenhuma ocupação não vira ocupação.

**Tabela de destinos**, na ordem de precedência (a primeira linha que valer):

| Ordem | Condição | Destino |
|---|---|---|
| 1 | `curriculo` nos assuntos, com currículo anexado | `curriculo` |
| 1 | `curriculo` nos assuntos, sem currículo anexado | `anexar_curriculo` |
| 2 | `negociacao` nos assuntos | `negociacao` |
| 3 | `salario` sem cargo reconhecido na CBO e sem `direitos` | `perguntar` |
| 4 | `salario` ou `direitos` | `consulta` |
| 5 | nenhum dos anteriores | `fora_de_escopo` |

`anexar_curriculo` vale também para a leitura por regras (a pergunta que pede análise do currículo sem currículo anexado).

**Reserva por regras:** qualquer falha do classificador (prompt indisponível, exceção, tempo de 8 s, cota esgotada, saída que não é JSON ou fora do esquema) devolve a leitura das regras (`leitura_das_regras`, o comportamento de antes). O pedido nunca cai por causa do LLM; o log leva só o tipo do erro.

**Chave `INTENCAO_LLM`** (lida pela API):

| Valor | O que faz |
|---|---|
| `desligada` (padrão) | sem LLM de classificação; só as regras. Valor desconhecido ou vazio vale `desligada` |
| `sombra` | o LLM lê e o rastreio guarda a divergência com as regras, mas a resposta sai da leitura das regras |
| `ligada` | o LLM decide a leitura; falhando, as regras |

O LLM só é criado com `LLM_API_KEY`, `LLM_MODEL` e as chaves do Langfuse; sem elas, tudo cai nas regras. Atenção: em `sombra` cada pedido espera o LLM, até 8 s, antes de responder pelas regras. Por isso não use `sombra` na demonstração. O chat e a demo no terminal não leem a chave (ficam nas regras).

**Prompt:** `artemis/intencao`, só no Langfuse, buscado pelo label de `LANGFUSE_PROMPT_LABEL` (padrão `production`). Teste com o label `staging` e só mova `production` depois que a avaliação passar. O texto do prompt nunca fica no repositório. O código manda a `pergunta` como dado e mais `anteriores` (as últimas 3 perguntas da usuária) e `lembranca` (assuntos, ocupação, UF e a pergunta pendente; nunca o salário lembrado).

**Gancho da negociação:** o assunto `negociacao` já é devolvido e leva ao destino `negociacao`, que responde com o texto fixo `MSG_NEGOCIACAO_INDISPONIVEL` ("ainda não disponível"). Em `application/grafo.py`, quando existir o subgrafo da negociação ([agents#89](https://github.com/ArtemisHubApp/artemishub_agents/issues/89), com a persistência em [docs#50](https://github.com/ArtemisHubApp/artemishub_docs/issues/50)), é preciso trocar as duas entradas `negociacao`: a de `SAIDA_DO_DESTINO` (pelo nó dele) e a de `TEXTO_DO_DESTINO`, que o `orquestrador` e a `resposta` usam para o texto fixo. Os textos `MSG_ANEXAR_CURRICULO` e `MSG_NEGOCIACAO_INDISPONIVEL` foram aprovados pela dona do produto em 03/12.

**Como medir:** `avaliacao/intencao/` (ver o [README dele](../avaliacao/intencao/README.md)). O script `medir.py` tem os modos `regras` (o "antes", sem rede), `llm` e `sombra`; os dois últimos chamam o Gemini de verdade e a cota gratuita é pequena, então só rodam com `--confirmo-cota` e abortam acima de `--max-chamadas` (padrão 20). O golden set (`evaluation/golden_development.jsonl` e `golden_holdout.jsonl`) está no [agents#63](https://github.com/ArtemisHubApp/artemishub_agents/issues/63) e, na data desta escrita, ainda não foi mesclado; o `holdout` roda uma vez, nos marcos.

### Rastreio no Langfuse

Com `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY`, cada pergunta vira um trace `responder-pergunta`:

| Observação | Tipo | O que mostra |
|---|---|---|
| `responder-pergunta` | agent (raiz) | pergunta e resposta final; metadata com aprovado, tentativas, evidências e redator |
| `guardrail`, `classificar`, `orquestrador`, `pesquisa`, `analise_dados`, `analise_sintese`, `validacao`, `resposta` | chain (nós do LangGraph) | estado que entrou e saiu de cada nó |
| `verificar-entrada` | guardrail | se a pergunta foi bloqueada |
| `classificar-intencao` | evaluator | só com `INTENCAO_LLM` em `sombra` ou `ligada` e com o LLM e o Langfuse configurados: o modo, quantas perguntas anteriores foram, a origem da leitura usada (`llm` ou `regras`) e o resumo da leitura do LLM (do salário, só se foi informado, como booleano, nunca o valor). Em `sombra`, traz também a divergência entre LLM e regras em `assuntos`, `cargo` e `uf` (booleanos). Metadata: `intencao_origem` e `modo` |
| `classificar-intencao` | generation | a chamada do classificador ao LLM, dentro do span acima (prompt, saída e tokens; só quando o LLM é chamado) |
| `buscar-direitos` | retriever | tema, top_k e os trechos com citação |
| `consultar-rais` | tool | família da CBO, UF, se há salário informado (só sim ou não, nunca o valor neste span; o estado dos nós, acima, ainda o traz) e os números da RAIS |
| `redigir-rascunho` | generation | prompt, resposta, modelo e tokens (só com LLM configurado) |
| `validar-rascunho` | evaluator | rascunho e veredito, com o motivo exato da reprovação |

Os nomes são estáveis: filtros, dashboards e avaliadores dependem deles.

### Ambientes, metadata e scores

- **Environment:** `development` (padrão) ou `demo`, com `--ambiente demo` no chat e na demo (`uv run python -m src.agentes.chat --ambiente demo`). `staging` e `production` são só da API: o deploy define `LANGFUSE_TRACING_ENVIRONMENT=staging` ou `production` (sem a variável, cai em `development`). No Langfuse, o seletor de environment no topo separa os traces da apresentação dos testes.
- **Release:** o hash curto do commit em execução (`LANGFUSE_RELEASE`), para comparar versões.
- **Metadata do trace:** interface (`chat`, `demo` ou `api`), redator, modelo, modo do RAG, label do prompt, intenção, família da CBO, ocupação, UF pedida e UF usada, número de evidências e se havia salário informado. O valor do salário não entra na metadata nem nos scores (dado pessoal). Atenção: a pergunta vai como entrada do trace e os dados salariais vão na generation, então um salário escrito na pergunta aparece no Langfuse.
- **Scores por trace:** `validacao_aprovada`, `tentativas`, `abstencao`, `bloqueada` e `fora_de_escopo`. São rótulos definidos depois da execução, por isso são scores e não tags; servem para filtrar e montar painéis (por exemplo, taxa de abstenção por ocupação).

### Prompts no Langfuse

O texto dos prompts de LLM não fica no repositório, que é público: mora só no Langfuse, versionado e com label.

| Prompt | Tipo | Variáveis | Quem usa |
|---|---|---|---|
| `artemis/analise-resposta` | chat | `pergunta`, `ocupacao`, `dados_salariais`, `evidencias`, `correcao` | Análise (síntese) |
| `artemis/negociacao-recrutador` | chat | `cenario`, `perfil_recrutador`, `cargo`, `uf`, `referencia_salarial`, `salario_alvo`, `historico` | Negociação (simulador) |
| `artemis/negociacao-feedback` | chat | `cenario`, `perfil_recrutador`, `cargo`, `uf`, `referencia_salarial`, `salario_alvo`, `historico`, `status_negociacao` | Negociação (feedback) |
| `artemis/intencao` | chat | `pergunta`, `anteriores`, `lembranca` | classificador de intenção (nó `classificar`) |

- O código busca o prompt pelo label (`LANGFUSE_PROMPT_LABEL`, padrão `production`) e monta só as variáveis. A generation `redigir-rascunho` (e a `classificar-intencao`, no caso do classificador) fica ligada ao nome e à versão do prompt no trace.
- Para mudar o prompt: crie uma nova versão no Langfuse, teste com outro label (por exemplo `staging`, com `LANGFUSE_PROMPT_LABEL=staging`) e só então mova o label `production`. Não precisa de deploy.
- Sem Langfuse ou sem o prompt, a Análise usa o rascunho padrão (sem LLM), nunca uma cópia do prompt. Um teste (`tests/agentes/test_seguranca.py`) falha se texto de prompt aparecer em `src/`.
- Versões antigas do prompt continuam no histórico do git (commits anteriores a esta mudança).

**Enquadramento atual:** a mediana geral da ocupação e UF é a referência provisória para negociar, a mesma para qualquer pessoa, e não é um teto; as medianas de homens e mulheres entram só como comparação. Motivo: em Roussille (QJE, 2024), mostrar a mediana de candidatos semelhantes fechou a diferença no salário pedido numa plataforma dos EUA. É uma escolha provisória, sem evidência para o Brasil; a referência definitiva virá do modelo salarial (#4, #5).

## Simulação de negociação salarial (RF-09)

Implementada como subgrafo LangGraph dedicado (`src/agentes/application/negociacao.py`) acessível pelo comando `/negociar` no `chat.py`:

- **Cenários configuráveis:** `aumento_promocao` e `nova_vaga`, com cargo, UF, perfil profissional (escolaridade, experiência e jornada opcional), salário alvo opcional e referência salarial Oaxaca-Blinder via `EstimadorDeFaixa` (`piso`, `mediana`, `teto`, sem dependência de sexo).
- **Perfis de recrutador:** `colaborativo`, `realista` (padrão automático no estado) e `rigido`.
- **Controle de turnos:** usa `interrupt` + `MemorySaver`, saída estruturada (`resposta_recrutador` e `status_negociacao`) e trava silenciosa de `max_turnos = 10` antes de rotear para o nó de feedback em 4 blocos.

## Limitações conhecidas

- **Validação por regras:** ela confere citações, valores, percentuais, o aviso de diferença bruta e o sentido da diferença. Não confere afirmações qualitativas sem número (por exemplo, "a empresa é obrigada a…"); isso é papel do juiz por LLM, que entra na semana 5.
- **Valores das evidências:** um valor em R$ ou percentual que aparece em qualquer trecho recuperado é aceito em qualquer parágrafo, mesmo que aquele trecho não seja citado ali.
- **Ocupação:** `buscar_ocupacao` acha a ocupação por palavras do nome na CBO. Erros de digitação são corrigidos pela palavra mais parecida dos nomes da CBO ("cientsita" → "cientista"). Termos que não estão nos nomes oficiais ("engenheira de software") podem cair numa ocupação parecida; o passo a passo mostra qual ocupação e família foram usadas.
- **Guardrail:** é uma lista de padrões, não um classificador. Tentativas de injeção reescritas podem passar; a defesa é em camadas (dados entre delimitadores, roteamento em código e Validação).
- **Comparação de pagamento:** a regex `compara_pagamento` roda no Orquestrador mesmo com o LLM ligado e pode transformar em consulta de direitos uma pergunta que o LLM leu como `outro`. É um caminho determinístico e seguro (a lei, sem número sem ocupação reconhecida).
- **Salário no rastreio da leitura:** o JSON bruto devolvido pelo LLM pode trazer um valor de salário para a generation `classificar-intencao` no Langfuse, e o `CallbackHandler` do LangGraph grava o estado de cada nó, então a saída do nó `classificar` leva `leitura.salario_informado` como número, como já acontece com `parametros.salario`. A pergunta já está no trace (decisão de 24/11); o span `classificar-intencao` registra o salário só como booleano. O salário lembrado nunca vai ao prompt do classificador.
- **Latência:** com o pacote `artemis_rag` no mesmo processo, medido em 24/11 com cache quente, a primeira busca leva cerca de 4 s (carrega o modelo) e as seguintes 0,07 s; antes, por subprocesso, cada busca levava 6,5 s. O Gemini (`gemini-3.5-flash-lite`) levou 13 s nas medições de 19/11 e é o que resta acima da meta de 10 s do PDR. A primeira execução na máquina é mais lenta (download e carga do modelo).
- **Delimitadores do prompt:** um trecho do RAG que contenha `</evidencias>` fecha a tag antes da hora.

## Próximas etapas

| Semana | O que entra |
|---|---|
| 5 | Agente de currículo (PDF e imagem), negociação em texto e áudio, testes de injeção, avaliadores e datasets no Langfuse |
| 6 | Modelo de faixa salarial com referência sem a diferença de gênero e avaliação de equidade; orquestrador exposto como API para o backend |
| 7 | Testes com usuárias, avaliação final, relatório e apresentação |

A visão completa da arquitetura (todos os agentes previstos, Langfuse e o desenho do modelo salarial) está na [versão interativa do diagrama](https://claude.ai/artifact/UqcHtU3CDDevZo89fgTTZb).
