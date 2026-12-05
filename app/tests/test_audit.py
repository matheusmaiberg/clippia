"""Auditoria de erros (factory `audit`, contrato errors/1): funções puras, sem disco/rede/modelo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402
from factories.audit import audit  # noqa: E402


def report_paths():
    """Caminhos de metadados do clipe, sempre derivados de settings/*.yaml."""
    s = settings.load()
    cortes = s.paths.pastas["cortes"]
    meta = s.naming.clipes["metadados"]
    base = f"{cortes}/C01/{meta}"
    return f"{base}/clip.json", f"{base}/preflight.md", f"{base}/split.score.json"


def recipe():
    return {"schema": "recipe/1", "name": "podcasts/split",
            "post": {"base_tags": ["DoubleCoverage"]},
            "cut_rules": {"min_total_s": 20, "max_total_s": 60},
            "layout": {"type": "split", "auto_photos": True, "fallback_q": ["fight", "ring", "boxing"],
                       "max_hold_s": 8.0}}


def spec():
    return {"schema": "clip/1", "id": "C01", "episode": "extraemily_corte",
            "source": "raw/extraemily_corte.mp4", "recipe": "podcasts/split",
            "segments": [[441.37, 475.1]], "hook": "sleigh", "title": "x",
            "u_start": "u0056", "u_end": "u0060", "aprovado": False,
            "split_auto": [{"start": 0.0, "end": 14.7, "person": "generica", "why": "fallback"}]}


def codes(fs):
    return {f["codigo"] for f in fs}


class TestPreflightEScore(unittest.TestCase):
    def test_parse_preflight(self):
        txt = ("# preflight\n\n- **AVISO** `palavrao` (0.0s): palavrão na legenda\n"
               "- **ERRO** `faixa_excluida` (12.5s): trecho proibido\n- nenhum achado\n")
        fs = audit.parse_preflight(txt)
        self.assertEqual([f["codigo"] for f in fs], ["palavrao", "faixa_excluida"])
        self.assertEqual([f["nivel"] for f in fs], ["AVISO", "ERRO"])
        self.assertEqual([f["origem"] for f in fs], ["preflight", "preflight"])
        self.assertEqual(fs[1]["t"], 12.5)

    def test_score_findings(self):
        sc = {"resultado": [{"metrica": "wpm", "valor": 86, "meta": "160 .. 330", "status": "aviso"},
                            {"metrica": "lufs_i", "valor": -14.0, "meta": "-14", "status": "ok"}]}
        fs = audit.score_findings(sc)
        self.assertEqual(codes(fs), {"wpm"})
        self.assertEqual(fs[0]["origem"], "clipscore")


class TestAuditoriaSpec(unittest.TestCase):
    def test_diagnostico_do_c01(self):
        fs = audit.audit_spec(spec(), recipe(), expected_recipe="gaming/split-uefn",
                              subjects=["EMIRU", "ExtraEmily"], hashtags=["fortnitecreative", "uefn"],
                              fontes=["raw/emily_2944718982_15071-22636.mp4"],
                              post_text="#fortnitecreative #uefn Emiru and ExtraEmily")
        c = codes(fs)
        for esperado in ("receita_divergente", "fonte_fora_da_campanha", "hook_tipo_invalido",
                         "overlay_sem_sujeito", "foto_generica_receita", "hashtags_da_receita",
                         "portao_humano_pendente"):
            self.assertIn(esperado, c, esperado)
        acao = next(f["acao"] for f in fs if f["codigo"] == "foto_generica_receita")
        self.assertIn("gaming/split-uefn", acao)

    def test_receita_correta_sem_fotos_e_sem_ia(self):
        r = recipe()
        r.update({"name": "gaming/split-uefn", "post": {"base_tags": ["fortnitecreative", "uefn"]},
                  "layout": {"type": "split", "auto_photos": False, "fallback_q": [], "max_hold_s": 8.0}})
        s = spec()
        s.update({"recipe": "gaming/split-uefn", "source": "raw/emily_2944718982_15071-22636.mp4",
                  "hook": ["EMIRU PLAYS FORTNITE", "WITH EXTRAEMILY"], "split_auto": None, "aprovado": True})
        fs = audit.audit_spec(s, r, expected_recipe="gaming/split-uefn", subjects=["EMIRU", "ExtraEmily"],
                              hashtags=["fortnitecreative", "uefn"], fontes=[s["source"]])
        self.assertIn("split_sem_plano_fotos", codes(fs))
        self.assertNotIn("hook_tipo_invalido", codes(fs))

    def test_fases_obrigatorias(self):
        s = spec()
        s["segments"] = [[0, 10], [12, 22], [25, 35], [40, 50]]
        self.assertIn("fases_obrigatorias", codes(audit.audit_spec(s, recipe())))


class TestRelatorio(unittest.TestCase):
    def test_build_report_e_feedback(self):
        spec_path, preflight_path, score_path = report_paths()
        r = audit.build_report(
            campaign="fortnite-creative", clip="C01", episode="extraemily_corte",
            spec_path=spec_path, recipe_path="app/factories/edit/recipes/podcasts/split/recipe.json",
            preflight_path=preflight_path, score_path=score_path,
            spec=spec(), recipe=recipe(), preflight_text="- **AVISO** `gancho_sem_sujeito` (0.0s): sem nome\n",
            score={"resultado": [{"metrica": "visual_gap_max_s", "valor": 14.7, "meta": "<= 4.5", "status": "aviso"}]},
            expected_recipe="gaming/split-uefn", subjects=["EMIRU"], hashtags=["uefn"])
        self.assertEqual(r["schema"], "errors/1")
        self.assertGreaterEqual(r["resumo"]["erros"], 1)
        self.assertEqual(r["resumo"]["por_origem"]["clipscore"], 1)
        self.assertTrue(r["feedback"]["bloqueio"])
        self.assertEqual(r["feedback"]["bloquear_uids"], ["u0056", "u0060"])
        self.assertEqual(r["feedback"]["bloquear_trechos"], [[441.37, 475.1]])
        self.assertIn("gancho_sem_sujeito", r["feedback"]["penalizar_codigos"])
        self.assertEqual(r["sha1"], audit.build_report(
            campaign="fortnite-creative", clip="C01", episode="extraemily_corte",
            spec_path=spec_path, recipe_path="app/factories/edit/recipes/podcasts/split/recipe.json",
            preflight_path=preflight_path, score_path=score_path,
            spec=spec(), recipe=recipe(), preflight_text="- **AVISO** `gancho_sem_sujeito` (0.0s): sem nome\n",
            score={"resultado": [{"metrica": "visual_gap_max_s", "valor": 14.7, "meta": "<= 4.5", "status": "aviso"}]},
            expected_recipe="gaming/split-uefn", subjects=["EMIRU"], hashtags=["uefn"])["sha1"])
        self.assertIn("Feedback para a seleção", audit.to_markdown(r))


class TestFactory(unittest.TestCase):
    def test_contrato_e_comando(self):
        d = Path(__file__).resolve().parents[1] / "factories" / "audit"
        import json
        doc = json.loads((d / "factory.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "factory/1")
        self.assertEqual(doc["nome"], "audit")
        self.assertEqual(doc["comandos"], ["clip-audit"])
        self.assertIn("def register(sub)", (d / "cli.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
