# Face Tracking Desacoplamento (TrackDocument) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or your harness equivalent (user loop: 1 implementer subagent with checkpoints → independent reviewer → fix-loop → PR). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Substituir o dicionário cru do `track.json` por um único contrato tipado (`TrackDocument`) entre vision (produtor) e edit (consumidores), mover `vote_window_s` para `recipe.tracking` — sem mudança visual, sem tocar cache/disco, sem regenerar goldens.

**Architecture:** Novo parser único `vision/trackdoc.py` expõe `TrackDocument.from_dict` + views derivadas (`cuts_concat`, `to_concat`, `graph_keys`). `CameraPlan.build` normaliza dict|TrackDocument|None uma única vez na fronteira e consome só views. `resolve_track` retorna o documento já parseado. A resolução de `vote_window_s` (tracking > legado captions > 1.5) acontece uma vez no plano.

**Tech Stack:** Python 3.12, pytest, JSON schema de receita (`app/factories/edit/schemas/recipe-1.schema.json`).

**Spec:** `docs/superpowers/specs/2026-12-16-face-tracking-desacoplamento-design.md`

## Global Constraints

- Formato em disco do `track.json` idêntico: `to_dict()` round-trip preserva os campos do cache (`chaves`, `trechos`, `blocos`, `janela_px`, `fonte_w/h`, `fps_fonte`, `params`, `chave`, `detector`, `modelo`, `metricas`, `avisos`); `ALGO`/`RAW_FMT`/`chave` em `vision/track.py` intocados.
- Defaults preservados: `vote_window_s` ausente em todo lugar = 1.5; precedência de cortes do CameraPlan intocada (doc > salto de chave > câmeras).
- Goldens de receita/grafo verdes **sem regenerar**; diff de golden = parar, elicitar, reportar.
- Nenhum `recipe.yaml` alterado/promovido; `faceplace` mantém assinaturas públicas (testes importam daí).
- Branch a partir da main pós-PR#44 (`e51688c`); commits por checkpoint no padrão do repo.

## Review Focus

1. Cache legado sem `blocos`/`trechos`/`avisos` (ou doc `{}`) — parse tolerante; só `chaves` ausente é erro, e nomeado.
2. Spec vivo com override no lugar antigo (`captions.face_anchor.vote_window_s`, ex. C06 `_fontes/e/clip.yaml`) — precedência tracking > legado > 1.5 mantém o comportamento atual quando só o legado existe.
3. Doc sem `trechos` — `cuts_concat()` vazio e `to_concat()` None para tudo; plano cai para heurística como hoje.
4. Mutação: `graph_keys()` e views devolvem cópias — consumidor que muta lista não pode corromper o documento/cache.
5. Round-trip `to_dict(from_dict(d))` igual a `d` nos campos do cache (ordem de chaves do dict não importa; valores sim).

---

### Task 1: `TrackDocument` — parser único + views (sem consumidor)

**Files:**
- Create: `app/factories/vision/trackdoc.py`
- Test: `app/tests/test_vision.py` (classe nova `TrackDocumentTests`)

**Interfaces:**
- Produces: `TrackDocument.from_dict(doc: dict) -> TrackDocument` (levanta `ValueError("trackdoc sem chaves")` se `chaves` ausente/vazia), `.trechos: tuple[tuple[float,float],...]`, `.chaves: tuple[tuple[float,...],...]`, `.blocos` (dicts crus preservados), `.janela_px: float`, `.avisos: tuple[str,...]`, `.metricas: dict`, `.cuts_concat() -> list[float]` (emendas dos trechos com início >0 + fronteiras `blocos[].de` convertidas via trechos; fora de qualquer trecho → ignorada; dedupe arredondando 3 casas como o código atual), `.to_concat(t_origem: float) -> float | None`, `.graph_keys() -> list[list[float]]` (cópia), `.spans_duration_s -> float` (soma dos trechos), `.to_dict() -> dict` (round-trip dos campos do cache; campos extras do doc original preservados).

- [ ] Step 1: testes falhando — legado mínimo `{"chaves": [[0.0, 900.0, 0.0, 0.0]]}` parseia; `{}` e sem `chaves` → ValueError nomeado; `cuts_concat` com trechos `[[0,10],[20,35]]` + bloco em origem 22.5 → `[10.0, 12.5]`; bloco fora dos trechos ignorado; `to_concat` dentro/fora; round-trip `to_dict(from_dict(d)) == d` num doc completo de fixture; `graph_keys` mutado não altera `.chaves`.
- [ ] Step 2: rodar `py -3.12 -m pytest app/tests/test_vision.py -k TrackDocument -q` → FAIL (módulo ausente).
- [ ] Step 3: implementar `trackdoc.py` — dataclass frozen; conversão origem→concat morando SÓ aqui (mover a matemática de `_cuts_from_doc`/`_to_concat` atuais de `camera_plan.py:86-104` para cá, comportamento idêntico).
- [ ] Step 4: rodar testes da Task 1 + suíte vision → PASS.
- [ ] Step 5: commit `feat(vision): TrackDocument tipado — parser unico do track.json + views`

### Task 2: `vote_window_s` sob `recipe.tracking` (schema + resolução única)

**Files:**
- Modify: `app/factories/edit/schemas/recipe-1.schema.json` (bloco `tracking` ganha `vote_window_s`; `captions.face_anchor.vote_window_s` ganha descrição de deprecated, continua aceito)
- Modify: `app/factories/edit/camera_plan.py` (resolver 1× em `build`/`__init__`: `tracking.vote_window_s` > `captions.face_anchor.vote_window_s` > 1.5; `crop_keys` e `face_points` usam `self.vote_window_s` — hoje lêem `knobs.get("vote_window_s", 1.5)` em dois lugares, linhas ~310/~368)
- Test: `app/tests/test_editing.py` (CameraPlanTests)

**Interfaces:**
- Produces: `CameraPlan.vote_window_s: float` resolvido; comportamento externo idêntico quando só o legado existe.

- [ ] Step 1: testes falhando — precedência em 3 níveis via `face_points`/`crop_keys` com gaze (reusar fixture de `test_vote_window_s_controla_troca_de_lado_do_gaze`): tracking=0.5 vence legado=1.5; só legado=0.5 vale 0.5 (compat C06); nenhum = 1.5.
- [ ] Step 2: rodar os testes → FAIL nos casos tracking.
- [ ] Step 3: schema + resolução única no plano.
- [ ] Step 4: rodar `test_editing.py -k CameraPlan` + validação de schema das receitas (`test_layers_receitas` ou suíte nomeada equivalente) → PASS.
- [ ] Step 5: commit `refactor(edit): vote_window_s sob recipe.tracking (legado em captions segue aceito)`

### Task 3: `camera_plan` consome `TrackDocument`

**Files:**
- Modify: `app/factories/edit/camera_plan.py` (`build` aceita `dict | TrackDocument | None`, normaliza 1× via `TrackDocument.from_dict`; leituras cruas `doc.get("trechos"/"blocos"/"chaves"/"janela_px")` viram views; `_cuts_from_doc` deletada)
- Modify: `app/factories/edit/faceplace.py` (wrapper aceita o mesmo union; sem mudança de assinatura pública)
- Test: `app/tests/test_editing.py` (existentes devem passar sem alteração de asserção)

**Interfaces:**
- Consumes: `TrackDocument` da Task 1.
- Produces: `CameraPlan.track_doc` continua `dict | None` para compat? NÃO — interno passa a `self.track: TrackDocument | None`; nenhum consumidor externo lê esse atributo hoje (grep antes de trocar).

- [ ] Step 1: rodar suíte de face/caption atual como baseline verde (`-k "face_anchor or faceplace or caption or CameraPlan"`).
- [ ] Step 2: trocar as leituras cruas pelas views (`cuts_concat()`, `graph_keys()`, `janela_px`, `spans_duration_s` substituindo a soma de trechos em `camera_plan.py:193`); doc `{}`/sem chaves → plano neutro como hoje (`anchor()` None), sem explodir no parse: normalização tolera doc inválido retornando plano sem track SOMENTE onde hoje o comportamento já é neutro — registrar a decisão no report se divergir.
- [ ] Step 3: rodar seleção da Task 3 Step 1 + goldens (`test_render_snapshots.py`, `test_layers_receitas.py`) → PASS sem regenerar.
- [ ] Step 4: commit `refactor(edit): camera_plan consome TrackDocument (dict cru so na fronteira)`

### Task 4: `render.resolve_track` retorna documento parseado

**Files:**
- Modify: `app/factories/edit/render.py` (`resolve_track` → `(chaves_graph, avisos, TrackDocument | None)`; parse 1× após `track_for_clip`; log de métricas via views)
- Test: `app/tests/test_render_merge_findings.py` (mocks atuais `(None, [], None)` continuam válidos) + seleção de render

**Interfaces:**
- Consumes: `TrackDocument.from_dict` da Task 1, `doc.graph_keys()`.

- [ ] Step 1: grep todos os call sites de `resolve_track` e ajustar o do render (linha ~1049) para o novo tipo; confirmar que nenhum outro consumidor espera dict.
- [ ] Step 2: implementar; avisos formatados idênticos (mesma string `[codigo] msg`).
- [ ] Step 3: rodar `test_render_merge_findings.py` + `test_editing.py` → PASS.
- [ ] Step 4: commit `refactor(edit): resolve_track devolve TrackDocument parseado`

### Task 5: vision CLI/autocam adotam o parser onde consomem o mesmo doc

**Files:**
- Modify: `app/factories/vision/cli.py` (métricas do doc via `TrackDocument`), `app/factories/vision/autocam.py` (só se consome o doc de `track_for_clip`; se usa outro caminho legado `face.track`, registrar e não tocar)
- Test: `app/tests/test_vision.py`

- [ ] Step 1: mapear com grep onde cada um lê `doc[`; trocar só os que parseiam o doc do `track_for_clip`.
- [ ] Step 2: rodar `test_vision.py` → PASS.
- [ ] Step 3: commit `refactor(vision): cli/autocam leem TrackDocument`

### Task 6: limpeza + gates de equivalência

**Files:** conforme grep final (cópias restantes de `_to_concat`/leituras cruas `doc.get("trechos"|"blocos"|"chaves")` em `app/factories/edit` e `vision` devem ser zero fora de `trackdoc.py` e do núcleo produtor `track.py`).

- [ ] Step 1: grep de resíduo; deletar duplicação restante (nada fora do escopo: `track.py` produtor continua montando o dict do cache).
- [ ] Step 2: suíte completa `py -3.12 -m pytest app/tests -q` → 0 failed (comparar contagem com a base pós-PR#44: 2171 passed/3 skipped + testes novos); goldens verdes sem regenerar (`git status` sem golden tocado).
- [ ] Step 3: commit `refactor: remove duplicacao de cortes/conversao fora do TrackDocument` (se houver diff; senão, só reportar).

## Self-review

- Spec coverage: parser+views (T1), config ownership (T2), consumo no plano (T3), `resolve_track` (T4), CLI/autocam (T5), gates/limpeza (T6). Não-objetivos respeitados: cache/detector intocados (T1 round-trip), nenhuma receita (constraint global), factory adiada.
- Review Focus mapeado: legado (T1), precedência legado (T2), sem trechos (T1/T3), mutação (T1 graph_keys), round-trip (T1).
