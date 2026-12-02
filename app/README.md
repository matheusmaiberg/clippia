# app (fábrica de clipes)

Ver [ARCHITECTURE.md](ARCHITECTURE.md). Camadas: `cli/` -> `factories/` -> `core/` (prompts em `prompts/`; motor, receitas e estilos de edição em `factories/edit/`). Núcleo só com a biblioteca padrão; as factories de ferramenta usam faster-whisper, rembg e Pillow (importados só ao rodar o comando).

```
clippia test
clippia units
clippia find --method heuristic        # ou legacy
clippia llm-prepare                    # gera prompt + entrada; executar o LLM; salvar llm_raw.json
clippia llm-ingest --run <run_id>
clippia eval <run_id> [<run_id> ...]
clippia blind <run_id> <run_id> <run_id>   # notas em runs/blind_*/julgamento_cego.csv
clippia score --blind <pasta blind_*>
```
Campanha padrão: `Double Coverage` (`--campaign` e `--episode` para outras).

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
