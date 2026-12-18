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

## Contexto pós-transcrição (hook best-effort)
- `transcribe` (`app/factories/transcribe/cli.py`) dispara `_hook_contexto_pos_transcribe` após a transcrição normal (`reason=pos-transcricao`) e após `--repair-gaps --apply` (`reason=pos-repair-gaps`).
- O hook chama `factories.context.context.run_best_effort(...)` para gerar `contexto-<ep>.md` da campanha/episódio. É **best-effort**: exceção vira aviso no log (`[context] aviso ...`) e nunca derruba a transcrição nem o reparo.
