# Configuração e drivers de IA

Este guia descreve o comportamento implementado; IA, DTOs e processamento estão no [contrato consolidado de produto e runtime](product-and-runtime-contracts.md). O worker carrega instâncias antes de consumir e as reutiliza. A API valida registro e disponibilidade sem carregar pesos. Classificação, imagem e Grad-CAM são assistivos, sem validade clínica demonstrada.

## Modelos e classes

Sem caminhos configurados, o registry legado oferece `v0` mock. Para modelos configurados, defina **um** de `MODEL_CONFIG_PATH` ou `MODEL_CONFIG_PATHS_JSON` (array JSON não vazio de caminhos), nunca ambos, inclusive vazios. Cada JSON define `model_version` e pelo menos duas classes ordenadas, com `id` único, `label` e `binary` igual a `benigno` ou `maligno`; `description` é opcional. Campos desconhecidos, duplicados e valores inválidos são rejeitados. `weights_path` relativo é resolvido em relação ao JSON; sem ele usa-se `MODEL_CHECKPOINT_PATH`. Os limites completos permanecem no contrato consolidado.

O exemplo [binario-v1.json](../src/resources/models/binario-v1.json) declara explicitamente `resnext50_32x4d`, um logit e `maligno` como classe positiva, em conformidade com os metadados do checkpoint final. A entrada usa RGB 224×224 com média `(0.485, 0.456, 0.406)` e desvio `(0.229, 0.224, 0.225)`. Compatibilidade estrutural e metadados não comprovam qualidade clínica. No JSON mínimo a arquitetura padrão é `convnext_small`; não a use implicitamente para esse checkpoint ResNeXt.

Para um logit, sigmoid dá o score da classe positiva (a segunda quando `positive_class_id` é omitido), e o complemento pertence à outra; empate favorece a positiva. Para N logits em N classes usa-se softmax, com empate favorecendo a primeira. Grad-CAM usa o logit da classe vencedora. Mapa vazio, não finito ou sem variação suficiente fica indisponível, sem mapa fabricado. `high_activation_fraction` e quadrantes descrevem relevância relativa, não área tumoral.

## Configuração, fontes e reinício

Use `.env.example` como referência, sem sobrescrever configurações existentes. O PostgreSQL ainda guarda uma URL base por proprietário para clientes legados que enviam `image_id`; essa fonte é externa e opcional. O portal integrado envia a imagem por upload e não depende dela. Sem acesso à fonte legada, erro técnico continua distinto de imagem ausente.

O `TOKEN_PEPPER` deve permanecer igual ao usado para emitir tokens opacos: AppSettings usa `change-me-pepper` por padrão e Compose usa `dev-pepper` se não definido. Mudar ou alternar esses padrões invalida tokens existentes. Não copie credenciais para o repositório.

A API e o worker devem usar o mesmo `WORKER_HEARTBEAT_TTL_SECONDS`; `WORKER_HEARTBEAT_INTERVAL_SECONDS` deve ser menor que metade do TTL. Mudanças de JSON, pesos, prompt ou provider exigem reiniciar API e worker. O aceite congela snapshot de classes, hashes e configuração; jobs antigos incompatíveis não são reinterpretados com pesos novos. Ao reconciliar a mesma versão lógica, respeite workers ainda anunciados e seus snapshots. Disponibilidade exige modelo e perfil no mesmo worker. A fila é comum e não roteia um job ao worker que anunciou a combinação: mantenha os consumidores da mesma fila com conjuntos compatíveis e esvazie jobs antigos antes de substituições incompatíveis. Um worker sem o snapshot aceito falha explicitamente com erro de modelo.

## Texto e providers

`llm_version=v1` mantém template legado; `v2` usa `TEXTUAL_REPORT_DRIVER=template`, `ollama`, `codex` ou `gemini` na configuração do processo. Ollama requer `OLLAMA_BASE_URL` e `OLLAMA_MODEL`; Gemini requer `GEMINI_MODEL` e `GEMINI_API_KEY`; Codex requer CLI provisionado separadamente e fonte dedicada de autenticação, com `CODEX_MODEL=gpt-5.6-luna` e `CODEX_REASONING_EFFORT=low`. `CODEX_API_KEY` e `CODEX_AUTH_DIRECTORY` são mutuamente exclusivos. Configure somente o provider selecionado e o acesso ao runtime no worker; Gemini também é validado na API.

A fronteira textual usa allowlist de classe, scores e agregados, perfil e prompt; não envia imagem, mapa, contexto de paciente, identificadores, caminhos ou metadata genérica. Descrições são omitidas pelos adapters atuais. Resposta inválida, fora da gramática conservadora ou falha operacional coberta usa template determinístico com proveniência. Isso não constitui verificação clínica ou semântica geral.

Codex executa em diretório temporário, sem shell, com stdin, timeout e instrução prioritária para não usar ferramentas. No CLI 0.144.5 observado, a instrução foi enviada como `developer`; não há prova de isolamento total de ferramentas, filesystem ou keyring. Evento de ferramenta observado rejeita a resposta e aciona fallback, mas não desfaz acesso já ocorrido. Uma ferramenta capaz de executar código pode acessar a chave no ambiente. A captura sintética não demonstra uso de provider real; testes com runtime e credenciais da implantação permanecem pendentes.

## Falhas e supervisão

O padrão é três tentativas totais com backoff, configurável por `WORKER_MAX_ATTEMPTS`, `WORKER_RETRY_BASE_SECONDS` e `WORKER_RETRY_MAX_SECONDS`. Lease impede tentativa antiga de sobrescrever resultado; chamada externa pode ocorrer mais de uma vez após crash. Timeout de inferência coloca o runtime em quarentena e o worker sai com código 75 após ACK ou rejeição: um supervisor deve reiniciá-lo; Compose usa `restart: on-failure`.

Criação e auditoria são persistidas antes da publicação. Uma barreira impede aquisição enquanto a publicação está pendente; falha ou prazo vencido é registrado como erro. Crash após commit e antes de publicar pode deixar órfão sem mensagem: exige diagnóstico operacional, pois não há outbox nem replay. Não prometa recuperação automática. Consulte o contrato consolidado de processamento assíncrono.

Para alteração de drivers, siga as interfaces e DTOs em `src/drivers/`, as [regras consolidadas de arquitetura e testes](architecture-and-contracts.md), e preserve a allowlist e a proveniência. Métricas e limites dos modelos ativos estão no [relatório canônico](modelos-em-producao.md); não representam validação clínica ou chamadas reais aos providers.
