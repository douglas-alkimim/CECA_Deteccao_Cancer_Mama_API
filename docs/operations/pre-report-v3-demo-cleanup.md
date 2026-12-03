# Operação — pré-laudo v3 e limpeza da demo

Este runbook cobre o rollout técnico do texto clínico assistivo v3, do provider
OpenAI-compatible e da limpeza assíncrona de uploads de sessões antigas da conta
demo. O recurso continua demonstrativo e não emite diagnóstico.

## Configuração segura

O provider padrão continua sendo `template`. Para usar a SDK oficial da OpenAI,
configure somente o worker de inferência:

```dotenv
TEXTUAL_REPORT_DRIVER=openai
TEXTUAL_REPORT_PROMPT_VERSION=v3
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=
OPENAI_ORG_ID=
OPENAI_PROJECT_ID=
OPENAI_MAX_RETRIES=2
OPENAI_MAX_COMPLETION_TOKENS=600
OPENAI_EXTRA_HEADERS_JSON={}
OPENAI_USER_AGENT=alkimim-cancer/0.1.0
OPENAI_SESSION_HEADER_NAME=
```

`OPENAI_EXTRA_HEADERS_JSON` aceita somente um objeto JSON de strings e bloqueia
headers de transporte, autenticação, rastreamento e os headers internos da
aplicação. Quando um endpoint compatível exigir um header opaco por chamada,
informe apenas o nome em `OPENAI_SESSION_HEADER_NAME`; o valor é gerado pelo
worker e não é persistido. Para OpenCode Go, um exemplo de transporte compatível
é usar sua URL OpenAI-compatible em `OPENAI_BASE_URL` e
`OPENAI_SESSION_HEADER_NAME=x-opencode-session`. Compatibilidade técnica não é
aprovação para enviar dados médicos: privacidade, retenção, região e termos do
provedor exigem revisão separada.

Nunca grave valores reais no `.env.example`, Compose, logs ou evidências.

## Pré-condições

1. Faça backup protegido do PostgreSQL e restaure-o em ambiente isolado para
   comprovar a recuperação antes de habilitar qualquer exclusão real.
2. Confirme que `alembic current` está na revisão esperada e que a migration
   `007` será apenas estrutural; ela não apaga dados.
3. Execute a suíte e a qualificação com imagens sintéticas, banco, Redis e filas
   descartáveis.
4. Confirme que o bundle predecessor permanece em
   `src/resources/bundles/breakhis-three-model-v3-20261129.json` e que os três
   hashes de pesos do sucessor são idênticos aos do predecessor.

## Dry-run somente leitura

Execute as consultas em uma réplica/restauração ou dentro de uma transação
`READ ONLY`. Substitua o UUID pela nova sessão demo candidata:

```sql
BEGIN TRANSACTION READ ONLY;

SELECT s.id, s.user_id, u.is_demo, s.created_at, s.revoked_at,
       s.idle_expires_at, s.expires_at
FROM web_sessions s
JOIN app_users u ON u.id = s.user_id
WHERE s.id = '<current-session-uuid>'::uuid;

SELECT r.id, r.status, r.image_source, r.web_session_id,
       r.current_attempt_id, r.lease_expires_at,
       previous.revoked_at, previous.idle_expires_at, previous.expires_at
FROM histopathology_reports r
JOIN web_sessions current ON current.id = '<current-session-uuid>'::uuid
JOIN web_sessions previous ON previous.id = r.web_session_id
WHERE r.owner_id = current.user_id
  AND r.image_source = 'uploaded_image'
  AND r.web_session_id <> current.id
  AND previous.user_id = current.user_id
  AND previous.created_at < current.created_at
ORDER BY previous.created_at, r.created_at;

SELECT count(*) AS legacy_ambiguous_retained
FROM histopathology_reports r
JOIN web_sessions current ON current.id = '<current-session-uuid>'::uuid
WHERE r.owner_id = current.user_id
  AND r.image_source = 'uploaded_image'
  AND r.web_session_id IS NULL
  AND r.created_at < current.created_at;

ROLLBACK;
```

Revise manualmente os itens não terminais, leases ativas, sessões concorrentes,
registros sem vínculo e qualquer origem diferente de `uploaded_image`. Dúvida
significa retenção. O dry-run não autoriza a exclusão.

## Rollout

1. Mantenha `TEXTUAL_REPORT_DRIVER=template` e
   `TEXTUAL_REPORT_PROMPT_VERSION=v3` no primeiro deploy.
2. Configure o sucessor sem copiar novos pesos na origem:

   ```dotenv
   MODEL_BUNDLE_SOURCE=artifacts/models/breakhis-three-model-v3-20261129
   MODEL_BUNDLE_MANIFEST=src/resources/bundles/breakhis-three-model-v3-20261202.json
   MODEL_BUNDLE_ROOT=.runtime/model-bundles
   DEMO_CLEANUP_ENABLED=false
   ```

3. Suba PostgreSQL/Redis descartáveis e aplique
   `alembic -c infra/db/alembic.ini upgrade head`.
4. Suba API, worker de inferência e `maintenance-worker`; exija `/live=200` e
   `/ready=200`, e valide que o worker de manutenção consome somente
   `maintenance` e não prepara bundle.
5. Valide portal e PDF: nome completo mais sigla, dois parágrafos escapados e
   original/mapa binário/mapa do ramo na mesma linha.
6. Habilite `DEMO_CLEANUP_ENABLED=true`. Um novo login deve continuar rápido
   mesmo se a publicação falhar; a limpeza ocorre somente no worker dedicado.
7. Só depois da revisão jurídica/privacidade, altere para
   `TEXTUAL_REPORT_DRIVER=openai` e monitore fallback, latência e erros
   sanitizados.

## Resultado esperado da limpeza

O job contém apenas `session_id`. Sob lock e numa transação curta, o worker
revalida a sessão atual e apaga somente uploads terminais comprovadamente ligados
a sessões demo anteriores já expiradas/revogadas. A ordem é
`inference_results`, `report_attempts`, `histopathology_reports`. Laudos Bearer,
remotos, de usuário não demo, da sessão atual, não terminais, com lease ativa ou
ambíguos são retidos ou adiados. Redelivery é idempotente. PDF não é persistido.

## Rollback

1. Defina `DEMO_CLEANUP_ENABLED=false` antes de recriar a API para interromper
   novas publicações; pare o `maintenance-worker` depois de drenar a mensagem em
   execução.
2. Volte `TEXTUAL_REPORT_DRIVER=template` e, se necessário,
   `TEXTUAL_REPORT_PROMPT_VERSION=v2`.
3. Com API e worker de inferência parados, execute:

   ```powershell
   .\.venv\Scripts\python.exe scripts/manage_model_bundle.py rollback
   ```

4. Para que o próximo `ensure` preserve o predecessor, configure:

   ```dotenv
   MODEL_BUNDLE_MANIFEST=src/resources/bundles/breakhis-three-model-v3-20261129.json
   ```

5. Recrie API/worker e repita readiness, smoke sintético, PDF e portal.
6. Não reverta a migration `007` enquanto existirem gravações que dependam de
   `web_session_id`. Downgrade exige janela e aprovação separadas; ele continua
   sem apagar laudos, mas remove o vínculo estrutural.

Falha transacional na limpeza deve resultar em rollback integral. Não execute
comandos destrutivos manuais para “completar” uma limpeza parcial.
