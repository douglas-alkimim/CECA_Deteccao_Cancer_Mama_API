# Histopathology AI Backend

API assíncrona de pré-laudos histopatológicos assistivos (FastAPI, PostgreSQL, Redis/Celery). Classificação, scores e Grad-CAM são resultados técnicos: **não há validação clínica demonstrada**, e não substituem avaliação profissional.

- [Operação e configuração de IA](docs/implementando-drivers-ia.md)
- [Consumo da API](docs/consumindo-a-api.md)
- [Modelos atualmente ativos](docs/modelos-em-producao.md)
- [Operação do bundle composto](docs/runbook-composite-bundle.md)
- [Contratos de produto e runtime](docs/product-and-runtime-contracts.md)
- [Arquitetura e contratos de engenharia](docs/architecture-and-contracts.md)
- [Pesquisa, datasets e resultados](docs/research/README.md)

## Desenvolvimento local

Consulte `.env.example` antes de criar sua configuração local; preserve o `.env` existente e os valores usados por instalações já existentes. No Windows com Docker, execute `./scripts/dev.ps1 up`. O Compose em `infra/compose.yaml` executa testes e inicialização antes da API e do worker. A documentação interativa fica em `http://localhost:8000/docs`, health em `/health` e prontidão em `/ready`.

O portal demonstrativo integrado fica em `http://localhost:8000/demo`. Configure `DEMO_LOGIN`, `DEMO_PASSWORD`, `DEMO_NAME`, `SESSION_TOKEN_PEPPER` e `PORTAL_TRUSTED_ORIGINS`, execute `python -m scripts.seed_dev` no ambiente da aplicação e entre pelo navegador. No Compose de desenvolvimento, as credenciais padrão são `demo`/`demo-password` e devem ser trocadas fora do uso local. O portal é same-origin: não pede URL da API, bearer token nem `image_id`; recebe PNG/JPEG por upload e acompanha o mesmo worker assíncrono.

O cliente legado continua aceitando `Authorization: Bearer dev-token`, `image_id`, versão de imagem `v0` e perfil textual `v1`. Esse fluxo exige uma fonte de imagens configurada em `DEV_IMAGE_BASE_URL`; o portal não depende dela porque persiste o upload normalizado antes de publicar o job.

A aplicação também aceita tokens opacos e ativos associados a usuários ativos. Preserve o `TOKEN_PEPPER` usado na emissão: sem variável explícita o padrão de AppSettings é `change-me-pepper`, enquanto no Compose é `dev-pepper`. Trocar o valor invalida tokens opacos existentes. Credenciais e padrões de desenvolvimento não são adequados para implantação externa.

O modelo configurável e o perfil `v2` exigem configuração e reinício da API e do worker. O worker precisa de supervisor: após timeout de inferência ele pode sair com código 75 para substituir o processo em quarentena; o Compose usa `restart: on-failure`. API e worker devem compartilhar `WORKER_HEARTBEAT_TTL_SECONDS`; o intervalo do worker deve ser menor que metade do TTL.

## Estado e filesystem

PostgreSQL é a fonte durável de laudos, sessões, imagens, mapas, snapshots e auditoria; o volume nomeado `postgres_data` fica fora de qualquer rotina de limpeza do repositório. Redis é fila/cache transitório no Compose atual e não possui volume nomeado. `.runtime/` contém somente bundles, caches e evidências regeneráveis: API e worker executam `scripts/manage_model_bundle.py ensure` ao iniciar e recompõem o bundle a partir de `artifacts/models/` quando necessário. Recriar um contêiner ou apagar `.runtime/` não deve apagar dados de domínio.

A API desabilita o log de acesso bruto do Uvicorn e registra telemetria com rotas normalizadas; o Compose também usa `--no-access-log`. Em outros servidores ou proxies, configure os logs de acesso para não registrar caminhos ou parâmetros que possam conter dados sensíveis. A proteção da aplicação não configura esses componentes externos.

## Modelos e limites

O bundle `breakhis-three-model-v3-20261129` é reconstruído a partir da release autocontida em `artifacts/models/`. O [relatório canônico](docs/modelos-em-producao.md) registra treinamento, métricas, hashes, ativação e limitações; o [runbook](docs/runbook-composite-bundle.md) documenta ativação e rollback.

Todos os dados de smoke foram sintéticos. A validação por imagem em 963 itens teve acurácia roteada de aproximadamente 0,357 e macro-F1 de aproximadamente 0,265; portanto, a integração demonstra somente execução técnica. O teste lacrado permaneceu fechado, providers reais não foram validados e não há validade clínica demonstrada.
