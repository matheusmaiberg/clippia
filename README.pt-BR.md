> **Nota / Note:** este é o README em português do Brasil. A versão principal (em inglês) está em [`README.md`](README.md).
> This is the Brazilian Portuguese README. The primary (English) version is at [`README.md`](README.md).

# Clippia

**Transforme podcasts e entrevistas em clipes verticais prontos para publicar — em CPU, offline e de forma reproduzível.**

Clippia é uma ferramenta de linha de comando que encontra momentos em áudio/vídeo longo, transcreve
e monta clipes verticais (Shorts / Reels / TikTok) a partir de receitas declarativas. Roda em CPU —
sem GPU e sem conta em nuvem — usando FFmpeg + Whisper, com um pipeline opcional de agentes LLM
para descoberta e pontuação de momentos.

## Por que ele existe

Transformar um podcast de duas horas em dez bons clipes verticais ainda é doloroso:

- **Editores na nuvem cobram por minuto** e querem seu material bruto no servidor deles.
- **Ferramentas de "clipping com IA" são caixas-pretas** — você recebe um clipe, não uma receita que
  dá para inspecionar, versionar e corrigir.
- **Quase tudo assume GPU**, o que exclui notebooks e runners de CI baratos.

O Clippia faz o oposto. O pipeline inteiro é local, determinístico e auditável: a transcrição roda
em CPU, os clipes saem de receitas FFmpeg que você lê e edita, e todo clipe precisa passar por um
**pré-voo de espectador frio** antes de poder renderizar.

Isso o torna útil para a cauda longa de criadores — podcasters solo, editores pequenos e canais de
comunidade — que precisam de saída reproduzível sem conta por minuto e sem GPU.

## Como funciona

```
download ──► transcrição ──► unidades ──► achar momentos ──► spec do clipe ──► pré-voo ──► render
 (yt-dlp)     (Whisper,       (segmentos   (heurística ou      (clip.json)     (espectador   (receita
               CPU)           com tempo)    agentes LLM)                       frio)         FFmpeg)
```

Cada etapa é um comando separado e cacheável — dá para repetir uma etapa sem refazer o pipeline inteiro.

## Destaques

- **Só CPU.** Sem GPU e sem serviço de nuvem para o pipeline principal.
- **Privacidade por padrão.** O áudio é transcrito localmente; só texto chega a um modelo, e a
  camada de agentes é totalmente opcional.
- **Reproduzível.** Um `clip.json` + uma receita produzem o mesmo clipe em qualquer máquina.
- **Edição declarativa.** As receitas (`app/factories/edit/recipes/`) descrevem o grafo FFmpeg —
  são dados, não código, então podem ser contribuídas, versionadas e comparadas em diff.
- **Portão de qualidade, não só renderizador.** O pré-voo obrigatório lê o roteiro como um
  espectador frio e acusa pronomes sem referente, começo no meio da conversa, sobra de leitura de
  patrocínio e outros problemas.
- **Extensível por construção.** Os comandos são descobertos automaticamente de
  `app/factories/<nome>/`; não existe registro central de comandos.
- **Testes offline.** A suíte é Python puro e faz skip limpo quando falta `ffmpeg`, mídia ou rede —
  então o CI é reproduzível em checkout novo.

## Requisitos

- **Python 3.12+**
- `ffmpeg` e `ffprobe` no `PATH`
- `yt-dlp` no `PATH` (só para baixar episódios)

## Instalação

```bash
python -m pip install -e .
clippia --help
```

Recursos opcionais são instalados sob demanda:

```bash
python -m pip install -e ".[transcribe]"   # faster-whisper, ctranslate2, av
python -m pip install -e ".[cutout]"       # rembg, Pillow
python -m pip install -e ".[dev]"          # pytest + lint
```

## Começo rápido

Os comandos são descobertos a partir de `app/factories/<nome>/` — nada é registrado à mão.

```bash
clippia --help                      # todos os comandos
clippia transcribe --help           # ajuda de um comando
clippia test                        # a suíte de testes
```

Fluxo típico (os dados **não** versionados ficam em `content/` local — campanhas, `assets/` e `referencias/`):

```bash
clippia transcribe --campaign <campanha>
clippia units      --campaign <campanha>
clippia find       --method heuristic --campaign <campanha>
clippia clip       --id C01 --name "..." --units u0010-u0020 --hook "LINHA 1|LINHA 2" --title "..."
clippia render     --campaign <campanha> --spec <clip.json> --recipe podcasts/standard --preflight-only
clippia render     --campaign <campanha> --spec <clip.json> --recipe podcasts/standard
```

### O pré-voo é obrigatório

Antes de renderizar, rode com `--preflight-only`. O pré-voo lê o roteiro **como um espectador frio**
e acusa pronomes sem referente, referentes ambíguos, começo no meio da conversa, sobra de patrocínio
e afins. Um `ERRO` bloqueia o render; `--ignore-preflight` exige decisão humana explícita. Ver
`.claude/skills/clip-preflight/SKILL.md`.

### Opcional: agentes LLM

O swarm de agentes propõe e pontua momentos. Fica desligado por padrão e nunca é obrigatório. Lê a
chave de API do ambiente ou de um `.env` local (nunca versionado) e usa por padrão modelos
gratuitos/allow-list:

```bash
clippia llm-models-refresh
clippia llm-ping
clippia swarm-run  --campaign <campanha> --until critic
clippia swarm-make --campaign <campanha> --clips C01,C02 --recipes standard,standard-interludes --render --post
```

Segredos vêm só do ambiente, nunca são impressos e nunca são commitados. Ver [`SECURITY.md`](SECURITY.md).

## Arquitetura

```
app/              todo o código (cli -> factories -> core), prompts e testes
  run.py            ponto de entrada único (também chamado por `clippia`)
  ARCHITECTURE.md   contratos, receitas e decisões de arquitetura
content/          DADOS LOCAIS — gitignored: campanhas/, assets/ e referencias/
docs/             planos e documentação de processo
  architecture/     visão geral para contribuidores (inglês)
settings/         caminhos e nomes de saída travados (settings/*.yaml)
.claude/skills/   skills do projeto (clip-preflight, estudo-de-referencia, ...)
```

Os caminhos de saída e a nomenclatura são declarados em `settings/*.yaml` — **nenhuma flag de CLI
muda o diretório de saída**. Edite o YAML; não passe `--out`/`--dir`. Isso é deliberado: mantém os
renders reproduzíveis e evita que campanhas sejam escritas em lugares inesperados.

Para a lista de comandos veja [`app/README.md`](app/README.md); para contratos, receitas e decisões
veja [`app/ARCHITECTURE.md`](app/ARCHITECTURE.md); para uma visão em inglês para contribuidores veja
[`docs/architecture/overview.md`](docs/architecture/overview.md).

## Testes e qualidade

```bash
clippia test            # unittest discovery (o que o merge gate roda)
python -m pytest -q     # a mesma suíte via pytest
```

A suíte é Python puro e offline por padrão. O que precisa de `ffmpeg`, de uma campanha em disco ou
de rede faz skip limpo quando a dependência falta — então um checkout novo fica verde no CI em
Ubuntu e Windows.

## Status e roadmap

O Clippia está **pré-1.0** e em desenvolvimento ativo. As prioridades ficam em
[`ROADMAP.md`](ROADMAP.md) e as mudanças notáveis em [`CHANGELOG.md`](CHANGELOG.md).

## Contribuindo

Contribuições são bem-vindas — receitas, testes, docs e relatos de bug valem muito.

- Comece por [`CONTRIBUTING.md`](CONTRIBUTING.md) para setup e fluxo de PR.
- O projeto segue o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Problemas de segurança vão em privado por [`SECURITY.md`](SECURITY.md).
- Dúvidas e ajuda: [`SUPPORT.md`](SUPPORT.md).

Se você adicionar uma receita de edição, ela é só dado — abra um PR com a receita e uma nota curta
sobre o que ela produz; veja exemplos em `app/factories/edit/recipes/`.

## Licença

MIT — ver [`LICENSE`](LICENSE).