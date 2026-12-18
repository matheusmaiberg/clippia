# Handoff OTIO — Gerador Real Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Promover o spike a comando final `clippia handoff` que gera `.otio` + `.fcpxml` tipados (OpenTimelineIO) + SRT + roteiro direto em `_fontes/<v>/`, sem molde, aposentando `handoff-spike` e o writer `.kdenlive`.

**Architecture:** O núcleo puro (`handoff.montar_pacote`) e os writers tipados (`handoff_formats.montar_timeline_otio`/`escrever_otio`/`escrever_fcpxml`) já existem e estão endurecidos — este plano só troca o comando: `cmd_handoff_spike` vira `cmd_handoff` (mesma resolução de versão/fonte/b-roll/música, sem template), monta **todos os conteúdos em memória** e publica os 4 arquivos com `write_text` atômico; `conteudo_kdenlive`/`escrever_kdenlive` são removidos de `handoff_formats.py` e o parser/`factory.json`/contrato passam a expor só `handoff`.

**Tech Stack:** Python 3.12, stdlib; extra opcional `handoff` (`OpenTimelineIO==0.18.1`, `otio-fcpx-xml-adapter==1.0.0`) com import lazy; `unittest` (padrão `test_handoff_spike.py`); escrita atômica via `core.atomicio.write_text` (`.tmp` + `os.replace`).

**Spec:** `docs/superpowers/specs/2026-12-18-handoff-otio-gerador-real-design.md` (e, para contexto do spike: `2026-12-18-handoff-kdenlive-semipronto-design.md`)

## Global Constraints

- `bruto/` somente leitura: o `.otio` referencia o episódio por caminho Windows simples absoluto (`C:/...`, **nunca** URI `file://` — o import OTIO do Kdenlive junta URI como caminho relativo ao projeto); nunca copiar/escrever na fonte.
- Nenhuma flag muda diretório de output: pacote vai para `_fontes/<v>/` da versão do spec (layout de `settings/` manda); sem subpasta, sem sufixo `-spike`.
- Escrita atômica sempre (`write_text`); **todos** os conteúdos montados/validados em memória antes do primeiro write (lib presente, adapter `fcpx_xml` presente, pacote válido) — nunca pacote parcial.
- Guardas da v1 intactas (`handoff.validar_v1`): velocidade ≠ 1.0, preroll ou interlúdios → `SystemExit` nomeado, nunca timeline torta em silêncio.
- Sem o extra `handoff` instalado: erro nomeado com o comando `pip install` (import lazy em `_import_otio`), nunca traceback cru nem import-time break.
- Render, `clip` e `workflow` intactos: nenhuma fase nova no workflow nesta entrega.
- Contrato de comandos (`factory.json` == parser == `COMANDOS_ANTIGOS`) verde ao fim de cada task que toca registro.

## Review Focus

- **Import OTIO no Kdenlive com molde removido:** `target_url` com espaços/acentos em caminho simples (`C:/media/episódio um.mp4`) precisa sobreviver ao authoring da lib e à releitura — coberto na Task 1 (assert de igualdade no objeto + ausência de `file://` no round-trip).
- **Adapter FCPX sem b-roll:** b-roll fora do `.fcpxml` é decisão, mas o arquivo precisa continuar válido e com duração total certa (35,933s vs 35,975s no C003 está dentro de 1 frame×trechos) — coberto na Task 1.
- **Reordenação/cold open:** segments fora de ordem na origem (30–40s antes de 10–20s) mantêm `final_s` monotônico e names com origem/unidades — já coberto no núcleo, revalidado na Task 2 via pacote regenerado.
- **Spec sem b-roll/música/hook ou com hook string legado:** pacote degrada sem `KeyError`, hook `"a|b"` vira 2 itens — coberto no núcleo (testes existentes) e no roteiro da Task 2.
- **Versão ambígua/inexistente:** `--version` sem spec recusa nomeado; sem flag, cadeia promovida→única→legada→última — coberto por `ResolucaoVersaoTests` existentes; a Task 2 só troca o nome do comando.

---

### Task 1: Conteúdos em memória dos writers (`conteudo_otio`/`conteudo_fcpxml`) e remoção do `.kdenlive`

**Files:**
- Modify: `app/factories/edit/handoff_formats.py` (adicionar `conteudo_otio`/`conteudo_fcpxml`; remover `conteudo_kdenlive`/`escrever_kdenlive` e imports órfãos `copy`/`ET` se ficarem sem uso)
- Test: `app/tests/test_handoff_spike.py` (acrescentar `ConteudoMemoriaTests`; remover `KdenliveTests` e a fixture `MOLDE_MINIMO`)

**Interfaces:**
- Consumes: `montar_timeline_otio(pacote, source_path, broll_files=None, source_duration_s=None, broll_durations_s=None)` e `_timeline_so_v1a1(otio, pacote, source_path, source_duration_s)` já existentes em `handoff_formats.py`; `_import_otio()` idem.
- Produces:
  - `conteudo_otio(pacote: dict, source_path: Path, broll_files=None, source_duration_s: float | None = None, broll_durations_s=None) -> str` — `otio.adapters.write_to_string(montar_timeline_otio(...), adapter_name="otio_json")`.
  - `conteudo_fcpxml(pacote: dict, source_path: Path, source_duration_s: float | None = None) -> str` — valida `"fcpx_xml" in otio.adapters.available_adapter_names()` (senão `SystemExit` nomeado com o `pip install otio-fcpx-xml-adapter==1.0.0`) e serializa `_timeline_so_v1a1(...)`.
  - `escrever_otio`/`escrever_fcpxml` passam a delegar (`write_text(out, conteudo_*(...))`), mantendo assinatura e retorno `Path`.

- [ ] **Step 1: Write the failing tests**

```python
class ConteudoMemoriaTests(unittest.TestCase):
    def setUp(self):
        try:
            import opentimelineio as otio  # noqa: F401
        except ImportError:
            self.skipTest("opentimelineio não instalado (extra handoff)")
        self.pacote = montar_pacote(SPEC, WORDS, RECIPE)
        self.fonte = Path("C:/media/episódio um.mp4")

    def test_conteudo_otio_sem_file_uri_e_releitura_ok(self):
        import opentimelineio as otio
        texto = conteudo_otio(self.pacote, self.fonte, broll_files=[Path("C:/media/b1.mp4")],
                              source_duration_s=100.0, broll_durations_s=[10.0])
        self.assertNotIn("file://", texto)
        tl = otio.adapters.read_from_string(texto, adapter_name="otio_json")
        self.assertEqual(round(tl.duration().to_seconds(), 3), 20.0)

    def test_conteudo_fcpxml_valido_sem_broll(self):
        import opentimelineio as otio
        texto = conteudo_fcpxml(self.pacote, self.fonte, source_duration_s=100.0)
        ET.fromstring(texto)
        self.assertNotIn("b1.mp4", texto)
        tl = otio.adapters.read_from_string(texto, adapter_name="fcpx_xml")
        self.assertEqual(round(tl.duration().to_seconds(), 3), 20.0)
```

(Imports do topo do arquivo de teste: trocar a linha `from factories.edit.handoff_formats import (escrever_fcpxml, escrever_kdenlive, escrever_otio, montar_timeline_otio)` por `from factories.edit.handoff_formats import (conteudo_fcpxml, conteudo_otio, escrever_fcpxml, escrever_otio, montar_timeline_otio)` e apagar a classe `KdenliveTests` + `MOLDE_MINIMO`.)

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 app/tests/test_handoff_spike.py ConteudoMemoriaTests`
Expected: FAIL — `ImportError: cannot import name 'conteudo_otio'`

- [ ] **Step 3: Implementar em `handoff_formats.py`**

Adicionar as duas funções com as assinaturas acima; reescrever `escrever_otio`/`escrever_fcpxml` como delegação de uma linha para `write_text`; apagar `conteudo_kdenlive` e `escrever_kdenlive` inteiras e os imports que ficarem órfãos (`copy`, `xml.etree.ElementTree` — conferir com grep antes de remover).

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 app/tests/test_handoff_spike.py`
Expected: PASS no venv com OTIO (sem `KdenliveTests`); no sistema sem OTIO, PASS com skips só de formato.

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/handoff_formats.py app/tests/test_handoff_spike.py
git commit -m "refactor(edit): conteúdos OTIO/FCPXML em memória e fim do writer kdenlive manual"
```

### Task 2: Comando final `clippia handoff` (aposenta o spike)

**Files:**
- Modify: `app/factories/edit/cli.py` — `cmd_handoff_spike` → `cmd_handoff`; parser `"handoff-spike"` → `"handoff"` sem `--template`/`--kdenlive-version`
- Modify: `app/factories/edit/factory.json` (`"handoff-spike"` → `"handoff"`)
- Modify: `app/tests/test_cli_registry.py` (`"handoff-spike"` → `"handoff"` em `COMANDOS_ANTIGOS`)
- Test: `app/tests/test_handoff_spike.py` (só o que o rename quebra: imports/refs a `escrever_kdenlive` já removidos na Task 1; `ResolucaoVersaoTests` importa `_spec_versao_handoff`, nome **mantido**)

**Interfaces:**
- Consumes: `conteudo_otio`/`conteudo_fcpxml` (Task 1); cadeia atual de `cmd_handoff_spike` (`cli.py:454`, resolução `_spec_versao_handoff` em `cli.py:427`, `HO.montar_pacote`, `HF._duracao`, `resolve_broll_file`).
- Produces: `cmd_handoff(a) -> dict` com destino `_fontes/<v>/` (`spec_path_h.parent`), arquivos `[f"{clip_id}.otio", f"{clip_id}.fcpxml", "legendas.srt", "roteiro-kdenlive.md"]`, retorno `{"clipe", "pasta", "arquivos"}` inalterado. Ordem obrigatória: montar `conteudo_otio`/`conteudo_fcpxml` e o roteiro **antes** de qualquer `write_text`.

- [ ] **Step 1: Renomear e enxugar o comando em `cli.py`**

Renomear a função e o parser; no corpo: remover o aviso do molde (`Kdenlive de referência...`), manter os avisos de import OTIO, b-roll fora do FCPXML e música fora dos projetos; destino `outdir = spec_path_h.parent`; gerar os três conteúdos em memória primeiro; só então os quatro `write_text`. No parser: remover `--template` e `--kdenlive-version`, help `(semi-pronto OTIO/FCPXML+SRT+roteiro a partir do spec, sem renderizar)`.

- [ ] **Step 2: Atualizar registro**

Em `factory.json` e em `COMANDOS_ANTIGOS` (`test_cli_registry.py`): `"handoff-spike"` → `"handoff"`. Conferir refs restantes com grep por `handoff-spike|escrever_kdenlive|conteudo_kdenlive` em `app/` (esperado: zero hits fora de docs/superpowers e do ledger).

- [ ] **Step 3: Run tests**

Run: `py -3.12 -m pytest app/tests/test_cli_registry.py app/tests/test_handoff_spike.py -q`
Expected: PASS (com skips de formato no ambiente sem OTIO).

- [ ] **Step 4: Smoke do parser e erro sem extra**

Run: `clippia handoff --help`
Expected: exit 0; opções `--campaign/--episode/--clip/--version` apenas (sem `--template`).
Run no ambiente **sem** o extra (`py -3.12` do sistema): o comando real contra um clipe existente deve sair com `SystemExit` nomeando `OpenTimelineIO` e o `pip install` — nunca traceback.

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/cli.py app/factories/edit/factory.json app/tests/test_cli_registry.py
git commit -m "feat(edit): comando final handoff OTIO+FCPXML (aposenta o spike)"
```

### Task 3: Pacote real regenerado e gate

**Files:**
- Produz (fora do repo): `_fontes/d/C003.otio`, `C003.fcpxml`, `legendas.srt`, `roteiro-kdenlive.md` na pasta do clipe do gate

**Interfaces:**
- Consumes: `cmd_handoff` (Task 2) rodando no venv com o extra (ou no ambiente principal após instalar o extra `handoff` lá).
- Produces: roteiro do pacote final com seção `## Resultado` pronta para o gate humano abrir o `.otio` no Kdenlive 26.08.3.

- [ ] **Step 1: Rodar no clipe-gate**

Run (venv com extra): `python -m clippia handoff --campaign mike-tyson --clip C003 --version d`
Expected: exit 0; 4 arquivos em `...\_fontes\d\` (sem subpasta `handoff-spike/` nova), caminhos impressos.

- [ ] **Step 2: Conferir por releitura**

Relê `.otio` e `.fcpxml` com `otio.adapters.read_from_file` e confere contra o spec: starts `[1736.26, 1714.34, 1733.6, 1747.34]`, duração `35,975s` (OTIO), `target_url` sem `file://`, V2 com os 2 b-rolls do roteiro.

- [ ] **Step 3: Gate humano (usuário)**

Abrir `C003.otio` no Kdenlive 26.08.3 e preencher `## Resultado` no roteiro gerado: abriu sem erro? ordem/tempos? trilhas V2/V1/A1? caminhos?

- [ ] **Step 4: Commit (só se o gate mudar código)**

Se o gate quebrar caminho/trilha, corrigir com teste RED→GREEN e commitar o fix isolado; se passar limpo, nenhum commit — registrar o resultado aqui e no ledger.

## Self-Review

- **Spec coverage:** comando final sem molde ✓ (Task 2); destino `_fontes/<v>/` ✓ (Task 2); pacote OTIO+FCPXML+SRT+roteiro ✓ (Tasks 1–2); escrita só após montar tudo ✓ (Task 2 ordem obrigatória); `target_url` caminho simples ✓ (Task 1 asserts); FCPXML sem b-roll avisado ✓ (Task 1 + roteiro existente); guards/validações herdadas ✓ (sem task nova — já testadas); fora da v1 respeitado ✓ (nenhuma task implementa título-clipe, música A2, layout, workflow); aceite por releitura + gate ✓ (Task 3).
- **Step scan:** único ponto que exige julgamento é a remoção de imports órfãos na Task 1 — o step manda conferir com grep antes; nenhum corpo de função é transcrito além das assinaturas fixadas nas Interfaces.
- **Type consistency:** `conteudo_otio`/`conteudo_fcpxml` definidos na Task 1 são os nomes consumidos na Task 2; `cmd_handoff`/`_spec_versao_handoff` mantêm os nomes citados em `ResolucaoVersaoTests`.
- **Review Focus:** os 5 itens têm teste na task dona (1, 1, núcleo existente revalidado na Task 3, núcleo existente, testes existentes).
- **Proportion:** 3 tasks para trocar um comando e expor duas funções — proporcional; o núcleo tipado já foi entregue e revisado nas sessões anteriores.
