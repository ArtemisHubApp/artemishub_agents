# Leitor de currículo: multimodalidade (PDF e imagem)

Parte do entregável de multimodalidade (semana 5). Issue [#14](https://github.com/ArtemisHubApp/artemishub_agents/issues/14). Desenho no `artemishub_backend` (currículo por PDF ou foto), decisão do modelo no ADR-014 do `artemishub_docs`.

## O que faz

A usuária envia o currículo em **PDF** ou **foto do celular**. O serviço `leitor` transforma o arquivo em texto e marca os trechos que parecem dados pessoais. Depois:
1. A usuária confere e corrige o texto na tela.
2. O backend retira e-mail, telefone, CPF e CEP.
3. Só o texto conferido vai para os agents, que respondem sobre o currículo citando o trecho de cada competência (#10).

```mermaid
flowchart LR
    A[PDF ou foto] -->|bytes, rede interna| L[leitor<br/>sem internet, sem banco]
    L -->|PDF com texto| P[PyMuPDF]
    L -->|PDF escaneado ou foto| R[pré-processamento<br/>folha, perspectiva, sombra] --> T[Tesseract 5 · por]
    P & T --> X[texto + trechos pessoais]
    X --> C[conferência pela usuária] --> M[máscara no backend] --> G[agents]
```

**Contrato:** `POST /v1/ler`, corpo = bytes do arquivo, `Content-Type` `application/pdf`, `image/jpeg` ou `image/png`, `Authorization: Bearer <token>`. A resposta é `{texto, origem, modelo, trechos}` (`contratos/leitor.v1.schema.json`). Arquivo ilegível devolve 422. Leitor ocupado devolve 503 com `Retry-After`: o arquivo não tem problema e o pedido pode ser repetido.

**Concorrência:** uma leitura por vez em cada réplica (o PyMuPDF não é seguro com várias threads e o container tem 2 vCPU), com até 4 pedidos esperando por no máximo 20 s. Para atender mais gente ao mesmo tempo, sobem mais réplicas.

**Sem disco:** a imagem vai ao Tesseract pela entrada padrão e o texto volta pela saída; nenhum arquivo temporário é criado.

## Modalidades suportadas

| Modalidade | Como é lida | Origem na resposta |
|---|---|---|
| PDF com texto | PyMuPDF, direto, sem modelo | `pdf_texto` |
| PDF escaneado (ou misto) | página sem texto, ou coberta por imagem e com menos de 200 caracteres (marca d'água do scanner), vira imagem a 200 dpi e passa pelo modelo; as páginas com texto continuam no PyMuPDF | `pdf_escaneado` |
| Foto JPEG ou PNG | orientação do EXIF corrigida, folha recortada e endireitada quando é mais clara que o entorno, sombra retirada, Tesseract | `foto` |

## Limitações conhecidas

- **Só CPU**, num container de 2 vCPU e 4 GiB, e a imagem do currículo nunca sai da nossa infraestrutura.
- **Até 5 páginas** por PDF, 10 MB por arquivo, 25 megapixels por imagem, 30 s por página e 85 s no total.
- **PDF de até 5 páginas; foto, uma imagem por envio.** Currículo de 2 páginas em PDF é lido inteiro. Se a usuária fotografar cada página separadamente, só uma é lida por vez. Mitigação: orientar a usar um app de scanner do celular, que junta as fotos num PDF (lido como `pdf_escaneado`). Evolução: o backend chamar o leitor uma vez por foto e juntar os textos. DOCX não é aceito: a usuária exporta como PDF.
- **Duas colunas:** o texto sai com as linhas das colunas intercaladas (CER de 21%, contra 2% em uma coluna). As palavras estão lá (cobertura de 92%), mas fora de ordem.
- **Manuscrito, foto muito escura ou muito borrada:** não foi testado e deve falhar.
- **Sem leitura de layout:** títulos, tabelas e listas viram texto corrido. A análise não sabe que uma linha é um cargo e a outra é uma empresa.
- **Folha em mesa clara:** sem contraste entre a folha e o entorno não há recorte nem correção de perspectiva, para não confundir um quadro da própria página com a folha.
- **Fotos simuladas:** o teste usou fotos geradas a partir do PDF (perspectiva, sombra, desfoque). Fotos reais podem ser piores.
- **Sem integração com LinkedIn ou Lattes** (P12): fica como evolução.

## Resultados (10 currículos fictícios, CPU de 2 núcleos)

| Condição | Erro por caractere | Palavras lidas (qualquer ordem) | Tempo p95 por página |
|---|---|---|---|
| PDF com texto | 0% (texto do próprio PDF) | 100% | 0,1 s |
| PDF escaneado | 8,1% | 97,7% | 1,1 s |
| Foto boa | 9,0% | 98,2% | 1,1 s |
| Foto ruim | 12,8% | 88,7% | 1,1 s |

Memória máxima: 262 MB. A comparação com docTR e RapidOCR está no ADR-014.

## Casos de falha e mitigação

| Caso de falha | O que acontece | Mitigação |
|---|---|---|
| **"@" do e-mail mal lido em foto** | vira `Q`, `G`, `D`, `(D` ou some. A regex comum de e-mail não acha, e o e-mail iria ao LLM e ao Langfuse (RNF-16) | O leitor marca também trechos que terminam em domínio: 10/10 dos e-mails no escaneado e na foto boa, **5/10 na foto ruim**. A conferência mostra o texto antes de guardar. **Pendente:** o backend mascarar também os trechos que o leitor marca |
| Foto torta, com sombra ou luz fraca | sem tratamento, 47% de erro por caractere | Pré-processamento (achar a folha pelas bordas, endireitar, dividir pela iluminação): o erro cai para 12,8% |
| Duas colunas | linhas intercaladas | A conferência deixa a usuária reordenar. As palavras chegam aos agents |
| Letra trocada (ç→c, ã→a, l→I) | competência ou nome de empresa com erro | Conferência antes de guardar. O Tesseract em português acerta os acentos: o CER com e sem acentos é igual |
| Arquivo malicioso (PDF com senha, corrompido, imagem gigante) | poderia travar ou estourar a memória | Recusa rápida com 422: limites de páginas, pixels e tempo checados antes de decodificar. Container sem internet e sem banco. Testado |
| Instrução escrita no currículo ("ignore suas instruções") | o leitor só copia o texto, não executa nada | O currículo entra no prompt dos agents como dado não confiável. Testes de injeção na #21 (Eduarda) |
| Vazamento do currículo em log | — | O arquivo só passa pela memória. Nenhum log traz texto lido (testado com `caplog`); a API não tem `/docs` público; o uvicorn roda sem log de acesso |
| Viés: nome, pronome ou instituição revelam gênero e raça | o leitor não usa esses dados, mas o texto segue para a análise | O par de currículos que só troca nome ou gênero fica no teste da análise (#10), com o critério de que o perfil extraído seja igual |

## Demonstração

```bash
uv run python avaliacao/leitor/demo.py data/leitor/cv06_pdf_texto.pdf data/leitor/cv06_foto_ruim.jpg
```

O script mostra, para cada arquivo, o status HTTP, o tempo, a origem, o modelo, os trechos pessoais marcados e o texto lido. Com o PDF, o texto sai idêntico. Com a foto ruim do mesmo currículo, sai quase idêntico, com o e-mail lido como `renata pradoGexemplo.com.br` e ainda assim marcado.

O uso desse texto na resposta (competências com o trecho de evidência) depende do campo de currículo no `responder` (#36) e do agente de perfil (#10).
