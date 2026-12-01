# Correções da revisão do leitor (#74)

Correções feitas na branch do #72, antes do merge em `staging`. Tamanho S2, risco R3 (upload de currículo com dados pessoais).

## Decisões

- **Página escaneada:** menos de 20 caracteres, ou menos de 200 com imagem cobrindo metade da página ou mais. A leitura do modelo só substitui a camada de texto se for maior.
- **Recorte da folha:** só quando o interior é pelo menos 25 níveis de cinza mais claro que o entorno.
- **Concorrência:** uma leitura por vez, fila de 4, espera de 20 s, depois 503. A espera conta nos 85 s.
- **Sem disco:** `tesseract stdin stdout`.
- **Trechos:** cada pedaço do e-mail mal lido precisa de uma letra; `.NET` maiúsculo é tecnologia.

## Critérios de aceite

- [x] Teste que falha antes de cada correção
- [x] Imagem Docker constrói; testes do leitor passam nela com o Tesseract, sem rede
- [x] CER do conjunto fictício igual ao anterior: 8,0% (escaneado), 9,0% (foto boa), 13,3% (foto ruim)
- [ ] Fotos reais de celular (issue #75)

## Rollback

O leitor ainda não está implantado: basta reverter o merge do #72 em `staging`.
