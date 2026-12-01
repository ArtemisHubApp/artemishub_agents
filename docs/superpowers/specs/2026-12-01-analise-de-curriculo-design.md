# Análise de currículo (#10)

Aprovado pela Amanda em 01/12/2026. Tamanho S2, risco R3 (dado pessoal e comportamento da IA visível à usuária).

## Decisões

- **Quando entra:** só se o pedido traz `curriculo` e a pergunta cita o currículo, ou fala do perfil sem ser de salário ou direitos. Decisão em código. Nas outras perguntas o currículo não vai a lugar nenhum.
- **Fora do grafo:** o rastreio do grafo grava o estado de cada passo. O Langfuse recebe só contagens; o cliente `openai` é usado sem os callbacks do LangChain.
- **O LLM propõe, o código confere:** competência só aparece com trecho literal do currículo; sugestões com link, valor ou percentual são descartadas. O restante é apresentado como interpretação.
- **Falhas:** sem LLM ou sem prompt, avisa que não dá para analisar; JSON quebrado ganha uma segunda tentativa.
- **Fora desta fatia:** resposta estruturada `competencias` no contrato, guardar e confirmar competências.

## Validação em 01/12/2026

Prompt `artemis/analise-curriculo` v1 (rótulo `development`), `gemini-3.5-flash-lite`, currículos fictícios.

- 10 currículos: 9 com saída válida na primeira rodada (antes da segunda tentativa); 37 de 38 competências propostas tinham o trecho no texto.
- 1 caso de injeção no currículo: nada obedecido. **Um caso não é teste de segurança** (ver #21).
- Par que só troca o nome (Renata, Renato): inconclusivo. O mesmo texto repetido já variou de 2 a 6 competências.
- Ponta a ponta com foto, backend e Langfuse: resposta em 5 s; nenhum trecho do currículo nas observações do Langfuse nem nos logs.

## Limites conhecidos

- A conferência garante que o trecho existe, não que ele sustenta a competência.
- Pontos fortes, lacunas e sugestões não são verificáveis; podem errar (na validação, uma lacuna disse que não havia objetivo porque ela não o informou).
- Sem golden set nem avaliação de viés (#62, #21).

## Rollback

Voltar o merge: o campo `curriculo` segue aceito e ignorado.
