# Inventário — música/SFX de cada receita (16 receitas)

> Levantamento de 2026-12-15 (só leitura). Fonte: `clippia recipe <nome>` (YAML **resolvido**,
> herança `extends` já aplicada) de todas as receitas em `app/factories/edit/recipes/**`,
> conferido contra o disco e o catálogo `C:\Users\mathe\Videos\biblioteca\_catalogo\<2chars>\<sha1>.json`.
> `{assets}` = `C:\Users\mathe\Videos\clipping\content\assets` (legado, `core/paths.py:ASSETS_ROOT`).
> Schema real (`recipe-1.schema.json`): blocos `music{enabled,file,fade_s,start_s,volume}`,
> `sfx[]{file,role,at_s,skip_s,volume}` e `broll.swoosh` (+`swoosh_volume`/`swoosh_lead_s`).
> Não há chave `ducking`/`bgm`/`trilha`/`loop`/`duracao` nas receitas: o ducking da trilha é o
> sidechain fixo no código (`graph.py:649-658`, `sidechaincompress threshold=0.02 ratio=10`),
> com `atrim` até a duração final do clipe (sem loop declarado).

**Resumo:** 12 das 16 receitas têm algum som; **4 não têm música nem SFX nenhum**.
O riser é o mesmo arquivo nas 12; só 4 receitas têm `music.file` de fato.

## Tabela completa (resolvida)

| Receita | Música/SFX | Arquivo | Papel | Volume / at / skip | Existe? | Licença / fonte |
|---|---|---|---|---|---|---|
| `podcasts/cheio` | — (`sfx: []`, sem `music`) | — | — | — | — | — |
| `podcasts/cheio/gancho` | `music` (sem `file`) | **sem arquivo declarado** | fundo contínuo (não toca: `render.py:861` exige `enabled`+`file`; só tocaria com `music.file` no spec) | vol 0,18; start 0; fade 1,5 | **AUSENTE (não declarado)** | sem registro |
| `podcasts/cheio/gancho` | `sfx` riser | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | **existe** (`content/assets/sons/riser/…`) | `free`; Pixabay (inferido pelo nome; confirmar); `ai_generated:false`; 5,068 s (sidecar `d34542a3…`) |
| `podcasts/cheio/gancho` | `broll.swoosh` | `{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3` | sting de entrada de cada b-roll (só com b-roll no spec) | vol 0,7; lead 0,15 s antes do b-roll (`render.py:854`) | **AUSENTE** — nem em `content/assets/sons/whoosh/` (pasta não existe) nem na biblioteca; sidecar `688588ee…` diz `missing:false` (stale) | `free`; Pixabay (inferido pelo nome; confirmar); `ai_generated:false`; 0,575 s |
| `podcasts/cheio/limpa` | `music` | `C:/Users/mathe/Music/Musiques/Musiques générales/j cole - she knows (slowed + reverb + bass).mp3` | fundo contínuo sob a voz, ducking sidechain, fade in/out 1,5 s, sem loop | vol 0,22; start 0 (offset na faixa) | **existe** | sem registro (sha1 `26fc4953…` sem sidecar no catálogo) |
| `podcasts/cheio/limpa` | `sfx` riser | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/cheio/limpa` | `broll.swoosh` | `{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3` | sting de entrada do b-roll | vol 0,7; lead 0,15 s | **AUSENTE** (idem acima) | `free`; Pixabay (inferido); `ai_generated:false`; 0,575 s |
| `podcasts/cheio/limpa-hasta` | `music` | `C:/Users/mathe/Music/Music for Shorts/Songs/Songs/hasta.mp3` | fundo contínuo c/ ducking, sem loop | vol 0,20; start 0; fade 1,5 | **existe** | sem registro (sha1 `a4883a30…` sem sidecar) |
| `podcasts/cheio/limpa-hasta` | `sfx` riser | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/cheio/limpa-hasta` | `broll.swoosh` | `{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3` | sting de entrada do b-roll | vol 0,7; lead 0,15 s | **AUSENTE** (idem acima) | `free`; Pixabay (inferido); `ai_generated:false`; 0,575 s |
| `podcasts/cheio/titulo` | — (`sfx: []` herdado de `cheio`) | — | — | — | — | — |
| `podcasts/dividido` | `sfx` riser (espelhado no `steps[]` legado `add_sfx`) | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/dividido/cartoes` | `sfx` riser (herdado) | idem | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | idem |
| `podcasts/dividido/papel` | `sfx` riser (herdado; `steps[]` removido no resolvido) | idem | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | idem |
| `podcasts/dividido/video` | `sfx` riser (herdado) | idem | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | idem |
| `podcasts/interludio` | `sfx` riser (espelhado no `steps[]` legado) | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/interludio/cartoes` | `sfx` riser (herdado) | idem | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | idem |
| `podcasts/interludio/simples` | `sfx` riser (herdado) | idem | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | idem |
| `podcasts/janela-elegante` | `music` | `C:/Users/mathe/Music/Music for Shorts/Songs/Songs/Call Me.mp3` | fundo contínuo c/ ducking, sem loop; **entra a partir de 34 s da faixa** (`start_s`) | vol 0,14; start 34; fade 1,5 | **existe** | sem registro (sha1 `60876d47…` sem sidecar) |
| `podcasts/janela-elegante` | `sfx` riser | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | **existe — caso já restaurado, confirmado** (era o `sfx_ausente` do fechamento) | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/janela-elegante` | `broll.swoosh` | `{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3` | sting de entrada do b-roll | vol 0,7; lead 0,15 s | **AUSENTE** (idem acima) | `free`; Pixabay (inferido); `ai_generated:false`; 0,575 s |
| `podcasts/janela-escura` | `music` | `C:/Users/mathe/Music/Music for Shorts/Songs/Songs/Call Me.mp3` | fundo contínuo c/ ducking, sem loop; offset 34 s | vol 0,14; start 34; fade 1,5 | existe | sem registro (sha1 `60876d47…`) |
| `podcasts/janela-escura` | `sfx` riser | `{assets}/sons/riser/u_1pruylktlg-riser-7-130957.mp3` | riser de abertura | vol 0,6; at 0; skip 1,0 | existe | `free`; Pixabay (inferido); `ai_generated:false`; 5,068 s |
| `podcasts/janela-escura` | `broll.swoosh` | `{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3` | sting de entrada do b-roll | vol 0,7; lead 0,15 s | **AUSENTE** (idem acima) | `free`; Pixabay (inferido); `ai_generated:false`; 0,575 s |
| `gaming/gameplay` | — (`sfx: []`, sem `music`) | — | — | — | — | — |
| `gaming/gameplay/emiru` | — (`sfx: []` herdado) | — | — | — | — | — |

## Notas

- **Riser único em tudo:** as 12 receitas com som usam o mesmo
  `u_1pruylktlg-riser-7-130957.mp3` (at 0, skip 1,0, vol 0,6). O caso da `janela-elegante`
  (riser ausente só descoberto no render) está **restaurado e conferido**: arquivo presente
  em `content/assets/sons/riser/`, sidecar `missing:false` batendo com o disco.
- **Swoosh ausente nas 5 que o declaram** (`cheio/gancho`, `cheio/limpa`, `cheio/limpa-hasta`,
  `janela-elegante`, `janela-escura`): `content/assets/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3`
  não existe (pasta `whoosh/` nem existe), nem há arquivo na biblioteca; o sidecar
  `688588ee…` afirma `missing:false` — catálogo stale (mesma classe do P9 do PRD). Só quebra
  render de spec **com b-roll** (`render.py:850-852` resolve o swoosh e dá `SystemExit` se faltar).
- **`cheio/gancho`:** `music.enabled:true` (vol 0,18) **sem `file`** — no resolvido não há faixa;
  sem `music.file` no spec, nenhuma trilha toca (`render.py:861`). Declarado ≠ presente.
- **Trilhas de música declaradas com arquivo (4):** `limpa` (J. Cole slowed, 0,22),
  `limpa-hasta` (`hasta.mp3`, 0,20), `janela-elegante` e `janela-escura` (`Call Me.mp3`, 0,14,
  `start_s:34`). Todos os 3 arquivos absolutos existem; nenhum tem sidecar no catálogo
  (licença/fonte **sem registro** — não inventar). Nenhuma declara loop/duração: toca uma
  passada só, cortada na duração do clipe (`graph.py:650-654`).
- `steps[].add_sfx` em `dividido`/`interludio` e variantes é espelho legado do mesmo riser
  (campo morto, PRD Y4) — contado uma vez só, pelo `sfx` resolvido.
- Fora de música/SFX (não inventariado aqui): `tts_preroll` (voz IA pré-roll) em
  `cheio/limpa` e `cheio/limpa-hasta`.
- **Sem música nenhuma: 4 receitas** — `podcasts/cheio`, `podcasts/cheio/titulo`,
  `gaming/gameplay`, `gaming/gameplay/emiru`.
