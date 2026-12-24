# Plano — montagem eficiente no Concat

**PRD:** `docs/prds/montagem-eficiente-concat/prd.md` · **Status:** proposto, aguardando OK
**Depende de:** `docs/prds/busca-rapida/prd.md` (F1–F2); estende `apoio-ao-editor`

## Fases

### F1 — Referência + leitura enxuta (P)
- Helper de leitura filtrada documentado em `leitura-timeline.md`; passo 0 "referência primeiro" já gravado na skill (maioria vence; exceção C7).
- Backup datado como primeiro passo de qualquer montagem nova (RF9).
- Verificar: montar 1 clip com ≤3 leituras filtradas e 0 reaberturas.

### F2 — Script de legendas em lote (M)
- Script versionado na skill: words JSON → blocos 1–3 palavras → `captions_add` + `clip_update` com `wordLooks` do perfil.
- Verificar: legenda da C8 reproduzida pelo script (timestamps ±2 frames, keywords vermelhas).

### F3 — Conferência por export + revisor (P)
- Export temporário + frames ffmpeg (0/50/100%) quando preview divergir; checklist do revisor em `research.md`.
- Verificar: montagem passa pelo revisor com lista de desvios vazia ou corrigida.

## Rollback
Aditivo (helper, script, doc). Remover os arquivos volta ao fluxo manual atual; timelines entregues intactas.
