# Design: desambiguação de variantes morfológicas na busca CBO

**Issue:** [artemishub_agents#73](https://github.com/ArtemisHubApp/artemishub_agents/issues/73)
**Classificação:** S2/R2 — a regra muda a interpretação de texto da usuária e a família salarial escolhida; requer revisão focada em comportamento e regressão.
**Baseline:** `origin/staging` em `868925e07c794b4b777e285241a3661bb2b96fd0` (01/12/2026).

## Intenção e comportamento atual

`termo_de_ocupacao()` expande algumas palavras em formas usadas no masculino pela CBO. Em “química”, produz `quimica quimico`. `buscar_ocupacao()` soma uma ocorrência por token que aparece como substring no nome da ocupação e desempata por número de vínculos. Assim, “Engenheiro químico (indústria química)” recebe dois pontos pela mesma ideia e pode superar “Químico”. No baseline, “química” retorna CBO 2145; “engenheira química” retorna 2145, que é o resultado esperado.

## Decisão proposta

Representar a consulta internamente como **grupos de variantes**, mantendo a relação de origem e incluindo o termo original junto das formas CBO: `química → {quimica, quimico}`; `engenheira → {engenheira, engenheiro}`; `civil → {civil}`. Cada grupo é um único conceito lexical. Remover grupos repetidos (mesmo conjunto de variantes normalizadas), preservando a primeira ocorrência. Uma ocupação recebe no máximo um acerto por grupo, mesmo que seu nome contenha várias variantes ou repita o radical. Palavras diferentes continuam sendo grupos independentes.

Preservar os consumidores atuais: manter `termo_de_ocupacao(pergunta) -> str`, seu texto de saída e `buscar_ocupacao(termo, ocupacoes=None, limite=5) -> list[dict]` com as assinaturas existentes. Acrescentar um caminho interno explícito para grupos (por exemplo, helper `grupos_de_ocupacao` e `buscar_ocupacao_por_grupos`) e fazer o grafo/adaptador usá-lo. A API antiga de string continua válida e delega ao mesmo ranqueador, interpretando cada token fornecido como grupo independente, pois uma string plana não contém a proveniência das variantes. Não codificar regra específica para “química” ou para um ID CBO.

### Ordem de pontuação proposta

Normalizar nomes e variantes sem acento. Tokenizar nomes CBO em tokens alfanuméricos (`[a-z0-9]+`); um token do nome corresponde quando contém uma das variantes normalizadas, preservando o comportamento atual de correspondência por substring (por exemplo, singular/plural). Para cálculo da precisão, considerar apenas tipos de tokens substantivos distintos do título, excluindo exatamente `src.salarios.PALAVRAS_VAZIAS`; contar tipo repetido uma vez. Para cada candidato, calcular:

1. **Cobertura de conceitos:** maior quantidade de grupos distintos da consulta encontrados no nome; cada grupo soma no máximo 1.
2. **Precisão do título:** maior razão entre a quantidade de tipos de tokens substantivos distintos do nome CBO cobertos por qualquer variante e a quantidade total desses tipos no título; tokens funcionais não entram no denominador.
3. **Menor excesso substantivo:** menos tokens substantivos do título sem correspondência a um grupo. Este desempate distingue “Químico” (cobertura 1, título específico) de “Engenheiro químico” (mesma cobertura, mas “engenheiro” não foi pedido).
4. **Vínculos RAIS (`n`):** maior número de vínculos somente como desempate final, para manter o critério de suporte da base sem deixar volume suplantar aderência lexical.

Ordenar lexicograficamente pelos critérios acima, em ordem decrescente para cobertura/precisão e crescente para excesso, e então decrescente por `n`; em empate completo, ordenar por código CBO crescente. A cobertura precede a precisão para que uma consulta com dois conceitos distintos prefira uma ocupação que represente ambos a um título mais curto que represente apenas um.

### Por que os casos aceitos funcionam

- **“Química”**: há um grupo `{quimica, quimico}`. Tanto “Químico” (2132) quanto “Engenheiro químico” (2145) cobrem esse grupo uma vez. “Químico” tem precisão 1/1 e zero tokens substantivos excedentes; “Engenheiro químico” tem precisão menor e tokens não consultados (“engenheiro”; em nomes qualificados, também “indústria”). A família 2132 vence antes de consultar `n`.
- **“Engenheira química”**: há dois grupos, `{engenheira, engenheiro}` e `{quimica, quimico}`. “Engenheiro químico” (2145) cobre os dois; “Químico” (2132) cobre apenas o grupo químico. A cobertura primária escolhe 2145.
- **Generalização, “técnica química”**: a consulta gera `{tecnica, tecnico}` e `{quimica, quimico}`. “Técnico químico” (3111) cobre dois conceitos, cada um uma vez, mesmo com variantes femininas/masculinas fornecidas; não ganha quatro pontos. Frente a “Técnico de laboratório de análises físico-químicas (materiais de construção)” (3011), ambas cobrem os mesmos dois grupos, mas 3111 tem precisão maior e menos tokens substantivos excedentes. Teste com candidatos controlados deve provar também que repetir as variantes no mesmo nome não aumenta a pontuação do grupo.

## Escopo

**Dentro:** preservar os formatos públicos atuais; acrescentar representação agrupada no caminho do grafo até o adaptador/buscador; ranking determinístico; testes unitários e de integração local para CBO/RAIS e golden de desenvolvimento.

**Fora:** classificação de intenção, embeddings, alterações no catálogo/dados RAIS, CI, avaliação de texto gerado, fontes RAG e holdout. O índice RAG indisponível deve ser descrito como limitação da avaliação, não corrigido neste trabalho.

## Abordagens consideradas

- **Retirar a expansão no extrator:** não resolve por si só; no baseline, até a consulta simples “quimica” não prioriza consistentemente 2132.
- **Exceção para química ou CBO 2132:** passa o caso conhecido, mas não generaliza e fixa decisão lexical por profissão.
- **Grupos de variantes e ranking por cobertura/especificidade (recomendada):** preserva a proveniência das formas, evita evidência duplicada e permite que palavras distintas — como “engenheiro” — desambiguem a família. O custo é atualizar o caminho interno tipado do grafo/adaptador e seus dublês, mantendo APIs de string compatíveis.

## Critérios de aceite

- “Quanto ganha uma química na Bahia?” escolhe família 2132.
- “Quanto ganha uma engenheira química na Bahia?” continua escolhendo 2145.
- “Técnica química” escolhe família 3111 e teste prova que cada um dos dois grupos gera no máximo um ponto, independentemente do número de variantes correspondentes.
- `g09` preserva intenção mista e UF BA, seleciona 2132 e retorna exatamente as medianas do gabarito dentro da tolerância existente.
- `termo_de_ocupacao` e `buscar_ocupacao` continuam aceitando e retornando os formatos atuais; regressões cobrem esses contratos.
- Todos os casos de desenvolvimento e pares que passavam no baseline continuam passando após a correção. Falhas preexistentes de intenção e verificações de fontes puladas são contabilizadas separadamente.
- Nenhum teste ou ajuste utiliza holdout. Nenhum provedor LLM é chamado.

## ADR

Não se propõe ADR: a mudança corrige um algoritmo interno de busca e não altera arquitetura, stack, contrato entre repositórios ou processo.
