> Fonte original: `app/ARCHITECTURE.md` (seções "Layout padrão da campanha (padronizado em 2026-11-30)" e "Dados fora do app"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Layout padrão da campanha (padronizado em 2026-11-30)
> **LEGADO** (layout de `content/`, só leitura). Vigente: `cortes/C##/` + `.clippia/`, ver "Reorganização de pastas" abaixo e `settings/paths.yaml`.
```
content/<...>/<campanha>/
  raw/            SOMENTE LEITURA
  transcricao/    só transcrição: episodio.json, episodio.aligned.json, .srt, .txt, yt_meta.json, audio/episodio.wav, transcricao.log
  runs/           descoberta: <data>_<método>/moments.json, blind_*/, candidatos_pre.json, registro.jsonl
  avaliacao/      prata.json, rotulos.jsonl, publicados.csv
  cameras/        referências de câmera/anúncio + cameras.json (cx, caixas de logo)
  identidade/     logo e marca d'água
  .cache/         regenerável: stages/ (units), align/, whisper_blocks/  -> pode apagar sem perder nada
  cuts/C##/       <receita>[-<versão>].mp4 e .md na raiz; _fontes/ com o resto
```
- **Versões na raiz:** `standard-a.mp4` e `standard-b.mp4` (ou `split-a/-b`) lado a lado, para assistir e comparar. `--version b` no `clip`/`render`; cada versão tem seu
  `_fontes/clip-<v>.json`. Sem `--version` a versão é a única (`standard.mp4`).
- **Limpeza feita:** `__pycache__`, `transcricao/bench` (benchmark concluído), `transcribe.py` duplicado da raiz, as pastas `_fontes/ab` (superadas pelas versões `-b` na raiz). Movidos:
  caches de dentro de `transcricao/` para `.cache/`, `candidatos_pre.json` para `runs/`, `Images/` -> `identidade/`, `memes/sus.gif` -> `content/assets/_entrada/`.
  `scripts/` foi eliminado no passo 1: `make_clip.py` e `rank_candidates.py` (legado, substituídos pelo app) foram apagados; `transcribe.py`, `cutout.py` e `show_words.py` viraram factories.
- **Alinhamento forçado (`app/run.py align`):** wav2vec2 (torchaudio, CPU, ~4 min no episódio) refina o tempo de cada palavra; o intervalo zero entre palavras caiu de 82% para 0%
  e as pausas >= 60 ms foram de 17% para 54%. O `episodio.json` do Whisper não muda (os IDs das unidades dependem dele); `resolve.load_words` usa o alinhado para cortar e legendar.

## Dados fora do app
> **LEGADO** (árvore de `content/`). Vigente: ver "Reorganização de pastas" abaixo.
```
content/assets/           biblioteca global (músicas, sons, gifs, imagens), manifesto.json
content/<...>/<campanha>/
  raw/                    SOMENTE LEITURA (vídeo bruto, .llc)
  transcricao/            episodio.json/.aligned.json/.srt/.txt, yt_meta.json, audio/ (o cache regenerável fica em .cache/)
  runs/<id>/moments.json  saída de cada execução; runs/registro.jsonl; runs/blind_*/
  avaliacao/              prata.json (gabarito), rotulos.jsonl (suas notas; cresce)
  cuts/C  cameras/ (refs + cameras.json)  REGRAS.md
docs/planejamento/        planos
```
