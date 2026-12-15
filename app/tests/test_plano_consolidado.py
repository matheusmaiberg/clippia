"""Plano consolidado (fases 1-5): degrade de câmera, estado-antes-do-spec/retry mesmo id,
exit!=0 em falha, normalização de --id, spec persistido no preflight-only, parts_map,
referente (primeiro nome/overlay/ficha distinct==0), titulo_sem_lastro, categorias, doctor."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.atomicio import read_json, write_json  # noqa: E402
from factories.agents.swarm import cli as swarm_cli  # noqa: E402
from factories.agents.swarm import make  # noqa: E402
from factories.edit import camera, cli as edit_cli, helpers, people, preflight  # noqa: E402
from factories.edit.montar import _parts_map  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402
from tests.test_swarm_make_simple_plus import Base, Cliente  # noqa: E402


def _cameras_dir(d: Path, refs: dict[str, str]) -> Path:
    cfg = {cid: {"cx": 960, "ref": ref, "speaker": cid.upper()} for cid, ref in refs.items()}
    write_json(d / "cameras.json", cfg)
    return d


class CameraDegrade(unittest.TestCase):
    def test_refs_ausentes_degrada_sem_ffmpeg_e_all_or_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            d = _cameras_dir(Path(t), {"sean": "sean.jpg", "zach": "zach.jpg"})
            (d / "sean.jpg").write_bytes(b"x")                       # parcial: SÓ um ref existe
            wins, warns, segs = camera.plan(Path(t) / "src.mp4", [(10.0, 20.0)], d, 960.0)
            self.assertEqual(wins, [])
            self.assertEqual(segs, [(10.0, 20.0)])
            self.assertTrue(warns[0].startswith("[camera_refs_faltantes]"), warns)
            self.assertIn("zach.jpg", warns[0])
            self.assertEqual(camera.refs_faltantes(d), ["zach.jpg"])

    def test_ref_ilegivel_degrada_via_load_refs(self):
        with tempfile.TemporaryDirectory() as t:
            d = _cameras_dir(Path(t), {"sean": "sean.jpg"})
            (d / "sean.jpg").write_bytes(b"x")
            with mock.patch.object(camera, "load_refs", side_effect=RuntimeError("buffer vazio")), \
                    mock.patch.object(camera, "scene_cuts", side_effect=AssertionError("não pode chamar ffmpeg")):
                wins, warns, segs = camera.plan(Path(t) / "src.mp4", [(10.0, 20.0)], d, 960.0)
            self.assertEqual((wins, segs), ([], [(10.0, 20.0)]))
            self.assertIn("[camera_refs_faltantes]", warns[0])
            self.assertIn("sean.jpg", warns[0])

    def test_sem_cameras_json_refs_faltantes_vazio(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(camera.refs_faltantes(Path(t)), [])


class IdNormalizado(unittest.TestCase):
    def test_005_vira_c005(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "cortes").mkdir()
            c = SimpleNamespace(root=Path(t))
            self.assertEqual(edit_cli._normalizar_id(c, "005"), "C005")
            self.assertEqual(edit_cli._normalizar_id(c, "5"), "C005")
            self.assertEqual(edit_cli._normalizar_id(c, "C07"), "C007")
            with self.assertRaises(SystemExit):
                edit_cli._normalizar_id(c, "../fora")


class PersistirSpec(unittest.TestCase):
    def _clip_dir(self, d: Path) -> Path:
        out = d / "005 m315"
        out.mkdir(parents=True)
        return out

    def test_preflight_only_persiste_spec(self):
        with tempfile.TemporaryDirectory() as t:
            out = self._clip_dir(Path(t))
            p = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C005"}, out, "")
            self.assertTrue(p.is_file())
            self.assertEqual((p.name, p.parent.name), ("clip.yaml", "a"))
            from core.cliplayout import read_spec as _rs_pc
            self.assertEqual(_rs_pc(p)["id"], "C005")

    def test_nunca_sobrescreve_entregue(self):
        with tempfile.TemporaryDirectory() as t:
            out = self._clip_dir(Path(t))
            p1 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C005", "mark": 1}, out, "a")
            (out / "simple-a.mp4").write_bytes(b"entregue")
            p2 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C005", "mark": 2}, out, "a")
            self.assertNotEqual(p1, p2)
            self.assertEqual(p2.parent.name, "b")
            from core.cliplayout import read_spec as _rs_pc2
            self.assertEqual(_rs_pc2(p1)["mark"], 1)                # entregue intacto
            self.assertEqual(_rs_pc2(p2)["mark"], 2)


class PartsMap(unittest.TestCase):
    def test_cold_open_mapeia_origem_para_ordem_final(self):
        un = lambda uid, a, b: SimpleNamespace(uid=uid, start=a, end=b)  # noqa: E731
        idx = SimpleNamespace(units=[un("u1", 0, 10), un("u2", 10, 20), un("u3", 20, 30)], span=lambda a, b: ({"u1": 0, "u3": 2}[a], {"u1": 0, "u3": 2}[b]))
        idx.pos = {"u1": 0, "u2": 1, "u3": 2}
        segs = [(20.0, 30.0), (0.0, 10.0)]                          # cold open: u3 primeiro
        momento = {"parts": [{"role": "hook", "u_start": "u3", "u_end": "u3"}, {"role": "setup", "u_start": "u1", "u_end": "u1"}]}
        pm = _parts_map(idx, segs, 1.0, momento)
        self.assertEqual(pm["segments"][0]["unidades"], ["u3"])
        self.assertEqual(pm["segments"][0]["final_s"], [0.0, 10.0])
        self.assertEqual(pm["segments"][1]["final_s"], [10.0, 20.0])
        self.assertEqual(pm["partes"][0]["role"], "hook")
        self.assertEqual(pm["partes"][0]["final_s"], [0.0, 10.0])
        self.assertEqual(pm["partes"][1]["final_s"], [10.0, 20.0])
        md = preflight.parts_map_markdown({"parts_map": pm})
        self.assertIn("final 0.0-10.0s", md)
        self.assertIn("u3..u3", md)


def _script(sentences):
    words, t = [], 0.0
    for s in sentences:
        for w in s.split():
            words.append({"w": " " + w, "s": t, "e": t + 0.4, "p": 1})
            t += 0.5
        t += 0.3
    return preflight.build_script({"cameras": [[0.0, t, 960.0]]}, words, Timeline([(0.0, t)], 1.0))


class ReferenteNovo(unittest.TestCase):
    REG = {"petr-yan": {"nomes": ["Petr Yan", "Yan", "Peter"], "pasta": None},
           "sean": {"nomes": ["Sean OMalley"], "pasta": None}}

    def test_primeiro_nome_unico_conta(self):
        reg = {"george-foreman": {"nomes": ["George Foreman"], "pasta": None}}
        sc = _script(["George picked me to fight.", "He thought he won."])
        fs = preflight.findings(sc, [], reg)
        self.assertFalse(any(f["codigo"] == "pronome_sem_referente" for f in fs), fs)

    def test_primeiro_nome_ambiguo_nao_conta(self):
        reg = {"george-a": {"nomes": ["George Alpha"], "pasta": None},
               "george-b": {"nomes": ["George Beta"], "pasta": None}}
        sc = _script(["George picked me.", "He won."])
        fs = preflight.findings(sc, [], reg)
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" for f in fs), fs)

    def test_alias_e_overlay_contam(self):
        sc = _script(["Peter picked me.", "He is dangerous."])
        fs = preflight.findings(sc, [], self.REG)                    # alias 'Peter' falado
        self.assertFalse(any(f["codigo"] == "pronome_sem_referente" for f in fs), fs)
        sc2 = _script(["He is dangerous."])                          # nome só no overlay do hook
        fs2 = preflight.findings(sc2, ["PETR YAN IS DANGEROUS"], self.REG)
        self.assertFalse(any(f["codigo"] == "pronome_sem_referente" for f in fs2), fs2)

    def test_overlay_sozinho_nao_resolve_quando_ficha_sem_o_pronome(self):
        # Modo C22/006: tela diz MERAB, ficha não tem 'he' -> continua ERRO (ouvir o áudio).
        reg = {"merab": {"nomes": ["Merab"], "pasta": None}}
        sc = _script(["Mr. Rob's.", "He's a funny little bastard."])
        fs = preflight.findings(sc, ["MERAB"], reg, pronoun_referents={"him": ["merab"]})
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" and f["nivel"] == "ERRO" for f in fs), fs)
        # Sem ficha (mapa None), o nome único no overlay resolve como antes.
        fs2 = preflight.findings(sc, ["MERAB"], reg)
        self.assertFalse(any(f["codigo"] == "pronome_sem_referente" for f in fs2), fs2)

    def test_honorifico_nao_e_primeiro_nome(self):
        reg = {"zach": {"nomes": ["Zach", "Mr. Zach"], "pasta": None}}
        sc = _script(["Mr. Rob's arrived.", "He sat down."])
        fs = preflight.findings(sc, [], reg)
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" for f in fs), fs)

    def test_mapa_por_pronome_via_helpers(self):
        entries = [{"pronoun": "He", "refers_to": "Petr Yan"}, {"pronoun": "him", "refers_to": "Sean OMalley"}]
        pm = helpers._pronoun_referents(entries, self.REG)
        self.assertEqual(pm, {"he": ["petr-yan"], "him": ["sean"]})


class TituloECategoria(unittest.TestCase):
    def test_titulo_sem_lastro(self):
        words = [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 1} for i, w in enumerate("Sean talked about the fight yesterday.".split())]
        spec = {"title": "Sean vs Merab at 19"}
        fs = preflight.titulo_findings(spec, words, [(0.0, 10.0)])
        self.assertEqual([f["codigo"] for f in fs], ["titulo_sem_lastro"])
        self.assertEqual(fs[0]["nivel"], "AVISO")
        self.assertIn("Merab", fs[0]["msg"])
        self.assertIn("19", fs[0]["msg"])
        ok = preflight.titulo_findings({"title": "Sean talked"}, words, [(0.0, 10.0)])
        self.assertEqual(ok, [])

    def test_categorias(self):
        self.assertEqual(preflight.categoria("camera_refs_faltantes"), "estrutural")
        self.assertEqual(preflight.categoria("schema_tipo"), "estrutural")
        self.assertEqual(preflight.categoria("titulo_sem_lastro"), "factual")
        self.assertEqual(preflight.categoria("broll_obrigatorio"), "material_pendente")
        self.assertEqual(preflight.categoria("pronome_sem_referente"), "factual")


class RegistroSintetico(unittest.TestCase):
    def test_gatilhos_sem_registro_gera_entrada_sintetica(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "gatilhos.yaml").write_text(
                "schema: gatilhos/1\ncampanha: x\npessoas:\n  - nome: petr yan\n    alias: [yan, peter]\n", encoding="utf-8")

            class Fake:
                def documento(self, nome):
                    return d / nome
            orig = people.load_registry
            people.load_registry = lambda *a, **k: {}
            try:
                reg, pc = people.registro_efetivo(Fake())
            finally:
                people.load_registry = orig
            self.assertIn("petr-yan", reg)
            self.assertIn("peter", [n.lower() for n in reg["petr-yan"]["nomes"]])


class GatilhosAliasesPlural(unittest.TestCase):
    def test_loader_aceita_aliases_plural(self):
        from factories.effects.core.triggers import carregar_gatilhos
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "gatilhos.yaml"
            p.write_text("schema: gatilhos/1\ncampanha: x\npessoas:\n  - nome: petr yan\n    aliases: [yan, peter]\n", encoding="utf-8")
            g = carregar_gatilhos(p)
            self.assertEqual(g.pessoas[0]["alias"], ["yan", "peter"])


class MakeIdsEstado(Base):
    def test_falha_forcada_reusa_mesmo_id_e_nao_queima_outro(self):
        chamadas = {"n": 0}

        def spec_falha(c, ns, momento=None):
            chamadas["n"] += 1
            if chamadas["n"] == 1:
                raise RuntimeError("câmera explodiu (forçado)")
            return self.spec_fn(c, ns, momento=momento)

        a = Namespace(recipe="", render=False, version="", no_camera=True)
        res = [{"ep": "ep001", "run": self.run, "moment": self.moment}]
        out1 = make.make_ids(self.c, a, res, Cliente(), lambda ep, run: SimpleNamespace(ask=lambda *x, **k: None),
                             preflight_fn=self.preflight_fn, render_fn=self.render_fn, score_fn=lambda *x: {"ok": False},
                             spec_fn=spec_falha, indice=[], log=lambda *x: None)
        self.assertEqual(out1[0]["status"], "falhou")                # resumo honesto, nunca ok
        cid1 = out1[0]["cid"]
        stf = self.run / "make_ids" / f"ep001__{self.moment['id']}.json"
        st = read_json(stf)
        self.assertEqual(st["cid"], cid1)                            # estado ANTES do spec
        self.assertTrue(st["inputs"]["no_camera"])
        pastas1 = sorted(p.name for p in self.c.cortes.iterdir() if p.is_dir())

        out2 = make.make_ids(self.c, a, res, Cliente(), lambda ep, run: type("C", (), {"ask": self._ask_ok})(),
                             preflight_fn=self.preflight_fn, render_fn=self.render_fn, score_fn=lambda *x: {"ok": False},
                             spec_fn=spec_falha, indice=[], log=lambda *x: None)
        self.assertEqual(out2[0]["cid"], cid1)                       # retry: MESMO id/pasta
        pastas2 = sorted(p.name for p in self.c.cortes.iterdir() if p.is_dir())
        self.assertEqual(pastas1, pastas2)                           # nenhum id queimado
        from core.cliplayout import read_spec as _rs_pc3
        spec = _rs_pc3(Path(out2[0]["spec"]))
        self.assertEqual(spec["moment_id"], self.moment["id"])

    def _ask_ok(self, capability, prompt_id, user, validate, **kw):
        from tests.test_swarm_make_simple_plus import CtxFalso
        return CtxFalso().ask(capability, prompt_id, user, validate, **kw)


class ExitHonesto(unittest.TestCase):
    def _rodar(self, status):
        fake_client = SimpleNamespace(budget=SimpleNamespace(session=0, used_today=lambda: 0, daily_limit=100))
        res = [{"clip": "ep001:m1", "label": "m1", "status": status, "passos": {}, "motivos": [], "run": "x"}]
        a = Namespace(campaign="x", episode="ep001", recipe="", run="", session_limit=10, render=False)
        with mock.patch.object(make, "localizar_momentos", return_value=[{"ep": "ep001"}]), \
                mock.patch.object(swarm_cli, "_validate_early", return_value=None), \
                mock.patch.object(swarm_cli, "_make_client", return_value=(fake_client, None, "k")), \
                mock.patch.object(make, "make_ids", return_value=res), \
                mock.patch.object(make, "write_result", return_value=Path("resumo.md")):
            swarm_cli.cmd_make_ids(a, SimpleNamespace(name="x"), ["m1"])

    def test_falhou_sai_diferente_de_zero(self):
        with self.assertRaises(SystemExit) as cm:
            self._rodar("falhou")
        self.assertNotEqual(cm.exception.code, 0)

    def test_reprovado_no_preflight_nao_e_falha_de_execucao(self):
        self._rodar("reprovado_no_preflight")                       # não levanta


if __name__ == "__main__":
    unittest.main()
