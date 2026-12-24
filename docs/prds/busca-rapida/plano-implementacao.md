# Plano — busca rápida (uma palavra)

**PRD:** `docs/prds/busca-rapida/prd.md` · **Status:** proposto, aguardando OK

## Fases

### F1 — Posicional + fonte units
- `find` aceita `<PALAVRA>` posicional; sem `--campaign` usa campanha ativa; sem `--episode` varre declarados.
- Fonte: `transcricao/<ep>.json` → fallback `.clippia/cache/stages/units/*.json`.
- Verificar: `clippia find Opetaia` na fixture jake-paul retorna u0467-block + hits do David sem flags.

### F2 — Extensões `--srt` e `--assets`
- Varre `transcricao/*.srt`; lê manifesto `assets/<ep>/_manifest/manifesto.json`.
- Verificar: hit com `fonte: srt` e hit com `fonte: asset` aparecem nas fixtures.

### F3 — `download-asset` grava SRT do trecho
- yt-dlp baixa legenda (auto-sub quando disponível); recorte `[start, start+dur]`; grava `<asset>.srt`; campo no manifesto.
- Verificar: asset de teste tem `.srt` ao lado; fonte sem legenda gera aviso e segue o download.

## Rollback
Cada fase é aditiva (posicional novo, flags novas, campo novo no manifesto); reverter = remover o bloco. Nenhum arquivo de usuário é movido/apagado.
