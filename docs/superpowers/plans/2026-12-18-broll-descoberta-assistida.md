# B-roll Descoberta Assistida Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Slot `pendente` de B-roll ganha candidato baixado via download manual pelo operador (`url+start+dur` via `download-asset`), confirmação humana registrada e encaixe automático no `broll.md` somente após essa confirmação. (Descoberta automática por lista — Tasks 4–5 — adiada por decisão do usuário em 2026-12-18; seed — Task 7 — também adiada.)

**Architecture:** Fase 0 corrige o retry do download e troca “revisado” de `read_by` (visão) para um marcador humano que sobrevive à normalização/projeção do catálogo. A descoberta lista com pool yt-dlp + enriquecimento de metadados (filtro Shorts por URL/vertical), baixa o escolhido reusando o núcleo de `download_asset`, e o encaixe (gate determinístico) grava a linha do slot. Diagnóstico/PENDENCIAS expõem candidatos e próximo comando.

**Tech Stack:** Python 3.12, yt-dlp/ffmpeg via subprocesso (runner injetável, como hoje), unittest/pytest em `app/tests/`, manifesto `episode-assets/2`, catálogo `asset/1`.

**Spec:** `docs/superpowers/specs/2026-12-18-broll-descoberta-assistida-design.md`

## Global Constraints

- Sem vídeo/imagem/voz gerados por IA; sem imagem negativa do convidado/citados; texto de tela em inglês (regras do repo).
- Nada é baixado antes da escolha na lista; busca nasce apenas da query do slot (§6.3 da spec).
- Nenhum `ok` automático sem confirmação humana registrada; `visual.read_by` da visão é só evidência (“descrito”), nunca revisão.
- Sem campo novo de exclusões em `gatilhos.yaml`: critério segue em prosa em `documentos/REGRAS.md`, aplicado na escolha/na revisão pós-download.
- Sem detector automático de logo; folha + `credit` são a evidência da revisão humana.
- Encaixe só toca `arquivo`/`src_start`/`status` da linha do slot; nunca `segments`/`parts`/timing/receita/paths. Escrita atômica; `bruto/` somente leitura; nenhuma flag muda diretório de saída.
- Trecho baixado continua ≤20s (`DUR_MAX_S` em `app/factories/download/asset.py`); filtro “só Shorts” é por metadado (URL `/shorts/` e/ou `height>width`), nunca o prefixo `youtube:shorts:` (rejeitado pelo yt-dlp local) nem só duração.
- Seed de campanha fica **fora** deste plano (adiado); quando entrar, formato curado `{url,start,dur,note}` na campanha do drop.
- Busca de fontes segue **manual pelo usuário** no interino (Tasks 4–5 adiadas); canais curados de Shorts entram no futuro, quando ele entregar a lista de canais.

## Review Focus

1. Busca sem candidatos (pool só de vídeos longos/horizontais, inclusive com `--shorts-only` ligado) → lista vazia com motivo, **nenhum download** (Task 4).
2. Marcador de confirmação humana perdido em `normalize_episode_manifest` ou na projeção do catálogo → promoção indevida ou reuso cego (Task 2, round-trip).
3. Retry do mesmo `url+start+dur` após falha da visão → travamento em “já existe” (Task 1).
4. Candidato `sensitive`/com logo ranqueado no topo → nunca vira `ok` sem confirmação; motivo nomeado no diagnóstico (Tasks 2–3).
5. Janela sugerida errada/ausente (sem capítulo/descrição casando) → fallback `start=0`, folha evidencia o erro, sem crash e sem `dur>20` (Task 5).

---

## File Structure

- Modify: `app/core/asset_schema.py` — marcador `human_reviewed` (top-level) sobrevive à normalização do item de episódio.
- Modify: `app/factories/assets/catalog.py` — projeção expõe `human_reviewed`.
- Modify: `app/factories/edit/broll_reuse.py` — `flags.revisado_humano`/`descrito_visao`; promoção exige confirmação humana.
- Modify: `app/factories/download/asset.py` — retry redescreve item sem `read_by` em vez de “já existe”; núcleo de download reusável pela descoberta.
- Create: `app/factories/download/discover.py` — lista candidatos por metadados + janela sugerida + download do escolhido.
- Create: `app/factories/edit/broll_fit.py` — gate de encaixe (`motivo_encaixe`) + escrita atômica da linha no `broll.md`.
- Modify: `app/factories/download/cli.py` — comando `broll-discover` (listar/##escolher).
- Modify: `app/factories/edit/broll_diag.py` — diagnóstico por slot com candidatos/confirmação/próxima ação.
- Test: `app/tests/test_download.py`, `app/tests/test_assets_schema.py`, `app/tests/test_broll_reuse.py`, `app/tests/test_broll_discover.py` (novo), `app/tests/test_broll_fit.py` (novo), `app/tests/test_broll_diag.py`.

### Task 1: Retry do download quando a visão falhou

**Files:**
- Modify: `app/factories/download/asset.py` (`_asset_reutilizavel`, `download_asset`)
- Test: `app/tests/test_download.py`

**Interfaces:**
- Consumes: `download_asset(c, clip, url, start, dur, note, dl, runner, describer, describe)` (assinatura atual, inalterada).
- Produces: mesmo retorno; campo novo opcional `redescrito: bool` quando reutiliza redescrevendo.

- [ ] **Step 1: Write the failing test**

```python
def test_retry_apos_falha_de_visao_redescreve_em_vez_de_ja_existe(self):
    c = campanha_com_clip(Path(tempfile.mkdtemp()))
    chamadas = []
    r1 = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4,
                              dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                              describer=fake_describer(chamadas, exc=RuntimeError("rede caiu")))
    self.assertFalse(r1["descrito"])
    r2 = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4,
                              dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                              describer=fake_describer(chamadas))
    self.assertTrue(r2["descrito"]); self.assertTrue(r2.get("redescrito")); self.assertEqual(r1["sha1"], r2["sha1"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 -m pytest app/tests/test_download.py -k retry_apos_falha_de_visao -q`
Expected: FAIL com `SystemExit: já existe: ... (não sobrescrevo)`

- [ ] **Step 3: Implement**

Em `download_asset`, antes do download: se o arquivo final já existe **e** há item no manifesto com mesmo `url/video_id+start+dur` mas `visual.read_by` vazio, redescrever a partir da folha existente (ou regerá-la), atualizar o item (`visual`, `read_by`), `register_asset_use`, retornar com `redescrito=True`. Se já descrito, manter o atalho atual de reuso. Arquivo existente **sem** item correspondente continua `"já existe"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 -m pytest app/tests/test_download.py -k "retry or reutilizavel or ja_existe" -q`
Expected: PASS (inclui os testes atuais de dedupe/estrutura)

- [ ] **Step 5: Commit**

```bash
git add app/factories/download/asset.py app/tests/test_download.py
git commit -m "fix(download): retry redescreve item cuja visao falhou"
```

### Task 2: Confirmação humana no manifesto, projeção e gate de promoção

**Files:**
- Modify: `app/core/asset_schema.py` (`normalize_episode_manifest`/`normalize_video_meta` se necessário)
- Modify: `app/factories/assets/catalog.py` (projeção/`_INDEX_KEYS` ou item builder)
- Modify: `app/factories/edit/broll_reuse.py` (`_flags`, `_promovivel`, `_item`)
- Test: `app/tests/test_assets_schema.py`, `app/tests/test_broll_reuse.py`

**Interfaces:**
- Consumes: item de episódio com campo top-level `human_reviewed` (`{"by": str, "at": str}`), mesmo padrão do `logo_ok` cru já lido por `broll_diag._logo_confirmado`.
- Produces: `flags = {revisado_humano: bool, descrito_visao: bool, sensitive: bool, ai_generated, licenca, duration_s}`; `_promovivel` exige `revisado_humano`.

- [ ] **Step 1: Write the failing tests**

```python
def test_human_reviewed_sobrevive_normalizacao_e_projecao(self):
    m = {"schema": "episode-assets/2", "episode": "ep1", "items": {"a"*40: {
        "file": "x.mp4", "sha1": "a"*40, "human_reviewed": {"by": "op", "at": "2026-12-18"},
        "visual": {"description": "ring", "tags": [], "read_by": "visao 2026-12-18"}}}}
    out = AS.normalize_episode_manifest(m)
    self.assertEqual(out["items"]["a"*40]["human_reviewed"]["by"], "op")

def test_read_by_da_visao_sem_confirmacao_humana_nao_promove(self):
    item = {"flags": {"revisado_humano": False, "descrito_visao": True, "sensitive": False,
                      "ai_generated": False, "licenca": "third-party"}, "arquivo": Path("x.mp4")}
    self.assertFalse(RU._promovivel(item))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `py -3.12 -m pytest app/tests/test_assets_schema.py app/tests/test_broll_reuse.py -k "human_reviewed or visao_sem_confirmacao" -q`
Expected: FAIL (`human_reviewed` ausente na saída e/ou `_promovivel` aceita `read_by`)

- [ ] **Step 3: Implement**

Preservar `human_reviewed` top-level na normalização do item de episódio (defaults continuam só `license/ai_generated`); incluí-lo na projeção do catálogo consumida por `broll_reuse.build_index`. Em `broll_reuse._flags`: `revisado_humano = bool(item.get("human_reviewed"))`, `descrito_visao = bool(visual.read_by)`. `_promovivel`: `usable()` vazio **e** `ai_generated is False` **e** `revisado_humano` **e** não-`sensitive`. Manter sugestões (RF8) para quem não promove.

- [ ] **Step 4: Run tests to verify they pass**

Run: `py -3.12 -m pytest app/tests/test_assets_schema.py app/tests/test_broll_reuse.py app/tests/test_assets_catalog.py -q`
Expected: PASS sem afrouxar asserts existentes (ajustar fixtures que assumiam `read_by` como revisão para incluir `human_reviewed` onde o teste espera promoção)

- [ ] **Step 5: Commit**

```bash
git add app/core/asset_schema.py app/factories/assets/catalog.py app/factories/edit/broll_reuse.py app/tests/test_assets_schema.py app/tests/test_broll_reuse.py
git commit -m "feat(broll): revisao humana gates reuse promotion"
```

### Task 3: Confirmar asset e encaixar no slot (gate determinístico)

**Files:**
- Create: `app/factories/edit/broll_fit.py`
- Modify: `app/factories/download/asset.py` (função `confirmar_asset`) ou `broll_fit.py` (decidir pelo menor acoplamento: escrita no manifesto do episódio vive em `core.cliplayout` via `load/save_episode_manifest`)
- Test: `app/tests/test_broll_fit.py` (novo)

**Interfaces:**
- Consumes: `broll_plan.parse_doc/render` (linhas do `broll.md`), manifesto do episódio, `human_reviewed` (Task 2).
- Produces: `motivo_encaixe(item: dict, arquivo_existe: bool, janela_s: float) -> str | None` (None = encaixável) e `encaixar(c, out_dir, version, n_slot, sha1) -> dict` que grava só `arquivo/src_start/status` da linha, atômico (`core.atomicio.write_text`).

- [ ] **Step 1: Write the failing tests**

```python
def test_sem_confirmacao_humana_nao_encaixa(self):
    item = item_base(human_reviewed=None, read_by="visao x")
    self.assertEqual(BF.motivo_encaixe(item, True, 2.0), "nao_confirmado")

def test_sensitive_e_ia_negam_com_motivo(self):
    self.assertEqual(BF.motivo_encaixe({**item_base(human_reviewed={"by":"o"}), "visual": {"sensitive": "logo"}}, True, 2.0), "sensivel")
    self.assertEqual(BF.motivo_encaixe(item_base(human_reviewed={"by": "o"}, ai_generated=True), True, 2.0), "ia")

def test_encaixe_so_toca_arquivo_src_e_status(self):
    antes = (md_path.read_text())
    BF.encaixar(...)
    depois = parse_doc(md_path.read_text())
    self.assertEqual([(r["inicio"], r["fim"], r["palavra"]) for r in depois], [ ... originais ... ])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 -m pytest app/tests/test_broll_fit.py -q`
Expected: FAIL (módulo inexistente)

- [ ] **Step 3: Implement**

`motivo_encaixe` na ordem: `arquivo_ausente` → `sem_manifesto` → `nao_confirmado` → `ia` → `sensivel` → `licenca_desconhecida` → `duracao_incoerente` (usar `_duracao_item`/`_coerencia_src` equivalentes de `broll_diag` — importar, não duplicar). `confirmar_asset(c, episode, sha1, by)` grava `human_reviewed={"by": by, "at": iso}` via `load/save_episode_manifest` (nunca inventa licença/`ai_generated`). `encaixar` recusa com o motivo sem escrever nada.

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 -m pytest app/tests/test_broll_fit.py app/tests/test_broll_diag.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/broll_fit.py app/tests/test_broll_fit.py
git commit -m "feat(broll): gate de encaixe apos confirmacao humana"
```

### Task 4 (ADIADA por decisão do usuário, 2026-12-18): Descoberta — listar candidatos por metadados (sem baixar)

**Files:**
- Create: `app/factories/download/discover.py`
- Modify: `app/factories/download/cli.py` (`register`: `broll-discover`)
- Test: `app/tests/test_broll_discover.py` (novo)

**Interfaces:**
- Produces: `listar_candidatos(query: str, *, shorts_only: bool = False, pool: int = 20, shortlist: int = 8, runner=subprocess.run) -> list[dict]` com `{id, url, title, channel, duration_s, width, height, is_short, score, janela_sugerida}`; CLI `clippia broll-discover --campaign <c> --clip <C##> [--slot N] [--shorts-only] [--pool 20]` imprime a lista (JSON com `--json`).
- Consumes (Task 5): a mesma lista; nenhum download nesta task.

- [ ] **Step 1: Write the failing tests**

```python
def test_lista_sem_baixar_e_filtra_shorts_por_metadado(self):
    chamadas = []
    out = discover.listar_candidatos("Jake Paul knockout", shorts_only=True, runner=fake_yt_dlp_flat(chamadas, fixture))
    self.assertTrue(all(c["is_short"] for c in out))          # url /shorts/ ou vertical
    self.assertFalse(any(cmd[0] == "ffmpeg" for cmd in chamadas))  # nada baixado

def test_lista_vazia_traz_motivo_sem_download(self):
    out = discover.listar_candidatos("zzz sem resultado", runner=fake_yt_dlp_flat([], []))
    self.assertEqual(out, [])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 -m pytest app/tests/test_broll_discover.py -q`
Expected: FAIL (módulo/comando inexistente)

- [ ] **Step 3: Implement**

Pool: `yt-dlp --flat-playlist --print "%(...)j"` (JSON por linha) sobre `ytsearch{pool}:<query>` — **nunca** o prefixo `youtube:shorts:`. Shortlist por termos em título/canal; enriquecer só a shortlist com info completa por URL (`--skip-download`, JSON) para `width/height/webpage_url/chapters/description`. `is_short = "/shorts/" in url or (height and width and height > width)`. `shorts_only` filtra por `is_short`. Score por presença dos termos (reusar `broll_reuse.tokens`); query vem da linha `pendente` do slot (CLI lê `broll.md` via `broll_plan.parse_doc`; sem `--slot`, lista todos os pendentes).

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 -m pytest app/tests/test_broll_discover.py -q`
Expected: PASS com runner fake (zero rede)

- [ ] **Step 5: Commit**

```bash
git add app/factories/download/discover.py app/factories/download/cli.py app/tests/test_broll_discover.py
git commit -m "feat(broll): lista candidatos por metadados antes de baixar"
```

### Task 5 (ADIADA por decisão do usuário, 2026-12-18): Descoberta — baixar o escolhido e registrar candidato

**Files:**
- Modify: `app/factories/download/discover.py` (`baixar_escolhido`, `janela_sugerida`)
- Modify: `app/factories/download/cli.py` (`broll-discover --pick <id>`)
- Test: `app/tests/test_broll_discover.py`

**Interfaces:**
- Consumes: saída de `listar_candidatos` (Task 4), `download_asset` (Task 1, com retry).
- Produces: `baixar_escolhido(c, clip_ref, candidato: dict, termos: list[str]) -> dict` (retorno de `download_asset` + `janela_s_sugerida`); candidato **não** confirmado e **não** encaixado.

- [ ] **Step 1: Write the failing tests**

```python
def test_janela_usa_capitulo_que_casa_com_os_termos(self):
    meta = {"chapters": [{"start_time": 95, "title": "Knockout replay"}], "description": ""}
    self.assertEqual(discover.janela_sugerida(meta, ["knockout"]), 95.0)

def test_sem_casamento_janela_zero_e_dur_teto_do_nucleo(self):
    self.assertEqual(discover.janela_sugerida({"chapters": []}, ["knockout"]), 0.0)
    # dur maior que DUR_MAX_S continua recusada pelo nucleo (SystemExit existente)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 -m pytest app/tests/test_broll_discover.py -k janela -q`
Expected: FAIL (`janela_sugerida` inexistente)

- [ ] **Step 3: Implement**

`janela_sugerida(meta, termos)`: primeiro capítulo cujo título contém qualquer termo; senão primeira ocorrência agrupada de termos na descrição (timestamp `mm:ss`); senão `0.0`. `baixar_escolhido` chama `download_asset(c, clip_ref, url, janela, dur=min(20, janela_do_slot), note=candidato["title"])`. Registrar uso no manifesto já é feito pelo núcleo; **não** confirmar nem encaixar aqui (Tasks 2–3).

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 -m pytest app/tests/test_broll_discover.py app/tests/test_download.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/factories/download/discover.py app/factories/download/cli.py app/tests/test_broll_discover.py
git commit -m "feat(broll): baixa escolhido da lista e registra candidato"
```

### Task 6: Fechamento — diagnóstico, PENDENCIAS e próximo comando

**Files:**
- Modify: `app/factories/edit/broll_diag.py` (`diagnosticar_slot`, `render_md`)
- Modify (se necessário): gerador de `PENDENCIAS.md` pós-make (localizar via `Select-String "PENDENCIAS" app` no início da task) para apontar `broll-discover`/confirmação
- Test: `app/tests/test_broll_diag.py`

**Interfaces:**
- Produces: por slot, campos `confirmado: bool`, `candidatos: [...]` (quando houver item no manifesto) e `proxima_acao` determinística: `ok` | `download-asset <url+start+dur> ...` (interino manual; `broll-discover` só quando as Tasks 4-5 adiadas entrarem) | `confirmar <sha>` | `encaixar`.

- [ ] **Step 1: Write the failing tests**

```python
def test_slot_pendente_aponta_descoberta_como_proxima_acao(self):
    d = diagnosticar_slots(...)  # slot pendente sem asset
    # INTERINO (Tasks 4-5 adiadas): proxima_acao = download manual via download-asset; NUNCA broll-discover (comando inexistente).
    self.assertIn("download-asset", d["slots"][0]["proxima_acao"])

def test_slot_baixado_nao_confirmado_aponta_confirmacao(self):
    ... item com read_by mas sem human_reviewed ...
    self.assertEqual(d["slots"][0]["classificacao"], "nao_confirmado")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3.12 -m pytest app/tests/test_broll_diag.py -k "proxima_acao or nao_confirmado" -q`
Expected: FAIL (campos ausentes)

- [ ] **Step 3: Implement**

Usar `_logo_confirmado`/`human_reviewed` do JSON cru (como hoje) para classificar `nao_confirmado` antes de `ok_limpo`; `render_md` ganha seção por slot com candidatos (arquivo/flags) e `proxima_acao`. Não mudar códigos de preflight existentes.

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3.12 -m pytest app/tests/test_broll_diag.py app/tests/test_workflow*.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/factories/edit/broll_diag.py app/tests/test_broll_diag.py
git commit -m "feat(broll): diagnostico aponta descoberta e confirmacao"
```

### Task 7 (ADIADA): Seed curado por campanha

**Files:** nenhum nesta execução.
**Pré-requisitos para abrir:** usuário confirmar campanha/episódio do drop e fornecer/validar a lista curada `{url,start,dur,note}`. Entrada usa apenas Tasks 1+4+5 (download curado direto, sem lista) + confirmações (Task 3) em lote. Não implementar junto com as Tasks 1–6.

---

## Self-review (executar ao terminar cada task)

- Spec §2 (divergência revisado) → Task 2. §6.3 lista primeiro → Tasks 4–5. §6.4 duas etapas → Tasks 2–3. §6.5 fechamento → Task 6. §11 decisões (Shorts por metadado, prosa, seed adiado) → Global Constraints + Tasks 4/7.
- Nenhuma task altera `segments`/receita/paths; nenhum download antes da escolha; nenhum `ok` sem `human_reviewed`.
