# Gates — TTS pré-roll de áudio no `simple-plus`

**PRD:** `docs/prd/tts-audio-preroll/prd.md`  
**Status:** implementado (v1).  
**Data:** 2026-12-11.

---

## 1. Gates obrigatórios antes de considerar entregue

| # | Gate | Como verificar |
|---|---|---|
| G1 | Testes de schema/receita passam | `python -m unittest app.tests.test_schema app.tests.test_recipe_families app.tests.test_effects_validate_minmax app.tests.test_effects_schemas app.tests.test_achar_recipe` → 41 OK |
| G2 | `clip.json` valida com `preroll` | `clippia validate --spec cortes/.../_fontes/<v>/clip.json` → sem ERRO |
| G3 | Schema `recipe/1` aceita `tts_preroll` | `clippia recipe podcasts/simple/plus` → mostra `tts_preroll` resolvido |
| G4 | Sem `video` → sem `preroll` | Rode `clip` sem `--preroll-video` e com `enabled=false` → `clip.json` não tem `preroll` |
| G5 | `voice_ia=true` trava pré-voo | Pré-voo emite ERRO `preroll_voz_ia`; render só com `--ignore-preflight` |
| G6 | Áudio TTS existe em `transcricao/audio/` | Arquivo `<ep>_tts_preroll_<sha1>.mp3` existe após `clip` com `enabled=true` e sem `voice` |
| G7 | Frase composta automaticamente | `says == "This is what {guest} talked about {topic}."` quando guest+topic informados |
| G8 | `says` explícito vence | `--preroll-says "texto"` sobrescreve a composição automática |

---

## 2. Gates não bloqueadores (avisos)

| # | Gate | Observação |
|---|---|---|
| G9 | Duração do TTS ≤ `dur_s` | O render aplica fade-out em `max(dur_s - 0.15, 0)`; se o MP3 for mais longo, o fim é cortado (confira se é só silêncio) |
| G10 | `voice_ia=false` libera o pré-voo | Se declarar `voice_ia=false`, não dispara `preroll_voz_ia` (uso com cautela — a voz continua sendo TTS) |

---

## 3. Checklist para o outro agente (recriação do C01)

- [ ] `edge_tts` instalado: `python -c "import edge_tts"` sem erro
- [ ] `tts_preroll.enabled = true` na receita **ou** flags `--preroll-*` passadas no `clip`
- [ ] `guest` e `topic` informados (para frase automática) **ou** `--preroll-says` direto
- [ ] `video` informado (senão não há pré-roll)
- [ ] `--render --ignore-preflight` usado na renderização
- [ ] `clip.json` contém `preroll.voice` apontando para um MP3 em `transcricao/audio/`
- [ ] MP4 gerado em `cortes/001 .../simple-plus-a.mp4` (ou versão correspondente)
