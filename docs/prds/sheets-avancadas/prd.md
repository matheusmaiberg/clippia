# PRD — Sheets avançadas (cena-aware + highlights)

## Contexto

O sistema de sheets atual tem 4 geradores em silos, todos com amostragem
uniforme no tempo:

- `app/factories/reference/reference.py:89` — `contact_sheets`: 1 quadro a cada
  `every_s` (2s) em janelas de 30s; `scene_cuts` é calculado em `analyze()`
  (linha 120) mas a sheet ignora os cortes.
- `app/factories/download/asset.py:96` — `sheet`: ~12 tiles uniformes
  (`sheet_grid`, linha 63), altura 400, timestamp por tile.
- `app/factories/assets/preview.py:213` — `montar_cheat`: empilha o storyboard
  sb0 do YouTube (`scale`+`vstack`), sem timestamp por tile.
- `app/factories/edit/contact_sheet.py:65` — prova visual do clipe: 4–6
  quadros por posição do spec, tile seco **sem timestamp**.

Problema concreto (campanha Kazlic): os momentos que valem são visuais e
curtos — mesa de dinheiro, tela de celular com saldo, relógios, carros —
com flashes de ~1s que caem entre amostras uniformes, e vídeo de 25 min
gera ~50 sheets que ninguém lê. O garimpo volta para a transcrição e perde
momento visual sem fala. `app/core/frame.py` já expõe `scene_cuts`
(detecção de troca de plano via ffmpeg) e `frame_rgb` (frame pequeno p/
diff), mas nenhuma sheet os consome.

## Objetivo

Uma sheet **cena-aware** (1 quadro por plano, com relleno uniforme onde não
há corte), tiles rotulados (timestamp + shot), manifesto legível por
máquina (`t`, `shot`, `score`) e uma **highlights sheet**: top-K quadros por
score de mudança visual do vídeo inteiro, para garimpar momento visual em
vídeo longo sem ler a transcrição.

## Não-objetivos

- Detecção automática de objetos (dinheiro/carro/relógio) por tile — exige
  modelo dedicado; só reavaliar se o ranking por cena não bastar.
- Timestamp no `cheat.jpg` do sb0 — exige parsear a spec do storyboard do
  yt-dlp (grade/intervalo por fonte); fica fora desta rodada.
- Mudar a prova `contact.jpg` além de rotular os tiles.
- Integrar com o swarm nesta rodada.

## Global Constraints

- Workspace: worktree `C:\Users\mathe\.local\share\opencode\worktree\10ee6d\sheets-avancadas`,
  branch `feat/sheets-avancadas` (base `73a44c8`). Commits semânticos em
  PT-BR no estilo do repo (`feat(sheets): ...`), um por tarefa.
- Testes: rodar **da raiz da worktree** com `python -m pytest <arquivo> -q`.
  NUNCA usar o binário `clippia` para testar código da worktree (a instalação
  editável aponta para o checkout principal). Os testes do repo inserem
  `app/` no `sys.path` relativos ao próprio arquivo — de dentro da worktree
  eles exercitam o código da worktree.
- Sem dependência nova: só stdlib + numpy + ffmpeg (subprocess).
- Escritas atômicas via `core.atomicio`; nada escreve em `bruto/`/`raw/`.
- Compatibilidade: assinaturas públicas preservadas —
  `reference.contact_sheets(...) -> list[str]`, `download.asset.sheet(...) -> bool`,
  `assets.preview.montar_cheat(...) -> bool` (sem mudança nesta rodada),
  `edit.contact_sheet.generate(...) -> list[int]` e `cached/save_metadata`.
- `core/` não importa `factories/` (guarda de `test_arquitetura.py`).
- Docstrings em PT-BR concisos no estilo do repo; `ruff` limpo nos arquivos tocados.
- Cada tarefa: teste novo/atualizado junto, suíte direcionada verde, commit próprio.

## Task 1: core/sheets.py — seleção cena-aware, ranking e manifesto

**Arquivos:** criar `app/core/sheets.py`; estender `app/core/frame.py` se
precisar (só leitura de `frame_rgb`/`scene_cuts`); teste novo
`app/tests/test_sheets.py`.

**Entrega:**

- `shots_from_cuts(duration, cuts) -> list[tuple[float, float]]`: fronteiras
  `[0] + cuts ordenados/deduplicados/clampados em (0, duration) + [duration]`;
  shots com duração <= 0 removidos.
- `FramePick` (dataclass): `t: float`, `shot: int`, `score: float | None`.
- `select_frames(duration, cuts, *, min_gap_s=1.0, fill_every_s=8.0, max_frames=None) -> list[FramePick]`:
  pura, sem ffmpeg. Um pick no meio de cada shot; picks a menos de
  `min_gap_s` do anterior são descartados (mantém o primeiro); onde o vão
  entre picks passar de `1.5 * fill_every_s`, inserir relleno uniforme a
  cada `fill_every_s` (shot = shot que contém o tempo); `max_frames` capa
  por subamostragem uniforme determinística. Saída ordenada por `t` (exceto
  quando só há relleno). Duração <= 0 → lista vazia.
- `shot_scores(video, picks) -> list[FramePick]`: score = diferença média
  absoluta entre `frame_rgb(t)` (320×180, `core.frame`) do pick e a do pick
  anterior; primeiro pick `0.0`; falha de extração de um frame → `score=None`
  naquele pick, sem abortar os demais.
- `make_sheet(video, out, picks, *, cols=4, tile_w=320, labels=True, runner=subprocess.run) -> bool`:
  extrai 1 PNG por pick (ffmpeg `-ss t -frames:v 1 scale={tile_w}:-2`),
  queima timestamp+shot com `drawtext` (mesmo padrão de escape de
  `asset.py:105-109`: fonte `C:\Windows\Fonts\arial.ttf` se existir, sem
  fonte → sem label, nunca falha por isso), monta grade com `tile` e grava
  `out` atomicamente (`.tmp` + `os.replace`). Qualquer falha → `False` e
  limpeza dos temporários.
- `write_sheet_manifest(path, source_name, duration, picks)`: escrita
  atômica (`core.atomicio.write_json`), schema `sheet/1`:
  `{"source", "duration_s", "frames": [{"t", "shot", "score"}]}` com
  arredondos determinísticos (t 3 casas, score 4 casas ou null).

**Testes (`test_sheets.py`):** `select_frames` puro — sem cortes vira grelha
uniforme; shots curtos colapsam por `min_gap_s`; relleno em vão longo;
`max_frames` respeitado; `shots_from_cuts` com cortes fora de faixa/duplicados.
`shot_scores` com `frame_rgb` monkeypatchado (ordem de scores). Manifesto
roundtrip. `make_sheet` integração com vídeo lavfi de 2s gerado na hora
(skip se ffmpeg ausente): arquivo sai e é JPEG não-vazio.

**Aceite:** testes verdes; imports só de stdlib/numpy/`core.*`;
`test_arquitetura.py` verde.

## Task 2: reference.contact_sheets cena-aware

**Arquivos:** `app/factories/reference/reference.py`; teste novo
`app/tests/test_reference_sheets.py` (ou arquivo existente de reference, se houver).

- `contact_sheets(video, out_dir, window_s=30.0, every_s=2.0, tile_long=640) -> list[str]`
  mantém assinatura e nomes `sheet_NN.jpg`. Internamente: `cuts` via
  `scene_cuts` do vídeo inteiro uma vez; por janela, picks de
  `core.sheets.select_frames` (cortes relativos à janela,
  `fill_every_s=every_s`) e `make_sheet` com labels.
- Sem cortes detectados → comportamento uniforme atual (relleno cobre).
- Escreve `sheet_NN.json` (manifesto da Task 1) ao lado de cada jpg.
- `analyze()` não muda de contrato (`res["sheets"]` continua lista de nomes).

**Testes:** integração com vídeo lavfi concatenado de cores sólidas
(3 cores × 2s = 6s, cortes duros conhecidos): sheets geradas; manifesto cita
tempos dentro dos shots certos. Fallback: vídeo estático (`color` puro)
também gera sheet.

**Aceite:** testes verdes; `ref-analyze` sobre um vídeo curto existente
continua produzindo `frames/sheet_*.jpg`.

## Task 3: download.asset.sheet sobre o core

**Arquivos:** `app/factories/download/asset.py` (`sheet()`); testes em
`app/tests/test_download.py` ou arquivo de asset existente + casos novos.

- `sheet(video, out, runner=None, dur_s=None, font=None) -> bool` mantém
  assinatura/retorno. Internamente: duração (param ou probe existente no
  módulo), `cuts = scene_cuts(...)`, picks de `select_frames` com
  `fill_every_s = max(1.0, dur_s / 12)`, capados no `n` de `sheet_grid(dur_s)`
  por subamostragem, `make_sheet(..., tile_w=360, labels=True)` via
  `core.sheets` (respeitando o `runner` injetado quando houver).
- `sheet_grid` **não** é removido (outros chamadores podem usá-lo — conferir
  com grep antes de mexer).
- Altura efetiva do tile segue ~400px em vertical como hoje (tile_w=360 em
  fonte 16:9 dá 360×202 — para paridade visual usar altura-alvo 400 via
  `tile_w` derivado da proporção do probe quando disponível; documentar a
  escolha no código).

**Testes:** unitário com `scene_cuts`/`make_sheet` monkeypatchados em
`factories.download.asset`: picks passados ao core <= n da grade; integração
pequena com lavfi (sheet sai, bool True); vídeo inválido/ausente → False.

**Aceite:** testes de download verdes; download de asset real continua
gerando `.frames.jpg` com timestamp.

## Task 4: prova do clipe (edit/contact_sheet) com timestamp nos tiles

**Arquivos:** `app/factories/edit/contact_sheet.py`; testes no arquivo que
já cobre `contact_sheet` (`app/tests/test_workflow_eficiencia.py` importa
`CS`) ou novo `app/tests/test_contact_sheet.py`.

- `generate()`: antes do `tile`, aplicar `drawtext` de timestamp por quadro
  (`%{pts:hms}`, mesmo padrão de escape de `asset.py`) — o `pts` aqui é o
  tempo do clipe no grafo do render, que é o que interessa.
- `save_metadata()` grava `"tile_labels": true`; `cached()` devolve `None`
  para metadado antigo sem `tile_labels` (invalida cache uma vez, sem subir
  o schema `contact-sheet/1`).
- `frame_numbers`/`visual_key` inalterados.

**Testes:** runner fake capturando o filter: contém `drawtext` antes do
`tile`; metadado legado (sem `tile_labels`) → `cached() is None`; metadado
novo → hit.

**Aceite:** testes verdes; `--contact-sheet` continua reutilizando cache
quando só `music` muda (comportamento atual preservado pós-invalidação).

## Task 5: highlights sheet de episódio (reference) + uso no Kazlic

**Arquivos:** `app/factories/reference/reference.py` (função nova); teste
novo em `app/tests/test_reference_sheets.py`.

- `highlights_sheet(video, out_dir, top_k=24) -> dict`: cortes do vídeo
  inteiro → `select_frames(fill_every_s=8.0)` → `shot_scores` → top-K por
  score (desempate por `t`), reordenados cronologicamente para a grade;
  `make_sheet(cols=4, tile_w=360, labels=True)` em
  `out_dir/highlights.jpg`; manifesto completo `out_dir/highlights.json`
  com **todos** os picks (`t`, `shot`, `score`, `selected: bool`) — a sheet
  é a seleção, o manifesto é o índice inteiro. Retorna
  `{"sheet", "manifest", "n_picks", "n_selected", "duration_s"}`.
- Sem CLI nova nesta rodada (registro de comando é escopo à parte); a função
  é a API. Se o padrão de registro de comando em `reference` for trivial
  (espelhar `ref-analyze`), pode ligar — mas sem inventar comando novo se
  custar mais que a função.

**Testes:** unitário com `scene_cuts`/`shot_scores`/`make_sheet`
monkeypatchados: manifesto marca exatamente `top_k` selecionados, ordem
cronológica na sheet, desempate por tempo. Integração pequena lavfi:
hits reais de corte ranqueiam acima de quadro estático.

**Aceite:** testes verdes. (A geração das sheets dos ep1/ep2 do Kazlic é
feita pelo controlador após o review final, não nesta tarefa.)

## Ordem e dependências

Task 1 → Tasks 2, 3, 4 em paralelo lógico (consomem só a Task 1) → Task 5.
Mesmo arquivos em Tasks 2 e 5 (`reference.py`): Task 5 só depois da 2.
Execução sequencial por subagentes, um review por tarefa.
