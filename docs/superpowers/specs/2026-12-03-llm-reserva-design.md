# LLM de reserva de outro provedor: design

Issue: [agents#60](https://github.com/ArtemisHubApp/artemishub_agents/issues/60) (aberta pela Amanda em 24/11; decisões lá e na #26). Tamanho S2, risco R3: o texto da usuária passa a poder ir a um segundo provedor. Parte da branch da #96.

## Por que

O modelo gratuito do Gemini falha de forma intermitente (cerca de 14% das chamadas do redator numa rodada de testes em 03/12, com latência de 1,7 a 10 s). Hoje, se falha, o redator cai direto no rascunho padrão, que é correto mas é o texto mais longo e mais técnico do sistema. Uma reserva de outro provedor reduz esse caso.

## Decisão

Cadeia: **principal → reserva → rascunho padrão**.

- A reserva é **só configuração** (qualquer provedor com API compatível com a da OpenAI, como a decisão de 24/11 prevê: o provedor, ainda não escolhido, é um valor de variável de ambiente). Variáveis: `LLM_RESERVA_API_KEY`, `LLM_RESERVA_BASE_URL`, `LLM_RESERVA_MODEL` (as três são obrigatórias; sem alguma, não há reserva) e `LLM_RESERVA_TIMEOUT_S` (padrão 10). **Desligada por padrão.**
- Usa o mesmo prompt do Langfuse (`artemis/analise-resposta`; prompts continuam só no Langfuse) e a resposta da reserva passa pela **mesma Validação** que a do principal.
- Aciona em limite de uso, timeout, erro 5xx, erro de conexão e também em chave inválida (o erro aparece no log, só o tipo, nunca o texto nem a chave). Ou seja, em qualquer `openai.APIError`.
- Vale para o **redator** e para o **analista de currículo** (os dois chamam o LLM e hoje não têm segunda chance). O **classificador de intenção não ganha reserva de LLM**: o limite dele é de 8 s e a reserva dele já são as regras.
- Implementação com `with_fallbacks` do LangChain sobre o modelo de chat, nomeando as duas chamadas (`redigir-rascunho` e `redigir-rascunho-reserva`) para o Langfuse mostrar qual respondeu.
- **Orçamento de tempo:** principal 20 s (como hoje) + reserva 10 s = 30 s por tentativa do redator, mais 8 s do classificador: um pedido que cai até o rascunho padrão leva no máximo cerca de 38 s, dentro dos 60 s do backend. A segunda tentativa do redator (quando a Validação reprova) pode somar até 30 s de novo; no pior caso raro o backend desiste em 60 s e mostra "indisponível", como já é hoje.

## Privacidade (LGPD)

Com a reserva ligada, o texto da pergunta e os dados que vão ao redator também chegam ao provedor da reserva. O texto de consentimento do backend hoje cita o Gemini e o Langfuse: antes de ligar em produção, o provedor escolhido precisa constar no consentimento e no ADR de LGPD (a #60 já registra que o Groq, por exemplo, guarda dados nos EUA e logs por até 30 dias). Por isso o padrão é desligada e não há chave no repositório.

## Fora do escopo

Escolher e contratar o provedor; ADR (fica para quando o provedor for decidido); reserva para o classificador; avaliação de qualidade da reserva (precisa de chave e de combinar o gasto de chamadas).

## Teste sem provedor

Sem um segundo provedor disponível, a prova de ponta a ponta usa o próprio Gemini como "reserva" e um principal propositalmente quebrado (nome de modelo inválido): o pedido deve ser respondido pela reserva.
