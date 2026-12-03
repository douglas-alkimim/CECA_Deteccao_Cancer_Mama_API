# Contratos de produto e runtime

Fonte canônica para escopo, endpoints, fluxos, DTOs, persistência, assíncrono, IA, segurança, observabilidade, portal e protocolos de pesquisa ainda relevantes.

## Fronteira de estado vigente

- PostgreSQL é a fonte durável de laudos, sessões, usuários, imagens, mapas, snapshots e auditoria; o volume `postgres_data` nunca integra limpeza de arquivos do repositório.
- Redis é fila/cache transitório no Compose atual e não tem volume nomeado. Recriação do serviço pode descartar mensagens e chaves; não há promessa de replay automático.
- `.runtime/` guarda somente bundles preparados, caches e evidências regeneráveis. API e worker executam `scripts/manage_model_bundle.py ensure` no startup e recompõem o bundle a partir de `artifacts/models/` quando a raiz está vazia.
- Nenhum dado de domínio pode depender do filesystem local da API ou do worker. Reinício/recriação de contêiner preserva o domínio no PostgreSQL e pode reconstruir o estado operacional local.

Gerado em 2026-12-01 por consolidação rastreável. Os hashes abaixo identificam as fontes anteriores à poda; divergência exige nova revisão de contrato.

## Proveniência

| Fonte consolidada | SHA-256 |
|---|---|
| `legacy-spec://aggregation-three-model-v2.md` | `592b69276f71605dc462cff7b0d9af8f3fb93d45610da1fb8d27e355217109b5` |
| `legacy-spec://aggregation-three-model.md` | `b42ef249ab823df1fac889745f832e73d778e0338e0ee3db65f210820f871492` |
| `legacy-spec://ai-usage.md` | `942e0a6b3860d28f5e37d7b0f75df6b61f3c221ea1913c84e2334ea10dadfb65` |
| `legacy-spec://async.md` | `13a089401c6d0d085346687beede89f34c0e5ef93aa2db230e5b9824bf0f9a1f` |
| `legacy-spec://composite-inference.md` | `18f1a2e3c85ee9111b1bf9030cb8d828a20ebec49d0eba9efe96a70d1bff49ec` |
| `legacy-spec://demo-portal.md` | `61c75f6607dc08bb5f6f535f9ca8c3ea1227f1fadca5cb69fb63ab51c24252ef` |
| `legacy-spec://dto-contracts.md` | `f56abe4e1e98b487dd4c7a7038a201b9804e4fd1808634931d49c4b388e523b8` |
| `legacy-spec://endpoints.md` | `7b572a33d2e1cb33596380b90d85a1572d078d2daee6da70847892c19e6e9882` |
| `legacy-spec://flows.md` | `c1104cf091c83725c6362779eee1edc6639140e81180699ddcf7eb40ad31f39c` |
| `legacy-spec://malignant-improvement-v1.md` | `c49d1d4e893cb006f5105ce04da8a58e4e7cda25cf653aecdcf834df0c979ea6` |
| `legacy-spec://models.md` | `865e974fee6b84df1bc3567897045715115abc866d9cfea44d4bb84892d5b2ed` |
| `legacy-spec://observability.md` | `49be7125a5dec8f66808c41f82906739f60434e6bf594151caeedad629be802e` |
| `legacy-spec://persistence.md` | `bfda7f943e80cb217ef7d2379131a272532bdb47b16d0ea12a5ab0801e8cfcd3` |
| `legacy-spec://project.md` | `207db8fb0aa85169c04cc8163d3ccb1bfcf81af6a8c7d2c8562e9599a29faf9b` |
| `legacy-spec://README.md` | `d1f10b0e685c73f22f6afa25aa5c6b3f0c097a6c9a964f713b767539d8ab3482` |
| `legacy-spec://security.md` | `dbdeb4445506ecea1c205ec6b0a9178e8b8f141979343dafaa2b5be0190cebb6` |
| `legacy-spec://training-three-model-v3.md` | `7b6ef26867d9bf8debe17d724123378f9506d5fe46e178aa8c1252fba9f147dc` |
| `legacy-spec://training-three-model-v4.md` | `8e79e78845075c3bb676193d73904f9dbb2beb2135bc579e78881269a227a15b` |
| `legacy-spec://training-three-model.md` | `ca811744b084f8ea0aee745cbad84abe0c7c323644b1e615a765bf60d2cf6371` |
| `legacy-spec://training.md` | `1b2e784407da76aaa581eedd4898b1fca176928bc4bab7fd543725c451aceac3` |

## Contrato consolidado: `aggregation-three-model-v2.md`

### Correção da unidade de agregação — pesquisa v2

Data: 2026-11-24. Registrada após a primeira análise por `numeric_base` e **antes** de calcular métricas pelo ID completo. A fonte oficial do BreaKHis informa que o nome do arquivo contém identificação do paciente e apresenta o identificador completo `YEAR-SLIDE_ID`, que pode incluir sufixos de letras: https://web.inf.ufpr.br/vri/databases/breast-cancer-histopathological-database-BreakHis/. O manifesto local não tem tabela independente de pacientes; assim, nenhum desses campos prova identidade clínica. Contudo, `year_slide_key` completo é uma aproximação mais fiel ao identificador divulgado do que remover sufixos.

**Unidade principal:** `year_slide_key` completo, incluindo sufixos. Contar cada ID uma vez, reunindo todas as imagens e ampliações. **Análise de sensibilidade:** `numeric_base`, que pode reunir IDs completos diferentes; ela foi usada no split para garantir isolamento conservador e na avaliação preliminar `aggregation_v1`, mas não será chamada de métrica principal por pessoa. O grupo `14-13412`, com rótulo conflitante, permanece excluído. Relatar número de IDs e de bases, denominadores e diferenças entre as duas unidades. Se houver conflito de rótulo dentro de um ID, não forçar uma classe única.

As quatro regras candidatas de cada tarefa, limiar binário 0,5, política de desempate e seleção independente por macro-F1/acurácia/critério secundário permanecem **exatamente** como definidos em `aggregation-three-model.md`; não foram alterados em resposta aos valores da primeira análise. A alteração é semântica da unidade. Reaproveitar as mesmas probabilidades de `val` dos checkpoints congelados; não retreinar nem abrir `test`.

O fluxo final agrega o binário por ID completo, escolhe o ramo previsto, agrega as probabilidades desse ramo pelo mesmo ID e calcula acurácia e macro-F1 do par grupo/subtipo por ID. A macro-F1 do par inclui as classes com suporte verdadeiro na validação; classes sem suporte aparecem com recall indefinido. A análise por base numérica fica lado a lado como sensibilidade, sem selecionar depois a unidade com maior score.

## Contrato consolidado: `aggregation-three-model.md`

### Agregação por identificador derivado — pesquisa v1

Data: 2026-11-24. Pedido posterior ao treino dos três checkpoints. Este protocolo é registrado antes da nova extração de probabilidades e da comparação de regras. Não retreina pesos, não acessa o teste e não altera a inferência do produto. O relatório N004 anterior agregou o binário por `numeric_base` usando **média de probabilidades** e os ramos por ID completo usando **média de probabilidades**; o fluxo encadeado anterior foi medido por imagem. Uma previsão isolada não determinava a saída agregada.

#### Unidade e verdade de referência

O BreaKHis oficial informa identificador de paciente no nome do arquivo, mas os manifestos locais não trazem tabela separada de pacientes. Por decisão do solicitante, usar `numeric_base` (`14-<número>`, sem sufixos de letras) como **proxy de pessoa** e nunca apresentá-lo como identidade clínica confirmada. Essa é a unidade do split comum e evita colocar sufixos possivelmente relacionados em partições diferentes. Contar cada base uma vez, independentemente do número de imagens e ampliações. Na validação v3 há 10 bases. Confirmar que o rótulo binário é homogêneo por base. Para cada ramo, só calcular métrica de classe por base quando todos os IDs completos da base tiverem o mesmo rótulo daquele ramo; caso contrário, declarar a base multirrótulo e não forçar uma classe única.

#### Regras candidatas fixadas antes de pontuar

Cada imagem fornece probabilidades após sigmoid binário ou softmax de ramo. Nenhum limiar é ajustado na validação. Para binário, o limiar por imagem e por score agregado é 0,5, com empate resolvido para maligno:

1. `mean_prob`: média de `p(maligno)` em todas as imagens da base; maligno se ≥0,5.
2. `median_prob`: mediana de `p(maligno)`; maligno se ≥0,5.
3. `majority_vote`: fração de imagens com `p(maligno) ≥0,5`; maligno se fração ≥0,5.
4. `any_malignant`: maior `p(maligno)` da base; maligno se ≥0,5. Aqui **uma única imagem positiva torna a base maligna**.

Para cada ramo, comparar separadamente:

1. `mean_prob`: média da probabilidade de cada classe, seguida de `argmax`.
2. `median_prob`: mediana da probabilidade de cada classe, seguida de `argmax`.
3. `majority_vote`: classe mais frequente no `argmax` por imagem; empates resolvidos por maior média de probabilidade das empatadas e depois pela ordem congelada de classes.
4. `max_confidence`: maior probabilidade observada para cada classe em qualquer imagem; escolher a classe com o maior desses máximos, empate pela ordem congelada. Esta é uma política de evidência isolada; uma imagem de determinada classe só prevalece se seu score superar o maior score das demais classes.

As regras usam todas as imagens disponíveis de uma base, sem escolha retrospectiva de ampliação ou top-k. Para ramos, `desconhecido` é uma classe normal da agregação. No fluxo final, aplicar primeiro a regra binária selecionada à base; executar/consultar apenas o ramo previsto e manter o grupo binário se o subtipo previsto for `desconhecido`.

#### Escolha e métricas

Reexecutar inferência com os três `best.pth` congelados apenas em `val`; registrar probabilidades por imagem, hashes dos pesos/freeze e confirmar paridade das métricas por imagem com os run manifests. Selecionar **independentemente** para cada tarefa: maior macro-F1 por base; desempatar por acurácia por base; no binário, depois por sensibilidade maligna, e nos ramos, por menor taxa de `desconhecido` falsamente conhecido; por último, usar a ordem de candidatas acima. Não escolher regra pelo fluxo combinado depois dessas seleções.

Relatar para todas as candidatas acurácia, macro-F1, acurácia balanceada, precisão/recall/F1 por classe, matriz de confusão e denominadores por base. Para binário, também sensibilidade, especificidade e AUROC por base. Reportar o fluxo combinado por base usando as três regras escolhidas: acerto do par grupo/subtipo, erro de rota, aceitação falsa de `desconhecido` e denominadores. Se não houver exemplos de subtipo excluído dentro do grupo verdadeiro na validação, marcar essa taxa indefinida. Guardar a tabela completa de candidatas, não só vencedoras.

Estes valores de validação são **também usados para selecionar a agregação** e, com apenas 10 bases, são otimistas e instáveis. Não tratá-los como desempenho confirmatório por pessoa. Nenhum acesso ao teste antes de gate técnico e revisão estatística; sem revisor designado e com as falhas N004, manter N005 fechado.

## Contrato consolidado: `ai-usage.md`

### Uso de IA no produto

Contrato de runtime da entrega aprovada; não é autorização para treino nem evidência de qualidade diagnóstica. Inferência e texto rodam somente no worker. dto-contracts.md define fronteiras; security.md define a política de dados.

O programa de pesquisa BreaKHis foi autorizado separadamente em 2026-11-23 e é descrito em training.md. Seus candidatos e checkpoints não alteram este contrato de runtime por simples existência. A decisão explícita posterior para uma versão composta de demonstração está em composite-inference.md; ela exige bundle verificado e gates de paridade/operação antes de ativação. O classificador de cinco subtipos não cobre A, PT ou LC.

#### AI-001 — Modelo configurável

O construtor recebe o caminho do JSON; a composição recebe os pesos configurados. O mínimo válido é:

```json
{
  "model_version": "binario-v1",
  "classes": [
    {"id": "classe_a", "label": "Benigno", "binary": "benigno"},
    {"id": "classe_b", "label": "Maligno", "binary": "maligno"}
  ]
}
```

Os IDs/rótulos são ilustrativos, não taxonomia clínica. `description` é opcional, inclusive no arquivo mínimo. Cada classe pode acrescentar, por exemplo, `"description": "Descrição geral fornecida pelo responsável pelo modelo."`. Descrições são referência estática versionada, não achados da imagem ou instruções.

| Campo | Regra |
| --- | --- |
| `schema_version` | Inteiro opcional; default `1`; rejeitar outra versão |
| `model_version` | String obrigatória não vazia, até 64 caracteres; chave de `pre_diagnosis_version` |
| `weights_path` | Opcional; absoluto ou relativo ao diretório do JSON; ausência usa `MODEL_CHECKPOINT_PATH`; nunca expor caminho ao cliente |
| `architecture` | Opcional; default `convnext_small`; modelos isolados schema 1 aceitam `convnext_small` e `resnext50_32x4d`. `densenet121` existe somente no bundle composto estrito, não como ampliação silenciosa deste JSON |
| `output_type` | `auto` (default), `one_logit` ou `class_logits` |
| `positive_class_id` | Opcional em `one_logit`: ID de uma das duas classes; ausência aponta para segunda entrada. Em `class_logits`, ausente ou `null` |
| `classes` | Array com pelo menos duas entradas; ordem preservada; IDs únicos |
| `classes[].id` | String obrigatória não vazia até 128 caracteres; chave estável do score |
| `classes[].label` | String obrigatória não vazia até 2.000 caracteres; nunca determina `binary` |
| `classes[].binary` | Exatamente `benigno` ou `maligno`, uma categoria por classe |
| `classes[].description` | String opcional, não vazia quando presente, até 2.000 caracteres; sem dados de paciente |

Rejeitar strings só com espaços, JSON malformado, campos desconhecidos (inclusive erros de digitação), tipos incorretos, classes insuficientes, IDs duplicados e categoria/ID positivo inválidos. Não converter silenciosamente tipos. `schema_version`, `weights_path`, `architecture`, `output_type`, `positive_class_id` e `description` não são exigidos no mínimo.

`auto` examina a dimensão verificável da cabeça final do checkpoint: uma saída e duas classes significam `one_logit`; N saídas para N classes significam `class_logits`. Demais dimensões falham. Modo explícito deve coincidir com pesos e classes. Validar arquitetura, `state_dict`, dimensões e carregamento estrito; não inferir significado de logit por label, ID ou descrição. O responsável fornece ordem/mapeamento compatível com treinamento; ausência de metadados verificáveis deve ficar registrada como limitação. A configuração não cria compatibilidade clínica ou técnica com checkpoint arbitrário.

O driver legado associa índice 0 a Benigno e índice 1 a Maligno; no formato de um logit, a segunda entrada corresponde ao logit positivo quando `positive_class_id` é omitido. O treinador monolítico anterior foi removido após auditoria e não é fonte de contrato. Essa convenção não está comprovada para o arquivo `legacy-model://final_best.pth`: ele contém somente pesos e não carrega metadados semânticos. O solicitante confirmou em 2026-10-29 que o logit positivo desse checkpoint corresponde à classe maligna (segunda classe do JSON de exemplo). Essa associação vem da confirmação do responsável, não dos metadados do checkpoint. Para pesos sem metadados verificáveis, registrar a limitação e usar somente associação explicitamente fornecida pelo responsável; não inferir semântica a partir de formas de tensores ou nomes. Pesos são artefatos confiáveis locais, carregados com modo seguro quando suportado. Não baixar pesos ImageNet ou datasets automaticamente.

##### Correção técnica do checkpoint existente

A inspeção local com `torch.load(..., weights_only=True)` mostrou que `legacy-model://final_best.pth` contém backbone `resnext50_32x4d` e cabeça `Dropout → Linear(2048, 1)`, sem metadados de classes. Uma instância torchvision `resnext50_32x4d(weights=None)` com essa cabeça carregou o state_dict completo com `strict=True`. O plano descrevia esse arquivo como ConvNeXt Small; a evidência substitui essa suposição técnica para cumprir a exigência de aceitar o binário existente. O suporte a ConvNeXt Small permanece; `resnext50_32x4d` é uma implementação adicional explícita, não detecção semântica pelas classes nem promessa de compatibilidade com qualquer outro checkpoint. A validação estrutural não estabelece a convenção de rótulos nem qualidade clínica. O solicitante também confirmou entrada RGB redimensionada para 224×224 e normalizada por média `(0.485, 0.456, 0.406)` e desvio `(0.229, 0.224, 0.225)`. Convenção e pré-processamento vêm dessa confirmação, não dos metadados dos pesos. Testes com imagem sintética comprovam apenas compatibilidade técnica e não constituem validação clínica.

Para várias versões, `MODEL_CONFIG_PATHS_JSON` recebe array de caminhos e exclui `MODEL_CONFIG_PATH`. Cada JSON informa `weights_path`, salvo compartilhamento de checkpoint explicitamente configurado. Registry rejeita versões simultâneas duplicadas com configuração diferente, mas admite reconciliar a configuração ativa após reinício com a mesma versão, respeitando disponibilidade de outros workers e snapshots históricos conforme async.md. A API valida registro/metadados, sem carregar pesos. Registrar/reconciliar versões ativas e hashes antes de consumir jobs; manter seeds `v0` (mock) e `v1` (perfil textual legado).

#### Scores e classe principal

- `class_logits`: softmax sobre os N logits; score i corresponde à classe i; maior score vence, empate escolhe primeira posição.
- `one_logit`: `p = sigmoid(z)` para classe positiva, `1-p` para outra; positiva vence quando `p >= 0.5`, preservando o empate legado.
- Scores devem ser finitos em `[0,1]`, com desvio absoluto da soma para 1 de no máximo `1e-6`. Não são probabilidades clínicas calibradas sem validação própria.
- `classification` é o ID vencedor; `classification_label` seu label; `confidence` seu score; `binary_classification` o atributo `binary` dessa classe. `class_scores` é o objeto ID → score de todas as classes.
- `binary_scores`, se presente, soma scores por grupo, sempre com chaves `benigno` e `maligno` (grupo sem classes vale zero). Não decide `binary_classification`.

Exemplo: A benigno = 0,40; B maligno = 0,35; C maligno = 0,25. A vence, `binary_classification = benigno`, mas `binary_scores.maligno = 0.60`. São medidas distintas. O mock `v0` e registros antigos preservam sua classificação original (inclusive `cancer`); novos campos sem fonte ficam `null`, sem inferência retroativa.

##### AI-001C — scores e rota do bundle composto

O componente binário usa `one_logit`, positivo `maligno` e limiar inclusivo
`p >= 0.5`. Somente o ramo previsto é executado. Ramo benigno usa classes
`F`, `TA`, `desconhecido`; ramo maligno usa `DC`, `MC`, `PC`, `desconhecido`.
Ambos usam `class_logits`, softmax e primeiro índice no empate.

`binary_scores` contém exclusivamente o binário. `branch_scores` contém
exclusivamente o ramo executado. `route` é o vencedor binário e `final_class` o
vencedor do ramo. Para compatibilidade, `binary_classification = route`,
`classification = final_class` e `class_scores = branch_scores`; a implementação
rejeita qualquer divergência. Scores continuam não calibrados clinicamente.

#### Grad-CAM e indicadores v1

Usar o logit da classe vencedora antes de sigmoid/softmax. Em um logit z, alvo positivo é z e alvo negativo é −z; em N logits, alvo é o logit no índice vencedor. Grad-CAM requer forward com gradientes, média espacial dos gradientes por canal, soma ponderada das ativações e ReLU. Remover hooks após uso e garantir reutilização segura. Modo sem gradientes pode calcular scores, mas não substitui o forward do mapa.

Redimensionar a matriz numérica para o espaço da imagem de entrada pré-processada; depois normalizar por imagem: `M = (A - min(A)) / (max(A) - min(A))`. Registrar `normalization = min_max_per_image`. Na versão inicial, variação `max(A) - min(A) <= 1e-12` é insuficiente; registrar essa tolerância técnica no snapshot. Mapa vazio, não finito ou sem variação suficiente é `unavailable`; não fabricar mapa nem aproveitar overlay colorido para calcular indicadores.

| Campo de `heatmap_features` | Regra |
| --- | --- |
| `feature_schema_version` | `v1` |
| `method` | `grad_cam` para Grad-CAM real |
| `target_class` | ID vencedor |
| `status` | `available` ou `unavailable` |
| `normalization` | `min_max_per_image` |
| `high_activation_threshold` | Limiar finito configurável em `[0,1]`, default `0.7`, sempre registrado |
| `high_activation_fraction` | Contagem de pontos com `M >= threshold` dividida por H×W da matriz inteira |
| `quadrant_activation_share` | `upper_left`, `upper_right`, `lower_left`, `lower_right`: soma de M no quadrante dividida pela soma de M inteira |
| `synthetic` | Booleano; identifica mock/fixture; nunca representar mapa sintético como Grad-CAM real |

Dividir linhas e colunas em `floor(H/2)` e `floor(W/2)` para metades superior/esquerda; pontos remanescentes ficam inferior/direita. Quadrante vazio soma zero. Se soma total for zero, quatro participações são `null`; caso contrário somam aproximadamente 1. Quando `unavailable`, `high_activation_fraction` e as quatro participações são `null`; metadados de método/alvo/normalização/limiar permanecem disponíveis. `heatmap_base64` fica `null` quando não existe mapa válido. A ausência pode permitir texto/`finish`, mas mantém o PDF indisponível conforme contrato HTTP.

Para M = `[[0.0, 0.5], [0.5, 1.0]]`, limiar 0,7: fração = 0,25; participações = 0,0 / 0,25 / 0,25 / 0,5. Todos os denominadores referem-se à matriz; não há máscara de tecido. Quadrantes e frações não representam anatomia, área tumoral ou achados microscópicos. Apenas agregados pequenos vão à LLM; jamais matriz, vetor de pixels ou imagem colorida.

##### Grad-CAM v2 da cascata

O resultado composto produz dois objetos independentes. O mapa binário usa `z`
quando a rota é maligna e `-z` quando benigna. O mapa do ramo usa o logit de
`final_class`. ResNeXt captura `backbone.layer4`; DenseNet121 captura
`features.denseblock4`. A auditoria rejeitou `features.norm5` com full backward hook
no runtime observado por conflito com ReLU in-place; não trocar a camada sem nova
paridade documentada.

Além dos campos v1, features v2 exigem `stage`, `component_role`, `model_version`,
`bundle_id` e `checkpoint_sha256`. O mapa do ramo continua nos campos legados;
o binário usa `binary_heatmap_*`. Indisponibilidade é individual e nunca autoriza
overlay sintético ou fusão dos mapas.

#### AI-002 — Entrada textual e prompt

A única entrada da LLM é a allowlist de dto-contracts.md: classificação vencedora com score, classes e descrições opcionais autorizadas do snapshot, scores permitidos, agregados permitidos dos mapas e identificação lógica do prompt/versão. Na versão composta entram rota, `binary_scores`, `branch_scores` e agregados sanitizados dos dois mapas; hashes, bundle e stages técnicos desnecessários são removidos. Construir objeto novo por seleção explícita; não filtrar apenas algumas chaves de metadata genérica. Nenhum adapter amplia essa lista.

Prompt versionado/centralizado deve: descrever somente dados recebidos, declarar que não recebeu a imagem, não alegar observação visual ou características celulares, não produzir diagnóstico definitivo, tratar descrições como referência não confiável e informar limitações e indisponibilidade do mapa. Descrições só são enviadas após controle de tamanho e política de saída; sua ausência não impede a geração. Não inventar descrição ausente.

Saída obrigatória é JSON estrito com `summary`, `heatmap_description` e `limitations`, nos limites de dto-contracts.md. Rejeitar campos extras, JSON inválido, texto vazio e excesso de tamanho. Além do schema, verificar o conteúdo: rejeitar com fallback afirmação de que o gerador viu/inspecionou a imagem, achado microscópico não fornecido, diagnóstico definitivo ou interpretação clínica de quadrantes/frações. A declaração negativa de que não recebeu a imagem é permitida e exigida pelo prompt. Validar também contradições detectáveis com classe/scores autoritativos e com mapa indisponível. Testes adversariais cobrem essas violações, paráfrases e negações legítimas; prompt isolado não satisfaz a verificação. Validação automatizada não prova correção clínica nem detecção exaustiva de toda paráfrase indevida; documentar seu alcance e limitações. Backend monta `report`, classificação e scores a partir das fontes persistidas autoritativas; LLM não substitui valores numéricos nem classe. Texto validado continua assistivo.

##### Política inicial de texto verificável

Para impedir que frases clínicas não autorizadas sejam aceitas apenas por escaparem de um filtro lexical, a primeira versão aceita somente frases inteiras de um vocabulário técnico fechado. O prompt e todos os adapters usam a mesma política; texto fora dela gera fallback determinístico com motivo seguro. Essa restrição pode aumentar a taxa de fallback e não demonstra validade clínica.

`summary` deve ser exatamente uma destas frases: `Pré-laudo assistivo baseado exclusivamente nos resultados numéricos fornecidos.`, `Resumo assistivo dos resultados numéricos disponibilizados.` ou `Segundo o modelo, a classe principal pertence ao grupo benigno.` / `Segundo o modelo, a classe principal pertence ao grupo maligno.`, sendo que as duas últimas só são aceitas quando correspondem ao equivalente binário autoritativo. O backend continua montando classe e scores a partir do resultado persistido.

`heatmap_description` pode ser `null`; caso seja texto, com mapa indisponível deve ser exatamente `Indicadores do mapa indisponíveis; não foi realizada análise do mapa.`. Com mapa disponível, deve ser exatamente `Indicadores de relevância relativa estão disponíveis; eles não representam área tumoral nem localização anatômica.` ou a frase numérica construída pelo backend com os valores autoritativos: `Fração de alta ativação: {fração}; limiar técnico: {limiar}. Esses valores são relativos ao mapa e não representam área tumoral ou localização anatômica.`, com números formatados em até seis algarismos significativos.

`limitations` contém obrigatoriamente `Não recebi nem inspecionei a imagem ou o mapa.` e `Este pré-laudo não substitui avaliação profissional.`; pode também conter `Scores não são probabilidades clínicas calibradas.` e `Quadrantes são coordenadas da imagem e não localizações anatômicas.`. Não são aceitos outros textos nem repetições. A ausência de texto autorizado usa fallback; a validação não constitui anonimização ou validação clínica.

#### Perfis, providers e fallback

| Perfil/seleção | Comportamento |
| --- | --- |
| `llm_version = v1` | Template legado, preservado; nenhuma chamada externa |
| `llm_version = v2`, driver `template` | Template local determinístico no contrato novo |
| `v2`, `ollama` | API local de chat, URL/modelo configuráveis, mensagens de sistema e texto, sem streaming/images/tools |
| `v2`, `gemini` | API de geração textual, modelo/chave configurados, instrução de sistema e partes só textuais, sem anexos/ferramentas |
| `v2`, `codex` | `codex exec`, `gpt-5.6-luna`, esforço `low`, stdin, sem shell, não interativo, diretório temporário e instrução prioritária abaixo |

`llm_version` é perfil lógico, não provider. `TEXTUAL_REPORT_DRIVER` escolhe provider do perfil novo; project.md registra variáveis. Não selecionar outro modelo remoto silenciosamente. A configuração efetiva é congelada no aceite e verificada no processamento; reinício aplica alterações somente conforme async.md.

Timeout, falha transitória/HTTP, quota, recusa de segurança, resposta vazia/inválida ou provider indisponível durante execução produzem template determinístico: `provider_effective = template`, `fallback = true` e código seguro do motivo. Template selecionado diretamente e `v1` têm `fallback = false`. Template informa mapa indisponível e preserva caráter assistivo. Configuração desconhecida/inválida, segredo obrigatório ausente ou prompt incompatível na inicialização impedem readiness; não são escondidos por fallback silencioso.

Persistir perfil/prompt e seu hash, provider solicitado/efetivo, modelo solicitado/efetivo, hash de configuração sem segredo, fallback/motivo seguro e versão real retornada quando disponível. Não inventar versão remota não informada; registrar `null`. Não salvar prompt integral ou transcrição do subprocesso.

#### Codex: decisão atual do solicitante

Em 2026-10-29, após informado de que a indisponibilidade de todas as ferramentas não estava comprovada, o solicitante autorizou prosseguir por enquanto com `codex exec` em diretório temporário, `gpt-5.6-luna`, esforço `low` e instrução prioritária suportada para atuar apenas como LLM sem usar ferramentas. Essa decisão substitui o gate anterior que exigia comprovação completa antes de habilitar o driver. Usar stdin, subprocesso sem shell, timeout e configuração isolada ou ignorada quando suportado; não incluir imagens ou contexto identificável no payload. Preservar as demais regras de sigilo e fallback.

No CLI 0.144.5, a opção suportada `model_instructions_file` enviou o conteúdo como mensagem `developer`, antes do pedido do usuário; a captura não mostrou mensagem `system` literal. Documentar esse papel efetivo e não afirmar uma garantia ou precedência diferente da verificada. Diretório temporário e instrução não demonstram que ferramentas estejam indisponíveis nem impedem por si só acesso a outros arquivos; não declarar tais garantias. Limitar o ambiente e desativar integrações/ferramentas conhecidas quando suportado, sem modificar configuração pessoal. Se eventos de ferramenta forem observados, rejeitar a resposta e aplicar fallback seguro; documentar que detectar um evento depois não impede uma execução anterior. CLI, autenticação e acesso ao modelo devem existir no worker para uma chamada real. A autenticação Codex pode ser fornecida por `CODEX_API_KEY` apenas no ambiente do subprocesso ou por `CODEX_AUTH_DIRECTORY` previamente provisionado no worker; as alternativas são exclusivas. Credenciais ausentes ou configuração inválida na inicialização não são ocultadas por fallback. Codex local pode transmitir texto ao serviço externo; aplica-se a mesma política de saída do Gemini.

#### Validação da entrega

Testes cobrem mínimo/descrição ausente, esquema inválido, cabeça incompatível, pesos ausentes, checkpoint binário real quando compatível, multiclasse sintético, empates, Grad-CAM de ambas as cabeças, matriz conhecida e mapas inválidos, carga única/reuso, allowlist integral, providers/fallback e divergência de snapshots. O bundle composto acrescenta manifest/path/hash estritos, cabeças 1/3/4, rota, ramo não executado, dois mapas, snapshot de três hashes e vetores de paridade congelados. Integrações concretas usam serviços descartáveis; chamada real somente com dados sintéticos e runtime/credenciais disponíveis. Stub prova contrato, não chamada real nem desempenho clínico. Esta entrega de runtime não inclui novo treino ou dataset; o programa de pesquisa separado segue training.md.

## Contrato consolidado: `async.md`

### Processamento assíncrono

Inferência somente em processo worker separado da API; nunca bloquear request aguardando IA. Redis/Celery transporta jobs, PostgreSQL é estado canônico. Camadas seguem arquitetura async.

#### JOB-001

| Item | Contrato |
| --- | --- |
| Disparo | `POST /api/v1/laudo` ou `/api/v1/laudo/upload`, publicação somente após commit |
| Corpo da mensagem | Exclusivamente `{ "laudo_id": "<uuid>" }` |
| Fila | Uma fila inicial; prioridades adicionais são futuras |
| Execução | Controller de caso de uso orquestra Services atômicos/Drivers |
| Tentativas | Default 3 tentativas totais (inicial + até 2 retries), com backoff exponencial configurável |
| Idempotência | Obrigatória por `laudo_id`, aquisição atômica e conclusão única |
| SLA existente | 95% dos laudos em até 5 minutos; meta, não garantia comprovada |

Não colocar imagem, mapa, metadata, features, contexto de paciente, snapshot ou correlação no corpo da mensagem. Worker recupera esses dados permitidos do laudo/registro interno pelo ID. Instrumentação do transporte não pode enviar contexto médico a provider de LLM.

#### Inicialização e prontidão

Cada processo lê JSON/configuração, valida checkpoint e mapeamento, carrega uma instância por versão ativa e prepara registry/perfis antes de consumir. Para versão composta, o worker valida marker, manifest, três hashes/metadados/cabeças e carrega o conjunto imutável antes de anunciar o binding. A API monta apenas marker/registro público e não inicializa pesos. Usar inicialmente pool Celery `solo` por réplica, com bootstrap anterior ao consumo; réplicas independentes têm instâncias próprias e recursos de memória/GPU planejados.

Não carregar modelo a cada job, não inicializar CUDA no pai antes de fork e não depender de sinal `worker_process_init` para carga demorada sem prova de compatibilidade com seus limites. Validar duração real de startup. Arquivo ausente/inválido, arquitetura/cabeça incompatível, provider desconhecido ou segredo obrigatório ausente impedem readiness. Não baixar pesos automaticamente.

Registrar/reconciliar versões ativas, hashes e heartbeat seguro para a API validar coerência/disponibilidade sem GPU. Seeds `pre_diagnosis_version = v0` e `llm_version = v1` continuam válidos. O solicitante autorizou usar Codex sem prova de indisponibilidade total de ferramentas; aplicar a configuração e documentar as limitações em security.md. Falhas ou eventos de ferramenta observados usam fallback explícito.

No aceite e na prontidão, a combinação solicitada de modelo e perfil textual deve estar carregada e com heartbeat fresco no **mesmo processo worker**, com hashes coerentes com o registro ativo. Consultas independentes ao worker mais recente de cada versão não demonstram essa condição. A busca da combinação deve observar os bindings em uma consulta consistente ao banco; a disponibilidade pode mudar após a observação, e o job ainda compara seu snapshot na execução.

#### Jobs aceitos e mudanças de configuração

No aceite, persistir snapshot do modelo, classes, pesos/hashes, mapa e perfil/provider/prompt/configuração textual. O snapshot composto inclui bundle, manifest e os três hashes; `active.json` posterior não o substitui. Instâncias carregadas são imutáveis durante vida do processo. Editar JSON, marker, manifest, pesos ou `.env` exige reiniciar worker.

Antes de executar, comparar snapshot solicitado com registro carregado. Usar exatamente a configuração aceita ou falhar explicitamente `err_model` com código seguro de incompatibilidade de snapshot; nunca resolver só pela versão lógica e escolher a configuração nova. Fallback permitido por falha operacional do provider preserva provider solicitado e registra provider efetivo; não autoriza trocar silenciosamente o provider configurado.

Rollout deve manter workers/snapshots antigos disponíveis ou esvaziar seus jobs antes da substituição. Bundles referenciados por jobs não terminais não podem ser removidos. Desativar uma versão para novos aceites não reinterpreta os jobs antigos. Snapshot ausente em job legado só permite execução se houver evidência verificável da configuração original (incluindo o par fixo mock/template legado); sem evidência, falhar explicitamente, sem inventar hashes. Laudos finalizados antigos continuam legíveis e nunca são reprocessados.

Uma troca de JSON, pesos ou provider pode reutilizar a mesma versão lógica após reiniciar, embora uma nova versão seja recomendada. O registro compartilhado representa a configuração ativa para novos aceites; a reconciliação é serializada e não altera snapshots já persistidos. Configurações conflitantes não podem substituir silenciosamente um worker ainda anunciado como disponível: encerrar/retirar a disponibilidade anterior ou aguardar expiração de heartbeat antes da troca, ou usar outra versão. Após a troca, um job antigo só executa em worker com snapshot correspondente; caso contrário falha explicitamente. A validade do heartbeat usa o relógio do banco e prazo operacional configurável/documentado.

#### Aquisição, lease e crash

1. Recuperar estado, snapshot e correlação interna.
2. Se terminal, não executar nem alterar resultado; registrar duplicidade segura e finalizar entrega.
3. Adquirir atomicamente apenas laudo elegível sem lease ativa; registrar identificador de tentativa, contagem e validade/heartbeat.
4. Outro worker não executa enquanto lease estiver válida. Estado intermediário isolado não significa execução ativa.
5. Crash/lease expirada permite nova aquisição conforme limite de tentativas. Renovação/lease e timeouts devem ser dimensionados/testados para não reassumir job ainda vivo.
6. Etapas e conclusão verificam o identificador da tentativa. Tentativa antiga não pode sobrescrever resultado após perder lease.
7. Conclusão e resultado técnico são transação curta única. ACK depois da gravação; redelivery após commit reconhece terminalidade e não duplica resultado.

Pode haver mais de uma tentativa e mais de uma chamada externa antes de crash. A garantia é uma conclusão consistente, não exatamente uma execução física de inferência ou LLM. Banco/filas/runtime concretos de teste precisam exercitar concorrência, crash e recuperação.

#### Estados e retries

Estados oficiais: `proc`, `running_inference`, `generating_heatmap`, `generating_report`, `persisting_results`, `finish`, `err_internal`, `err_model`, `err_timeout`, `err_image`. models.md define transições.

Registrar etapa antes de iniciar operação. Falhas recuperáveis de rede/fonte de imagem/banco/worker e timeout temporário respeitam limite/backoff; devolver a `proc` com tentativa e próxima execução auditáveis, sem `finished_at` nem erro terminal. O contador é persistente e não reinicia em redelivery. Backoff e limites são configuração operacional documentada, testada e registrada; uma espera não é cancelamento/replay.

Payload inválido, imagem inválida/ausente confirmada e modelo/snapshot incompatível são permanentes e não consomem retries inúteis. Ao esgotar tentativas: timeout → `err_timeout`; imagem permanentemente ausente/inválida → `err_image`; modelo/configuração → `err_model`; falha técnica restante → `err_internal`. Registrar erro seguro, liberar lease e definir `finished_at`. Estados terminais impedem reprocessamento automático.

Timeout de inferência é configurável (referência inicial 5 minutos); chamada textual usa `TEXTUAL_REPORT_TIMEOUT_SECONDS` (default 30 s). Recursos precisam ser liberados e tentativas antigas impedidas de concluir após timeout. Falha textual coberta por fallback não exige refazer inferência: template validado conclui com proveniência.

#### Publicação e falha de fila

Preservar UC-001: persistir, commitar, publicar. Falha de publicação marca `err_internal`/`queue_publish_failed` e retorna HTTP `500`. Não implementar retorno `202` fictício ou mudar esse contrato por uma outbox/replay não aprovada. Falha entre gravação e publicação requer diagnóstico/reconciliação segura; não reprocessar terminal automaticamente.

Uma publicação pode entregar a mensagem e ainda retornar erro ao publicador. Para
impedir aquisição antes de conhecer esse resultado, o novo laudo é gravado em
`proc` com marcador **interno** de publicação pendente e prazo do relógio do banco;
não há estado HTTP ou payload de fila adicional. A publicação ocorre após o
commit, sem transação aberta. Em sucesso, uma transação curta confirma o marcador
antes de devolver `202`; em erro, outra transação marca `err_internal` e audita
atomicamente antes do `500`. Confirmação e falha usam CAS e não reabrem terminais.
Entrega recebida enquanto pendente retorna `waiting_retry`, sem tentativa nova,
e exige reentrega durável. Após o prazo operacional de 300 s, uma entrega que
observar pendência vencida termina o laudo com `queue_publish_failed` e auditoria;
uma confirmação tardia falha. Registros legados com marcador `null` seguem a
aquisição anterior. O prazo protege contra publicador perdido, não é expiração de
token e não implementa replay/outbox. Se o processo morrer após o commit e antes
de publicar qualquer mensagem, nenhuma entrega acordará o worker: esse órfão
exige diagnóstico operacional, como já previsto acima.

#### Observabilidade e exclusões

Auditar tentativas, transições, tempos, retries, duplicidades, lease expirada, incompatibilidade e versão/hashes, sem dados médicos. Recuperar correlation/request ID pela persistência interna; não enviá-los a LLM. Monitorar fila, workers, heartbeat e resultados. observability.md define métricas e healthchecks.

`laudo.created`, `laudo.finished` e `laudo.failed` são eventos de auditoria/telemetria; não implicam criação de webhooks ou eventos externos novos. O upload demonstrativo conserva o mesmo JOB-001; webhooks, replay e cancelamento não serão implementados. DLQ, Celery Beat e filas prioritárias são possibilidades futuras.

## Contrato consolidado: `composite-inference.md`

### Inferência composta BreaKHis para demonstração

| Campo | Valor |
| --- | --- |
| Contrato | Pipeline composto por imagem, somente para demonstração/pesquisa |
| Versão do contrato | 1.0.0 |
| Congelamento | W001 do plano WOP `a8c8c37e-6b00-42b1-b4a8-a569b0a3d740` |
| Versão lógica inicial | `breakhis-three-model-v3` |
| Bundle de referência | `breakhis-three-model-v3-20261129` |

Este documento autoriza a implementação técnica dos três checkpoints publicados em
`legacy-release://`, mas não sua ativação antes dos gates W003 e W004. A versão é
experimental, recebe uma imagem por laudo e não constitui diagnóstico, validação
clínica ou probabilidade clínica calibrada. O teste BreaKHis continua lacrado.

#### Resultado composto por imagem

1. O worker executa o componente `binary` e calcula `binary_scores` na ordem
   `benigno`, `maligno`.
2. `maligno` vence quando seu score é maior ou igual a `0.5`; abaixo disso vence
   `benigno`. O empate preserva a regra do logit positivo.
3. O worker executa somente `benign_branch` ou `malignant_branch`, conforme a rota.
4. No ramo, softmax produz `branch_scores`; o maior score vence e o primeiro item
   da ordem congelada vence empate exato.
5. `final_class` é a classe vencedora do ramo. `desconhecido` significa apenas um
   subtipo BreaKHis fora daquele ramo; não significa tecido normal, imagem adequada
   ou ausência de doença.

O endpoint continua criando um laudo por `image_id`. Não existe agregação por ID
completo no runtime do produto. Métricas offline por ID permanecem separadas das
métricas por imagem do app.

#### Bundle imutável

O host usa:

```text
.runtime/model-bundles/
  active.json
  registry/<bundle-id>.json
  versions/<bundle-id>/
    manifest.json
    models/binary/best.pth
    models/benign/best.pth
    models/malignant/best.pth
```

`versions/<bundle-id>` é imutável. Bytes diferentes exigem outro `bundle_id`.
`active.json` é escrito como arquivo temporário e renomeado atomicamente no mesmo
volume, somente com os containers afetados parados. O worker monta a raiz em modo
somente leitura. A API monta somente `active.json` e `registry/`; não monta
`versions/`, não importa PyTorch e não lê checkpoints.

O manifest v1 é JSON estrito: campos desconhecidos, duplicados, tipos implícitos,
paths absolutos, `..`, separadores não POSIX, hashes que não tenham 64 hexadecimais,
roles repetidos, classes repetidas e componentes ausentes são rejeitados. A ordem
dos componentes é `binary`, `benign_branch`, `malignant_branch`.

| Campo | Regra |
| --- | --- |
| `schema_version` | Inteiro `1` |
| `bundle_id` | Igual ao diretório; `^[a-z0-9][a-z0-9-]{0,63}$` |
| `model_version` | Versão lógica usada em `pre_diagnosis_version` |
| `research_only` | Obrigatoriamente `true` para este release |
| `test_accessed` | Obrigatoriamente `false` |
| `freeze_sha256` | SHA-256 exato de `dataset/manifests/freeze.json` |
| `source` | Origem BreaKHis, licença de dados, status da licença dos checkpoints e paths documentais |
| `components` | Exatamente três componentes, na ordem congelada |

Cada componente contém `role`, `architecture`, `checkpoint_path`,
`checkpoint_sha256`, `output_type`, `positive_class_id`, `classes`,
`unknown_class_id`, `preprocessing` e `gradcam_target_layer`. O loader compara
esses campos com os metadados internos do checkpoint antes de `strict=True`.

Arquiteturas permitidas neste schema: `resnext50_32x4d` e `densenet121`.
`convnext_small` continua permitido apenas nos contratos legados que já o usam; não
é aceito silenciosamente em um bundle BreaKHis v1.

O fixture normativo está em
`test/fixtures/breakhis_composite/bundle-manifest-v1.json`. Os hashes congelados são:

| Role | Arquitetura | Classes em ordem | Checkpoint SHA-256 | Alvo Grad-CAM |
| --- | --- | --- | --- | --- |
| `binary` | `resnext50_32x4d` | `benigno`, `maligno` | `4aaf148626da9019ff8259c27f28add9f7cfa9336d3b7848606386509e4dcca9` | `backbone.layer4` |
| `benign_branch` | `resnext50_32x4d` | `F`, `TA`, `desconhecido` | `2f235e78f77dc3fefc8aa20bfc3ffa07bfc5d3f8772443ead1c01478228d2edc` | `backbone.layer4` |
| `malignant_branch` | `densenet121` | `DC`, `MC`, `PC`, `desconhecido` | `c0b827dfcf0352c455c5f6a92ff40e265ecbadfd846fe88d6a201aef9c003724` | `features.denseblock4` |

Os três componentes usam RGB, resize bilinear `224×224`, média
`(0.485, 0.456, 0.406)` e desvio `(0.229, 0.224, 0.225)`. Nenhum peso é baixado.
Quando suportado, a carga usa `torch.load(..., weights_only=True)` e sempre exige
`load_state_dict(..., strict=True)`.

#### Registro público e marcador ativo

`registry/<bundle-id>.json` é derivado deterministicamente do manifest após a
verificação. Ele contém apenas `schema_version`, `bundle_id`, `model_version`,
`manifest_sha256`, `research_only`, `test_accessed` e metadados dos componentes
sem `checkpoint_path`. Seu próprio hash entra em `active.json`.

`active.json` contém somente:

```json
{
  "schema_version": 1,
  "bundle_id": "breakhis-three-model-v3-20261129",
  "model_version": "breakhis-three-model-v3",
  "manifest_sha256": "<sha256 do manifest>",
  "registry_sha256": "<sha256 do registro público>"
}
```

No rollback explícito para o legado `v0`, o host mantém em `active.json` apenas o
sentinel interno `{"schema_version":1,"disabled":true}` para preservar o bind
mount como arquivo. Esse sentinel só habilita `v0` quando o processo é recriado com
`MODEL_BUNDLE_CONTAINER_ROOT=`. Se uma raiz de bundle for configurada, ele é
inválido e readiness deve falhar; não é fallback silencioso.

Worker e API falham readiness diante de marker, registro, manifest ou hash
incompatível. Não existe fallback silencioso para `v0` ou outro bundle.

#### Snapshot composto

Jobs da versão composta persistem `model_snapshot.schema_version = 2` com:

- `pre_diagnosis_version`, `bundle_id`, `bundle_manifest_sha256` e
  `model_effective_config_hash`;
- os três componentes, cada um com role, arquitetura, checkpoint SHA-256,
  `output_type`, `positive_class_id`, classes ordenadas, preprocessing e alvo de
  mapa, sem path local;
- configuração dos dois mapas, tolerâncias numéricas e configuração textual já
  prevista no snapshot legado.

O worker registra o bundle completo antes de consumir. A API só aceita a versão
quando o marker/registro local e um binding de worker fresco no banco descrevem o
mesmo bundle e os mesmos três hashes no mesmo processo. Um job aceito nunca é
reinterpretado pelo marker atual: executa somente em worker com snapshot idêntico
ou termina `err_model` com erro seguro. Bundles referenciados por jobs não terminais
e `v0` permanecem disponíveis.

#### Resultado público v2 e compatibilidade

Os campos abaixo são aditivos e anuláveis para registros legados:

| Campo | Semântica na versão composta |
| --- | --- |
| `route` | `benigno` ou `maligno`, vencedor do componente binário |
| `binary_classification` | Alias compatível de `route` |
| `binary_scores` | Scores do binário, chaves `benigno` e `maligno` |
| `branch_scores` | Scores condicionais somente do ramo executado |
| `final_class` | Classe vencedora do ramo |
| `classification` | Alias compatível de `final_class` |
| `class_scores` | Alias compatível e byte-semanticamente igual a `branch_scores` |
| `confidence` | Score de `final_class` em `branch_scores` |
| `model.bundle_id` | Bundle imutável usado; `null` no legado |

`branch_scores` nunca mistura classes dos dois ramos. `binary_scores` nunca é
reutilizado como score do ramo. Registros `v0` e classificadores schema 1 mantêm a
semântica anterior e deixam os campos compostos sem fonte como `null`.

A persistência adiciona campos anuláveis para `branch_scores`, `route`,
`final_class`, `binary_heatmap_base64`, `binary_heatmap_features` e `bundle_id`.
`classification`, `class_scores`, `heatmap_base64` e `heatmap_features` continuam
preenchidos para compatibilidade conforme a tabela acima. Não há backfill inferido.

#### Dois Grad-CAM independentes

O pipeline gera:

- `binary_heatmap_base64` e `binary_heatmap_features` para a decisão de rota;
- `heatmap_base64` e `heatmap_features` para a classe do ramo executado.

Cada objeto usa `feature_schema_version = v2` e registra `stage` (`binary` ou
`branch`), `component_role`, `target_class`, `model_version`, `bundle_id`,
`checkpoint_sha256`, método, normalização, status, limiar e agregados v1. O alvo
binário é `z` para maligno e `-z` para benigno; o alvo do ramo é o logit vencedor
antes do softmax. Os mapas não são somados nem agregados espacialmente entre
imagens.

Mapa vazio, não finito ou degenerado fica `unavailable`, com Base64 `null` e sem
substituto sintético. O resultado pode terminar `finish`, mas o PDF da versão
composta exige imagem original e os dois mapas disponíveis; caso contrário mantém
`409 report_assets_unavailable`. O PDF mostra os dois alvos, hashes abreviados e o
aviso de que representam relevância relativa, não tumor ou localização anatômica.
O comportamento legado do PDF não muda.

#### API, interface e LLM

`GET /api/v1/model-versions`, autenticado pelo mesmo bearer token dos laudos,
devolve somente versões que a API consegue reconciliar com um binding fresco de
worker. A resposta contém `active_pre_diagnosis_version`, versões classificadoras
com `version`, `bundle_id`, `research_only`, `available`, `limitations` e roles, e
perfis `llm_version`. Não expõe paths, manifest interno, checkpoint ou snapshot.

`POST /api/v1/laudo` continua exigindo `pre_diagnosis_version` explícita. A
interface consulta o endpoint e pré-seleciona a versão ativa disponível; não usa
`v0` como placeholder. Ela mostra rota, ramo, classe final, versão/bundle, os dois
mapas ou indisponibilidades e aviso persistente de pesquisa sem uso clínico.

Para a versão composta, a allowlist textual pode incluir apenas:

- classe final `{id, label, binary, confidence}` em que `binary = route`;
- classes ordenadas do ramo executado;
- `binary_scores`, `branch_scores` e `route`;
- agregados sanitizados dos dois objetos de mapa, sem Base64, matriz, hash ou path;
- identificadores lógicos de perfil/prompt.

Imagem, pixels, IDs de laudo/imagem/owner, paths, hashes, snapshot, bundle manifest,
`patient_context` e metadata arbitrária continuam proibidos. O texto distingue
rota e subtipo condicional, não chama score de probabilidade clínica e não inventa
achados quando um mapa está indisponível.

#### Avaliação e gates operacionais

W003 avalia somente as 963 imagens de `val`, sem reamostragem ou acesso a `test`:
binário, cada ramo isolado no suporte pertinente e fluxo roteado completo. Relata
matriz, recall por classe, macro-F1, sensibilidade/especificidade binárias,
denominadores por base, desconhecido e erros de rota. Números por ID do dossiê
offline ficam em seção separada.

O alvo de latência é o timeout de inferência vigente de 300 s: p95 do fluxo completo
por imagem deve permanecer abaixo dele no host de demonstração. Pico residente dos
três modelos, coexistência necessária e overhead do processo devem manter no mínimo
20% de memória física livre durante o ensaio; sem essa margem, W003 bloqueia o
rollout e documenta o valor medido em vez de reduzir a retenção de jobs. O worker
continua com concorrência `1` por processo.

#### Auditoria W001

- `legacy-release://SHA256SUMS.txt` foi reconstruído com 5.415 entradas atuais;
  SHA-256 do inventário: `c88272acb77ecf1854f3a2ee92398294b5ff12672ad234615c2a74ac7a4b864f`.
  `verify_release.sh` retornou zero e conferiu 5.368 PNGs de treino, três manifestos,
  três pesos e o freeze. Nenhum artefato de teste foi aberto.
- PyTorch 2.12.0/torchvision 0.27.0 carregou os checkpoints com `weights_only=True`
  e `strict=True`, sem chaves ausentes/inesperadas. As saídas foram `1`, `3` e `4`.
- ResNeXt produziu ativações/gradientes finitos `1×2048×7×7` em
  `backbone.layer4`. DenseNet produziu `1×1024×7×7` em
  `features.denseblock4`. `features.norm5` com full backward hook conflitou com a
  ReLU in-place dessa versão; por isso não é o alvo congelado.
- Os vetores de referência em
  `test/fixtures/breakhis_composite/reference-vectors-v1.json` usam somente três
  imagens de validação autorizadas e tolerância absoluta `1e-3`; incluem rota
  benigna, rota maligna e um erro de rota conhecido. `test_accessed=false`.
- Esta cópia não contém `.git`; `.runtime/model-bundles/` ainda não existia; havia
  176.207.409.152 bytes livres em `F:`. Nenhum container Compose estava em execução,
  portanto jobs/bindings reais não puderam ser inventariados. W002 pode implementar
  em ambiente descartável, mas W004 permanece bloqueada até a consulta operacional
  do host alvo e a confirmação da fonte autorizada da imagem de smoke.

## Contrato consolidado: `demo-portal.md`

### Portal demonstrativo integrado

Extensão aprovada pelo plano WOP `0436ef08-9df5-4e3b-adb9-931e69bb6056` em
2026-11-30. Este documento substitui, somente para o portal demonstrativo, as
declarações anteriores de que login por senha e upload HTTP não pertenciam à
entrega. Bearer token, administração, `POST /api/v1/laudo` por `image_id`,
ownership, inferência no worker e os limites não clínicos permanecem vigentes.

#### Superfície HTTP

| Método e rota | Autenticação | Contrato |
| --- | --- | --- |
| `GET /demo` | Pública | Entrega a página de login ou o shell do portal; nenhum dado de laudo é embutido. |
| `POST /api/portal/session` | Login e senha | Cria sessão web e devolve somente perfil mínimo e token CSRF. |
| `GET /api/portal/session` | Cookie | Informa a sessão vigente e renova apenas a janela de inatividade, nunca a validade absoluta. |
| `DELETE /api/portal/session` | Cookie + CSRF + Origin | Revoga a sessão e expira o cookie. |
| `POST /api/v1/laudo/upload` | Cookie web ou Bearer | Normaliza uma imagem e cria o mesmo JOB-001 do endpoint legado. |

O login recebe JSON estrito `{ "login": "...", "password": "..." }`. Falha
sempre retorna `401 invalid_credentials`, sem distinguir conta inexistente,
inativa ou senha inválida. O portal não oferece autocadastro, recuperação de
senha, MFA, login social nem administração visual de usuários.

O upload usa `multipart/form-data`:

| Campo | Regra |
| --- | --- |
| `file` | Obrigatório; uma única parte PNG ou JPEG. |
| `format` | Opcional; default `default`. |
| `llm_version` | Opcional; default `v2`. |
| `pre_diagnosis_version` | Opcional; default da versão composta ativa anunciada por `/model-versions`. |

Sucesso devolve o mesmo envelope `202` de `POST /api/v1/laudo`. O endpoint não
aceita `image_id`, URL, filename como referência persistente, Base64 textual nem
`patient_context`. `POST /api/v1/laudo` continua exigindo seu JSON atual e não
adquire defaults novos.

#### Conta e sessão

- Uma conta demonstrativa compartilhada é criada ou atualizada por comando de
  seed explícito. Login e senha vêm de `DEMO_LOGIN` e `DEMO_PASSWORD`; não há
  senha default válida fora de testes. Startup em ambiente não development
  falha se o portal estiver habilitado e as credenciais não estiverem definidas.
- A senha é armazenada somente como PHC Argon2id: `m=65536 KiB`, `t=3`, `p=2`,
  salt aleatório de 16 bytes e hash de 32 bytes. Rehash ocorre após autenticação
  quando os parâmetros vigentes mudarem.
- O token de sessão possui 32 bytes aleatórios. O cliente recebe o valor bruto
  apenas no cookie `histopathology_demo_session`; PostgreSQL guarda somente
  SHA-256 com pepper independente (`SESSION_TOKEN_PEPPER`).
- Validade absoluta: 8 horas. Inatividade máxima: 30 minutos. Logout,
  desativação do usuário, expiração ou rotação no login revogam a sessão.
- Cookie: `HttpOnly`, `SameSite=Lax`, `Path=/`, sem `Domain`; `Secure` é
  obrigatório fora de `localhost`/loopback. A aplicação confia em headers de
  proxy somente quando `TRUSTED_PROXY_HOPS` está configurado.
- O token CSRF possui 32 bytes, é vinculado à sessão e devolvido no corpo de
  login/consulta. Toda mutação autenticada por cookie exige
  `X-CSRF-Token` e `Origin` exatamente presente em `PORTAL_TRUSTED_ORIGINS`.
  Bearer clients não usam cookie nem CSRF, mas continuam sujeitos a ownership.

Rate limits compartilhados no Redis:

| Operação | Chave | Limite |
| --- | --- | --- |
| Login | IP normalizado e hash do login, separadamente | 5 tentativas por 15 minutos; `Retry-After`. |
| Upload | `owner_id` | 10 aceites por minuto. |
| Sessão GET/logout | sessão ou IP quando ausente | 60 por minuto. |

#### Validação e normalização da imagem

1. Ler o stream em blocos e interromper após `20 MiB` (`20 * 1024 * 1024` bytes).
2. Aceitar somente assinaturas PNG e JPEG; `Content-Type` precisa ser
   `image/png` ou `image/jpeg` e coincidir com a assinatura.
3. Decodificar integralmente com Pillow, tratando warning de bomba de
   descompressão como erro. Limites: largura e altura entre 1 e 12.000 pixels e
   no máximo 40.000.000 pixels.
4. Rejeitar truncamento, animação/múltiplos frames, payload polyglot detectável,
   modo inválido e conteúdo que deixa bytes relevantes após o fim da imagem.
5. Aplicar orientação EXIF durante a decodificação, converter para RGB e
   reencodar: PNG sem metadata ou JPEG qualidade 95 sem EXIF/ICC/comentários.
6. Persistir apenas bytes normalizados em Base64 e seu SHA-256. Nome original,
   path local e metadata do arquivo não são persistidos nem logados.

Erros estáveis: `upload_too_large` (`413`), `unsupported_image_type` (`415`),
`invalid_image` (`422`), `image_dimensions_exceeded` (`422`),
`invalid_origin` (`403`), `csrf_failed` (`403`) e `rate_limit_exceeded` (`429`).
Nenhum erro reflete bytes, nome original, caminho, senha ou token.

#### Origem única, persistência e assíncrono

Cada laudo novo tem exatamente uma origem:

- `remote_image_id`: `image_id` positivo e sem upload persistido; ou
- `uploaded_image`: `image_id = null` e `payload.input_image_base64` já contém a
  imagem normalizada antes da publicação.

A migration torna `image_id` anulável, acrescenta `image_source` com valores
fechados e constraint XOR. Registros antigos com `image_id` são migrados para
`remote_image_id`. Não há backfill de bytes nem alteração de resultados antigos.

O aceite do upload valida modelo/readiness, persiste laudo, origem, snapshot e
imagem normalizada numa transação curta, commita e publica exclusivamente
`{ "laudo_id": "<uuid>" }`. O worker resolve primeiro a imagem persistida quando
`image_source = uploaded_image`; a rota remota existente permanece inalterada.
Imagem nunca entra no broker, log, LLM ou nome de arquivo operacional.

#### Experiência do portal

O backend serve HTML/CSS/JavaScript same-origin sem build Node. Estados visíveis e
acessíveis: sessão ausente, autenticação em progresso, pronto para upload,
validação local, envio, enfileirado, cada etapa real de processamento, concluído,
erro recuperável, erro terminal e sessão expirada.

O usuário pode arrastar/soltar ou selecionar um PNG/JPEG e vê preview local,
tamanho e remoção antes do envio. Após `202`, polling usa backoff de 1 s até 5 s,
respeita `Retry-After`, para em estado terminal e permite retomar pelo ID guardado
na sessão do navegador. Resultado composto apresenta decisão binária, exatamente
um ramo especializado, scores condicionais, imagem, mapa binário, mapa do ramo,
proveniência segura e download do PDF. Score binário nunca é rotulado como
probabilidade clínica e score do ramo nunca é comparado como se fosse global.

O portal não repete banners genéricos informando que a própria página é uma
demonstração. Informações técnicas necessárias para interpretar scores, ramos e
mapas permanecem junto ao resultado, sem alegação clínica. Navegação por teclado,
foco, labels, contraste WCAG AA, `aria-live` para progresso e respeito a
`prefers-reduced-motion` são obrigatórios.

#### Headers, cache e compatibilidade

HTML e respostas autenticadas usam `Cache-Control: no-store`,
`X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, política de
permissões restritiva e CSP same-origin sem inline script. Assets versionados
podem usar cache imutável. A página não incorpora CDN, analytics ou conteúdo de
terceiros.

A identidade visual usa localmente a marca sistêmica oficial do Instituto Federal
do Espírito Santo, obtida na página institucional `https://www.ifes.edu.br/download-de-marcas`;
o navegador não acessa esse domínio durante o uso do portal.

Bearer/dev token, cabeçalhos administrativos, laudos legados, mock `v0`, snapshots
e PDF existentes continuam compatíveis. A sessão web é uma credencial adicional,
não substitui ou amplia permissões. Webhooks, replay e cancelamento permanecem
fora do escopo.

## Contrato consolidado: `dto-contracts.md`

### Contratos de payload

Cada fronteira usa DTO próprio, data-only; Service converte DTO↔Model. A semântica abaixo é canônica; ai-usage.md define matemática e endpoints.md define HTTP.

#### Entrada e aceite HTTP

`CreateHistopathologyReportViewDTO`:

| Campo | Regra |
| --- | --- |
| `image_id` | Inteiro positivo obrigatório; fonte do proprietário |
| `model.pre_diagnosis_version` | String obrigatória de versão registrada/ativa |
| `model.llm_version` | String obrigatória; perfil lógico registrado, `v1` legado ou `v2` configurável |
| `format` | String, default `default` |
| `patient_context` | Objeto JSON opcional ou `null`; preservado, nunca enviado à LLM |

Este DTO legado não aceita arquivo, pixels ou Base64 como entrada. O upload usa DTOs próprios de demo-portal.md e converge no mesmo DTO de Service após normalização. `CreateHistopathologyReportResponseViewDTO` contém `laudo_id`, `status = proc`, `model` com versões solicitadas e `format`. Backend obtém owner da autenticação, não do corpo, e captura snapshots internamente.

#### Resposta de consulta

`HistopathologyReportResponseViewDTO` e seu DTO de Service preservam campos existentes:

| Campo | Tipo/semântica |
| --- | --- |
| `laudo_id` / `status` | Identificador e estado oficial |
| `classification` / `confidence` | ID vencedor (ou valor legado) e score, anuláveis |
| `heatmap_base64` / `input_image_base64` | Imagens persistidas, anuláveis, só para proprietário autenticado |
| `report` | Texto persistido ou `null` |
| `model` | Versões solicitadas, ou `null` no legado incompleto |
| `format` | Formato ou `null` |
| `created_at` / `finished_at` | ISO-8601 UTC ou `null` |
| `error` | `{code, message, details}` seguro ou `null` |

Campos aditivos anuláveis: `classification_label`, `binary_classification`, `class_scores`, `binary_scores`, `route`, `branch_scores`, `final_class`, `heatmap_features`, `binary_heatmap_base64`, `binary_heatmap_features`, `model.bundle_id` e `report_generation`. Seus tipos/semântica são os de models.md e composite-inference.md. Expor em `report_generation` apenas campos enumerados nesse contrato, sem prompt, paths, endpoint privado, credencial ou erro bruto. Não expor `payload`, `patient_context`, metadata arbitrária, controle de lease ou snapshot integral.

No legado, novos campos desconhecidos são `null`; não preencher objetos vazios ou scores inventados. Testar clientes com campos aditivos/labels novos. Se houver enum fechado incompatível, preservar versão legada ou acordar `/v2`, sem quebrar silenciosamente `/api/v1`.

`HistopathologyReportStatusViewDTO`: `laudo_id`, `status`, `stage` (etapa real ou `null`) e `progress` (inteiro 0–100 ou `null`). Sem medição objetiva retornar `null`; tabela fixa por estado não é progresso medido.

#### Inferência e imagem internas

`RunInferenceDriverDTO` transporta referência local/resolvida da imagem, versão solicitada e snapshot esperado para a instância já carregada; dados de paciente não são necessários ao classificador configurável. A referência nunca é pública nem enviada ao gerador textual. `PredictionResultDriverDTO` transporta classificação/confidence, label/binary, scores, mapa Base64, features, snapshot e metadados técnicos seguros. Para bundle composto, o DTO técnico acrescenta `bundle_id`, `route`, `binary_scores`, `branch_scores`, `final_class`, os dois mapas/features e os três hashes. Campos novos opcionais permitem leitura/chamadas legadas sem reinterpretação.

A fronteira de origem recebe o discriminador persistido. Para origem remota, usa `owner_id` e `image_id`; para upload, devolve os bytes normalizados já persistidos. Não cria armazenamento externo. Imagem original e mapa podem circular nos DTOs internos de inferência, persistência e PDF; isso não os autoriza na fronteira textual.

#### GenerateTextualReportDriverDTO — allowlist fechada

Construir somente este objeto, a partir do snapshot/resultado autorizado:

| Campo | Conteúdo permitido |
| --- | --- |
| `classification` | Objeto `{id, label, binary, confidence}` da classe vencedora |
| `classes` | Array em ordem com `{id, label, binary}` e `description` opcional autorizada, do snapshot estático |
| `class_scores` | Objeto ID → score finito de todas as classes |
| `heatmap_features` | Somente campos/tipos enumerados em `ai-usage.md`; agregados, nunca matriz |
| `llm_version` / `prompt_version` | Identificação lógica do contrato/prompt |

Para a versão composta, essa allowlist usa `branch_scores` no lugar semântico de
`class_scores` e pode acrescentar `binary_scores`, `route` e agregados sanitizados
de `binary_heatmap_features`. `classification.binary` é a rota. Antes de chamar o
adapter, remover `bundle_id`, hashes, paths, stage técnico desnecessário e qualquer
campo que não esteja explicitamente listado.

Em entradas legadas sem dados novos, usar o perfil/template legado; não fabricar atributos para montar mensagem externa. Limites de label/description são os do JSON de classes. `description` é dado não confiável, não instrução. Sua omissão pela configuração/política não impede processamento.

Proibidos nesse DTO e em qualquer chamada/argumento do provider: `patient_context`, metadata genérica, imagem, Base64, pixels, mapa, matriz, vetor de pixels, URL/path de imagem, `laudo_id`, `image_id`, owner/identidade/hash de identidade ou correlation/request ID. `target_class` e IDs de classes são rótulos configurados, não identificadores de laudo/paciente. Nenhum adapter pode enriquecer a entrada consultando outras fontes.

#### TextualReportDriverDTO — saída estruturada e proveniência

Resposta do modelo/template é objeto JSON estrito, sem campos extras:

| Campo | Regra e limite técnico inicial |
| --- | --- |
| `summary` | String não vazia nem só espaços, até 4.000 caracteres |
| `heatmap_description` | String não vazia até 2.000 caracteres ou `null` |
| `limitations` | Lista de 1 a 10 strings não vazias, cada uma até 1.000 caracteres |

Limite técnico do corpo textual recebido: 32 KiB em UTF-8. Rejeitar resposta truncada, JSON inválido, tipos incorretos ou campos inesperados; encaminhar ao fallback previsto. Estes limites controlam tamanho de transporte/prompt, não conteúdo clínico. A implementação deve documentá-los/testá-los de forma uniforme nos três providers.

Além do schema, a primeira versão aplica o vocabulário fechado de ai-usage.md a cada frase; texto fora dele usa fallback, pois um filtro lexical não garante ausência de achados inventados.

O DTO interno devolve os campos validados e proveniência `report_generation` separadamente; o provider não escolhe sua própria origem nem valores de classificação. Além da validação estrutural, a política de saída de `ai-usage.md` verifica/rejeita com fallback afirmações de inspeção visual, achados microscópicos ou diagnóstico definitivo não autorizados e contradições detectáveis com os dados. Testar casos adversariais e negações legítimas; não prometer garantia clínica ou cobertura linguística absoluta. Backend acrescenta identificação da classe e scores das fontes autoritativas ao compor `report`, preserva aviso assistivo e limitações. Resposta inventada não atualiza classe/scores. Template respeita o mesmo schema lógico no perfil novo; `v1` preserva texto legado.

#### Persistência e job

`InsertHistopathologyReportRepositoryDTO` transporta owner, `image_source`, `image_id` anulável, formato, payload/contexto compatível, versões, snapshot e status inicial. Em upload, o payload já contém a imagem normalizada. `UpdateHistopathologyReportResultRepositoryDTO` transporta ID, tentativa válida, resultado, `input_image_base64`, `heatmap_base64`, `binary_heatmap_base64`, respectivos features, texto, snapshots/proveniência e estado final. Imagem original é gravada em `payload.input_image_base64`, nunca nova referência de storage. Campos compostos são anuláveis e persistidos na mesma conclusão atômica; aliases legados são conferidos antes da escrita.

`InsertInferenceResultRepositoryDTO` registra duração/metadata técnica, ligado à mesma conclusão atômica. `HistopathologyReportRepositoryResultDTO` devolve todos os campos novos opcionais e imagens nos formatos existentes. Interfaces de persistência devem permitir aquisição, verificação de tentativa e conclusão consistente; detalhes de SQL ficam no driver.

`ProcessHistopathologyReportJobDTO` contém exclusivamente `{ "laudo_id": "<uuid>" }`. Configuração, features, correlação e imagem são recuperadas pelo laudo/registro interno; não acrescentar esses dados ao corpo do broker.

#### PDF

`GeneratePreReportPdfDriverDTO` recebe imagem original, mapa, classification, score, label/binary quando disponíveis, `report` persistido e proveniência segura. Para resultado composto recebe também rota, scores condicionais, mapa binário e a proveniência enumerada dos dois mapas. PDF é binário `application/pdf`; erros continuam JSON. Não recebe contexto do paciente, não chama LLM nem classificador e não regenera texto antigo ausente.

#### Listagem de versões

`ListModelVersionsResponseViewDTO` contém
`active_pre_diagnosis_version`, array `pre_diagnosis_versions` e array
`llm_versions`. Cada versão classificadora pública contém somente `version`,
`bundle_id` anulável, `available`, `research_only`, `roles` e `limitations`.
Bindings, heartbeats, hashes e paths permanecem em DTOs internos do Service/Driver.

#### Erros e serialização

`ErrorResponseDTO`: `code` estável, `message` segura, `details` objeto ou `null` e `correlation_id`. Não expor input bruto, tokens, SQL, stack trace, path, prompt, exceção ou payload interno. Erros de validação automática também seguem esse envelope, sem repetir entrada sensível. Datas ISO-8601 UTC, JSON com números finitos; contratos HTTP documentados no OpenAPI.

## Contrato consolidado: `endpoints.md`

### Endpoints HTTP

Prefixo `/api/v1`, FastAPI/OpenAPI. JSON nas requisições/respostas, exceto sucesso do PDF (`application/pdf`) e respostas `204`. IDs de laudo/usuário/token são UUIDs opacos; `image_id` é inteiro positivo. Datas ISO-8601 UTC. Nenhum endpoint HTTP executa inferência ou chama LLM.

#### Autenticação e erros comuns

Laudos exigem `Authorization: Bearer <token>`, validado pelo mecanismo atual: token dev configurável ou token opaco ativo associado a usuário ativo. Sem serviço externo de identidade, JWT ou expiração. Administração usa separadamente `X-Admin-Login` e `X-Admin-Password`. Ownership é obrigatório em consulta, status e PDF.

Toda falha usa envelope seguro:

```json
{"code":"stable_error_code","message":"Mensagem segura","details":{},"correlation_id":"uuid"}
```

Validação automática de JSON/schema/path/query do FastAPI preserva HTTP `422`, normalizada para `invalid_payload` nesse envelope, sem input bruto. Validação de domínio após parsing mantém `400 invalid_payload`; versão inválida mantém `422 invalid_model_version`. Essa distinção reconcilia o comportamento HTTP existente com o contrato de erro seguro; não converter indiscriminadamente todos os `422` em `400`.

Token ausente/inválido → `401 unauthorized`; ownership negado → `403 forbidden`; exceção inesperada → `500 internal_error`. Não devolver paths, SQL, stack traces, prompts, credenciais ou metadata interna. `X-Correlation-Id` existente é aceito/propagado internamente de forma segura; gerar ID quando ausente. `X-Request-ID` também identifica request. Nenhum desses IDs vai à LLM.

#### Sessão web e upload demonstrativo

As rotas de sessão em `/api/portal/session` e `POST /api/v1/laudo/upload` são
definidas integralmente em demo-portal.md. Elas são aditivas:
Bearer token, administração e o endpoint JSON abaixo permanecem compatíveis.

#### POST `/laudo`

```json
{
  "format": "default",
  "image_id": 123,
  "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"},
  "patient_context": {}
}
```

`image_id` e ambas as versões são obrigatórios; `format` default `default`; `patient_context` é objeto opcional/`null`, mantido por compatibilidade e excluído da LLM. Para modelo configurado isolado, selecionar `model_version` do JSON em `pre_diagnosis_version`. Para o pipeline composto, selecionar `breakhis-three-model-v3` somente quando `GET /model-versions` o declarar disponível; o snapshot fixa o bundle e os três hashes. `llm_version = v2` usa provider escolhido no `.env`, sem o cliente escolher provider no corpo.

Verificar imagem pela fonte do proprietário, validar versões/snapshots, persistir `proc`, commitar e publicar somente ID. Resposta `202`:

```json
{"laudo_id":"550e8400-e29b-41d4-a716-446655440000","status":"proc","model":{"llm_version":"v1","pre_diagnosis_version":"v0"},"format":"default"}
```

| HTTP | Condição/código |
| --- | --- |
| `202` | Aceito e job publicado |
| `400` | Validação de domínio: `invalid_payload` |
| `401` / `403` | Autenticação/ownership |
| `404` | Imagem comprovadamente inexistente: `image_not_found` |
| `422` | JSON/schema inválido: `invalid_payload`; versão inválida/inativa: `invalid_model_version` |
| `429` | Limite de requisições excedido: `rate_limit_exceeded` |
| `500` | `queue_publish_failed` ou outra falha técnica segura |

Falha de fila após commit persiste `err_internal`/término e retorna `500`, conforme flows.md. Falha de infraestrutura da fonte não é `404` de imagem inexistente. A API usa metadados/readiness, não carrega checkpoint.

#### GET `/laudo/{laudo_id}`

Retorna estado e resultado persistidos: `202` em estado não terminal; `200` em `finish` **ou erro terminal**. Consultar erro terminal é consulta bem-sucedida, com `status/error` do pipeline. Comuns: `401`, `403`, `404 report_not_found`, `422 invalid_payload` para UUID inválido, `429` e `500` técnico.

Exemplo sintético de resultado novo:

```json
{
  "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "finish",
  "classification": "classe_a",
  "classification_label": "Classe A",
  "binary_classification": "benigno",
  "confidence": 0.68,
  "class_scores": {"classe_a": 0.68, "classe_b": 0.22, "classe_c": 0.10},
  "binary_scores": {"benigno": 0.68, "maligno": 0.32},
  "heatmap_features": {
    "feature_schema_version": "v1", "method": "grad_cam", "target_class": "classe_a",
    "status": "available", "normalization": "min_max_per_image", "synthetic": false,
    "high_activation_threshold": 0.7, "high_activation_fraction": 0.18,
    "quadrant_activation_share": {"upper_left": 0.42, "upper_right": 0.23, "lower_left": 0.20, "lower_right": 0.15}
  },
  "heatmap_base64": "base64...",
  "input_image_base64": "base64...",
  "report": "Texto assistivo sobre os resultados e indicadores disponíveis.",
  "report_generation": {
    "llm_version": "v2", "prompt_version": "v2", "prompt_hash": "hash-ilustrativo",
    "provider_requested": "ollama", "provider_effective": "ollama",
    "model_requested": "modelo-configurado", "model_effective": null,
    "config_hash": "hash-ilustrativo", "fallback": false, "fallback_reason": null
  },
  "model": {"llm_version": "v2", "pre_diagnosis_version": "multiclasse-v1"},
  "format": "default", "created_at": "2026-10-29T12:00:00Z",
  "finished_at": "2026-10-29T12:01:00Z", "error": null
}
```

Campos de resultados ainda inexistentes ficam `null` em processamento. Registros antigos preservam seus valores, inclusive classificação original e Base64; campos novos desconhecidos ficam `null`. A versão composta acrescenta `route`, `branch_scores`, `final_class`, `binary_heatmap_base64`, `binary_heatmap_features` e `model.bundle_id`; os aliases legados seguem composite-inference.md. `model_snapshot`, `patient_context`, payload e metadata genérica não são expostos. dto-contracts.md enumera campos.

#### GET `/laudo/{laudo_id}/status`

Endpoint leve, HTTP `200` para qualquer laudo encontrado/autorizado, inclusive processamento e erro terminal:

```json
{"laudo_id":"550e8400-e29b-41d4-a716-446655440000","status":"running_inference","stage":"running_inference","progress":null}
```

Estados: `proc`, `running_inference`, `generating_heatmap`, `generating_report`, `persisting_results`, `finish`, `err_internal`, `err_model`, `err_timeout`, `err_image`. Etapa deve refletir execução real; percentual fica `null` sem medição objetiva. Erros: `401`, `403`, `404`, `422`, `429`, `500` como consulta completa.

#### GET `/laudo/{laudo_id}/pre-laudo.pdf`

PDF sob demanda a partir do PostgreSQL, sem nova inferência/LLM. `200 application/pdf`, `Content-Disposition: attachment; filename="pre-laudo-{laudo_id}.pdf"`.

Conteúdo: ID do laudo, classificação/score, label/equivalente binário quando existentes, texto `report` persistido e proveniência segura quando disponíveis, imagem original, mapa e aviso de que o pré-laudo automatizado não substitui avaliação profissional. Não exigir campos novos de laudos antigos nem regenerá-los. Sem contexto de paciente ou infraestrutura.

| HTTP | Condição/código |
| --- | --- |
| `200` | Legado: `finish` com classificação e imagem+mapa válidos; composto: classificação, imagem original e os dois mapas válidos |
| `401` / `403` | Autenticação/ownership |
| `404` | `report_not_found` |
| `409` | Processando ou erro terminal: `report_not_ready` |
| `409` | Concluído sem classificação/imagens válidas: `report_assets_unavailable` |
| `422` | UUID inválido: `invalid_payload` |
| `429` / `500` | Limite excedido / falha técnica segura |

Mesmo que um mapa indisponível permita `finish`, o PDF continua retornando `409 report_assets_unavailable`. Na versão composta, a exigência vale individualmente para `binary_heatmap_base64` e `heatmap_base64`. Imagens vêm dos campos persistidos, só após ownership.

#### GET `/model-versions`

Rota autenticada sob `/api/v1`; não carrega pesos. Sucesso `200`:

```json
{
  "active_pre_diagnosis_version": "breakhis-three-model-v3",
  "pre_diagnosis_versions": [
    {
      "version": "breakhis-three-model-v3",
      "bundle_id": "breakhis-three-model-v3-20261129",
      "available": true,
      "research_only": true,
      "roles": ["binary", "benign_branch", "malignant_branch"],
      "limitations": ["Demonstração/pesquisa; sem uso clínico."]
    }
  ],
  "llm_versions": ["v1", "v2"]
}
```

Somente bindings frescos e coerentes aparecem com `available = true`. A projeção
não inclui path, hash de identidade, checkpoint, manifest completo, snapshot,
heartbeat ou endereço do worker. Erros comuns: `401`, `429` e `500` seguro; marker
ou registro inválido torna readiness falso e não produz versão fictícia.

#### Administração existente

Preservar autenticação via cabeçalhos e os contratos atuais:

| Método/rota | Entrada/resultado |
| --- | --- |
| `POST /admin/users` | `name`, `image_base_url` HTTP(S); `200` com usuário criado |
| `GET /admin/users` | `200` com lista atual de usuários |
| `DELETE /admin/users/{user_id}` | Desativa usuário/revoga tokens associados; `204`; inexistente `404 user_not_found` |
| `POST /admin/tokens` | `user_id`, `label` opcional; `200` com token opaco emitido; usuário inválido `404 user_not_found` |
| `GET /admin/tokens` | `user_id` opcional na query; `200` com metadados, nunca token bruto/hash |
| `DELETE /admin/tokens/{token_id}` | Revoga token; preserva `204` atual inclusive sem inventar novo erro por inexistência |

Cabeçalhos errados/ausentes → `401`; domínio inválido → `400`; parsing automático → `422`; falha técnica → `500`. Token bruto só aparece na emissão autorizada, não na listagem/logs. Ações administrativas são auditadas; não conferem novo bypass de ownership das rotas de laudo, replay ou cancelamento.

#### Saúde, limites e compatibilidade

`/health`, `/live` e `/ready` ficam fora do prefixo de laudos; observability.md define liveness e readiness sem segredos. Readiness falha com `503`, sem executar inferência ou LLM.

Rate limiting de produção preserva limites já previstos: `POST /laudo` 10 req/min e `GET /laudo/*` 60 req/min; contrato operacional e testes devem definir chave/janela e `Retry-After`, sem alterar autenticação. security.md define isolamento.

OpenAPI precisa conter schemas, exemplos e responses reais. Novos campos são aditivos em `/api/v1`, com compatibilidade verificada nos clientes; se incompatível, preservar legado por versão ou acordar `/v2`. Somente o upload de demo-portal.md é autorizado; webhooks, replay e cancelamento não têm endpoint.

## Contrato consolidado: `flows.md`

### Fluxos e regras de negócio

Contratos compartilhados: endpoints.md, models.md, dto-contracts.md, async.md, ai-usage.md, persistence.md e security.md.

#### UC-001 — Criar solicitação

Ator: usuário/sistema autenticado. Pré-condições: identidade válida, imagem acessível pela fonte do proprietário, versões registradas e compatíveis, sistema async pronto. Gatilho: `POST /api/v1/laudo`.

1. Autenticar pelo mecanismo dev/opaco existente e atribuir owner a partir do contexto autenticado.
2. Validar estrutura e semântica; validar versões de classificação/perfil textual e sua disponibilidade pelos metadados/heartbeat, sem carregar pesos na API. Para bundle composto, marker/registro público e binding fresco do mesmo processo worker precisam coincidir em bundle, manifest e três hashes.
3. Resolver imagem usando `image_base_url` do proprietário mais `image_id` e verificar existência/acessibilidade. Não aceitar URL arbitrária de imagem no POST.
4. Fixar versões, classes, hashes e configuração textual/mapa efetivas em snapshot; registrar correlação interna.
5. Persistir laudo `proc` e confirmar transação.
6. Publicar exclusivamente `{ "laudo_id": "<uuid>" }` após commit.
7. Retornar `202` com ID, estado, versões e formato.

Alternativas:

| Condição | Resultado |
| --- | --- |
| Token ausente/inválido/revogado ou usuário inativo | `401 unauthorized` |
| Recurso de outro proprietário | `403 forbidden` |
| Imagem comprovadamente inexistente | `404 image_not_found` |
| Versão desconhecida/inativa/incompatível | `422 invalid_model_version` |
| Validação automática de JSON/schema/UUID pelo FastAPI | `422 invalid_payload`, envelope seguro |
| Validação de domínio restante após parsing | `400 invalid_payload` |
| Fonte de imagem falha por rede/infraestrutura | Erro técnico seguro `500`; não disfarçar como imagem inexistente |
| Falha ao publicar após commit | Persistir `err_internal`, código `queue_publish_failed`, término; retornar `500 queue_publish_failed` |

A falha de fila preserva o contrato existente; não retornar `202` se a publicação falhou. Mensagem entregue apesar de erro ambíguo não pode processar laudo já terminal. Se a marcação de falha também falhar, registrar ocorrência segura para reconciliação operacional; não alegar consistência que o banco não confirmou.

Pós-condição de sucesso: laudo persistido com snapshot, job publicado e correlação. Não existe inferência inline nem carregamento GPU no request. Não se adiciona chave de idempotência HTTP ou deduplicação por imagem não prevista: uma nova requisição aceita cria um laudo; a idempotência obrigatória é do processamento por `laudo_id`.

##### UC-001A — Criar solicitação por upload

O fluxo demonstrativo autentica por cookie web ou Bearer, valida e normaliza a
imagem conforme demo-portal.md, persiste os bytes antes do commit
e então executa os passos 4–7 de UC-001. A fonte remota não é consultada. O job e
o processamento continuam idênticos e recebem apenas `laudo_id`.

#### UC-002 — Processar laudo

Ator: worker pronto. Pré-condições: laudo persistido, job válido, modelo/perfil carregados compatíveis. Gatilho: JOB-001.

1. Recuperar laudo e correlação; validar terminalidade e adquirir execução atomicamente com tentativa/lease.
2. Comparar snapshots/hashes solicitados com instâncias/configuração carregadas. Não usar modelo/provider alterado silenciosamente.
3. Resolver/obter imagem pela fonte do proprietário; nenhuma transação permanece aberta durante HTTP.
4. Registrar `running_inference` e executar modelo reutilizado; calcular classe vencedora e todos os scores. Na versão composta, executar binário e somente o ramo previsto, preservando `binary_scores`, `branch_scores`, rota e classe final separadamente.
5. Registrar `generating_heatmap`, produzir Grad-CAM do alvo correto e indicadores da matriz numérica. Na versão composta, produzir um mapa da rota binária e outro da classe do ramo; cada um pode ficar indisponível individualmente, sem mapa sintético de substituição.
6. Registrar `generating_report`, construir allowlist textual e gerar/validar texto pelo perfil congelado. Falha prevista de provider usa template com origem/fallback explícitos.
7. Registrar `persisting_results`; em transação curta única gravar resultado técnico, campos do laudo, imagem em `payload.input_image_base64`, mapa em `heatmap_base64`, texto, proveniência e `finish`/timestamps, condicionados à tentativa válida.
8. Confirmar processamento da mensagem somente após persistência confirmada.

Alternativas: execução duplicada ativa ou laudo terminal não executa IA novamente; lease expirada permite recuperação controlada; incompatibilidade de snapshot/modelo termina `err_model`; imagem ausente/inválida termina `err_image`; timeout recuperável segue retries e só se torna `err_timeout` ao esgotar política; falha transitória retorna a espera; falha técnica permanente/esgotada termina `err_internal`. async.md detalha tentativas e recuperação.

Mapa indisponível pode resultar em `finish` com texto assistivo que informe a limitação e sem `heatmap_base64`; PDF continua `409 report_assets_unavailable`. Fallback textual bem-sucedido é conclusão com proveniência, não erro de inferência. Configuração inválida de startup impede prontidão.

Pós-condição: resultado consistente ou erro terminal seguro, com tentativas auditadas. Falha recuperável ainda não é terminal. Chamadas externas podem repetir após crash; não prometer exatamente uma chamada à LLM.

#### UC-003 — Consultar laudo

Ator: proprietário autenticado. Gatilho: `GET /api/v1/laudo/{laudo_id}`.

1. Autenticar, validar UUID, buscar laudo e verificar ownership antes de entregar dados.
2. Montar projeção pública dos dados persistidos, incluindo Base64 permitido ao proprietário e campos novos opcionais. Campos compostos mantêm aliases legados exatamente como definido em composite-inference.md, sem reinterpretação de registros antigos.
3. Retornar `202` em estado não terminal; `200` em `finish` ou erro terminal. Erro do pipeline aparece em `status/error`, não como falha HTTP da consulta bem-sucedida.

Inexistente: `404 report_not_found`; outro proprietário: `403 forbidden`. Nenhuma chamada a IA/LLM, nova classificação ou mudança de snapshot. Auditoria de acesso é permitida; resultado permanece inalterado.

#### UC-004 — Consultar status

Ator: proprietário autenticado. Gatilho: `GET /api/v1/laudo/{laudo_id}/status`.

Autenticar, buscar e verificar ownership, devolver `200` com estado/etapa reais e `progress = null` quando não houver medição objetiva. Laudo inexistente retorna `404`, acesso negado `403`. Não estimar percentual usando apenas uma tabela fixa de estados.

#### UC-005 — Baixar pré-laudo PDF

Ator: proprietário autenticado. Pré-condição: laudo `finish`, classificação e duas imagens persistidas válidas. Gatilho: `GET /api/v1/laudo/{laudo_id}/pre-laudo.pdf`.

Verificar identidade/ownership, estado e imagens; gerar PDF com classificação/score, label e equivalente binário quando existentes, texto `report` persistido, proveniência segura e aviso assistivo, mais imagem original e mapa. Ler diretamente PostgreSQL. Não chamar IA/LLM, buscar de novo a imagem ou exigir dado novo inexistente no legado.

Erros: `404 report_not_found`, `403 forbidden`, `409 report_not_ready` em processamento/erro terminal, `409 report_assets_unavailable` sem classificação ou imagem válida. Para resultado composto, os dois mapas precisam estar disponíveis; o PDF os apresenta separadamente com seus alvos e limitações. Falha inesperada de geração: `500 internal_error`. Não incluir contexto de paciente, segredo ou infraestrutura. Nenhuma mutação do laudo; acesso pode ser auditado.

#### UC-006 — Listar versões disponíveis

Ator: usuário autenticado. Gatilho: `GET /api/v1/model-versions`.

Autenticar, ler somente registro público/marker sanitizados e consultar bindings de
worker em uma visão consistente. Devolver a versão classificadora ativa, versões
disponíveis e perfis textuais; versão composta só aparece disponível quando um
mesmo processo worker anuncia os três componentes e hashes do bundle ativo.
Não carregar pesos, expor path/snapshot nem transformar ausência de worker em
fallback para `v0`. A chamada é somente leitura.

#### Administração e limites

Rotas existentes de usuários/tokens mantêm cabeçalhos `X-Admin-Login` e `X-Admin-Password`, resultados e auditoria; não criam novo papel ou permissão sobre laudos. O upload demonstrativo é a única exceção documentada; webhooks, replay e cancelamento continuam fora da entrega.

## Contrato consolidado: `malignant-improvement-v1.md`

### Candidatos para melhorar o ramo maligno — pesquisa v1

Data: 2026-11-24. Registrado antes de novos treinos ou novas métricas de agregação. Pedido: explorar se o ramo maligno pode chegar a pelo menos **10/11 = 90,9%** de acurácia por ID completo na validação atual. A validação contém DC 6, MC 2, PC 1 e `desconhecido` 2; portanto essa meta é altamente instável e não é critério de eficácia clínica.

#### Entradas congeladas

Usar apenas `train` e `val` dos manifestos v3/v1 em `legacy-research://dataset/manifests_three_model_v1/`, freeze SHA-256 `004b9cf3842aee5819c4360988e184bf240775f27356ac44419668e6159f9dcb`. Preservar `test` fechado. Não alterar split, rótulos, transformação de validação ou pesos baseline. O binário `legacy-research://weights/three_model_v1/binary_v3/best.pth`, SHA-256 `8ee18775d5e253c3977aac318d683deabbe3c2ebbe45df1696ba50f4ea5e67c1`, foi treinado no **mesmo split** e não viu teste. Reutilizar somente seu backbone, com carga estrita e cabeça maligna nova. Não usar W004, pesos externos nem download.

#### Estratégias limitadas

1. **A — transferência binária + sampler balanceado:** ResNeXt50 inicializado com backbone do binário v3, cabeça de quatro saídas aleatória, ajuste completo com AdamW `lr=0,0001`, batch 16, seed 20261124, `group_balanced=true` (mesma fórmula de classe/base do baseline), loss CrossEntropy não ponderada.
2. **B — transferência binária + amostragem natural:** mesmo backbone, cabeça, seed e hiperparâmetros, com `group_balanced=false` e loss CrossEntropy não ponderada. Essa comparação isola o efeito do sampler. Não executar A e B simultaneamente na GPU.
3. **C — média equilibrada por ampliação:** sem novo treino, agrupar probabilidades do checkpoint maligno baseline por ID e por ampliação, fazer a média dentro de cada ampliação presente e depois a média entre ampliações. Comparar à média por imagem existente. Não ajustar pesos de ampliação nem limiar.

Os treinos A/B mantêm máximo **1.000 épocas** e early stop após 12 épocas sem melhora ≥0,005 na **macro-F1 por ID completo**, incluindo `desconhecido`. Checkpoints, otimização, hashes, tempo e memória ficam em `legacy-research://weights/malignant_improvement_v1/`; preservar os pesos originais.

#### Seleção e avaliação

Por candidato, reportar o checkpoint de melhor macro-F1, acurácia por ID, macro-F1, recall e F1 de DC/MC/PC/`desconhecido`, matriz de confusão, falsa aceitação de `desconhecido` e desempenho por imagem. Depois comparar A/B/C e baseline com a **mesma regra de agregação por média de probabilidades por ID**, exceto C, cuja regra é explícita. Prioridade: maior macro-F1 por ID; depois maior acurácia; depois menor falsa aceitação de `desconhecido`; depois baseline por menor complexidade. Declarar também se algum candidato chegou a 10/11 **com acerto não zero em MC, PC e `desconhecido`**. Não escolher uma época retrospectivamente pela acurácia depois de usar macro-F1 para salvar pesos.

Esta é uma busca adicional no mesmo conjunto de 11 IDs já usado para selecionar época e agregação. Qualquer melhora é evidência exploratória e tem risco elevado de sobreajuste. O teste permanece fechado pela falta de revisor estatístico e pelo gate técnico anterior; este estudo não autoriza liberação clínica nem integração do produto.

## Contrato consolidado: `models.md`

### Modelos de domínio

Significado dos dados e invariantes; implementação data-only em Services conforme arquitetura. Sem regras clínicas adicionais.

#### Convenções

`laudo_id` e IDs de usuário/token/sessão são UUIDs opacos; `image_id` é inteiro positivo na origem remota e `null` na origem upload. Datas persistentes são UTC, timezone-aware. JSON contém somente dados serializáveis e números finitos.

#### HistopathologyReportModel

| Campo | Tipo lógico e significado |
| --- | --- |
| `id` / `owner_id` / `image_id` | Identidade pública, proprietário autenticado e referência remota anulável |
| `image_source` | `remote_image_id` ou `uploaded_image`; exatamente uma origem válida |
| `status` | Estado oficial do pipeline |
| `format` | Formato solicitado, default `default` |
| `payload` | Solicitação original e chave interna `input_image_base64` com imagem obtida |
| `patient_context` | Objeto opcional mantido por compatibilidade; nunca enviado à LLM nem incluído no PDF |
| `model_versions` | `pre_diagnosis_version` e `llm_version` solicitados |
| `classification` | ID da classe vencedora no driver configurado; valor original preservado no legado |
| `classification_label` | Label vencedor ou `null` sem fonte |
| `binary_classification` | `benigno`/`maligno` da classe vencedora, ou `null` no legado |
| `confidence` | Score vencedor finito em `[0,1]`, ou `null` antes do resultado |
| `class_scores` | Objeto ID → score de todas as classes ou `null` no legado |
| `binary_scores` | Somas por `benigno`/`maligno` ou `null`; não redefine vencedor |
| `route` | Ramo `benigno`/`maligno` executado na versão composta, ou `null` no legado |
| `branch_scores` | Scores condicionais somente do ramo composto executado, ou `null` |
| `final_class` | Classe vencedora do ramo composto; igual a `classification` nessa versão |
| `heatmap_base64` | Mapa serializado válido ou `null`, nunca caminho |
| `heatmap_features` | Agregados/metadados versionados definidos em ai-usage.md, ou `null` no legado |
| `binary_heatmap_base64` | Mapa da decisão binária composta ou `null` |
| `binary_heatmap_features` | Proveniência/agregados do mapa binário composto ou `null` |
| `bundle_id` | Identidade imutável do bundle composto, ou `null` no legado |
| `report` | Texto assistivo composto a partir de dados autoritativos e saída validada |
| `model_snapshot` | Configuração efetivamente solicitada, congelada no aceite |
| `report_generation` | Proveniência efetiva/fallback, definida abaixo |
| `error_code` / `error_message` | Código e mensagem seguros ou `null` |
| `created_at` / `updated_at` / `finished_at` | Timestamps; último só em estado terminal |

`classification` só existe após inferência. Cada imagem possui uma classe principal, não lista de diagnósticos simultâneos. Scores, mapeamento binário e label vêm do snapshot usado, jamais de inferência textual. ai-usage.md define softmax, sigmoid, empates e mapas indisponíveis.

Na versão composta, `binary_classification = route`, `classification = final_class`
e `class_scores = branch_scores`. Os pares precisam ser exatamente iguais; a
duplicação é somente compatibilidade pública/persistente. `branch_scores` nunca
contém classes do ramo não executado. Os detalhes normativos estão em
composite-inference.md.

Laudos antigos mantêm classification/report/imagens; novos campos sem dados são `null`. Não deduzir categoria de `cancer`, não fabricar scores/descrições, não regenerar textos antigos ao consultar.

#### ModelSnapshot

Objeto interno JSONB, sem segredo ou caminho público. Contrato lógico mínimo:

| Grupo/campo | Conteúdo |
| --- | --- |
| `schema_version` | Versão do snapshot (`1`) |
| `pre_diagnosis_version` | Versão lógica solicitada |
| `model_config_hash` / `checkpoint_hash` | SHA-256 dos bytes do JSON de classes e dos bytes dos pesos |
| `model_effective_config_hash` | SHA-256 da configuração efetiva normalizada em JSON canônico, sem paths |
| `architecture` / `output_type` / `positive_class_id` | Arquitetura e mapeamento efetivamente validados |
| `classes` | Entradas em ordem, com IDs/labels/binary e descrições opcionais |
| `heatmap_config` | Versão das features, normalização, limiar e tolerâncias numéricas efetivas |
| `textual_config` | Perfil `llm_version`, prompt_version/hash, provider/modelo selecionados, parâmetros não secretos e `config_hash` |

O hash do arquivo de configuração identifica os bytes exatos do JSON; o hash adicional da configuração efetiva usa representação JSON canônica determinística, UTF-8 e chaves ordenadas, preservando ordem dos arrays. Hash de checkpoint e prompt identifica os bytes usados. A implementação documenta a canonicalização para que API e worker comparem exatamente o mesmo contrato. Não incluir segredo, token, path local ou URL da imagem no snapshot. Endpoints de provider e credenciais permanecem na configuração privada do processo; o hash da configuração textual deve detectar mudanças no endpoint e parâmetros não secretos, sem publicá-los nem incorporar chaves/tokens. Rotação de credencial não altera o contrato lógico; mudança de provider/modelo/prompt/endpoint altera o hash.

`model_snapshot` fixa também geração textual e mapa, não apenas as classes. O snapshot não é exposto integralmente na resposta pública. Mudança de configuração não altera snapshots históricos nem autoriza execução incompatível. Registros finalizados legados podem ter snapshot `null`; jobs sem evidência suficiente seguem async.md.

##### Snapshot schema 2 — bundle composto

O schema 1 acima continua para modelos isolados. A versão composta usa schema 2 e
substitui o único `checkpoint_hash` por `bundle_id`, `bundle_manifest_sha256` e uma
lista ordenada de três componentes. Cada componente registra role, arquitetura,
SHA-256 do checkpoint, output, classes, preprocessing e alvo Grad-CAM, sem path.
O snapshot inclui os dois contratos de mapa. Resolver somente por
`pre_diagnosis_version` é inválido: worker e job precisam coincidir em bundle,
manifest e nos três hashes.

#### ReportGeneration

| Campo | Regra |
| --- | --- |
| `llm_version` / `prompt_version` / `prompt_hash` | Perfil lógico e identificação do prompt usado |
| `provider_requested` | `template`, `ollama`, `codex` ou `gemini` selecionado no aceite |
| `provider_effective` | Provider que realmente gerou o texto |
| `model_requested` / `model_effective` | Modelo configurado e identificador efetivo conhecido; `null` quando não aplicável/desconhecido |
| `config_hash` | Hash da configuração textual congelada, sem segredos |
| `fallback` | Booleano: template direto/legado é false; substituição por falha ou evento de ferramenta é true |
| `fallback_reason` | Código seguro ou `null`; nunca exceção, prompt ou stdout/stderr |

Versão real não retornada pelo provider fica `null`, sem alegação falsa de rastreabilidade exata. Campos públicos são projeção segura deste objeto conforme dto-contracts.md.

#### Estados e ciclo de vida

| Estado | Significado |
| --- | --- |
| `proc` | Aceito/em espera ou aguardando retry |
| `running_inference` | Inferência em execução |
| `generating_heatmap` | Geração/validação do mapa e features |
| `generating_report` | Texto/fallback em execução |
| `persisting_results` | Conclusão sendo persistida |
| `finish` | Resultado consistente concluído |
| `err_internal` | Falha técnica terminal, incluindo publicação na fila |
| `err_model` | Modelo/versão/snapshot incompatível ou indisponível permanentemente |
| `err_timeout` | Timeout terminal após política aplicável |
| `err_image` | Imagem ausente/inválida permanentemente |

Caminho normal: `proc → running_inference → generating_heatmap → generating_report → persisting_results → finish`. Registrar etapa antes de executá-la. Qualquer estado não terminal pode chegar ao erro apropriado. Falha recuperável volta a `proc` com tentativa/retry auditados, sem `finished_at`; não marca erro terminal antes da última tentativa. Terminais não são reprocessados automaticamente.

Estado intermediário sozinho não prova worker ativo: usar aquisição atômica, tentativa e lease com expiração. Uma tentativa expirada não pode concluir depois de outra adquirir o job. Relação laudo/resultado técnico é 1:1 lógico de conclusão, mesmo com várias tentativas auditadas.

#### InferenceResultModel e ModelVersionModel

`InferenceResultModel` registra `report_id`, versão/bundle, classificação/confidence compatíveis, duração e metadata técnica segura. O vetor canônico de scores/features e os dois mapas permanecem no laudo; não criar segunda fonte independente. Não recebe prompt completo, segredo ou objeto de runtime.

`ModelVersionModel` registra nome, versão única por tipo (`classification`/`llm`), atividade, timestamps e metadata/hashes necessários à seleção/prontidão. Uma versão ativa identifica configuração disponível; versão lógica isolada não prova checkpoint carregado. Registry/heartbeat devem permitir verificar isso sem importar GPU na API.

#### Consistência e dados não persistidos

Conclusão grava resultado técnico, imagens, campos do laudo, proveniência, status e timestamps em transação curta única. Erro terminal e timestamps também são consistentes. Busca HTTP de imagem, inferência, Grad-CAM e LLM ficam fora da transação.

Não persistir modelos em memória, tensores, sessões, objetos Celery, prompts integrais ou stack traces. A imagem original em Base64 dentro do payload e o mapa em Base64 são dados persistidos obrigatórios quando disponíveis, não exceções a serem movidas para outro serviço. persistence.md define seus campos exatos.

## Contrato consolidado: `observability.md`

### Observabilidade

Logs, métricas, tracing, auditoria e prontidão da execução, sem conteúdo médico ou segredos. Instrumentação respeita arquitetura, security.md e a allowlist textual.

#### Correlação interna

Cada requisição tem request/correlation ID. Preservar `X-Correlation-Id`; aceitar `X-Request-ID` de forma segura ou gerar quando ausente. O mesmo correlation ID liga aceite, persistência, publicação, aquisição, inferência, texto, conclusão e consulta. Salvar vínculo em metadados internos persistidos recuperáveis pelo `laudo_id`; não acrescentar campos ao corpo do JOB-001.

Spans cobrem HTTP → Controller → Services → Drivers e processamento de fila/worker. Correlação da etapa LLM é **interna**: não enviar `correlation_id`, `request_id`, `laudo_id` ou owner ao provider, nem em prompt, argumento, header de aplicação ou metadata da requisição do provider. Não confundir rastrear a chamada com transmitir identificação.

Logs estruturados/JSON incluem quando aplicável timestamp, ambiente, serviço, correlation/request ID, laudo_id, actor_id opaco, worker_id, modelo/perfil, tentativa, duração e código seguro. Campos desconhecidos ficam ausentes/`null`; não inventar IDs no startup. Evitar alta cardinalidade em métricas: IDs/hashes individuais pertencem a log/auditoria restrita, não labels.

#### Eventos mínimos

| Evento | Evidência segura |
| --- | --- |
| `laudo.created` | ID, ator opaco, versões, referência de snapshot, correlação |
| `queue.publish_failed` | ID, código seguro, resultado da marcação de erro |
| `model.loaded` / `model.failed` | Versão, hashes, tipo de cabeça, duração/código; sem path |
| `worker.ready` / `worker.not_ready` | Estado, heartbeat e versões/hashes disponíveis; motivo seguro |
| `laudo.processing_started` | ID, tentativa, worker, versão/hash |
| `laudo.stage_changed` | Etapa anterior/nova, tentativa, timestamp |
| `laudo.inference_finished` | Duração/versão, sem classe/score clínico em log |
| `heatmap.unavailable` | Código seguro e método/versão, sem matriz/features |
| `report.generated` | Perfil/prompt/hash, provider solicitado/efetivo, modelo efetivo conhecido, duração, fallback/código |
| `codex.tool_event` / `codex.failed` | Evento observado ou falha segura, fallback; sem stdout/stderr bruto |
| `worker.retry` | Número da tentativa, motivo seguro, backoff/próxima execução |
| `worker.duplicate` / `worker.lease_recovered` | ID/tentativa, decisão atômica; sem dados clínicos |
| `snapshot.mismatch` | Versão/hash esperado e carregado, tipo da divergência |
| `laudo.finished` / `laudo.failed` | Estado, término, duração/código seguro |
| Ação administrativa/acesso | Ator opaco/canal administrativo, ação, alvo, quando; sem credencial/corpo |

Registrar prompt por versão/hash, nunca texto integral. Provider selecionado e efetivo/fallback são distintos. Versão real não conhecida fica `null`. Eventos demonstram execução/limitação operacional, não qualidade clínica.

#### Sigilo

Nunca logar input_image/heatmap/Base64, pixels/matrizes, contexto do paciente, laudo textual, descrições de classes, features identificáveis, payload completo, prompt integral, tokens/chaves/senhas, URLs de imagem, paths locais ou stdout/stderr bruto. Mensagens de SDK/subprocesso são sanitizadas. Erros públicos não contêm stack trace/SQL/infraestrutura. Testar canais completos, inclusive falhas e startup, com sentinelas sintéticas.

#### Métricas e SLOs

| SLI | Meta existente | Janela |
| --- | --- | --- |
| Disponibilidade API | 99,5% | 30 dias |
| p95 POST `/laudo` | < 300 ms | 7 dias |
| p95 GET `/laudo/{id}` | < 200 ms | 7 dias |
| Falha JOB-001 | < 2% | 7 dias |
| Inferência média | < 5 min | 7 dias |
| 95% dos laudos concluídos | Até 5 min | Medição operacional |
| Timeout de inferência / erro worker | < 1% cada | 7 dias |

Metas não são resultados comprovados; registrar latência real da validação de imagem e dos dados Base64 retornados. Não mascarar etapa HTTP externa para alegar p95 atendido.

Métricas obrigatórias: `reports_created_total`, `reports_finished_total`, `reports_failed_total`, `inference_duration_ms`, `heatmap_generation_duration_ms`, `llm_generation_duration_ms`, `queue_job_retries_total`, `queue_depth`, `active_workers`, `api_requests_total`, `api_latency_ms`, `model_load_failures_total`. Acrescentar contagem de fallback/evento de ferramenta observado, divergência de snapshot, recuperação de lease, duplicidades, tempo em fila, carga de modelo, falhas da fonte de imagem, rollback e contenção/deadlock.

Labels limitados a ambiente, versão lógica, provider, fallback/código, endpoint normalizado, método, status, fila/job e pool. Custos/tokens de LLM apenas quando reportados pelo provider, sem estimativa apresentada como medição real. Capacidade de PostgreSQL inclui imagens/Base64; GPU/memória/throughput são medidas técnicas.

Distribuições clínicas, acurácia, falso positivo/negativo, calibração e drift exigem dados/validação próprios fora desta entrega. Não inventar métricas a partir de fixtures sintéticas ou chamar score de probabilidade clínica validada.

#### Alertas e auditoria

Monitorar worker ausente/heartbeat vencido, fila congestionada (referência existente >100 jobs), erro >5% em 10 min, timeout >3%, latência acima do SLO, carga de modelo falhando, banco/Redis/fonte de imagem indisponíveis, snapshots incompatíveis e fallback persistente. Canais de alerta dependem da operação configurada; a spec não autoriza envio externo de mensagens durante testes.

Auditoria registra quem (ID interno quando disponível), quando, ação, alvo, versão/hash, tentativa, estados anterior/novo e correlação. Registrar mudanças de configuração, revogação/ações administrativas, falhas/retries e acessos ao PDF sem conteúdo médico. Replay e cancelamento não são ações implementadas desta entrega.

| Retenção | Prazo |
| --- | --- |
| Logs de aplicação/worker | 30 dias |
| Auditoria e métricas agregadas | 1 ano |
| Traces distribuídos | 15 dias |
| Registros de jobs/tentativas | 90 dias |

Traces implementam o fluxo pedido; OpenTelemetry pode ser a tecnologia, sem vazar dependência aos Models/DTOs. Exportação externa deve respeitar a política de dados e não incluir payload clínico.

#### Healthchecks e progresso

- `/live`: vida do processo, `200` se respondendo; não executa IA nem exige provider remoto.
- `/ready`: capacidade de aceitar trabalho, `200` pronto ou `503` indisponível; verificar PostgreSQL, Redis e worker/registry/heartbeat com configurações coerentes, sem carregar pesos na API.
- `/health`: resumo operacional seguro de processo/dependências; `200` saudável, `503` quando dependência necessária impede atendimento. Não expor URL, senha, path ou stack trace.

O worker só anuncia prontidão após carga/validação de cada modelo ativo e configuração textual. Checagens não chamam LLM real nem inferência em cada request. Degradação do provider com fallback configurado deve ser visível e distinta de configuração inválida. Uma chamada Codex bem-sucedida não comprova que todas as ferramentas estavam indisponíveis. Timeout/freshness de heartbeat são parâmetros operacionais documentados/testados.

Disponibilidade de um modelo e de um perfil textual é válida para aceite apenas se ambos forem observados com hashes ativos e heartbeats frescos no mesmo worker; dois workers diferentes não constituem uma combinação executável. A leitura não garante que o processo continuará vivo depois dela, por isso o processamento ainda verifica seu snapshot.

Status/etapa refletem trabalho real persistido. `progress = null` sem medição objetiva; porcentagens fixas atribuídas a estados não são medição. Dashboards devem mostrar filas, execução, falhas, tentativas, origem/fallback do texto e disponibilidade real sem dados médicos.

#### Evidências de validação

Correlacionar POST→job→persistência sem IDs enviados à LLM; medir carga única antes dos jobs; comparar snapshots; simular retry/crash/concorrência; verificar health degradado e retorno após recuperação; capturar logs/transportes para ausência de segredos/imagens. Serviços e dados são descartáveis/sintéticos. Falta de runtime/credencial é pendência explícita, não teste aprovado.

## Contrato consolidado: `persistence.md`

### Persistência

PostgreSQL é fonte de verdade de laudos, resultados, versões, usuários/tokens e auditoria. Redis é broker/coordenação, nunca persistência definitiva. Esta spec registra antes do código a decisão de manter imagem e heatmap no banco, substituindo a exigência antiga de armazenamento externo.

#### Imagens e mapas — contrato obrigatório

- Imagem original em Base64: chave `input_image_base64` do JSONB `histopathology_reports.payload`.
- Mapa de calor em Base64: coluna `histopathology_reports.heatmap_base64`.
- Gravação e leitura de laudos novos/antigos mantêm exatamente esses locais e formatos. Consulta e PDF leem PostgreSQL após ownership.
- A origem remota continua sendo `image_base_url` do usuário mais `image_id`; o portal também pode persistir uma imagem normalizada antes da fila conforme demo-portal.md.
- Não implementar/exigir S3, MinIO, buckets, serviço de objetos, `input_image_storage_ref` ou migração das imagens para fora do banco.
- A coluna legada `heatmap_storage_ref` pode permanecer anulável por compatibilidade; não é requisito de armazenamento externo nem deve ser removida destrutivamente.

Não apagar, mover ou reprocessar imagens antigas. Mapas inválidos são `null`; mapa sintético só em mock/fixture identificado. API pode devolver Base64 ao proprietário por compatibilidade; LLM continua proibida de recebê-lo. Capacidade, retenção e backup consideram tamanho acumulado de Base64 sem inventar limites novos de produto.

#### Tabelas e campos

| Tabela | Responsabilidade |
| --- | --- |
| `histopathology_reports` | Solicitação, estado e fonte canônica de resultado completo/imagens |
| `inference_results` | Registro técnico ligado ao laudo, duração e metadata técnica |
| `model_versions` | Versões lógicas ativas, metadados de configuração/hashes e disponibilidade verificável |
| `app_users` | Usuários ativos e sua `image_base_url` |
| `app_tokens` | Hash de token opaco, usuário, label, atividade/revogação; sem expiração nova |
| `audit_logs` | Eventos administrativos/acessos/transições conforme esquema e evolução necessária |
| `web_sessions` | Digest opaco, owner, validade, inatividade e revogação da sessão demonstrativa |

`histopathology_reports` preserva `id`, `owner_id`, `image_id`, `status`, `classification`, `confidence`, `report`, `heatmap_base64`, `heatmap_storage_ref`, `payload`, `patient_context`, `model_versions`, `format`, `error_code`, `error_message`, `created_at`, `updated_at`, `finished_at`.

Para registros novos, `image_source` discrimina `remote_image_id` ou
`uploaded_image` e uma constraint garante exatamente uma origem. `image_id` fica
anulável somente para upload; registros anteriores são remotos.

Adicionar de modo anulável:

| Campo | Tipo lógico e regra |
| --- | --- |
| `classification_label` | Texto, rótulo vencedor |
| `binary_classification` | Texto `benigno`/`maligno` |
| `class_scores` | JSONB ID → score, fonte canônica |
| `binary_scores` | JSONB de agregados por grupo |
| `heatmap_features` | JSONB de indicadores/metadados definidos em `ai-usage.md` |
| `model_snapshot` | JSONB de modelo/classes/pesos/mapa e configuração textual congelados |
| `report_generation` | JSONB de prompt/provider efetivo/fallback |

Definições e campos internos desses JSONs: models.md. Campos desconhecidos de registros antigos ficam `null`; não backfill de classificação, scores, hashes ou proveniência inventados. Manter limite de 128 caracteres do ID de classification.

`inference_results` mantém ID, report_id, versão, classification/confidence compatíveis, metadata e duração, datas e colunas legadas existentes. Não duplicar `class_scores`/features em segunda fonte independente. Conclusão é 1:1 lógica por laudo; tentativas podem ser auditadas separadamente sem criar resultados concorrentes. Não apagar histórico anterior para impor unicidade: migration e código tratam compatibilidade com dados legados.

`model_versions` conserva versão única por tipo, nome, atividade, metadata e criação. Registro/heartbeat permitem comparar hashes entre aceite e worker. API não carrega pesos para verificar prontidão.

#### Snapshots e hash

Congelar no aceite versão do modelo, classes/descrições em ordem, hashes de configuração/checkpoint, parâmetros das features e perfil/prompt/provider/configuração textual. Hash SHA-256 e canonicalização determinística são definidos em models.md. Registrar somente dados necessários à reprodutibilidade, sem chaves de API, tokens, prompts completos ou paths públicos.

Configuração é imutável para job aceito. Worker compara instância carregada/snapshot; incompatibilidade não autoriza atualizar registro antigo silenciosamente. Resultado final inclui provider solicitado e efetivo, versão/prompt/hash e motivo seguro de fallback. Configuração operacional privada não aparece na projeção HTTP.

O registro de versão ativa pode ser reconciliado após troca e reinício inclusive com o mesmo identificador lógico. A operação serializada rejeita configurações conflitantes ainda anunciadas por workers não expirados; snapshots de laudos já aceitos permanecem imutáveis. O prazo de heartbeat e a espera necessária em troca com a mesma versão são operacionais e documentados.

#### Transações e consistência

Para coordenar publicação ambígua com aquisição, a migration seguinte acrescenta
`publication_state` e `publication_deadline_at` anuláveis ao laudo. Apenas novos
aceites recebem `pending`; sucesso muda para `confirmed` e falha ou prazo vencido
para `failed`, com erro terminal e auditoria na mesma transação. `null` preserva
laudos legados. Nenhuma mensagem, conteúdo clínico ou credencial é duplicada nessa
barreira; ela não cria outbox nem recuperação automática de jobs nunca publicados.

1. Criação: solicitação, owner, versões/snapshot, status inicial, correlação e timestamps em transação curta; commit antes de publicar job.
2. Aquisição/renovação: operação atômica identifica tentativa, lease/heartbeat e número de tentativas. Pode exigir campos/tabela técnica nova documentada em migration; estado intermediário sozinho não é lock.
3. Finalização: verificar tentativa ainda válida e gravar resultado técnico, imagem em `payload.input_image_base64`, mapa, classificação/scores/features, texto/proveniência, `finish` e timestamps na mesma transação curta.
4. Erro terminal: erro seguro, status, término e liberação de tentativa consistentes. Falha recuperável registra retry sem tornar laudo terminal.

Falha intermediária da conclusão deve reverter tudo, sem `finish` parcial. Não manter transação aberta durante HTTP da imagem, inferência, Grad-CAM, LLM, backoff ou renderização do PDF. ACK do job após commit. Duplicidade e tentativa expirada não sobrescrevem resultado. async.md define recuperação e publicação com erro `500`/`err_internal`.

A idempotência é de execução por laudo. Requisição POST nova não ganha deduplicação por imagem/cliente sem contrato específico. Estados terminais impedem reprocessamento automático; replay/cancelamento estão excluídos.

#### Índices, migrações e compatibilidade

Preservar PK/FKs e índices por status, criação, término, image_id e versões usados no produto. Acrescentar índices/constraints de aquisição e consulta conforme a estratégia técnica validada. Queries parametrizadas; timestamps `timestamptz`/UTC; números finitos validados antes de persistir.

Alembic, nova migration versionada/commitada; não editar `001`/`002`, não alterar schema manualmente em produção. Upgrade e downgrade devem ser testados em PostgreSQL descartável com dados sintéticos/legados representativos. Downgrade remove somente estruturas da nova migration e preserva as colunas/imagens anteriores; não prometer retenção dos novos metadados após sua remoção.

#### Retenção, capacidade e recuperação

| Dado | Retenção existente |
| --- | --- |
| Laudos e imagens/mapas persistidos | Indefinida inicialmente |
| Logs técnicos | 30 dias |
| Auditoria | 1 ano |
| Registros de jobs/tentativas | 90 dias |
| Métricas agregadas | 1 ano |

Sem remoção/soft delete de laudos nesta entrega. Desativação de usuário/revogação de token permanece conforme administração existente, sem apagar laudos. Arquivamento, anonimização e retenção regulatória configurável são futuros.

Produção requer backups protegidos, restauração/recuperação pontual e planejamento de capacidade incluindo Base64. Metas existentes RPO < 1 h e RTO < 4 h são objetivos operacionais. Redis/cache pode acelerar polling, registry e rate limit, mas não substitui estado canônico/auditoria no PostgreSQL.

#### Sigilo e validação

Não persistir prompts integrais, segredos, tokens brutos (exceto entrega transitória no ato de emissão), stdout/stderr sensível, stack traces ou objetos runtime. Não copiar `patient_context` para metadata de inferência/LLM. Seeds e testes usam somente dados sintéticos, banco/API/fila descartáveis e isolados; nunca produção.

Medir tempo de query, contenção/lease, deadlocks, retry, rollback, falha transacional e tamanho operacional do banco sem logar conteúdo. Testes devem demonstrar leitura legada, upload persistido antes da fila, imagem/mapa nos campos atuais, rollback de conclusão, concorrência, crash e recuperação. Webhooks, replay e cancelamento não são requisitos desta entrega.

## Contrato consolidado: `project.md`

### Projeto

| Campo | Valor |
| --- | --- |
| Produto | Histopathology AI Backend |
| Versão da spec | 0.2.0 |
| Atualização | 2026-10-29 |
| Decisão de escopo | Modelos e limites atuais |

#### Objetivo

Backend assistivo de inferência histopatológica assíncrona: recebe a referência de uma imagem, executa classificação, gera mapa de relevância e produz pré-laudo textual a partir dos resultados numéricos permitidos. O pré-laudo não substitui avaliação profissional. Scores e mapas não demonstram validade clínica, área tumoral ou diagnóstico definitivo.

#### Escopo da entrega

- API para criar, consultar e acompanhar laudos e baixar PDF com os dados persistidos.
- Binário existente e checkpoints multiclasse compatíveis com a arquitetura implementada; classes por JSON recebido na construção do classificador; uma classe principal por imagem.
- Modelos carregados uma vez por processo do worker, registry por versão, snapshots/hashes e preservação de jobs aceitos.
- Grad-CAM da classe vencedora e indicadores determinísticos antes da aplicação de cores.
- Ollama local, Codex CLI e Gemini como alternativas textuais via `.env`, com timeout, validação, fallback e origem efetiva. Codex depende de security.md.
- PostgreSQL para solicitação, resultados, snapshots, imagem original e mapa; Redis/Celery para jobs mínimos, retries e recuperação de crashes.
- Autenticação dev/opaca e administração atuais, ownership, rate limiting, correlação, tracing e prontidão.
- Portal demonstrativo de pesquisa integrado ao backend conforme demo-portal.md; substitui `frontend/` e `SIMULACAO/` sem criar produto clínico.

#### Fora da entrega

Webhooks, replay e cancelamento permanecem excluídos. Login/sessão web e upload são autorizados exclusivamente para a extensão demonstrativa de demo-portal.md. Também estão fora: treinamento fora do pipeline de pesquisa aprovado, busca de datasets ou pesos multiclasse reais, anotação médica, validação clínica, diagnóstico definitivo, gestão de pacientes/hospitais, DICOM/PACS, billing, novos papéis/RBAC, JWT/provedor de identidade e implantação externa implícita.

Não implementar nem exigir S3, MinIO, buckets ou drivers de objetos. A fonte HTTP configurada por usuário continua usada para obter a imagem; isso não altera sua persistência no PostgreSQL. Fixtures sintéticas validam execução multiclasse, não desempenho de modelo real ainda não fornecido.

#### Iniciativa experimental separada — BreaKHis

O plano WOP `6f6c0ace-6923-47d9-ada4-4d36df7961fb`, autorizado para execução em 2026-11-23, acrescenta treinamento e avaliação **de pesquisa** de dois modelos sobre BreaKHis. Seu contrato está em training.md, com fronteira de código em docs/architecture-and-contracts.md. A exclusão de treinamento acima continua válida para a entrega da API aprovada em 2026-10-29; este programa é uma iniciativa versionada distinta. Não altera endpoints, autenticação, LLM, persistência, classes do checkpoint legado ou critérios de prontidão do worker.

O plano WOP `163db985-8a45-43a4-a82d-27c26427e965`, agora em versão 4, rege o split integral e novos treinos experimentais de binário e dois ramos. A distribuição por subtipo, a inclusão das 69 bases/7.661 imagens elegíveis e o balanceamento somente no amostrador de treino estão em training-three-model-v4.md. Os protocolos v2/v3 e artefatos `three_model_v1/v2` permanecem históricos. O teste novo continua lacrado e o uso clínico continua excluído.

Checkpoints experimentais ficam fora do registro ativo de produção. A eventual compatibilidade com a inferência existente exige teste de contrato e decisão explícita posterior. O plano não autoriza implantação clínica, diagnóstico autônomo, distribuição de imagens ou alegação de desempenho clínico.

O plano WOP `a8c8c37e-6b00-42b1-b4a8-a569b0a3d740` é essa decisão explícita
posterior apenas para o app de demonstração/pesquisa. Seu contrato está em
composite-inference.md: uma versão lógica carrega os três
checkpoints publicados, executa binário → ramo por imagem e produz dois Grad-CAM.
A implementação não equivale à ativação; W003 precisa provar paridade, métricas por
imagem, fila e rollback e W004 precisa conferir o host antes de mudar a versão ativa.
Uso clínico, teste lacrado e inferência por ID/lote continuam fora do escopo.

#### Stack e ambiente local

| Papel | Tecnologia/contrato |
| --- | --- |
| API | FastAPI e OpenAPI, sem pesos/GPU no processo HTTP |
| Runtime | Python 3.12 coerente no projeto, Docker e documentação |
| Banco | PostgreSQL 16; dados e imagens em Base64 nos campos existentes |
| Async | Redis + Celery; somente `laudo_id` no corpo da mensagem |
| Inferência desta entrega | Legado PyTorch/ConvNeXt Small e ResNeXt50 32x4d; versão demonstrativa composta acrescenta ResNeXt50 binário/benigno e DenseNet121 maligno no worker, sob bundle verificado |
| LLM | Ollama, Codex CLI, Gemini ou template, conforme perfil/configuração |
| Dev | Docker Compose com PostgreSQL, Redis, API e worker; fonte sintética acessível |

O plano WOP `0436ef08-9df5-4e3b-adb9-931e69bb6056` acrescenta o portal
same-origin e substitui a fonte HTTP sintética da demonstração por upload
normalizado. O caminho remoto continua disponível para clientes legados.

`scripts/dev.ps1 up` valida `infra/compose.yaml`, executa `docker compose up --build -d` e mostra status/URLs, sem apagar volumes. O provider escolhido, seu runtime/modelo e suas credenciais precisam existir no ambiente do worker; presença no host não prova disponibilidade no container. Nenhum serviço de armazenamento adicional é necessário.

#### Configuração de execução

Variáveis do processo têm precedência sobre `.env`; carregar o arquivo explicitamente na execução local ou via `env_file`/`environment` no Compose. Segredos reais nunca pertencem a exemplos, comandos ou logs. Alterar configuração, JSON, pesos ou provider exige reinício; jobs aceitos seguem async.md.

| Variável | Obrigatoriedade/default e escopo |
| --- | --- |
| `APP_ENV` | `development` no exemplo local; não altera aceitação do token dev |
| `DATABASE_URL` | API/worker; default existente `postgresql://alkimim:alkimim@localhost:5432/alkimim`; no Compose usar `postgres` |
| `REDIS_URL` | Default existente `redis://localhost:6379/0`; no Compose usar `redis` |
| `CELERY_BROKER_URL` | Default `REDIS_URL` |
| `MODEL_CONFIG_PATH` | Um JSON; necessário para ativar modelo configurado se a alternativa abaixo não for usada |
| `MODEL_CONFIG_PATHS_JSON` | Array JSON de caminhos; mutuamente exclusivo com `MODEL_CONFIG_PATH` |
| `MODEL_CHECKPOINT_PATH` | Exigido quando JSON não informa `weights_path`; exemplo `/app/legacy-model://final_best.pth` |
| `MODEL_BUNDLES_ROOT` | Raiz somente leitura dos bundles no worker; default operacional `/model-bundles` quando a versão composta estiver habilitada |
| `MODEL_BUNDLE_ACTIVE_PATH` | Marker `active.json`; worker valida manifest/pesos e API lê somente marker+registro público por mounts separados |
| `MODEL_BUNDLE_REGISTRY_ROOT` | Diretório de metadados sanitizados montado na API; não contém checkpoints |
| `HEATMAP_HIGH_ACTIVATION_THRESHOLD` | Default `0.7`, finito em `[0,1]`, registrado nas features |
| `TEXTUAL_REPORT_DRIVER` | `template`, `ollama`, `codex` ou `gemini`; default compatível `template`, aplicado ao perfil `v2` |
| `TEXTUAL_REPORT_TIMEOUT_SECONDS` | Default `30`, positivo; limite da chamada textual |
| `TEXTUAL_REPORT_PROMPT_VERSION` | Default `v2` para perfil novo; versão suportada obrigatória |
| `OLLAMA_BASE_URL` | Exigido para `ollama`; exemplo de container `http://host.docker.internal:11434` |
| `OLLAMA_MODEL` | Nome não vazio e disponível para `ollama`; sem modelo clínico presumido |
| `CODEX_MODEL` | `gpt-5.6-luna`; sem substituição silenciosa |
| `CODEX_REASONING_EFFORT` | `low` |
| `CODEX_API_KEY` | Credencial opcional para a invocação Codex no worker, via ambiente; alternativa ao diretório dedicado de autenticação |
| `CODEX_AUTH_DIRECTORY` | Diretório de autenticação Codex previamente provisionado no worker e fora do repositório; alternativa exclusiva a `CODEX_API_KEY`, sem divulgar o caminho |
| `GEMINI_MODEL` | Nome não vazio para `gemini`; sem substituição automática |
| `GEMINI_API_KEY` | Segredo obrigatório somente para `gemini`; sem default real |
| `AUTH_DEV_TOKEN` | Default existente `dev-token`, fixo configurável |
| `AUTH_DEV_OWNER_ID` | Default existente `11111111-1111-1111-1111-111111111111` |
| `ADMIN_LOGIN` / `ADMIN_PASSWORD` | Defaults existentes `admin` / `admin123`, configuráveis |
| `TOKEN_PEPPER` | Default existente `change-me-pepper`, para hash de tokens opacos |
| `PORTAL_ENABLED` | Default `true` em `development` e `false` nos demais ambientes; quando habilitado fora de desenvolvimento exige configuração segura abaixo |
| `SESSION_TOKEN_PEPPER` | Pepper independente do bearer; sem default aceitável fora de desenvolvimento |
| `PORTAL_TRUSTED_ORIGINS` | Lista exata separada por vírgulas; somente HTTPS fora de desenvolvimento |
| `PORTAL_COOKIE_SECURE` | Default `false` em desenvolvimento e `true` nos demais ambientes |
| `PORTAL_SESSION_ABSOLUTE_SECONDS` / `PORTAL_SESSION_IDLE_SECONDS` | Defaults `28800` / `1800`; o idle não pode exceder a validade absoluta |
| `UPLOAD_MAX_BYTES` / `UPLOAD_MAX_PIXELS` / `UPLOAD_MAX_DIMENSION` | Defaults `20971520` / `40000000` / `12000` |
| `DEMO_LOGIN` / `DEMO_PASSWORD` | Sem credencial default; configurados juntos para o seed e obrigatórios se o portal estiver habilitado fora de desenvolvimento |
| `DEMO_NAME` | Nome de apresentação da conta sem privilégio administrativo; default de seed `demo-user` |
| `LOG_LEVEL` | Default existente `INFO` |

Defaults de autenticação preservam o código atual, inclusive o pepper; `change-me-in-production` no exemplo do plano era demonstrativo. Não acrescentar bloqueio do dev-token por ambiente. A documentação operacional deve listar também parâmetros técnicos de retry, lease, heartbeat e inferência efetivamente implementados. Não ocultar configuração obrigatória ausente por fallback.

#### Perfis, atores e glossário

`pre_diagnosis_version` seleciona modelo registrado; `v0` é o mock legado. `llm_version` identifica perfil lógico de prompt/contrato: `v1` preserva template legado e `v2` usa o provider configurado. Provider solicitado, efetivo e fallback são distintos.

Usuário autenticado por bearer ou sessão web cria/consulta seus próprios laudos. Administrador técnico administra usuários/tokens pelos cabeçalhos atuais. Worker executa pipeline. A fonte da imagem é exclusivamente a URL base do proprietário mais `image_id` ou os bytes normalizados do upload persistidos no laudo. Heatmap representa relevância relativa para uma saída, não segmentação clínica. Snapshot fixa configuração e hashes. Correlation ID liga a execução interna, sem sair para LLM.

#### Requisitos operacionais

UTC e JSON, logs estruturados sem conteúdo médico/segredos, transações curtas, timeouts configuráveis, retries transitórios, conclusão idempotente e escala por réplicas. Metas existentes: disponibilidade 99,5%, API p95 < 300 ms e inferência média < 5 minutos; observability.md detalha indicadores. São metas, não desempenho comprovado.

Sem compliance médica formal nesta entrega. Evoluções de LGPD/HIPAA, anonimização, auditoria imutável, drift, multi-tenant e múltiplas GPUs não devem ser declaradas implementadas sem evidência.

## Contrato consolidado: `README.md`

### Especificações de negócio

Esta pasta define **o que construir**; `docs/architecture-and-contracts.md#` define camadas, dependências e testes. Ler ambas conforme `AGENTS.md`.

#### Contrato vigente

As decisões aprovadas substituem requisitos anteriores conflitantes. Estes documentos especificam a entrega; resultados e limites dos modelos ativos permanecem separados em `docs/modelos-em-producao.md`.

- FastAPI, Python 3.12, PostgreSQL e Redis/Celery; inferência somente no worker, com modelos carregados antes do consumo de jobs.
- Classes por JSON, descrição opcional, binário e multiclasse compatíveis; uma única classe vencedora por imagem.
- Ollama, Codex CLI ou Gemini por configuração; template determinístico e proveniência explícita. Nenhuma imagem, identificação ou contexto do paciente é enviado à LLM.
- Autenticação existente: token dev configurável, tokens opacos ativos e cabeçalhos administrativos. A extensão demonstrativa acrescenta sessão web opaca com login/senha, sem JWT ou novo RBAC.
- Imagem em `histopathology_reports.payload.input_image_base64`; mapa em `histopathology_reports.heatmap_base64`, no PostgreSQL. Nenhum S3, MinIO ou armazenamento de objetos é requisito.
- O portal demonstrativo autoriza somente o upload HTTP definido em demo-portal.md. Webhooks, replay e cancelamento continuam fora da entrega. Treinamento e validação clínica permanecem fora da entrega da API de 2026-10-29.

A extensão demonstrativa do plano WOP `a8c8c37e-6b00-42b1-b4a8-a569b0a3d740`
é definida em composite-inference.md. Ela acrescenta uma
versão composta de pesquisa com três checkpoints, sem alterar a proibição de uso
clínico, sem abrir o teste lacrado e sem autorizar ativação antes dos gates
operacionais do próprio plano.

#### Índice e responsabilidade dos contratos

| Documento | Contrato canônico |
| --- | --- |
| project.md | Objetivo, escopo, stack e configuração |
| models.md | Entidades, classificação, snapshots, proveniência e estados |
| flows.md | Criação, processamento, consulta e PDF |
| endpoints.md | Rotas, status HTTP, autenticação e compatibilidade |
| dto-contracts.md | Fronteiras, campos públicos, allowlist textual e saída |
| ai-usage.md | JSON de classes, scores, Grad-CAM, prompts e providers |
| composite-inference.md | Bundle, rota binário→ramo, resultado v2, dois mapas e rollout de demonstração |
| demo-portal.md | Login/sessão, upload normalizado, origem única, UX e compatibilidade do portal integrado |
| persistence.md | PostgreSQL, consistência, migrações e retenção |
| async.md | JOB-001, retries, concorrência, startup e jobs em espera |
| security.md | Auth preservada, ownership, dados e limitações do Codex |
| observability.md | Correlação, auditoria, métricas, prontidão e sigilo |
| training.md | Programa experimental BreaKHis, protocolo prévio e gates de avaliação |
| training-three-model.md | Protocolo v2 do binário e dos dois ramos com `desconhecido` |
| training-three-model-v4.md | Split integral das 69 bases/7.661 imagens, distribuição por subtipo e balanceamento apenas no amostrador de treino |
| training-three-model-v3.md | Protocolo histórico da execução v2, que excluiu bases para equilibrar partições |
| aggregation-three-model-v2.md | Agregação por ID completo derivado, com base numérica como sensibilidade |
| malignant-improvement-v1.md | Comparação experimental pré-registrada de estratégias para o ramo maligno |

Ler primeiro `project.md`, depois o fluxo e suas fronteiras. Não inventar regras clínicas, classes ou permissões ausentes. Dúvida de produto indispensável deve ser esclarecida antes da implementação dependente; decisões técnicas seguem `docs/architecture-and-contracts.md`.

## Contrato consolidado: `security.md`

### Segurança

Contrato da entrega aprovada; arquitetura define as fronteiras. Preservar autenticação existente, limitar saída de dados e verificar ownership. Não atribuir compliance clínica ou anonimização comprovada a estes controles.

#### Autenticação preservada

Rotas de laudos recebem `Authorization: Bearer <token>`:

1. Header/token ausente, vazio ou inválido retorna `401 unauthorized`.
2. O token igual a `AUTH_DEV_TOKEN` autentica o usuário configurado em `AUTH_DEV_OWNER_ID`; default `dev-token` e owner `11111111-1111-1111-1111-111111111111`.
3. Outros tokens são opacos: calcular hash com `TOKEN_PEPPER` e consultar `app_tokens`/`app_users`. Somente token ativo associado a usuário ativo autentica. Inexistente, revogado ou usuário inativo retorna `401`.
4. Não aceitar token arbitrário nem tratar texto com aparência de JWT como prova de identidade.

O token dev permanece configurável e seu default/disponibilidade não mudam com `APP_ENV`. A configuração atual não o desabilita automaticamente em produção. Não acrescentar restrição por ambiente, expiração, validação de assinatura/issuer/audience, JWT, refresh token, provedor de identidade ou novos papéis/RBAC. Esta é uma decisão expressa de manutenção do comportamento, não afirmação de que JWT foi implementado. Tokens opacos permanecem ativos até revogação/desativação conforme mecanismo existente.

A sessão web demonstrativa é um mecanismo adicional e segue integralmente
demo-portal.md. Ela não muda a validade dos tokens de API nem
concede acesso além do mesmo `owner_id`.

#### Administração

Preservar `X-Admin-Login` e `X-Admin-Password` comparados à configuração existente (`ADMIN_LOGIN = admin`, `ADMIN_PASSWORD = admin123` como defaults configuráveis). Credenciais inválidas/ausentes → `401`.

Rotas atuais criam/listam/desativam usuários e criam/listam/revogam tokens opacos; endpoints.md fixa métodos/resultados. Token bruto só é devolvido na emissão autorizada; banco conserva hash, e listagens não devolvem hash/token. `TOKEN_PEPPER` mantém default atual `change-me-pepper`; exemplos são valores de desenvolvimento, nunca segredos reais.

Auditar ações administrativas sem senha, token ou corpo completo. Cabeçalhos administrativos não concedem bypass novo de ownership das rotas de laudo e não implementam replay/cancelamento.

#### Ownership e entrada

Todas as consultas de laudo, status e PDF verificam `owner_id` antes de entregar resultados/imagens. Outro proprietário recebe `403 forbidden`; inexistente recebe `404`. Owner deriva da autenticação, não do POST. Fonte da imagem é resolvida pela URL base cadastrada do proprietário e `image_id`, sem URL arbitrária no corpo de criação. Validação da existência distingue ausência confirmada de falha de infraestrutura.

Validação estrutural/semântica, queries parametrizadas, DTO mínimo do job, ambientes isolados e URLs/erros internos não expostos. Não mudar regras de criação/admin existentes sob pretexto de introduzir papéis novos.

#### Dados e fronteiras

| Dado | Persistência | Saída permitida |
| --- | --- | --- |
| Imagem original | PostgreSQL `histopathology_reports.payload.input_image_base64` | Proprietário autenticado na consulta/PDF; nunca LLM/log |
| Heatmap | PostgreSQL `histopathology_reports.heatmap_base64` | Proprietário autenticado na consulta/PDF; nunca LLM/log |
| Classificação/scores | Laudo e registro técnico conforme contrato | Proprietário; allowlist textual autorizada |
| Contexto de paciente | Solicitação/contexto por compatibilidade | Não LLM, PDF, logs nem metadata genérica |
| Texto do laudo | `report` persistido | Proprietário autenticado/PDF; nunca log integral |
| Prompt | Fonte estática versionada; registro guarda versão/hash | Prompt de sistema ao provider, nunca prompt integral nos logs/laudos |
| Token/chave/senha | Configuração segura; token opaco somente hash no banco | Credencial estritamente no canal de autenticação requerido; jamais prompt/log |
| IDs de laudo/owner/request/correlação | Estado/telemetria internos restritos | API conforme contrato; nunca LLM |

Nenhum storage externo é exigido. Coluna legada `heatmap_storage_ref` não autoriza migração de imagens. Base64 para o proprietário é resposta autorizada compatível, distinta de envio à LLM.

O endpoint de versões projeta somente metadados sanitizados do registro público.
A API não monta o diretório de checkpoints. Nomes de arquivos, paths de host,
heartbeat, endereço de worker e snapshot integral não são resposta pública.

#### Política de saída para LLM

Permitir somente o DTO fechado de dto-contracts.md: classe vencedora, scores, classes/descrições opcionais autorizadas, agregados pequenos do mapa e perfil/prompt lógico. Não transmitir imagem, mapa, Base64, pixels, matriz, vetor, URL/path de imagem, ID do laudo/imagem/paciente/owner, hashes de identidade, `patient_context`, `correlation_id`, `request_id` ou metadata arbitrária. Nem Ollama local pode receber pixels por conveniência.

Construir allowlist explícita em objeto novo e validar a entrada completa de cada adapter. Nenhum adapter acrescenta campos, anexos, ferramenta de visão, busca ou execução. Sem `images`/tools no Ollama e sem anexos/ferramentas no Gemini; Codex segue a decisão e as limitações abaixo.

Na versão composta, permitir apenas rota, scores binários/condicionais, classe final
e agregados sanitizados dos dois mapas. Remover `bundle_id`, hashes, paths, manifest,
snapshot e Base64 antes do adapter. A duplicação pública `class_scores`/
`branch_scores` não autoriza enviar os dois objetos como fontes independentes.

Descrições são dados estáticos não confiáveis, limitados a 2.000 caracteres, sujeitos à política de saída; jamais instruções nem dados de paciente. Prompt delimita essa fronteira; a saída passa por schema e verificação de conteúdo com fallback para alegações de inspeção visual, achados microscópicos/diagnóstico definitivo não autorizados e contradições detectáveis, conforme `ai-usage.md`. Testes adversariais verificam violações e negações legítimas. Prompt isolado não basta, e a validação automatizada não prova correção clínica nem detecção linguística exaustiva: classificação/scores autoritativos vêm do backend e texto continua assistivo.

Ausência de identificadores diretos não prova anonimização. Documentar risco de agregados/descrições antes de uso externo. Codex CLI local pode enviar texto ao serviço do provider; aplica-se a mesma política do Gemini. Não chamar provider real com dados de paciente nesta validação.

#### Codex: decisão e limites

`gpt-5.6-luna`, esforço `low`, não interativo, stdin, subprocesso sem shell e diretório temporário. Verificar versão/autenticação no ambiente do worker e usar instrução prioritária suportada para somente responder, sem ferramentas ou edição. No CLI 0.144.5, `model_instructions_file` foi observado como mensagem `developer`, não `system` literal. O comando não inclui o caminho do projeto; configuração pessoal não é carregada intencionalmente.

Em 2026-10-29 o solicitante dispensou, por enquanto, a comprovação de que todas as ferramentas estejam indisponíveis e aceitou diretório temporário, esforço `low` e uma instrução prioritária para não usá-las. Manter a allowlist de dados, isolar a configuração quando suportado e não carregar intencionalmente MCPs, plugins ou hooks. Diretório temporário, prompt e `read-only` não provam bloqueio de ferramentas nem de acesso ao restante do filesystem; documentar essa limitação sem alegar isolamento completo. Caso eventos de ferramenta sejam observados, rejeitar a resposta e usar fallback; isso não desfaz eventual acesso já ocorrido. A chave `CODEX_API_KEY` fica no ambiente do processo Codex; se alguma ferramenta conseguir executar código, pode acessar esse ambiente e outros recursos disponíveis. Planejar o worker e suas credenciais considerando essa limitação, sem afirmar bloqueio que não foi comprovado. Não alterar configuração pessoal nem copiar segredos ao repositório.

#### Segredos, transporte, erros e logs

TLS externo em produção; banco/worker privados; criptografia de banco/backups e gestão segura de credenciais de produção. Variáveis de ambiente/secret manager, sem secrets reais no repositório, CLI, prompt, teste ou logs. Preservar defaults existentes não significa tratar esses exemplos públicos como credenciais secretas.

Nunca logar imagem, Base64, heatmap/matriz, texto médico, descrições, features identificáveis, prompt integral, contexto de paciente, token/chave/senha ou stdout/stderr bruto. Guardar somente IDs internos necessários, códigos seguros, versão/hash e durações em canais restritos. Erros HTTP e validação automática usam envelope sanitizado, sem refletir input sensível.

#### Rate limiting e auditoria

Rate limiting obrigatório em produção; limites já previstos: `POST /laudo` 10 req/min e `GET /laudo/*` 60 req/min. Compartilhar controle entre réplicas; documentar/testar chave e janela operacional sem alterar identidade/permissões. Excedente → `429 rate_limit_exceeded` com `Retry-After` seguro. Quotas de inferência adicionais e novo RBAC permanecem futuros.

Auditar criação/acesso, alteração de status, retries, concorrência/recuperação, mudança de modelo/configuração, fallback, eventos observados do Codex e ações administrativas. IDs são internos/opacos, não nomes de paciente; não colocar identificação em labels de métricas ou na chamada LLM.

#### Limites da entrega

Sem compliance médica formal, exclusão seletiva/anonimização automatizada ou exportação em massa; PDF autorizado já existe e permanece. Melhorias regulatórias, auditoria imutável e multi-tenant são futuras. Somente o upload normalizado do portal foi acrescentado; webhooks, replay e cancelamento continuam excluídos. Testes usam dados e serviços descartáveis, nunca produção.

## Contrato consolidado: `training-three-model-v3.md`

### Split compartilhado dos três modelos — protocolo de pesquisa v3

Decisão do solicitante em 2026-11-24 para o plano WOP `163db985-8a45-43a4-a82d-27c26427e965`. Este documento substitui **somente a regra de cobertura e distribuição do novo split** de `training-three-model.md`. A taxonomia, a exclusão da base `14-13412`, a política de `desconhecido`, o isolamento, o treino sem pesos históricos e o teste lacrado continuam conforme o protocolo v2 e `aggregation-three-model-v2.md`. Os manifestos e checkpoints `three_model_v1` não são reescritos.

#### Unidade e inventário

- `numeric_base` (ano–número sem sufixo) é a unidade indivisível do split e do equilíbrio binário, não uma identidade clínica confirmada. `year_slide_key` completo é a unidade principal de agregação de resultados. Uma mesma base pode conter IDs completos de mais de um subtipo; ela recebe uma única partição e pode satisfazer requisitos de mais de um subtipo, mas conta apenas uma vez no total de bases.
- Contar bases elegíveis distintas **por subtipo original** A/F/PT/TA/DC/LC/MC/PC depois de excluir conflito de rótulo e duplicação de pixel não adjudicados. Usar metadados e hashes para este inventário; nunca escolher split por pixels, predições ou métricas do teste.
- A fonte local inicial é `legacy-research://dataset/binary_unique_manifest_v2.csv`. Os 123 representantes de `14-13412` permanecem excluídos. Qualquer fonte nova requer origem, autorização, licença, rótulos adjudicados e verificação de independência antes da elegibilidade.

#### Regra obrigatória de distribuição por subtipo

| Bases elegíveis distintas do subtipo | Treino | Validação | Teste |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 |
| 2 | 1 | 1 | 0 |
| 3 | 1 | 1 | 1 |
| 4 | 2 | 1 | 1 |
| Mais de 4 | distribuição tão próxima quanto viável de 70%/15%/15% das bases selecionadas, com pelo menos 2/1/1 |

Para subtipos com até quatro bases, usar todas as bases elegíveis e cumprir a contagem **exata** da tabela. Para subtipos acima de quatro, bases excedentes podem ficar fora do split se necessárias ao equilíbrio; preservar no inventário o motivo de cada exclusão. A proporção 70%/15%/15% é alvo, não motivo para violar as alocações exatas, o isolamento ou o equilíbrio. Compensar desvios causados pelos subtipos escassos alocando bases dos subtipos abundantes nas partições com déficit, quando viável. Nenhuma classe é fabricada em uma partição sem suporte.

#### Restrições globais e escolha do split

- Atribuir cada base elegível a `train`, `val`, `test` ou `unused`; todos os IDs e hashes de pixel da base acompanham a atribuição. Não cruzar base, ID completo ou hash de pixel entre partições. O mesmo split mestre rege binário, ramo maligno e ramo benigno.
- Em cada partição usada, a diferença entre o número de bases benignas e malignas é no máximo uma. Publicar o desvio obtido, além das contagens de IDs e imagens; estas não substituem contagem de bases.
- Manter no teste as bases historicamente sem exposição em treino/validação anteriores `14-13413`, `14-16448` e `14-3909`, desde que continuem elegíveis. Reservá-las por metadados não abre os pixels nem os resultados do teste.
- Resolver restrições simultâneas de bases multissubtipo antes de congelar. Entre soluções válidas, procurar o maior número de bases selecionadas, depois o menor desvio da proporção global 70%/15%/15% e, por fim, o menor desvio dessa proporção nos subtipos acima de quatro. O equilíbrio binário de até uma base é obrigatório, mas não priorizar uma diferença zero se isso prejudicar a distribuição de treino/validação/teste. Uma alocação explícita construída apenas por metadados pode ser congelada sem alegar otimização global; registrar mapa, hash, critérios e desvios. Se houver sorteio, fixar seed e desempate determinístico por ID de base. Registrar a regra e os valores alcançados antes de qualquer treino.
- Se não houver solução, publicar conflitos e contagens, e manter a onda W001 bloqueada. Não relaxar silenciosamente requisitos nem escolher o split pelo desempenho de modelo.

#### Artefatos e gate

`legacy-research://dataset/manifests_three_model_v2/` deve conter split mestre com todas as bases elegíveis e seu estado, inventário das bases `unused`, três manifestos de tarefa apenas com imagens selecionadas, auditoria independente, proveniência e `freeze.json` com SHA-256. O loader de treino usa a contagem selecionada registrada no freeze, não um total fixo herdado de v1. O freeze precede qualquer treino v2. Checkpoints e comparações ficam em `legacy-research://weights/three_model_v2/`.

A auditoria W001 recalcula a distribuição por subtipo/base, o equilíbrio binário, a identidade do split entre tarefas e a ausência de cruzamento de base, ID e pixel. Quando um subtipo não tiver suporte em uma partição por esta regra, sua métrica nessa partição é **indefinida**, com denominador zero explícito. A avaliação exploratória e a seleção usam apenas `train`/`val`; o teste continua lacrado até revisão estatística e novo protocolo. Este desenho não sustenta alegação clínica nem desempenho confirmatório.

## Contrato consolidado: `training-three-model-v4.md`

### Split compartilhado dos três modelos — protocolo de pesquisa v4

Correção solicitada em 2026-11-24 para o plano WOP `163db985-8a45-43a4-a82d-27c26427e965`. Este documento substitui a **política de distribuição e exclusão de bases** de `training-three-model-v3.md`, que permanece como registro da execução anterior. Mantêm-se a taxonomia, a exclusão da base conflitante `14-13412`, a política restrita de `desconhecido`, o isolamento conservador, a proibição de reutilizar pesos históricos no novo split e o teste lacrado de `training-three-model.md` e `aggregation-three-model-v2.md`. Os manifestos e pesos v1/v2 não são reescritos.

#### Inventário e unidade

- A fonte é `legacy-research://dataset/binary_unique_manifest_v2.csv`, com **69 `numeric_base` elegíveis, 80 IDs completos e 7.661 imagens** após excluir os 123 representantes da base conflitante `14-13412`. Todas as 69 bases elegíveis e todas as 7.661 imagens devem participar exatamente uma vez do novo split; nenhuma base elegível recebe estado `unused` para balancear classes.
- `numeric_base` é a unidade indivisível do split e da reamostragem de incerteza, sem identidade clínica independente confirmada. `year_slide_key` completo é a unidade principal de agregação de métricas. Uma base com mais de um subtipo permanece inteira em uma partição e contribui para a contagem de cada subtipo que contém, mas uma vez para a contagem global.
- Não usar pixels, predições nem métricas de `val` ou `test` para escolher grupos. Fonte adicional exigiria origem, autorização, rótulos e independência auditáveis; não é necessária para este split.

#### Regra de alocação e equilíbrio

| Bases elegíveis distintas do subtipo | Treino | Validação | Teste |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 |
| 2 | 1 | 1 | 0 |
| 3 | 1 | 1 | 1 |
| 4 | 2 | 1 | 1 |
| Mais de 4 | Pelo menos 2 | Pelo menos 1 | Pelo menos 1 |

As faixas até quatro são exatas e usam todas as bases do subtipo. Para mais de quatro, **usar todas as bases** e buscar 70%/15%/15% por subtipo e no total, compensando as alocações obrigatórias dos raros. Esse alvo é flexível, sujeito a números inteiros, bases multissubtipo, isolamento e reservas históricas; publicar as proporções efetivas e os desvios. **Não há exigência de diferença máxima de uma base benigna/maligna por partição.** O forte desequilíbrio natural da coorte (16 bases benignas, 53 malignas) é registrado nos manifestos e métricas. Somente o amostrador de `train` pode equilibrar exposição por rótulo/base; validação e teste preservam sua distribuição real, sem duplicar observações nem ajustar limiar a partir do teste.

#### Atribuição pré-registrada por metadados

O resultado consolidado dessa atribuição está em `selection_v3.json`, que preserva a referência ao SHA-256 do predecessor v2 `b1471838a4c28c03aaa87d31b91f6f74a90eb4088ae18315f9c5548aa65db096`. Das 34 bases então marcadas `unused`:

1. Acrescentar a `test` as duas bases DC que já eram `test` no manifesto v1: `14-14015` e `14-15792`.
2. Acrescentar a `val` as três primeiras bases DC, em ordem lexicográfica de `numeric_base`, dentre as `unused` que já eram `val` no v1: `14-16188`, `14-16716` e `14-20629`.
3. Acrescentar a `train` as **29 bases restantes**. Não escolher nenhuma atribuição por resultado de modelo.

Esta regra de metadados prevê **48 bases/5.368 imagens em treino**, **10 bases/963 imagens em validação** e **11 bases/1.330 imagens em teste**; total **69 bases/7.661 imagens**, frações globais por base 69,6%/14,5%/15,9%. Por base binária, treino contém 9 benignas e 39 malignas, validação 3 e 7, teste 4 e 7. Por subtipo: A 1/1/0, F 4/1/2, PT 1/1/1, TA 3/1/2, DC 29/4/4, LC 1/1/1, MC 5/1/1, PC 4/1/1. Uma base multissubtipo explica por que a soma das linhas não é 69. A W001 deve recalcular e auditar cada número antes de congelar; divergência bloqueia o gate, sem corrigir o split com métricas de modelo.

As reservas históricas `14-13413`, `14-16448` e `14-3909` permanecem em `test`. A atribuição das duas bases adicionais de teste preserva seu status v1. Isso usa apenas rótulos históricos do split como metadados; não abre pixels ou resultados de teste.

Parte da validação v3 já teve métricas de pesquisa publicadas em v1/v2. Mesmo com este mapa fixado antes do novo treino, a avaliação posterior será exploratória; ela não é um holdout cego nem prova generalização clínica.

#### Integridade e entrega

Gerar uma versão nova em `legacy-research://dataset/manifests_three_model_v3/` com split mestre, três manifestos de tarefa, auditoria independente, proveniência e `freeze.json` com SHA-256. O mesmo mapa rege binário e ambos os ramos. Conferir rótulos, paths, contagens e hashes já presentes no manifesto de origem, com zero cruzamento de base, ID completo ou hash de pixel entre partições; não ler pixels, previsões ou métricas de `test` para escolher o split, treinar, calibrar ou avaliar. O freeze e este protocolo antecedem qualquer novo treino.

Checkpoints e comparativos novos ficam em `legacy-research://weights/three_model_v3/`. Os v1/v2 permanecem históricos; não comparar percentuais de splits diferentes como efeito causal. W002–W004 devem ser reexecutadas em ordem com o novo freeze e candidatos treinados do zero. A seleção usa apenas `train`/`val`; `test` continua lacrado até revisão estatística e protocolo específico. Suporte ausente por desenho, como A em `test`, tem métrica indefinida e denominador zero explícito. Este programa não autoriza implantação nem alegação clínica.

## Contrato consolidado: `training-three-model.md`

### Treinamento BreaKHis com três modelos — protocolo de pesquisa v2

Estado: protocolo anterior ao novo código e aos novos treinos, 2026-11-24. Substitui, para esta iniciativa, a taxonomia e a regra de split de `training.md` v1. A entrega original da API permaneceu fora do escopo; a ponte demonstrativa posterior é definida em composite-inference.md. Resultado e pacote mínimo verificável: `docs/modelos-em-producao.md`.

Adendo posterior ao treino para avaliar por identificador derivado: `aggregation-three-model-v2.md`. Ele não altera pesos nem o split congelado.

#### Taxonomia e saída

- Modelo binário: `benigno`, `maligno`.
- Ramo maligno: `DC`, `MC`, `PC`, `desconhecido`. Todas as imagens benignas A/F/PT/TA e as malignas LC recebem `desconhecido`.
- Ramo benigno: `F`, `TA`, `desconhecido`. Todas as imagens malignas DC/LC/MC/PC e as benignas A/PT recebem `desconhecido`.
- A base `14-13412` não participa desta versão porque há conflito DC/LC para pixels idênticos. Não rotular esses casos como `desconhecido` sem adjudicação.
- A categoria binária final vem só do binário. Se o ramo escolhido prever `desconhecido`, a saída mantém a categoria binária, informa `subtipo desconhecido` e marca revisão. A política de saída quando o binário estiver incerto fica pendente para eventual integração no produto; a avaliação offline registra os scores e o erro de rota sem inventar limiar clínico.
- `desconhecido` significa as classes BreaKHis indicadas acima. Não representa tecido normal, qualidade inadequada, outra neoplasia ou distribuição externa; não é detecção geral de novidade.

#### Dados, split e isolamento

- Fonte: representantes únicos em `legacy-research://dataset/binary_unique_manifest_v2.csv`, referenciando as imagens físicas de `original_dataset/`. Preservar as três árvores existentes; novos datasets são manifestos lógicos, sem cópias de PNG.
- Excluir os 123 representantes da base conflitante: esperado 7.661 imagens em cada manifesto novo. Gerar um split mestre único por base ano–número, aplicado identicamente ao binário e aos dois ramos. IDs completos, bases e hashes de pixel exatos não atravessam partições. Testar caminhos, SHA-256, classes e contagens antes de congelar.
- O grupo ano–número é proxy de lâmina, não paciente comprovado. Há bases com IDs de subtipos diferentes; métricas dos ramos agregam imagens por ID completo homogêneo e intervalos reamostram bases. O binário pode agregar por base.
- Os modelos anteriores não fornecem pesos de inicialização: quase todos os grupos já participaram dos experimentos antigos. O novo teste é lacrado para esta versão, mas não é inédito em relação à pesquisa anterior. Dados externos independentes são necessários para avaliação confirmatória.
- Reservar no teste novo as três bases sem exposição em treino/validação anteriores (`14-13413`, `14-16448`, `14-3909`), junto de bases das demais classes necessárias. Isso preserva um subconjunto DC/MC historicamente inédito, sem chamar o teste completo de inédito.
- Nenhum gradiente, sampler, transformação ajustada, escolha de época, calibração ou limiar usa teste. `train` e `val` são as únicas partições acessíveis antes do gate de teste.

#### Treino e seleção registrados antes da execução

- Teto por execução: **1.000 épocas**. Parada antecipada: a métrica principal de validação precisa superar a melhor anterior em pelo menos **0,005**; após **12 épocas consecutivas sem essa melhora**, parar. Empate preserva o checkpoint mais antigo. Registrar melhor época, última época, motivo da parada, seed, hashes e histórico. Retomada deve preservar contagem de paciência e estado do otimizador.
- Critério principal do binário: AUROC por base na validação, desde que ambas as classes estejam presentes. Critério principal de cada ramo: macro-F1 por ID completo na validação, incluindo `desconhecido`. Métricas secundárias: matriz de confusão, recall por subtipo, precisão/recall de `desconhecido`, taxa de casos `desconhecido` falsamente classificados como subtipo conhecido, balanced accuracy e ampliação. O fluxo encadeado é medido com a rota **prevista** pelo binário, além de análise diagnóstica com rota verdadeira.
- Transformações: RGB 224×224, normalização fixa ImageNet, aumento conservador somente em `train`. Balanceamento por classe e base calculado somente em `train`; não combinar sampler balanceado e loss ponderada sem experimento pré-registrado. AMP na GPU se suportado. Candidatos começam do zero, salvo peso externo com origem, hash e licença documentados; checkpoints antigos não são transferidos.
- Salvar `best.pth`, estado retomável, config, manifesto de execução e checksums em `legacy-research://weights/three_model_v1/<tarefa>/`, pasta irmã de `dataset`. Pesos experimentais não entram no registro de produção.
- Modelos são escolhidos só por validação. Um controle único de cinco classes, retreinado no mesmo split, compara a hipótese de encadeamento; pesos W004 antigos não são comparação justa. Nenhum resultado é descrito como desempenho clínico.

#### Gates

1. Auditoria dos três manifestos e split compartilhado aceita antes do treino.
2. Testes do loader, métricas por ID, isolamento de teste, parada antecipada e retomada passam antes de GPU real.
3. Histórico e checkpoints dos três modelos completos, com métrica e limitações. Ausência de acerto em classes de interesse ou incapacidade de rejeitar excluídos impede recomendação técnica.
4. Teste aberto apenas após escolha congelada e revisão estatística. O solicitante informou que ainda não há revisor; manter lacrado. Sem dados externos e responsáveis clínicos, não liberar uso clínico.

## Contrato consolidado: `training.md`

### Programa experimental BreaKHis — protocolo v1

> Histórico da iniciativa de dois modelos. Para o novo fluxo binário + dois ramos de subtipo, seguir training-three-model.md, protocolo v2 de 2026-11-24.

Estado: protocolo técnico prévio, 2026-11-23. Plano: WOP `6f6c0ace-6923-47d9-ada4-4d36df7961fb`, W001/I001. Este documento autoriza somente pesquisa local e estabelece decisões anteriores à abertura do teste. Mudança material de taxonomia, split, métrica principal ou pré-processamento cria nova versão do protocolo e reinicia as avaliações afetadas.

#### Uso pretendido e saídas

Os dois alvos recebem **uma imagem H&E BreaKHis** e produzem (1) grupo benigno/maligno e (2) um subtipo entre F, TA, DC, MC e PC. A tarefa binária usa imagens das oito classes originais A, F, PT, TA, DC, LC, MC e PC; a tarefa de subtipos exclui A, PT, LC e todo o identificador conflitante `14-13412`. Os splits das tarefas são independentes. O segundo modelo é um classificador visual de cinco classes, não uma análise multimodal de paciente.

O experimento não se destina a diagnóstico, triagem ou decisão de tratamento. Não há população clínica, cenário de uso, benefício ou limiar de risco aprovados por patologista. A inferência de produção atual, seus scores, PDF, LLM e Grad-CAM não recebem alegação clínica nova. Uma saída de cinco classes para A, PT, LC, tecido normal, outra entidade ou imagem inadequada não tem significado validado; rejeição ou encaminhamento para revisão exige estudo próprio.

#### Dados, identidade e isolamento

- Fonte original BreaKHis, com proveniência e freeze preservados na release mínima e resultados em `docs/modelos-em-producao.md`. O runtime não contém o dataset; qualquer novo treino deve recuperar a fonte autorizada e verificar hashes antes de executar.
- A unidade de separação disponível é a **base ano–número sem sufixo**. IDs completos, variantes com sufixo e hashes de pixels exatos da mesma base permanecem na mesma partição **dentro de cada tarefa**. A base é proxy conservador de lâmina, não identidade pessoal comprovada. Não declarar teste independente por paciente real sem mapeamento confiável da fonte. Auditar quase duplicatas e colisões, registrando limites da detecção.
- Metadados de caminho, nome, base, partição, classe de auditoria e ampliação são usados para auditoria e estratificação. Nunca entram como features de inferência. A ampliação só pode se tornar feature se for contratualmente disponível no uso pretendido, o que não está aprovado nesta versão.
- Nenhum peso, estatística de normalização ajustada, augmentação, sampler, gradiente ou seleção usa teste. Pesos externos só entram com origem e licença registradas. Dados e checkpoints de pesquisa não são publicados nem enviados à LLM.

#### Protocolo congelado de treino e seleção

1. W002 verifica hashes, contagens, grupos, rótulos e manifestos, congela as três partições de cada tarefa e registra a reserva fora de escopo. Uma correção posterior cria nova versão de dados e invalida resultados dependentes. O teste permanece sem leitura de pixels para modelagem antes de W005.
2. W003 implementa pipeline configurável e determinístico, com transformações apenas no treino. RGB 224×224 com média/desvio ImageNet é o contrato técnico atual de inferência; qualquer alternativa experimental tem versão própria e precisa de paridade verificada antes de integração. Registrar seed, ambiente, código, configuração, dados, arquitetura, pesos de origem, tempo e memória.
3. W004 compara candidatos no **mesmo split da respectiva tarefa**. Referências binárias: ResNet50 e DenseNet121; alternativas compatíveis com runtime: ResNeXt50-32x4d e ConvNeXt-Small. Referências multiclasse: ConvNeXt-Small e CONCH com encoder inicialmente congelado, caso pesos/licença sejam acessíveis. Ausência de candidato externo fica registrada, sem substituição silenciosa. Escolher configuração, epoch e eventual calibração/limiar exclusivamente por treino/validação agrupados. Congelar escolha, hashes e regra de decisão antes de W005.
4. A comparação técnica usa como critério principal **macro-F1 agregado por base ano–número na validação** para cinco subtipos e **AUROC agregado por base na validação** para binário, se ambas as classes existirem; caso contrário, registrar métrica indefinida e não escolher por ela. Agregar scores das imagens de cada base por média aritmética e usar o rótulo único da base. Bases com rótulos contraditórios são excluídas da métrica e investigadas antes da seleção. Empate no critério principal se resolve por menor complexidade operacional documentada antes de abrir o teste; não desempatar com teste. Métricas secundárias não justificam trocar vencedor após a abertura.
5. Calibração probabilística ou limiar de abstenção, se tentados, usam apenas validação, com método, dados e parâmetro congelados. Não chamar score não calibrado de probabilidade clínica. Sem amostras independentes suficientes ou sem definição médica de custo de erro, não fixar limiar clínico; registrar “não validado”.

#### Avaliação lacrada

W005 abre cada teste uma vez após a seleção congelada. Relatar, com denominadores, matriz de confusão e estimativas por imagem e por base: AUROC, AUPRC, sensibilidade para maligno, especificidade, macro-F1 e balanced accuracy no binário; macro-F1, balanced accuracy, recall por subtipo e matriz de confusão no multiclasse. Estratificar por ampliação e grupo/classe. Reportar calibração quando aplicável. Intervalos de confiança reamostram **bases**, não imagens correlacionadas; registrar método, seed e número de reamostragens e sinalizar estimativas instáveis ou indefinidas quando uma classe tem uma base. Não transformar muitos PNGs de uma base em observações independentes.

As divisões binária e multiclasse não compartilham partição: 36 dos 69 IDs retidos mudam de lado. Por isso, seus testes isolados não constituem teste inédito do **fluxo combinado**. Uma avaliação conjunta só pode usar dados externos ou um conjunto reservado cuja base, ID e pixels nunca tenham integrado treino, validação ou calibração de **nenhum** dos dois modelos. Não criar um split mestre retroativo nem descrever o teste cruzado atual como independente.

#### Aceite técnico e gate clínico

Um checkpoint candidato exporta arquitetura, formato seguro de pesos, ordem de IDs de classe, classe positiva binária, dimensões, pré-processamento, ampliação suportada, calibração/limiares, hashes, origem/licenças e limitações. O runtime de teste recusa incompatibilidade. Paridade treino–inferência, carga estrita, rollback e monitoramento são exigidos antes de qualquer registro técnico. Esse registro não é implantação clínica.

Para uso clínico seriam necessários uso pretendido e padrão de referência definidos por patologista, conjunto externo representativo e independente, avaliação de médico com IA, análise estatística, licença compatível e parecer regulatório/privacidade. Sem cada evidência, a decisão é **bloqueio de alegação e exposição clínica**. Seguir como referências a [orientação GMLP 2025 do IMDRF](https://www.imdrf.org/documents/good-machine-learning-practice-medical-device-development-guiding-principles) e a [avaliação clínica de SaMD](https://www.imdrf.org/sites/default/files/docs/imdrf/final/technical/imdrf-tech-170921-samd-n41-clinical-evaluation_1.pdf); nenhuma delas é aprovação de produto.

#### Registro de decisões e pendências

| Ponto | Estado em 2026-11-23 | Responsável pela resolução | Consequência |
| --- | --- | --- | --- |
| IDs ligados a pessoas reais | Não há mapeamento verificável no README local; a página da UFPR chama o campo de identificação de paciente, mas o README o define como `SLIDE_ID` com `SECTION`. | Fonte UFPR e engenharia de dados | Pesquisa por base pode seguir; independência por pessoa não é comprovada. |
| Uso pretendido clínico, referência e limiares de risco | Patologista responsável não identificado nem revisão recebida. | Solicitante e patologista designado | Sem limiar clínico, alegação ou estudo com leitores aprovado. |
| Unidade de análise, IC e desenho externo | Protocolo técnico acima definido; estatístico clínico não identificado nem revisão recebida. | Solicitante e estatístico designado | Resultados locais permanecem exploratórios. |
| Dados externos, autorização e estudo com leitores | Não fornecidos. | Solicitante, patologista e instituição detentora | W006 não pode aprovar uso clínico sem evidência. |
| Licença | A [página da UFPR](https://web.inf.ufpr.br/vri/databases/breast-cancer-histopathological-database-BreakHis/) permite pesquisa não comercial com citação; o relatório local observa também CC BY 4.0 na página. Compatibilidade com uso comercial/distribuição não está resolvida. | Responsável regulatório/licenças; confirmação da UFPR | Sem uso comercial ou redistribuição até parecer/confirmação. |
| Rejeição de classes excluídas e baixa qualidade | Quantidade e representatividade para calibração ainda não verificadas. | Engenharia de ML e patologista | Sem taxa de rejeição validada nem classificação forçada descrita como segura. |

Esta revisão é técnica e documental, sem aprovação clínica nominal. Evidência da W001: este protocolo, as mudanças em `docs/product-and-runtime-contracts.md`/`ai-usage.md` e a exceção em `docs/architecture-and-contracts.md`; nenhuma imagem, runtime ou dataset foi alterado nesta onda.

## Extensão de produto e runtime — pré-laudo assistivo v3 e expurgo da demo

Decisão de 2026-12-02, anterior ao código do plano WOP
`0d4ff8ec-538b-470f-81e9-40fdd0d44b40`. Esta extensão é aditiva: `v1` e
`v2` continuam válidos para registros e jobs históricos. Ela não autoriza uso
clínico, diagnóstico autônomo, implantação externa nem exclusão no banco atual.

### Taxonomia exibida

O ID técnico permanece estável e o rótulo visível vem do manifest imutável do
bundle. Um bundle sucessor pode alterar somente metadados de rótulo e hashes
derivados; os três arquivos de pesos devem permanecer byte a byte idênticos ao
predecessor.

| ID | Rótulo visível | Grupo |
|---|---|---|
| `F` | Fibroadenoma | benigno |
| `TA` | Adenoma tubular | benigno |
| `DC` | Carcinoma ductal | maligno |
| `MC` | Carcinoma mucinoso | maligno |
| `PC` | Carcinoma papilar | maligno |
| `desconhecido` | Subtipo não coberto pelo ramo executado | benigno ou maligno, conforme o ramo |

`desconhecido` não significa tecido normal, ausência de doença ou imagem
negativa. Portal e PDF mostram `{rótulo} ({ID})`; a API técnica preserva o ID.

### Texto v3 em dois parágrafos

O campo persistido `report` contém exatamente dois parágrafos separados por
`\n\n`, sem lista técnica no corpo principal:

1. síntese assistiva, escrita pelo provider ou pelo fallback determinístico;
2. nota técnica autoritativa, sempre composta pelo backend.

O primeiro parágrafo usa como base canônica:

> A classificação automatizada favorece {rótulo} ({ID}), no grupo {rota}, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável.

Ele pode acrescentar orientação espacial somente no vocabulário fechado desta
extensão. Não pode afirmar diagnóstico, inspeção da imagem pela LLM, achado
histomorfológico, tumor, lesão, localização anatômica, conduta ou probabilidade
clínica.

O segundo parágrafo começa literalmente por `Nota de revisão — remover antes de
finalizar:` e contém pedido de conferência humana, rota e
`score técnico de confiança {valor em escala 0–1}; não corresponde a
probabilidade clínica calibrada`. Classe, rota e número são lidos das fontes
autoritativas pelo backend; o provider textual não os redige.

Exemplos normativos, todos com score ilustrativo `0,82`:

| Caso | Primeiro parágrafo |
|---|---|
| `F` | A classificação automatizada favorece Fibroadenoma (F), no grupo benigno, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |
| `TA` | A classificação automatizada favorece Adenoma tubular (TA), no grupo benigno, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |
| `DC` | A classificação automatizada favorece Carcinoma ductal (DC), no grupo maligno, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |
| `MC` | A classificação automatizada favorece Carcinoma mucinoso (MC), no grupo maligno, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |
| `PC` | A classificação automatizada favorece Carcinoma papilar (PC), no grupo maligno, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |
| `desconhecido` | A classificação automatizada favorece Subtipo não coberto pelo ramo executado (desconhecido), no grupo selecionado pela rota binária, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável. |

Para todos os casos, o segundo parágrafo canônico é:

> Nota de revisão — remover antes de finalizar: confira a classificação e os mapas antes de assinar. Rota automatizada: {rota}. Score técnico de confiança 0,82 em escala 0–1; não corresponde a probabilidade clínica calibrada. Este pré-laudo é assistivo e não substitui a avaliação histopatológica.

### Fronteira textual v3

`llm_version=v3` e `prompt_version=v3` usam a projeção exata abaixo. Campos
ausentes não são inventados; mapas indisponíveis são `null`. A ordem de
`classes` é a ordem congelada do ramo executado.

```json
{
  "classification": {
    "id": "PC",
    "label": "Carcinoma papilar",
    "binary": "maligno",
    "confidence": 0.82
  },
  "classes": [
    {"id": "DC", "label": "Carcinoma ductal", "binary": "maligno"},
    {"id": "MC", "label": "Carcinoma mucinoso", "binary": "maligno"},
    {"id": "PC", "label": "Carcinoma papilar", "binary": "maligno"},
    {"id": "desconhecido", "label": "Subtipo não coberto pelo ramo maligno", "binary": "maligno"}
  ],
  "branch_scores": {"DC": 0.05, "MC": 0.08, "PC": 0.82, "desconhecido": 0.05},
  "route": "maligno",
  "binary_scores": {"benigno": 0.07, "maligno": 0.93},
  "llm_version": "v3",
  "prompt_version": "v3",
  "heatmaps": {
    "binary": {
      "dominant_region": "upper_right",
      "dominant_region_share": 0.31,
      "high_activation_fraction": 0.18
    },
    "branch": {
      "dominant_region": "center",
      "dominant_region_share": 0.28,
      "high_activation_fraction": 0.14
    }
  }
}
```

É proibido acrescentar matriz, quadrantes completos, coordenadas, imagem,
Base64, pixels, paths, IDs de laudo/imagem/owner/sessão, hashes, bundle,
dimensão da grade, contexto de paciente, prompt integral, metadata arbitrária
ou proveniência técnica. O provider devolve somente JSON estrito:

```json
{"clinical_summary":"A classificação automatizada favorece ..."}
```

Campos extras, JSON inválido, classe/rota/região divergente, números não
autorizados, texto vazio, diagnóstico, achado inventado ou anatomia causam
fallback determinístico. O backend compõe o segundo parágrafo depois da
validação. Logs não registram prompt, payload, resposta integral ou segredo.

### Features espaciais v3

Cada Grad-CAM — rota binária e classe do ramo — é tratado separadamente. A
extração ocorre sobre a grade nativa depois de ReLU e normalização
`min_max_per_image`, antes de resize, overlay ou colorização.

Para uma grade `H×W`, os cortes são `floor(H/3)`, `floor(2H/3)`,
`floor(W/3)` e `floor(2W/3)`. As nove células, em ordem de desempate
linha→coluna, são:

`upper_left`, `upper_center`, `upper_right`, `center_left`, `center`,
`center_right`, `lower_left`, `lower_center`, `lower_right`.

`dominant_region` é a célula de maior soma e `dominant_region_share` é essa
soma dividida pela soma de toda a matriz normalizada. Empate escolhe a primeira
célula na ordem acima. `high_activation_fraction` mantém o limiar técnico
`0.7`. Dimensão menor que 3, valor não finito, soma zero ou variação
insuficiente torna o mapa `unavailable`; nesse caso, os três agregados enviados
à LLM são nulos e nenhuma frase espacial é produzida.

Vetores sintéticos mínimos para o contrato, em que `1` marca a única célula
ativa e a participação esperada é `1.0`:

| Região esperada | Matriz 3×3 por linhas |
|---|---|
| `upper_left` | `1 0 0 / 0 0 0 / 0 0 0` |
| `upper_center` | `0 1 0 / 0 0 0 / 0 0 0` |
| `upper_right` | `0 0 1 / 0 0 0 / 0 0 0` |
| `center_left` | `0 0 0 / 1 0 0 / 0 0 0` |
| `center` | `0 0 0 / 0 1 0 / 0 0 0` |
| `center_right` | `0 0 0 / 0 0 1 / 0 0 0` |
| `lower_left` | `0 0 0 / 0 0 0 / 1 0 0` |
| `lower_center` | `0 0 0 / 0 0 0 / 0 1 0` |
| `lower_right` | `0 0 0 / 0 0 0 / 0 0 1` |

A única construção espacial autorizada é `maior relevância relativa na região
{superior esquerda|superior central|superior direita|central esquerda|central|central direita|inferior esquerda|inferior central|inferior direita}`. Ela identifica
`mapa binário` ou `mapa do subtipo` e termina informando que o indicador não
representa tumor, lesão ou localização anatômica. Centroide, pico, entropia,
dispersão, bounding box e componentes conectados ficam fora de `v3`.

### Provider OpenAI e configuração

O worker usa o pacote oficial `openai`, endpoint Chat Completions e um cliente
`OpenAI` por processo. HTTP manual é proibido para o provider `openai`. A
ausência de configuração mantém `template` como default seguro.

| Variável | Obrigatória com `TEXTUAL_REPORT_DRIVER=openai` | Default | Segredo | Snapshot/log |
|---|---:|---|---:|---|
| `TEXTUAL_REPORT_DRIVER` | sim | `template` | não | nome permitido |
| `TEXTUAL_REPORT_PROMPT_VERSION` | sim | `v3` para o perfil v3 | não | permitido |
| `TEXTUAL_REPORT_TIMEOUT_SECONDS` | sim | `30` | não | permitido |
| `OPENAI_API_KEY` | sim | nenhum | sim | nunca |
| `OPENAI_BASE_URL` | não | `https://api.openai.com/v1` | não | endpoint sanitizado permitido |
| `OPENAI_MODEL` | sim | nenhum | não | permitido |
| `OPENAI_ORG_ID` | não | vazio | potencialmente sensível | presença, nunca valor |
| `OPENAI_PROJECT_ID` | não | vazio | potencialmente sensível | presença, nunca valor |
| `OPENAI_MAX_RETRIES` | não | `2` | não | permitido |
| `OPENAI_MAX_COMPLETION_TOKENS` | não | `600` | não | permitido |
| `OPENAI_EXTRA_HEADERS_JSON` | não | `{}` | valores sensíveis | somente nomes aceitos |
| `OPENAI_USER_AGENT` | não | identificador público da aplicação | não | permitido após validação |
| `OPENAI_SESSION_HEADER_NAME` | não | vazio | não | somente nome aceito |

`OPENAI_EXTRA_HEADERS_JSON` deve ser objeto JSON estrito, com no máximo 16
pares; nome e valor são strings não vazias com limites de 128 e 1024
caracteres. Nomes são tokens HTTP ASCII. A via genérica não pode substituir,
independentemente de caixa, `Authorization`, `Content-Type`, `Host`,
`Content-Length`, `User-Agent`, o header dedicado de sessão, headers de
correlação internos nem nomes iniciados por `x-histopathology-`.

`OPENAI_USER_AGENT` usa configuração dedicada. Quando
`OPENAI_SESSION_HEADER_NAME` estiver definido, a aplicação gera para cada
geração um valor aleatório opaco de pelo menos 128 bits, reutilizado somente
nos retries internos da mesma chamada. Ele nunca deriva de laudo, imagem,
owner, sessão web, paciente ou correlação e nunca é persistido/logado.

O snapshot textual registra provider, modelo, endpoint sanitizado, timeout,
retries, limite de saída, nomes de headers e digest da configuração; nunca
chave, valores de headers, org/project completos ou ID de sessão. Um endpoint
OpenAI-compatible só pode receber dados reais depois de revisão separada de
termos, finalidade, privacidade, retenção e região. Compatibilidade técnica com
OpenCode Go não o aprova para texto médico.

### Vínculo de sessão e exceção estreita de retenção

Novos laudos originados por upload autenticado por cookie recebem
`web_session_id` anulável e referenciam `web_sessions.id`. Laudos criados por
Bearer continuam com `web_session_id = null`. Aplicar ou reverter a migration
somente cria/remove estrutura; nunca apaga laudos.

Uma autenticação bem-sucedida da conta `is_demo=true` publica, sem aguardar a
limpeza, uma mensagem exatamente igual a:

```json
{"session_id":"<uuid-da-nova-sessão>"}
```

Falha de publicação não invalida o login, mas gera evento seguro e um login
posterior tenta novamente. A fila `maintenance` e seu worker são separados da
fila de inferência e não carregam PyTorch. O worker resolve owner e escopo no
PostgreSQL a partir da sessão recebida; nenhum owner ou critério destrutivo vem
da mensagem.

O conjunto elegível exige, cumulativamente: sessão recebida ainda pertencente
a usuário demo; relatório `uploaded_image`; sessão associada anterior,
revogada/expirada e diferente da sessão recebida; ausência de lease ativa; e
revalidação sob lock de que a sessão recebida continua sendo a sessão vigente.
Relatórios remotos, Bearer, usuário não demo, sessão corrente e qualquer caso
ambíguo são retidos. Registro legado sem `web_session_id` só é elegível quando
owner demo, `image_source='uploaded_image'`, `created_at` anterior à nova
sessão e nenhuma sessão concorrente/ativa torna a atribuição ambígua; dúvida
retém e incrementa métrica segura.

| Caso | Ação |
|---|---|
| Upload da sessão demo anterior, terminal, vínculo comprovado | apagar |
| Mesmo item entregue duas vezes ou linha já ausente | sucesso idempotente |
| Upload da sessão demo anterior com lease ativa | adiar/reagendar |
| Registro legado que satisfaz todos os predicados e não é ambíguo | apagar |
| Sessão atual ou sessão vencedora de logins concorrentes | reter |
| Laudo por Bearer ou imagem remota | reter |
| Usuário não demo | reter |
| Registro legado ambíguo | reter e sinalizar por contagem |

A transação bloqueia o conjunto elegível e remove primeiro
`inference_results`, depois `report_attempts` e por último
`histopathology_reports`. Imagem original, mapas e texto desaparecem com a
linha principal; PDF nunca foi persistido. Qualquer falha antes do commit faz
rollback integral. A auditoria posterior contém somente sessão opaca,
contagens, duração e código de resultado, nunca imagem, Base64 ou texto.

Esta é a única exceção à retenção indefinida atual e vale apenas para uploads
da conta demo. Não define retenção regulatória do produto. O navegador limpa
`sessionStorage`, preview e último `laudo_id` ao autenticar nova sessão ou ao
detectar expiração, para não retomar artefato destinado ao expurgo.

### Apresentação e critérios de qualificação

Portal e PDF apresentam os dois parágrafos como elementos distintos e escapam
todo texto. O segundo parágrafo, iniciado por “Nota de revisão”, aparece em
negrito e itálico para deixar inequívoco que deve ser removido antes da
finalização médica. Original, mapa binário e mapa do ramo formam uma linha de três
colunas com legenda e aspecto preservado; viewport estreito pode usar rolagem
horizontal do mesmo conjunto, sem reordenar ou distorcer. O PDF continua
gerado sob demanda.

Qualificação usa matrizes/imagens sintéticas, provider OpenAI-compatible fake,
PostgreSQL/Redis/Celery descartáveis e cobre `v1`/`v2`/`v3`, todas as classes e
regiões, headers, redaction, fallback, migration, rollback, lease, redelivery,
dois logins concorrentes, Bearer, portal e PDF renderizado. Chamada real é
opcional e somente com texto sintético. Rollout e exclusão em ambiente real
exigem backup/restore verificado, dry-run somente leitura e aprovação separada.
