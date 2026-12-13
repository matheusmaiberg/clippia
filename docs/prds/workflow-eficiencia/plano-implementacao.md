# Plano de implementação — Eficiência do workflow

**PRD:** `docs/prds/workflow-eficiencia/prd.md` · **Gates:** `docs/prds/workflow-eficiencia/gates.md`

Ordem ajustada pela elicitação: F0 (base) → **F1 (lote + prova visual)** → **F2 (gatilhos fora do caminho)** → **F3 (deduplicação/reúso)** → F4 (cache no-op). F1 vem primeiro porque elimina os ciclos de revisão, que são o maior custo de parede. Quick wins (E1/E2/E3) entram como hotfix junto da F2.

## F0 — base e proteção (sem mudança de comportamento)

- Registrar número de testes atual (`clippia test`).
- Golden do `build_index` atual (formato novo + legado) para comparar depois.
- Medir tempo de 1 render de referência (C003) como baseline.
- **Gate:** G0 da `workflow-desacoplado` aplicado aqui; baseline registrado em `progresso.md`.

## F3 — deduplicação de assets e reúso no formato novo (P1, bug real)

1. `broll_reuse.build_index`: ler `item.visual`/`item.defaults` do manifesto; fallback ao `.meta.json`.
2. `download-asset`: consulta ao manifesto por `video_id` + `start_s` + `dur_s` (tolerância ±0,2 s) antes do `yt-dlp`; só reutiliza com `visual.read_by` preenchido.
3. Lock de escrita no manifesto (serializar gravação) para downloads paralelos.
4. Testes: deduplicação evita download; tolerância de duração; reúso lê formato novo; fallback legado.
- **Gate:** G3. Ganho: ~30–40 s por asset repetido; reúso com tags corretas.

## F2 — gatilhos fora do caminho do clipe (P0) + quick wins

1. `gatilhos-draft --if-needed`: pula quando `gatilhos.yaml` aprovado.
2. Esqueleto determinístico a partir de `fontes.yaml`, `REGRAS.md`, entidades do `episode_map`.
3. IA apenas para lacunas (`broll_eventos`, `stoplist`), com `reasoning: "off"`, sem escalonamento de tokens.
4. Integrar `--if-needed` ao `workflow run`.
5. **Quick wins (hotfix junto):**
   - E1: `gatilhos-approve` com `--run` preenchido automaticamente (run mais recente com `gatilhos.rascunho.yaml`).
   - E2: `workflow status` detecta `units` pronta corretamente (artefato existe e é mais novo que a transcrição).
   - E3: validar provider/modelo/catálogo antes de iniciar o `gatilhos-draft`, com erro acionável.
- **Gate:** G2. Ganho: ~132 s e ~8 mil tokens por campanha, fora do caminho do clipe; elimina o ciclo de 7 tentativas do C003.

## F1 — lote de mudanças + prova visual (P0, maior ganho; etapa do `workflow make`)

1. Etapa de patch no `workflow make` (não comando avulso novo): aplica hook/title/caption_cards/music/broll de uma vez, valida, sem render.
2. `render --contact-sheet`: folha de contato em resolução reduzida, sem loudnorm/encode final.
3. Mudança só de música reutiliza prova visual anterior; mudança que afeta áudio exige preview de áudio ou aviso.
4. Fluxo: 1 patch → 1 pré-voo → 1 prova → 1 render final.
5. `workflow status` mostra etapas puladas por cache/deduplicação.
- **Gate:** G1. Ganho: elimina re-renders intermediários (147 s no C003) e ciclos de revisão.

## F4 — cache retomável no `make_ids` (P1)

1. Reutilizar a chave de hash de `make_one` em `make_ids`.
2. No-op devolve MP4/score existentes; spec alterado sempre gera novo pré-voo.
- **Gate:** G4. Ganho: 20–30 s por reexecução no-op.

## Estimativas

| Fase | Linhas (app, sem testes) | Ganho de máquina |
|---|---|---|
| F1 | ~150 | ~147 s/clipe (C003-like) + ciclos de revisão |
| F2 | ~90 (+30 quick wins) | 132 s + 8 mil tokens por campanha |
| F3 | ~60 | 30–40 s/asset repetido |
| F4 | ~30 | 20–30 s/no-op |
| **Total** | **~360** | **1,5–2,5 min/clipe** |

Franqueza: o maior ganho não é máquina, é eliminar ciclos de conversa/revisão (dezenas de minutos por clipe). As estimativas de `reasoning: "off"` e paralelização precisam de benchmark.

## Perguntas que bloqueiam (do PRD §11)

1. Prova visual reduzida basta, ou precisa preview de vídeo em baixa resolução?
2. Esqueleto de gatilhos com `broll_eventos` vazio ou com sugestões da IA como rascunho?
3. Quick wins (E1/E2/E3) entram nesta PRD ou viram hotfix separado?
