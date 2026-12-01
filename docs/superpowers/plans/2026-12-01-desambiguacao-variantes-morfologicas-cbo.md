# Plano: desambiguar variantes morfológicas na busca CBO

**Issue:** #73 · **Classificação:** S2/R2 · **Base da branch:** `origin/staging` em `868925e07c794b4b777e285241a3661bb2b96fd0`.
Executar após revisão/aprovação da spec. Implementar teste antes do código. Não usar holdout, não alterar CI, intenção, embeddings, texto de resposta ou fontes RAG.

## 1. Preparar avaliação pareada sem incorporar o PR #63

O executor e os JSONL do PR #63 não estão em `origin/staging`. Para comparação, criar dois worktrees descartáveis do mesmo SHA de staging: `baseline` limpo e `candidato`. Em cada um, copiar exatamente os dois arquivos necessários do checkout de referência imutável do PR `bff80a16cef0e4a8010f9d5a19487fed917aa6e6`: `evaluation/golden_development.jsonl` e `src/agentes/golden_set.py`. Não copiar nenhum arquivo de holdout. Assim, ambos usam o mesmo commit de código, executor e gabarito; só `candidato` recebe o patch da worktree desta issue. Não copiar os arquivos do PR para a branch de implementação.

Fixar SHA e origem dos arquivos no relatório da rodada. Instalar dependências em ambos a partir do `uv.lock` do mesmo SHA de staging (`uv sync --locked --dev`). Remover credenciais de ambiente e definir UTF-8; usar o redator determinístico padrão. Se o índice RAG não existir, registrar fontes como puladas (não comparar ausência de índice como regressão). Guardar saídas JSON detalhadas fora dos dois worktrees.

Exemplo PowerShell, substituindo os caminhos pela worktree desta issue e pelo checkout imutável do PR já existente:

```powershell
$repo = 'C:\Users\Administrador.MEDCOM001726\Documents\artemishub-worktrees\artemishub_agents\fix\73-desambiguar-variantes-cbo'
$ref = 'C:\Users\Administrador.MEDCOM001726\AppData\Local\Temp\artemishub-agents-pr63-checkout'
$baseSha = '868925e07c794b4b777e285241a3661bb2b96fd0'
$scratchRoot = Join-Path $env:TEMP 'agents-golden-73'
$before = Join-Path $scratchRoot 'before'
$after = Join-Path $scratchRoot 'after'
New-Item -ItemType Directory -Force -Path $scratchRoot | Out-Null
git -C $repo worktree add --detach $before $baseSha
git -C $repo worktree add --detach $after $baseSha
foreach ($dst in @($before, $after)) {
    New-Item -ItemType Directory -Force -Path (Join-Path $dst 'evaluation') | Out-Null
    Copy-Item (Join-Path $ref 'evaluation\golden_development.jsonl') (Join-Path $dst 'evaluation\golden_development.jsonl')
    Copy-Item (Join-Path $ref 'src\agentes\golden_set.py') (Join-Path $dst 'src\agentes\golden_set.py')
}
# Aplicar apenas os arquivos de código corrigidos da worktree #73 em $after.
uv --directory $before sync --locked --dev
uv --directory $after sync --locked --dev
```

Executar em processos PowerShell separados (ou definir a pasta antes de cada `uv run`); limpar chaves antes de rodar:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
'LLM_API_KEY','LLM_MODEL','LLM_BASE_URL','LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY',
'OPENAI_API_KEY','GEMINI_API_KEY','GOOGLE_API_KEY','LANGCHAIN_API_KEY' |
  ForEach-Object { Remove-Item "Env:$_" -ErrorAction SilentlyContinue }
Set-Location $before
uv run --locked python -m src.agentes.golden_set --saida (Join-Path $scratchRoot 'before.json')
Set-Location $after
uv run --locked python -m src.agentes.golden_set --saida (Join-Path $scratchRoot 'after.json')
```

O executor retorna código 1 quando encontra falhas; isso é resultado da avaliação, não erro de instalação. Registrar para cada rodada SHA, `com_rag`, total e campos detalhados. Não passar `--holdout`. Se o RAG estiver indisponível, comparar somente campos executados; listar as fontes puladas à parte.

## 2. Testes que devem falhar antes da correção

Criar primeiro regressões determinísticas no ponto mais baixo que possua os grupos de variantes e os nomes CBO:

1. Teste unitário do ranking usando o catálogo existente ou DataFrame pequeno: grupo `{quimica, quimico}` deve pontuar no máximo uma vez para cada candidato; “Químico” (2132) vence “Engenheiro químico” (2145) por especificidade quando a consulta tem só o grupo químico.
2. Teste de ranking com dois grupos `{engenheira, engenheiro}` e `{quimica, quimico}`: família 2145 vence 2132 por cobertura dos dois conceitos.
3. Generalização `técnica química`: grupos `{tecnica, tecnico}` e `{quimica, quimico}`; família 3111 vence e variantes repetidas não duplicam a contagem. Adicionar uma assertion explícita de pontuação por grupo, para o teste não depender só do ranking final.
4. Teste de compatibilidade: consumidores antigos continuam chamando `termo_de_ocupacao(str)` e `buscar_ocupacao(str, ...)` e recebem os formatos/tipos atuais.
5. Teste do grafo/adaptador provando que a representação agrupada chega ao ranqueador sem ser achatada no fluxo interno.

Rodar só os testes novos e confirmar que os casos que representam a correção falham antes da implementação, enquanto os testes de formato legado passam.

## 3. Implementar a mudança mínima aprovada

Adicionar representação interna dos grupos na extração; manter a função string existente como fachada compatível. Acrescentar o método de busca por grupos no adaptador e encaminhar os grupos pelo grafo/porta até o ranqueador. Atualizar dublês e tipos internos. Implementar pontuação pela ordem da spec: cobertura de grupos distintos → precisão de tokens substantivos → menor excesso substantivo → `n` → desempate estável por CBO. Cada grupo contribui no máximo uma vez por candidato. Não adicionar regra por palavra específica nem ID CBO. Não tocar no executor, nos JSONL, em prompts ou em dependências.

## 4. Revalidar de baixo para cima

1. Repetir os testes novos e direcionados; exigir que passem.
2. Executar `uv run --locked pytest -q tests/test_salarios.py tests/agentes/test_intencao.py tests/agentes/test_grafo.py` e depois `uv run --locked pytest -q`.
3. Reexecutar o golden apenas desenvolvimento em `$before` e `$after` do mesmo SHA, com os mesmos dois arquivos do PR #63 e configuração determinística. Confirmar que `g09` preserva intenção mista e BA, seleciona 2132 e retorna medianas femininas 5165.22, masculinas 6576.76, geral 5791.59 e diferença 21.5 (tolerância do executor 0.01).
4. Comparar relatórios JSON antes/depois: todos os casos individuais e pares que passaram no baseline devem seguir passando; as verificações de identidade de par devem seguir verdadeiras. O ganho esperado é `g09` deixar de falhar nos campos verificáveis; não exigir que falhas preexistentes de intenção desapareçam.
5. Reportar em seções distintas: (a) falhas de intenção que continuem em `g03`, `g05`, `g06`, `g07` ou novas; (b) campos de fonte `pulado` sem índice RAG; (c) resultados da busca/RAIS corrigidos. Não contar campo pulado como aprovação nem falha.

Baseline já reproduzido no SHA do PR #63: 17/22; falhas então observadas em `g03`, `g05`, `g06`, `g07` (intenção/ação) e `g09` (família e valores RAIS); pares `p01` e `p02` passaram. Fontes apareceram puladas em `g01` e `g05`–`g09`. A rodada pareada nesta tarefa deve recalcular o baseline sobre o SHA atual de staging, pois executor/gabarito serão sobrepostos ao código desse SHA; não assumir que a contagem anterior 17/22 se repete sem execução.

## 5. Documentar e revisar

Atualizar README/`AGENTS.md` do agents somente se a mudança modificar comandos ou instruções documentadas; explicar no PR se não houver atualização necessária. Abrir revisão por outra integrante com foco em pontuação, compatibilidade e mudança nos resultados salariais. Anexar SHA comum das rodadas, resumo before/after e campos pulados. A spec e este plano entram no mesmo PR da implementação. Não criar ADR, salvo se a equipe transformar a decisão em mudança arquitetural ou de processo.
