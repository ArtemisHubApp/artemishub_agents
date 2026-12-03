# Classificador de intenção e proteção da busca CBO — Plano de implementação

> **Revisão:** Amanda aprovou verbalmente a spec em 2026-12-03; a implementação local começou depois dessa confirmação. A revisão independente do código e das paráfrases continua pendente para o PR.

**Objetivo:** remover sinais pessoais da busca ocupacional e classificar salário/direitos com embeddings locais e fallback determinístico validado.

**Arquitetura:** o grafo depende de uma porta ClassificadorDeIntencao; um adaptador Sentence Transformers fornece pontuações independentes por rótulo. O caminho CBO preserva grupos e ranking do #77, e interpretar() permanece como fallback de indisponibilidade.

**Stack:** Python 3.12+, uv, pytest, Ruff, sentence-transformers (declarar dependência direta), MiniLM multilingual na revisão fixada pela spec.

**Spec:** docs/superpowers/specs/2026-12-03-classificador-intencao-embeddings-e-protecao-busca-cbo-design.md

## Restrições globais

- Base comum: SHA 6e4247c0dfa7b7536d48bdc50f5bcfa5e9f08316.
- Só desenvolvimento; holdout antigo não pode ser copiado, executado ou usado para ajuste.
- Sem provedores LLM e sem download obrigatório de pesos no CI.
- Modelo/revisão MiniLM: e8f8c211226b894fcb81acc59f3b34ba3efd5f42.
- Mesmo executor, JSONL, lockfile, catálogo RAIS e snapshot RAG nas três variantes.
- Hash inicial SHA-256 comum das três cópias do índice: `abaf9e819a13f66d3bfc69a5f7201afd3268b700cdd63fd32d5b0ea2946ad0a7`; snapshot completo `stem_career_docs_b325d4ece288424aa6da6edd2a46d44f`, dataset SHA `7a808432e9b22420e5de2a374caab05f5b847cde43752cf17a4f9bf432cb96dc`.
- Preservar regras de comparação do #84 e ranking agrupado do #77.

## Foco de revisão

- Raça/cor some antes da busca; teste confere exatamente os grupos enviados ao adaptador.
- Variantes geradas não são corrigidas; palavra original com erro continua corrigível.
- Similaridade é independente por rótulo; baixo score não se confunde com falha do modelo.
- Injeção não contorna guardrails, comparação de pagamento ou memória.

---

### Tarefa 1: Fixar baseline e testar a extração CBO

**Arquivos:** tests/agentes/test_intencao.py, tests/agentes/test_adaptadores.py, possivelmente tests/test_salarios.py.

- [x] Escrever testes que falham: branca/parda/negra não entram nos termos/grupos; variante derivada tecnologio não passa por fuzzy; palavra original cientsita continua corrigida.
- [x] Rodar uv run --locked pytest -q tests/agentes/test_intencao.py tests/agentes/test_adaptadores.py -k "raca or cor or variante or cientsita"; confirmar falhas específicas de exclusão/proveniência.
- [x] Alterar src/agentes/domain/intencao.py para excluir descritores em extração string e agrupada; em src/agentes/adapters/salarios_rais.py, corrigir fuzzy somente a forma original de cada grupo e preservar variantes geradas.
- [x] Repetir testes e consultas no catálogo real. Exigir 2132/2145/3111 para os três controles; cientista de dados com variação de raça/cor mantém família 2112 e valores RAIS idênticos; typo cientsita permanece corrigido. Não alterar src/salarios.py nem o ranking #77.

### Tarefa 2: Criar porta e adaptador de embeddings

**Arquivos:** criar src/agentes/adapters/classificador_intencao_embeddings.py, config/intencao_embeddings.json e tests/agentes/test_classificador_intencao.py; modificar src/agentes/application/portas.py, src/agentes/domain/intencao.py, pyproject.toml e uv.lock.

- [x] Definir protocolo ClassificadorDeIntencao.classificar(pergunta: str) -> Intencao e tipo explícito para indisponibilidade do adaptador.
- [x] Escrever testes com embeddings controlados: cosseno separado por label, cada rótulo isolado, intenção mista e ambos abaixo do limiar.
- [x] Escrever testes separados para baixa similaridade (fora de escopo, sem fallback) e modelo indisponível (sinaliza fallback).
- [x] Implementar carregamento preguiçoso do MiniLM fixado, vetores normalizados, cosseno e decisão independente por limiar; modelo nunca carrega no import. Vetores das descrições são armazenados por instância, com lock para inicialização concorrente.
- [x] Incluir descrições e limiares separados no JSON. Calibrar somente em desenvolvimento e congelar antes da avaliação por paráfrases.
- [x] Completar interpretar() apenas com sinais que faltam (média salarial, transparência, multa, gravidez), sem substituir compara_pagamento(). Testar comparação pura e comparação com pedido explícito de valor.
- [x] Declarar sentence-transformers como dependência direta e sincronizar lock com uv sync --locked --dev.

### Tarefa 3: Injetar no grafo e nas montagens

**Arquivos:** modificar src/agentes/application/grafo.py, src/agentes/demo.py, src/agentes/adapters/api.py; chat reutiliza demo.montar. Testar em test_grafo.py, test_chat.py, test_api_responder.py e test_memoria.py.

- [x] Adicionar parâmetro opcional de classificador a construir_grafo(..., classificador: ClassificadorDeIntencao | None = None).
- [x] Escrever testes com fake para salário, direitos, misto, fora de escopo e indisponibilidade; afirmar quais nós executam.
- [x] Escrever controles para guardrail, comparação sem valor, comparação com valor explícito e continuidade “e no DF?” com memória.
- [x] Implementar fallback somente na indisponibilidade; manter guardrail primeiro, extração de parâmetros determinística e mecanismo de memória.
- [x] Conectar adaptador em demo/montagem usada pelo chat e API. Confirmar que carregar módulos não baixa/carrega pesos.

### Tarefa 4: Comparar perfis e paráfrases sem vazamento

**Arquivos:** modificar src/agentes/golden_set.py; criar evaluation/intencao_parafrase_desenvolvimento.jsonl. O executor e evaluation/golden_development.jsonl do PR #63 só entram nos ambientes temporários, se ainda estiverem fora de staging; nunca copiar holdout para a branch.

- [x] Criar paráfrases de desenvolvimento sem usar holdout e fixar o hash do arquivo.
- [ ] Obter revisão independente da Amanda para o conjunto reservado.
- [x] Definir subconjunto de calibração (g01–g20) e arquivo reservado de paráfrases. Não reajustar limiares com as paráfrases; se falharem, manter regras como padrão ou obter novo conjunto independente.
- [x] Adicionar seleção comparativa staging, regras, embeddings no executor; aplicar o mesmo patch de executor aos três ambientes e verificar hash idêntico do executor, gabaritos, lockfile e dados.
- [x] Criar três worktrees temporárias a partir de 6e4247c0dfa7b7536d48bdc50f5bcfa5e9f08316; somente o código sob avaliação varia: original, determinístico corrigido ou embeddings.
- [x] Reutilizar catálogo RAIS e snapshot RAG completo stem_career_docs_b325d4ece288424aa6da6edd2a46d44f, dataset SHA 7a808432e9b22420e5de2a374caab05f5b847cde43752cf17a4f9bf432cb96dc; conferir partial=false e registrar hash de catálogo/índice por rodada.
- [x] Executar RedatorPadrao, sem credenciais; usar somente desenvolvimento. Salvar relatórios mesmo se executor retornar 1, registrando se embeddings reais ou fallback foram usados.
- [x] Comparar por caso/campo: g03, g05, g06, g09, pares demográficos, intenção mista, memória e paráfrases. Separar ganhos, regressões, falhas preexistentes e campos pulados. Não recomendar embeddings como padrão se paráfrases independentes ou casos existentes regredirem.

### Tarefa 5: Documentar, testar e revisar

**Arquivos:** atualizar README.md e docs/multiagentes.md; proposta ADR fica em issue/worktree própria do artemishub_docs, não nesta worktree.

- [x] Documentar modelo/revisão, configuração, fallback, ausência de download no CI e comandos da comparação.
- [ ] Preparar proposta ADR em docs após confirmar próximo número; atualizar guia do site se o escopo de arquitetura descrito mudar.
- [x] Rodar na worktree #92:

      uv sync --locked --dev
      uv run --locked pytest -q
      uv run --locked ruff check .
      git diff --check

- [ ] Encaminhar spec, plano, diff, três relatórios, hashes e proposta ADR para Amanda. Revisão do código e das paráfrases deve cobrir ranking, limiares, vazamento da avaliação, pares demográficos, memória e fallback. A revisão verbal da spec foi confirmada pela responsável em 2026-12-03; o aceite independente do código e do conjunto de paráfrases continua pendente.

## Resultado local

- Revisão verbal da spec registrada em 2026-12-03. Classificação S3/R2.
- Baseline SHA `6e4247c0dfa7b7536d48bdc50f5bcfa5e9f08316`; executor temporário SHA-256 `54d2e634a41b19c08ac1eec59dce1c74d43e53c21060e0ceaa18f78d7cd8833a`; JSONL SHA-256 `32a5d65611410ffa782cbde6e20f58afae94ea209e16671f983ee89d71e58cde`; lock SHA-256 `c0083f3ef8e3fcd24043d3da2c2ebeb701917bc764d9b931008fae1fc0f86638` nas três variantes.
- RAG completo: catálogo SHA-256 `9ad82d872c050e6db020caebc74033045468818518b8204b770776c3e28b059f`; cópias iniciais e hash após avaliação iguais. RAIS: `ocupacoes_cbo.csv` `2e00f70a46ebff3e5af4da8c3b6baf2cdfa4c001e8e864db9f06b40ef092b31d`; `salarios_rais_2025.csv` `a776bdf4394d0a595de2df55f378c798a2bdbae82be54aecf166ca8bf2fcd9b2`.
- Golden original: 18 ok, 2 falhas (g03/g06), 2 inconclusivos (g15/g16). Determinístico: 20 ok, 0 falhas, 2 inconclusivos. Embeddings: 20 ok, 0 falhas, 2 inconclusivos. g05, g07, g09, pares e fontes consultadas mantiveram os resultados esperados.
- Paráfrases reservadas passaram 4/8; falharam p02 (falso positivo de salário), p03 (intenção mista perdida), p04 (gravidez não reconhecida), p08 (comparação acionou salário). Não reajustar limiares com esse conjunto; embeddings continuam opt-in e não recomendados como padrão.
- MiniLM foi carregado da revisão fixada no cache local sob modo offline. A carga no caminho longo da worktree falhou por limite de caminho do Windows; a sincronização e execução funcionaram no ambiente temporário curto.
- Verificação final após a otimização: `uv run --locked pytest -q` → 406 passed, 1 skipped; `uv run --locked ruff check .` → All checks passed; `git diff --check` → código 0. O diff-check emite apenas avisos de normalização LF/CRLF do Git no Windows.
