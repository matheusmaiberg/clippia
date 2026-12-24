"""crsubmit: payload/plano/executar com fetch falso + codec WS do CDP (sem rede, sem navegador real)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import crsubmit as CR  # noqa: E402

CID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
YT = "https://www.youtube.com/shorts/fRUKgpnpzoU"
IG = "https://www.instagram.com/reel/Dg8C9I7ytra/"


class Payload(unittest.TestCase):
    def test_corpo_observado_no_bundle(self):
        self.assertEqual(CR.montar_payload(CID, YT), {"campaignId": CID, "url": YT})
        self.assertEqual(CR.montar_payload(CID, YT, "draft-1"),
                         {"campaignId": CID, "url": YT, "submissionDraftId": "draft-1"})

    def test_normalizar_watch_e_shorts_mesmo_video(self):
        self.assertEqual(CR.normalizar_url("https://www.youtube.com/watch?v=fRUKgpnpzoU&t=3"), YT)
        self.assertEqual(CR.normalizar_url(YT + "/"), YT)
        self.assertEqual(CR.normalizar_url("  " + IG + " "), IG.rstrip("/"))


class PlanoExecutar(unittest.TestCase):
    def test_dedupe_servidor_e_ledger_sem_fetch(self):
        itens = [("youtube", YT), ("instagram", IG)]
        plano = CR.planejar(itens, CID, servidor_norm={CR.normalizar_url(IG)},
                            ledger_norm={CR.normalizar_url(YT)})
        chamadas = []
        res = CR.executar(lambda m, p, c=None: chamadas.append((m, p, c)) or (201, {}), CID, plano)
        self.assertEqual(chamadas, [])
        self.assertTrue(all(r["ok"] and r["acao"] == "pular" for r in res))

    def test_planejar_duplicado_no_mesmo_plano_so_um_post(self):
        plano = CR.planejar([("youtube", YT), ("youtube", YT + "/")], CID)
        self.assertEqual([i["acao"] for i in plano], ["submeter", "pular"])
        chamadas = []
        CR.executar(lambda m, p, c=None: chamadas.append(c) or (201, {"success": True, "data": {"id": "s1"}}), CID, plano)
        self.assertEqual(len(chamadas), 1)

    def test_ok_extrai_id_e_falha_nao_para_as_outras(self):
        plano = CR.planejar([("youtube", YT), ("instagram", IG)], CID)
        vistos = []

        def fake(metodo, path, corpo=None):
            vistos.append((metodo, path, corpo))
            if corpo["url"] == YT:
                return 201, {"success": True, "data": {"id": "sub-1", "campaignId": CID}}
            return 422, {"success": False, "error": {"code": "VALIDATION", "message": "duplicate_post"}}

        res = CR.executar(fake, CID, plano)
        self.assertEqual([v[0] for v in vistos], ["POST", "POST"])
        self.assertTrue(all(v[1] == CR.API_SUBMISSOES for v in vistos))
        self.assertEqual(vistos[0][2], {"campaignId": CID, "url": YT})
        self.assertTrue(res[0]["ok"] and res[0]["submission_id"] == "sub-1" and res[0]["http"] == 201)
        self.assertFalse(res[1]["ok"] and "duplicate_post" in res[1]["erro"])

    def test_excecao_de_fetch_vira_resultado_e_segue(self):
        plano = CR.planejar([("youtube", YT), ("instagram", IG)], CID)

        def fake(metodo, path, corpo=None):
            if corpo["url"] == YT:
                raise ConnectionError("aba caiu")
            return 200, {"success": True, "data": {"id": "sub-2"}}

        res = CR.executar(fake, CID, plano)
        self.assertFalse(res[0]["ok"])
        self.assertIn("aba caiu", res[0]["erro"])
        self.assertTrue(res[1]["ok"])


def _frame_servidor(carga: bytes, opcode=1, fin=True) -> bytes:
    b0 = (0x80 if fin else 0) | opcode
    n = len(carga)
    if n < 126:
        cab = bytes([b0, n])
    elif n <= 0xFFFF:
        cab = bytes([b0, 126]) + n.to_bytes(2, "big")
    else:
        cab = bytes([b0, 127]) + n.to_bytes(8, "big")
    return cab + carga


class _SockFalso:
    def __init__(self, dados: bytes):
        self.dados = bytearray(dados)
        self.enviado = bytearray()

    def recv(self, n):
        if not self.dados:
            raise socket_timeout()
        out = bytes(self.dados[:n])
        del self.dados[:n]
        return out

    def sendall(self, b):
        self.enviado.extend(b)

    def settimeout(self, t):
        pass


def socket_timeout():
    import socket as _s
    return _s.timeout("sem mais dados")


class CodecWS(unittest.TestCase):
    def test_montar_frame_cliente_mascarado(self):
        payload = b"ola"
        frame = CR._montar_frame(payload, b"\x01\x02\x03\x04")
        self.assertEqual(frame[0], 0x81)
        self.assertEqual(frame[1], 0x80 | 3)
        desmascarado = bytes(b ^ frame[2 + i % 4] for i, b in enumerate(frame[6:]))
        self.assertEqual(desmascarado, payload)

    def test_receber_ignora_ping_e_junta_fragmentos(self):
        msg = json.dumps({"id": 7, "result": {"x": 1}}).encode()
        dados = _frame_servidor(b"pi", opcode=9) \
            + _frame_servidor(msg[:10], opcode=1, fin=False) \
            + _frame_servidor(msg[10:], opcode=0, fin=True)
        cdp = object.__new__(CR._CDP)
        cdp.sock = _SockFalso(dados)
        cdp.leitor = CR._Leitor(cdp.sock)
        self.assertEqual(cdp._receber_msg(), {"id": 7, "result": {"x": 1}})
        # pong foi enviado (frame do cliente, opcode 10 no primeiro byte)
        self.assertEqual(cdp.sock.enviado[0] & 0x0F, 10)


class _CDPFalso:
    def __init__(self, ws):
        self.ws = ws
        self.chamadas = []
        self.fechado = False

    def chamar(self, metodo, params=None, timeout=60):
        self.chamadas.append(metodo)
        return {}

    def fechar(self):
        self.fechado = True


class CdpAttach(unittest.TestCase):
    def test_normalizar_cdp_url(self):
        self.assertEqual(CR.normalizar_cdp_url(""), "")
        self.assertEqual(CR.normalizar_cdp_url("9222"), "http://127.0.0.1:9222")
        self.assertEqual(CR.normalizar_cdp_url("127.0.0.1:9223/"), "http://127.0.0.1:9223")
        self.assertEqual(CR.normalizar_cdp_url("http://localhost:9222/"), "http://localhost:9222")
        self.assertEqual(CR.normalizar_cdp_url("auto"), "http://127.0.0.1:9222")
        self.assertEqual(CR.normalizar_cdp_url("browser"), "http://127.0.0.1:9222")

    def test_sessao_attach_abre_aba_e_fecha_sem_lancar_processo(self):
        import tempfile
        chamadas_http = []

        def http_fake(url, metodo="GET", timeout=10):
            chamadas_http.append((metodo, url))
            if url.endswith("/json/version"):
                return {"Browser": "Edge"}
            if "/json/new" in url:
                return {"id": "aba-1", "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/aba-1"}
            return {}

        lancou = []
        salvos = (CR._http_json, CR._CDP, CR.LAUNCH)
        CR._http_json, CR._CDP = http_fake, _CDPFalso
        CR.LAUNCH = lambda *a, **k: lancou.append(a) or (_ for _ in ()).throw(AssertionError("attach nao lanca processo"))
        try:
            with CR._Sessao(Path(tempfile.mkdtemp()), cdp_url="9222") as s:
                self.assertIsNotNone(s.cdp)
        finally:
            CR._http_json, CR._CDP, CR.LAUNCH = salvos
        self.assertEqual(lancou, [])
        self.assertIn(("PUT", "http://127.0.0.1:9222/json/new?about:blank"), chamadas_http)
        self.assertIn(("GET", "http://127.0.0.1:9222/json/close/aba-1"), chamadas_http)

    def test_attach_sem_cdp_disponivel_da_erro_acionavel_sem_fallback(self):
        import tempfile
        lancou = []
        salvos = (CR._http_json, CR.LAUNCH, CR.SLEEP)
        CR._http_json = lambda url, metodo="GET", timeout=10: (_ for _ in ()).throw(OSError("recusou"))
        CR.LAUNCH = lambda *a, **k: lancou.append(a)
        CR.SLEEP = lambda s: None
        try:
            with self.assertRaises(CR.CRSubmitError) as cm:
                CR._Sessao(Path(tempfile.mkdtemp()), cdp_url="9222")
        finally:
            CR._http_json, CR.LAUNCH, CR.SLEEP = salvos
        msg = str(cm.exception)
        self.assertIn("127.0.0.1:9222", msg)
        self.assertIn("--remote-debugging-port=9222", msg)
        self.assertIn("Não uso perfil dedicado/fallback automático", msg)
        self.assertEqual(lancou, [])  # não lança Edge dedicado como fallback



class BrowseSessaoMock(unittest.TestCase):
    def _run_ok(self, respostas):
        chamadas = []
        def run(cmd, capture_output=True, text=True, timeout=10):
            chamadas.append(list(cmd))
            # encontra resposta pelo subcomando
            for chave, saida in respostas:
                if chave in cmd:
                    return type("P", (), {"returncode": 0, "stdout": saida, "stderr": ""})()
            return type("P", (), {"returncode": 0, "stdout": "null", "stderr": ""})()
        return run, chamadas

    def test_browse_conectado_true_false(self):
        run_ok, _ = self._run_ok([("status", '{"connected": true, "pairingState": "connected"}')])
        self.assertTrue(CR.browse_conectado("browse", run=run_ok))
        run_no, _ = self._run_ok([("status", '{"connected": false}')])
        self.assertFalse(CR.browse_conectado("browse", run=run_no))
        def run_err(cmd, **kw):
            raise FileNotFoundError("sem browse")
        self.assertFalse(CR.browse_conectado("browse", run=run_err))

    def test_browse_sessao_abre_navega_avalia_e_fecha_so_a_aba(self):
        respostas = [
            ("new", '{"tab": 207532607, "url": "about:blank", "group": "agent-contentrewards"}'),
            ("navigate", '{"url": "https://contentrewards.com/c/campaigns/x", "status": 200}'),
            ("eval", '"https://contentrewards.com/c/campaigns/x"'),
            ("close", '{"closed": [207532607]}'),
        ]
        run, chamadas = self._run_ok(respostas)
        with CR.BrowseSessao(grupo="agent-contentrewards", browse_cmd="browse", run=run) as s:
            s.navegar("https://contentrewards.com/c/campaigns/x")
            self.assertEqual(s.href(), "https://contentrewards.com/c/campaigns/x")
        # abriu aba no grupo configurado
        self.assertTrue(any("tabs" in c and "new" in c and "--group" in c and "agent-contentrewards" in c and "--keepOpen" in c for c in chamadas))
        # fechou só a aba criada
        closes = [c for c in chamadas if "tabs" in c and "close" in c]
        self.assertEqual(len(closes), 1)
        self.assertIn("207532607", closes[0])

    def test_browse_sessao_erro_nomeado_quando_comando_falha(self):
        def run(cmd, capture_output=True, text=True, timeout=10):
            if "new" in cmd:
                return type("P", (), {"returncode": 0, "stdout": '{"tab": 99}', "stderr": ""})()
            return type("P", (), {"returncode": 2, "stdout": "", "stderr": "relay not connected"})()
        with CR.BrowseSessao(run=run) as s:
            with self.assertRaises(CR.CRSubmitError) as cm:
                s.avaliar("location.href")
        self.assertIn("browse (extensão) falhou", str(cm.exception))

    def test_fetch_api_via_contrato_browse(self):
        respostas = [
            ("new", '{"tab": 5}'),
            ("eval", '{"status": 200, "body": {"data": {"videos": []}}, "texto": ""}'),
            ("close", '{"closed":[5]}'),
        ]
        run, _ = self._run_ok(respostas)
        with CR.BrowseSessao(run=run) as s:
            status, body, _ = s.fetch_api("GET", "/api/submission/submissions/candidate-videos?campaignId=x")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"data": {"videos": []}})


class FactorySessao(unittest.TestCase):
    def test_auto_prefere_extension_quando_conectada(self):
        run_ok = lambda cmd, **kw: type("P", (), {"returncode": 0, "stdout": '{"connected": true}', "stderr": ""})()
        factory, modo = CR.criar_sessao_factory(browser="auto", browse_cmd="browse", browse_run=run_ok)
        self.assertEqual(modo, "extension")

    def test_auto_fallback_profile_quando_browse_indisponivel(self):
        run_no = lambda cmd, **kw: type("P", (), {"returncode": 0, "stdout": '{"connected": false}', "stderr": ""})()
        factory, modo = CR.criar_sessao_factory(browser="auto", browse_cmd="browse", browse_run=run_no)
        self.assertEqual(modo, "profile")

    def test_auto_cdp_quando_cdp_url(self):
        # não deve consultar browse quando cdp_url explícito
        def run_boom(cmd, **kw):
            raise AssertionError("não deveria consultar browse")
        factory, modo = CR.criar_sessao_factory(browser="auto", cdp_url="9222", browse_run=run_boom)
        self.assertEqual(modo, "cdp")

    def test_extension_explicita_sem_fallback(self):
        # mesmo desconectado, modo explícito fica extension (sem fallback silencioso)
        run_no = lambda cmd, **kw: type("P", (), {"returncode": 0, "stdout": '{"connected": false}', "stderr": ""})()
        factory, modo = CR.criar_sessao_factory(browser="extension", browse_cmd="browse", browse_run=run_no)
        self.assertEqual(modo, "extension")

    def test_modo_invalido_erro_nomeado(self):
        with self.assertRaises(CR.CRSubmitError) as cm:
            CR.criar_sessao_factory(browser="telepatia")
        self.assertIn("modo de browser desconhecido", str(cm.exception))


class SubmeterComSessaoFactory(unittest.TestCase):
    def test_submeter_usa_sessao_factory_injetada(self):
        chamadas = []

        class FakeSessao:
            modo = "extension"
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def navegar(self, url, timeout_s=30): chamadas.append(("nav", url))
            def href(self): return "https://contentrewards.com/c/campaigns/x"
            def avaliar(self, expr, timeout=60): raise AssertionError("não deveria avaliar direto")
            def fetch_api(self, metodo, path, corpo=None, timeout=60):
                chamadas.append((metodo, path, corpo))
                if metodo == "GET":
                    return 200, {"data": {"videos": []}}, ""
                return 201, {"success": True, "data": {"id": "sub-1"}}, ""

        res = CR.submeter(CID, [("youtube", YT)], sessao_factory=lambda: FakeSessao())
        self.assertEqual(res["resultados"][0]["ok"], True)
        self.assertEqual(res["resultados"][0]["submission_id"], "sub-1")
        self.assertEqual(chamadas[0][0], "nav")
        self.assertEqual(chamadas[1][0], "GET")

    def test_submeter_candidate_422_preserva_status_corpo_e_proxima_acao(self):
        class FakeSessao:
            modo = "extension"
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def navegar(self, url, timeout_s=30): return None
            def href(self): return "https://contentrewards.com/c/campaigns/x"
            def fetch_api(self, metodo, path, corpo=None, timeout=60):
                return 422, {"error": {"code": "validation_failed", "message": "campaignId invalido"}}, '{"error":"validation_failed"}'

        with self.assertRaises(CR.CRSubmitError) as cm:
            CR.submeter(CID, [("youtube", YT)], sessao_factory=lambda: FakeSessao())
        msg = str(cm.exception)
        self.assertIn("HTTP 422", msg)
        self.assertIn("validation_failed", msg)
        self.assertIn("campaignId invalido", msg)
        self.assertIn("proxima acao", msg)
        self.assertEqual(getattr(cm.exception, "codigo", ""), "candidate_videos_falhou")
        self.assertEqual(getattr(cm.exception, "status", None), 422)

    def test_submeter_candidate_422_sem_corpo_estruturado_preserva_texto(self):
        class FakeSessao:
            modo = "extension"
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def navegar(self, url, timeout_s=30): return None
            def href(self): return "https://contentrewards.com/c/campaigns/x"
            def fetch_api(self, metodo, path, corpo=None, timeout=60):
                return 422, None, "Unprocessable Entity: campaignId"

        with self.assertRaises(CR.CRSubmitError) as cm:
            CR.submeter(CID, [("youtube", YT)], sessao_factory=lambda: FakeSessao())
        self.assertIn("Unprocessable Entity: campaignId", str(cm.exception))

    def test_submeter_login_necessario_mensagem_extension(self):
        class FakeSessao:
            modo = "extension"
            def mensagem_login_necessario(self):
                return "faça login no navegador real conectado à extensão browse"
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def navegar(self, url, timeout_s=30): return None
            def href(self): return "https://contentrewards.com/login"
            def fetch_api(self, metodo, path, corpo=None, timeout=60):
                return 401, {"error": "unauth"}, ""

        with self.assertRaises(CR.LoginNecessario) as cm:
            CR.submeter(CID, [("youtube", YT)], sessao_factory=lambda: FakeSessao())
        self.assertIn("navegador real", str(cm.exception))
        self.assertNotIn("perfil dedicado", str(cm.exception))

    def test_garantir_login_com_sessao_factory(self):
        estados = {"n": 0}

        class FakeSessao:
            modo = "extension"
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def navegar(self, url, timeout_s=30): return None
            def href(self): return "https://contentrewards.com/c/campaigns/x"
            def fetch_api(self, metodo, path, corpo=None, timeout=60):
                estados["n"] += 1
                if estados["n"] < 2:
                    return 401, {}, ""
                return 200, {"data": {"videos": []}}, ""

        salvos = (CR.SLEEP,)
        CR.SLEEP = lambda s: None
        try:
            ok = CR.garantir_login(CID, sessao_factory=lambda: FakeSessao(), timeout_s=5)
        finally:
            (CR.SLEEP,) = salvos
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
