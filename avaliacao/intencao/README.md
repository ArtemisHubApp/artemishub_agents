# Avaliação da leitura da pergunta (agents#86)

Mede o quanto a leitura da pergunta acerta, antes (regras) e depois (LLM) do classificador de intenção.

```
uv run python avaliacao/intencao/medir.py --arquivo avaliacao/intencao/casos_da_amanda.jsonl --modo regras
uv run python avaliacao/intencao/medir.py --arquivo <jsonl> [--arquivo ...] --modo llm --confirmo-cota [--max-chamadas 20] [--saida resultado.json]
```

Cada linha do JSONL segue o formato do golden set: `id`, `conversa` (falas da usuária; só a última é avaliada, as
anteriores montam a lembrança), `esperado` (`intencao`, `cbo_familia`, `uf_usada`). Extras: `com_curriculo: true`
(a usuária tem currículo anexado) e `esperado.destino` (`consulta`, `curriculo`, `anexar_curriculo`, `negociacao`,
`perguntar`, `fora_de_escopo`). Campo ausente ou nulo no esperado não entra na conta.

O grafo roda inteiro, sem o RAG (busca vazia), com a RAIS real e o redator padrão. A saída traz o acerto por campo e
os ids que falharam com esperado e obtido; nunca o texto das perguntas.

A `uf` observada segue a definição do runner do golden set (agents#63): é a `uf_usada` dos dados da RAIS só quando
eles são suficientes; senão, nula. A comparação diária com o runner do #63 usa a mesma definição. A `acao`
(`abster` ou `bloquear`) do golden set não é pontuada por este script.

## Modos

- `regras`: sem classificador; é o "antes". Sem rede e sem chaves.
- `llm`: classificador real (modo `ligada`); o LLM decide. É o "depois".
- `sombra`: o LLM roda, mas a decisão segue as regras (mede só a divergência no rastreio).

## Cota

`llm` e `sombra` chamam o Gemini de verdade e a cota gratuita é pequena. O script recusa rodar sem `--confirmo-cota`
e aborta se o número de falas passar de `--max-chamadas` (padrão 20). Precisa de `LLM_API_KEY`, `LLM_MODEL` e das
chaves do Langfuse no ambiente. Combine antes de rodar.

## Golden set

Os arquivos `evaluation/golden_development.jsonl` e `golden_holdout.jsonl` estão no PR da Ana Júlia (agents#63), não
aqui. O `development` serve para ajustar; o `holdout` roda uma vez, nos marcos, e nunca é usado para ajustar prompt
ou regra. Os casos de `casos_da_amanda.jsonl` são inventados (sem dado pessoal) e cobrem gíria, erro de digitação,
currículo e fora de escopo.
