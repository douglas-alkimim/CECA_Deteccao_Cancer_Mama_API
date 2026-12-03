# Dívida técnica

Este registro contém somente lacunas técnicas acionáveis ainda abertas. Limitações científicas e métricas de pesquisa permanecem em [`docs/research/RESULTS.md`](docs/research/RESULTS.md).

## TD-001 — Licença dos checkpoints não declarada

- **Prioridade:** alta
- **Estado:** aberto; redistribuição bloqueada
- **Impacto:** os três checkpoints podem ser usados no escopo local autorizado, mas não devem ser publicados ou redistribuídos sem comprovação de licença.
- **Evidência:** manifest do bundle e auditoria consolidada registram `checkpoint_license_status=not_declared`.
- **Correção esperada:** obter declaração de licença/autoria para os checkpoints ou substituí-los por artefatos treinados sob licença documentada.
- **Critério de encerramento:** licença e proveniência revisadas, documentadas e refletidas no manifest e no aviso operacional.
- **Responsável sugerido:** governança de dados/modelos.

## TD-002 — Build frio de ML maior que o necessário

- **Prioridade:** média
- **Estado:** aberto
- **Impacto:** a evidência histórica observou imagem de aproximadamente 3,14 GB e cerca de 23 minutos, com download de componentes CUDA apesar do alvo CPU.
- **Evidência:** auditoria das validações históricas resumida em `docs/research/RESULTS.md`.
- **Correção esperada:** revisar índices e resolução de dependências do build, medir uma imagem CPU-only reproduzível e registrar tamanho/tempo em ambiente controlado.
- **Critério de encerramento:** build frio aprovado sem stack CUDA não usada, com orçamento de tamanho e duração documentado.
- **Responsável sugerido:** plataforma/infraestrutura.

## TD-003 — Launcher local baseado no trampoline `uv`

- **Prioridade:** média
- **Estado:** aberto
- **Impacto:** um launcher histórico falhou durante a ativação, embora o fluxo tenha funcionado com outro runtime Python; instalações locais podem obter comportamento divergente.
- **Evidência:** finding operacional consolidado em `docs/research/RESULTS.md`.
- **Correção esperada:** padronizar o comando suportado para o Python do ambiente bloqueado e adicionar smoke do launcher no fluxo de desenvolvimento.
- **Critério de encerramento:** o comando documentado funciona em instalação limpa no Windows e no contêiner, coberto por teste automatizado.
- **Responsável sugerido:** experiência de desenvolvimento.
