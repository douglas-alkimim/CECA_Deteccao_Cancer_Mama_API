# E2E descartável

O runner exercita API, Celery, PostgreSQL, Redis, persistência, PDF, ownership,
retry e modelos sintéticos em uma rede Docker isolada. Ele não publica portas,
não monta `.env`, não usa credenciais pessoais e remove somente os contêineres e
a rede com o identificador exclusivo da própria execução.

Primeiro construa a imagem atual a partir da raiz:

```powershell
docker build -f infra/docker/Dockerfile -t alkimim-cancer-e2e:local .
```

Depois execute:

```powershell
./test/e2e/run-disposable.ps1 -AppImage alkimim-cancer-e2e:local
```

O teste é opt-in: `test_full_pipeline.py` é ignorado no pytest comum quando
`RUN_WAVE8_E2E` não foi definido pelo runner. Pesos multiclasse adicionais são
gerados localmente em `/tmp`, com seed fixa, e destruídos com o contêiner. O
checkpoint binário vem da release mínima verificada em `artifacts/models/` e é
usado somente com pixels sintéticos. Nenhum resultado constitui validação
clínica ou chamada a provider externo.

Artefatos temporários de uma execução ficam em `test/e2e/results/`, que é
ignorado e não pertence à árvore final do repositório.
