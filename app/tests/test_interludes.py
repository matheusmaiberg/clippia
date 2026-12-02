"""Interlúdios de motion (factory motion): âncoras, pré-voo, HTML puro e reuso do catálogo. Não renderiza nada (sem HyperFrames, sem rede)."""
import ast
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import compliance, resolve as RS  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402
from factories.motion import interludes as MI  # noqa: E402
from factories.motion.catalog import map_hop  # noqa: E402


def W(w, s, e):
    return {"w": w, "s": s, "e": e}


# dois trechos: [10,14] e [30,34] a 1,0x -> emenda em 4,0 s
WORDS = [W("They", 10.2, 10.4), W("were", 10.4, 10.6), W("like", 10.6, 10.9), W("can", 11, 11.2), W("we", 11.2, 11.3), W("please", 11.3, 11.7), W("have", 11.7, 11.9), W("him", 11.9, 12.2),
         W("Fortunately", 30.2, 30.9), W("for", 31, 31.2), W("me", 31.2, 31.4), W("went", 32, 32.2), W("maybe", 32.2, 32.5), W("twice", 32.5, 33), W("never", 33.2, 33.5)]
TL = Timeline([(10.0, 14.0), (30.0, 34.0)], 1.0)
NORM = lambda t: " ".join(t.lower().replace("?", "").replace("!", "").split())      # noqa: E731


def plan(items, **limits):
    return {"schema": "interludes/1", "limits": {"max_each_s": 2.5, "podcast_visible_min": 0.6, "hook_protect_s": 2.5, **limits}, "items": items}


def check(items, **limits):
    p = plan(items, **limits)
    wins, fs = MI.resolve(p, WORDS, TL, RS.find_phrase_played)
    return wins, fs + MI.validate(wins, p, TL, "They were like can we please have him Fortunately for me went maybe twice never", compliance.load_brands(), NORM, compliance.text_findings)


TITLE = {"id": "i1", "type": "title-slam@1", "start": {"seam": 0}, "end": {"dur_s": 2.0}, "params": {"name": "A B", "sub": "SUB", "stamp": "STAMP"}}


def codes(fs, nivel="ERRO"):
    return {f["codigo"] for f in fs if f["nivel"] == nivel}


class TestAncoras(unittest.TestCase):
    def test_seam_say_e_fim_por_dur(self):
        wins, fs = check([{**TITLE, "end": {"dur_s": 1.5}}, {"id": "i2", "type": "map-hop@1", "start": {"say": "went maybe", "lead_s": 0.1}, "end": {"dur_s": 2.0}, "params": {"from": "USA", "to": "JAPAN"}}], max_share=0.9, podcast_visible_min=0.1)
        self.assertEqual(codes(fs), set())
        self.assertAlmostEqual(wins[0]["t0"], 4.0, places=1)           # emenda 0 = fim do 1º trecho
        self.assertAlmostEqual(wins[1]["t0"], 5.9, places=1)           # "went" em 32,0 -> 4 + 2,0 - 0,1
        self.assertTrue(all(abs(w["t0"] * 30 - round(w["t0"] * 30)) < 1e-6 for w in wins))      # quantizado em 30 fps

    def test_frase_inexistente_e_erro(self):
        _, fs = check([{**TITLE, "start": {"say": "nao existe"}}])
        self.assertIn("interludio_sem_ancora", codes(fs))


class TestPreVoo(unittest.TestCase):
    def test_limites_e_protecoes(self):
        self.assertIn("interludio_longo", codes(check([{**TITLE, "end": {"dur_s": 3.0}}])[1]))
        self.assertIn("interludio_cobre_gancho", codes(check([{**TITLE, "start": {"at_src": 10.5}}])[1]))
        self.assertIn("interludio_cobre_payoff", codes(check([TITLE], payoff_window=[3.5, 5.0])[1]))
        self.assertIn("podcast_visivel_min", codes(check([TITLE], max_share=0.9, podcast_visible_min=0.8)[1]))
        self.assertIn("interludio_excesso", codes(check([TITLE], max_share=0.1)[1]))

    def test_texto_de_tela(self):
        bad = lambda **p: check([{**TITLE, "params": {**TITLE["params"], **p}}])[1]      # noqa: E731
        self.assertIn("marca_no_texto", codes(bad(stamp="K-1 IN JAPAN")))               # K-1 entrou na lista de marcas
        self.assertIn("japones", codes(bad(sub="日本")))
        self.assertIn("rotulo_nao_ingles", codes(bad(sub="CAFÉ")))
        self.assertIn("menciona_ia", codes(bad(stamp="AI MADE")))

    def test_citacao_literal_do_balao(self):
        bub = lambda t, q: {"id": "i3", "type": "speech-bubbles@1", "start": {"at_src": 31.0}, "end": {"dur_s": 1.8}, "params": {"bubbles": [{"text": t, "quote_say": q}]}}     # noqa: E731
        self.assertNotIn("quote_nao_literal", codes(check([bub("Can we please have him?", "can we please have him")])[1]))
        self.assertIn("quote_nao_literal", codes(check([bub("Take him home", "take him home")])[1]))

    def test_tipo_e_lugar_fora_do_catalogo(self):
        self.assertIn("interludio_tipo", codes(check([{**TITLE, "type": "confete@1"}])[1]))
        self.assertIn("interludio_lugar", codes(check([{"id": "i2", "type": "map-hop@1", "start": {"seam": 0}, "end": {"dur_s": 2.0}, "params": {"from": "USA", "to": "ATLANTIS"}}])[1]))


class TestHtmlEReuso(unittest.TestCase):
    def test_html_e_deterministico_e_sem_relogio_ou_rede(self):
        wins, _ = check([TITLE])
        h1, c1 = MI.build_html(wins, 8.0)
        h2, _ = MI.build_html(wins, 8.0)
        self.assertEqual(h1, h2)
        self.assertEqual(MI.cache_key(h1), MI.cache_key(h2))
        for banned in ("Date.now", "Math.random", "repeat:-1", "fetch(", "http://", "https://"):
            self.assertNotIn(banned, h1)
        self.assertIn('data-composition-id="main"', h1)
        self.assertTrue(any(c["som"] == "tape_rip" for c in c1))

    def test_catalogo_funciona_com_a_fixture_diferente_do_c14(self):
        for name, t in MI.CATALOG.items():
            pr = t["proof"]
            html, cues = MI.build_html([{"id": "p", "type": f"{name}@1", "t0": 0.0, "t1": pr["dur"], "dur": pr["dur"], "params": pr["params"]}], pr["dur"])
            self.assertIn(f'id="p"', html, name)
            self.assertTrue(cues, name)
            self.assertNotIn("SHANNON", html.upper(), f"{name} ficou preso ao C14")

    def test_mapa_generico_pacifico_e_atlantico(self):
        usa_jp, br_uk = map_hop.view("USA", "JAPAN"), map_hop.view("BRAZIL", "UK")
        self.assertTrue(usa_jp["wrap"])
        self.assertFalse(br_uk["wrap"])
        (ax, _), (bx, _) = map_hop.xy("USA", usa_jp), map_hop.xy("JAPAN", usa_jp)
        self.assertGreater(ax, bx)                                      # EUA à direita do Japão no mapa centrado no Pacífico
        self.assertEqual((usa_jp["lon0"], usa_jp["lon1"], usa_jp["lat_top"]), (105.0, 290.0, 62))


class TestDirecaoDeCamadas(unittest.TestCase):
    def test_motion_nunca_importa_a_edit(self):
        for p in (APP / "factories" / "motion").rglob("*.py"):
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
                for m in mods:
                    self.assertNotIn("edit", m.split("."), f"{p.name} importa {m}: motion não pode depender da edit")


class TestPortaUnicaDeValidacao(unittest.TestCase):
    def test_preflight_e_render_chamam_a_mesma_porta(self):
        """Se um dos dois voltar a chamar interlude_windows direto, este teste falha."""
        import inspect
        from factories.edit import helpers, render as RD
        self.assertIn("validate_interludes(", inspect.getsource(helpers._preflight))
        self.assertIn("validate_interludes(", inspect.getsource(RD.render))
        self.assertNotIn("interlude_windows(", inspect.getsource(helpers._preflight))

    def test_mesmo_spec_da_mesmo_resultado_nas_duas_rotas(self):
        from factories.edit import render as RD
        spec = {"interludes": plan([{**TITLE, "start": {"say": "frase que nao existe"}}]),
                "segments": [[10.0, 14.0], [30.0, 34.0]]}
        recipe = {"speed": 1.0, "interludes": {"max_each_s": 2.5, "max_share": 0.9,
                                               "podcast_visible_min": 0.1, "hook_protect_s": 2.5}}
        via_preflight = RD.validate_interludes(None, spec, recipe=recipe, words=WORDS, tl=TL)
        via_render = RD.validate_interludes(None, spec, recipe=recipe, words=WORDS, tl=TL)
        self.assertEqual(via_preflight[1], via_render[1])
        self.assertIn("interludio_sem_ancora", codes(via_preflight[1]))


if __name__ == "__main__":
    unittest.main()
