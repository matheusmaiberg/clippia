> Fonte original: `app/ARCHITECTURE.md` (seções "Motor de áudio: gritos e reações (`moments/signals.py`, 2026-12-03)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Motor de áudio: gritos e reações (`moments/signals.py`, 2026-12-03)
Detecção **acústica** (não a risada escrita no texto), ligada ao `find` e à evidência do swarm. Lê o wav
16 kHz mono do episódio (`transcricao/audio/<episodio>.wav`) e mede, por janela de ~25 ms, energia (RMS em
dBFS) e taxa de cruzamentos por zero (ZCR). Cada unidade ganha `pico_db` (quanto o pico se ergue acima da
base de fala do PRÓPRIO episódio), `zcr`, `grito`, `reacao` e `excitacao` 0–1. `grito`/`reacao` saem de um
**ranque entre as unidades** (top ~1% / ~5% do pico, com piso absoluto em dB), então funcionam em stream
barulhento e em episódio quieto. É caro em CPU mas roda em segundos por hora de áudio (numpy vetorizado por
soma cumulativa); cache versionado em `<campanha>/.cache/audio_signals/<sha1>.json` (chave = versão + sha1 do
wav + parâmetros + fronteiras das unidades).

- **Por campanha:** bloco `sinais` em `campanha.json` (`ativado`, `peso_reacao`, `gs_db`, `rc_db`...).
  `ativado` é **falso por padrão**: só a campanha que opta muda de comportamento — streams ligam,
  podcast fica só no texto. Emiru liga com `peso_reacao 3.5`.
- **No ranking** (`heuristic.find_moments(signals=...)`): a janela soma `peso_reacao·excitacao` + bônus por
  unidade de reação; categoria vira `reacao` quando a excitação passa de `REACAO_CAT`. Sem `signals` o
  resultado é idêntico ao de antes (goldens seguros).
- **No swarm** (`evidence.tags`): as unidades ganham `{grito}`, `{reacao}` e `{pico +Nd B}`.
- **CLI:** `clippia signals --campaign C --episode EP [--top 20] [--force] [--gs-db] [--rc-db]` gera e
  inspeciona; `clippia find ... [--signals|--no-signals]` (padrão: o que a campanha define).
  O `frame_features` (db/ZCR/tempo por janela) agora mora em `core/audio.py` e é reusado por `core/transcript_health.py`
  (core não pode importar factories).
- **PRD ativo relacionado:** `docs/prds/signals-swarm/prd.md` (sinais acústicos no swarm para seleção de momentos; status no AGENTS raiz / PRD).
