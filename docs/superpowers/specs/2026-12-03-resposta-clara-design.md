# Resposta mais curta e clara, com próxima pergunta sugerida: design

Issue: [agents#96](https://github.com/ArtemisHubApp/artemishub_agents/issues/96) (continuação da agents#32). Tamanho S2, risco R2 (texto da IA visível à usuária). Parte da branch da #86 (agents#95), que parte da #85 (agents#94).

## Por que

A resposta para "sou dev, ganho 3000, eh justo?" sai longa e pouco clara: não diz que ocupação e que local entendeu (assumiu "Analista de desenvolvimento de sistemas" e Brasil inteiro sem avisar), enche frases de `[RAIS]` sem serem dado, não conclui com cuidado e não sugere o próximo passo. Quando a pessoa já disse um cargo que não existe na base, a Artemis pergunta "qual é o seu cargo?". O público é diverso: o texto precisa ser curto, claro e em linguagem simples. Decisões da Amanda em 03/12.

## Restrição que molda o desenho

A Validação (`domain/validacao.py`) exige citação (`[RAIS]` ou `[FONTE n]`) no fim de **todo** parágrafo do redator e confere números, "bruta" e o sentido da diferença. Por isso: (1) o redator escreve só frases com fato, curtas, cada parágrafo com citação; (2) tudo o que não é fato do redator (o que foi considerado, a sugestão de próxima pergunta) é montado **em código, depois da Validação**, no Orquestrador. A Validação não muda.

## Desenho

Resposta final, nesta ordem: texto do redator (já validado) → frase acolhedora → **linha "Considerei"** → Limites dos dados (inalterados) → Fontes (inalteradas) → **oferta de próxima pergunta**.

1. **Linha "Considerei" (código).** Só em resposta de salário com dados suficientes. Texto, com markdown só para destacar:
   `**Considerei:** <grupo da CBO em minúsculas> · <local> · salário de <R$ informado>.` — o grupo é o que os números representam (família da CBO); o local é a sigla da UF ou "Brasil"; o trecho do salário só aparece se ela informou. Quando o local é o Brasil, acrescenta ` Me diga o seu estado e eu refino.` Exemplo: `**Considerei:** analistas de tecnologia da informação · Brasil · salário de R$ 3.000,00. Me diga o seu estado e eu refino.`
2. **Sugestão de próxima pergunta (código, lista fechada).** Oferta final em pergunta (`Quer que eu mostre ...?`, texto aprovado em 03/12, sem negrito), escolhida pelo contexto, sempre algo que a Artemis sabe responder: depois de resposta só de salário → `Quer que eu mostre o que a lei diz sobre receber menos que um colega na mesma função?`; depois de resposta só de direitos → `Quer que eu mostre quanto se ganha na sua área?`; resposta mista, pergunta de cargo e UF, abstenção e fora de escopo → sem sugestão. A lista vive em constantes de `domain/resposta.py`. Antes do "Considerei", respostas de salário com dados suficientes levam uma frase acolhedora, sem citação: o redator a escreve numa última linha `ACOLHIMENTO:`, o código a separa antes da Validação e a confere (`acolhimento_valido`); sem a linha ou reprovada, vale a frase padrão aprovada.
3. **Redator (prompt no Langfuse, fora do repo).** Versão nova de `artemis/analise-resposta` só com o label `staging`: no máximo dois parágrafos curtos de fato, linguagem simples (sem jargão, "mediana" explicada como "valor do meio"), conclusão com cuidado ("é um sinal, não uma prova"), negrito só nos números e na conclusão, sem frase motivacional, cada parágrafo com citação e a palavra "bruta" quando houver diferença entre mulheres e homens. `production` fica intacto até a avaliação.
4. **Cargo dito e não encontrado (código).** A Artemis pergunta de volta, sem repetir o texto da usuária: `Não encontrei esse cargo entre as ocupações que eu consulto. Pode me dizer outro nome para ele ou a área em que você atua, como dados, engenharia ou sistemas? Se quiser, diga também o estado.` Cargo não dito continua com o texto aprovado de cargo e estado. Aplica-se com a leitura por regras (sobrou termo de ocupação) e com a do LLM (`leitura.cargo` presente).

## Fora do escopo

O texto dos limites dos dados (vem de `src/salarios.py`), a Validação, a tela, o label `production` dos prompts.

## Avaliação

Antes e depois, com o LLM real em `staging`: tamanho médio da resposta em caracteres e taxa de aprovação da Validação em um conjunto pequeno de perguntas de salário e de direitos (poucas chamadas por rodada, cota gratuita). Resultado no PR.

## Em aberto (produto)

Os textos acima são rascunhos para a Amanda revisar no PR.
