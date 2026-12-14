> Fonte original: `app/ARCHITECTURE.md` (seções "Nível avançado: `advanced-papel` (HyperFrames + ffmpeg; implementado em 2026-11-30 a partir de `docs/planejamento/07_avancado/plano-avancado-clipe.md`)", "Receita `split-video` (vídeo externo embaixo; oficializada em 2026-11-30 a partir do split-c do C22)" e "Receita `gaming/split-uefn` v3 (Fortnite Creative/UEFN, 2026-12-03)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Nível avançado: `advanced-papel` (HyperFrames + ffmpeg; implementado em 2026-11-30 a partir de `docs/planejamento/07_avancado/plano-avancado-clipe.md`)
Receita `podcasts/advanced-papel` (`layout.type = split-stage`, `overlay.engine = hyperframes`). Provado no C23 (`cuts/C23/advanced-papel-a.mp4` no legado `content/`, 27,9 s, 838 quadros). LAB: não postar até a Reach responder sobre a regra 11.
- **Fluxo:** `clip.json` ganha `visual_plan` (50 itens, ver `plano-avancado-clipe.beats.json`) -> `advanced.resolve` (âncoras `say` das palavras alinhadas + Timeline -> t_in/t_out/t_land em segundos do vídeo FINAL, quadro de 30 fps)
  -> `advanced.build_html` (um HyperFrames 1080x1920 transparente: mesa de papel só na metade de baixo + elementos) -> `hf render --format webm` (alfa) -> `graph.build(overlay=...)` compõe abaixo da marca d'água/legenda e antes do loudnorm.
- **Base de tempo:** o `[bg]` da linha pré-aceleração passa a `fps=30/1,15` e o overlay entra com `setpts=(PTS-STARTPTS)*1,15`: cada quadro do overlay vira exatamente 1 quadro de saída (a fonte é 24 fps). Sem `overlay`, `graph.build` é byte-idêntico (goldens `standard` e `c14_split_cards`).
- **Módulos:** `advanced.py` (resolve/validate/build_html/bake_sprite/run), `motion/elements.py` (ex-hf_elements; 22 geradores puros: mesa, folha rasgada, letras de resgate, etiqueta, risco, carimbo, fichas, fita, régua, marcador, contador, alianças, sol meio-tom, mar, skyline, palmeira, notas, jato, seta, recorte meio-tom, rasgo, cartão),
  `sfx_bus.py` (10 sons sintetizados por DSP do ffmpeg + bus único), `motion/styles/papel-meio-tom/style.json` + `motion/styles/_vendor/gsap.min.js`. Render: `HYPERFRAMES_NO_TELEMETRY=1`, sem rede (GSAP e fontes locais), sem `usage/events`.
- **Guardas:** `advanced.validate` (marca/IA/japonês nos textos, pessoa real só desliza, <= 60 itens), `preflight.advanced_findings` (`elemento_cobre_rosto` > 0,5 s, `cobre_marca_dagua`, `podcast_visivel_min` < 60%; caixas de rosto em `cameras.json`), `clip-score` lê `<rn>.motion.json` para o ritmo visual. `check` do HyperFrames: lint/runtime reprovam; avisos de layout (sobreposição é a linguagem da colagem) só contam.
- **Fallback:** motor falhou -> sai com palco liso (`nivel_entregue: N2-palco-liso` em `<rn>.overlay.json`); o controle do A/B é `split-cards-a` do mesmo corte (`cuts/C23/split-cards-a.mp4`, legado).
- **Medido (C23):** overlay 195 s de render (7x o tempo real) + check ~60 s + ffmpeg 18 s = ~3,8 min por clipe; webm 4,4 MB; -15,1 LUFS, pico -1,5 dBTP; intervalo visual máximo 2,2 s; podcast visível 99%.
- **Diferenças para o plano do Opus (honesto):** UMA camada de overlay (mesa + elementos no mesmo WebM, em vez de `under` mp4 + `over` webm); modos `full` e `card` do podcast NÃO implementados (podcast sempre em split; `moldura_card` e o carimbo em tela cheia viraram palco); `camera_mesa` simplificada (whip/saída/pan/pull-back como transição de cena);
  sem `style-check`, `storyboard` CLI, `bake` genérico nem `stylepack.validate` (só o `style.json`); sprite do Briggs = meio-tom de um quadro do próprio episódio (pessoa real só desliza). Fontes: Arial Black, Impact, Georgia e Courier do Windows (uso local: decisão do usuário pendente para publicação).

## Receita `split-video` (vídeo externo embaixo; oficializada em 2026-11-30 a partir do split-c do C22)
Saída `split-video-<versão>.mp4` na raiz do clipe (ex.: `split-video-a.mp4`). Receita **autônoma**: `recipes/podcasts/split-video/recipe.json` não herda do `split`
(sem `photo_*`, sem pop, sem hook de texto); só compartilha com ele a metade de cima (`graph._split_top`). Quem muda o `split` de fotos não mexe nela.
Comando: `clippia render --spec cortes/C##/_fontes/clip-<v>.json --recipe podcasts/split-video --version a` (o `clip.json` traz `split_videos`).

**Contrato `split_videos/1` (no clip.json):**
```
"split_videos": {
  "source": {"file": "externos/<pasta>/luta.mp4",            # relativo à campanha ou absoluto
             "rights": "third-party" | "licensed" | "own",     # só licensed/own silenciam o aviso de direitos
             "credit": "texto que vai ao .md",
             "logo_boxes": [{"nome": "selo HBO", "box": [x0,y0,x1,y1]}]},   # em pixels da FONTE
  "items": [ {"src_start": 132.0,          # segundos na fonte (corte exato, recodifica)
              "crop": [w, h, x, y],          # pixels da fonte; proporção 1080:960 (±3%)
              "say": "frase falada",          # entra 0,1 s antes da 1ª palavra; o 1º item não tem say e começa em 0 s
              "subject": "briggs", "evidence": "o que o quadro prova", "r9": "ok|revisar|negativo"} ]
}
```
- O trecho dura até o `say` do próximo; a duração na fonte é a da vaga na linha concatenada (a luta acelera junto, 1,15x). Sem áudio da fonte. Corte seco. Trabalha a 60 fps (`work_fps`).
- **Erros duros (SystemExit):** fonte ausente, crop fora da fonte ou sem a proporção da vaga, trecho passa do fim da fonte, `say` não encontrado, `say` fora de ordem, mais de `max_clips` trechos.
- **Pré-voo (`preflight.video_findings`):** ERRO `video_logo_no_crop` (recorte encosta em `logo_boxes`, regra 12), `imagem_negativa` (r9=negativo), `split_comeca_sem_video`, `split_sem_video`.
  AVISO `video_terceiros` (sem licença: Content ID), `video_curto`/`video_longo`, `video_sem_evidencia`, `video_r9_nao_revisado` (r9 diferente de "ok"), `video_ampliado` (> 2x).
- Quem escolhe os trechos hoje é humano/subagente olhando contact sheets (legenda automática da fonte + cortes de cena + energia); a seleção automática ainda não existe. Ver `cuts/C22/_fontes/split-c.como-foi-feito.md` (legado em `content/`).
- Lições do C22: a abertura NÃO pode ser foto nem plano geral (logos de patrocinador e golpes no convidado); a entrada do convidado no ringue (close) funciona; planos de
  corte da TV com selo HBO e Budweiser só passam recortando acima das cinturas.

## Receita `gaming/split-uefn` v3 (Fortnite Creative/UEFN, 2026-12-03)

`recipes/gaming/split-uefn/recipe.json`: canvas 1080×1920 Full HD vertical, `layout.type = split-video`, `video_h = 858`
(webcam 44,7% em cima, jogo 55,3% embaixo). Fonte = 1280×720 (`canvas.source_w`, `framing.src_h`), `zoom.amount = 0`,
`framing.default_cx = 1155`, `anchor_y_src = 320` — crop da webcam medido por template matching do clipe exemplo
(`content/referencias/extraemily-split-titulo/notas-de-estilo.md`). `layout.bottom_crop = [720, 708, 320, 12]` alimenta
`render.auto_split_videos()`: quando o `clip.json` não traz `split_videos`, o próprio render preenche o contrato
`split_videos/1` com o MESMO VOD do clipe (sem vídeo de terceiros, sem direitos, sem áudio da fonte). A colagem manual
com `say` continua valendo para trechos não contíguos — é o que o C02 usa (3 itens, um por trecho).

`overlay.engine = "hyperframes-title"` → `factories/edit/title_overlay.py`, pacote `uefn-title`: projeto HyperFrames
mínimo e transparente, título persistente em 2 linhas (#D0FA58, Arial Black ~60 px, junção do split), renderizado como
WebM com alfa por `advanced.hf()` e-composto em `graph.build`. Cache por `sha1(html + versão do HF)`. Nada de ASS para o
título — `hook` do clip.json continua sendo a entrada de dados (1–2 linhas, 24 caracteres por linha, com nome da criadora).
`captions.enabled = false` por padrão; `overrides.captions.enabled = true` liga a legenda ASS para a variante "com legendas".
Sem logo (`watermark.file = null` + `FilePolicy.marca_dagua == "nenhuma"`) e sem barra de progresso.
