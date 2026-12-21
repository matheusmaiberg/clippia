> Fonte original: `app/ARCHITECTURE.md` (seções "Saúde da transcrição (`core/transcript_health.py`, 2026-12-07)" e "Reparo das lacunas (`transcribe --repair-gaps`, 2026-12-07)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Saúde da transcrição (`core/transcript_health.py`, 2026-12-07)
Código puro, 0 requisição, rodado por `swarm run` (pré-voo), `clippia status` e `clippia doctor --campaign`.
Documento `transcript_health/1` (cache `.clippia/transcript_health/<episodio>.json`, chave = sha1 da
transcrição+wav+unidades+capítulos):
- **Lacunas:** intervalos ≥ 6 s sem palavra; com o wav, cada lacuna é dividida em `fala_perdida` × `silencio`
  comparando a energia dos frames (25 ms) com a fala transcrita do próprio episódio (≥ 8 dB abaixo = silêncio).
  Pausas < 1 s são fechadas e ilhas curtas de ruído somem; uma lacuna mista vira dois trechos.
- **Repetições:** unidades com razão de tokens únicos < 0,45 (≥ 8 tokens) — o loop do Whisper (`u0129`/`u0133` no Benavidez).
- **Capítulos:** `core.chapters.load` (YouTube/`yt_meta` → `episode_map` → janelas fixas de 120 s) e % de fala por capítulo.
- **Gate:** `erro` se `fala_perdida` ≥ 5 % da duração ou ≥ 1 capítulo (≥ 20 s) com < 40 % de fala; `aviso` acima de 2 %.
  `swarm run` só AVISA (imprime AVISO) e grava o veredito em `run.json.health` (`blocked: false`); nada bloqueia o run (swarm v4); `--ignore-transcript-health` é deprecada e sem efeito.
- **Benavidez (2026-12-07):** 190,5 s em 10 lacunas, todas `fala_perdida` (RMS ≈ −23,4 dBFS da fala), 2 unidades
  alucinadas e 2 capítulos abaixo de 40 % ⇒ ERRO; `clippia status` lista as janelas 334–379, 394–437, 441–456, 528–557.

## Reparo das lacunas (`transcribe --repair-gaps`, 2026-12-07)
`factories/transcribe/repair.py` (schema `transcript_repair/1`, 0 requisição de LLM). Lê as lacunas
`fala_perdida` da saúde, vira janelas com ±5 s de padding **alargadas até cobrir o segmento inteiro que
encostar** (nunca corta segmento ao meio) e funde janelas vizinhas. Cada janela é re-transcrita com
`vad_filter=False`, `condition_on_previous_text=False`, `beam_size=5` e o mesmo `--hotwords`; os segmentos
antigos que tocam a janela saem e os novos entram em ordem (ids renumerados como no `merge_blocks`).
- **Sem `--apply`:** grava só `<ep>.repair.preview.json` e imprime o diff por janela, a recuperação por
  lacuna (≥ 2,3 palavras/s = fala normal) e o gate antes → depois. Nada da transcrição é tocado.
- **Com `--apply`** (só depois do OK do usuário): backup `<ep>.v1.json`, reescreve `.json/.srt/.txt` de forma
  atômica. O estágio `units` se regenera pelo sha1; as fases do swarm refazem pelo `units_sha1`.
- **Benavidez (2026-12-07):** 10 lacunas → 5 janelas (292 s de CPU, medium.en int8); 190,5 s recuperados
  (100 %, mínimo 3,0 palavras/s), gate `erro → ok`, repetições `2 → 0`, fala perdida residual 23,8 s (1,6 %).

## Capítulos do YouTube persistidos + legenda automática provisória (2026-12-19)
- **Capítulos (`yt_meta`)**: o `download-episode` passou a gravar `transcricao/yt_meta.json` logo após baixar — recorte slim do `info.json` do yt-dlp (`core.chapters.slim_meta`/`write_meta`: `id/title/channel/channel_id/uploader/duration/upload_date/view_count/webpage_url/chapters/heatmap`; `heatmap` do info quando presente, senão `[]`). Antes o info era descartado: só o Benavidez tinha o arquivo (manual) e o resto caía no fallback de `core.chapters.load` (YouTube/`yt_meta` → `episode_map` → janelas fixas de 120 s, seção Saúde acima). Consumidores inalterados (`episode_map` hint, `pool`, `metrics`, `evidence`, `moments --exclude-chapter`). Falha ao gravar a meta **não** derruba o download: vira `meta_erro` no retorno + `AVISO` no CLI.
- **Legenda do YouTube (`captions`, provisória)**: `clippia captions --campaign <c> [--episode <e>] [--force]` (`factories/stages/captions.py`; comando **avulso**, como `align` — não é fase em `factories/workflow/fases.json`). Baixa o ASR via yt-dlp `json3` (`en-orig`, fallback `en`) usando a `url:` de `fontes.yaml` (`Fonte.url` em `core/sources.py`) e grava `transcricao/<ep>.yt.json` + `<ep>.yt.txt` no **mesmo schema de palavras do Whisper** (`segments[].words[]{w,s,e}`; segmentos por gap ≥ 0,8 s ou teto de 20 s; marcador `>>` de locutor removido; fim de palavra = início da próxima). É **provisória**: nunca escreve `<ep>.json` (Whisper oficial intacto), cacheia por existência (`--force` rebaixa) e, sem legenda ainda, sai ≠ 0 com mensagem para repetir depois ou usar o `transcribe`.
- **Evidência**: amostra real `sean-omalley` `en-orig` — o `json3` vem sequencial, **sem duplicação rolling**: 10.060 palavras, tempos monotônicos (0 violações). No ep do Jake Paul a legenda ainda não existia nem em T+20 min do upload (checagens às 15:47, 15:51 e 16:02 -03 de 2026-12-19, via `yt-dlp --list-subs` e via o próprio `clippia captions`); capítulos, ao contrário, já vêm completos no `-j` (12 capítulos, 0–2132 s).
- **Uso pretendido (v1 entregue)**: baixar/converter/validar. A integração ao swarm (units/moments provisórios a partir do `.yt`, mapeados por tempo — nunca por uid, que muda ao trocar para o Whisper) é passo seguinte, não ligada no workflow; precisão final de corte continua `align` + Whisper. Motivação medida: o Whisper leva ~26–28 min num episódio de 35–38 min (`medium.en`, 4 threads; `ep001.progress.json` do sean-omalley: 1654 s/2276 s de áudio), então texto aproximado disponível antes disso antecipa a descoberta de moments numa corrida de publicação.

## Contexto pós-transcrição (hook best-effort)
- `transcribe` (`app/factories/transcribe/cli.py`) dispara `_hook_contexto_pos_transcribe` após a transcrição normal (`reason=pos-transcricao`) e após `--repair-gaps --apply` (`reason=pos-repair-gaps`).
- O hook chama `factories.context.context.run_best_effort(...)` para gerar `contexto-<ep>.md` da campanha/episódio. É **best-effort**: exceção vira aviso no log (`[context] aviso ...`) e nunca derruba a transcrição nem o reparo.
