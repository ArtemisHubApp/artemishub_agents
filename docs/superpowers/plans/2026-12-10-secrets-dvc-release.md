# Credenciais DVC no build da release

S1/R3. O build de produção precisa receber as duas credenciais S3 que já usa para consultar o modelo via DVC.

- Declarar os dois secrets no contrato de `workflow_call` e repassá-los explicitamente pelo job `imagem`.
- Conferir o contrato YAML, os gatilhos existentes e a ausência de valores de credenciais no diff.
- Após revisão e promoção, executar o workflow Release da main corrigida com o commit da tag v0.2.1 como alvo. Confirmar download, smoke test, publicação das imagens e deploy dos dois serviços. Conferir a federação OIDC da main antes do deploy.
