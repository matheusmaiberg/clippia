# app (fábrica de clipes)

Ver [ARCHITECTURE.md](ARCHITECTURE.md). Camadas: `cli/` -> `factories/` -> `core/` (prompts em `prompts/`; motor, receitas e estilos de edição em `factories/edit/`). Núcleo só com a biblioteca padrão; as factories de ferramenta usam faster-whisper, rembg e Pillow (importados só ao rodar o comando).

```
py -3.12 -I -X utf8 app/run.py test
py -3.12 -I -X utf8 app/run.py units
py -3.12 -I -X utf8 app/run.py find --method heuristic        # ou legacy
py -3.12 -I -X utf8 app/run.py llm-prepare                    # gera prompt + entrada; executar o LLM; salvar llm_raw.json
py -3.12 -I -X utf8 app/run.py llm-ingest --run <run_id>
py -3.12 -I -X utf8 app/run.py eval <run_id> [<run_id> ...]
py -3.12 -I -X utf8 app/run.py blind <run_id> <run_id> <run_id>   # notas em runs/blind_*/julgamento_cego.csv
py -3.12 -I -X utf8 app/run.py score --blind <pasta blind_*>
```
Campanha padrão: `Double Coverage` (`--campaign` e `--episode` para outras).

Edição (ver ARCHITECTURE.md, seção "Fábrica de edição"):
```
py -3.12 -I -X utf8 app/run.py clip --name dog-faceoff --units u0662-u0670,u0676-u0676 --hook "L1|L2" --title "..." --tags "boxing,..."
py -3.12 -I -X utf8 app/run.py render --spec content/.../cuts/C09/_fontes/clip.json --recipe podcasts/split
```

Ferramentas (factories):
```
py -3.12 -I -X utf8 app/run.py transcribe --campaign shannon-briggs [--model medium.en] [--limit 20]   # Whisper em blocos retomáveis; --limit grava teste_limit<N>.*
py -3.12 -I -X utf8 app/run.py transcribe WAV SAIDA_DIR                                                # modo explícito
py -3.12 -I -X utf8 app/run.py cutout IMG [IMG ...] --out PASTA [--model u2net] [--soft]               # recorte de fundo (rembg)
py -3.12 -I -X utf8 app/run.py words INI FIM [--campaign shannon-briggs]                               # palavras com tempo (transcript alinhado)
```
