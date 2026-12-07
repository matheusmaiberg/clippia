# CONTEXT.md — Extração de Cuts (01_extracao)

## Inputs
- `bruto/raw.mp4` — vídeo fonte do episódio (só leitura)
- `bruto/edited.mp4` — versão editada (se declarada em `fontes.yaml`)
- `documentos/fontes.yaml` — episódios da campanha: `id`, `arquivo` (raw/edited), `offset_inicio_s`, `offset_fim_s`
- `.clippia/campanha.json` — `falantes`, `speaker_aliases`, `hotwords`, `sinais`, `t_min`, `perfil`
- `.clippia/campanha.json` → `sinais` — configuração de sinais virais (heatmap, loudness, densidade, risada)
- `cameras/cameras.json` — mapeamento de câmeras por episódio (para face_box em interlúdios)

## Processo
1. **Benchmark (2 min áudio)**: comparar medium.en vs small.en; cpu_threads 4 vs 8; com/sem BatchedInferencePipeline; fixar vencedor
2. **Extração de áudio**: `ffmpeg` do mp4 para wav 16 kHz mono em `transcricao/audio/`; raw nunca escrita
3. **Transcrição única (1×)**:
   - faster-whisper, `medium.en`, int8, `beam_size=1`, `vad_filter=True`, `word_timestamps=True`
   - `initial_prompt`/`hotwords` com nomes do episódio (convidado, apresentadores, nomes citados)
   - Fatiar wav em blocos de ~5 min em pontos de silêncio; um JSON por bloco com offset
   - Gravar em `.tmp` + rename atômico; pular blocos prontos ao reexecutar
   - Progresso com % e ETA sobre duração total
   - Saídas: `.json` (fonte da verdade, com palavras), `.srt`, `.txt` em `transcricao/`
4. **Sinais de viral (janela ~10 s)**:
   1. Heatmap YouTube via `yt-dlp` (campo `heatmap`) — sinal mais forte (audiência real)
   2. Loudness por segundo (`ffmpeg ebur128`); picos > mediana + 2 desvios
   3. Densidade de fala (palavras/s) e pausa 0.8–1.5 s seguida de pico
   4. Risada/reação (tokens "(laughs)", picos energia sem fala)
   - Gerar score por janela e juntar vizinhas em candidatos
5. **Seleção pelo LLM**:
   - Entrada: top ~30 candidatos com texto, sinais, contexto; 14 cortes manuais como few-shot
   - Saída: **IDs de segmento** inicial/final, gancho, motivo, nota (nunca segundos)
   - Candidatos sobrepostos a cortes manuais marcados "já cortado"
6. **Snap e padding (no código)**:
   - Início: começo de frase/segmento − 0.15–0.3 s
   - Fim: fim da última palavra + 0.3–0.6 s
   - Ajustar ao silêncio mais próximo (±1 s)
   - Validar: duração 25–60 s (`app/core/contracts.py::DUR_MIN/DUR_MAX`); sem sobrepor cortes manuais; começo/fim em silêncio
7. **Saídas para revisão**:
   - `transcricao/candidatos.md` (ranking, ganchos, tempos, motivos)
   - `transcricao/candidatos.csv` (start, end, label) e/ou `.llc` novo para LosslessCut
   - Gerado fora de `bruto/`; `.llc` original nunca alterado
8. **Cortes finais**: recodificação (corte exato); sem recodificar = só prévia (keyframe)

## Outputs
- `transcricao/*.json` — transcrição completa com palavras (fonte da verdade, schema `units/1`)
- `transcricao/candidatos.md` — ranking validado
- `transcricao/candidatos.csv` / `.llc` — para import no LosslessCut
- `cortes/C##/_fontes/clip-*.json` — spec por clipe (id, start, end, score, motivo, palavras)
- `cortes/C##/_fontes/moments.json` — momentos selecionados (schema `moments/1`)

## Próximas Stages
- **Exportação**: [02_exportacao](../02_exportacao/CONTEXT.md) — pivô JSON → CSV/.llc/OTIO/FCPXML/SRT/draft_content.json
- **Estilo**: [03_estilo](../03_estilo/CONTEXT.md) — estudo referência → guia-de-estilo.md
- **Edição**: [04_edicao](../04_edicao/CONTEXT.md) — 4 passos, recipe.json, preflight.md, clip-audit, clip-score

## Check
- `.json`, `.srt`, `.txt` completos cobrindo 0–fim do episódio
- `candidatos.md` com ≥10 candidatos ranqueados e validados (etapa 6)
- Usuário abre CSV/.llc no LosslessCut → tempos batem com áudio
- `clippia clip-audit --campaign <campanha> --clip C##` → sem ERRO
- Benchmark registrado (modelo, threads, tempo real)