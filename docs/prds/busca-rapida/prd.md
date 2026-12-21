# PRD — Busca rápida: uma palavra, mínimo de flags

**Arquivo:** `docs/prds/busca-rapida/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-20
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** Estende `docs/prds/broll-integracao-fluxo/prd.md` (download-asset/manifesto) e `docs/prds/workflow-eficiencia/prd.md` (F6 economia). Não substitui `find` atual — adiciona atalho de uma palavra sobre as mesmas fontes.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

Achar uma fala por palavra hoje exige montar uma flag string longa (`--campaign`, `--episode`, `--method`, `--top`, `--exclude-used`…) e ainda assim o resultado volta só do episódio escolhido. O usuário quer o inverso: digitar **uma palavra** e receber as unidades que a contêm, com opção de estender a busca para SRTs e para assets (legendas de B-roll gravadas pelo `download-asset`).

### 1.1 Estado atual

| Peça | Onde mora | Uso hoje |
|---|---|---|
| `clippia find` | `app/cli` + factories de momentos | minera frases por `phrases/heuristic/legacy`, exige campaign/episode/method [V] `clippia find --help` |
| `clippia words INI FIM` | `app/factories/inspecao/cli.py` | lê JSON de um episódio; falha se `ep001.json` ausente [V] erro observado 2026-12-20 |
| `clippia download-asset` | `app/factories/download/asset.py` | baixa B-roll, gera folha `.frames.jpg`, grava manifesto `episode-assets/2`; **sem SRT** [V] docstring + `--help` |
| Transcrições | `<campanha>/transcricao/*.json|*.txt|*.srt` + `.clippia/cache/stages/units/*.json` | units por episódio; SRT só quando a fase captions/transcribe gera [V] listagem jake-paul |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Busca por palavra exige flags de campanha/episódio/método repetíveis a cada chamada | [V] `clippia find --help` (7+ flags obrigatórias/opcionais) |
| P2 | `words` por intervalo não busca por termo e quebra sem `epXXX.json` alinhado | [V] `FileNotFoundError transcricao/ep001.json` (2026-12-20) |
| P3 | Assets baixados não têm SRT nem texto buscável além do manifesto | [V] `asset.py` docstring: manifesto + folha; sem sidecar `.srt` |
| P4 | Não há como incluir SRTs já existentes sem varrer manualmente cada campanha | [V] grep local manual (script descartável) rodado em 2026-12-20 |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Buscar uma palavra com **zero flags obrigatórias** além da palavra | `clippia find Opetaia` retorna unidades sem `--campaign/--episode/--method` |
| O2 | Default enxuto: campanha ativa + método atual, sem flags de ranking | chamada simples ≤ 25 caracteres de flags extras |
| O3 | Extensão opcional para SRT e assets com **uma flag cada** | `--srt`, `--assets` incluem as fontes sem nova sintaxe |
| O4 | `download-asset` grava SRT do trecho quando o fonte tem legenda | asset novo tem `.srt` ao lado + entrada no manifesto |

## 3. Não-objetivos (YAGNI explícito)

- Não aposentar `find --method phrases/heuristic/legacy` (ranking continua lá).
- Não criar busca fuzzy/semântica nesta fase (só literal + normalização de caixa/acentos).
- Não reescrever manifesto `episode-assets/2` (só acrescentar campo SRT).
- Não baixar legenda de fonte sem legenda (sem Whisper automático no download).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Editor/agente no Concat | achar a unidade da palavra em segundos | decorar 7 flags por chamada |
| Clipper de campanha | estender a mesma busca para SRT/assets | varrer JSON a mão |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `clippia find <PALAVRA>` (posicional) busca em units da campanha ativa; sem episódio, varre todos os episódios declarados |
| RF2 | `--srt` inclui `transcricao/*.srt` e `.yt.srt` quando existirem, com `arquivo + timestamp início-fim + uid` quando disponível |
| RF3 | `--assets` inclui assets do manifesto (`visual` + nome do arquivo + `source`/`asset:<sha12>`) e, quando houver, o SRT do asset |
| RF4 | `--units-only` (default) mantém comportamento atual enxuto; flags de ranking do `find` atual seguem aceitas mas opcionais |
| RF5 | `download-asset --srt` (default ligado quando houver legenda na fonte via yt-dlp `--write-auto-subs`/`--sub-format srt`) grava `<asset>.srt` recortado ao trecho e registra no manifesto |
| RF6 | Saída `dados` estruturada: hits com `campanha, episodio, uid, inicio_s, fim_s, texto, fonte` (`units|srt|asset`) |

### 5.2 Não funcionais

- Camadas: `cli -> factories -> core`; sem flag muda diretório de saída [V regra do projeto].
- Determinístico, sem rede no modo enxuto; escrita atômica (`.tmp` + rename).
- `[V]` caminhos de saída só via `settings/*.yaml`; `bruto/` somente leitura.
- Desempenho: grep local sobre JSON/SRT já lidos; alvo < 2 s por campanha típica.

## 6. Alternativas e escolha

| Critério (peso) | A: atalho posicional sobre `find` | B: comando novo `search` | C: só processo (research.md) |
|---|---|---|---|
| Flags mínimas (3) | 5 | 5 | 4 |
| Reuso de código (2) | 5 | 3 | 2 |
| Curva do usuário (2) | 4 | 3 | 5 |
| Escopo (1) | 4 | 4 | 3 |
| **Total** | **27** | 24 | 21 |

**Escolha: A** — `clippia` (decidido pelo usuário 2026-12-20, "Uma palavra só"): posicional + defaults; B vira o PRD irmão de busca total.

## 7. Solução escolhida

### 7.1 Chamada

```
clippia find Opetaia                      # units, campanha ativa, todos os eps
clippia find Opetaia --srt                # + transcricao/*.srt
clippia find Opetaia --assets             # + manifesto de assets (+ SRT do asset)
clippia find Opetaia --srt --assets       # tudo local
```

### 7.2 Fontes (ordem de prioridade)

1. **Units** — `transcricao/<ep>.json` quando existe; senão `.clippia/cache/stages/units/*.json` (resolve P2).
2. **SRT** — `transcricao/*.srt` da campanha (arquivos já gerados; nada é criado em modo leitura).
3. **Assets** — manifesto por episódio (`assets/<ep>/_manifest/manifesto.json`) + `<asset>.srt` quando presente.

### 7.3 download-asset com SRT

```
clippia download-asset --campaign <c> --clip <C##> --url <link> --start <s> --dur <s> --note "..."
# novo: baixa legenda da fonte (yt-dlp --write-auto-subs --sub-convert-to srt),
# recorta [start, start+dur], grava <arquivo>.srt ao lado do mp4, registra no manifesto.
```

Sem legenda na fonte → aviso, asset segue sem SRT (comportamento atual preservado).

### 7.4 Contrato de saída (`--json` → `dados.hits[]`)

```json
{"hits": [{"campanha": "jake-paul", "episodio": "ep001", "uid": "u0467",
            "inicio_s": 1687.5, "fim_s": 1694.6, "fonte": "units",
            "texto": "David always very complimentary of you..."}]}
```

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Chamada mínima | `clippia find <palavra>` sem flags obrigatórias | 1 |
| Cobertura SRT/assets | hits incluídos com `--srt`/`--assets` | 2 |
| Asset com SRT | `download-asset` grava `.srt` recortado | 3 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | `ep001.json` ausente quebra fonte units | 3 | 4 | 12 | fallback para cache de units ou SRT | [V] erro observado |
| R2 | Massa de hits em palavra comum | 2 | 3 | 6 | `--top` default 20 + ordenação por campanha/episódio | [H] |
| R3 | Fonte B-roll sem legenda automática | 2 | 3 | 6 | aviso explícito, sem falhar o download | [H] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Uma palavra só como chamada principal | Manter flags longas como forma principal | Decisão do usuário (2026-12-20) |
| D2 | Estender SRT/assets via flags opcionais | Criar comando paralelo | Reuso do `find`/manifesto existentes |

## 11. Perguntas em aberto (de verdade)

- Nenhuma bloqueante para o plano. Default de `--top` (20) é ajuste fino do implementador.
