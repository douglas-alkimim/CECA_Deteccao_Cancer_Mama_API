# Guia de integração e contratos da API

A API cria pré-laudos histopatológicos assistivos. Classificações, scores e mapas
de relevância não têm validade clínica demonstrada e não substituem avaliação
profissional.

## Onde está o contrato

Use estas fontes em conjunto:

1. `GET /openapi.json`: contrato de máquina para geração de clientes e validação.
2. `GET /docs`: Swagger UI interativo da instância em execução.
3. Este documento: fluxo de integração, compatibilidade e significado dos campos.
4. [`product-and-runtime-contracts.md`](product-and-runtime-contracts.md): fonte
   normativa de produto, segurança, persistência e processamento assíncrono.

Em desenvolvimento local, a documentação interativa fica em
`http://localhost:8000/docs` e o JSON em
`http://localhost:8000/openapi.json`.

## Versão e compatibilidade

As duas formas de criação continuam sob `/api/v1`:

- `POST /api/v1/laudo/upload` é a entrada atual por arquivo PNG/JPEG.
- `POST /api/v1/laudo` é a entrada legada por `image_id` de uma fonte previamente
  configurada para o proprietário.

As duas criam o mesmo job assíncrono e usam os mesmos endpoints de status,
resultado e PDF. A resposta de `GET /api/v1/laudo/{laudo_id}` foi ampliada de
forma aditiva para o bundle composto. Campos novos são anuláveis: clientes
legados devem ignorar campos desconhecidos e aceitar `null`. Não houve troca
silenciosa para `/v2`.

No resultado composto:

- `binary_heatmap_base64` representa a decisão de rota **benigno versus
  maligno**;
- `heatmap_base64` representa a decisão do **ramo executado**, isto é, a classe
  final/subtipo;
- `binary_heatmap_features` e `heatmap_features` descrevem, respectivamente,
  esses dois mapas;
- `binary_classification` é igual a `route`;
- `classification` é igual a `final_class`;
- `class_scores` é igual a `branch_scores` por compatibilidade.

Laudos produzidos por modelos simples/legados têm somente `heatmap_base64`; os
campos `route`, `final_class`, `branch_scores`, `binary_heatmap_base64` e
`binary_heatmap_features` ficam `null`.

## Autenticação

Integrações usam:

```http
Authorization: Bearer <token>
```

O token pode ser o token de desenvolvimento configurado ou um token opaco ativo
associado a usuário ativo. Não é JWT. Consultas, status e PDF verificam
ownership; outro proprietário recebe `403 forbidden`.

O portal também pode chamar o upload com cookie, `Origin` confiável e
`X-CSRF-Token`, mas esse fluxo é próprio da interface web. Não misture cookie e
Bearer na mesma requisição.

`X-Correlation-Id` é opcional. Quando aceito, acompanha a resposta; erros seguem
o envelope:

```json
{
  "code": "invalid_payload",
  "message": "Invalid request payload",
  "details": {},
  "correlation_id": "identificador-seguro"
}
```

## Descobrir versões disponíveis

Antes de criar um laudo, consulte:

```http
GET /api/v1/model-versions
Authorization: Bearer <token>
```

A resposta informa `active_pre_diagnosis_version`, as versões de pré-diagnóstico
e os perfis textuais disponíveis. Envie apenas versões com `available: true`.
Isso evita fixar no cliente um nome de bundle que pode mudar no deploy.

## Criar por upload — fluxo recomendado

`POST /api/v1/laudo/upload` recebe `multipart/form-data`:

| Campo | Obrigatório | Contrato |
| --- | --- | --- |
| `file` | Sim | Uma imagem PNG ou JPEG; uma única parte. |
| `format` | Não | Default `default`. |
| `llm_version` | Não | Perfil textual; confirme disponibilidade em `/model-versions`. |
| `pre_diagnosis_version` | Não | Modelo/bundle; confirme disponibilidade em `/model-versions`. |

Exemplo:

```bash
curl -X POST "http://localhost:8000/api/v1/laudo/upload" \
  -H "Authorization: Bearer <token>" \
  -H "X-Correlation-Id: integracao-123" \
  -F "file=@amostra.png;type=image/png" \
  -F "format=default" \
  -F "llm_version=v3" \
  -F "pre_diagnosis_version=breakhis-three-model-v3"
```

O upload não aceita `image_id`, URL, Base64 textual ou `patient_context`. O
servidor valida o MIME, decodifica, normaliza e persiste a imagem antes de
publicar o job. Erros específicos incluem `413 upload_too_large`,
`415 unsupported_image_type` e `422 invalid_image` ou
`image_dimensions_exceeded`.

## Criar pelo contrato legado

`POST /api/v1/laudo` recebe JSON e exige uma fonte remota configurada para
resolver `image_id`:

```json
{
  "image_id": 123,
  "model": {
    "llm_version": "v1",
    "pre_diagnosis_version": "v0"
  },
  "format": "default",
  "patient_context": {}
}
```

`image_id` deve ser inteiro positivo. A rota não recebe arquivo nem URL.
`patient_context` é opcional, existe apenas por compatibilidade e não é enviado à
LLM nem incluído no PDF.

## Resposta de aceite

Ambas as entradas retornam `202 Accepted` somente depois da persistência e da
confirmação da publicação do job:

```json
{
  "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "proc",
  "model": {
    "llm_version": "v3",
    "pre_diagnosis_version": "breakhis-three-model-v3"
  },
  "format": "default"
}
```

Guarde `laudo_id`; ele é a chave pública para polling, resultado e PDF.

## Polling

Use a rota leve:

```http
GET /api/v1/laudo/{laudo_id}/status
Authorization: Bearer <token>
```

Exemplo:

```json
{
  "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "generating_report",
  "stage": "generating_report",
  "progress": null
}
```

`progress` é `null` quando não existe medição objetiva. Faça polling moderado,
respeite `Retry-After` em `429` e interrompa em `finish` ou em qualquer estado
`err_*`.

## Consultar o resultado

```http
GET /api/v1/laudo/{laudo_id}
Authorization: Bearer <token>
```

A rota retorna `202` enquanto o job não terminou e `200` em `finish` ou erro
terminal. Exemplo abreviado de resultado composto:

```json
{
  "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "finish",
  "classification": "PC",
  "classification_label": "Carcinoma papilar",
  "binary_classification": "maligno",
  "confidence": 0.81,
  "class_scores": {
    "DC": 0.08,
    "MC": 0.07,
    "PC": 0.81,
    "desconhecido": 0.04
  },
  "binary_scores": {
    "benigno": 0.12,
    "maligno": 0.88
  },
  "route": "maligno",
  "final_class": "PC",
  "branch_scores": {
    "DC": 0.08,
    "MC": 0.07,
    "PC": 0.81,
    "desconhecido": 0.04
  },
  "input_image_base64": "<base64-abreviado>",
  "binary_heatmap_base64": "<base64-abreviado>",
  "heatmap_base64": "<base64-abreviado>",
  "binary_heatmap_features": {
    "feature_schema_version": "v3",
    "stage": "binary",
    "component_role": "binary",
    "model_version": "binary-v3",
    "bundle_id": "breakhis-three-model-v3-20261129",
    "checkpoint_sha256": "<sha256>",
    "method": "grad_cam",
    "target_class": "maligno",
    "status": "available",
    "normalization": "min_max_per_image",
    "high_activation_threshold": 0.7,
    "high_activation_fraction": 0.21,
    "quadrant_activation_share": {
      "upper_left": 0.1,
      "upper_right": 0.2,
      "lower_left": 0.3,
      "lower_right": 0.4
    },
    "dominant_region": "lower_right",
    "dominant_region_share": 0.35,
    "synthetic": false
  },
  "heatmap_features": {
    "feature_schema_version": "v3",
    "stage": "branch",
    "component_role": "malignant_branch",
    "model_version": "malignant-branch-v3",
    "bundle_id": "breakhis-three-model-v3-20261129",
    "checkpoint_sha256": "<sha256>",
    "method": "grad_cam",
    "target_class": "PC",
    "status": "available",
    "normalization": "min_max_per_image",
    "high_activation_threshold": 0.7,
    "high_activation_fraction": 0.18,
    "quadrant_activation_share": {
      "upper_left": 0.25,
      "upper_right": 0.25,
      "lower_left": 0.25,
      "lower_right": 0.25
    },
    "dominant_region": "center",
    "dominant_region_share": 0.31,
    "synthetic": false
  },
  "report": "Texto assistivo persistido...",
  "report_generation": {
    "llm_version": "v3",
    "prompt_version": "v3",
    "provider_requested": "openai",
    "provider_effective": "openai",
    "fallback": false
  },
  "model": {
    "llm_version": "v3",
    "pre_diagnosis_version": "breakhis-three-model-v3",
    "bundle_id": "breakhis-three-model-v3-20261129"
  },
  "format": "default",
  "created_at": "2026-12-03T12:00:00+00:00",
  "finished_at": "2026-12-03T12:00:18+00:00",
  "error": null
}
```

Os valores do exemplo são ilustrativos.

### Significado dos mapas

| Campo | Decisão explicada | Classe alvo |
| --- | --- | --- |
| `binary_heatmap_base64` | Por que o classificador escolheu a rota benigna ou maligna | `route` |
| `heatmap_base64` | Por que o ramo executado escolheu a classe final | `final_class`/`classification` |

`*_heatmap_base64` contém somente o conteúdo Base64, sem prefixo
`data:image/...;base64,`. Os mapas e seus agregados representam relevância
relativa do modelo: não são segmentação, área tumoral nem localização anatômica.
Não combine os dois mapas como se fossem a mesma decisão.

Em `*_heatmap_features`:

- `status` indica se o mapa está disponível;
- `target_class` identifica a saída explicada;
- `high_activation_fraction` é a fração de pixels acima do limiar técnico;
- `quadrant_activation_share` distribui a ativação entre quatro quadrantes;
- `dominant_region` usa uma grade 3×3 para descrição espacial;
- `stage` diferencia `binary` de `branch`;
- `component_role` identifica o componente que produziu o mapa.

Quando `status` é `unavailable`, mapa e agregados correspondentes podem ser
`null`. Um resultado ainda pode terminar em `finish`; o consumidor não deve
fabricar imagem ou localização ausente.

## PDF

Depois de `finish`:

```http
GET /api/v1/laudo/{laudo_id}/pre-laudo.pdf
Authorization: Bearer <token>
```

O retorno `200` é `application/pdf`. O PDF usa exclusivamente o resultado
persistido e não executa novamente inferência ou LLM. No bundle composto ele
contém imagem original, mapa binário e mapa do ramo. Antes da conclusão retorna
`409 report_not_ready`; campos/imagens necessários ausentes retornam
`409 report_assets_unavailable`.

## Estados e falhas

Falhas recuperáveis seguem tentativas e backoff do worker. Estados terminais de
falha incluem `err_image`, `err_model`, `err_timeout` e `err_internal`. O corpo
de consulta traz `error` seguro; não use texto de erro como enum de integração.

Erros HTTP relevantes:

| HTTP | Uso típico |
| --- | --- |
| `400` | Payload/domínio inválido |
| `401` | Credencial ausente ou inválida |
| `403` | Recurso pertence a outro proprietário |
| `404` | Laudo ou imagem remota inexistente |
| `409` | Resultado/PDF ainda indisponível ou conflito de estado |
| `413` | Upload acima do limite |
| `415` | Tipo de arquivo não suportado |
| `422` | Schema, imagem ou versão de modelo inválida |
| `429` | Rate limit; respeite `Retry-After` |
| `500` | Falha interna/publicação |
| `503` | Rate limiter compartilhado indisponível |

## Checklist para atualizar um cliente legado

1. Continue aceitando a resposta antiga com apenas `heatmap_base64`.
2. Trate todos os campos compostos como anuláveis.
3. Quando `binary_heatmap_base64` existir, apresente-o como mapa da decisão
   binária e `heatmap_base64` como mapa do subtipo.
4. Use `classification_label` para exibição e `classification` como ID estável.
5. Não some `binary_scores` e `branch_scores`; eles pertencem a decisões
   diferentes.
6. Não derive diagnóstico ou região anatômica dos mapas.
7. Ignore campos adicionais desconhecidos dentro da mesma versão da API.
