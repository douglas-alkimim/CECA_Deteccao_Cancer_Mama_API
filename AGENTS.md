# Instruções para agentes de IA

Antes de **planejar, gerar ou alterar código** neste repositório, leia e siga os contratos consolidados abaixo. Eles são complementares: um define **o quê** construir; o outro define **como** construir.

## Leitura obrigatória

| Documento | Papel |
|---|---|
| [`docs/product-and-runtime-contracts.md`](docs/product-and-runtime-contracts.md) | Produto: escopo, endpoints, domínio, fluxos, persistência, async, IA e segurança |
| [`docs/architecture-and-contracts.md`](docs/architecture-and-contracts.md) | Engenharia: camadas, dependências, naming, testes e padrões de código |

## Ordem recomendada

1. Leia no contrato de produto as seções de projeto, fluxos e endpoints relacionadas à mudança.
2. Leia no contrato de arquitetura as seções de camadas e regras de dependência.
3. Confira nomenclatura, decisões para IA e testes no mesmo contrato de arquitetura.
4. Implemente com espelho em `test/`; exceções devem ser documentadas antes do código.

## Regras de ouro

- **Não inventar** regra de negócio ausente no contrato de produto.
- **Não violar** camadas ou dependências descritas no contrato de arquitetura.
- Dúvida de produto → pedir clarificação; dúvida técnica → seguir as decisões canônicas de arquitetura.
- Exceções arquiteturais ou de escopo devem ser documentadas antes do código.
