# Arquitetura e contratos de engenharia

Fonte canônica para camadas, dependências, nomenclatura, design, testes, segurança, observabilidade, jobs, portal, inferência composta e fronteira de pesquisa.

## Fronteira de estado vigente

- PostgreSQL é a fonte durável de laudos, sessões, usuários, imagens, mapas, snapshots e auditoria; o volume `postgres_data` nunca integra limpeza de arquivos do repositório.
- Redis é fila/cache transitório no Compose atual e não tem volume nomeado. Recriação do serviço pode descartar mensagens e chaves; não há promessa de replay automático.
- `.runtime/` guarda somente bundles preparados, caches e evidências regeneráveis. API e worker executam `scripts/manage_model_bundle.py ensure` no startup e recompõem o bundle a partir de `artifacts/models/` quando a raiz está vazia.
- Nenhum dado de domínio pode depender do filesystem local da API ou do worker. Reinício/recriação de contêiner preserva o domínio no PostgreSQL e pode reconstruir o estado operacional local.

Gerado em 2026-12-01 por consolidação rastreável. Os hashes abaixo identificam as fontes anteriores à poda; divergência exige nova revisão de contrato.

## Proveniência

| Fonte consolidada | SHA-256 |
|---|---|
| `legacy-architecture://ai-decisions.md` | `db9483e8ad31b6729be655671b4ccd98eb9c5f5b380c3debd83a367a29e67b84` |
| `legacy-architecture://anti-patterns.md` | `2494704d1a45d52c70d06d638352f461d2efeb17dc17f9f01574815a24f0f21a` |
| `legacy-architecture://async-jobs.md` | `28b177db13e99348f6bd5a02ac55da3bd57a7bcdd9d7471a22682f1ad86ea3fc` |
| `legacy-architecture://class-design.md` | `792d70216a489af35329555bc6a2033b054efd24f2f8e742a15bd68aa353df6b` |
| `legacy-architecture://composite-inference.md` | `d6ecbf23f03f30ee7656fcb4ed1c7d153b76fc38ae4d28e30330b52408efb35d` |
| `legacy-architecture://controllers.md` | `d5177ce2340e3db318ae17cefbe3e96e2555e12d8617f560aab110bd7f8a3879` |
| `legacy-architecture://demo-portal.md` | `8ff351f4f4037b40bfeecab761497f59f7af2c44c5fd44aedac1202bb8137567` |
| `legacy-architecture://dependency-rules.md` | `2a02542c1cda2062e5d24e515e52ed64ca565d738ce70095434c1882cb48a95a` |
| `legacy-architecture://drivers.md` | `d93a0e89c8764b798a2a6b54de4fd4fb5bd4a1aae9ed453168b88ad6a0b61f00` |
| `legacy-architecture://dto.md` | `912aa71273c5e37c0c906844ca151a759d9ce227f0248cb01ab4e35b0a9412db` |
| `legacy-architecture://error-handling.md` | `3f53b64a95f466cf12a875984d9dc3df74bfe2897f892bc5e66df16d27c81942` |
| `legacy-architecture://filesystem.md` | `ec36f450c980fabd4a3dab99d0d7787d125e818ffcdee26353d2176432a49ae1` |
| `legacy-architecture://flow.md` | `3984d3c73a281bd3405a4d1ea4f85e07216422fa8d02f18beb70513665874604` |
| `legacy-architecture://layers.md` | `cb291e6bf67ffcdb31a4ef842e2970c9b4f76e62685189e5f0b25f452c36c033` |
| `legacy-architecture://models.md` | `af77d890c7bc8204d6802a925e1c5abfe784b1e480b73e1d28c3fac6de8c93de` |
| `legacy-architecture://naming.md` | `a12e2c97653313beafe7fc2a1bd732df68c286768e3e9b8b9b2271ecd3e1a4a5` |
| `legacy-architecture://observability.md` | `00376080894acb0dbc0208cb19a9905e7379c566db56e3c2c224c9af26c20ce9` |
| `legacy-architecture://performance.md` | `e26b227cabd6b49b3c39f660274610683c0c8ab7caadcc64327b569625ada8b4` |
| `legacy-architecture://philosophy.md` | `8b95be8b3894b55454065d9019f2a768aa44e5df8132189e7a254fd471fd0e3f` |
| `legacy-architecture://README.md` | `de9a1f48c7d91c3ecf46de600841ab9805e401d0438a321aa691450cea38c124` |
| `legacy-architecture://security.md` | `a624f2b65f170d0e8ff0e3d707d2f57d7ffb1f5bb1847bde4199818fd4720f41` |
| `legacy-architecture://services.md` | `5931344590d412b6bc8f5a9fb5b8956632322bd45feacb9ee4a14f45c998c1db` |
| `legacy-architecture://testing.md` | `b741eeb9ec756f811bda10c12515397a88e9dba9d31637b32c370c8864b472dd` |
| `legacy-architecture://training.md` | `060a0beb5ec7e32a8486cd9c3ebd0ad338a3b7cc0820f5e06a7cc83dabd4ebf5` |
| `legacy-architecture://view.md` | `c63b4a841df739ac0ca23d84824441059860c73be01657b813b51418d7362580` |
| `legacy-architecture://visibility.md` | `6ef5366d2399ef8e32329a3270b4cafb8e285a6c8912ee4f646f1378f8246b45` |

## Contrato consolidado: `ai-decisions.md`

### Decisões e exemplos para IA

Regras canônicas — **sem ambiguidade**.

#### Árvore de decisão

```text
Expõe HTTP/API/HTML?
  SIM → *View.py + DTO View↔Controller → *Controller.py
  NÃO → Orquestra várias operações?
    SIM → *Controller.py (só repassa DTO entre View e Services)
    NÃO → Regra de negócio atômica?
      SIM → *Service.py (DTO↔Model aqui)
      NÃO → SDK/banco/fila?
        SIM → *Driver.py (DTO Service↔Driver ou primitivos; nunca Model)
        NÃO → Só dados?
          Cliente vê? → DTO : Model (Model só dentro do Service)
Erro compartilhado? → src/errors/*.py + test/errors/test_*.py
```

#### Decisões canônicas

| Tema | Decisão |
|------|---------|
| DTO no Driver | **Sim** — DTO da fronteira Service↔Driver |
| Model no Driver | **Não** |
| DTO↔Model | **Service** — Controller só repassa DTO |
| Controller e Model | Controller **não** importa Model |
| Métodos | **camelCase** (não PEP 8) |
| `Inter*` | 100% abstrato (ABC) |
| `Abstr*` | ≥1 concreto + ≥1 abstrato |
| View | Sufixo **`View` obrigatório** |
| Exceções | `src/errors/` + `test/errors/` espelhado |
| Mock | Quando implementação injetada é irrelevante para o teste |
| `Imple*Driver` | Conexão real em ambiente de **teste**, zero impacto em produção |
| Testes | Espelho 1:1 de `src/` em `test/` |

#### Exemplo: criar usuário

```text
src/views/CreateUserView.py
src/controllers/CreateUserController.py
src/services/UserRepositoryService.py
src/drivers/InterDatabaseDriver.py
src/drivers/ImplePostgresDriver.py
src/models/UserModel.py
src/dto/CreateUserViewDTO.py
src/dto/CreateUserServiceDTO.py
src/dto/InsertUserDriverDTO.py
src/dto/UserResponseServiceDTO.py
src/errors/DomainValidationError.py
```

Fluxo:

```text
POST /users
  View: JSON → CreateUserViewDTO → Controller
  Controller: CreateUserServiceDTO → Service.createUser(dto)
  Service: DTO→UserModel → InsertUserDriverDTO → Driver → DTO/Model→UserResponseServiceDTO
  Controller: repassa UserResponseServiceDTO → View → JSON 201
```

#### Prompt para regras Cursor

```text
Siga docs/architecture-and-contracts.md#: View→Controller→Service→Driver.
Controller: só DTO. Service: DTO↔Model. Driver: DTO ou primitivos, nunca Model.
Inter/Abstr/Imple; View obrigatório; métodos camelCase; exceções em src/errors/.
test/ espelha src/; mock Inter* no Service; Imple*Driver com DB/API de teste real, sem tocar produção.
Índice: docs/architecture-and-contracts.md
```

## Contrato consolidado: `anti-patterns.md`

### Anti-patterns

Violações comuns — **nunca** gerar código assim.

| Anti-pattern | Por quê | Correção |
|--------------|---------|----------|
| Controller converte DTO↔Model | Quebra fronteira definida | Conversão no **Service** |
| Controller importa Model | Controller só DTO | Remover Model do Controller |
| Service chama Service em cascata | Orquestração vazou | Mover fluxo para Controller |
| SQL no Controller | Tecnologia na orquestração | Driver + Service |
| Driver recebe **Model** | Acopla domínio à infra | Service envia DTO ou primitivos |
| Reutilizar mesmo DTO em View↔Controller e Service↔Driver | Contrato instável | DTO por par de camadas |
| Model com lógica/I/O | Deixa de ser dado | Regra no Service |
| Controller/View acessa Driver | Pula camadas | View→Controller→Service→Driver |
| Expor Model na API | Vaza domínio | DTO na View |
| `Abstr*` só com `@abstractmethod` | É interface | Renomear para `Inter*` |
| `Abstr*` só métodos concretos | Não é abstrata parcial | Usar `Imple*` ou extrair mixin |
| View sem sufixo `View` | Quebra naming | `CreateUserView.py` |
| Exceção solta fora de `src/errors/` | Sem espelho de teste | `src/errors/NomeError.py` |
| Testar `ImplePostgres` com mock total | Não valida integração | Conexão de teste real, isolada |
| Testar Service com banco de produção | Corrupção de dados | Mock do `Inter*` ou DB de teste |
| `utils.py` genérico | Camada indefinida | Classe na camada correta |
| Teste sem espelho em `test/` | Quebra auditoria | `test_*.py` correspondente |

## Contrato consolidado: `async-jobs.md`

### Jobs assíncronos

Trabalho fora do ciclo HTTP síncrono (filas, workers, cron).

#### Princípio

O **caso de uso** continua definido por um Controller; a **execução** pode ser enfileirada.

#### Padrão recomendado

```text
View/Controller (enqueue) → Queue Driver → Worker process → JobController → Service(s) → Driver(s)
```

| Peça | Camada | Função |
|------|--------|--------|
| Enfileirar tarefa | Controller + `QueueDriver` | Persiste mensagem com payload mínimo (ids, tipo de job) |
| Worker | `src/entrypoints/worker.py` | Consome fila; compõe dependências no bootstrap próprio |
| Processamento | Controller dedicado (`ProcessInvoiceController`) | Mesmas regras do fluxo síncrono |
| Payload da fila | DTO específico fila↔Service (`InvoiceJobDTO`) | Não reutilizar DTO HTTP |

#### Regras

- Mensagem na fila: primitivos + DTO de job — **não** Model completo serializado sem versão.
- Idempotência e retry: lógica no Service; Driver só ACK/nack/republish.
- Falha permanente: log + dead-letter via Driver; não travar worker sem tratamento.

#### Testes

- Controller de enqueue: mock `QueueDriver`, assert mensagem.
- Worker/Job Controller: teste como Controller normal com fila fake in-memory.

#### Exceção delimitada: transição durante inferência

O classificador PyTorch calcula a classe e o Grad-CAM na mesma passagem, mantendo
ativações e hooks locais. Para registrar `generating_heatmap` antes do Grad-CAM
sem expor tensores nem dividir uma inferência em duas passagens, a fronteira
`InterInferenceDriver.runInference` aceita um callback opcional sem argumentos.
O Service fornece a operação de transição protegida por tentativa/lease; o Driver
o invoca após determinar a classe e antes do cálculo do mapa. O Driver não importa
Service ou banco, nem recebe DTO clínico adicional no callback. Falha da transição
interrompe o cálculo e deve alcançar o processamento para retry/abandono seguro.
Essa inversão de controle é limitada a essa sinalização síncrona e não autoriza
orquestração de workflow ou outras dependências entre camadas no Driver.

## Contrato consolidado: `class-design.md`

### Design de classes

Hierarquia **Inter → Abstr → Imple** para substituir implementações. Em Python, interfaces usam `abc.ABC`.

#### Interface (`Inter*`)

- Contrato **100% abstrato** — somente `@abstractmethod`.
- Sem estado; sem métodos concretos.
- Herda de `ABC`.
- Tipo injetado em assinaturas (ex.: Service recebe `InterDatabaseDriver`).

Se precisar de contrato totalmente abstrato, use **`Inter*`**, nunca `Abstr*`.

#### Classe abstrata (`Abstr*`)

- Implementação **parcial** compartilhada entre `Imple*`.
- **Obrigatório:** pelo menos **um** método concreto **e** pelo menos **um** método abstrato.
- **Proibido:** só métodos abstratos (isso é `Inter*`) ou só métodos concretos (isso é `Imple*` ou classe utilitária fora do padrão).
- Não instanciável.

#### Concreta (`Imple*`)

- Implementação final; instanciada em `src/entrypoints/api.py` ou no bootstrap do worker.
- Cumpre 100% do contrato de `Inter*` / `Abstr*`.

#### Quando usar

| Situação | Escolha |
|----------|---------|
| Vários backends | `Inter*` + `Imple*` por tecnologia |
| Código comum entre Imples | `Abstr*` entre `Inter*` e `Imple*` |
| Contrato puro | `Inter*` apenas |

#### Exemplo válido de `Abstr*`

```python
class AbstrHttpDriver(InterHttpDriver):
    def _buildHeaders(self, token: str) -> dict[str, str]:  # concreto
        return {"Authorization": f"Bearer {token}"}

    @abstractmethod
    def get(self, url: str) -> bytes: ...  # abstrato
```

## Contrato consolidado: `composite-inference.md`

### Inferência composta de três modelos

Decisão arquitetural anterior ao código para o contrato
`composite-inference.md`. Ela vale apenas para a
versão BreaKHis de demonstração/pesquisa e preserva o fluxo canônico.

#### Fluxo e processos

```text
HTTP View → Controller → Services → Registry/Repository Drivers
                                      ↓ job mínimo
Worker bootstrap → Job Controller → Services → Composite Inference Driver
                                             → Repository/Text/PDF Drivers
```

- API não importa PyTorch, não monta checkpoints e não executa inferência.
- Worker valida marker, manifest, hashes e checkpoints no startup, registra o
  binding completo e só então fica pronto para consumir.
- `src/entrypoints/worker.py` e os bootstraps apenas compõem dependências; não contêm regra de
  scores, roteamento, persistência ou fallback.
- O broker continua recebendo exclusivamente `laudo_id`.

#### Decisão sobre a cascata no Driver

Executar binário → ramo escolhido e produzir os dois Grad-CAM faz parte do algoritmo
técnico do artefato composto: compartilha tensores, hooks, dispositivo e ciclo de
vida dos modelos. Essa operação fica em um `Imple*Driver` composto atrás de
`InterInferenceDriver`, sem importar Service, Model, Controller ou banco.

Esta é uma exceção delimitada à proibição genérica de regra semântica no Driver. O
Driver pode:

- aplicar sigmoid/softmax, desempate e seleção do ramo congelados no manifest;
- executar somente o ramo previsto;
- calcular mapas e devolver um DTO técnico completo.

O Driver não pode selecionar `pre_diagnosis_version`, resolver fallback de bundle,
alterar estado de job, persistir, decidir autorização, chamar LLM ou interpretar o
resultado clinicamente. O Service compara snapshot, valida invariantes finitos e
converte DTO↔Model; o Job Controller orquestra etapas e Services.

#### Componentes e ownership

| Componente | Camada | Responsabilidade |
| --- | --- | --- |
| Loader de manifest/bundle | Driver/config no worker | Path seguro, SHA-256, metadata e carga estrita |
| Registry carregado | Driver | Resolver versão+snapshot para instância imutável |
| Cascata PyTorch | Driver | Três modelos, rota, scores e dois mapas |
| Validação de resultado | Service | Invariantes do contrato v2 e DTO↔Model |
| Snapshot/retenção | Service + Repository Driver | Fixar hashes, impedir troca silenciosa |
| Endpoint de versões | View/Controller/Service | Projetar somente bindings coerentes e seguros |
| Persistência | Repository Driver | Campos aditivos e conclusão atômica |
| PDF/texto | Drivers próprios | Consumir apenas DTOs permitidos |

O código vigente preserva ownership sem escrita concorrente: aplicação e
entrypoints ficam em `src/`, migrações em `infra/db/`, infraestrutura em
`infra/` e os espelhos obrigatórios em `test/`.

#### DTOs e Models

Criar/estender DTOs por fronteira; não passar `HistopathologyReportModel` ao
registry ou ao Driver. O DTO de inferência composto contém referência local da
imagem, versão e snapshot esperado. A saída contém somente primitivos/objetos
data-only: rota, scores, classe final, dois mapas/features, bundle e hashes.

Models continuam internos ao Service. Campos legados são preenchidos no Service de
forma explícita para compatibilidade; Controller não converte Model e Driver não o
recebe.

#### Carga e integridade

- Paths são resolvidos contra o diretório real do bundle e precisam permanecer sob
  ele após `resolve`; symlink/reparse point que escape a raiz é rejeitado.
- SHA-256 é verificado antes de `torch.load`; carga usa `weights_only=True` quando a
  versão instalada suporta e falha fechada caso não ofereça modo equivalente.
- Metadados internos precisam coincidir com role, arquitetura, ordem de classes,
  output, preprocessing, freeze e hash do manifest de treino.
- `load_state_dict(strict=True)` e dimensão da cabeça 1/3/4 são obrigatórios.
- `resnext50_32x4d` usa `backbone.layer4`; `densenet121` usa
  `features.denseblock4`. Hooks são locais à chamada e sempre removidos.
- Instâncias são carregadas uma vez, ficam em `eval()` e não mudam durante a vida do
  processo. Concorrência inicial é um job por processo.

O manifest e o registro público usam parsing estrito com chaves permitidas. A API
recebe um mount separado sem acesso ao diretório `versions/`.

#### Transições e callbacks

A exceção de callback já documentada em `async-jobs.md` continua limitada à
transição `generating_heatmap`. A cascata pode determinar scores/rota e invocar o
callback uma vez antes de calcular os dois mapas. Não são criadas transições
fictícias entre os dois modelos.

#### Testes

- Cada arquivo novo em `src/` tem espelho em `test/`.
- Service usa fake de `Inter*Driver`; Driver real usa checkpoints/fixtures locais e
  ambiente descartável, nunca produção.
- Cobrir schema estrito, path traversal, symlink, hash, metadata, cabeça, classes,
  carga única, empate, rota, ramo não executado, `desconhecido`, ambos os mapas,
  mapa degenerado e compatibilidade `v0`.
- Teste de paridade usa os vetores congelados de validação, confere primeiro o SHA
  da imagem e usa `atol=1e-3`, `rtol=1e-4`. Ele não lê o teste lacrado.
- Testes de API/DB/fila/Compose usam instâncias descartáveis e não registram pixels,
  Base64, paths internos ou dados médicos em logs.

#### Operação e falha

Readiness é falso enquanto qualquer componente ativo falhar. Alteração de marker,
manifest, peso ou registro exige stop/recreate; não existe hot reload. Rollback
restaura o marker anterior com worker parado e conserva bundles necessários por
snapshots. Latência e memória são gates medidos em W003, não alegações inferidas do
tamanho dos arquivos.

O rollback para `v0` conserva `active.json` como um sentinel `disabled` para evitar
que bind mounts de arquivo sejam recriados como diretório. Ele é aceito somente
fora do loader, com `MODEL_BUNDLE_CONTAINER_ROOT=`; qualquer processo com raiz de
bundle configurada deve rejeitá-lo e permanecer não pronto.

## Contrato consolidado: `controllers.md`

### Controllers

Camada de **orquestração** — um Controller ≈ um caso de uso.

#### Responsabilidades

- Chamar Services na ordem correta.
- **Repassar DTOs** entre View e Service — sem converter **DTO↔Model** (isso é do Service).
- Pode mapear **DTO→DTO** entre fronteiras (ex.: `CreateUserViewDTO` → `CreateUserServiceDTO`).
- Agregar DTOs de resposta; mapear exceções para HTTP (com DTO de erro quando aplicável).

#### Proibições

- Converter DTO↔Model (responsabilidade do **Service**).
- Acessar Driver; executar SQL; importar Model.
- Reimplementar regra de negócio do Service.

#### Exemplo (esboço)

```python
# src/controllers/CreateUserController.py
class CreateUserController:
    def __init__(self, user_service: UserRepositoryService):
        self._user_service = user_service

    def execute(self, dto: CreateUserServiceDTO) -> UserResponseServiceDTO:
        return self._user_service.createUser(dto)
```

Testes: ordem de chamadas aos Services (mock), DTOs repassados corretamente, mapeamento de erros.

## Contrato consolidado: `demo-portal.md`

### Arquitetura do portal demonstrativo

Decisão arquitetural anterior ao código para
`demo-portal.md`. O portal é uma View same-origin e
preserva o fluxo `View → Controller → Service → Driver → Technology`.

#### Distribuição por camada

| Responsabilidade | Camada |
| --- | --- |
| HTML/CSS/JS, parsing multipart, cookie/header/Origin e projeção HTTP | `src/views/` |
| Orquestração de login/logout, sessão e criação por upload | `src/controllers/` |
| Senha/sessão/CSRF, origem XOR, validação semântica e normalização | `src/services/` |
| PostgreSQL, Redis, relógio/aleatoriedade injetados e codec Pillow | `src/drivers/` |
| Estado interno de sessão/origem | `src/models/` |
| Contratos por fronteira | `src/dto/` |

Views nunca consultam banco, Redis ou Pillow diretamente. Controllers repassam
DTOs e não manipulam Models. Services convertem DTO↔Model e aplicam as regras.
Drivers de imagem recebem bytes/limites via DTO técnico, nunca request FastAPI ou
Model. A composição e a configuração ficam no entrypoint.

#### Autenticação combinada

Um Service de autenticação resolve exatamente um mecanismo: Bearer quando o
header estiver presente; caso contrário, cookie web. Credenciais simultâneas são
rejeitadas para impedir confusão de identidade. A View verifica presença e formato
de Origin/CSRF, mas a comparação segura, vínculo da sessão e autorização são do
Service. O driver persiste apenas digest da sessão e hash Argon2id.

Sessões usam relógio injetável e aleatoriedade criptográfica substituível por fake
determinístico em testes. O Repository Driver executa criação+rotação/revogação em
transação. Redis implementa rate limit distribuído; indisponibilidade falha
fechada para login/upload em ambientes não development.

#### Upload e worker

O parser HTTP entrega stream limitado a um Service de ingestão. A validação de
assinatura/codec e reencodificação ficam atrás de `InterImageNormalizationDriver`;
o Service impõe os limites e transforma a saída normalizada em DTO de persistência.
O Controller reutiliza o mesmo Service de snapshot/aceite e o mesmo Queue Driver
do fluxo remoto.

O Repository Driver persiste `image_source` e os bytes normalizados antes do
commit. O job continua contendo somente `laudo_id`. No worker, o Service de
resolução escolhe o caminho pelo discriminador persistido e usa o Driver remoto
apenas para `remote_image_id`. Nenhum componente da API importa PyTorch.

#### Assets e segurança de navegador

Arquivos ficam em `src/views/web/` e são servidos por uma View dedicada nas rotas
`/demo` e `/demo/assets/*`, com allowlist de nomes e MIME, sem path fornecido pelo
cliente. HTML não contém script/style inline; CSP permanece aplicável. Assets não
importam biblioteca externa nem precisam de Node.

#### Testes espelhados

- `test/views/`: HTTP, multipart, cookies, headers, CSP, erros e assets.
- `test/controllers/`: orquestração com Services falsos.
- `test/services/`: Argon2/session/CSRF, origem XOR, limites e compatibilidade com
  Drivers mockados.
- `test/drivers/`: PostgreSQL/Redis descartáveis, codec Pillow com bytes sintéticos
  e ausência de metadata.
- `test/e2e/`: login → upload → polling → resultado composto → PDF → logout, além
  do fluxo Bearer+`image_id` legado.

Fixtures são geradas sinteticamente ou possuem licença comprovada. Testes não
registram bytes, Base64, senha, cookie, token ou paths internos.

## Contrato consolidado: `dependency-rules.md`

### Regras de dependência

Matriz canônica (qual camada pode importar qual).

| De ↓ / Para → | View | Controller | Service | Driver | Model | DTO | errors |
|---------------|------|------------|---------|--------|-------|-----|--------|
| View | — | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ |
| Controller | ✗ | — | ✓ | ✗ | ✗ | ✓ | ✓ |
| Service | ✗ | ✗ | —* | ✓ | ✓ | ✓ | ✓ |
| Driver | ✗ | ✗ | ✗ | — | ✗ | ✓ | ✗ |
| Model | ✗ | ✗ | ✗ | ✗ | — | ✗ | ✗ |
| DTO | ✗ | ✗ | ✗ | ✗ | ✗ | — | ✗ |
| errors | ✗ | ✗ | ✓** | ✗ | ✗ | ✗ | — |

\* Service não importa outro Service para orquestrar workflow — isso é Controller.  
\*\* Exceções são levantadas no Service/Driver; Controller/View apenas propagam ou mapeiam para HTTP.

#### Drivers

Podem conhecer: `Inter*`, `Abstr*`, SDKs, **DTOs da fronteira Service↔Driver**, primitivos.

**Não** recebem **Model**.

#### Controller e Model

Controller **não** importa Model — envia e recebe apenas DTOs; o Service traduz DTO↔Model.

#### entrypoints

Pode importar todas as camadas apenas para **composição** (instanciar `Imple*`, injetar dependências). Sem regra de negócio.

## Contrato consolidado: `drivers.md`

### Drivers

Adaptação **técnica** de SDKs, banco, fila, HTTP, filesystem, LLM API, etc.

#### Responsabilidades

- Encapsular detalhes da tecnologia (SQL, HTTP, Redis, fila).
- Receber **DTO** da fronteira Service↔Driver e/ou tipos primitivos.
- Retornar primitivos ou DTO técnico de resposta (ex.: `InsertResultDriverDTO`).

#### Proibições

- Receber **Model** (domínio fica no Service).
- Conhecer Service, Controller, View como orquestradores.
- Regra de negócio semântica (permissão, desconto, “usuário VIP”).

#### Padrão Inter / Abstr / Imple

```python
# src/drivers/InterDatabaseDriver.py  — contrato 100% abstrato (ABC)
class InterDatabaseDriver(ABC):
    @abstractmethod
    def insertUser(self, dto: InsertUserDriverDTO) -> int: ...

# src/drivers/AbstrDatabaseDriver.py  — pelo menos 1 método concreto + 1 abstrato
class AbstrDatabaseDriver(InterDatabaseDriver):
    def _logQuery(self, query: str) -> None: ...
    @abstractmethod
    def insertUser(self, dto: InsertUserDriverDTO) -> int: ...

# src/drivers/ImplePostgresDriver.py
class ImplePostgresDriver(AbstrDatabaseDriver):
    def insertUser(self, dto: InsertUserDriverDTO) -> int:
        ...
```

Service depende de `Inter*`; os módulos em `src/entrypoints/` injetam `Imple*`.

Testes: ver `docs/architecture-and-contracts.md` (mock do `Inter*` no Service; conexão real ao testar `Imple*`).

## Contrato consolidado: `dto.md`

### DTOs

**Data Transfer Object** — contrato de transporte entre camadas, não domínio.

#### Papel

- Payloads de entrada/saída; adaptação entre camadas; proteger Models internos.
- Data-only: atributos, validação estrutural simples, (de)serialização.
- Imutáveis quando possível.

#### Onde trafegam

```text
View ↔ Controller ↔ Service ↔ Driver
```

Cada par de camadas usa **DTO distinto**, mesmo com os mesmos campos.

| Fronteira | Exemplo |
|-----------|---------|
| View ↔ Controller | `CreateUserViewDTO` |
| Controller ↔ Service | `CreateUserServiceDTO` |
| Service ↔ Driver | `InsertUserDriverDTO` |

#### DTO ↔ Model

Conversão **somente no Service**:
- Controller passa DTO ao Service e recebe DTO de volta (pode converter ViewDTO→ServiceDTO, sem Model).
- Service converte DTO → Model, executa negócio, Model → DTO (ou monta DTO de saída).
- Driver recebe DTO da fronteira Service↔Driver (ou primitivos), **nunca** Model.

#### Permitido vs proibido

| Permitido | Proibido |
|-----------|----------|
| Tipo, formato, obrigatoriedade, tamanho | Regra de negócio, permissão, workflow |
| dict/JSON ↔ DTO | SQL, API, side effects |
| Ocultar campos internos na saída | Expor Model em API/View |

#### Naming

Sufixo `DTO`. Arquivo = classe: `CreateUserServiceDTO.py`.

#### Testes

Importação, construção, serialização, integridade estrutural. Lógica complexa em DTO indica violação.

#### Dependências

DTO conhece: primitivos, outros DTOs, libs de serialização/validação estrutural. Não conhece: Service, Controller, View (como orquestradores).

## Contrato consolidado: `error-handling.md`

### Tratamento de erros

Exceções em pasta dedicada, espelhada em testes.

#### Localização

```text
src/errors/DomainValidationError.py
test/errors/test_DomainValidationError.py
```

- Uma exceção pública por arquivo (mesmas regras de `visibility.md`).
- Sem lógica de negócio nos arquivos de erro — apenas tipos e, se necessário, construtor mínimo.

#### Hierarquia (exemplos)

| Tipo | Onde levantar | Quem mapeia para HTTP |
|------|---------------|------------------------|
| `DomainValidationError` | Service | Controller / View → 400 |
| `NotFoundError` | Service | → 404 |
| `AuthorizationError` | Service | → 403 |
| `InfrastructureError` | Driver → encapsulado no Service | → 502/503 |
| Erro de parse/formato | View ou DTO | View → 400 |

Service importa de `src/errors/`. Controller importa para traduzir; View não importa errors de domínio se o Controller já normalizar resposta.

Drivers não propagam exceção bruta de SDK ao Controller — Service encapsula.

#### Resposta ao cliente

`ErrorResponseDTO` (ou DTO de resposta da camada) — sem stack trace, sem SQL.

#### Testes

`test/errors/test_*.py`: instanciação, `raise` capturado, mensagem/código estável.

## Contrato consolidado: `filesystem.md`

### Sistema de arquivos

Layout canônico do repositório.

```text
.
├── docs/architecture-and-contracts.md#          # decisões de engenharia vigentes
├── docs/product-and-runtime-contracts.md#                 # contratos de produto vigentes
├── .wop/                   # governança de planos
├── artifacts/models/       # somente release mínima verificável dos modelos ativos
├── docs/                   # documentação operacional atual e relatório canônico
├── infra/                  # Docker/Compose/Alembic e scripts de implantação
├── scripts/                # ferramentas operacionais mantidas
├── src/
│   ├── entrypoints/
│   │   ├── api.py          # composição da API
│   │   ├── worker.py       # entrypoint Celery
│   │   └── worker_bootstrap.py
│   ├── config/             # código/configuração não secreta da aplicação
│   ├── resources/          # JSONs e prompts públicos versionados
│   ├── views/
│   │   └── web/            # assets same-origin do portal
│   ├── controllers/
│   ├── services/
│   ├── drivers/
│   ├── models/
│   ├── dto/
│   └── errors/
└── test/                   # espelho 1:1 de src/ e testes de infra/E2E
```

Arquivos permitidos na raiz: `.dockerignore`, `.env.example`, `.gitignore`,
`.python-version`, `AGENTS.md`, `README.md`, `pyproject.toml` e `uv.lock`.
`.runtime/` é opcional, ignorado e contém somente estado local regenerável.
Qualquer outro caminho na raiz exige decisão arquitetural explícita.

#### Regras

- Um arquivo público por classe (`docs/architecture-and-contracts.md`); arquivo PascalCase = classe (`docs/architecture-and-contracts.md`).
- Views: sufixo `View` obrigatório (`CreateUserView.py`).
- Exceções: uma classe por arquivo em `src/errors/` e espelho em `test/errors/`.
- Sem `utils/` ou `helpers/` sem registro em `docs/architecture-and-contracts.md`.
- Secrets fora de `src/` (`.env` ignorado ou secret manager). `src/config/`
  contém somente código, schemas e defaults públicos; nunca credenciais.

#### Infraestrutura e artefatos

- `infra/docker/Dockerfile`, `infra/compose.yaml` e `infra/db/` pertencem à
  implantação, não a uma camada da aplicação. O atalho local fica em
  `scripts/dev.ps1`.
- O contexto de build continua sendo a raiz; `.dockerignore` permanece na raiz.
- `pyproject.toml` e `uv.lock` são as únicas fontes de dependências Python e a
  configuração do pytest reside em `pyproject.toml`.
- Dataset, runs, ambientes virtuais, caches, código histórico de treino e
  relatórios de execução não pertencem ao layout runtime. Informações úteis dos
  três modelos ativos ficam em `artifacts/models/` e
  `docs/modelos-em-producao.md`.

#### Exemplo mínimo

```text
src/views/CreateUserView.py
src/controllers/CreateUserController.py
src/services/UserRepositoryService.py
src/drivers/ImplePostgresDriver.py
src/models/UserModel.py
src/dto/CreateUserServiceDTO.py
src/errors/DomainValidationError.py
test/views/test_CreateUserView.py
test/errors/test_DomainValidationError.py
```

## Contrato consolidado: `flow.md`

### Fluxo HTTP (referência)

```text
HTTP Request
  → View              # body → CreateUserViewDTO
  → Controller        # repassa CreateUserServiceDTO (sem Model)
  → Service           # DTO→Model→negócio→InsertUserDriverDTO→Model→DTO resposta
  → Driver            # DTO Service↔Driver ou primitivos
  → Technology
```

Resposta: Technology → Driver → Service (DTO) → Controller (DTO) → View → HTTP Response.

Erros: `src/errors/` levantados no Service; Controller/View mapeiam status (`docs/architecture-and-contracts.md`).

## Contrato consolidado: `layers.md`

### Camadas

Define camadas, responsabilidades, fluxos e dependências permitidas/proibidas.

#### Fluxo

```text
External Input → View → Controller → Service → Driver → Technology
```

Retorno no sentido inverso. **Models** (domínio interno no Service). **DTOs** (contratos por fronteira, inclusive Service↔Driver).

#### Diretórios

```text
src/{views,controllers,services,drivers,models,dto,errors,config,entrypoints}/
test/{views,controllers,services,drivers,models,dto,errors,config,entrypoints}/   # espelho 1:1 de src/
src/entrypoints/api.py
```

#### Responsabilidades

| Camada | Faz | Não faz |
|--------|-----|---------|
| **View** | HTTP/WS/GraphQL/HTML; payload ↔ DTO; chama Controller | Regra de negócio; Model; Driver/banco |
| **Controller** | Orquestra Services; repassa DTO entrada/saída; caso de uso | DTO↔Model; SQL; Driver |
| **Service** | Negócio; **DTO↔Model**; manipula Model; chama Driver (DTO ou primitivos) | Workflow completo; cascata de Services |
| **Driver** | Adapta tecnologia; recebe DTO (fronteira Service↔Driver) ou primitivos | Model; regra de negócio |
| **Model** | Dados internos no Service | Lógica; infra; expor na API |
| **DTO** | Contrato entre camadas | Model; lógica de negócio |
| **errors/** | Tipos de exceção compartilhados | — |

#### Dependências permitidas

```text
View       → Controller, DTO
Controller → Service, DTO
Service    → Driver, Model, DTO, errors
Driver     → Inter*, Abstr*, SDK, DTO (Service↔Driver), primitivos
Model/DTO  → (nenhuma camada de aplicação)
errors/    → (tipos base; sem import de Service/Controller)
entrypoints → bootstrap, DI e transporte (sem negócio)
```

#### Proibido

- View → Driver, Service, Model ou banco
- Controller → Driver, SQL ou Model (só DTO com Service)
- Service → View/Controller; orquestrar workflow inteiro
- Driver → Model, Service, Controller, View
- Controller converter DTO↔Model (é do Service)
- Model/DTO com lógica de negócio ou acesso externo

#### Princípios

Separação explícita: exposição, orquestração, comportamento, tecnologia, dados.

Detalhes: `docs/architecture-and-contracts.md`, `controllers.md`, `services.md`, `drivers.md`, `models.md`, `dto.md`, `error-handling.md`.

## Contrato consolidado: `models.md`

### Models

Representação **interna** de dados — usados no **Service** após conversão a partir de DTO.

#### Regras

- Data-only: dataclass ou equivalente sem validators de negócio.
- Sem I/O; sem imports de Driver, Controller, View.
- **Não** trafegam até View, Controller (como tipo) nem Driver.
- Controller **não** importa Model.

#### Exemplo

```python
# src/models/UserModel.py
from dataclasses import dataclass

@dataclass
class UserModel:
    email: str
    name: str
    id: int | None = None
```

#### DTO vs Model

| | Model | DTO |
|---|-------|-----|
| Onde | Interior do **Service** | View↔Controller↔Service↔Driver |
| Quem converte com DTO | — | **Service** |
| Exposto ao cliente | Não | Sim (via View) |

Testes: `test/models/test_UserModel.py` — import e construção.

## Contrato consolidado: `naming.md`

### Nomenclatura

Padrões obrigatórios. **Métodos em camelCase** — não seguir PEP 8 para nomes de método.

#### Geral

| Elemento | Convenção | Exemplo |
|----------|-----------|---------|
| Classes | PascalCase | `UserModel` |
| Métodos/funções | **camelCase** | `getUserById()`, `fromModel()` |
| Variáveis, atributos, parâmetros | snake_case | `user_id` |
| Constantes globais | SCREAMING_SNAKE_CASE | `MAX_RETRIES` |
| Arquivos | PascalCase = classe principal | `UserRepositoryService.py` |

#### Prefixos de abstração

| Tipo | Prefixo | Regra |
|------|---------|-------|
| Interface | `Inter` | 100% abstrato; herda de `ABC`; sem implementação |
| Classe abstrata | `Abstr` | **Obrigatório:** ≥1 método concreto **e** ≥1 abstrato; não instanciável |
| Concreta | `Imple` | Implementação completa; instanciável pelos entrypoints |

Contrato totalmente abstrato → `Inter*`, não `Abstr*`.

#### Sufixos por camada (obrigatórios)

| Camada | Sufixo | Exemplo |
|--------|--------|---------|
| View | `View` | `CreateUserView` |
| Controller | `Controller` | `AuthController` |
| Service | `Service` | `UserRepositoryService` |
| Driver | `Driver` | `ImplePostgresDriver` |
| Model | `Model` | `UserModel` |
| DTO | `DTO` | `CreateUserServiceDTO` |

Exceções em `src/errors/`: PascalCase descritivo, ex. `DomainValidationError.py`.

#### Testes

```text
src/models/UserModel.py → test/models/test_UserModel.py
src/errors/NotFoundError.py → test/errors/test_NotFoundError.py
```

#### Proibido

Abreviações ambíguas, `Manager`/`Helper`/`Utils`, semântica de negócio no nome do Driver, `snake_case` em métodos públicos.

## Contrato consolidado: `observability.md`

### Observabilidade

Logs, métricas e rastreamento sem poluir Models/DTOs.

#### Onde instrumentar

| Camada | O quê registrar |
|--------|-----------------|
| View | request_id, método, rota, status, latência total |
| Controller | caso de uso, correlação, falha de orquestração |
| Service | operação semântica, ids de negócio (não PII sensível) |
| Driver | latência técnica, erro de SDK (mensagem sanitizada) |

Views e Controllers **não** logam SQL nem payloads completos de cartão/senha.

#### Correlação

- Gerar ou propagar `request_id` na View; passar como parâmetro opcional aos Services (snake_case), não como campo permanente de Model.
- Formato de log estruturado (JSON) recomendado para ingestão.

#### Métricas

- Contadores por caso de uso (Controller) e por operação (Service).
- Histogramas de latência no Driver (tempo de banco/API).

#### Tracing

- Spans: View (HTTP) → Controller → Service → Driver.
- Implementação via wrapper `Abstr*` ou middleware na View — detalhe em `Imple*`, contrato não vaza para Model.

Testes: mocks do logger; não assert em texto de log frágil — assert que método de log foi chamado em falha simulada.

## Contrato consolidado: `performance.md`

### Performance

Diretrizes sem antecipar otimização prematura.

#### Por camada

| Camada | Foco |
|--------|------|
| View | streaming quando payload grande; compressão HTTP; evitar serializar campos desnecessários do DTO |
| Controller | sem loops N+1 — agregar chamadas no desenho do caso de uso |
| Service | batch quando Driver suportar; cache de leitura com TTL explícito |
| Driver | pool de conexões; prepared statements; timeouts configuráveis no entrypoint |

#### Cache

- Cache técnico: **Driver** (Redis) ou wrapper `Abstr*`.
- Cache de negócio: **Service** com chave semântica (`user:123:profile`).
- Invalidação no mesmo Service que escreve — não na View.

#### Consultas

- N+1: resolver no Service com query batch no Driver.
- Paginação: DTO de entrada com `limit`/`offset` ou cursor; Driver recebe DTO ou primitivos.

#### Testes de performance

- Não na suíte padrão pytest diária.
- Benchmarks opcionais em pasta separada (`perf/`) se necessário — não obrigatório espelhar `src/`.

#### IA

Antes de adicionar cache/fila paralela: confirmar gargalo; preferir código simples alinhado às camadas.

## Contrato consolidado: `philosophy.md`

### Filosofia

A arquitetura separa **tecnologia**, **domínio (Model no Service)**, **orquestração (Controller)**, **comportamento atômico (Service)**, **transporte (View/DTO)** e **adaptação técnica (Driver)**.

#### Prioridades

- Previsibilidade e simplicidade explícita
- Baixo acoplamento e alta substituibilidade (`Inter` → `Abstr` → `Imple`)
- Clareza de fluxo para humanos e IA
- Nomenclatura explícita (inclui **camelCase** em métodos por decisão de projeto)

#### Garantias de engenharia

- Todo arquivo em `src/` possui teste espelhado em `test/` (incluindo `errors/`)
- **Mock** quando a implementação concreta é irrelevante para o que está sendo testado (ex.: Service com `Inter*` falso)
- **`Imple*`** testado com tecnologia real em ambiente isolado, **sem afetar produção**
- Uma classe pública por arquivo
- DTO por fronteira; Model só no Service; exceções em `src/errors/`

#### O que a arquitetura não é

- Não é DDD/Clean Architecture nominal — é pipeline em camadas para IA e revisão humana.
- Não flexibiliza dependências sem registro em `docs/architecture-and-contracts.md`.

## Contrato consolidado: `README.md`

### Arquitetura Base (Alkimim)

Documentação para orientar humanos e **IA na geração de código** em Python com camadas fixas e regras explícitas.

**Raiz desta documentação:** `docs/architecture-and-contracts.md#`  
**Regras de negócio (o quê construir):** `docs/product-and-runtime-contracts.md`  
**Entrada unificada para IA:** `AGENTS.md` (raiz do repositório)

#### Objetivos

- Previsibilidade e testabilidade
- Desacoplamento de tecnologia
- Estrutura espelhada (`src/` ↔ `test/`) para auditoria e geração automática

#### Fluxo resumido

```text
View → Controller → Service → Driver → Technology
```

- **DTO**: contratos entre camadas (View↔Controller, Controller↔Service, Service↔Driver).
- **Model**: domínio interno; manipulado no **Service** (conversão DTO↔Model no Service).
- **Exceções**: `src/errors/` e `test/errors/` (espelhados).

#### Índice completo (caminhos para a IA)

##### Entrada e decisões

| Caminho | Conteúdo |
|---------|----------|
| `docs/architecture-and-contracts.md` | Este índice |
| `docs/architecture-and-contracts.md` | Princípios e garantias |
| `docs/architecture-and-contracts.md` | Árvore de decisão, exemplos, regras canônicas |
| `docs/architecture-and-contracts.md` | Fronteira da pesquisa de ML, exceção de layout e testes |
| `docs/architecture-and-contracts.md` | Fronteira do bundle e da cascata BreaKHis no worker |
| `docs/architecture-and-contracts.md` | Fronteiras de camada para sessão web, upload e assets same-origin |

##### Camadas e dependências

| Caminho | Conteúdo |
|---------|----------|
| `docs/architecture-and-contracts.md` | Camadas, fluxo, proibições |
| `docs/architecture-and-contracts.md` | Matriz de dependências |
| `docs/architecture-and-contracts.md` | Fluxo HTTP de referência |
| `docs/architecture-and-contracts.md` | Layout de pastas (`src/`, `test/`) |

##### Por camada

| Caminho | Conteúdo |
|---------|----------|
| `docs/architecture-and-contracts.md` | Views (sufixo `View` obrigatório) |
| `docs/architecture-and-contracts.md` | Controllers |
| `docs/architecture-and-contracts.md` | Services (DTO↔Model) |
| `docs/architecture-and-contracts.md` | Drivers (DTO permitido) |
| `docs/architecture-and-contracts.md` | Models |
| `docs/architecture-and-contracts.md` | DTOs e fronteiras |

##### Engenharia transversal

| Caminho | Conteúdo |
|---------|----------|
| `docs/architecture-and-contracts.md` | Nomenclatura (camelCase em métodos) |
| `docs/architecture-and-contracts.md` | `Inter` / `Abstr` / `Imple` |
| `docs/architecture-and-contracts.md` | Uma classe pública por arquivo |
| `docs/architecture-and-contracts.md` | Exceções em `src/errors/` |
| `docs/architecture-and-contracts.md` | pytest, mocks vs integração real |
| `docs/architecture-and-contracts.md` | Autenticação e dados sensíveis |
| `docs/architecture-and-contracts.md` | Logs, métricas, tracing |
| `docs/architecture-and-contracts.md` | Filas e workers |
| `docs/architecture-and-contracts.md` | Latência e cache |
| `docs/architecture-and-contracts.md` | Violações proibidas |

#### Ordem de leitura sugerida (IA)

1. `docs/architecture-and-contracts.md` + `docs/architecture-and-contracts.md`
2. `docs/architecture-and-contracts.md` + `docs/architecture-and-contracts.md` + `docs/architecture-and-contracts.md`
3. Camada alvo (ex.: `docs/architecture-and-contracts.md`)
4. `docs/architecture-and-contracts.md` antes de implementar feature nova
5. `docs/architecture-and-contracts.md` ao escrever testes

#### Código-fonte (layout esperado)

| Caminho | Conteúdo |
|---------|----------|
| `src/entrypoints/api.py` | Bootstrap e injeção de dependências HTTP |
| `src/entrypoints/worker.py` | Transporte Celery e ciclo de vida do worker |
| `src/views/` | `*View.py` |
| `src/controllers/` | `*Controller.py` |
| `src/services/` | `*Service.py` |
| `src/drivers/` | `Inter*`, `Abstr*`, `Imple*Driver.py` |
| `src/models/` | `*Model.py` |
| `src/dto/` | `*DTO.py` |
| `src/errors/` | Exceções de domínio/infra |
| `test/views/` | `test_*View.py` |
| `test/controllers/` | `test_*Controller.py` |
| `test/services/` | `test_*Service.py` |
| `test/drivers/` | `test_*Driver.py` |
| `test/models/` | `test_*Model.py` |
| `test/dto/` | `test_*DTO.py` |
| `test/errors/` | `test_*Error.py` (espelho de `src/errors/`) |

## Contrato consolidado: `security.md`

### Segurança

Regras mínimas compatíveis com a arquitetura em camadas.

#### Autenticação e autorização

- **View**: extrai token/header/cookie → DTO (`AuthContextDTO`).
- **Controller**: passa contexto aos Services; não valida permissão complexa sozinho.
- **Service**: aplica regra de autorização de negócio (pode usar, dono do recurso, papel).
- **Driver**: apenas transporta credenciais técnicas (ex.: header para API externa) — sem decisão semântica.

Nunca confiar em dados do cliente sem validação estrutural no DTO e validação semântica no Service.

#### Dados sensíveis

- Secrets apenas em variáveis de ambiente / vault — lidos pelos entrypoints e injetados em `Imple*`.
- Não logar senhas, tokens completos, PII desnecessária (`observability.md`).
- DTO de resposta não expõe hash de senha, chaves internas, campos de Model restritos.

#### Input

- Validação de formato no DTO; regra de negócio no Service.
- Drivers: queries parametrizadas (nunca concatenação de SQL com input bruto).

#### Testes

- Services: cenários permitido/negado com mocks.
- Views: header ausente/inválido → 401/403 sem chamar Service real.

## Contrato consolidado: `services.md`

### Services

Operações **semânticas atômicas** — uma capacidade clara do sistema.

#### Responsabilidades

- Receber **DTO** do Controller; converter **DTO ↔ Model**; executar regras de negócio sobre Models.
- Chamar Drivers com **DTO da fronteira Service↔Driver** ou primitivos — nunca Model no Driver.
- Retornar **DTO** ao Controller.
- Levantar exceções de `src/errors/`.

#### Proibições

- Coordenar workflow multi-etapa (Controller).
- Chamar outro Service em cadeia para completar caso de uso.
- Importar View, Controller ou Model no Driver.

#### Exemplo (esboço)

```python
# src/services/UserRepositoryService.py
class UserRepositoryService:
    def __init__(self, db: InterDatabaseDriver):
        self._db = db

    def createUser(self, dto: CreateUserServiceDTO) -> UserResponseServiceDTO:
        user = UserModel(email=dto.email, name=dto.name)
        if not user.email:
            raise DomainValidationError("email_required")
        driver_dto = InsertUserDriverDTO(email=user.email, name=user.name)
        row_id = self._db.insertUser(driver_dto)
        user.id = row_id
        return UserResponseServiceDTO.fromModel(user)
```

Testes: regras de negócio e conversão DTO↔Model; Driver mockado quando o foco é o Service; ver `docs/architecture-and-contracts.md`.

## Contrato consolidado: `testing.md`

### Testes

Regras obrigatórias da suíte automatizada.

#### Base

- Framework: **pytest**.
- **Todo** arquivo em `src/` tem espelho em `test/` — incluindo `errors/`.
- `test/{camada}/test_{Arquivo}.py` ↔ `src/{camada}/{Arquivo}.py`.
- Determinísticos; padrão **Arrange → Act → Assert**.

#### Mock vs implementação real

| O que se testa | Estratégia |
|----------------|------------|
| Service (regra de negócio) | **Mock** do `Inter*` injetado — implementação do banco é irrelevante |
| Controller / View | **Mock** dos Services ou Controllers |
| Model / DTO / errors | Construção e serialização — sem mock |
| **`Imple*Driver`** (ex.: Postgres) | **Conexão real** com tecnologia de teste — **sem afetar dados de produção** |

##### Testes de `Imple*Driver`

- Banco/API/fila dedicados a teste (schema isolado, `DATABASE_URL` de teste, transação com rollback, containers efêmeros).
- Proibido: alterar, apagar ou poluir dados do banco/API de **produção** ou ambiente compartilhado não descartável.
- Permitido: assert de SQL, tipos de retorno e erros técnicos reais contra instância de teste.

##### Testes de Service com Driver mockado

- Injetar fake ou `unittest.mock` do `Inter*` — não abrir conexão real se o objetivo é só a regra de negócio e DTO↔Model.

#### Escopo por camada

| Camada | Validar | Mock |
|--------|---------|------|
| errors | import, herança, mensagem/atributos | — |
| Model/DTO | construção, serialização | — |
| Driver `Inter*` | contrato (com Imple fake leve se necessário) | SDK |
| Driver `Imple*` | comportamento real em ambiente de teste | produção |
| Service | DTO↔Model, negócio, exceções | `Inter*` Driver |
| Controller | orquestração, DTO repassado | Services |
| View | HTTP, parsing, status | Controllers |

#### Proibido

Lógica complexa no teste; dependência entre testes; estado global mutável; banco/API de produção na suíte padrão.

## Contrato consolidado: `training.md`

### Fronteira arquitetural do treinamento BreaKHis

Decisão documentada antes de novo código, em 2026-11-23, para a iniciativa experimental descrita em `docs/product-and-runtime-contracts.md`. O layout canônico `src/` ↔ `test/` continua obrigatório para código do produto. O treinamento offline é uma exceção **de localização**, pois não expõe View, Controller, Service ou Driver e não participa do fluxo HTTP/worker.

#### Localização e dependências

- Código de pesquisa reprodutível em `docs/research/pipeline/ml/training/`; contratos do arquivo, ausência de pesos e smoke do pipeline são validados por `test/research_pipeline/test_archive.py`. Artefatos de execução, dados e checkpoints candidatos ficam fora do repositório minimalista e de `.wop/`.
- O código de pesquisa pode importar bibliotecas de ciência de dados e ler manifestos congelados. Não importa `src/views/`, `src/controllers/`, `src/services/` ou componentes do worker, nem grava no banco ou publica modelos.
- Qualquer adaptação de inferência no produto deve seguir `View → Controller → Service → Driver`, com DTOs/Models e testes espelhados conforme as regras existentes. A avaliação de paridade usa um processo de teste separado e não altera o fluxo de produção sem requisito aprovado.
- Funções e métodos públicos novos usam `camelCase`; classes públicas seguem PascalCase e uma por arquivo. Scripts de linha de comando são pontos de entrada finos; lógica testável permanece em módulos dedicados.

#### Contratos de segurança e teste

- O loader de pesquisa deve carregar somente pesos de origem verificada, com formato seguro e carga estrita; o exportador registra arquitetura, ordem de classes, pré-processamento, hashes e licenças. Nenhum download de pesos ou imagens ocorre no worker.
- O código histórico de treino não faz parte do runtime minimalista. Testes de integração com runtime usam fixtures sintéticas e tecnologia descartável. As limitações e resultados dos modelos ativos estão em `docs/modelos-em-producao.md`; código legado nunca deve ser usado como base de split ou evidência de avaliação.
- Resultados e métricas de treino não mudam os contratos de segurança, autenticação, persistência, LLM ou endpoints de `docs/product-and-runtime-contracts.md#`.

#### Registro da exceção

Esta exceção atende somente ao pipeline offline de pesquisa. Seu fundamento é isolar dependências pesadas e experimentos do processo API/worker enquanto mantém a validação do arquivo consolidado em `test/research_pipeline/`. Se surgir comportamento de produto, ele deve ser implementado em `src/` segundo as camadas canônicas; não ampliar esta exceção por conveniência.

#### Extensão de pesquisa v2 — três modelos

O protocolo `docs/product-and-runtime-contracts.md` produziu manifestos lógicos e pesos hoje consolidados na release mínima em `artifacts/models/`. O código de treino permanece fora do runtime e sua remoção não autoriza reconstruir resultados nem publicar os pesos sem licença.

#### Ponte explícita para a demonstração

O plano WOP `a8c8c37e-6b00-42b1-b4a8-a569b0a3d740` criou uma decisão posterior e
limitada para consumir cópias verificadas dos três checkpoints no worker de
demonstração. Essa ponte não faz o produto importar `docs/research/pipeline/ml/training/`: o runtime usa
implementações próprias em `src/`, bundle imutável e DTOs conforme
`composite-inference.md` e
`docs/product-and-runtime-contracts.md`. Treino,
split e avaliação offline permanecem fora das camadas do produto e somente leitura.

## Contrato consolidado: `view.md`

### Views

Camada de **exposição**: HTTP, WebSocket, GraphQL ou HTML.

#### Naming

Sufixo **`View` obrigatório**: `CreateUserView.py` / `class CreateUserView`.

#### Responsabilidades

- Receber requisição; validar **formato** (não regra de negócio).
- Payload ↔ DTO da fronteira View↔Controller; chamar Controller.
- Serializar DTO de resposta (JSON, HTML, etc.).

#### Proibições

- Model, Driver, Service, banco, SDK.
- Converter DTO↔Model (Service).
- Orquestrar múltiplos casos de uso.

#### Exemplo (esboço)

```python
# src/views/CreateUserView.py
class CreateUserView:
    def __init__(self, controller: CreateUserController):
        self._controller = controller

    def post(self, body: dict) -> tuple[int, dict]:
        view_dto = CreateUserViewDTO.fromDict(body)
        out = self._controller.execute(view_dto)  # Controller repassa/mapeia para ServiceDTO
        return 201, out.toDict()
```

Testes: parsing, status, headers — Controller mockado (`docs/architecture-and-contracts.md`).

## Contrato consolidado: `visibility.md`

### Visibilidade e arquivos

#### Uma classe pública por arquivo

- A classe pública principal dá o nome ao arquivo (`UserRepositoryService.py`).
- Objetivo: navegação, indexação por IA e acoplamento explícito.

Exemplo:

```text
src/services/UserRepositoryService.py
```

```python
class UserRepositoryService:
    ...

class _QueryBuilder:  # auxiliar privada, escopo local
    ...
```

#### Classes auxiliares

Permitidas se privadas (`_Nome`), não reutilizadas fora do arquivo e não são componente de camada.

#### Proibido

Múltiplas classes públicas de camadas diferentes no mesmo arquivo (ex.: `UserService` + `PostgresDriver` juntos).

## Extensão arquitetural — pré-laudo v3, OpenAI e manutenção da demo

Decisão de 2026-12-02 para o plano
`0d4ff8ec-538b-470f-81e9-40fdd0d44b40`. O contrato de produto correspondente
está em `docs/product-and-runtime-contracts.md#extensão-de-produto-e-runtime--pré-laudo-assistivo-v3-e-expurgo-da-demo` e prevalece para regras de negócio.

### Fronteiras de camada

O fluxo textual permanece `Controller → Service → InterTextualReportDriver →
Imple*TextualReportDriver`. `GenerateHistopathologyTextService` cria a projeção
allowlist, valida a síntese e compõe o segundo parágrafo autoritativo. O Driver
OpenAI conhece SDK/transporte, mas não conhece Model, paciente, imagem, laudo
ou regra de diagnóstico. Configuração é lida no entrypoint do worker e
injetada; API e Views não importam a SDK.

Features espaciais pertencem ao Driver de inferência e ao DTO técnico. A grade
nativa não sai do Driver. O Service textual recebe somente a projeção reduzida
do DTO e nunca matriz, pixels ou proveniência de checkpoint. `v1`/`v2` seguem
legíveis; `v3` é aditivo.

O fluxo de manutenção é `task/entrypoint → Controller → Service →
InterDemoCleanupDriver → ImplePostgresDemoCleanupDriver`. O Service decide a
operação semântica com DTOs; o Driver executa seleção, locks e transação. O
worker de manutenção não importa inferência, PyTorch, geração textual ou PDF.
O login publica somente por uma interface de fila; não chama o Service de
cleanup nem espera exclusão.

### Componentes e espelho de testes

| Componente | Localização canônica | Teste espelhado |
|---|---|---|
| Provider OpenAI | `src/drivers/ImpleOpenAITextualReportDriver.py` | `test/drivers/test_ImpleOpenAITextualReportDriver.py` |
| DTO espacial v3 | `src/dto/HeatmapFeaturesDriverDTO.py` e DTO específico de região quando necessário | `test/dto/` correspondente |
| Projeção textual v3 | DTOs em `src/dto/` e `GenerateHistopathologyTextService` | `test/dto/` e `test/services/` |
| Cleanup demo | interface/implementação em `src/drivers/`, Service e Controller próprios | mesmo caminho sob `test/` |
| Payload da manutenção | DTO estrito em `src/dto/` | `test/dto/` |
| Task/worker | `src/entrypoints/maintenance_worker.py` e bootstrap fino | `test/entrypoints/` |
| Migration | próxima revisão após `006`, sob `infra/db/versions/` | `test/integration/test_migrations.py` |

Cada arquivo novo em `src/` tem uma classe pública e teste espelhado. Métodos
públicos usam camelCase. Interfaces não importam SDK OpenAI, psycopg ou Celery.
DTOs são `extra='forbid'`, estritos e não transportam Model.

### Ownership por etapa

- Núcleo textual: Driver OpenAI, configuração, DTOs, prompt `v3`, Service,
  extração espacial, manifest sucessor e testes. Não edita sessão ou migration.
- Núcleo de manutenção: migration, vínculo `web_session_id`, DTOs, interfaces,
  Driver PostgreSQL, Service, Controller e testes. Não edita configuração
  global, inferência, prompt, bundle, portal ou PDF.
- Integração: entrypoints, Compose, fila/publicação no login, assets, PDF,
  OpenAPI, E2E e runbook. Só começa depois de ambos os núcleos passarem.

### Persistência e migração

A migration aditiva cria `histopathology_reports.web_session_id UUID NULL`, FK
para `web_sessions(id)` sem cascade destrutivo e índices para seleção por sessão
e estado/lease. Upgrade e downgrade são estruturais e não executam cleanup.
O vínculo é escrito no mesmo insert do laudo. Cookie autenticado pode fornecer
a sessão validada; Bearer sempre grava nulo.

O Driver de cleanup recebe somente a sessão nova validada por DTO. Ele resolve
o usuário, adquire lock por usuário/sessão, revalida `is_demo`, sessão vigente,
origem, vínculo e lease e executa exclusão dependente→principal em transação
curta. Não mantém transação durante backoff ou publicação. Falha faz rollback;
redelivery é sucesso idempotente. Auditoria e telemetria registram contagens e
códigos, nunca conteúdo removido.

### Configuração e segurança do provider

`AppSettings` valida o conjunto OpenAI antes do bootstrap do worker. Headers
genéricos são parseados uma vez de JSON estrito, normalizados para comparação
case-insensitive e verificados contra denylist. User-Agent e header de sessão
possuem campos dedicados. Valores secretos são mantidos fora de DTOs de
resposta, hashes em claro, repr, logs e exceptions.

`ImpleOpenAITextualReportDriver` mantém um cliente oficial por processo,
aplica timeout/retries da SDK e gera o valor opaco do header de sessão uma vez
por chamada lógica. Testes concretos usam servidor OpenAI-compatible local
descartável; a suíte padrão nunca exige rede externa. Exceção da SDK é
convertida em erro técnico sanitizado e o Service seleciona fallback conforme
o contrato de produto.

### Composição e filas

O worker de inferência é o único processo que instancia provider textual e
carrega bundle. O `maintenance-worker` consome exclusivamente a fila
`maintenance`, não declara rota para `histopathology` e não importa o bootstrap
de ML. A API publica após confirmar o login; falha de publicação é observável,
mas não reverte a sessão. A mensagem contém apenas `session_id`.

Compose propaga ao worker de inferência somente as variáveis OpenAI enumeradas
no contrato de produto. API e maintenance-worker não recebem a chave. Template
continua default. Fechamento do processo libera cliente/recursos; readiness
falha quando `openai` é selecionado sem chave/modelo válidos.

### Estratégia de teste obrigatória

- Unitários: nove regiões, empates e indisponibilidade; dois parágrafos e todas
  as classes; allowlist v3; configuração, denylist, redaction e fallback.
- Driver OpenAI: servidor fake valida endpoint Chat Completions, modelo,
  timeout, retries, limite, headers e sessão opaca sem inspecionar segredos em
  relatórios.
- PostgreSQL descartável: migration up/down, vínculo cookie/Bearer, matriz
  apagar/reter/adiar, FKs, lock, lease, rollback e idempotência.
- Celery/Redis descartáveis: payload mínimo, fila separada, redelivery e login
  não bloqueante.
- Browser/PDF: DOM por `textContent`, dois elementos de parágrafo, limpeza de
  estado local, três imagens em linha e render sem corte/sobreposição.
- Compatibilidade: snapshots/jobs `v1`/`v2`, bundle predecessor e endpoints
  Bearer permanecem verdes.

Nenhum teste usa banco compartilhado, imagem clínica real, provider externo
com dado real ou teste científico lacrado. Exceção arquitetural ou ampliação do
predicado destrutivo deve ser documentada nestes contratos antes do código.
