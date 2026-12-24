# Handoff Spike Kdenlive Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gerar, de um spec já montado, um pacote spike com o mesmo timeline semi-pronto em 3 formatos (`.kdenlive`, `.otio`, `.fcpxml`) + `legendas.srt` + roteiro-checklist, pra o usuário abrir os 3 no Kdenlive dele e escolher o formato vencedor do gerador real.

**Architecture:** Um núcleo puro (`handoff.py`) traduz spec+palavras+receita num `pacote` normalizado (segmentos com origem/final via `Timeline`, legendas agrupadas, b-roll em tempos finais, guardas da v1). Writers finos (`handoff_formats.py`) convertem o pacote pra OTIO (JSON manual, stdlib) e FCPXML (XML manual); o writer `.kdenlive` injeta no molde MLT do usuário depois de inventariá-lo. Comando descartável `handoff-spike` no `edit/cli.py` resolve campanha/clipe/versão com a mesma cadeia do `clip-pendencias` e escreve tudo (escrita atômica) em `_fontes/<v>/handoff-spike/`.

**Tech Stack:** Python 3.12, stdlib apenas (`json`, `xml.etree.ElementTree`, `pathlib`); `unittest` (padrão de `app/tests/test_timeline_tolerance.py`); reuso de `factories.edit.timeline.Timeline`, `factories.transcribe.transcribe.srt_ts`, `factories.edit.resolve.load_words`, `factories.edit.broll_resolve.resolve_broll_file`, `core.cliplayout.read_spec/spec_path`.

**Spec:** `docs/superpowers/specs/2026-12-18-handoff-kdenlive-semipronto-design.md`

## Global Constraints

- `bruto/` é somente leitura: o projeto referencia o episódio por `file://` absoluto; nunca copiar/escrever na fonte.
- Nenhuma flag muda diretório de output: pacote vai para `_fontes/<v>/handoff-spike/` do clipe resolvido (settings/clip layout mandam).
- Escrita atômica sempre (`core.atomicio.write_text`, `.tmp` + rename).
- v1 recusa com `SystemExit` nomeado se receita com `speed != 1.0`, spec com `preroll`, ou spec com `interludes` — nunca gerar timeline torto em silêncio.
- Tolerância de aceite do spike: in/out < 1 frame vs spec; cold open primeiro; legenda/b-roll nos tempos finais do spec (`broll.start/end` já são tempos finais — ver validação em `render.py` contra `tl.final_dur`).
- Título na tela vem do spec (`spec["title"]`, inglês); o spike não inventa texto novo.
- Render e `workflow` intactos: este plano não toca `render.py`, `fases.json` nem o fluxo `clip`.
- O gerador real (`clippia handoff`) **não** está neste plano: ganha plano próprio depois que o usuário escolher o formato no gate da Task 5.

## Review Focus

- **Palavra com jitter de borda (começa 10–20 ms antes do corte):** a legenda inclui a palavra (regra `word_in_segment`) e o `t0` final é preso ao início final do trecho — nunca negativa nem fora do trecho. Coberto na Task 1.
- **Cold open / trechos fora de ordem na origem** (ex.: origem 30–40s antes de 10–20s): `final_s` monotônico crescente via offsets do `Timeline`, nomes mostram a origem. Coberto nas Tasks 1 e 2.
- **Spec legado mínimo** (sem `parts_map`, sem `title`, sem `broll`, sem `music`): pacote degrada (nome só com tempos, listas vazias) sem `KeyError`. Coberto na Task 1.
- **Guards da v1:** velocidade ≠ 1x / preroll / interlúdios recusados com erro nomeando o campo. Coberto na Task 1.
- **Paths Windows com espaço/acentos:** URI `file://` codificada (`Path.as_uri()`) nos 3 formatos; molde inválido vira `SystemExit` nomeado. Coberto nas Tasks 2 e 3.

---

### Task 1: Núcleo puro do pacote (`handoff.py`)

**Files:**
- Create: `app/factories/edit/handoff.py`
- Test: `app/tests/test_handoff_spike.py` (criar neste task; tasks seguintes acrescentam casos)

**Interfaces:**
- Consumes: `Timeline(segments, speed)` e `word_in_segment(w, a, b)` de `factories.edit.timeline`; `srt_ts(t)` de `factories.transcribe.transcribe`.
- Produces:
  - `validar_v1(spec: dict, recipe: dict) -> None` — `SystemExit` se `float(recipe.get("speed", 1.0)) != 1.0`, se `spec.get("preroll")`, ou se `spec.get("interludes")`.
  - `montar_pacote(spec: dict, words: list[dict], recipe: dict, music_file: str | None = None, avisos: tuple[str, ...] = ()) -> dict` com as chaves:
    ```python
    {"clip_id": str, "title": str, "hook": list[str], "source": str,
     "segments": [{"ordem": int, "origem_s": [a, b], "final_s": [x, y], "nome": str}],
     "captions": [{"t0": float, "t1": float, "texto": str}],
     "broll": [{"file": str, "start": float, "end": float, "src_start": float}],
     "music_file": str | None, "avisos": list[str], "fps": float}
    ```
  - `render_srt(captions: list[dict]) -> str` — numeração desde 1, tempos via `srt_ts`.
  - `roteiro_md(pacote: dict, arquivos: list[str]) -> str` — markdown com título/hook (`spec` já resolvido no pacote: inclua `hook` em `pacote["hook"]` a partir de `spec.get("hook") or []`), tabela de trechos (ordem, origem, final, nome), b-roll/música/avisos, lista de arquivos gerados e checklist por formato (abrir, tempos, legenda, b-roll, caminhos).

Regras do núcleo (o teste fixa os valores):
- `segments` de `spec["segments"]` (listas `[a, b]`); `final_s` dos offsets do `Timeline(..., 1.0)`.
- `nome`: se `spec["parts_map"]["segments"][i]["unidades"]` existir → `f"{mmss(a)}-{mmss(b)} · {unidades[0]}-{unidades[-1]}"`; senão `f"{mmss(a)}-{mmss(b)}"`. Helper `_mmss(s)` local formatando `MM:SS`.
- `captions`: por trecho, palavras de `words` com `word_in_segment(w, a, b)`; tempo final via `tl.to_final` com clamp `max(t_final, final_start)` e `min(t_final, final_end)`; agrupar quebrando quando o grupo tiver 7 palavras, ou 42 caracteres, ou a palavra anterior terminar em `.?!`; `texto` = palavras com `strip()` juntadas por espaço; `t1` = fim convertido da última palavra (sem hold extra).
- `broll`: repasse de `spec.get("broll") or []` com `src_start=float(b.get("src_start", 0))` (a resolução de `file` pra absoluto é do chamador, Task 4 — mesmo padrão do render, que resolve antes de consumir).
- `fps`: `float((recipe.get("canvas") or {}).get("fps", 30))`.
- Não reusar `factories.edit.captions.events`: os eventos carregam tags ASS e highlight por palavra (`captions.py:176`), inadequados pra SRT simples do spike.

- [ ] **Step 1: Write the failing tests**

```python
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factories.edit.handoff import montar_pacote, render_srt, validar_v1  # noqa: E402

def W(spec):
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e, p in spec]

SPEC = {"id": "C009", "title": "Big claim", "episode": "ep1", "source": "C:/ep.mp4",
        "segments": [[30.0, 40.0], [10.0, 20.0]],
        "parts_map": {"segments": [{"ordem": 0, "unidades": ["u200", "u201"]},
                                   {"ordem": 1, "unidades": ["u050"]}]},
        "broll": [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}]}
WORDS = W([("Cold", 30.2, 30.6), ("open.", 30.7, 31.2),
           ("Edge", 9.99, 10.4), ("Later", 10.5, 11.0), ("bit.", 11.1, 11.6)])
RECIPE = {"speed": 1.0, "canvas": {"fps": 30}}

class PacoteTests(unittest.TestCase):
    def test_cold_open_final_monotonico_e_nome_com_unidades(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual([s["final_s"] for s in p["segments"]], [[0.0, 10.0], [10.0, 20.0]])
        self.assertEqual([s["origem_s"] for s in p["segments"]], [[30.0, 40.0], [10.0, 20.0]])
        self.assertIn("u200", p["segments"][0]["nome"])

    def test_legenda_jitter_preso_ao_inicio_final_do_trecho(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        cap = next(c for c in p["captions"] if "Edge" in c["texto"])
        self.assertEqual(cap["t0"], 10.0)
        self.assertEqual(p["captions"][0]["texto"], "Cold open.")
        self.assertIn("00:00:10,000 --> 00:00:11,600", render_srt(p["captions"]))

    def test_broll_tempos_finais_e_src_start_preservados(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual(p["broll"], [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}])

    def test_spec_legado_minimo_degrada(self):
        p = montar_pacote({"segments": [[0.0, 5.0]]}, [], {})
        self.assertEqual((p["title"], p["captions"], p["broll"], p["music_file"]), ("", [], [], None))
        self.assertIn("00:00", p["segments"][0]["nome"])

    def test_guardas_v1(self):
        with self.assertRaisesRegex(SystemExit, "velocidade"):
            validar_v1(SPEC, {"speed": 1.12})
        with self.assertRaisesRegex(SystemExit, "preroll"):
            validar_v1({**SPEC, "preroll": {"video": "x.mp4"}}, RECIPE)
        with self.assertRaisesRegex(SystemExit, "interlúdio"):
            validar_v1({**SPEC, "interludes": [{"tipo": "stat-counter"}]}, RECIPE)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: FAIL — `ModuleNotFoundError: factories.edit.handoff`

- [ ] **Step 3: Implementar `app/factories/edit/handoff.py`** com as assinaturas e regras acima (módulo pequeno, sem I/O além das funções retornarem strings/dicts).

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: PASS (5 testes)

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/handoff.py app/tests/test_handoff_spike.py
git commit -m "feat(edit): núcleo do pacote handoff do spike (segmentos, legenda, guardas v1)"
```

### Task 2: Writers OTIO e FCPXML (`handoff_formats.py`)

**Files:**
- Create: `app/factories/edit/handoff_formats.py`
- Test: `app/tests/test_handoff_spike.py` (acrescentar casos `FormatosTests`)

**Interfaces:**
- Consumes: pacote da Task 1.
- Produces:
  - `montar_otio(pacote: dict, source_url: str) -> dict` — OTIO mínimo válido à mão (sem dependência nova): `{"OTIO_SCHEMA": "Timeline.1", "name": pacote["clip_id"], "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [track V1]}}`. Só a V1 neste spike (legenda vai como SRT avulso — entra no roteiro); cada clip: `{"OTIO_SCHEMA": "Clip.2", "name": seg["nome"], "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": {"OTIO_SCHEMA": "RationalTime.1", "value": a, "rate": fps}, "duration": {..., "value": b - a}}, "media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": source_url, "available_range": <mesmo range>}}`.
  - `montar_fcpxml(pacote: dict, source_url: str) -> str` — XML FCPXML mínimo: `fcpxml > resources > (format r1: width/height do canvas ou 1920x1080, frameDuration `1/fps s`; asset id=a1 src=source_url)`, `library > event > project > sequence > spine > asset-clip` por segmento com `name`, `offset`/`duration`/`start` no formato `_fcpx_time(s, fps)`: inteiro em frames → `f"{round(s*fps)}/{fps}s"` (exceto 0 → `"0s"`), senão decimal com 3 casas.
  - `escrever_otio(pacote, source_path: Path, out: Path) -> Path` e `escrever_fcpxml(...)` — gravam via `core.atomicio.write_text` com `json.dumps(..., ensure_ascii=False, indent=2)` / XML string; `source_url = Path(source_path).resolve().as_uri()` calculado dentro.

- [ ] **Step 1: Write the failing tests**

```python
import json
import xml.etree.ElementTree as ET
from factories.edit.handoff_formats import montar_fcpxml, montar_otio
from factories.edit.handoff import montar_pacote

class FormatosTests(unittest.TestCase):
    def setUp(self):
        self.pacote = montar_pacote(SPEC, WORDS, RECIPE)
        self.url = Path("C:/media/episódio um.mp4").resolve().as_uri()

    def test_otio_ordem_e_ranges_da_origem(self):
        d = montar_otio(self.pacote, self.url)
        self.assertEqual(d["OTIO_SCHEMA"], "Timeline.1")
        clips = d["tracks"]["children"][0]["children"]
        self.assertEqual([c["source_range"]["start_time"]["value"] for c in clips], [30.0, 10.0])
        self.assertEqual([c["source_range"]["duration"]["value"] for c in clips], [10.0, 10.0])
        self.assertIn("%20", clips[0]["media_reference"]["target_url"])

    def test_fcpxml_offsets_acumulados(self):
        root = ET.fromstring(montar_fcpxml(self.pacote, self.url))
        clips = root.findall(".//asset-clip")
        self.assertEqual(len(clips), 2)
        self.assertEqual([c.get("offset") for c in clips], ["0s", "300/30s"])
        self.assertEqual([c.get("duration") for c in clips], ["300/30s", "300/30s"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: FAIL — `ModuleNotFoundError: factories.edit.handoff_formats`

- [ ] **Step 3: Implementar os dois writers** com as estruturas acima.

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: PASS (7 testes)

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/handoff_formats.py app/tests/test_handoff_spike.py
git commit -m "feat(edit): writers OTIO/FCPXML do spike de handoff"
```

### Task 3: Writer `.kdenlive` a partir do molde (inventário → injeção)

**Files:**
- Create: `app/factories/edit/handoff_formats.py` (acrescentar `escrever_kdenlive`)
- Modify (se necessário): `app/tests/test_handoff_spike.py` (fixture do molde com os ids reais inventariados)
- Produz: `<vdir>/handoff-spike/_molde-inventario.txt` (artefato do spike, pasta do clipe — fora do repo)

**Interfaces:**
- Consumes: pacote da Task 1; molde `.kdenlive` do usuário (gravado pelo usuário na sua versão instalada: projeto vazio + um com legenda/título).
- Produces: `escrever_kdenlive(pacote: dict, source_path: Path, molde_path: Path, srt_path: Path, out: Path) -> Path` — parseia o molde (MLT XML), injeta um producer por segmento (in/out em frames pela `fps` do pacote, `file://` via `as_uri()`), playlist V1 na ordem final com os nomes dos trechos, e replica a partir do molde-com-legenda o producer de legenda (arquivo = `srt_path`) e o de texto-título (texto = `pacote["title"]`) se existirem. Molde sem os ids estruturais esperados → `SystemExit` nomeado `"molde .kdenlive não reconhecido: ..."`.

- [ ] **Step 1: Inventariar o molde antes de codar**

Parseie os dois arquivos do usuário com `xml.etree` e grave em `_molde-inventario.txt`: ids de `tractor`/`playlist`/`producer` relevantes, como a legenda e o título estão representados (producer service, propriedades), e a versão do Kdenlive declarada no molde. Este inventário fixa os ids/estrutura que o Step 3 implementa e a fixture do Step 2.

- [ ] **Step 2: Write the failing tests** (fixture = esqueleto MLT mínimo **com os ids reais do inventário**, copiado em miniatura pro teste)

```python
from factories.edit.handoff_formats import escrever_kdenlive

class KdenliveTests(unittest.TestCase):
    def test_molde_invalido_recusa_nomeado(self):
        with tempfile.TemporaryDirectory() as td:
            molde = Path(td) / "molde.kdenlive"; molde.write_text("<mlt/>", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "molde"):
                escrever_kdenlive(self.pacote, Path("C:/ep.mp4"), molde, Path(td)/"legendas.srt", Path(td)/"s.kdenlive")

    def test_injeta_segmentos_e_gera_xml_parseavel(self):
        # fixture MOLDE_MINIMO construída a partir do inventário do Step 1
        with tempfile.TemporaryDirectory() as td:
            ... escrever_kdenlive(...) ...
            root = ET.parse(out).getroot()
            producers = root.findall(".//producer")
            self.assertGreaterEqual(len(producers), 2)  # um por segmento, ids conforme inventário
```

- [ ] **Step 3: Implementar `escrever_kdenlive`** seguindo o inventário. Se o inventário mostrar que legenda/título do molde não são replicáveis com segurança, entregar só V1/A1 e registrar a limitação no roteiro (Task 4) — o spike continua válido pra decidir o formato pelos cortes.
- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: PASS (9 testes)

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/handoff_formats.py app/tests/test_handoff_spike.py
git commit -m "feat(edit): writer .kdenlive do spike via molde MLT do usuário"
```

### Task 4: Comando `handoff-spike` (CLI) e pacote completo

**Files:**
- Modify: `app/factories/edit/cli.py` — novo `cmd_handoff_spike(a)` + registro em `register(sub)` (padrão de `clip-pendencias`, sem tocar outras parsers)
- Test: `app/tests/test_handoff_spike.py` (só smoke de parser via `--help` manual no Step 4; resolução de versão é exercitada na corrida real do Step 5)

**Interfaces:**
- Consumes: Tasks 1–3; resolução de versão do `cmd_pendencias` (`cli.py:349-380`: explícita → `promoted_clip` → `sole_version_spec` → legado flat → última com spec); `read_spec(spec_path(vdir))`; `resolve.load_words(c, spec["episode"])`; receita via `factories.edit.recipe.load(spec["recipe"], campaign_defaults(c))` (mesmo caminho de `montar_spec`); fonte via `spec["source"]` se existir, senão `sources.caminho(c, spec["episode"])`; b-roll resolvido pra absoluto com `broll_resolve.resolve_broll_file(nome, c, clip_folder, spec["episode"])` antes de `montar_pacote` (arquivo ausente → `SystemExit` nomeado, igual ao render); música: `spec.get("music", {}).get("file")` resolvido com `factories.edit.recipe.resolve_path(file_id, c)` — se não resolver, `music_file=None` + aviso no roteiro.
- Produces: parser `handoff-spike` (`add_campaign_args`, `--clip` obrigatório, `--version` default `""`, `--template` obrigatório = molde `.kdenlive`, `--kdenlive-version` default `""`) e `cmd_handoff_spike(a) -> dict` que: valida v1, monta o pacote, cria `<vdir>/handoff-spike/` e escreve atomicamente `{clip_id}.otio`, `{clip_id}.fcpxml`, `{clip_id}.kdenlive`, `legendas.srt`, `roteiro-kdenlive.md` (o roteiro inclui a versão do Kdenlive `--kdenlive-version` e o aviso de música não resolvida, se houver). Retorna `{"clipe": ..., "pasta": str(outdir), "arquivos": [...]}`.

- [ ] **Step 1: Implementar `cmd_handoff_spike` + registro** em `cli.py` (copiar a cadeia de resolução de versão do `cmd_pendencias`, restrita a 1 clipe via `parse_clip_ref(c.root, a.clip).folder`; validar `--version` com `_validar_version` existente).
- [ ] **Step 2: Run tests to verify nothing broke**

Run: `py -3.12 app/tests/test_handoff_spike.py` — Expected: PASS (9 testes)
Run: `py -3.12 app/tests/test_timeline_tolerance.py` — Expected: PASS

- [ ] **Step 3: Smoke do parser**

Run: `clippia handoff-spike --help`
Expected: exit 0, mostra `--clip/--version/--template/--kdenlive-version`

- [ ] **Step 4: Corrida real no clipe do spike** (campanha/clipe indicados pelo usuário; molde salvo por ele)

Run: `clippia handoff-spike --campaign <c> --clip <C##> --template <molde.kdenlive> --kdenlive-version <versão>`
Expected: exit 0; 5 arquivos criados em `_fontes/<v>/handoff-spike/`; caminhos impressos.

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/cli.py
git commit -m "feat(edit): comando handoff-spike gera pacote nos 3 formatos"
```

### Task 5: Gate humano do spike (decisão do formato)

**Files:**
- Modify (pasta do clipe, fora do repo): `_fontes/<v>/handoff-spike/roteiro-kdenlive.md` — seção `## Resultado` preenchida pelo usuário

**Interfaces:**
- Consumes: pacote da Task 4.
- Produces: decisão registrada (qual formato manter: `.kdenlive` nativo, OTIO ou FCPXML) — insumo do plano do gerador real.

- [ ] **Step 1:** O usuário abre os 3 projetos no Kdenlive dele e marca no roteiro, por formato: abriu sem erro? tempos batem com o áudio? legenda/b-roll posicionados? algum caminho quebrado (incluir print/erro se houver)?
- [ ] **Step 2:** O agente lê o `## Resultado`, grava a decisão numa linha no topo do roteiro e reporta ao usuário — o plano do gerador real (`clippia handoff`) é escrito a partir daí, em plano separado. Se nenhum formato sobreviver com trilhas, o spike reporta isso explicitamente em vez de forçar um vencedor.

## Self-Review

- **Spec coverage:** intenção/porquê ✓ (header); cortes+trilhas no pacote ✓ (Tasks 1–2: V1/A1 equivalentes, SRT, b-roll, título no roteiro/kdenlive, música A2 via `music_file`); spike comparativo 3 formatos ✓ (Tasks 2–4); molde+versão do usuário ✓ (Task 3 Step 1, Task 4 `--template/--kdenlive-version`); critério <1 frame/ordem/caminhos ✓ (Global Constraints + checklist do roteiro na Task 1 + gate Task 5); guardas speed/preroll/interlúdios ✓ (Task 1); fora da v1 ✓ (não implementado em nenhuma task); workflow/render intactos ✓ (Global Constraints, Tasks 1–4 não os tocam); gerador real fora do plano ✓ (Task 5 produz a decisão).
- **Step scan:** único ponto aberto por descoberta é o inventário do molde (Task 3 Step 1) — produz artefato concreto (`_molde-inventario.txt`) que fixa ids antes do código; degradação prevista se legenda/título não replicarem.
- **Type consistency:** `pacote` definido na Task 1 é consumido com as mesmas chaves nas Tasks 2–4; `resolver_broll_file`/`resolve_path`/`read_spec` citados com caminhos reais verificados no código.
- **Review Focus:** os 5 itens têm teste na task dona (1, 1, 1, 2, 3).
