> **Nota / Note:** este é o README em português do Brasil. A versão principal (em inglês) está em [`README.md`](README.md).
> This is the Brazilian Portuguese README. The primary (English) version is at [`README.md`](README.md).

# Clippia — Open Source CLI clipping tool

Ferramenta de linha de comando para **extrair momentos, transcrever e montar clipes verticais** (Shorts/Reels/TikTok) a partir de podcasts e entrevistas. Roda em CPU, sem GPU, com FFmpeg + Whisper, e um pipeline opcional de agentes (OpenRouter, somente modelos `:free`).

## Instalação

```powershell
py -3.12 -m pip install -e .
clippia --help
```

O comando `clippia` fica no PATH (a pasta `Python312\Scripts` já está no PATH do Windows). Dependências são opcionais — instale só o que usa:

```powershell
py -3.12 -m pip install -e ".[transcribe]"   # faster-whisper, ctranslate2, av
py -3.12 -m pip install -e ".[cutout]"       # rembg, Pillow
```

Requisitos: **Python 3.12+**, `ffmpeg`, `ffprobe` e `yt-dlp` no PATH.

## Começo rápido

Os comandos são descobertos automaticamente a partir de `app/factories/<nome>/` — não há lista manual.

```powershell
clippia --help                      # todos os comandos
clippia transcribe --help           # ajuda de um comando
clippia test                        # suíte de testes (130 testes)
```

Fluxo típico (os dados **não** versionados ficam em `content/` local — campanhas, `assets/` e `referencias/`):

```powershell
clippia transcribe --campaign <campanha>
clippia units --campaign <campanha>
clippia find --method heuristic --campaign <campanha>
clippia clip --id C01 --name "..." --units u0010-u0020 --hook "LINHA 1|LINHA 2" --title "..."
clippia render --campaign <campanha> --spec <clip.json> --recipe podcasts/standard --preflight-only
clippia render --campaign <campanha> --spec <clip.json> --recipe podcasts/standard
```

### Pré-voo obrigatório

Antes de renderizar qualquer clipe, rode com `--preflight-only`. O pré-voo lê o roteiro **como um espectador frio** e acusa pronomes sem referente, referentes ambíguos, começo no meio da conversa, patch de patrocínio, etc. `ERRO` bloqueia o render; `--ignore-preflight` exige decisão humana explícita. Ver `.claude/skills/clip-preflight/SKILL.md`.

### Agentes (opcional)

Swarm de IA usa `OPENROUTER_API_KEY` (`.env`, nunca versionado) e **somente modelos `:free`**:

```powershell
clippia llm-models-refresh
clippia llm-ping
clippia swarm-run --campaign <campanha> --until critic
clippia swarm-make --campaign <campanha> --clips C01,C02 --recipes standard,standard-interludes --render --post
```

## Estrutura

```
app/          código (cli -> factories -> core), prompts e testes
  run.py      ponto de entrada único (também chamado por `clippia`)
  ARCHITECTURE.md   contratos, receitas e decisões de arquitetura
content/      DADOS LOCAIS — gitignored: campanhas/, assets/ e referencias/
docs/         planos e documentação de processo
.claude/skills/  skills do projeto (clip-preflight, estudo-de-referencia, ...)
content/assets/       imagens/sons/gifs reutilizáveis (locais)
```

Leia `app/README.md` e `app/ARCHITECTURE.md` para o detalhamento dos comandos e contratos.

## Licença

MIT — ver `LICENSE`.
