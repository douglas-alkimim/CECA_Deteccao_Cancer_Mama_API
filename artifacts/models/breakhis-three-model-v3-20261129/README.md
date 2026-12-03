# Release mínima do bundle BreaKHis

Este diretório é a fonte autocontida e verificável do bundle ativo
`breakhis-three-model-v3-20261129`. Ele contém somente os três checkpoints
selecionados, suas configurações e manifestos efetivos, proveniência do split,
métricas estruturadas e os documentos necessários de licença, publicação e
limitações de Grad-CAM.

O uso é exclusivamente de pesquisa. O teste permaneceu lacrado
(`test_accessed=false`), não houve validação externa ou clínica e não existe
autorização para diagnóstico ou adoção assistencial. A licença CC BY 4.0
documentada refere-se ao dataset; a licença de redistribuição dos checkpoints
não foi declarada e precisa ser resolvida antes de publicar os pesos.

Verifique a release a partir da raiz do projeto:

```powershell
python scripts/verify_model_release.py
```

O `manifest.json` usa apenas caminhos relativos internos. `SHA256SUMS.txt`
protege todos os demais arquivos da release.
