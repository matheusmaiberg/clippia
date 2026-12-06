# CONTEXT.md — Exportação para Editores (02_exportacao)

## Inputs
- `cortes/C##/_fontes/clip-*.json` — specs dos clipes (id, start, end, score, motivo, palavras)
- `cortes/C##/_fontes/moments.json` — momentos selecionados (schema `moments/1`)
- `transcricao/*.json` — transcrição completa com palavras (para legendas SRT/ASS)
- `.clippia/campanha.json` — `marca_dagua`, `hashtags_base`, `checklist`, `t_min`, `perfil`

## Processo
1. **Pivô JSON próprio** (fonte da verdade): `candidatos.json` com schema:
   ```json
   { "id": "m001", "start": 12.3, "end": 45.7, "score": 0.92, "motivo": "...", "palavras": [...] }
   ```
   - EDL/CSV **não** servem de pivô (não carregam palavras, legendas, múltiplas faixas)
2. **LosslessCut (fase 1, recomendado)**:
   - Gerar CSV (start, end, label em segundos) e `.llc` (JSON5) a partir do pivô
   - Importar no LosslessCut 3.70.x; conferir tempos batem com áudio
   - Formatos suportados: CSV, TSV, .llc, EDL, FCPXML/XMEML, OTIO, SRT, CUE, capítulos
   - CLI e HTTP API disponíveis (API recusa requisições de navegador na 3.70.x)
   - Testar direção import/export de cada formato com `.llc` real do usuário
3. **Legendas (fase 2)**:
   - SRT/ASS a partir das palavras do JSON, por clipe
   - ASS para animação karaoke/pop se receita exigir
4. **DaVinci Resolve via OTIO/FCPXML (fase 3)**:
   - Gerar OTIO (OpenTimelineIO) e/ou FCPXML a partir do pivô
   - Import Timeline aceita AAF, EDL (CMX3600), XML (FCP7/FCPXML), DRT, ADL, OTIO
   - Testar decodificação VP9 em MP4 no Resolve grátis; se falhar, gerar proxy H.264 dos trechos
   - Scripting Python: v21.1 moveu para Studio; console Lua interno status não confirmado
5. **Kdenlive (fase 4, opcional)**:
   - `.kdenlive` = MLT XML legível/gerável
   - OTIO via `otio-kdenlive-adapter` — mantenedores dizem instável; bugs abertos; reimplementação prometida 25.04
6. **CapCut (fase 5, maior risco)**:
   - Não há importação XML/FCPXML no CapCut desktop
   - Caminho real: gerar `draft_content.json` (+ `draft_info.json`) na pasta de drafts
   - Criptografia: JianYing 6.0+ (chinês) criptografa; CapCut internacional não (fontes se contradizem)
   - CapCut 10.x rejeita drafts de ferramenta como corrompidos; doc pyCapCut diz 10.8 não é JSON puro
   - Ferramentas: pyCapCut (verificado 8.2.0–9.5.0, estável 0.0.4, exportação final manual no CapCut Windows)
   - **Congelar versão CapCut** (sem auto-update) e testar import de draft mínimo antes de investir

## Outputs
- `cortes/C##/_fontes/losslesscut.csv` — para LosslessCut
- `cortes/C##/_fontes/losslesscut.llc` — para LosslessCut (JSON5)
- `cortes/C##/_fontes/timeline.otio` — para DaVinci Resolve, Kdenlive
- `cortes/C##/_fontes/timeline.fcpxml` — para DaVinci Resolve
- `cortes/C##/_fontes/legendas/*.srt` / `*.ass` — legendas por clipe
- `cortes/C##/_fontes/capcut/draft_content.json` — para CapCut (versão congelada)

## Check (8 riscos validados)
1. **Paths**: arquivos gerados existem nos caminhos esperados
2. **Timecodes**: start/end no pivô batem com CSV/.llc/OTIO/FCPXML/SRT (diff < 1 frame)
3. **Frames**: cortes não caem no meio de palavra; snap validado
4. **Encoding**: VP9 decodifica no editor alvo; senão proxy H.264 gerado
5. **Legendas**: SRT/ASS sincronizam com áudio; ASS anima se receita pedir
6. **Metadados**: `marca_dagua`, `hashtags_base`, `checklist` presentes nos outputs
7. **Versionamento**: `draft_content.json` compatível com versão CapCut congelada
8. **Compatibilidade**: LosslessCut importa CSV/.llc sem erro; Resolve importa OTIO/FCPXML

## Próximas Stages
- **Estilo**: [03_estilo](../03_estilo/CONTEXT.md) — estudo referência → guia-de-estilo.md
- **Edição**: [04_edicao](../04_edicao/CONTEXT.md) — 4 passos, recipe.json, preflight.md, clip-audit, clip-score
- **Interlúdios**: [05_interludios](../05_interludios/CONTEXT.md) — catálogo + tipos integrados via recipe.json