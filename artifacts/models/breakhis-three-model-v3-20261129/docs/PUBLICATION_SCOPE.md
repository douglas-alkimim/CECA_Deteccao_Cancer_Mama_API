# Escopo da publicação de pesquisa

Em 2026-11-29, o solicitante autorizou consolidar na raiz do projeto os melhores checkpoints, os manifestos, os resultados e uma cópia das imagens usadas no treino para futura publicação no GitHub. Esta autorização amplia somente a localização dos artefatos de pesquisa descrita em .architecture/training.md; não altera a arquitetura da API/worker, não ativa modelos no produto e não abre o teste lacrado.

Os originais em local-research/ permanecem intactos. Este pacote contém cópias verificadas de três checkpoints finais (binário, ramo benigno e referência relativa do ramo maligno), os 5.368 PNGs de treino compartilhados pelos modelos, os manifestos com rótulos próprios de cada tarefa e os relatórios auditados. Não inclui imagens do teste nem checkpoints históricos ou de retomada.

A fonte UFPR identifica o BreaKHis como CC BY 4.0 e solicita citação do artigo de Spanhol et al. A publicação deve preservar crédito, link para a licença, origem e indicação de que este pacote é uma seleção das imagens originais sem alteração dos pixels. O uso comercial não é avaliado aqui, diante da redação adicional da página sobre pesquisa não comercial.

O pacote é documentação e pesquisa offline. O aceite da execução WOP não equivale à aprovação técnica dos modelos: nenhum candidato foi recomendado para adoção clínica. A validação usada para selecionar épocas é exploratória e o teste continua lacrado (test_accessed=false).
