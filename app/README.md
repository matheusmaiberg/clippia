# app (fábrica de clipes)

Ver [ARCHITECTURE.md](ARCHITECTURE.md). Camadas: `cli/` -> `factories/` -> `core/` (prompts em `prompts/`; motor, receitas e estilos de edição em `factories/edit/`). Núcleo só com a biblioteca padrão; as factories de ferramenta usam faster-whisper, rembg e Pillow (importados só ao rodar o comando).

## Setup (faça uma vez)

```
ffmpeg        # já instalado no projeto (verifique com ffmpeg -version)
yt-dlp        # download externo de VODs (não é comando do clippia)
OPENROUTER_API_KEY  # defina como env global (Windows User ou VSCode settings), nunca no .env do repositório
```

Veja `CLAUDE.md` na raiz para detalhes de como definir variáveis globais.

## Usage Workflow

```
0. Criar campanha
   content/<campanha>/campanha.json, REGRAS.md, exclusoes.json, raw/, transcricao/
   (cada campanha é independente: hashtags, marcas, logo, câmeras, falantes)

1. Baixar vídeo (externo, yt-dlp)
   yt-dlp -o "content/<campanha>/raw/<arquivo>.mp4" <url>
   -> raw/ é somente leitura depois disso

2. (Opcional) Cortar trecho do raw com ffmpeg para *_corte.mp4

3. Transcrever (áudio + transcrição com palavras e hotwords)
   clippia transcribe --campaign <c> --episode <e>

4. Preparar seleção de momentos (divide em lotes de tempo)
   clippia llm-prepare --campaign <c> --episode <e> [--batch-min 20]
   -> gera llm_input_01.md ... llm_input_NN.md (um por lote)

5. Preencher llm_raw_01.json ... llm_raw_NN.json com os momentos
   (IDs de unidade, não segundos; veja o prompt gerado)

6. Consolidar momentos
   clippia llm-ingest --campaign <c> --episode <e> --run <run_id>
   -> gera moments.json (m001, m002, ...)

7. Montar clipe
   clippia clip --campaign <c> --episode <e> --moment m001 --run <run_id> --name "..."
   -> gera cuts/C##/_fontes/clip.json

8. Pré-voo (OBRIGATÓRIO antes de renderizar)
   clippia clip --campaign <c> --episode <e> --moment m001 --run <run_id> --name "..." --preflight-only
   -> leia cuts/C##/_fontes/preflight.md como espectador frio

9. Renderizar
   clippia render --campaign <c> --spec cuts/C##/_fontes/clip.json --recipe podcasts/split
   -> gera cuts/C##/split-a.mp4

10. Avaliar clipe pronto
    clippia clip-score --campaign <c> --clip C##
    -> gera _fontes/<receita>.score.json

11. Pedir avaliação do usuário antes de postar
```

```
clippia test
clippia units
clippia find --method heuristic        # ou legacy
clippia llm-prepare [--batch-min 20]    # gera prompt + entrada por lote de tempo; salvar llm_raw_NN.json
clippia llm-ingest --run <run_id>       # consolida lotes e gera moments.json
clippia eval <run_id> [<run_id> ...]
clippia blind <run_id> <run_id> <run_id>   # notas em runs/blind_*/julgamento_cego.csv
clippia score --blind <pasta blind_*>
```

Campanha padrão definida em settings/campaigns.yaml ou via `--campaign` (cada campanha é independente).

Edição (ver ARCHITECTURE.md, seção "Fábrica de edição"):

```
clippia clip --name dog-faceoff --units u0662-u0670,u0676-u0676 --hook "L1|L2" --title "..." --tags "boxing,..."
clippia render --spec content/.../cuts/C09/_fontes/clip.json --recipe podcasts/split
```

Ferramentas (factories):

```
clippia transcribe --campaign shannon-briggs [--model medium.en] [--limit 20]   # Whisper em blocos retomáveis; --limit grava teste_limit<N>.*
clippia transcribe WAV SAIDA_DIR                                                # modo explícito
clippia cutout IMG [IMG ...] --out PASTA [--model u2net] [--soft]               # recorte de fundo (rembg)
clippia words INI FIM [--campaign shannon-briggs]                               # palavras com tempo (transcript alinhado)
```

## Próximo passo sugerido após cada comando

| Comando | Próximo passo |
|---------|---------------|
| `clippia transcribe` | `clippia llm-prepare --campaign <c> --episode <e> [--batch-min 20]` |
| `clippia llm-prepare` | Preencher `llm_raw_NN.json` com momentos, depois `clippia llm-ingest --run <id>` |
| `clippia llm-ingest` | `clippia clip --moment m001 --run <id> --name "..."` |
| `clippia clip` | `clippia clip --preflight-only` (pré-voo obrigatório) |
| `clippia render` | `clippia clip-score --campaign <c> --clip C##` |
