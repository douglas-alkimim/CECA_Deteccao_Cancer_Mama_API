# Origem, atribuição e licença dos dados

Fonte: [BreaKHis, Laboratório Visão Robótica e Imagem da Universidade Federal do Paraná](https://web.inf.ufpr.br/vri/databases/breast-cancer-histopathological-database-BreakHis/).

Citação solicitada pela UFPR: Spanhol, F.; Oliveira, L. S.; Petitjean, C.; Heutte, L. “A Dataset for Breast Cancer Histopathological Image Classification.” IEEE Transactions on Biomedical Engineering, 63(7), 1455–1462, 2016.

A página da UFPR declara o dataset sob [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). A licença permite copiar e redistribuir com crédito, link da licença e indicação de mudanças. A mesma página descreve acesso para pesquisa não comercial com citação. Este pacote é uma seleção para pesquisa não comercial; não avalia uso comercial.

Os PNGs em dataset/original_dataset/ foram copiados sem alteração de pixels, nomes ou estrutura relativa. **A seleção de 5.368 imagens e os manifestos de treino são novos**: derivam do split auditado e mudam os rótulos de saída para as três tarefas. O arquivo dataset/manifests/provenance.json registra a origem BreaKHis_v1_UFPR e o SHA-256 do arquivo fonte local d118014cf8a58f6d1fc4571e55efb523c932c85cfba2fb05627e455fc40bd640. O pacote não contém imagens de validação ou teste.

Os pesos de pesquisa e relatórios do projeto não herdam automaticamente a licença dos PNGs; não há aqui licença separada declarada para o código ou para os checkpoints. A publicação efetiva do repositório deve definir essa licença conforme a decisão do titular do projeto.
