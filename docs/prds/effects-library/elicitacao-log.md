# Log de elicitação — Biblioteca de efeitos

**Arquivo:** `docs/prds/effects-library/elicitacao-log.md` (opcional no template de PRD; registra as rodadas para auditoria)

**Data:** 2026-12-07 · **Skill:** `elicitacao` (métodos de `~/.claude/skills/elicitacao/methods.md`)
**Artefato:** a proposta do usuário (`/effects/{video,audio}/<tipo>/<nome>`), as ressalvas já levantadas e o código real em `app/factories/edit/` e `app/factories/motion/`.
**Objetivo:** a IA monta vídeos confiáveis com o mínimo de intervenção humana e escolhe efeito pelo assunto da fala.
Cada rodada registra só o que ela acrescentou às anteriores. Achados: **[V]** verificado no código, **[H]** hipótese.

---

## R0 — Mapeamento (antes dos métodos)

`graphify query` (efeitos × `graph.py` × receitas) e depois leitura dirigida de `graph.py`, `render.py:538-737`, `recipe.py`, `timeline.py`, `sfx_bus.py`, `broll_slots.py`, `broll_lexico.json`, `resolve.py`, `motion/interludes.py` (CATALOG), `motion/catalog/lower_card.py`, `test_render_snapshots.py`, `test_arquitetura.py`, `ARCHITECTURE.md:165-177, 508-572` e `docs/prds/render-declarativo-camadas-prd.md` §1-§4.

O que corrigiu o diagnóstico inicial do agente principal:
- **Confirmado:** `graph.py` mistura layout, zoom, câmera, B-roll, overlay, marca, pops, barra, ASS, velocidade e toda a cadeia de áudio; a ordem só está em docstrings [V].
- **Corrigido:** o "zoom" não é um filtro. É um termo `Z` dentro do `scale` do layout [V `graph.py:119, 284`]. Separar como filtro quebraria o golden e custaria CPU. Daí nasceu o `kind: modifier`.
- **Corrigido:** já existe um padrão de catálogo bom (`motion/catalog`: `META` + `PROOF` + `build` + `check`, id versionado `tipo@1`, documentação para LLM gerada do `META`) [V]. A proposta generaliza esse padrão; não começa do zero.
- **Corrigido:** remocn e `ffmpeg_skill` não estão no caminho de produção (só um teste de paridade importa) [V]. A ressalva "ffmpeg e remocn precisam do MESMO contrato" vale como direção, mas implementar o backend remocn agora seria YAGNI.
- **Novo:** um PRD anterior (`render-declarativo-camadas`) já propôs `recipe.layers` com `z`, sem implementação [V: 0 ocorrências]. Ter `layers` e slots criaria duas fontes de ordem.
- **Novo:** os goldens por receita existem (12), mas a receita nova `plus-hook-first` não tem golden [V `Test-Path = False`].

## R1 — Pre-mortem / Hindsight 20/20 ("seis meses depois, a biblioteca falhou: por quê?")

Histórias de fracasso imaginadas e o "se ao menos..." de cada uma:
1. *"Migramos o B-roll e a 1,15x ele entrava 0,3 s atrasado em todo clipe de split."* Se ao menos o efeito não convertesse tempo. -> **Achado:** a conversão está espalhada (`start*speed` em B-roll e pops, `duration*speed` no zoom, sfx em tempo final) [V]. **Decisão:** `x-tempo` em todo parâmetro de tempo, o motor converte, e um grep-gate proíbe `speed` em `build.py` (GG5).
2. *"O golden quebrou em 9 receitas na primeira fase e alguém rodou `UPDATE_GOLDEN=1` para passar."* Se ao menos soubéssemos que a ordem das entradas difere da ordem do encadeamento. -> **Achado:** a marca d'água é alocada antes das fotos e encadeada depois do overlay [V `graph.py:306, 318, 333`]. **Decisão:** `input_rank` separado de `chain_rank` em `slots.json`, mais a regra GG2 (nenhum golden de receita muda até a F8).
3. *"A IA escolheu `whoosh_medio` e o som simplesmente não tocou; ninguém percebeu por 40 clipes."* -> **Achado:** `build_bus` faz `continue` em nome desconhecido [V `sfx_bus.py:53-54`]. **Decisão:** banco unificado com enum + `fx_som_desconhecido`.
4. *"O clipe da Puffco saiu com B-roll de luta de boxe."* -> **Achado:** léxico global de boxe, `guest="David Benavidez"` por padrão e `" boxing"` em toda busca, chamados sem parâmetro pelo pré-voo [V `broll_slots.py:77, 106`, `helpers.py:59`]. **Decisão:** léxico por campanha; sem arquivo, o detector não roda (G9.1).
5. *"A descrição dizia 'whoosh suave' e o macro tocava a 0 dB."* -> drift. **Decisão:** validação cruzada `semantics` × contrato e hash do proof no lock.

Hindsight, o "se ao menos" principal: **se ao menos a F0 tivesse vindo antes de tudo.** Sem fixtures de estresse (vários B-rolls, speed 1,15, sfx de clipe, muitas câmeras), o "byte-idêntico" só prova o caminho fácil. A F0 entrou como pré-requisito com gate próprio.

## R2 — Red Team vs Blue Team (sobre a proposta "pasta por tipo")

| Ataque (Red) | Defesa (Blue) | Resultado |
|---|---|---|
| "Pasta por tipo não desacopla: o B-roll suave continua precisando saber do swoosh, do layout e do teto de 2 s." | Contrato com `requires`/`conflicts`/`temporal` + macro. | **Aceito.** A pasta só organiza; quem desacopla é o contrato (PRD §7.1). |
| "Modifier é acoplamento disfarçado: o zoom precisa conhecer o `scale` do host." | O host expõe pontos de injeção nomeados (`scale_factor`, `cx`, `chain_suffix`, `overlay_x`); o modifier só produz a expressão. | **Aceito com limite:** a lista de pontos de injeção é fechada e versionada no contrato do host. |
| "Macro vira linguagem de programação." | Só `$param`, `when` por igualdade e `offset_s`. Lógica = atômico com código. | **Aceito** (D6). |
| "Um modelo pequeno não lê 40 `effect.json`." | Índice compacto ≤ 6.000 caracteres + detalhe só dos escolhidos. | **Aceito** (G6.5/G6.6). |
| "Validar tudo antes do render deixa o pré-voo lento." | Validação é pura e em ms; o caro (ffmpeg, HF) não roda. | **Aceito** [H: medir]. |
| "Overlay duplo é raro, não vale um ERRO." | Hoje o vídeo do advanced some sem aviso quando há interlúdios [V `render.py:692/704`]; a IA vai combinar os dois. | **Aceito**; a revisão 1 previa aviso e depois erro, mas a revisão 3 fixou **ERRO imediato** (D14; R10). |
| "O usuário pediu `/effects` na raiz." | Regra dura: todo código em `app/`, e ferramenta nova = factory. | `app/factories/effects/` (respeita a ideia e a regra). |

## R3 — Identify Risks (técnicos que R1/R2 não pegaram)

- **Profundidade de `if` no ffmpeg** com muitas janelas (punch-ins + câmeras) [V comentário `graph.py:25, 65`] -> `expr.step_tree` centralizado (RNF4).
- **Formatação numérica** (`:g`, `.3f`, `.4f` variam por campo) é parte do golden -> `ctx.fmt` legado por campo (RNF5).
- **O volume do swoosh é linear (0,7)**; expor em dB mudaria o texto -> o adaptador de legado preserva o valor linear [H].
- **Catálogo motion mutado em tempo de execução** pelo `interlude_designer` [V] -> registro imutável + overlay (RF1).
- **Cache HF** precisa incluir a versão do efeito [H] (R14).
- **`fortnitecreative` em `post.base_tags` da raiz podcast** [V]: vazamento que não é de efeito, registrado como pergunta.

## R4 — Tree of Thoughts (arquiteturas)

Ramos explorados e avaliados como *sure* / *likely* / *impossible* em relação a O3 (golden byte-idêntico) e O5 (escolha pela IA):
- **A. Pasta + `effect.json` + `build.py`:** O3 *sure* (código reproduz a string); O5 *likely* (descrição como dado). -> **escolhido.**
- **B. DSL JSON de filtros:** O3 *impossible* na prática para `scale=...:eval=frame` com árvores `if` e formatos por campo; O5 *sure*. Ramo podado, mas a ideia de **dado** sobrevive para HyperFrames (`interlude-template/1`, já lintado).
- **C. Entry points:** O3 *sure*; custo de infraestrutura sem benefício num repositório só. Podado.
- **D. Status quo + docs:** O5 *impossible* (nada impede a IA de alucinar). Podado.
- **Sub-ramo de ordem:** (i) `recipe.layers` com `z` [PRD anterior]; (ii) slots com `chain_rank`/`input_rank`/`domain`; (iii) ordem por dependência (topológica). (iii) é *impossible* para golden (ordem estável depende de desempate); (i) resolve só o vídeo; **(ii) escolhido.**
- **Sub-ramo de âncora:** segundos (*impossible*, regra dura), índice numérico de palavra (*likely*, mas caro e o modelo erra contagem), `say` literal (*sure*, já usado), **`unit + word`** (*sure*, barato, usa o ID que o pipeline já tem). Escolhido `unit+word` com `say` aceito.

## R5 — Stakeholder Round Table

| Papel | Contribuição que mudou o desenho | Conflito/sinergia |
|---|---|---|
| Arquiteto | `effects` importa só `core`; `edit` e `motion` importam `effects`; a ponte motion é por `motion_type` (nome), não por import. | Sinergia com o `test_arquitetura` existente. |
| Editor de vídeo | "B-roll suave" é **um** efeito para quem edita, então o macro precisa de nome humano e o pré-voo deve apontar o macro, não o filho (`origin`). Punch-in sob B-roll é erro, não aviso: o baque sem zoom visível parece defeito. | Conflita com o engenheiro (que queria o AVISO do atômico); resolvido por "o mais severo vence". |
| Engenheiro ffmpeg | `input_rank` ≠ `chain_rank`; o modifier não pode criar filtro novo; o punch-in no split tira a otimização de recorte na fonte (`_split_top`) e custa CPU; limite de `if`. | Restringe o editor: o punch-in começa só no layout `standard`. |
| Dev de LLM/agentes | Dois passos (escolha barata, parâmetros só dos escolhidos), enum fechado, candidatos determinísticos, 1 reparo e descarte, replay gravado para teste. `avoid_when` obrigatório: sem ele o modelo põe efeito em tudo. | Sinergia com QA (replay determinístico). |
| QA | Golden por efeito com proof a 1,15x (o caso que quebra), falhas plantadas por código de achado, conjunto de avaliação com cota por campanha e clipes "sem efeito" para medir falso positivo. | Conflita com custo: 60 clipes rotulados exigem tempo do usuário (pergunta 7). |
| Compliance | Léxico por campanha; `x-screen-text` em todo parâmetro que vira texto na tela, passado por `core.compliance`; manifesto com `ia_gerado: false` em todo asset; dúvida se template de animação escrito por IA conta como "IA gerada" (pergunta 5). | Bloqueia o `catalog_ai` no macro de interlúdio até a resposta. |

## R6 — Critique and Refine (sobre o primeiro rascunho deste PRD)

| Versão 1 (rascunho) | Crítica | Versão final |
|---|---|---|
| Efeitos como filtros independentes encadeados | Zoom e transições são expressões dentro de outro filtro; filtro extra quebra o golden | 5 `kind`, com `modifier` e `event` |
| `recipe.layers` + slots | Duas fontes de ordem | Só slots; o PRD declara que substitui o item 4.2 do anterior |
| Âncora por `say` | Modelo pequeno copia frases mal e o `say` ambíguo exige `occurrence` | `unit + word`, com `say` aceito |
| Léxico genérico global "melhorado" | Continua vazando entre campanhas | Por campanha; o genérico é neutro e sem esporte |
| Backend remocn no contrato e no plano | Sem chamador de produção | Contrato aberto, implementação fora |
| F1 começando pelo registro | Sem rede de proteção, o registro não prova nada | F0 de goldens primeiro; loudnorm (o mais simples, já isolado em `_loudnorm_filter`) como primeira migração |
| Swoosh com `gain_db` | O valor legado é linear (0,7) e mudaria o texto | Legado preserva o linear; `gain_db` só em efeito novo |
| Gate de tokens em tokens | Não há tokenizador no projeto | Gate em caracteres (≤ 6.000), com a estimativa de ~1.500 tokens anotada |

## R7 — Challenge from Critical Perspective (YAGNI)

Cortado do escopo, com motivo:
- Backend remocn/Remotion (sem uso; Remotion já rejeitado com medição).
- Base de tempo única (já recusada; o problema real era a conversão espalhada).
- Áudio reordenável (a ordem é semântica).
- Aritmética e condicionais nos macros.
- `--preview` barato, editor visual (ninguém pediu).
- IA gerando efeito ffmpeg (risco sem ganho; a IA escolhe e parametriza).
- Migrar o `visual_plan` do advanced para `effects[]` (funciona, está em LAB; entra depois da F10 se fizer sentido).

## Consolidação (impacto × esforço)

| Problema | Verificado? | Impacto | Esforço | Fase |
|---|---|---|---|---|
| Golden sem estresse e sem `plus-hook-first` | V | G | P | F0 |
| Tempo convertido por efeito | V | G | M | F2-F5 (contrato) |
| Ordem implícita / `input_rank` | V | G | M | F1, F5 |
| Som desconhecido some | V | M | P | F4 |
| Overlay duplo some | V | M | P (bloquear) / M (juntar) | F7 |
| Vazamento de campanha nos gatilhos | V | G | M | F9 |
| Catálogo motion mutável | V | M | P | F8b |
| Falta descrição semântica | V | G | M (texto) | F6, F8b |
| Duas convenções de âncora | V | M | P | F9 |
| Drift descrição × comportamento | H | M | P | F6 |

Decisão final da elicitação (revisão 1): **arquitetura A + slots + 5 kinds + macros sem aritmética + intenção em dois passos com detectores determinísticos por campanha**, migrada por estrangulamento com golden byte-idêntico.

---

# Revisão 2 — respostas do usuário e decisões delegadas (2026-12-07)

Respostas diretas aplicadas sem elicitação:
- `fortnitecreative` na raiz é defeito (gate G0.6).
- Template de animação escrito por IA não é "IA gerada" (D11).
- Os PRDs ficam em `docs/prds/`.

As rodadas abaixo cobrem o que o usuário delegou ou pediu para pensar.

## R8 — Gatilhos por campanha (Red/Blue + Hindsight)

Mapeamento [V]: o léxico nasceu no commit `e069a4e` junto com `broll_slots.py` e `docs/prds/broll-momentos-prd.md`, cujo cabeçalho diz "Campanha de teste: `david-benavidez`". O léxico tem `"convidado": ["benavidez", "david"]`. Logo, o dono é `david-benavidez` (pasta `Cortes\podcast\double-coverage\david-benavidez`, sem apelido em `settings/campaigns.yaml`).

| Red | Blue | Resultado |
|---|---|---|
| "Sem fallback, campanha nova fica sem B-roll sugerido." | As travas de B-roll da receita continuam (o usuário escolhe à mão), e `gatilhos-draft` custa 1 chamada `:free`. | Aceito: sem fallback (o fallback seria o vazamento de hoje com outro nome). |
| "A IA escrever direto em `documentos/` é mais rápido." | `documentos/` é área do usuário e manda sobre tudo (`AGENTS.md` §1). | Rascunho em `.clippia/runs`, aprovação por comando do usuário (mesmo padrão de `campaign init` com `tracking.md`). |
| "Os `examples` do `effect.json` são léxico disfarçado." | Exemplos ensinam o padrão ao LLM e não geram candidato. | Regra explícita: exemplo não é gatilho (G6.3). |
| "`auto_people` é gatilho semântico fora da camada nova." | É recurso de receita já em produção. | Passa a ler `pessoas` da campanha na F9; sem arquivo, AVISO e nenhum pop novo; os congelados ficam. |

Hindsight: *"se ao menos o `guest` não tivesse default"*. O erro do Benavidez em toda campanha veio de um parâmetro opcional com valor de campanha. Regra derivada: nenhum parâmetro de função em `app/` pode ter default com dado de campanha (entra no G9.2).

## R9 — Som desconhecido: AVISO→ERRO (Tree of Thoughts)

| Caminho | Avaliação |
|---|---|
| ERRO imediato | *impossible* sem varredura: clipes antigos com `visual_plan`/`cues` de nomes não mapeados parariam de renderizar sem aviso prévio |
| AVISO para sempre | *impossible*: repete a falha silenciosa com um log a mais |
| Ciclo por tempo (N dias) | *likely*, mas o tempo não prova nada |
| **Ciclo por evidência**: AVISO da F4 até o gate da F7, que só vira ERRO com a varredura de todas as campanhas dando 0 desconhecidos | **sure**: o critério é medido, não esperado |

Decisão D13. Gates G4.3, G4.4 e G7.6.

## R10 — Overlay duplo: bloquear × juntar (Round Table)

- **Engenheiro ffmpeg:** juntar duas páginas HyperFrames de estilos diferentes (papel-meio-tom do `advanced` × interlúdios) pede ordem de camadas entre páginas, cache novo e prova visual nova. Bloquear é uma linha no `recipe.load` e outra no pré-voo.
- **Editor:** nenhum clipe aprovado combina os dois. O caso só aparece quando a IA combina efeitos, e aí é melhor dizer não do que entregar um vídeo sem o overlay.
- **QA:** a varredura das 13 receitas [V] mostra que nenhuma tem `overlay.engine` e `interludes` juntos, então o ERRO não quebra nada e dispensa o ciclo de AVISO.
- **Compliance:** sem impacto.

Decisão D14: ERRO imediato, sem junção; a junção fica como evolução futura, se aparecer caso real.

## R11 — Assets por episódio (Pre-mortem)

"Seis meses depois, a migração de assets deu errado. Por quê?"
1. Um `clip.json` congelado de versão antiga apontava para `cortes/C02/assets/x.mp4` e o re-render quebrou. -> `legado.json` (caminho antigo -> id) + leitor duplo até a P5.
2. O mesmo B-roll da campanha A apareceu na campanha B pela biblioteca global. -> resolução nunca cruza campanha; a global só aceita licença ≠ `campanha`.
3. Duplicata apagada era a única com sidecar revisado. -> junção por sha1 mantém o sidecar mais completo; a cópia vai para `_nao-classificados/`, e apagar exige confirmação separada.
4. Os sons do media-use entraram como livres, mas um era gerado por IA. -> `ia_gerado: null` até a revisão; o `assets-check` já bloqueia o desconhecido.

## R12 — Registro de aprovação (Pre-mortem + Round Table)

Mapeamento [V]: já existem (a) rótulos de **momento** no julgamento cego (`eval/blind.py`, `.clippia/avaliacao/rotulos.jsonl`); (b) postagens no `documentos/tracking.md` (`PlatformPost.status`); (c) erros no `clip-audit` (`runs/erros.jsonl`); (d) aprovação presa ao sha1 no swarm (`swarm_approval/1`, `runner.py:291-306`). Não existe aprovação **de saída**.

Pre-mortem: "a métrica de gatilho deu 0,95 de precisão e os clipes continuaram ruins. Por quê?"
- Mediram a IA nos clipes que a própria IA montou e que o usuário aprovou "pela história". -> conjunto cego separado; peso 0,5 para o positivo implícito; rejeição por motivo não ligado a efeito é excluída.
- A aprovação ficou valendo depois de um re-render. -> presa ao `mp4_sha1` (padrão `swarm_approval`).
- "Postado" e "aprovado" divergiam porque eram gravados em dois lugares. -> postado é derivado do `tracking.md`.
- A IA marcou aprovado para fechar a tarefa. -> só o usuário roda `clip-review`; regra no `AGENTS.md` (com OK); revisão Opus confere (GR.7). **Sem trava técnica**, e isso está registrado como risco R17.

Round Table:
- **Usuário editor:** um comando curto, motivo de lista fechada e nota opcional.
- **Dev de agentes:** rótulo por efeito opcional, `faltou` para medir cobertura.
- **Arquiteto:** arquivo por saída viaja com o clipe, e o índice é derivado e regenerável.
- **QA:** estados fechados (`rascunho` implícito, `aprovado`, `rejeitado`, `desatualizado` derivado, `postado` derivado).

Decisão D16.

## R13 — Layout de clipe (Pre-mortem + Red/Blue + Tree of Thoughts para a ordem)

Mapeamento [V]:
- O `C01` do `david-benavidez` tem 120+ arquivos em `_fontes/`.
- O `C02` tem 8 MP4 na raiz.
- A letra de versão é calculada por receita (`make.py::next_letter`), mas o `clip-<v>.json` é gravado por clipe (`render.py:726`).
- JSONs com caminho absoluto: 69/126 no `david-benavidez` e 207/345 no `Emiru`.
- `c.cortes / cid` aparece em ~12 módulos.
- `shannon-briggs` tem 4 pastas vazias em `Cortes\` e 11 clipes reais em `content/` (legado).
- Os títulos reais têm `:` e `?`.
- Maior caminho atual: 182 caracteres.
- `Videos` não está no OneDrive.

Pre-mortem: "a migração quebrou as pastas do usuário. Por quê?"
1. O Explorer estava aberto na pasta e o rename falhou no meio. -> diário antes de cada operação, rename atômico, parada por clipe, retomada idempotente, rollback (GP3.5, GP3.8).
2. O `clip.json` antigo tinha caminho absoluto para `cortes/C02/assets/...`. -> reescrita controlada só do que aponta para dentro do clipe, com o original guardado (GP3.6).
3. O pré-voo procurava `_fontes/preflight.md` no caminho velho e não achou nada, então o AVISO sumiu. -> porta única e suíte nos dois layouts (GP1.2, GP1.3).
4. Duas receitas com a letra `a` viraram a mesma pasta `a/`. -> letra única por clipe, colisões reatribuídas de forma determinística e `letra_antiga` em `saida.json`.
5. O usuário renomeou a pasta e o sistema a renomeou de volta. -> a pasta congela; o id vem do prefixo.

Red/Blue sobre "renomear quando o título muda":

| Red | Blue | Resultado |
|---|---|---|
| "O nome fica velho se o título mudar." | O título é cosmético; existe `clip-rename` sob pedido. | Congelar vence: rename automático quebra Explorer, `tracking.md` e o rename manual. |
| "ASCII estrito tira acento do título." | Os títulos são em inglês (texto de tela em inglês); o ganho é robustez em subprocesso no Windows. | ASCII estrito [H: risco de página de código não medido]. |

Tree of Thoughts, ordem das fases:
- (a) Efeitos primeiro, caminhos depois: *likely*, mas `review`/`lock`/`asset:id` nasceriam no layout velho e migrariam duas vezes.
- (b) Caminhos primeiro, em fases separadas para assets e layout: *likely*, mas dois estrangulamentos no mesmo código.
- (c) **Uma trilha P (layout + assets) logo depois da F0, com a migração de dados em paralelo à F1-F8:** *sure*.

Decisão D18 (id e título) e D19 (ordem e migração).

## Consolidação da revisão 2

| Problema | Verificado? | Impacto | Esforço | Fase |
|---|---|---|---|---|
| Léxico/convidado/sufixo de campanha no `app/` | V | G | M | F9 |
| `fortnitecreative` na raiz genérica | V | M | P | F0 |
| Som desconhecido some | V | M | P | F4 → F7 |
| Overlay duplo some | V | M | P | F7 (antecipável) |
| Assets duplicados por clipe | V | M | M | P2, P4 |
| Sem registro de aprovação | V | G | M | R1 |
| Pasta de clipe ilegível, letra colidindo, caminho absoluto | V | G | M | P1-P3 |

## Revisão 3 — decisões finais (2026-12-07)

- Layout de clipe **sem hífen**: `cortes/001 Título/` (a revisão 2 usava `001 - Título`); D18 atualizada.
- `effects/sounds.json` **não existe**: sons são assets com manifesto (§7.1/§11); o banco de sons é uma visão do manifesto.
- Documentos consolidados em `docs/prds/effects-library/`; `docs/prd/` não existe mais.
- Trilha P: P1/P2 antes da F1; P3/P4 com dry-run + `--confirm`; P5 só depois de 0 legado + 2 semanas. **P0 não existe** (inventário é read-only e cabe no dry-run).
- Commits: vários semânticos por fase; gate fecha no fim.

---

## Revisão 4 — Fase H0 (2026-12-08)

Decisões da fase H0 (Biblioteca de Efeitos - correções pontuais):

### Q1: `famoso_nao_declarado` = ERRO apenas na primeira menção
**Contexto:** Regra AGENTS.md "famoso nomeado pela primeira vez ganha foto" não deve falhar em silêncio.

**Decisão:** Quando `gatilhos.yaml` existe (parcial) e famoso do registro geral é nomeado mas não está nos gatilhos → **ERRO** `famoso_nao_declarado` (não AVISO). Só na **primeira menção** (rastrear por `clip_id + famous_id`).

**Implementação:** `app/factories/edit/helpers.py:111-113` - finding muda de AVISO para ERRO com mensagem atualizada.

### Q3: Ducking defaults = legacy ms
**Contexto:** Para golden byte-idêntico GG2, os valores legados eram `attack=15:release=450` (ms).

**Decisão:** Defaults no `effect.json`:
- `attack_s: 0.015` (15 ms)
- `release_s: 0.45` (450 ms)
- `duck_db: -9` (threshold ≈ 0.355 linear)

No `build.py`: multiplicar por 1000 para o `sidechaincompress`.

**Implementação:** `app/factories/effects/lib/audio/music/bed-ducked/effect.json` + `build.py` + `graph.py` (remover código legacy após validação).

### Q4: Duração pontual (só `t0`) = `typical_dur_s[0]` / fallback 0.5s
**Contexto:** Efeitos como `video.zoom.punch-in` têm só `t0` (sem `t1`/`dur`). Para detectar sobreposição e calcular pico de overlays, precisamos inferir duração.

**Decisão:** 
- Se efeito tem `semantics.typical_dur_s` (lista), usar `[0]`
- Senão, fallback **0.5s**

**Implementação:** `conflicts.py:_intervalo` + `custo.py:_janela` + `ativos_do_clip` para atômicos.

### Q5: Host resolve `synth:`/`asset:` via `sfx_bus.resolve_sounds_from_manifest`
**Contexto:** O host (`graph.py::_audio_tail`) deve resolver sons antes de chamar `Effect.build`, populando `ctx.assets`.

**Decisão:** Em `_audio_tail`, **antes** do loop `sfx_cues`/`music_bed`, chamar `resolve_sounds_from_manifest` que resolve `synth:<nome>` → WAV em `ASSETS_ROOT/sons/_synth_cache/` e `asset:<sha1>` → arquivo do manifesto; popular `ctx.assets` com mapeamento `sound_id -> caminho_arquivo`; passar para `Effect.build(ctx)`.

**Implementação:** `graph.py:_audio_tail` (linhas ~420-440) + `sfx_bus.py:resolve_sounds_from_manifest`.

---

### Resumo das mudanças H0:

| Etapa | Arquivos | Commit |
|-------|----------|--------|
| 1 | `bed-ducked/{build.py,effect.json}`, `graph.py`, `test_effects_audio.py` | fix: attack/release ms, duck_db threshold, start_s atrim final |
| 1b | `graph.py` (legacy removido) | fix: legacy sidechaincompress removido |
| 1c | `test_effects_audio.py`, `test_effects_audio_graph.py` | test: H0-1/H0-2/H0-3 ducking units e threshold |
| 2 | `conflicts.py` (`ativos_do_clip`), `test_effects_conflitos_ativos.py` | fix: ativos_do_clip usa schema completo + propaga findings |
| 3 | `conflicts.py` (`_casa`, `fonte_unica`), `interlude-ducked/effect.json`, `test_effects_conflitos_ativos.py` | fix: slot V30 exato, min_gap_s controla interlúdios |
| 4 | `conflicts.py` (`_intervalo`), `custo.py` (`_janela`), `test_effects_conflitos_ativos.py`, `test_effects_custo.py` | fix: inferir duração (typical_dur_s/0.5s) para efeitos pontuais |
| 5 | `conflicts.py` (`ativos_do_clip`), `helpers.py`, `test_effects_conflitos_ativos.py` | fix: broll desabilitado não gera fx_punch_sob_broll |
| 6 | `helpers.py` (famoso_nao_declarado → ERRO), `test_edit_pessoas_campanha.py` | fix: famoso_nao_declarado = ERRO na primeira menção |
| 7 | `validate.py` (`validar_x_enum_from`), `effect-1.schema.json`, `test_effects_semantics.py` | fix: validar x-enum-from registry:motion.* |
| 8 | `graph.py` (`_audio_tail` resolve synth), `sfx_bus.py`, `test_effects_audio.py` | fix: synth:thud resolvido em produção |
| 9 | `test_effects_validate_minmax.py` (novo) | test: varredura automática min/maximum |
| 10 | `elicitacao-log.md` (este arquivo) | docs: registra decisões H0 |

**Data:** 2026-12-08 · **Autor:** Implementador (Sonnet) · **Contexto:** Fase H0 da Biblioteca de Efeitos do Clippia

---

## Revisão 5 — fechamento do H0 (2026-12-08)

Decisões tomadas depois das revisões independentes dos ciclos 2 e 3:

### Q6: Propagação de findings de cue/bed fica para o H2
**Contexto:** `_audio_tail` ganhou `_extend_findings` (dedupe por `codigo`) para anexar findings de `cue_out`/`bed_out`. Dois problemas: (a) dedupe por código colapsa dois sons desconhecidos **distintos** em um único achado; (b) nenhum caller de produção passa `findings_out` (`graph.py` chama `_audio_tail` sem a lista), então era fiação morta.

**Decisão:** reverter a fiação (`b20fc17`). O fio real (`build`/`audio_plan` → relatório do render) entra no **H2**, junto com teste de dois sons desconhecidos distintos e chave de identidade do achado (código + assunto), não só código.

### Q7: Varredura min/max cobre só o que tem schema
**Contexto:** A primeira versão do teste era decorativa (`pass` em interlúdios/presets; só olhava `effects[]`, que tem 0 entradas reais). A reescrita (`2787aac`) valida de verdade, com casos sintéticos, mas receitas legadas não têm schema de efeito.

**Decisão:** varrer `effect.json` defaults, `effects[]` reais (quando existirem), bloco `interludes` contra `macro.interlude.ducked` (`max_each_s`/`min_gap_s`/`duck_db`) e presets numericamente (sem schema de efeito). Params fora do schema e valores não numéricos ficam como dívida documentada — não inventar limite.

### Q8: `assertEqual(effect_refs, 0)` era armadilha
**Decisão:** trocado por `assertGreaterEqual` (`ff24d20`); a garantia real é o `self.fail` da varredura. O teste não pode quebrar quando a primeira receita usar `effects[]` legitimamente.

### Q9: `make_overlay` aceita `warnings=None`
**Decisão:** normalizar para lista antes do `extend` (`07e49bd`), com teste. Hoje `advanced.resolve` sempre devolve lista; o guard é defensivo. Risco anotado: `advanced.validate` lê `warnings` antes desse ponto.

**Data:** 2026-12-08 · **Autor:** Orquestrador (decisão do usuário: "pode fazer, o recomendado")
