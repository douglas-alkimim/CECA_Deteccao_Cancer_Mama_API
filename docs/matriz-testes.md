# Matriz de testes e espelhamento

A configuração do pytest fica exclusivamente em `pyproject.toml`. A suíte usa
`test/` como raiz e preserva o espelhamento `src/<área>/<arquivo>.py` para
`test/<área>/test_<arquivo>.py`.

## Verificações estruturais

- `python scripts/check_test_mirror.py` confere a presença dos espelhos.
- `python scripts/check_repository_references.py --root .` confere links locais,
  imports internos e sintaxe sem importar a aplicação.
- Os entrypoints canônicos são `src/entrypoints/api.py`,
  `src/entrypoints/worker.py` e `src/entrypoints/worker_bootstrap.py`; seus testes
  ficam em `test/entrypoints/`.
- Resultados E2E, diretórios `.pytest-*`, caches e bytecode são regeneráveis e
  não pertencem à árvore-fonte.

## Escopo por tipo

| Tipo | Local | Estratégia |
| --- | --- | --- |
| Unidade | `test/{controllers,services,dto,models,errors,openapi,views}/` | Dependências externas simuladas e contratos determinísticos |
| Drivers | `test/drivers/` | Fakes para regra; tecnologia real somente em instância descartável |
| Integração | `test/integration/` | PostgreSQL/Redis explicitamente dedicados a teste |
| Operacional | `test/operational/` e `test/infrastructure/` | Bootstrap, Compose, fila, readiness e recuperação |
| Ponta a ponta | `test/e2e/` | Stack descartável, imagens sintéticas e resultados fora da árvore-fonte |
| Portal | `test/frontend/` | HTML/JS same-origin e fixture sintética, sem rede externa |

## Isolamento obrigatório

Testes de PostgreSQL, Redis, Celery ou providers usam apenas URLs de teste
explícitas e ambientes descartáveis. Nunca usam `DATABASE_URL` da aplicação como
fallback, não registram imagens ou segredos e não chamam providers externos com
dados reais. Ausência da tecnologia de teste deve produzir skip explícito, não
acesso a um ambiente compartilhado.

Os checkpoints e fixtures de modelo usados pela suíte são sintéticos ou vêm do
pacote verificável em `artifacts/models/`; resultados técnicos não constituem
validação clínica.
