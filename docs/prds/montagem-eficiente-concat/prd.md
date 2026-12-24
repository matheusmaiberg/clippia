# PRD — Montagem eficiente no Concat (achar → montar → revisar em ~5 min)

**Arquivo:** `docs/prds/montagem-eficiente-concat/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-20
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:** Estende `docs/prds/apoio-ao-editor/prd.md` (Concat = caminho principal), `docs/prds/busca-rapida/prd.md` (momento em 1 palavra) e `docs/prds/busca-total/prd.md` (interna+externa). Processo em `.claude/skills/clipper/clippia/referencias/research.md`.

Legenda: **[V]** verificado · **[H]** hipótese.

---

## 1. Problema

Montar um clipe de ~18 s no Concat levou ~30 min de idas e vindas (C8 Opetaia, 20/12/2026): achar o momento com flags longas, abrir/fechar o projeto 4×, ler dump de ~200 mídias por chamada, montar legenda palavra a palavra à mão e validar por `preview_frame` preto que também ocorre na timeline de referência. O resultado tentou copiar exceção (grade da C7) como padrão e ficou ruim.

### 1.1 Estado atual

| Peça | Onde mora | Uso hoje |
|---|---|---|
| Busca de momento | `clippia find/words` (flags `--campaign/--episode/--method`); grep manual nos JSONs | quebra sem `<ep>.json` [V] `FileNotFoundError ep001.json` |
| Leitura de timeline | `tools.concat.timeline_read` via execute | devolve projeto inteiro (~200 mídias) a cada chamada [V] |
| Legendas | `captions_add` + `clip_update` 1 a 1 (12 chamadas) | timing manual com f-string no PowerShell → erro de parser 2× [V] |
| Conferência | `preview_frame` | preto inclusive na C7 a t=1,0s [V]; export+`ffmpeg -ss` prova o arquivo [V] |
| Padrão visual | timelines C1–C7 do DC 002 | scale 1,8 centralizado; C1–C6 sem `videoEffects`; grade só na C7 [V] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Achar momento exige flags longas e JSON por episódio | [V] `clippia find --help`; erro `ep001.json` |
| P2 | Aliases fonéticos escapam da busca literal (“Jara”=Opetaia, “Jayo Batay”) | [V] `ep001.yt.json` 953,3s; `benavidez.json` 589,5s |
| P3 | Leitura de timeline despeja mídia irrelevante; projeto reabre sem necessidade | [V] ~200 itens/chamada; 4× close/open na C8 |
| P4 | Legenda palavra-a-palavra manual, chamada a chamada | [V] 12 `clip_update` + 2 erros de parser |
| P5 | `preview_frame` preto usado como verdade de enquadramento | [V] preto na C7 e na C8; export provou o contrário |
| P6 | Skill prescrevia exceção (grade C7) como padrão; sem default de scale | [V] C1–C6 `videoEffects` vazio; scales 1,8–2,13 |
| P7 | “Leia 1–2 referências” permite cair na exceção (C7) e copiar a grade | [V] elicitação A: 8 timelines, maioria C1–C6 sem efeito |
| P8 | Gate da fase 6 depende de `preview_frame` (infalsificável quando preto) | [V] `fases.md:58` × preto na C7 |
| P9 | Export silencioso da timeline errada (8 sequences; só a ativa) | [V] `export.md:10` sem assert pré-export |
| P10 | Backup de segurança manual e de 1 geração (`project.concat.prev`) | [V] `projeto-e-lock.md` checkpoint manual |
| P11 | Timing da legenda descarta o tempo real da palavra e reparte por caracteres | [V] `leitura-timeline.md:34-35` × `speed 1,13` nos crus |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Achar o momento por **1 palavra** (com aliases) | `clippia find <palavra>` → units/SRT/assets |
| O2 | Montar sem reabrir o projeto e sem dump de mídia | ≤ 3 `timeline_read` filtradas por montagem |
| O3 | Legenda em lote por script reaproveitável | 1 chamada de script → 0 chamadas manuais |
| O4 | Conferir pelo arquivo exportado, nunca só pelo preview | export de conferência + frame ffmpeg |
| O5 | Revisão independente antes de entregar | subagente revisor com checklist de desvios |

## 3. Não-objetivos (YAGNI explícito)

- Não criar editor novo nem trocar o Concat (só processo + atalhos sobre ele).
- Não automatizar publicação (post continua com readback + OK do usuário).
- Não inventar preview confiável: se o MCP não oferece frame fiel, exporta-se.
- Não refazer timelines entregues (C1–C7 ficam como estão).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Editor/agente executor | montar rápido com padrão copiado das referências | decorar flags nem adivinhar enquadramento |
| Revisor independente | ver desvios objetivos antes da entrega | confiar no preview preto |
| Mantenedor da skill | defaults únicos por fato (scale, efeitos, preview) | regra espalhada em 3 arquivos |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Busca de momento por palavra única com aliases fonéticos de nomes próprios (tabela por campanha) e fallback sem `<ep>.json` (cache de units/SRT) — depende de `busca-rapida` |
| RF2 | Leitura enxuta de timeline: projeção filtrada (só `video/text/audio` da timeline ativa, sem dump de `media`) via helper único da skill; 1 `open` + 1 `selectTimeline` por montagem |
| RF3 | Script de legendas: lê JSON de words (`w/s/e`), divide em blocos de 1–3 palavras (keyword abre bloco), aplica `captions_add` + `clip_update` em lote com `wordLooks` do perfil `matheus-brainrot`; tempos já corrigidos por `speed` |
| RF4 | Conferência por export: `export_start` p/ temporário → `ffmpeg -ss <t>` extrai frames em 3 instantes; preview só como atalho, nunca como veredito |
| RF5 | Revisor subagente: checklist (scale 1,8 ou reenquadrado justificado; sem efeito fora do padrão; card/legenda sem estourar; áudio sem gap; arquivo conferido) devolvendo desvios esperado×achado |
| RF6 | Defaults únicos registrados em `preferencias.md` (scale, efeitos, offset do card) com histórico datado — fonte única do gosto |
| RF7 | Referência por **maioria**: confira as timelines entregues (C1–C6 sem efeito); exceção documentada (grade da C7) só com pedido explícito |
| RF8 | Critério de aceite do gate: preto em 2 instantes ⇒ exportar MP4 de conferência (nunca iterar scale); assert nome+id+duração da timeline ativa antes do export |
| RF9 | Backup datado automático como primeiro passo (`Copy-Item project.concat project.concat.bak-AAAA-MM-DD-HHmm`) antes de qualquer edição |
| RF10 | Fase 0 confere pré-requisito de transcrição (`<ep>.json` existe + `words` roda) antes de abrir o Concat; fase 6 registra fases puladas com motivo |
| RF11 | Tempo de legenda usa `start/end` do ASR dentro do bloco quando existirem; reparto por caracteres só como fallback declarado |

### 5.2 Não funcionais

- Camadas `cli → factories → core`; caminhos só em `settings/*.yaml`; `bruto/` somente leitura [V regras do projeto].
- Determinístico no interno; externo (Gemini) nunca inventa timestamp.
- Sem fechar/reabrir o projeto entre fases (freeze = snapshot+save); close só no fim.

## 6. Alternativas e escolha

| Critério (peso) | A: processo+scripts sobre o Concat atual | B: copiar/duplicar timeline como template | C: editor declarativo Clippia próprio |
|---|---|---|---|
| Tempo de entrega (3) | 5 | 4 | 1 |
| Risco de regressão (2) | 5 | 3 | 2 |
| Reuso (2) | 4 | 3 | 4 |
| Esforço (1) | 4 | 2 | 1 |
| **Total** | **37** | 26 | 16 |

**Escolha: A** — atalhos e scripts sobre o MCP atual; B encarece (duplicar 109 tracks) e C recria o que o Concat já faz.

## 7. Solução escolhida

### 7.1 Fluxo alvo (~5 min)

```
find <palavra>            (RF1) 30s
  → open+select (1x)      (RF2) leitura filtrada da referência
  → cuts (sequence/trim)  freeze+save
  → legendas por script   (RF3) 1 execução
  → card Editor + música  padrão da referência
  → export conferência    (RF4) ffmpeg frames 0/50/100%
  → subagente revisor     (RF5) desvios? corrige : entrega
  → close(save) + report  lock liberado
```

### 7.2 Peças

- **Busca**: ver `busca-rapida` (posicional + `--srt`/`--assets`) + tabela de aliases por campanha.
- **Leitura enxuta**: helper documentado em `leitura-timeline.md` retornando só clips da ativa (id/mídia/start/duração/scale/speed/track/text).
- **Legendas**: script versionado na skill (lê words, emite blocos) — substitui montagem manual.
- **Conferência**: export temporário quando `preview_frame` vier preto ou divergir; frame extraído do MP4 é a verdade.
- **Revisão**: subagente separado do executor (ver `research.md` §Revisão por subagente).

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Tempo montar+revisar | ~5 min/clip (hoje ~30 na C8) | 1–3 |
| `timeline_read` por montagem | ≤ 3 filtradas, 0 reaberturas | 1 |
| Chamadas manuais de legenda | 0 (script em lote) | 2 |
| Entregas sem revisão | 0 | 3 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Preview preto mascarar erro real | 4 | 4 | 16 | export+ffmpeg como verdade (RF4) | [V] C7 e C8 |
| R2 | Alias errado fundir nomes distintos | 3 | 2 | 6 | tabela por campanha revisada; conferir no áudio | [H] |
| R3 | Script de legenda divergir do perfil | 3 | 2 | 6 | lê valores de `preferencias.md`; teste em fixture | [H] |
| R4 | Revisor virar gargalo | 2 | 3 | 6 | checklist curto; modo leitura, sem editar | [H] |
| R5 | Exportar a timeline errada (8 sequences) | 4 | 3 | 12 | assert nome+id+duração antes do `export_start` (RF8) | [V] |
| R6 | Perder a última cópia boa em 2 saves ruins | 4 | 2 | 8 | backup datado como passo 0 (RF9) | [V] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Padrão copiado das timelines entregues (1,8, sem efeito) | Inventar por montagem | Evidência C1–C7 [V] |
| D2 | Arquivo exportado é a verdade visual | Confiar no `preview_frame` | Preto inclusive na referência [V] |
| D3 | Revisor independente obrigatório | Auto-revisão do executor | Erros da C8 passaram despercebidos [V] |
| D4 | Scripts sobre o MCP atual | Editor próprio / duplicar timeline | Custo/risco (ver §6) |
| D5 | Maioria das referências vence; exceção só com pedido | Ler 1–2 timelines quaisquer | Evidência C1–C6 × C7 [elicitação A] |
| D6 | Arquivo exportado é a verdade; preview preto = parar | Iterar scale até o preview “parecer certo” | Preto inclusive na C7 [V] |
| D7 | Revisor read-only sobre evidência (projeção+frames) | Auto-revisão / revisor editando junto | Lock único impede edição paralela [V] |

## 11. Perguntas em aberto (de verdade)

- Nenhuma bloqueante. Quais aliases entram na tabela por campanha é dado operacional, registrado em `research.md`.
