# Design: embeddings de intenção e proteção da busca CBO

**Issue:** [artemishub_agents#92](https://github.com/ArtemisHubApp/artemishub_agents/issues/92), relacionada à [#62](https://github.com/ArtemisHubApp/artemishub_agents/issues/62) e à [#73/#77](https://github.com/ArtemisHubApp/artemishub_agents/pull/77).
**Classificação:** S3/R2 — introduz classificação local por embeddings e muda regras de extração/roteamento que afetam salários e direitos; requer revisão independente focada em vieses, regressões e avaliação.
**Baseline:** origin/staging em 6e4247c0dfa7b7536d48bdc50f5bcfa5e9f08316.
**Revisão da spec:** Amanda aprovou verbalmente a spec em 2026-12-03, conforme confirmação da responsável pela implementação. A aprovação foi registrada antes de iniciar alterações de código; a revisão independente no PR continua necessária para aceite conforme SDD.

## Intenção e comportamento atual

Concluir o handoff sem reabrir o ranqueamento por grupos entregue no #77. No baseline, “química”, “engenheira química” e “técnica química” já selecionam CBO 2132, 2145 e 3111. As variações de raça/cor testadas para cientista de dados retornam 2112 e os mesmos valores RAIS, mas os descritores ainda entram nos grupos de busca: branco é corrigido para banco. “Tecnologia” também gera tecnologio, que pode ser corrigido para tecnologo. Esses sinais indevidos não mudaram o primeiro resultado nos exemplos, mas devem ser removidos.

A regra de comparação de pagamento que chegou a staging no commit do #84 classifica comparação entre colegas como direitos e preserva salário quando a pergunta também pede valor. Não substituí-la pela regra simplificada do patch. Permanecem reproduzíveis falhas de intenção em “média salarial”, transparência salarial e pergunta sobre exame de gravidez. O relatório de desenvolvimento com RAG previamente preservado no SHA-base registrou g03 e g06 como falhas; g05 já não era falha de intenção nesse staging.

## Decisão proposta

### Busca ocupacional

- Preservar o ranqueador por grupos, desempate e interfaces string entregues no #77.
- Excluir da extração para busca os descritores de raça/cor da pessoa: branca/branco, negra/negro, preta/preto, parda/pardo, indígena e amarela/amarelo, incluindo flexões relevantes. Aplicar em termo_de_ocupacao() e grupos_de_ocupacao().
- No caminho agrupado, considerar o primeiro item como palavra original e os seguintes como variantes morfológicas geradas. Aplicar correção aproximada somente à palavra original; preservar variantes geradas sem correção. Assim, tecnologio não vira tecnologo, e a palavra original digitada como cientsita continua corrigível para cientista. Manter buscar_ocupacao(termo) e demais interfaces de string.

### Classificação de intenção

Definir a porta ClassificadorDeIntencao.classificar(pergunta: str) -> Intencao em src/agentes/application/portas.py. O adaptador localiza sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 na revisão e8f8c211226b894fcb81acc59f3b34ba3efd5f42, alinhada ao RAG fixado pelos agents. O cache local confirmou carga offline e vetores de 384 dimensões; CI não baixa pesos.

Descrições separadas para salário e direitos ficam em config/intencao_embeddings.json, com limiares de cosseno independentes (salário 0,49; direitos 0,49 na calibração atual). Para cada rótulo, o score é o maior cosseno entre a pergunta normalizada e cada descrição daquele rótulo; cada rótulo supera o próprio limiar de forma independente, permitindo intenção mista. Se ambos ficarem abaixo, retornar Intencao(False, False) (fora de escopo); baixa similaridade não aciona fallback. Se o modelo falhar ao carregar ou inferir, o grafo usa interpretar() como fallback. O MiniLM é opt-in por ARTEMIS_INTENCAO_EMBEDDINGS=1; o padrão permanece determinístico porque apenas quatro de oito paráfrases reservadas passaram. Completar apenas os sinais determinísticos ausentes (média salarial, transparência, multa, gravidez), preservando integralmente compara_pagamento() e o commit #84, inclusive pedido explícito de valor. Testar baixa similaridade e indisponibilidade como condições distintas.

Guardrail permanece antes do classificador; UF, salário e ocupação continuam extraídos deterministicamente. Para “e no DF?”, o mecanismo atual de memória restaura a intenção anterior quando a pergunta curta for fora de escopo. Injetar o adaptador na montagem de demo/chat, API e avaliação golden; testes de grafo usam classificadores falsos.

## Abordagens consideradas

- Só expandir regex: menor dependência, mas perpetua fragilidade semântica e acúmulo de exceções.
- Embeddings locais com fallback determinístico apenas por indisponibilidade (caminho de avaliação, opt-in): suporta execução sem provedor e intenção mista; os resultados das paráfrases ainda não sustentam que substitua as regras como padrão.
- Classificação por LLM: contradiz roteamento sem LLM, execução determinística e a restrição de chamadas a provedores; descartada.

## Avaliação e critérios de aceite

Comparar três variantes que partem do mesmo SHA de staging: comportamento original, regras determinísticas corrigidas e embeddings. Manter iguais executor, lockfile, catálogo RAIS, snapshot RAG e arquivos JSONL. Criar paráfrases de desenvolvimento, revisá-las independentemente e congelá-las antes do ajuste de limiares; elas serão avaliadas depois e não servirão para ajustar limiares. Na primeira rodada, quatro de oito paráfrases falharam; embeddings ficam opt-in e não são recomendados como padrão. Qualquer nova rodada de ajustes requer novos exemplos independentes. Não executar nem usar o holdout antigo.

- Descritores de raça/cor não aparecem na extração nem chegam à correção aproximada; variantes geradas não são corrigidas; cientsita continua encontrando cientista.
- Alterar só raça/cor não altera família CBO ou valores RAIS de cientista de dados.
- Química/engenheira química/técnica química seguem em 2132/2145/3111.
- Média salarial, transparência, multa, comparação entre colegas e teste de gravidez recebem as intenções esperadas; a comparação que também pede valor mantém salário + direitos.
- Vetores controlados provam pontuações independentes e intenção mista; baixo score resulta em fora de escopo; falha de carga/inferência aciona fallback.
- Guardrails e continuidade (“e no DF?”) continuam passando.
- Relatórios mostram ganhos, regressões e verificações puladas por caso/campo; registram se foi usado modelo ou fallback.
- Só desenvolvimento; sem LLM e sem holdout antigo.

## Proposta de ADR e revisão

Propor em artemishub_docs/docs/adr/ um ADR sobre classificação local de intenção por embeddings com limiares independentes e fallback determinístico. O número será o próximo livre no índice docs. Registrar modelo/revisão, carga local, baixa similaridade como fora de escopo, fallback apenas por indisponibilidade, alternativas regex/LLM, custos de cache/latência e calibração. Esta etapa não altera o repo docs.

Pontos para a revisão da Amanda antes da implementação: (1) lista de descritores excluídos e risco de remover ocupação legítima; (2) distinção entre palavra original e variantes geradas e preservação de cientsita; (3) independência das paráfrases e ausência de vazamento nos limiares; (4) estados baixa similaridade, indisponibilidade, guardrail e memória; (5) comparação por caso/campo e proposta de ADR.
