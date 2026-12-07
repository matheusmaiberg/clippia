# Plano 01 — Extração de cuts (Double Coverage / Shannon Briggs)

Status: **proposto, aguardando OK do usuário**. Nada foi executado além de verificações de leitura.
Revisado por um modelo Opus; as mudanças em relação ao plano inicial estão em "O que mudou".

## Estado verificado
- Vídeo: `Campanhas\podcast\double-coverage\campanhas\shannon-briggs\raw\Shannon Briggs ... Interview.mp4` — 41m19s (2479 s), VP9 + Opus, 537 MB.
- Máquina: i7-1165G7 (4 núcleos / 8 threads), 16 GB, sem GPU dedicada. Python 3.12.10, ffmpeg/ffprobe no PATH.
- faster-whisper 1.2.1 e ctranslate2 4.9.1 instalados. openai-whisper e torch não estão no pip do 3.12 (só resta o cache `.cache\whisper\medium.en.pt`, 1,4 GB, que o faster-whisper não usa).
- Pasta de saída `...\Double Coverage\transcricao` vazia. Existe também um `raw\transcricao` vazio.
- `.llc` (LosslessCut) do usuário: 14 cortes manuais entre 0 e 434 s. O resto (434–2479 s) não tem cortes.

## Objetivo
Achar os trechos virais do episódio e extrair os cuts (início/fim exatos), prontos para revisão no LosslessCut. Exportação para outros editores fica no plano 02.

## O que mudou em relação ao plano inicial
| Antes | Agora | Por quê |
|---|---|---|
| Áudio em 1,3x (atempo) | **Removido** | Economiza ~23% mas degrada texto de fala rápida e nomes próprios, que é o insumo da busca. |
| Duas passadas (busca sem palavras, depois legenda) | **Uma passada a 1,0x com `word_timestamps=True`** | Palavras custam pouco; re-transcrever só o clipe perde contexto e erra nas bordas. Re-transcrever só se a legenda de um clipe sair ruim, com 5–10 s de margem. |
| LLM lê o episódio inteiro | **Pré-ranking por sinais, LLM avalia o top ~30** | Texto sozinho perde energia, risada e timing. |
| LLM devolve segundos | **LLM devolve IDs de segmento** | LLM inventa timestamps. Segundos vêm sempre do JSON do Whisper. |
| "Retomável" implícito | **Blocos de ~5 min cortados em silêncio** | `transcribe()` não retoma sozinho. |

## Etapas

### 0. Benchmark (2 min de áudio, ~5 min de trabalho)
Comparar sobre os mesmos 120 s: medium.en vs small.en; `cpu_threads` 4 vs 8; com e sem `BatchedInferencePipeline`. Fixar o vencedor. Estimativa a confirmar: medium.en int8 entre 0,8x e 1,5x tempo real (25–50 min), menos com batched. É extrapolação, não medição.

### 1. Áudio
`ffmpeg` do mp4 para wav 16 kHz mono em `transcricao\audio\`. Raw nunca é escrita.

### 2. Transcrição
- faster-whisper, `medium.en`, int8, `beam_size=1`, `vad_filter=True` (manter `min_silence` padrão), `word_timestamps=True`.
- `initial_prompt`/`hotwords` com os nomes do episódio (Briggs, Foreman, Tyson, Fury, Joshua, Jake Paul, apresentadores do Double Coverage — confirmar a lista com o usuário).
- Fatiar o wav em blocos de ~5 min em pontos de silêncio; um JSON por bloco com offset; gravar em `.tmp` e renomear; pular blocos prontos ao reexecutar.
- Progresso com % e ETA sobre 2479 s.
- Saídas: `.json` (fonte da verdade, com palavras), `.srt`, `.txt`.
- Scripts em `c:\Users\mathe\Videos\clipping\scripts\`, executados com `py -3.12 -I`. Argumentos: entrada, saída, modelo (preparado para lote).

### 3. Sinais de viral (por janela de ~10 s)
1. Heatmap "mais repetidos" do YouTube via `yt-dlp` (campo `heatmap`), se o episódio estiver no YouTube — sinal mais forte, é audiência real.
2. Loudness por segundo (`ffmpeg ebur128`); picos acima de mediana + 2 desvios.
3. Densidade de fala (palavras/s) e pausa de 0,8–1,5 s seguida de pico.
4. Risada/reação (tokens "(laughs)" quando existirem, picos de energia sem fala).
Gerar um score por janela e juntar janelas vizinhas em candidatos.

### 4. Seleção pelo LLM
- Entrada: top ~30 candidatos com texto, sinais e contexto; os 14 cortes manuais como few-shot do critério do usuário.
- Saída: IDs de segmento inicial/final, gancho, motivo, nota. Nunca segundos.
- Candidatos que sobrepõem os 14 cortes existentes ficam marcados "já cortado".

### 5. Snap e padding (no código)
- Início: começo de frase/segmento menos 0,15–0,3 s. Fim: fim da última palavra mais 0,3–0,6 s. Depois ajustar ao silêncio mais próximo (±1 s).
- Validar: duração 25–60 s (fonte: `app/core/contracts.py::DUR_MIN/DUR_MAX`); sem sobrepor cortes manuais; começo e fim em silêncio.

### 6. Saídas para revisão
- `transcricao\candidatos.md` (ranking, ganchos, tempos, motivos).
- `transcricao\candidatos.csv` (start, end, label) e/ou `.llc` novo para importar no LosslessCut. Gerado fora da pasta raw; o `.llc` original nunca é alterado.
- O usuário revisa visualmente no LosslessCut e escolhe.

### 7. Cortes finais
Para short vertical (crop 9:16 + legenda) o corte é com recodificação (corte exato). Corte sem recodificar cai em keyframe e, em VP9 de podcast, o GOP pode ter vários segundos, então serve só como prévia.

## Critérios de pronto
- `.json`, `.srt`, `.txt` completos cobrindo 0–2479 s.
- `candidatos.md` com pelo menos 10 candidatos ranqueados e validados (etapa 5).
- Usuário abre o CSV/.llc no LosslessCut e os tempos batem com o áudio.

## Riscos principais (detalhe geral no plano 02)
- Seleção "viral" ruim com só texto → sinais da etapa 3 + few-shot.
- Timestamps inventados → LLM só devolve IDs.
- Corte no meio da palavra / keyframe → snap + recodificação.
- Nomes errados → hotwords, 1,0x, revisão rápida.
- Processo morre → blocos com escrita atômica.
- Tempo de CPU/throttling → benchmark, rodar na tomada, em background.
- Direitos/regras da campanha → confirmar duração, marca d'água, créditos antes de escalar.

## Regras de execução
- Mostrar progresso; não apagar nada sem confirmar (inclui o cache de 1,4 GB do openai-whisper e os `transcricao` vazios); não mexer na pasta raw.
- Ao terminar: caminhos dos arquivos gerados e pendências.

## Perguntas em aberto
1. Lista de nomes para hotwords (convidado, apresentadores, nomes citados).
2. O episódio está no YouTube? (habilita o heatmap)
3. Os 14 cortes manuais: usar como referência do critério (recomendado) ou ignorar?
4. Duração-alvo dos clipes (decidido: 25–60 s, `app/core/contracts.py`) e formato final (vertical 9:16?).
