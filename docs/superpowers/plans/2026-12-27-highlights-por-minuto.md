# Highlights por Minuto Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Adicionar densidade configurável (`per_minute`) à `highlights_sheet`, com seleção do melhor frame por bucket, e gerar sheets de teste a 2/min dos ep1/ep2 do Kazlic.

**Architecture:** Mudança mínima e contida em `highlights_sheet` (`app/factories/reference/reference.py`): um parâmetro novo opcional; sem ele, o top-K atual fica intacto. Com ele, a seleção vira "melhor score por janela de `60/per_minute` s" reusando o ranking que já existe. Manifesto, grade e contratos de falha não mudam.

**Tech Stack:** Python stdlib + pytest/unittest (padrão do repo), ffmpeg via core existente. Worktree `sheets-avancadas`, branch `feat/sheets-avancadas`.

**Spec:** `docs/superpowers/specs/2026-12-27-highlights-por-minuto-design.md`

## Global Constraints

- Testes e geração SEMPRE da raiz da worktree, com `python -m pytest` / `python` da worktree — NUNCA o binário `clippia` (a instalação editável aponta para o checkout principal `main`, que não tem a Task 5). Regra do PRD `docs/prds/sheets-avancadas/prd.md`.
- `per_minute=None` (default) = comportamento atual byte a byte (top-K). Nenhuma regressão para chamadores existentes.
- Serialização/escrita atômica já existente (manifesto via `write_sheet_manifest` + `write_json`); não introduzir escrita nova.
- Sem dependência nova: só stdlib.
- Docstrings em PT-BR concisos no estilo do repo; `ruff` limpo nos arquivos tocados.
- Commit semântico único por tarefa, estilo do repo (`feat(sheets): ...`), sem tocar em `bruto/`/`raw/`.
- Geração dos EPs escreve em `transcricao/audio/` da campanha (fora do repo, nunca em `bruto/`), com sufixo `-2min`, sem sobrescrever as sheets atuais.

## Review Focus

- `per_minute` inválido (0, negativo, NaN, inf, texto) deve levantar `SystemExit` nomeado ANTES de montar sheet/manifesto — nunca selecionar lixo silenciosamente.
- Bucket sem nenhum pick com score válido (todos `None`/NaN): deve selecionar o mais cedo do bucket (desempate por `t`), não pular o bucket nem quebrar — cobertura continua completa.
- Pick exatamente na fronteira do bucket (`t == k * bucket_s`): pertence ao bucket `k` (intervalo `[k*b, (k+1)*b)`), sem duplicar nem sumir.
- Duração menor que um bucket inteiro: um único bucket cobrindo `[0, duration]`; seleção = melhor frame do vídeo, sem erro de índice.
- `per_minute` enorme (ex.: 10⁶) com vídeo real: a seleção não pode explodir em memória — o número de buckets é limitado pelos picks (bucket vazio não seleciona nada); o laço anda sobre os picks, não sobre `range(n_buckets)` cego.

---

### Task 1: `per_minute` em `highlights_sheet` (código + testes)

**Files:**
- Modify: `app/factories/reference/reference.py` (função `highlights_sheet`, linhas ~142-216)
- Test: `app/tests/test_reference_sheets.py` (classe `HighlightsSheetFake`)

**Interfaces:**
- Consumes: `_rank(i)` existente (score desc zero-based, None/NaN = `-inf`, desempate por `t`); `select_frames`, `shot_scores`, `make_sheet`, `write_sheet_manifest` inalterados.
- Produces: `highlights_sheet(video: Path, out_dir: Path, top_k: int = 24, *, per_minute: float | None = None) -> dict` — retorno atual (`sheet`, `manifest`, `n_picks`, `n_selected`, `duration_s`) **mais** `"per_minute"` (float ou `None`) e `"bucket_s"` (float ou `None`). Chamadores atuais ignoram chaves novas.

- [ ] **Step 1: Escrever os testes que falham** (em `HighlightsSheetFake`, mesmo padrão de monkeypatch do `test_topk_desempate_por_t_e_ordem_cronologica`):

```python
def test_per_minute_seleciona_melhor_por_bucket(self):
    # dur=120s, per_minute=2 -> buckets de 30s: [0,30) [30,60) [60,90) [90,120)
    # picks do select_frames real sobre cuts [30,60,90]: mids 15,45,75,105 (shots 0..3)
    # adiciona relleno? nao: fill 8s gera picks extras nos vaos >12s — os fakes de
    # shot_scores sao keyed por t; mapear TODOS os t que o select_frames produzir
    # (capturar via fake_scores) e dar o maior score a um pick SABIDO de cada bucket:
    #   bucket0: t=15 -> 10 (menor) ; outro pick do bucket0 -> 99 (selecionado)
    #   bucket1: todos score 1 -> desempate por t (seleciona o mais cedo do bucket)
    #   bucket2: todos None -> seleciona o mais cedo do bucket (Review Focus)
    #   bucket3: maior score no MAIS TARDE do bucket (garante que nao e' "primeiro")
    # Assercoes: sheet recebe exatamente 1 pick por bucket, em ordem cronologica,
    # sendo o vencedor esperado de cada bucket; manifesto marca selected so neles;
    # got["per_minute"] == 2.0 e got["bucket_s"] == 30.0.
    ...

def test_per_minute_invalido_levanta_systemexit_nomeado(self):
    for invalido in (0, -1, float("nan"), float("inf"), "dois"):
        with self.subTest(per_minute=invalido):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(SystemExit) as cm:
                    ref.highlights_sheet(Path("video.mp4"), Path(tmp), per_minute=invalido)
                self.assertIn("per_minute invalido", str(cm.exception))

def test_per_minute_padrao_mantem_topk(self):
    # Reuso do cenario do teste existente de topk: sem per_minute, selecao identica
    # a atual e got["per_minute"] is None.
    ...
```

Detalhe de implementação do teste (para não ficar ambíguo): o fake de `shot_scores` recebe os picks do `select_frames` real; o teste primeiro captura a lista de `t` e só então atribui scores por bucket usando `t // 30`. Não assumir a lista exata de picks do relleno.

- [ ] **Step 2: Rodar e confirmar a falha**

Run (da raiz da worktree): `python -m pytest app/tests/test_reference_sheets.py -q -k "per_minute"`
Expected: FAIL — `TypeError: highlights_sheet() got an unexpected keyword argument 'per_minute'` (ou equivalente).

- [ ] **Step 3: Implementar em `highlights_sheet`**

Assinatura: `def highlights_sheet(video: Path, out_dir: Path, top_k: int = 24, *, per_minute: float | None = None) -> dict:`

Validação (logo após a validação de `top_k`, antes de `out_dir.mkdir`):

```python
pm: float | None
if per_minute is None:
    pm = None
else:
    try:
        pm = float(per_minute)
    except (TypeError, ValueError, OverflowError):
        raise SystemExit(f"highlights_sheet: per_minute invalido ({per_minute!r}); use None ou um numero > 0") from None
    if not math.isfinite(pm) or pm <= 0:
        raise SystemExit(f"highlights_sheet: per_minute invalido ({per_minute!r}); use None ou um numero > 0")
```

Seleção (substituir apenas o cálculo de `selected_idx`; `_rank`, manifesto e `make_sheet` intactos). Quando `pm is not None`:

```python
bucket_s = 60.0 / pm
best: dict[int, int] = {}
for i, p in enumerate(scored):
    b = min(int(float(p.t) // bucket_s), int(duration // bucket_s))  # clamp do fim
    cur = best.get(b)
    if cur is None or _rank(i) < _rank(cur):
        best[b] = i
selected_idx = set(best.values())
```

Quando `pm is None`: manter exatamente `sorted(range(len(scored)), key=_rank)[:k]`.

Notas que o implementador não precisa adivinhar:
- Andar sobre `scored` (n = picks), nunca sobre `range(nº de buckets)` — bucket vazio simplesmente não entra em `best` (Review Focus: `per_minute` gigante).
- `_rank(i) < _rank(cur)` já trata None/NaN como `-inf` e desempate por `t` — reusa a semântica atual, inclusive o caso "todos None no bucket" (vence o mais cedo).
- Atualizar a docstring: mencionar `per_minute` (bucket de `60/per_minute` s, melhor score por bucket, `None` = top-K atual) e que `top_k` é ignorado quando `per_minute` está ativo.
- Retorno: adicionar `"per_minute": pm` e `"bucket_s": (60.0 / pm if pm else None)`.

- [ ] **Step 4: Rodar a suíte direcionada e o ruff**

Run: `python -m pytest app/tests/test_reference_sheets.py app/tests/test_sheets.py -q`
Expected: PASS (testes novos + existentes sem regressão, incluindo `test_topk_desempate_por_t_e_ordem_cronologica`).
Run: `ruff check app/factories/reference/reference.py app/tests/test_reference_sheets.py`
Expected: limpo.

- [ ] **Step 5: Commit**

```bash
git add app/factories/reference/reference.py app/tests/test_reference_sheets.py
git commit -m "feat(sheets): densidade por minuto configurável na highlights"
```

---

### Task 2: Gerar sheets `-2min` dos ep1/ep2 do Kazlic (uso, sem código de produto)

**Files:**
- Create (fora do repo): `C:\Users\mathe\Videos\Cortes\entertainment\kazlic\kazlic\transcricao\audio\highlights-ep1-2min.jpg` (+ `.json`)
- Create (fora do repo): `C:\Users\mathe\Videos\Cortes\entertainment\kazlic\kazlic\transcricao\audio\highlights-ep2-2min.jpg` (+ `.json`)
- Espera-se localizar os vídeos-fonte dos episódios no `bruto/` da campanha (somente leitura — só probe/ffmpeg de leitura). Se os mp4 de origem não estiverem lá, PARAR e reportar onde estão em vez de inventar caminho.

**Interfaces:**
- Consumes: `highlights_sheet(video, out_dir, per_minute=2)` da Task 1, importada do código da WORKTREE.
- Produces: pares jpg/json sufixados; nada no repo muda (nenhum commit nesta tarefa — arquivos de campanha não são versionados).

- [ ] **Step 1: Localizar as fontes dos ep1/ep2**

Confirmar via probe (leitura) que os vídeos existem e suas durações batem com os manifestos atuais (ep1 ≈ 1410,97s; ep2 ≈ 1528,09s). Se não baterem, parar e reportar.

- [ ] **Step 2: Escrever o script descartável de geração** (arquivo temporário, ex.: `%TEMP%\gen_highlights_2min.py`; NÃO vai para o repo) que:

```python
import sys
sys.path.insert(0, r"C:\Users\mathe\.local\share\opencode\worktree\10ee6d\sheets-avancadas\app")
from pathlib import Path
from factories.reference import reference as ref

# para cada ep (1, 2):
#   tmp = pasta temporaria; got = ref.highlights_sheet(video_ep, tmp, per_minute=2.0)
#   copiar tmp/highlights.jpg -> transcricao/audio/highlights-ep{N}-2min.jpg
#   copiar tmp/highlights.json -> transcricao/audio/highlights-ep{N}-2min.json
# imprimir n_picks/n_selected/duration_s de cada um
```

(Import da worktree é obrigatório: o `app/` do checkout principal não tem `highlights_sheet`.)

- [ ] **Step 3: Rodar e conferir os números**

Run: `python %TEMP%\gen_highlights_2min.py`
Expected: ep1 `n_selected` ≈ 47 (23,5 min × 2, menos buckets sem pick), ep2 ≈ 51 (25,5 min × 2). Desvio grande para baixo = investigar bucket vazio antes de aceitar.

- [ ] **Step 4: Conferir visualmente + manifesto**

- Abrir os dois jpgs e confirmar grade legível com labels e cobertura do início ao fim do EP.
- No json: exatamente 1 `selected` por bucket de 30s ocupado; primeiro e último minutos representados; `score` dos selecionados é o maior do respectivo bucket (amostrar 2-3 buckets conferindo contra os demais frames do intervalo).
- Confirmar que `highlights-ep1.jpg/.json` e `highlights-ep2.jpg/.json` atuais não foram tocados (timestamps/conteúdo intactos).

- [ ] **Step 5: Reportar ao usuário**

Caminhos gerados, `n_selected` por EP, e como mudar a densidade depois (`per_minute=1`, `2`, `4` — só o argumento). Sem commit: nenhum arquivo do repo mudou nesta tarefa. Push/PR/merge da branch continua decisão separada do usuário.

---

## Self-review (executado na escrita)

1. **Spec coverage:** parâmetro `per_minute` com default `None` → Task 1; bucket de melhor score com desempate por `t` → Task 1 (reusa `_rank`); inválido → `SystemExit` nomeado → Task 1 testes; retorno com densidade efetiva → Task 1; teste novo na suíte de referência → Task 1; geração sufixada sem sobrescrever → Task 2; código da worktree (nunca `clippia`) → Global Constraints + Task 2 Step 2. Nada da spec ficou sem tarefa.
2. **Step scan:** cada step tem exatamente um entregável verificável (teste que falha → código → suíte verde → commit; localizar fonte → gerar → conferir números/visuais). O algoritmo do bucket está no plano porque a assinatura/testes não o determinam sozinhos (clamp da fronteira, percorrer picks e não buckets) — é decisão, não transcrição.
3. **Type consistency:** `per_minute: float | None = None`; retorno `"per_minute"`/`"bucket_s"` definidos na Task 1 e só lidos na Task 2 via `n_selected` (não depende dos nomes novos — ok).
4. **Review Focus:** os 5 itens têm dono — inválido (teste parametrizado), bucket sem score (vence o mais cedo via `_rank`), fronteira `t == k*b` (divisão inteira `//` + clamp), duração < bucket (bucket 0 único), `per_minute` gigante (laço sobre picks). Todos exercitados no teste da Task 1, exceto a duração < bucket, que o cenário `dur=120` não cobre — o implementador deve incluir um caso curto (ex.: dur=20s, per_minute=2 → 1 selecionado) no mesmo teste.
5. **Proportion:** 2 tarefas para uma mudança de ~20 linhas de código — o peso está na geração/conferência dos EPs, que é parte do pedido ("vamos testar").
