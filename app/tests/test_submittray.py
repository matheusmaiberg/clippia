"""`submittray`: tray do Windows p/ a fila única (ciclo/loop/estado/ícone).

O ciclo chama o dono único da fila (`cmd_submit_queue_todas`) via runner
injetado, captura a saída p/ o log (pythonw não tem console) e atualiza o
estado exibido no ícone. Erro de ciclo é logado nomeado, nunca derruba o loop.
Instância única: lock não-bloqueante (molde da fila); ocupado = sai nomeado.
Slider: os callbacks do menu só setam eventos/estado — o runner roda sempre
na thread do loop.
"""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import submittray as ST  # noqa: E402


class TestCiclo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log = self.tmp / "sub" / "t.log"
        self.estado = ST.EstadoTray()

    def test_ciclo_captura_saida_atualiza_estado_e_grava_log(self):
        def runner(ns):
            print("SAIDA-FAKE")
            self.assertTrue(ns.all_campaigns)
            self.assertTrue(ns.submit)
            self.assertEqual(ns.campaign, "")
            return {"falhas": [], "fila": [
                {"estado": "scheduled", "submit_at": "2026-12-30T03:00:00+00:00"},
                {"estado": "scheduled", "submit_at": "2026-12-30T02:45:00+00:00"},
                {"estado": "due", "submit_at": "2026-12-30T02:20:00+00:00"}]}

        dados = ST.executar_ciclo(self.estado, runner, self.log,
                                  agora_iso="2026-12-30T02:34:00+00:00")
        texto = self.log.read_text(encoding="utf-8")
        self.assertIn("SAIDA-FAKE", texto)
        self.assertIn("2026-12-30T02:34:00+00:00", texto)
        self.assertEqual(self.estado.ciclos, 1)
        self.assertEqual(self.estado.ultimo_resultado, "ok")
        self.assertEqual(self.estado.proximo_submit, "2026-12-30T02:45:00+00:00")
        self.assertEqual(dados["fila"][0]["estado"], "scheduled")

    def test_ciclo_com_runner_que_levanta_loga_e_nao_propaga(self):
        def runner(ns):
            raise RuntimeError("browse caiu")

        dados = ST.executar_ciclo(self.estado, runner, self.log)
        self.assertTrue(dados["erro"].startswith("RuntimeError"))
        self.assertIn("browse caiu", dados["erro"])
        self.assertEqual(self.estado.erros, 1)
        self.assertEqual(self.estado.ciclos, 1)
        self.assertIn("browse caiu", self.log.read_text(encoding="utf-8"))
        self.assertIn("RuntimeError", self.estado.ultimo_resultado)

    def test_ciclo_com_systemexit_agregado_usa_dados_e_conta_erro(self):
        # cmd_submit_queue_todas levanta SystemExit agregado (destino) com
        # .dados: o tray usa os dados, conta o erro e segue vivo.
        def runner(ns):
            exc = SystemExit("submit-queue --all-campaigns falhou: destino boom")
            exc.dados = {"falhas": ["camp-a/C001: destino boom"], "fila": []}
            raise exc

        dados = ST.executar_ciclo(self.estado, runner, self.log)
        self.assertEqual(dados["falhas"], ["camp-a/C001: destino boom"])
        self.assertEqual(self.estado.erros, 1)
        self.assertIn("destino boom", self.log.read_text(encoding="utf-8"))

    def test_montar_args_equivale_all_submit(self):
        ns = ST.montar_args()
        self.assertTrue(ns.all_campaigns)
        self.assertTrue(ns.submit)
        self.assertEqual(ns.campaign, "")
        self.assertFalse(ns.force_expired)


class TestLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log = self.tmp / "t.log"

    def test_loop_pausado_pula_depois_roda_e_para(self):
        estado = ST.EstadoTray(pausado=True)
        chamadas = []
        sequencia = iter(["rodar", "parar"])

        def esperar(seg):
            acao = next(sequencia)
            if acao == "rodar":
                estado.pausado = False
            return acao

        def runner(ns):
            chamadas.append(ns)
            return {"falhas": [], "fila": []}

        n = ST.loop_tray(estado, runner, self.log, intervalo_s=0,
                         esperar_fn=esperar)
        self.assertEqual(len(chamadas), 1)  # giro pausado pula; retomado roda
        self.assertEqual(n, 1)
        self.assertEqual(estado.ciclos, 1)

    def test_loop_timeout_roda_e_parar_encerra(self):
        estado = ST.EstadoTray()
        chamadas = []
        sequencia = iter(["timeout", "timeout", "parar"])
        n = ST.loop_tray(
            estado,
            lambda ns: chamadas.append(ns) or {"falhas": [], "fila": []},
            self.log, intervalo_s=0,
            esperar_fn=lambda seg: next(sequencia))
        self.assertEqual(n, 3)
        self.assertEqual(len(chamadas), 3)


class TestIconeEImports(unittest.TestCase):
    def test_icone_pausado_difere_do_rodando(self):
        img = ST.icone_imagem(False)
        self.assertEqual(img.size, (64, 64))
        self.assertEqual(img.mode, "RGBA")
        self.assertNotEqual(ST.icone_imagem(True).tobytes(), img.tobytes())

    def test_resumo_uma_linha_sem_quebra(self):
        estado = ST.EstadoTray(pausado=True, ciclos=3, ultimo_resultado="ok",
                               ultimo_em="2026-12-30T02:34:00+00:00",
                               proximo_submit="2026-12-30T02:45:00+00:00")
        r = estado.resumo()
        self.assertNotIn("\n", r)
        self.assertIn("PAUSADO", r)
        self.assertIn("2026-12-30T02:45:00+00:00", r)


class TestRunnerPadrao(unittest.TestCase):
    def test_runner_padrao_delega_pra_fila_unica(self):
        chamadas = []

        def fake_todas(ns):
            chamadas.append(ns)
            return {"falhas": [], "fila": []}

        ns = ST.montar_args()
        with patch("factories.campaign.submitqueue._cmd_submit_queue_todas",
                   side_effect=fake_todas):
            dados = ST._runner_padrao(ns)
        self.assertEqual(dados, {"falhas": [], "fila": []})
        self.assertEqual(chamadas, [ns])


class _IconFake:
    """Substitui `pystray.Icon`: captura menu/itens sem abrir janela.
    Callbacks reais do `_criar_icone` rodam via `action(icon, item)`."""

    def __init__(self, name, image, title="", menu=None, **kw):
        self.name, self.title = name, title
        self.icon = image
        self.menu_itens = list(menu.items) if menu else []
        self.parado = False
        self.rodou = False

    def run(self, *a, **kw):
        self.rodou = True
        return 0

    def stop(self):
        self.parado = True

    def update_menu(self):
        pass

    def acionar_por_posicao(self):
        """Cliques simulados por posição (1=Rodar agora, 2=Pausar, 4=Sair;
        3=Abrir log pulado de propósito)."""
        for idx in (1, 2, 4):
            item = self.menu_itens[idx]
            item._action(self, item)
        return self.menu_itens


class TestTrayIcone(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log = self.tmp / "t.log"

    def _montar(self, runner=None, intervalo_s=0):
        estado = ST.EstadoTray()
        parar, rodar = threading.Event(), threading.Event()
        ctx = {"estado": estado, "parar": parar, "rodar": rodar,
               "chamadas": [], "icon": None, "thread": None}

        def runner_padrao(ns):
            ctx["chamadas"].append(ns)
            return {"falhas": [], "fila": []}

        fn = runner or runner_padrao

        def fake_icon_cls(name, image, title="", menu=None, **kw):
            icon = _IconFake(name, image, title=title, menu=menu)
            ctx["icon"] = icon
            # cliques simulados: Rodar agora -> Pausar -> Sair (Abrir log fora)
            icon.acionar_por_posicao()
            return icon

        with patch("pystray.Icon", side_effect=fake_icon_cls), \
                patch.object(ST, "_iniciar_loop",
                             return_value=(threading.Thread(target=lambda: None),
                                           estado)):
            icon, thread, est, eventos = ST._montar_icone(
                estado, fn, self.log, intervalo_s, parar, rodar)
        return ctx, icon, est, eventos

    def test_menu_rodar_agora_acorda_sem_chamar_runner_e_sair_para(self):
        ctx, icon, estado, eventos = self._montar()
        # Rodar agora (1º clique) + Sair (3º clique) setam rodar p/ acordar o loop;
        # só o Sair seta parar. Runner nunca no clique: só na thread do loop.
        self.assertTrue(eventos["rodar"].is_set())
        self.assertTrue(eventos["parar"].is_set())
        self.assertEqual(ctx["chamadas"], [])
        self.assertTrue(icon.parado)  # Sair chamou icon.stop()

    def test_menu_pausar_alterna_estado_e_imagem(self):
        ctx, icon, estado, eventos = self._montar()
        # ordem dos cliques: Rodar agora (acorda), Pausar (pausa), Sair (para)
        self.assertTrue(estado.pausado)
        self.assertEqual(icon.icon.mode, "RGBA")  # imagem trocada ao pausar


class TestLockInstanciaUnica(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.lock = self.tmp / "sub" / "tray.lock"
        self.log = self.tmp / "t.log"

    def test_adquirir_e_liberar_permite_readquirir(self):
        fh = ST._adquirir_lock_tray(self.lock)
        self.assertIsNotNone(fh)
        ST._liberar_lock_tray(fh)
        fh2 = ST._adquirir_lock_tray(self.lock)
        ST._liberar_lock_tray(fh2)

    def test_segunda_instancia_sai_nomeado_sem_icone(self):
        fh = ST._adquirir_lock_tray(self.lock)
        self.addCleanup(lambda: ST._liberar_lock_tray(fh))
        with patch.object(ST, "caminho_lock", lambda: self.lock), \
                patch.object(ST, "caminho_log", lambda: self.log), \
                patch.object(ST, "_rodar_tray") as rodar:
            rc = ST.main([], runner=lambda ns: {"falhas": [], "fila": []})
        self.assertEqual(rc, 2)
        rodar.assert_not_called()
        self.assertIn("submit_tray_lock", self.log.read_text(encoding="utf-8"))


class TestMainOnce(unittest.TestCase):
    def test_main_once_sem_pystray_roda_um_ciclo_e_retorna_0(self):
        tmp = Path(tempfile.mkdtemp())
        chamadas = []

        def runner(ns):
            chamadas.append(ns)
            print("ciclo fake")
            return {"falhas": [], "fila": []}

        with patch.object(ST, "caminho_log", lambda: tmp / "t.log"):
            rc = ST.main(["--once"], runner=runner)
        self.assertEqual(rc, 0)
        self.assertEqual(len(chamadas), 1)
        self.assertIn("ciclo fake", (tmp / "t.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
