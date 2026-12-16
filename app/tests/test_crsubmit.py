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


if __name__ == "__main__":
    unittest.main()
