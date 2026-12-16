"""Rodada 7 (guillaume-dulude): pipeline automático por clipe — câmeras antes
do render (detecção do `faces --write`), template de clipe da campanha no
`campanha.json`, pasta nomeada pelo `--name` e submit no CR via provider.
Tudo em temp/fake: nenhuma escrita em Cortes real, nenhum render/post real.
"""
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.vision.autocam import comando_manual_faces, detectar_janelas  # noqa: E402

RECEITA_TRACKING = {
    "name": "podcasts/janela-elegante",
    "canvas": {"source_w": 1920},
    "framing": {"default_cx": 960},
    "layout": {},
    "tracking": {"enabled": True},
}
SEGS = [(0.0, 4.0), (6.0, 10.0)]


def detect_fake(src, t, roi, source_w, source_h=None, prefer=None):
    """Dois planos: cx 700 até 5s, 1200 depois (janela por trecho)."""
    return ((700.0 if t < 5 else 1200.0), 300.0)


class AutocamTests(unittest.TestCase):
    def test_janelas_cobrem_os_trechos(self):
        windows, _warns = detectar_janelas(Path("src.mp4"), SEGS, RECEITA_TRACKING,
                                           detect=detect_fake)
        self.assertTrue(windows)
        for a, b in SEGS:
            self.assertTrue(any(w[0] <= a and w[1] >= b for w in windows),
                            f"trecho {a}-{b} sem janela cobrindo: {windows}")

    def test_falha_do_detector_eh_erro_nomeado_com_comando_manual(self):
        def quebra(*_a, **_k):
            raise RuntimeError("mediapipe ausente")

        manual = comando_manual_faces("guillaume-dulude", clip="C004")
        with self.assertRaises(SystemExit) as cm:
            detectar_janelas(Path("src.mp4"), SEGS, RECEITA_TRACKING,
                             detect=quebra, comando_manual=manual)
        msg = str(cm.exception)
        self.assertIn("cameras_automaticas_falhou", msg)
        self.assertIn(manual, msg)
        self.assertIn("--write", msg)

    def test_nenhum_rosto_detectado_eh_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            detectar_janelas(Path("src.mp4"), SEGS, RECEITA_TRACKING,
                             detect=lambda *a, **k: None,
                             comando_manual="clippia faces --campaign x --clip C004 --write")
        self.assertIn("nenhum rosto detectado", str(cm.exception))

    def test_multirosto_vira_aviso_nomeado_sem_gate(self):
        # Wide 2 pessoas: `prefer` escolhe um rosto possivelmente errado; o aviso
        # nomeia o risco (antes: zero aviso). Detector fake reporta multi=True.
        def detect_multi(src, t, roi, source_w, source_h=None, prefer=None, multi=None):
            if multi is not None:
                multi.append(True)
            return (450.0, 300.0)

        _windows, warns = detectar_janelas(Path("src.mp4"), SEGS, RECEITA_TRACKING,
                                           detect=detect_multi)
        self.assertTrue(any("possivelmente errado" in w and "confira" in w for w in warns),
                        f"aviso multirosto ausente: {warns}")
        # Sem multi (assinatura curta antiga), nenhum aviso desse tipo.
        _w2, warns2 = detectar_janelas(Path("src.mp4"), SEGS, RECEITA_TRACKING,
                                       detect=detect_fake)
        self.assertFalse(any("multirosto" in w for w in warns2))

    def test_comando_manual_faces(self):
        self.assertEqual(comando_manual_faces("camp", spec="p/clip.yaml"),
                         "clippia faces --campaign camp --spec p/clip.yaml --write")
        self.assertEqual(comando_manual_faces("camp", clip="C004"),
                         "clippia faces --campaign camp --clip C004 --write")


def _campanha_com_clip_template(tmp: Path, bloco_clip: dict) -> Campaign:
    c = Campaign(tmp)
    cfg = c.config("campanha.json")
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"clip": bloco_clip}, ensure_ascii=False), encoding="utf-8")
    return c


BLOCO_GUILLAUME = {
    "eyebrow": "• DR. GUILLAUME DULUDE",
    "watermark": None,
    "hashtags": ["psychology", "communication"],
    "keywords": ["psychology", "communication", "Dr. Guillaume Dulude"],
    "caption_tpl": "{hook} Dr. Guillaume Dulude explains it. Follow for more.",
}


class TemplateCampanhaTests(unittest.TestCase):
    def test_policy_le_bloco_clip_e_aplica_no_spec(self):
        from core.policy import FilePolicy

        c = _campanha_com_clip_template(Path(tempfile.mkdtemp()), BLOCO_GUILLAUME)
        tpl = FilePolicy().load(c).clip_template
        self.assertFalse(tpl.vazio())
        spec = {"hook": ["Focus on my eyes only", "force their attention"],
                "title": "T", "nome": "Focus on my eyes", "segments": [[0, 1]]}
        aplicados = tpl.aplicar(spec)
        self.assertEqual(spec["overrides"]["hook"]["eyebrow"], "• DR. GUILLAUME DULUDE")
        self.assertIsNone(spec["overrides"]["watermark"]["file"])
        self.assertEqual(spec["hashtags"], ["psychology", "communication"])
        self.assertEqual(spec["keywords"],
                         ["psychology", "communication", "Dr. Guillaume Dulude"])
        self.assertEqual(spec["caption_short"],
                         "Focus on my eyes only force their attention "
                         "Dr. Guillaume Dulude explains it. Follow for more.")
        for campo in ("overrides.hook.eyebrow", "overrides.watermark.file",
                      "hashtags", "keywords", "caption_short"):
            self.assertIn(campo, aplicados)

    def test_explicito_do_autor_vence_template(self):
        from core.policy import FilePolicy

        c = _campanha_com_clip_template(Path(tempfile.mkdtemp()), BLOCO_GUILLAUME)
        tpl = FilePolicy().load(c).clip_template
        spec = {
            "hook": ["L1"], "title": "T", "nome": "N",
            "overrides": {"hook": {"eyebrow": ""}, "watermark": {"file": "minha.png"}},
            "hashtags": ["minha"], "keywords": ["minha"],
            "caption_short": "legenda do autor",
        }
        self.assertEqual(tpl.aplicar(spec), [])
        self.assertEqual(spec["overrides"]["hook"]["eyebrow"], "")
        self.assertEqual(spec["overrides"]["watermark"]["file"], "minha.png")
        self.assertEqual(spec["hashtags"], ["minha"])
        self.assertEqual(spec["caption_short"], "legenda do autor")

    def test_sem_bloco_clip_template_vazio_nao_aplica(self):
        from core.policy import FilePolicy

        c = Campaign(Path(tempfile.mkdtemp()))
        tpl = FilePolicy().load(c).clip_template
        self.assertTrue(tpl.vazio())
        spec = {"hook": ["L1"]}
        self.assertEqual(tpl.aplicar(spec), [])
        self.assertNotIn("overrides", spec)


class PastaNomeadaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)

    def test_ref_build_nomeia_pasta_nova_pelo_name(self):
        from core.cliplayout import clip_dir
        from factories.edit.cli import _ref_pasta_build

        ref = _ref_pasta_build(self.c, "C004", "Focus on my eyes")
        self.assertEqual(ref, "004 Focus on my eyes")
        pasta = clip_dir(self.c, ref)
        self.assertEqual(pasta.name, "004 Focus on my eyes")
        self.assertTrue(pasta.is_dir())

    def test_pasta_existente_nunca_renomeada_nem_quebrada(self):
        from core.cliplayout import parse_clip_ref
        from factories.edit.cli import _ref_pasta_build

        (self.c.cortes / "004").mkdir()                     # bare pré-existente
        cr = parse_clip_ref(self.c.root, _ref_pasta_build(self.c, "C004", "Focus on my eyes"))
        self.assertEqual(cr.folder.name, "004")             # existente vence, sem renomear

    def test_sem_name_mantem_ref_atual(self):
        from factories.edit.cli import _ref_pasta_build

        self.assertEqual(_ref_pasta_build(self.c, "C004", ""), "C004")
        self.assertEqual(_ref_pasta_build(self.c, "C004", "  "), "C004")


class _FakeSubmitProvider:
    """BrowserProvider fake do submit: _avaliar por marcador do JS embutido."""

    def __init__(self, texto="Campanha X\nEnviar clipe", *, com_botao=True, confirmar=True):
        self.texto = texto
        self.com_botao = com_botao
        self.confirmar = confirmar
        self.navigated = []
        self.acoes = []
        self.js_link = ""
        self.enviado = False

    def navigate(self, url, *, timeout_ms=30_000):
        self.navigated.append(url)

    def inner_text(self, selector="body"):
        return self.texto + (" Clipe enviado" if self.enviado and self.confirmar else "")

    def wait_for_text(self, text, *, timeout_ms=30_000):
        if not (self.enviado and self.confirmar and text in self.inner_text()):
            raise TimeoutError(str(text))

    def _avaliar(self, js):
        if "clippia-submit:abrir" in js:
            self.acoes.append("abrir")
            return self.com_botao
        if "clippia-submit:link" in js:
            self.acoes.append("link")
            self.js_link = js
            return True
        if "clippia-submit:requisitos" in js:
            self.acoes.append("requisitos")
            return "ok"
        if "clippia-submit:enviar" in js:
            self.acoes.append("enviar")
            self.enviado = True
            return True
        raise AssertionError(f"JS inesperado: {js[:80]}")


class SubmitCRTests(unittest.TestCase):
    EXT = "43c7d7af-dc09-44cd-a88a-72dfc9d61a30"
    URL = "https://www.youtube.com/watch?v=Ay5X9bWvgks"

    def test_fluxo_completo_confirma_clipe_enviado(self):
        from scraper.submit import run_submit

        prov = _FakeSubmitProvider()
        res = run_submit(prov, self.EXT, self.URL)
        self.assertEqual(res["status"], "enviado")
        self.assertEqual(res["confirmacao"], "Clipe enviado")
        self.assertEqual(prov.acoes, ["abrir", "link", "requisitos", "enviar"])
        self.assertEqual(prov.navigated,
                         [f"https://contentrewards.com/c/campaigns/{self.EXT}"])
        self.assertIn(self.URL, prov.js_link)               # link colado no campo

    def test_janela_expirada_eh_erro_nomeado_antes_de_clicar(self):
        from scraper.submit import SubmitError, run_submit

        prov = _FakeSubmitProvider("A janela expirada: submeta em até 30 min")
        with self.assertRaises(SubmitError) as cm:
            run_submit(prov, self.EXT, self.URL)
        self.assertEqual(cm.exception.code, "submit_janela_expirada")
        self.assertEqual(prov.acoes, [])

    def test_conta_barrada_eh_erro_nomeado(self):
        from scraper.submit import SubmitError, run_submit

        prov = _FakeSubmitProvider("App not approved for public posting")
        with self.assertRaises(SubmitError) as cm:
            run_submit(prov, self.EXT, self.URL)
        self.assertEqual(cm.exception.code, "submit_conta_barrada")

    def test_botao_ausente_e_sem_confirmacao_sao_nomeados(self):
        from scraper.submit import SubmitError, run_submit

        with self.assertRaises(SubmitError) as cm:
            run_submit(_FakeSubmitProvider(com_botao=False), self.EXT, self.URL)
        self.assertEqual(cm.exception.code, "submit_botao_nao_encontrado")

        with self.assertRaises(SubmitError) as cm2:
            run_submit(_FakeSubmitProvider(confirmar=False), self.EXT, self.URL)
        self.assertEqual(cm2.exception.code, "submit_sem_confirmacao")

    def test_cmd_submit_usa_external_id_da_campanha(self):
        from factories.scraper.cli import cmd_submit

        root = Path(tempfile.mkdtemp())
        (root / "documentos").mkdir(parents=True)
        (root / "documentos" / "campanha.yaml").write_text(
            f"external_id: {self.EXT}\n", encoding="utf-8")
        c = Campaign(root)
        orig_find = Campaign.find
        Campaign.find = classmethod(lambda cls, name: c)
        try:
            prov = _FakeSubmitProvider()
            with redirect_stdout(StringIO()):
                res = cmd_submit(Namespace(campaign="guillaume-dulude", url=self.URL),
                                 provider=prov)
            self.assertEqual(res["external_id"], self.EXT)
            self.assertEqual(res["status"], "enviado")
            self.assertTrue(prov.enviado)
        finally:
            Campaign.find = orig_find


class RenderDryCamerasETemplateTests(unittest.TestCase):
    """cmd_render (dry, pré-voo/render patcheados): spec com cameras [] ganha
    janelas detectadas + template da campanha ANTES do pré-voo, regravado."""

    def _rodar(self, spec_extra=None, bloco_clip=None):
        import factories.edit.cli as EC
        import factories.edit.render as RD
        import factories.edit.resolve as RS
        import factories.vision.face as VF

        root = Path(tempfile.mkdtemp())
        c = Campaign(root)
        vdir = c.cortes / "004 Focus on my eyes" / "_fontes" / "a"
        vdir.mkdir(parents=True)
        spec = {
            "schema": "clip/1", "id": "C004", "campaign": "fake-campanha",
            "episode": "ep1", "recipe": "podcasts/janela-elegante",
            "source": "src.mp4", "segments": [[0.0, 4.0], [6.0, 10.0]],
            "cameras": [], "hook": ["Focus on my eyes only"],
            "title": "Título", "nome": "Focus on my eyes", "snap_report": [],
        }
        spec.update(spec_extra or {})
        spec_p = vdir / "clip.json"
        spec_p.write_text(json.dumps(spec), encoding="utf-8")
        if bloco_clip is not None:
            cfg = c.config("campanha.json")
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text(json.dumps({"clip": bloco_clip}), encoding="utf-8")

        capturado = {}

        def _pf(c_, spec_, recipe_, words_, out_dir_, a_, **kw):
            capturado["spec"] = json.loads(json.dumps(spec_))
            capturado["out_dir"] = str(out_dir_)

        orig = (EC._preflight, RD.render, RD.find_source, RS.load_words,
                VF.detect_center, Campaign.find)
        EC._preflight = _pf
        RD.render = lambda *a, **k: {"recipe": "podcasts/janela-elegante",
                                     "mp4": root / "x.mp4", "final_dur": 8.0,
                                     "warnings": [], "wall_s": 0}
        RD.find_source = lambda *a, **k: Path("src.mp4")
        RS.load_words = lambda *a, **k: []
        VF.detect_center = detect_fake
        Campaign.find = classmethod(lambda cls, name: c)
        try:
            a = Namespace(campaign="fake-campanha", spec=str(spec_p), recipe=None,
                          version="", contact_sheet=False, no_snap=True)
            with redirect_stdout(StringIO()):
                EC.cmd_render(a)
        finally:
            (EC._preflight, RD.render, RD.find_source, RS.load_words,
             VF.detect_center, Campaign.find) = orig
        return spec_p, capturado

    def test_render_ganha_cameras_cobrindo_trechos_e_regrava_spec(self):
        spec_p, cap = self._rodar()
        gravado = json.loads(spec_p.read_text(encoding="utf-8"))
        self.assertTrue(gravado["cameras"])
        for a, b in SEGS:
            self.assertTrue(any(w[0] <= a and w[1] >= b for w in gravado["cameras"]))
        self.assertEqual(cap["spec"]["cameras"], gravado["cameras"])  # ANTES do pré-voo

    def test_render_aplica_template_da_campanha(self):
        spec_p, cap = self._rodar(bloco_clip=BLOCO_GUILLAUME)
        self.assertEqual(cap["spec"]["overrides"]["hook"]["eyebrow"],
                         "• DR. GUILLAUME DULUDE")
        self.assertIsNone(cap["spec"]["overrides"]["watermark"]["file"])
        self.assertEqual(cap["spec"]["hashtags"], ["psychology", "communication"])
        gravado = json.loads(spec_p.read_text(encoding="utf-8"))
        self.assertEqual(gravado["caption_short"],
                         "Focus on my eyes only Dr. Guillaume Dulude explains it. Follow for more.")

    def test_render_preserva_override_explicito_do_autor(self):
        spec_p, cap = self._rodar(
            spec_extra={"overrides": {"hook": {"eyebrow": "• CUSTOM"}}},
            bloco_clip=BLOCO_GUILLAUME)
        self.assertEqual(cap["spec"]["overrides"]["hook"]["eyebrow"], "• CUSTOM")
        self.assertIsNone(cap["spec"]["overrides"]["watermark"]["file"])  # o resto do molde vale


if __name__ == "__main__":
    unittest.main()
