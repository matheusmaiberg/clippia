# Endereços — onde as coisas moram

> **Quem manda é `settings/*.yaml`** (raiz do repo Clippia). Este arquivo é só **ponteiro**: guarda onde olhar e qual é a chave/arquivo dono. Valor concreto de caminho mora no YAML/doc dona — se divergir, vale o YAML. Nenhuma flag de CLI muda diretório de output (para mudar, edita o YAML).
>
> **Antes de abrir/escrever qualquer caminho:** confira aqui; se houver conflito marcado abaixo, pare e confirme a fonte dona antes de gravar.

## Raízes

| Uso | Endereço / ponteiro | Fonte dona | Status |
|---|---|---|---|
| Repo Clippia (código+docs+settings) | `C:\Users\mathe\Videos\clipping` | disco; `AGENTS.md` raiz | VERIFICADO |
| Código (único lar) | `app/` (`run.py`, `cli/`, `core/`, `factories/`, `prompts/`, `tests/`) | `AGENTS.md:13`; `arquitetura/07-arvore-do-app.md` | VERIFICADO |
| Origem única de caminhos | `settings/paths.yaml`, `naming.yaml`, `campaigns.yaml` | `AGENTS.md:15,19`; `06-principios-e-portas.md:27` | VERIFICADO |
| Raiz de saída das campanhas | ver `roots.saida` em `settings/paths.yaml` (hoje `C:/Users/mathe/Videos/Cortes`) | `paths.yaml:7` | VERIFICADO |
| Biblioteca global de assets | ver `roots.biblioteca` (hoje `C:/Users/mathe/Videos/biblioteca`, catálogo `_catalogo/<sha1[:2]>/<sha1>.json`) | `paths.yaml:13`; `16-biblioteca-de-elementos.md` | VERIFICADO |
| Prateleira scraper | `data/campaigns` (relativo ao repo) | `paths.yaml:16` | VERIFICADO |
| Perfil do browser do scraper | `data/browser-profile` | `settings/scraper.yaml:32` | VERIFICADO |
| Legado (somente leitura) | `content/` (`roots.legado`); `content/assets/` nunca recebe escrita do catálogo | `paths.yaml:9,11`; `16-biblioteca:3-7` | VERIFICADO |

## Dentro de uma campanha

Layout vigente: `Cortes/<tipo>/<influenciador>/<campanha>/` (ex.: `podcast/double-coverage/shannon-briggs`). Apelidos de `--campaign` (`shannon-briggs`, `financial-audit`, `puffco`, `jake-paul`…) são sufixo resolvido por `settings/campaigns.yaml` — nunca monte caminho absoluto na mão.

| Uso | Ponteiro | Fonte dona |
|---|---|---|
| Vídeo-fonte (`raw.mp4` download, `edited.mp4` exportado) — **somente leitura** | `<campanha>/bruto/` | `paths.yaml:20`; `naming.yaml:5-6` |
| Clipes gerados (único destino de escrita) | `<campanha>/cortes/C##/<receita>.mp4` (layout novo `{num:03d} {titulo}/` onde aplicável) | `paths.yaml:21`; `naming.yaml:10,15` |
| Transcrição | `<campanha>/transcricao/` | `paths.yaml:22` |
| Documentos da campanha | `<campanha>/documentos/REGRAS.md`, `fontes.yaml`, `moments.md` | `paths.yaml:23`; `naming.yaml:28-30` |
| Estado interno da campanha | `<campanha>/.clippia/` (`runs/`, `cache/`, `cameras/`, `identidade/`, `campanha.json`) — não editar à mão | `paths.yaml:27-33` |
| Cache de render efêmero (TTL 14d) | `<campanha>/.clippia/cache/render/<clipe>/<v>/` | `paths.yaml:35-38`; `14-layout-de-campanhas-vigente.md` |
| Auditoria/erros de clipe | `cortes/C##/_fontes/erros.json`; runs em `<campanha>/.clippia/runs/` | skill `clippia`; `14-layout` |
| Donos de artefato | wrapper `<id>.phase.json`; domínio `moments.json`; durável `_fontes/<v>/` (`clip.json`, `preflight.md`, `saida.json`, `score.json`) | `AGENTS.md:14`; `06-principios:15`; `naming.yaml:22-24` |
| B-roll/Assets | **ver conflito abaixo** — entrada só por `clippia download-asset` | skill `clippia:48`; `AGENTS.md:30` |

## Fora do repo

| Uso | Ponteiro | Fonte dona |
|---|---|---|
| Projetos Concat (referência sempre por **path absoluto** nas tools MCP) | `C:\Users\mathe\Desktop\Concat\<projeto>\` (hoje `DC 002`, `Morhiarty Short 002`); dentro: `project.concat`, `concat.lock`, `media/`, `audio/`, `cache/` | disco; skill `concat` (`projeto-e-lock.md`) |
| Logs do CLI Clippia | `.cache/clippia/<cmd>-<ts>.log` / `.jsonl` (raiz do repo), rolante `ultimas-1000.log` | `13-logger.md`; skill `clippia:23,25` |
| Assets (B-roll) | ver seção Assets abaixo (manifesto por episódio) | skill `clippia:48`; `AGENTS.md:30` |
| Skills globais do usuário | `C:\Users\mathe\.claude\skills\<nome>\SKILL.md` (`clippia`, `concat`, …) | disco |
| Skills do repo | `.claude/skills/<nome>/SKILL.md` (`clip-preflight`, `media-use`, `estudo-de-referencia`…) | disco; `AGENTS.md:28` |
| Segredos IA | `.env` na raiz do repo — **nunca ler/imprimir**; provedor NVIDIA direto qualquer modelo | `AGENTS.md:24`; `06-principios:31` |
| Credenciais (só IDs) | `settings/credentials.yaml` (gitignored; só `item_id`) | `credentials.yaml:1-9` |
| Env global Windows (chaves compartilhadas) | env de usuário / `terminal.integrated.env.windows` em `%APPDATA%\Code\User\settings.json` — usar por referência (`$env:NOME`), nunca echo | `~/.claude/CLAUDE.md`; `16-biblioteca:33-34` |

## Docs donas (ler, não duplicar)

| Tema | Dono |
|---|---|
| Roteador ICM + regras duras | `docs/planejamento/AGENTS.md`; `AGENTS.md` raiz |
| Mapa de arquitetura (NN) | `docs/planejamento/arquitetura/README.md` (01–23) + `00_contexto/mapa-arquitetura.md` |
| Princípios/portas e fontes de config | `arquitetura/06-principios-e-portas.md` |
| Layout vigente / legado | `arquitetura/14-layout-de-campanhas-vigente.md` / `15-layout-legado.md` |
| Biblioteca de elementos | `arquitetura/16-biblioteca-de-elementos.md` |
| Estilo pessoal do Matheus (Concat/densidade) | `docs/clipper/estilo-edicao.md`; estratégia em `retencao-brainrot.md`; índice `docs/clipper/README.md` |
| Estilo de campanha (shelf) | `docs/planejamento/03_estilo/guia-de-estilo.md`, `metas.json`, `titulos-cadeia-de-pensamento.md`, `CONTEXT.md` |
| Fluxo de edição assistida | `docs/planejamento/04_edicao/CONTEXT.md`, `fluxo-edicao-assistida.md`, `processo-replicavel-*.md` |
| PRDs | `docs/prds/` (resumo `prds.resumo.md`) |
| Histórico (fora do caminho vivo) | `docs/planejamento/_archive/`; `_legacy/ARCHITECTURE.md` (só ponteiros) |

## Assets (onde mora; manifesto é a fonte)

| Coisa | Ponteiro | Fonte/status |
|---|---|---|
| Manifesto B-roll por episódio | `<campanha>/assets/<ep>/_manifest/manifesto.json` — `{schema:"episode-assets/2", episode, items:{<sha1-full>: item}}` (item: `file, duration_s, width, height, frames, used_in, url, video_id, title, defaults, visual`…) | skill `clippia:48`; VERIFICADO em `sean-omalley`/`mike-tyson` |
| Arquivo B-roll + frames | `assets/<ep>/broll/<slug>-<sha12>-<start>s.mp4`; `<arquivo>.frames.jpg` no `_manifest/` | VERIFICADO (benavidez 17, sean-omalley 23, mike-tyson 4 arquivos) |
| Referência no `clip.json` | `broll[].file = "asset:<sha12>"` (12 chars do sha1; caminho absoluto também vale); mesmo fonte+trecho já descrito é reusado sem rebaixar | DECLARADO — skill `clippia:48` |
| Entrada | **só por `clippia download-asset`** (grava url/trecho no manifesto e alimenta o catálogo da biblioteca) | `AGENTS.md:30`; yt-dlp direto para `assets/` proibido — o link se perde |
| Regras de uso | ≤2 s na tela; raridade ≥1 a cada 15 s; no beat/nome falado (nome na tela = imagem daquele nome, nunca oponente errado); sem IA (`defaults.ai_generated=false`); texto de tela em inglês | skill `clippia:48,86`; `estilo-edicao.md:34-35` (DECLARADO) |
| Logo fonte | `<campanha>/identidade/logo-*.png` (`logo-alpha.png`, `logo-overlay-1080x1920.png`, variantes por canto) | VERIFICADO no disco |
| Logo derivada | `*.logo.png` repetidos em `cortes/<C##>/_fontes/` e `.clippia/cache/render/` — cópia de render da receita, **não** é a fonte | VERIFICADO |
| SFX do projeto | copiados em `Desktop\Concat\<projeto>\audio\` (`vine-boom.mp3`, `*-impact-*.mp3`…) — sem manifesto, invisível ao `assets-scan` | VERIFICADO no DC 002 |
| Música | biblioteca pessoal do editor, path externo absoluto `C:\Users\mathe\Music\Music for Shorts\Songs\Songs\*.mp3` (`Doja.mp3`, `cocaina.mp3`, `polozhenie guitar.mp3`…), sem manifesto/licença | VERIFICADO referência; volumes DECLARADO em `estilo-edicao.md:14-15` (~0,20/~0,16) |
| Vídeo-fonte / merged | `bruto/raw.mp4` da campanha (externo, somente leitura) / `media/<hash>/merged.mp4` interno ao projeto (derivado do editor, `origin:"processed"`) | VERIFICADO no DC 002 |
| Cache do editor | `cache/` (peaks/wav/proxy/masks) dentro do projeto — estado interno, não é asset de campanha | VERIFICADO |

Uso/gosto (o que escolher, quando): `preferencias.md` + `docs/clipper/estilo-edicao.md` §Áudio e B-roll + `retencao-brainrot.md`. Endereço de escrita em campanha nova: ver conflito B-roll abaixo antes de gravar.

## Efeitos (catálogo é runtime — favoritos são ponteiro)

- **Antes de prometer qualquer efeito:** `effects_list(kind)` / `shapes_list()` read-only na sessão. Não copie o catálogo inteiro pra cá (contagem de 20/12/2026: 47 effects, 57 filters, 28 transitions, 25 audio, 0 generator — muda por build). Parâmetros/defaults vivos: na resposta do `effects_list`. Favoritos com parâmetros: `efeitos.md` (dono único; aqui é só ponteiro).
- **Favoritos já verificados em runtime (ids curtos; técnica/decisão em `efeitos.md`):**
  - effect (embutível no clipe): `concat.beat-pulse`, `concat.beat-shake`, `concat.impact`, `concat.zoom-pulse`, `concat.shake`, `concat.prism-shake`, `concat.flicker`, `concat.flash`, `concat.glow`, `concat.halation`, `concat.chromatic-aberration`, `concat.strobe`, `concat.old-film`, `concat.film-grain`, `concat.vhs-tracking`, `concat.motion-blur`
  - filter (clipe/bin): `concat.adjust` (look escurecido — ver `efeitos.md`), `concat.film`, `concat.super-8` (preset fechado, sem knobs), `concat.vhs`
  - transition (junção): `concat.zoom-transition` (Zoom), `concat.zoom-blur-transition` (Zoom Blur), `concat.flash-transition` (Flash), `concat.light-leak-flash` (Light Leak Flash), `concat.blur-dissolve` (Blur Dissolve), `concat.fade-black` (Fade to Black), `concat.glitch-transition` (Glitch), `concat.film-burn` (Film Burn) — nomes de exibição entre parênteses
  - shapes (`shapes_list`, 15): `square, circle, triangle, parallelogram, trapezoid, polygon, star, heart, line, arrow, rounded, pill, pentagon, ring, double-arrow`
- **Onde já funcionou (DECLARADO, dono único `estilo-edicao.md:14-16`):** Guacamole `tl15` (Prism Shake no golpe, Motion Blur+Impact no pico, Old Film só com B-roll), Aposentadoria `tl186` (Fade to Black nas bordas), Titanium `tl1378` (Zoom/Blur Dissolve/Flash entre beats, Motion Blur no fecho, coração no fim). Contagens por grep no `project.concat` são do bin inteiro, sem atribuição por timeline/tempo.
- **Decisão de colocação:** contínuo/beat/zoom = embutido no clipe em **`videoEffects`** (effect **e** filter de imagem) + keyframe; `filters` é **áudio**; layer curta só cobrindo vários cortes num trecho (ex.: Flash 0,18 s sobre 2 clipes). Detalhe e tabela campo×canal: `efeitos.md`.

## Conflitos e lacunas conhecidas (não inventar endereço)

1. **B-roll tem duas descrições vivas:** `paths.yaml:24`/`naming.yaml:12-13` apontam `cortes/<id>/assets/`; a skill `clippia:48` + `AGENTS.md:30` falam `assets/<episódio>/_manifest/manifesto.json` (sem sidecar `.meta.json`). **Vigente para uso: manifesto por episódio via `download-asset`.** Antes de escrever B-roll novo, confirme no código/settings da tarefa.
2. **Skill `clippia` desatualizada num trecho:** diz `Cortes\<influenciador>\<campanha>` (falta `<tipo>`). Vigente: `<tipo>/<influenciador>/<campanha>` (`paths.yaml`). Corrigir a skill, nunca o YAML por causa disso.
3. **`referencias/<slug>/` declarado sem dono confirmado** na raiz do repo (não existe lá; provável dentro da campanha/`.clippia/`). Não crie caminho novo — pergunte/mapeie antes de usar.
4. **Resíduo legado citado no caminho vivo:** `<campanha>/runs/` antigo e `.clippia/` na raiz do repo existem, mas o dono declarado é `<campanha>/.clippia/`. Não edite à mão; não grave estado no lugar velho.
5. **Leia com ceticismo:** `04_edicao/CONTEXT.md` tem trechos pré-2026-12-04 (`Campanhas/.../raw/`, sidecar) superados por `paths.yaml` + skill `clippia` atual.
6. **`jake-paul` sem manifesto (VERIFICADO):** os B-rolls centrais do DC 002 (`metal-jaw-*`, `tyson-in-hell-*`, `broll-joshua.mp4`) vivem soltos em `assets/001 Frank Sanchez…\` — sem `broll/`, sem `_manifest/`, sem `asset:<sha12>`; procedência `download-asset` não verificável. Arquivo longo exige trim ≤2 s na edição, não no arquivo.
7. **Sidecar × skill (VERIFICADO × DECLARADO):** a skill `clippia:48` diz “não existe sidecar `.meta.json`”, mas `benavidez` (migrado 2026-12-08) mantém `.meta.json` por arquivo (`schema:"video-meta/1"`, com url/defaults/visual) e manifesto sem esses campos inline. Episódios novos (sean/mike) seguem a skill.
8. **Órfãos legados (VERIFICADO):** `cortes/assets/_manifest/` e `cortes/001…/_fontes/_nao-classificados/assets/_manifest/` com `.frames.jpg`/`.meta.json` sem mídia irmã (a mídia migrou para `assets/<ep>/broll/`); duplicata `broll-sanchez.mp4` == `broll-sanchez-2.mp4`.
9. **Música/SFX fora do sistema de assets (VERIFICADO):** músicas são paths absolutos externos sem manifesto/licença; SFX moram só em `audio/` do projeto, invisíveis ao `assets-scan`. Nada disso aparece em `assets/<ep>/` da campanha.
10. **Projeto fechado limita o mapa (VERIFICADO):** com o DC 002 fechado, `timeline_read` dá `notOpen`; efeitos por timeline/tempo do Titanium seguem DECLARADO (`estilo-edicao.md:16`), não re-verificados ao vivo.

## Manutenção

- Quem muda `settings/*.yaml` atualiza **este arquivo na mesma tarefa** (mesmo espírito do histórico em `preferencias.md`).
- Entrada nova = ponteiro (`arquivo:linha`/chave) + status VERIFICADO/DECLARADO. Valor concreto só no YAML/doc dona — aqui não se congela caminho que pode mudar.
- Removido/substituído: risque a linha e registre no histórico abaixo, não apague em silêncio.

## Histórico

- 20/12/2026 — Criado a partir do mapa de endereços do repo (settings + docs donas). B-roll registrado como conflito aberto (manifesto por episódio prevalece para uso).
- 20/12/2026 — Seção Assets/Efeitos expandida do mapa de assets/efeitos (manifesto `episode-assets/2`, `asset:<sha12>`, onde mora cada tipo no DC 002, favoritos verificados por `effects_list`/`shapes_list`, shapes 15). Conflitos novos: `jake-paul` sem manifesto, sidecar do benavidez × skill, órfãos legados, música/SFX fora do manifesto, DC 002 fechado sem leitura ao vivo de timeline.
- 20/12/2026 — Elicitação (Red Team/Critique/Riscos/Pre-mortem/YAGNI): contagens datadas, `concat.adjust` nos favoritos, correção `videoEffects`×`filters` (áudio). Catálogo completo continua só no runtime/`efeitos.md`.
