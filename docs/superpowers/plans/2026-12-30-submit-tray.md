# Submit Tray (ícone na bandeja do Windows) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar o polling agendado (que pisca CMD a cada 2min) por um tray residente `pythonw` com ícone na bandeja, loop interno de 120s sobre a fila única já existente, e Sair que para tudo.

**Architecture:** Módulo novo `app/factories/campaign/submittray.py` na mesma factory de `submitqueue`: estado exibível + ciclo capturado p/ log + loop com eventos (pausar/rodar agora/sair) testáveis sem `pystray` (import preguiçoso só no `main` com ícone). Ícone `pystray` + imagem PIL gerada; subida por tarefa de logon; tarefa de polling removida na troca.

**Tech Stack:** Python 3.12 (stdlib `threading`/`contextlib`), `pystray` (instalar no Python do usuário), `PIL` (já instalado).

**Spec:** `docs/superpowers/specs/2026-12-30-submit-tray-design.md`

## Global Constraints

- Zero console: processo `pythonw.exe`; `sys.stdout` pode ser `None` — todo ciclo roda com stdout/stderr redirecionados p/ o log.
- Crash-safety da fila não muda: o loop só chama o dono único `cmd_submit_queue` (`--all-campaigns --submit`) a cada 120s; estado continua em disco.
- Instância única via lock não-bloqueante (molde `_adquirir_lock_fila` de `submitqueue`); segunda instância sai nomeada, nunca duplica ícone/loop.
- `pystray` ausente hoje, `PIL` presente — instalar `pystray` no Python 3.12 do usuário faz parte da Task 2 (aprovado na opção A).
- Log: `<repo>/.cache/clippia/submit-tray.log`; lock: `<repo>/.clippia/submit-tray.lock`.

## Review Focus

- `pythonw` sem stdout: ciclo que imprime sem redirect quebra o processo — coberto pelo teste de captura de log da Task 1.
- Runner que levanta (browser deslogado/fechado num due real): erro nomeado no log+estado, loop continua no próximo ciclo (intent/teto são da fila, já testados em `test_submit_queue.py`).
- Segunda instância (duplo clique no atalho/logon): lock nomeado no log, sem segundo ícone.
- Pausa com janela de 30min vencendo: pausar é decisão do usuário no menu; item vira `expired` nomeado na retomada, nunca `--force-expired` automático — o skip pausado é logado.
- Processo morto no meio da sessão: ciclos param até o próximo logon (não-objetivo do spec); disco (`submit_at`/`job.json`) intacto garante retomada sem duplicar.

---

### Task 1: Núcleo do tray (estado, ciclo, loop, `--once`) sem `pystray`

**Files:**
- Create: `app/factories/campaign/submittray.py`
- Test: `app/tests/test_submittray.py`

**Interfaces:**
- Consumes: `factories.campaign.submitqueue.cmd_submit_queue_todas(a, submit_fn=None, resolver_todas=None) -> dict` com `dados["fila"]` (itens com `estado`, `submit_at`, `resultado`, `nota`, `campanha`) e `dados["falhas"]`.
- Produces:
  - `EstadoTray` (dataclass): campos `pausado=False`, `ciclos=0`, `erros=0`, `ultimo_em=""`, `ultimo_resultado="ainda sem ciclo"`, `proximo_submit=""`; métodos `resumo() -> str` (1 linha p/ tooltip) e `status_texto() -> str` (multi-linha p/ menu).
  - `montar_args() -> argparse.Namespace` equivalente a `--all-campaigns --submit` (agora real via `submitqueue._agora_iso("")`).
  - `executar_ciclo(estado, runner, log_path, agora_iso=None) -> dict`: chama `runner(montar_args())` com stdout capturado (StringIO); grava bloco com timestamp+saída no log (append, cria pastas); atualiza estado (`ciclos+1`, `ultimo_em`, `ultimo_resultado` = "ok" se `dados["falhas"]` vazio senão "falhas: N nomeada(s) no log", `proximo_submit` = menor `submit_at` entre itens `scheduled` ou ""); em exceção do runner: `erros+1`, resultado `erro <Tipo>: <msg>`, bloco no log, retorna `{"erro": ...}` sem propagar.
  - `loop_tray(estado, runner, log_path, *, intervalo_s=120, esperar_fn=None, parar_evento=None, rodar_evento=None) -> int` (ciclos executados): enquanto `esperar_fn` não disser `"parar"`: se não pausado, `executar_ciclo`; `acao = esperar_fn(intervalo_s)` (`"parar"|"rodar"|"timeout"`); `"rodar"` = próximo ciclo imediato. Default sem `esperar_fn`: cria/usar `parar_evento`/`rodar_evento` (o `main` passa os seus p/ os callbacks do menu) e espera fatiado (`parar.wait(1)` em loop até `intervalo_s`), retornando `"parar"` se `parar` setou, `"rodar"` se `rodar` setou (limpando `rodar`), senão `"timeout"` ao completar os 120s.
  - `icone_imagem(pausado=False)` (PIL): `Image` 64×64 RGBA; fundo escuro arredondado, "C" claro; ponto laranja se pausado.
  - `caminho_log() -> Path`, `caminho_lock() -> Path` (raiz = `Path(__file__).resolve().parents[3]`, molde `contentrewards.perfil_padrao`).
  - `main(argv=None, *, runner=None) -> int` com flags `--once`, `--interval-min` (default 2): `--once` roda 1 ciclo e imprime o resumo no stdout real (smoke), sem importar `pystray`. Sem `--once`, cai p/ Task 2 (`_rodar_tray`).

- [ ] **Step 1: Write the failing tests**

```python
def test_ciclo_captura_saida_atualiza_estado_e_grava_log(tmp_path):
    estado = ST.EstadoTray()
    def runner(ns):
        print("SAIDA-FAKE")
        assert ns.all_campaigns and ns.submit
        return {"falhas": [], "fila": [
            {"estado": "scheduled", "submit_at": "2026-12-30T03:00:00+00:00"},
            {"estado": "scheduled", "submit_at": "2026-12-30T02:45:00+00:00"}]}
    dados = ST.executar_ciclo(estado, runner, tmp_path / "t.log",
                              agora_iso="2026-12-30T02:34:00+00:00")
    assert "SAIDA-FAKE" in (tmp_path / "t.log").read_text(encoding="utf-8")
    assert estado.ciclos == 1 and estado.ultimo_resultado == "ok"
    assert estado.proximo_submit == "2026-12-30T02:45:00+00:00"

def test_ciclo_com_runner_que_levanta_loga_e_nao_propaga(tmp_path):
    estado = ST.EstadoTray()
    def runner(ns): raise RuntimeError("browse caiu")
    dados = ST.executar_ciclo(estado, runner, tmp_path / "t.log")
    assert dados["erro"].startswith("RuntimeError")
    assert estado.erros == 1 and "browse caiu" in (tmp_path / "t.log").read_text(encoding="utf-8")

def test_loop_pausado_pula_depois_roda_e_para():
    estado = ST.EstadoTray(pausado=True)
    chamadas = []
    sequencia = iter(["rodar", "parar"])
    def esperar(seg):
        acao = next(sequencia)
        if acao == "rodar": estado.pausado = False
        return acao
    def runner(ns): chamadas.append(ns); return {"falhas": [], "fila": []}
    ST.loop_tray(estado, runner, log_path_tmp, intervalo_s=0, esperar_fn=esperar)
    assert len(chamadas) == 1  # 1º giro pausado (skip), 2º roda, 3º para

def test_icone_pausado_difere_do_rodando():
    assert ST.icone_imagem(False).size == (64, 64)
    assert ST.icone_imagem(True).tobytes() != ST.icone_imagem(False).tobytes()

def test_main_once_sem_pystray_roda_um_ciclo_e_retorna_0(tmp_path, monkeypatch):
    monkeypatch.setattr(ST, "caminho_log", lambda: tmp_path / "t.log")
    chamadas = []
    rc = ST.main(["--once"], runner=lambda ns: chamadas.append(ns) or {"falhas": [], "fila": []})
    assert rc == 0 and len(chamadas) == 1
```

- [ ] **Step 2: Run tests to verify RED**

Run: `py -3.12 -I -X utf8 -m pytest app/tests/test_submittray.py -q`
Expected: FAIL — módulo `submittray` não existe.

- [ ] **Step 3: Implement `submittray.py` (Task 1 scope)**

Módulo enxuto: docstring com o desenho; `EstadoTray`; `montar_args`; `executar_ciclo` (redirect p/ StringIO + append no log com header `=== ciclo <iso> ===`); `loop_tray` com `esperar_fn` injetável e default fatiado em `parar.wait(1)`; `icone_imagem` via PIL; `caminho_log`/`caminho_lock`; `main --once` (sem `pystray`). Nada de `print` fora do redirect/`--once`.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `py -3.12 -I -X utf8 -m pytest app/tests/test_submittray.py app/tests/test_submit_queue.py -q`
Expected: PASS (novos + fila intacta).

- [ ] **Step 5: Commit**

```bash
git add app/factories/campaign/submittray.py app/tests/test_submittray.py
git commit -m "feat(submit): núcleo do tray (ciclo/loop/estado) testável sem pystray"
```

### Task 2: Ícone `pystray`, instalação, smoke real e troca do agendador

**Files:**
- Modify: `app/factories/campaign/submittray.py` (só `_rodar_tray` + `main` sem `--once`)
- Test: `app/tests/test_submittray.py` (adicionar: `main --once` já coberto na Task 1; ícone real só no smoke)

**Interfaces:**
- Consumes: tudo da Task 1.
- Produces:
  - `_rodar_tray(estado, runner, log_path, intervalo_s, lock_fh) -> None`: import preguiçoso de `pystray`; `Icon("clippia-submit", icone_imagem(...), title=estado.resumo(), menu=Menu(...))`; thread daemon roda `loop_tray` com eventos reais; itens de menu chamam callbacks que setam `rodar`/`pausado`/`parar` e atualizam `icon.icon`/`icon.title` (pausado troca imagem); "Abrir log" = `os.startfile(log_path)`; "Sair" = `parar.set(); icon.stop()`. `icon.run()` bloqueia até sair; ao sair, `parar.set()` final e libera lock no `finally` do `main`.
  - `main` sem `--once`: adquire lock (ocupado = loga `submit_tray_lock:` nomeado no log e retorna 2, sem ícone), roda `_rodar_tray`; `finally` libera o lock. Runner default = `SQ.cmd_submit_queue_todas`.

- [ ] **Step 1: Instalar dependência e provar import**

Run: `py -3.12 -m pip install pystray` + `py -3.12 -c "import pystray; print(pystray.__file__)"`
Expected: import OK no Python 3.12 do usuário.

- [ ] **Step 2: Smoke do ciclo real antes do ícone**

Run (cwd `app/`): `py -3.12 -X utf8 -m factories.campaign.submittray --once`
Expected: exit 0 imprimindo resumo; estado real hoje = `due=0` (conferir antes com `clippia submit-queue --all-campaigns` list-only; se houver due real, o `--once` submete de verdade — acompanhar nesse caso).

- [ ] **Step 3: Implementar `_rodar_tray`/`main` completo**

Conforme Interfaces. Callbacks de menu nunca chamam runner direto (só eventos/estado) — o runner roda sempre na thread do loop, igual ao desenho.

- [ ] **Step 4: Subir o tray real e trocar o agendador**

```powershell
Start-Process "C:\Users\mathe\AppData\Local\Programs\Python\Python312\pythonw.exe" `
  -ArgumentList "-X utf8 -m factories.campaign.submittray" `
  -WorkingDirectory "C:\Users\mathe\Videos\clipping\app" -WindowStyle Hidden
```

Esperado: processo `pythonw` vivo, `<repo>/.clippia/submit-tray.lock` travado, 1º bloco no log. Então: `Unregister-ScheduledTask "Clippia SubmitQueue"` (polling) e registrar `Clippia SubmitTray` (trigger `Once` no logon via `New-ScheduledTaskTrigger -AtLogOn`, mesma ação `pythonw`, `MultipleInstances IgnoreNew`), conferir `State=Ready` e ação exata. Não disparar a de logon (o processo já está subindo).

- [ ] **Step 5: Run tests + commit**

Run: `py -3.12 -I -X utf8 -m pytest app/tests/test_submittray.py app/tests/test_submit_queue.py app/tests/test_nextstep.py -q`
Expected: PASS. Commit: `feat(submit): tray do Windows com ícone na bandeja (substitui polling CMD)`.
