# Modelos atualmente ativos

## Escopo e estado

O backend usa o bundle de pesquisa `breakhis-three-model-v3-20261129`, versão
`breakhis-three-model-v3`. Ele encadeia um classificador binário e exatamente
um ramo, benigno ou maligno, conforme a rota prevista. A validação operacional
local confirmou carga dos três checkpoints, inferência sintética, dois mapas
Grad-CAM, geração de PDF e preservação de `v0` como compatibilidade e rollback.

“Ativo” descreve somente o estado técnico do ambiente local. Os modelos não
foram aprovados para uso clínico, não passaram por validação externa e não
devem ser interpretados como diagnóstico. O teste reservado continua lacrado
(`test_accessed=false`).

As fontes estruturadas preservadas estão em
`artifacts/models/breakhis-three-model-v3-20261129/`: `manifest.json`,
`metrics/comparison_val.json`, `provenance/freeze.json`, os três
`run_manifest.json` e `SHA256SUMS.txt`.

## Dados e split

A fonte é o BreaKHis da Universidade Federal do Paraná. O inventário elegível
tem 7.661 imagens, 80 IDs completos e 69 bases numéricas. A separação foi feita
por base, sem compartilhar base entre partições:

| Partição | Imagens | Bases | IDs completos | Benignas | Malignas |
| --- | ---: | ---: | ---: | ---: | ---: |
| Treino | 5.368 | 48 | 55 | 1.488 | 3.880 |
| Validação | 963 | 10 | 12 | 254 | 709 |
| Teste lacrado | 1.330 | 11 | 13 | 738 | 592 |

O freeze do split tem SHA-256
`9a1afb496b2edc8de997e2c06afaad1a197ab46266e6fa413a9311655adb5cad`.
As imagens foram redimensionadas para 224×224, convertidas para RGB e
normalizadas com média `[0.485, 0.456, 0.406]` e desvio
`[0.229, 0.224, 0.225]`.

## Treinamento e checkpoints

Todos os modelos usaram seed `20261124`, lote 16, learning rate `0,0003`,
weight decay `0,0001` e quatro workers. Os pesos partiram de inicialização
aleatória (`torchvision weights=None`).

| Papel | Arquitetura | Classes, na ordem | Melhor época | Limite/paciência | SHA-256 do checkpoint |
| --- | --- | --- | ---: | --- | --- |
| Binário | ResNeXt50 32x4d | benigno, maligno | 3 | 1.000/12 | `4aaf148626da9019ff8259c27f28add9f7cfa9336d3b7848606386509e4dcca9` |
| Ramo benigno | ResNeXt50 32x4d | F, TA, desconhecido | 1 | 20/5 | `2f235e78f77dc3fefc8aa20bfc3ffa07bfc5d3f8772443ead1c01478228d2edc` |
| Ramo maligno | DenseNet121 | DC, MC, PC, desconhecido | 1 | 20/5 | `c0b827dfcf0352c455c5f6a92ff40e265ecbadfd846fe88d6a201aef9c003724` |

`Desconhecido` é uma classe técnica de fora do conjunto conhecido daquele
ramo; não significa tecido normal nem ausência de doença.

## Resultados na validação

A unidade principal é o ID completo. As probabilidades das imagens de um ID
são promediadas; o binário usa limiar 0,5 e escolhe o ramo. Um erro de rota
permanece erro mesmo quando o ramo prevê `desconhecido`.

| Componente | Acertos/12 IDs | Acurácia | Macro-F1 por ID |
| --- | ---: | ---: | ---: |
| Binário selecionado | 10/12 | 0,833 | 0,778 |
| Ramo benigno isolado | 7/12 | 0,583 | 0,522 |
| Ramo maligno DenseNet isolado | 8/12 | 0,667 | 0,514 |
| Fluxo binário → ramo selecionado | 6/12 | 0,500 | 0,405 |

No fluxo completo por imagem, as 963 imagens produziram 128 erros de rota,
acurácia `0,3572170301142264` e Macro-F1
`0,2652329964864888`. O DenseNet acertou DC em 3/4 IDs, MC em 0/2, PC em 1/1
e `desconhecido` em 4/5. Nenhum candidato atingiu a meta exploratória de 90%
(11/12 IDs); o DenseNet é apenas a melhor referência relativa.

Os números acima reconciliam com `metrics/comparison_val.json` (SHA-256
`fc3511db0f0fe8c1b5e68bbb672be96868ecb66f4515f3d7f23a122f929dc409`)
e com os manifests efetivos incluídos na release mínima.

## Grad-CAM e limitações

Uma decisão composta produz dois mapas separados: um explica a rota binária e
outro a classe do ramo escolhido. O mapa mostra regiões que influenciaram o
score; não é segmentação, borda de tumor, medida de confiança clínica ou prova
de causalidade. Imagens do mesmo ID não têm registro espacial demonstrado e
seus mapas não devem ser promediados em pixels.

As maiores limitações são o conjunto pequeno de IDs, a escolha de época na
mesma validação, MC com apenas dois IDs e PC com um, ausência de teste aberto,
ausência de validação externa e desempenho global insuficiente. Uma futura
abertura do teste exige protocolo congelado e revisão estatística própria.

## Licenças e publicação

A fonte declara o BreaKHis como CC BY 4.0 e solicita a citação de Spanhol et
al., “A Dataset for Breast Cancer Histopathological Image Classification”,
IEEE Transactions on Biomedical Engineering, 2016. A página também descreve
acesso para pesquisa não comercial. A licença do dataset não licencia
automaticamente o código ou os checkpoints: a redistribuição dos pesos não
está liberada neste repositório e deve ser decidida pelo titular antes de
qualquer publicação.
