# PRD — Clippia como apoio ao editor (não editor alone)

**Arquivo:** `docs/prds/apoio-ao-editor/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-20
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** Este PRD **não** substitui os PRDs vigentes de coleta/swarm/postagem (eles continuam valendo onde o caminho de apoio os usa). Ele **aposenta como caminho principal** o editor autônomo (`render-declarativo-camadas-prd.md` §motor clip.json+recipe.json → ffmpeg) e **arquiva** os PRDs superados/abandonados listados em §7.5, sem apagar nenhum: move para `docs/prds/_archive/` com ponteiro de 1 linha no resumo. A arquitetura por tema já migrada para `arquitetura/NN-*.md` (mapa em `00_contexto/mapa-arquitetura.md`) **não** muda de lar — só a leitura dos PRDs antigos sai do caminho vivo.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

O Clippia cresceu tentando ser **editor completo**: `clip.json` + `recipe.json` → grafo ffmpeg → render próprio, com camadas, tracking, grade e moldura dentro do motor. Na prática, a edição que retém (legendas brainrot palavra a palavra, cards do Editor, B-roll no beat, lookup escurecido) acontece **à mão no Concat via MCP** — e o caminho da fábrica ficou como segunda via que ninguém quer manter: cada melhoria nova nasce no editor manual e precisa ser reimplementada (ou não) no render.

Resultado: dois editores para manter, PRDs acumulados de frentes que não avançam (contagem de 15/12/2026: ~1,9 MB, 90 arquivos .md em `docs/prds/prds.resumo.md:1`; recálculo na F2) **[V]**, e **18 worktrees** abertos — 3 já podados neste PRD (prunable) e 15 restantes com branch, vários por PRD antigo **[V]** (`git worktree list`, 2026-12-20).

**O que o usuário quer:** o projeto vira **apoio ao editor** — o Clippia cuida de coleta, transcrição, momentos, assets, pré-voo, registro do clipe, postagem e Content Rewards; a edição fina mora no **Concat** (skill global `concat`). O render próprio vira legado opcional (stealth), não caminho principal.

### 1.1 Estado atual

| Peça | Onde mora / como é usada hoje | Evidência |
|---|---|---|
| Coleta/transcrição/momentos | `clippia transcribe/units/swarm/find/words` — caminho vivo e provado | skill `clippia`; `arquitetura/23-manual-operacional-agente.md` |
| Editor autônomo (fábrica) | `factories/edit/` — `clip.json`+`recipe.yaml` → grafo ffmpeg, com receitas (`podcasts/split`, `simple-plus`…) | PRD `render-declarativo-camadas-prd.md`; `arquitetura/19-receitas-podcast-e-regras.md` |
| Edição manual (caminho real) | Concat via MCP, skill global `~/.claude/skills/concat/` (fases 0–6, preferências `matheus-brainrot`, endereços em `references/enderecos.md`) | skill `concat`; C7 Titanium editada 20/12/2026 |
| Registro do clipe manual | MP4 exportado no Concat → pasta `cortes/00# titulo/` + `_fontes/post.yaml` (`post/1`) → `post-send`/`contentrewards-links` | fluxo executado no C007 (20/12/2026) |
| Pós-envio | Postiz (grupo por campanha) + Content Rewards em 30 min | skill `clippia` §Content Rewards |
| PRDs | 32 pastas + 11 arquivos soltos (contagem de 20/12/2026: 108 .md, ~2,1 MB); parte `proposto, aguardando OK` sem fase iniciada | `docs/prds/prds.resumo.md`; `git ls-files docs/prds` |
| Worktrees | 18 registros (3 prunable podados; 15 com branch, incl. `main` em `clipping-cr-nucleo` e 10 por PRD) | `git worktree list --porcelain` (2026-12-20) |
| Skills do editor (fonte) | `.claude/skills/clipper/{clippia,concat}/` no repo; instalação em `~/.claude/skills/<nome>/` via `install.ps1` (dry-run default, `-Check` por hash) | `ls .claude/skills/clipper/`; `-Check` verde (concat 11 arq., clippia 2 arq.) 2026-12-20 |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Dois editores disputando o mesmo clipe: render da fábrica × Concat manual; melhorias não migram entre eles | caminho Concat provado na C7; fábrica segue mantida como via paralela **[V]** |
| P2 | PRDs propostos sem dono/fase viram ruído de leitura (o agente lê estado defasado como se fosse contrato) | `prds.resumo.md` (statuses `proposto, aguardando OK` de 2026-12-07 a 2026-12-15) **[V]** |
| P3 | Worktrees por PRD/branch acumulam: o principal está em `fix/cr-cdp-attach`, branches paralelas crescem sem integração | `git worktree list` (18 → 15 após prune) **[V]** |
| P4 | Sem ponte documentada Concat→Clippia, todo MP4 manual nasce órfão (foi o caso do C007: registro montado à mão) | executado 20/12/2026; hoje documentado só na skill `concat` §Destino do MP4 **[V]** |
| P5 | Regras duras do projeto (bruto só-leitura, settings manda, IA nunca roda gates) vivem em ≥3 cópias (AGENTS raiz, skill clippia, skill concat) e divergem | `AGENTS.md` raiz; skills `clippia`/`concat` **[V]** |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Declarar o Concat (skill `concat`) como caminho principal de edição; o render da fábrica vira legado opcional e congelado | nenhuma receita nova no caminho principal; `arquitetura/19` marcada como legado para clipe novo |
| O2 | Formalizar a ponte Concat→Clippia: MP4 exportado nasce na pasta do clipe (`cortes/00# titulo/` + MP4 na raiz + `_fontes/post.yaml` post/1 completo) | `post-send` e `contentrewards-links` sem passo manual extra |
| O3 | Arquivar PRDs superados/abandonados em `docs/prds/_archive/` (nada apagado), com ponteiro no `prds.resumo.md` | contagem de PRDs vivos cai para o conjunto ativo definido em §7.5 |
| O4 | Ordem de limpeza dos 15 worktrees restantes, um a um, sem tocar em branch com trabalho não mergeado sem confirmação | lista examinada item a item (§7.6); só prunable automático |
| O5 | Manter intactos os contratos que o caminho de apoio usa (transcribe/units/swarm/find, download-asset/manifesto, postiz/contentrewards) | comandos atuais seguem funcionando; testes verdes |

## 3. Não-objetivos (YAGNI explícito)

- **Big-bang:** apagar `factories/edit/` ou as receitas de uma vez (quebraria campanhas em andamento e o `swarm make`). O stealth mantém tudo rodando.
- **Editar código do Clippia para “integrar o Concat”** neste PRD (ex.: comando novo de registro de MP4 externo). A ponte atual é documental + pasta/post.yaml; integração de código é PRD seguinte, se o fluxo se provar em ≥3 clipes.
- **Mover a arquitetura NN** (`arquitetura/01–23`): já está no lar certo (`mapa-arquitetura.md`); este PRD só arquiva PRDs, não re-migra docs por tema.
- **Deletar worktree com branch não mergeada sem confirmação** (regra do usuário, 2026-12-20): só prunable é automático.
- **Apagar qualquer PRD**: arquivar ≠ deletar. `_archive/` é o destino; nada sai do disco.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Matheus (editor) | clipe do bruto ao ar editando à mão no Concat, sem caçar caminho/parâmetro | ser obrigado ao render da fábrica para postar |
| Agente (sessão fria) | mapa único: onde está cada coisa e qual o próximo comando exato | ler PRD arquivado como contrato vivo |
| Campanhas em andamento | comandos atuais intactos durante a transição | quebra de spec/post por reclassificação |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `arquitetura/19-receitas-podcast-e-regras.md` e o roteador ICM ganham nota: caminho principal de edição = Concat (skill `concat`); fábrica/receitas = legado opcional congelado para clipe novo. |
| RF2 | Ponte documentada num lar só (`export.md` da skill `concat` já tem §Destino do MP4; o ICM aponta para lá, sem copiar schema). |
| RF3 | PRDs da lista de §7.5 movidos para `docs/prds/_archive/` (pasta por PRD = subpasta homônima; arquivo solto = arquivo homônimo), com linha-ponteiro “arquivado em <data> pelo PRD apoio-ao-editor” no `prds.resumo.md` e no cabeçalho do original. |
| RF4 | `prds.resumo.md` atualizado: removidos da tabela viva, contagem de KB recalculada, seção “Arquivados” com motivo de 1 linha por PRD. |
| RF5 | Worktrees: prune dos prunable (feito); os 15 restantes examinados um a um com a decisão registrada (manter/mergear/descartar) — **nenhum deletado sem confirmação do usuário**. |
| RF6 | Contratos do caminho de apoio preservados: `transcribe`, `units`, `words`, `swarm run/find`, `download-asset` + manifesto `episode-assets/2`, `post-build/post-check/post-send`, `contentrewards-links`. |

### 5.2 Não funcionais

- Nenhuma flag de CLI muda diretório de output; caminhos só em `settings/*.yaml` (regra dura atual, inalterada).
- `bruto/` e `content/` somente leitura; `.clippia/` só escrito pelo sistema; `documentos/` só por comando explícito (exceto `moments.md` do swarm).
- Fase que move dados do usuário (`Cortes/...`) exige **dry-run que não escreve**, confirmação por sha1 do plano e diário com mapa inverso/rollback (mesmo regime dos PRDs anteriores). Arquivar PRD é mover doc do repo — não toca dados de campanha.
- IA: provedor NVIDIA direto, qualquer modelo NVIDIA; IA devolve IDs (nunca segundos); rascunho exige pré-voo + OK do usuário. A IA nunca roda `clip-review`/`gatilhos-approve`.

## 6. Alternativas e escolha

| Critério | A. Stealth (escolhida) | B. Big-bang no Concat | C. Só limpeza |
|---|---|---|---|
| Quebra campanhas em andamento | Não | Sim | Não |
| Resolve “dois editores” | Sim (um vira legado) | Sim (apaga um) | Não |
| Esforço | P/M (docs + arquivar) | G (código + migração) | P |
| Risco de perda de trabalho | Baixo | Alto (render/receitas fora) | Baixo |
| Reversível | Sim (desarquivar = mover de volta) | Não fácil | Sim |

**Escolha: A (stealth)** — decisão do usuário em 20/12/2026. B cai pelo risco e por tocar campanhas vivas; C cai porque não resolve a disputa de editores, só a bagunça.

## 7. Solução escolhida

### 7.1 Novo papel do Clippia (apoio ao editor)

| Antes (editor alone) | Depois (apoio ao editor) |
|---|---|
| Clippia monta e renderiza o clipe (`clip`+`render`+receita) | Clippia **prepara** (transcribe/units/swarm/momentos/assets) e **fecha** (registro, post, CR) |
| Edição fina = receitas YAML + grafo ffmpeg | Edição fina = **Concat via MCP** (skill `concat`, fases 0–6) |
| `swarm make --render` como caminho feliz | `swarm make` sem render = rascunho/spec; MP4 bom nasce no Concat |

### 7.2 Caminho principal de um clipe (ponta a ponta)

1. **Preparar (Clippia):** `transcribe` → `units` → `swarm run`/`find` → escolher momento (hook→payoff) → pré-voo do rascunho quando houver spec.
2. **Editar (Concat):** abrir projeto, fases 0–6 da skill `concat` (cuts → legendas → B-roll → títulos → efeitos → QA), preferências `matheus-brainrot`.
3. **Registrar (ponte):** export com `output` já no destino — `cortes/00# titulo/<nome da timeline>.mp4` + `_fontes/post.yaml` (`post/1` completo) + regras da campanha (`documentos/REGRAS.md`).
4. **Postar (Clippia):** `post-check` limpo → `post-send --confirm` (plataformas explícitas) → `contentrewards-links` (coletar + `--submit`) dentro de 30 min.
5. **Fechar (Concat):** projeto salvo e fechado, lock liberado (`notOpen` verificado).

### 7.3 O que congela (legado opcional)

- `factories/edit/` + receitas: **sem feature nova**; correções de bug que destravem campanha viva continuam permitidas.
- `swarm make --render`: continua funcionando, mas deixa de ser o caminho recomendado para clipe novo que será editado à mão.
- Nada é removido de disco neste PRD.

### 7.4 Contratos preservados (não tocar)

Transcrição/words, momentos (`moments.md/json`), manifesto de assets por episódio (`episode-assets/2`, `asset:<sha12>`), `post/1` (`post.yaml` fonte, `post.md` derivado), Postiz por grupo (`postiz_groups`/influenciador), Content Rewards (deadline envio+30 min). Gates humanos continuam só no brief e no QA; a IA nunca roda `clip-review`/`gatilhos-approve`.

### 7.5 Arquivamento de PRDs (lista para a fatia de execução)

Critério: PRD **superado** por outro, **implementado e fechado** (fato já mora em `arquitetura/NN`), ou **proposto sem fase iniciada e sem consumidor vivo** no desenho apoio-ao-editor. A decisão final por item é do usuário na fatia F2 do plano — esta lista é a proposta do autor deste PRD:

| PRD | Motivo proposto | Destino |
|---|---|---|
| `render-declarativo-camadas-prd.md` | motor da fábrica reclassificado legado (O1) | `_archive/` |
| `unified-reformulation-prd.md` | reformulação ICM já refletida em `arquitetura/` (mapa F7) | `_archive/` |
| `asset-library-catalog/` | fechado F0–F5 auditado (2026-12-12) | `_archive/` |
| `post-json/` | `post/1` já é o contrato vivo (skill clippia) | `_archive/` |
| `workflow-desacoplado/` | implementado F0–F9 | `_archive/` |
| `scraper-campanhas/` | bootstrap aprovado; fato novo mora em `arquitetura/22` (+ `23` manual) | `_archive/` |
| `effects-library/` | plano/gates de biblioteca de efeitos: consumo hoje é via skill `concat`/`efeitos.md` **[H]** (status declarado: proposto rev. 3) | `_archive/` (salvo decisão contrária do usuário) |
| `swarm-simplificacao/` | em execução: F0–F9 feitas, **F11.1–F11.5 implementadas, F11.6 em curso**; F10 pendente `[V]` (`prds.resumo.md:13`) | manter vivo até F11.6/F10, depois `_archive/` |
| `broll-biblioteca/`, `broll-planejador/`, `broll-integracao/`, `broll-momentos-prd.md` | família broll proposta 2026-12-15, sem fase iniciada declarada **[V]** (cabeçalhos) | `_archive/` um a um, com motivo |
| `campaign-metrics/`, `mascarar-rostos/`, `qualidade-clipes-algoritmo-prd.md`, `swarm-candidatos-v3/` | **livres (0 citações vivas fora de docs/prds/)** **[V]**; swarm-candidatos superado por swarm-simplificacao | `_archive/` primeiro (ordem da F2) |
| `cameras-desacopladas/`, `icm-economia-tokens-prd.md`, `opensource-token-programs/`, `face-tracking-99-plano.md` | propostos sem fase declarada **[V]** (cabeçalhos) | `_archive/` com motivo, após redirecionar citações nomeadas |
| `receitas-yaml-camadas/`, `signals-swarm/` | implementados (PR #24; Fases 1–5) **[V]** (cabeçalhos) | `_archive/` após redirecionar citações |
| `campaign-context/`, `campaign-tracking-prd.md` (+parecer), `face-tracking-prd.md` (v2), `guillaume-dulude-fluxo-01/`, `momentos-emocao-feedback/`, `montagem-ia-momentos/`, `scraper-campanhas/`, `desacoplamento-fundacoes/` | **DECIDIR** (worktree vivo, código existente, plano incompleto ou sem status claro) — não arquivar sem decisão do usuário | manter vivo até decidir |

**Ficam vivos** (não arquivar): os que sustentam o caminho de apoio — `workflow-eficiencia/` (minutos humanos por vídeo), `postagem-cola-automacao/` se ainda for o caminho de postagem, e qualquer PRD com fase em execução declarada pelo usuário na fatia. `_template/` e `_archive/` atuais não se movem.

### 7.6 Worktrees (estado em 2026-12-20)

- **Podados (feito):** `wt-mediaprobe`, `wt-postiz`, `wt-snapshot` (Temp, prunable) — `git worktree prune`.
- **Restantes (15) — examinar um a um, sem deletar sem confirmação:** principal em `fix/cr-cdp-attach`; `clipping-cr-nucleo` em `main`; `feat/campaign-context`, `feat/desacoplamento-ciclo2`, `feat/desacoplamento-fundacoes`, `feat/broll-descoberta`; por PRD: `clipping-prd1/2/3/4/6/8`, `clipping-deadair`, `clipping-orch`, `clipping-docs`. Para cada um: a branch já mergeou? o trabalho continua vivo no desenho apoio-ao-editor? Se não mergeou e não está vivo → confirmar descarte com o usuário antes de `git worktree remove` + apagar branch.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| PRDs vivos na tabela principal do `prds.resumo.md` | ≤ 8 (só os do caminho de apoio) | F2 |
| Worktrees ativos | 1 (principal) + os confirmados vivos | F3 |
| Clipes novos editados no Concat e postados via ponte | 100% dos clipes novos após F1 | F1+ |
| Comandos do caminho de apoio quebrados | 0 (`clippia test` verde) | todas |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Arquivar PRD ainda usado como contrato por agente/código | 4 | 3 | 12 | busca de citações antes do move; redirecionar citações nomeadas antes (roteador ICM, `AGENTS.md:23`, arquitetura); gate = links vivos resolvem, menções históricas aceitas — não “zero citações” | [V] |
| R2 | Deletar worktree com trabalho não mergeado | 5 | 2 | 10 | regra: só prunable automático; demais com confirmação item a item | [V] |
| R3 | Congelar fábrica quebra campanha viva em `swarm make --render` | 3 | 2 | 6 | stealth: nada apagado; bugfix que destrave continua permitido | [V] |
| R4 | Ponte manual (post.yaml à mão) virar fonte de erro de schema | 3 | 3 | 9 | `post-check` obrigatório antes do `post-send`; dono único do schema `post/1` = skill `concat` §Destino do MP4 (`references/export.md`), com ponteiro de lá para a skill `clippia` (não o inverso) | [V] |
| R5 | Divergência continuar entre as 3 cópias de regras duras | 2 | 4 | 8 | P5 **descopado deste PRD** (follow-up declarado): um lar por fato = `AGENTS.md` raiz; skills só apontam — não bloqueia F1–F4 | [V] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Stealth: Concat vira principal, fábrica congela como legado | Big-bang (apagar editor próprio) | risco de quebrar campanhas vivas (§6) |
| D2 | Arquivar = mover para `_archive/`, nada apagado | Deletar PRDs | histórico auditável; reverter = mover de volta |
| D3 | Só prunable automático nos worktrees | Deletar todos de uma vez | branch não mergeada pode ter trabalho vivo |
| D4 | Ponte Concat→Clippia documental neste PRD | Comando novo no Clippia agora | provar fluxo em ≥3 clipes antes de codar (§3) |
| D5 | MP4 nasce já no destino Clippia (`cortes/00# titulo/`) | Staging no projeto Concat | um destino só; MP4 órfão no Desktop foi o defeito P4 |

Decisões D1–D5 tomadas pelo usuário em 20/12/2026 (abordagem stealth; worktrees só prunable; destino do MP4 no Clippia).

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Por que importa | Default proposto |
|---|---|---|---|
| Q1 | `effects-library/` e `swarm-simplificacao/` (F11.6 em curso, F10 pendente) entram no arquivamento agora ou ficam vivos? | decide a lista final de §7.5 | arquivar `effects-library`; `swarm-simplificacao` só após F11.6/F10 |
| Q2 | Os 15 worktrees restantes: quais estão vivos? | sem isso, F3 não anda | examinar um a um com o usuário |
| Q3 | `swarm make --render` ganha aviso de legado no `--help`/docs, ou fica silencioso? | visibilidade da virada | nota no roteador ICM (RF1), sem mudar comando |
