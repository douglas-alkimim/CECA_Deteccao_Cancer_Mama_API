# Runbook — bundle composto BreaKHis

Este fluxo é exclusivo para pesquisa e não substitui avaliação profissional. Os
checkpoints não têm licença declarada; não os redistribua fora do escopo autorizado.

## Estado verificado em 2026-11-30

O bundle `breakhis-three-model-v3-20261129` foi ativado na stack Compose local com
a imagem `sha256:4d2d9ad88334e3b3c52159b6004957f77ebfe4cb9df07edd29fcb168b4526cf2`,
sem rebuild. API e worker montam os artefatos em modo somente leitura; readiness,
registro das versões composta e `v0`, smoke sintético, dois mapas, PDF e interface
foram conferidos. Os resultados consolidados estão em
[`docs/modelos-em-producao.md`](modelos-em-producao.md).

A validação técnica anterior usou 963 imagens, registrou 128 erros de rota,
acurácia roteada `0,3572170301142264`, macro-F1 `0,2652329964864888` e
`test_accessed=false`. Esses resultados são insuficientes para uso clínico e não
mudam o caráter demonstrativo da ativação.

## Preparar sem ativar

Com o Docker parado, execute a partir da raiz:

```bash
bash scripts/prepare_model_bundle.sh
```

O comando valida `artifacts/models/breakhis-three-model-v3-20261129`, espaço livre e os três SHA-256; copia para
`.runtime/model-bundles/versions/<bundle-id>` por staging; recusa sobrescrita; e cria somente
o registro público sanitizado. Ele **não** cria `active.json`.

## Ativar

1. Confirme que nenhum job está em estado não terminal e registre o inventário.
2. Pare API e worker com drain do worker.
3. Ative o marker no mesmo volume:

```bash
bash scripts/activate_model_bundle.sh activate breakhis-three-model-v3-20261129
```

4. Execute `alembic -c infra/db/alembic.ini upgrade head` uma única vez e recrie API/worker.
5. Exija `/ready=200`, reconciliação em `/api/v1/model-versions`, smoke sintético
   autorizado e persistência dos dois mapas antes de liberar tráfego.

Em contêineres novos, API e worker executam `scripts/manage_model_bundle.py ensure`:
se o cache estiver vazio, os três pesos são copiados de `artifacts/models/`, validados
e ativados atomicamente. `.runtime/` não é fonte de verdade e pode ser descartado;
não há hot reload, portanto qualquer alteração requer stop/recreate.

## Rollback

Pare API/worker e execute:

```bash
bash scripts/activate_model_bundle.sh rollback
```

O comando valida novamente o bundle anterior, troca o marker atomicamente e guarda
o marker atual como próximo rollback. Na primeira ativação, o estado anterior é o
legado sem bundle: o rollback grava o sentinel interno
`{"schema_version":1,"disabled":true}` para que o bind mount continue sendo um
arquivo no Docker Desktop. Os processos devem ser recriados com
`MODEL_BUNDLE_CONTAINER_ROOT=` para carregar somente `v0`; com uma raiz de bundle
não vazia, o loader rejeita o sentinel e readiness permanece falso. Recrie os
processos e repita readiness/smoke.

## Retenção

Nunca remova `v0`, o bundle ativo, o bundle de rollback nem qualquer bundle citado
por jobs não terminais. Faça inventário no PostgreSQL antes de uma remoção manual.
Mantenha no mínimo uma versão anterior validada. Exclusão de bundles não faz parte
dos scripts de preparo/ativação para impedir remoção acidental de pesos referenciados.
O modelo legado `v0` é mock/configuração compatível e não depende de checkpoint na
raiz. Pesos finais existem somente em `artifacts/models/`; cópias em `.runtime/` são
recriáveis e podem ser removidas com o contêiner parado.
