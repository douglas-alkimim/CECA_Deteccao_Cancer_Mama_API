# Mapas de calor com os modelos selecionados

**Conclusão:** os três classificadores treinados podem produzir Grad-CAM sem novo treinamento. O mapa indica regiões que influenciaram o score de uma classe em **uma imagem**; é uma localização aproximada, não uma máscara de tumor nem validação clínica. A [publicação original de Grad-CAM](https://openaccess.thecvf.com/content_ICCV_2017/papers/Selvaraju_Grad-CAM_Visual_Explanations_ICCV_2017_paper.pdf) e a [documentação de LayerGradCam do Captum](https://captum.ai/api/layer.html) descrevem o cálculo.

## Como gerar

1. Carregar cada checkpoint com arquitetura, ordem de classes e pré-processamento dos respectivos run manifests, em modo eval e com carga estrita.
2. Fazer uma passagem separada com gradientes habilitados. Para o binário de um logit z, o alvo maligno é z e o benigno é −z; para os ramos, usar o logit da classe escolhida antes de softmax. O contrato local está em .specs/ai-usage.md. Não usar no_grad nem inference_mode nessa passagem.
3. Capturar ativações espaciais e os gradientes do logit alvo. O driver atual usa backbone.layer4 no ResNeXt50; para o DenseNet121, uma camada candidata é features.norm5 ou a saída do último denseblock, sujeita a conferir dimensões e gradientes. Fazer média espacial dos gradientes por canal, soma ponderada, ReLU, normalização e ampliação para a imagem original.
4. Produzir **dois mapas separados** para uma decisão completa: um explica a rota do binário e o outro explica a classe do ramo efetivamente escolhido. Não somar os mapas como se fossem uma medida clínica única. Se a classe prevista for desconhecido, o mapa explica esse score, não a ausência de doença.

Para explicar a **decisão agregada do ID**, primeiro fixar a rota e a classe previstas após a média das probabilidades; depois calcular, separadamente em cada imagem, o mapa para esse alvo. O driver atual usa o vencedor por imagem, que pode ser diferente do vencedor do ID. Registrar imagem, ampliação, alvo e versão dos pesos junto ao mapa. Também é preciso conferir paridade entre o pré-processamento PIL da pesquisa e o OpenCV do driver antes da integração.

O produto já possui Grad-CAM para um modelo isolado em src/drivers/inference_driver/ImplePytorchInferenceDriver.py e campos de mapa no contrato. Porém os três checkpoints deste pacote **não estão conectados ao fluxo do produto**. O carregador atual não aceita diretamente a arquitetura DenseNet121 de pesquisa, e o driver não implementa o roteamento binário → ramo nem a agregação por ID completo. São necessárias adaptações de carregamento, roteamento, seleção do alvo, proveniência e testes; **não é necessário retreinar os classificadores**.

Mapas são gerados por imagem. Imagens do mesmo ID podem ter ampliações diferentes e não têm registro espacial compartilhado demonstrado; portanto não se deve promediar mapas de pixels para formar um mapa único do ID. Para delimitação pixel a pixel de tumor, seria necessária uma tarefa de segmentação com anotações apropriadas e validação própria.

## Critérios antes de usar no produto

Verificar carga estrita dos três pesos, compatibilidade de camadas e tamanhos, gradientes finitos, mapa não degenerado, overlay sobre a imagem correta, rota prevista, classe alvo, desempenho e custo. Testar casos benignos, malignos e desconhecidos e a indisponibilidade de mapa sem substituição sintética. Não interpretar calor como diagnóstico, borda de tumor ou confiança clínica.
