# Endereços — onde as coisas moram

> **Quem manda é `settings/*.yaml`** (raiz do repo Clippia). Este arquivo é só **ponteiro** (chave/arquivo dono + status). Valor concreto mora no YAML/doc dona; divergiu ⇒ vale o YAML. Nenhuma flag de CLI muda diretório de output (para mudar, edita o YAML). Antes de escrever caminho com conflito marcado: pare e confirme a fonte dona.

## Raízes

| Uso | Ponteiro | Fonte dona | Status |
|---|---|---|---|
| Repo Clippia | `C:\Users\mathe\Videos\clipping` | disco; `AGENTS.md` raiz | VERIFICADO |
| Código (único lar) | `app/` (`run.py`, `cli/`, `core/`, `factories/`, `prompts/`, `tests/`) | `AGENTS.md`; `arquitetura/07` | VERIFICADO |
| Origem de caminhos | `settings/paths.yaml`, `naming.yaml`, `campaigns.yaml` | `AGENTS.md`; `arquitetura/06` | VERIFICADO |
| Saída das campanhas | `roots.saida` em `settings/paths.yaml` | `paths.yaml` | VERIFICADO |
| Biblioteca global | `roots.biblioteca` (`C:/Users/mathe/Videos/biblioteca`, catálogo `_catalogo/<sha1[:2]>/<sha1>.json`) | `paths.yaml`; `arquitetura/16` | VERIFICADO |
| Prateleira scraper / perfil browser | `data/campaigns` / `data/browser-profile` | `paths.yaml`; `settings/scraper.yaml` | VERIFICADO |
| Legado (somente leitura) | `content/` (`roots.legado`); `content/assets/` nunca recebe escrita do catálogo | `paths.yaml`; `arquitetura/16` | VERIFICADO |

## Dentro de uma campanha

Layout: `Cortes/<tipo>/<influenciador>/<campanha>/` (ex.: `podcast/double-coverage/shannon-briggs`). Apelidos de `--campaign` são sufixo resolvido por `settings/campaigns.yaml` — nunca monte caminho absoluto na mão.

| Uso | Ponteiro | Fonte dona |
|---|---|---|
| Vídeo-fonte (`raw.mp4` download, `edited.mp4` exportado) — **somente leitura** | `<campanha>/bruto/` | `paths.yaml`; `naming.yaml` |
| Clipes gerados (único destino de escrita) | `<campanha>/cortes/C##/<receita>.mp4` (layout `{num:03d} {titulo}/` onde aplicável) | `paths.yaml`; `naming.yaml` |
| Transcrição | `<campanha>/transcricao/` | `paths.yaml` |
| Documentos | `<campanha>/documentos/REGRAS.md`, `fontes.yaml`, `moments.md` | `paths.yaml`; `naming.yaml` |
| Estado interno | `<campanha>/.clippia/` (`runs/`, `cache/`, `cameras/`, `identidade/`, `campanha.json`) — não editar à mão | `paths.yaml` |
| Cache de render (TTL 14d) | `<campanha>/.clippia/cache/render/<clipe>/<v>/` | `paths.yaml`; `arquitetura/14` |
| Auditoria/erros | `cortes/C##/_fontes/erros.json`; runs em `<campanha>/.clippia/runs/` | skill `clippia`; `arquitetura/14` |
| Donos de artefato | wrapper `<id>.phase.json`; domínio `moments.json`; durável `_fontes/<v>/` (`clip.json`, `preflight.md`, `saida.json`, `score.json`) | `AGENTS.md`; `arquitetura/06`; `naming.yaml` |
| B-roll/Assets | **ver conflito abaixo** — entrada só por `clippia download-asset` | skill `clippia`; `AGENTS.md` |

## Fora do repo

| Uso | Ponteiro | Fonte dona |
|---|---|---|
| Projetos Concat (**path absoluto** nas tools MCP) | `C:\Users\mathe\Desktop\Concat\<projeto>\` (hoje `DC 002`, `Morhiarty Short 002`); dentro: `project.concat`, `concat.lock`, `media/`, `audio/`, `cache/` | disco; skill `concat` |
| Logs do CLI Clippia | `.cache/clippia/<cmd>-<ts>.log` / `.jsonl`, rolante `ultimas-1000.log` | `arquitetura/13`; skill `clippia` |
| Skills globais | `C:\Users\mathe\.claude\skills\<nome>\SKILL.md` | disco |
| Skills do repo | `.claude/skills/<nome>/SKILL.md` | disco; `AGENTS.md` |
| Segredos IA | `.env` na raiz — **nunca ler/imprimir**; NVIDIA direto, qualquer modelo | `AGENTS.md`; `arquitetura/06` |
| Credenciais (só IDs) | `settings/credentials.yaml` (gitignored; só `item_id`) | `credentials.yaml` |
| Env global Windows | env de usuário / `terminal.integrated.env.windows` (`%APPDATA%\Code\User\settings.json`) — usar por referência (`$env:NOME`), nunca echo | `~/.claude/CLAUDE.md`; `arquitetura/16` |

## Docs donas (ler, não duplicar)

| Tema | Dono |
|---|---|
| Roteador ICM + regras duras | `docs/planejamento/AGENTS.md`; `AGENTS.md` raiz |
| Mapa de arquitetura (NN) | `docs/planejamento/arquitetura/README.md` (01–23) + `00_contexto/mapa-arquitetura.md` |
| Princípios/portas e fontes de config | `arquitetura/06-principios-e-portas.md` |
| Layout vigente / legado | `arquitetura/14-layout-de-campanhas-vigente.md` / `15-layout-legado.md` |
| Biblioteca de elementos | `arquitetura/16-biblioteca-de-elementos.md` |
| Estilo pessoal (Concat/densidade) | `docs/clipper/estilo-edicao.md`; estratégia `retencao-brainrot.md`; índice `docs/clipper/README.md` |
| Estilo de campanha (shelf) | `docs/planejamento/03_estilo/guia-de-estilo.md`, `metas.json`, `titulos-cadeia-de-pensamento.md`, `CONTEXT.md` |
| Fluxo de edição assistida | `docs/planejamento/04_edicao/CONTEXT.md`, `fluxo-edicao-assistida.md`, `processo-replicavel-*.md` |
| PRDs | `docs/prds/` (resumo `prds.resumo.md`) |
| Histórico (fora do caminho vivo) | `docs/planejamento/_archive/`; `_legacy/ARCHITECTURE.md` (só ponteiros); conflitos legados desta skill em `docs/clipper/historico-concat-skill.md` |

## Assets (manifesto é a fonte)

| Coisa | Ponteiro | Fonte/status |
|---|---|---|
| Manifesto B-roll por episódio | `<campanha>/assets/<ep>/_manifest/manifesto.json` — `{schema:"episode-assets/2", episode, items:{<sha1-full>: item}}` (item: `file, duration_s, width, height, frames, used_in, url, video_id, title, defaults, visual`…) | skill `clippia`; VERIFICADO |
| Arquivo B-roll + frames | `assets/<ep>/broll/<slug>-<sha12>-<start>s.mp4`; `<arquivo>.frames.jpg` no `_manifest/` | VERIFICADO |
| Referência no `clip.json` | `broll[].file = "asset:<sha12>"` (12 chars do sha1; caminho absoluto também vale); mesmo fonte+trecho já descrito é reusado sem rebaixar | DECLARADO — skill `clippia` |
| Entrada | **só por `clippia download-asset`** (grava url/trecho no manifesto e alimenta o catálogo); yt-dlp direto para `assets/` proibido — o link se perde | `AGENTS.md`; skill `clippia` |
| Regras de uso | ≤2 s na tela; raridade ≥1 a cada 15 s; no beat/nome falado (nome na tela = imagem daquele nome, nunca oponente errado); sem IA (`defaults.ai_generated=false`); texto de tela em inglês | skill `clippia`; `estilo-edicao.md` (DECLARADO) |
| Logo fonte / derivada | `<campanha>/identidade/logo-*.png` (`logo-alpha.png`, `logo-overlay-1080x1920.png`) / `*.logo.png` em `cortes/<C##>/_fontes/` e cache — cópia de render, **não** é a fonte | VERIFICADO |
| SFX / música | SFX só em `Desktop\Concat\<projeto>\audio\` (sem manifesto, invisível ao `assets-scan`); música = path absoluto externo sem manifesto/licença | VERIFICADO |
| Vídeo-fonte / merged / cache do editor | `bruto/raw.mp4` (externo, somente leitura) / `media/<hash>/merged.mp4` interno (`origin:"processed"`) / `cache/` do projeto (peaks/wav/proxy/masks — estado interno, não é asset) | VERIFICADO no DC 002 |

Uso/gosto: `preferencias.md` + `docs/clipper/estilo-edicao.md` §Áudio e B-roll + `retencao-brainrot.md`.

## Efeitos (catálogo é runtime — favoritos são ponteiro)

- **Antes de prometer qualquer efeito:** `effects_list(kind)` / `shapes_list()` read-only na sessão. Não copie o catálogo (contagem muda por build). Parâmetros vivos: na resposta do `effects_list`. Favoritos com parâmetros: `efeitos.md` (dono único).
- **Favoritos verificados (ids curtos):** effect `concat.beat-pulse`, `beat-shake`, `impact`, `zoom-pulse`, `shake`, `prism-shake`, `flicker`, `flash`, `glow`, `halation`, `chromatic-aberration`, `strobe`, `old-film`, `film-grain`, `vhs-tracking`, `motion-blur`; filter `concat.adjust`, `film`, `super-8` (preset fechado), `vhs`; transition `concat.zoom-transition`, `zoom-blur-transition`, `flash-transition`, `light-leak-flash`, `blur-dissolve`, `fade-black`, `glitch-transition`, `film-burn`; shapes (15) `square, circle, triangle, parallelogram, trapezoid, polygon, star, heart, line, arrow, rounded, pill, pentagon, ring, double-arrow`.
- **Onde já funcionou (DECLARADO, dono `estilo-edicao.md`):** Guacamole `tl15`, Aposentadoria `tl186`, Titanium `tl1378` (efeitos/tempos ali). Contagens por grep no `project.concat` são do bin inteiro, sem atribuição por timeline.
- **Colocação:** contínuo/beat/zoom = embutido em **`videoEffects`** + keyframe; `filters` é **áudio**; layer curta só cobrindo vários cortes. Tabela campo×canal: `efeitos.md`.

## Conflitos vivos (não inventar endereço)

1. **B-roll, duas descrições:** `paths.yaml`/`naming.yaml` apontam `cortes/<id>/assets/`; skill `clippia` + `AGENTS.md` falam `assets/<episódio>/_manifest/manifesto.json`. **Vigente para uso: manifesto por episódio via `download-asset`.** Antes de escrever B-roll novo, confirme no código/settings da tarefa.
2. **Skill `clippia` desatualizada num trecho:** diz `Cortes\<influenciador>\<campanha>` (falta `<tipo>`). Vigente: `<tipo>/<influenciador>/<campanha>` (`paths.yaml`). Corrija a skill, nunca o YAML por causa disso.

Lacunas legadas detalhadas (sem dono, órfãos, `jake-paul` sem manifesto, sidecar benavidez, projeto fechado): `docs/clipper/historico-concat-skill.md`.

## Manutenção

Quem muda `settings/*.yaml` atualiza este arquivo na mesma tarefa. Entrada nova = ponteiro (`arquivo:linha`/chave) + VERIFICADO/DECLARADO. Valor concreto só no YAML/doc dona. Removido/substituído: registre em `docs/clipper/historico-concat-skill.md`, não apague em silêncio.
