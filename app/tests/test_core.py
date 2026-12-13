import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories import stages  # noqa: E402,F401
from core.atomicio import write_json, read_json  # noqa: E402
from core.contracts import UnitIndex, make_moment, make_moments_doc, norm, validate_moments_doc  # noqa: E402
from core.stage import run_stage  # noqa: E402
from factories.eval import metrics  # noqa: E402
from factories.moments import heuristic, llm  # noqa: E402
from factories.stages.units import build_units  # noqa: E402


def words(spec):
    """spec: lista de (texto, início, fim)."""
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e in spec]


def transcript(n_sent=40, sent_len=6, step=0.4):
    ws, t = [], 0.0
    for k in range(n_sent):
        for i in range(sent_len):
            last = i == sent_len - 1
            ws.append((f"w{k}_{i}" + ("." if last else ""), t, t + step - 0.05))
            t += step
        t += 0.1
    return {"duration": t, "segments": [{"id": 0, "start": 0, "end": t, "text": "", "words": words(ws)}]}


def write_settings(root, saida, legado, aliases=None):
    """Escreve os 3 YAMLs em `root` para isolar `settings.SETTINGS_ROOT` num teste."""
    import yaml
    root.mkdir(parents=True, exist_ok=True)
    (root / "paths.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/paths/1",
        "roots": {"saida": Path(saida).as_posix(), "legado": Path(legado).as_posix()},
        "pastas": {"bruto": "bruto", "cortes": "cortes", "transcricao": "transcricao", "documentos": "documentos", "assets": "assets"},
        "interno": ".clippia",
        "internas": {"runs": "runs", "avaliacao": "avaliacao", "cameras": "cameras", "identidade": "identidade", "cache": "cache"},
    }), encoding="utf-8")
    (root / "naming.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/naming/1",
        "fontes": {"download": "raw.mp4", "exportado": "edited.mp4"},
        "clipes": {"prefixo": "C", "metadados": "_fontes", "assets": "assets", "manifesto": "_manifest"},
        "documentos": {"regras": "REGRAS.md", "fontes": "fontes.yaml"},
    }), encoding="utf-8")
    (root / "campaigns.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/campaigns/1",
        "aliases": aliases or {},
    }), encoding="utf-8")


@contextmanager
def settings_root(pasta):
    """Troca SETTINGS_ROOT e recarrega; restaura SEMPRE no finally."""
    from core import settings
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = Path(pasta)
    settings.reload()
    try:
        yield
    finally:
        settings.SETTINGS_ROOT = antigo
        settings.reload()


class Units(unittest.TestCase):
    def test_breaks_on_sentence_end_and_ids_unique(self):
        us = build_units(transcript(), 12.0, 0.7, 4)
        self.assertEqual(len(us), 40)
        self.assertEqual(len({u["uid"] for u in us}), len(us))
        self.assertTrue(all(u["end"] >= u["start"] for u in us))

    def test_max_dur_enforced_and_short_merge(self):
        tr = {"duration": 30, "segments": [{"words": words([(f"a{i}", i * 0.5, i * 0.5 + 0.4) for i in range(60)])}]}
        us = build_units(tr, 6.0, 0.7, 4)
        self.assertTrue(all(u["end"] - u["start"] <= 6.0 + 0.5 for u in us))
        short = build_units({"duration": 3, "segments": [{"words": words([("hi.", 0, .3), ("yes.", .4, .7), ("ok", .8, 1.0), ("go.", 1.1, 1.3), ("one two three four five six.", 1.4, 3)])}]}, 12, 0.7, 4)
        self.assertEqual([(u["w0"], u["w1"]) for u in short], [(0, 3), (4, 4)])  # "hi. yes. ok go." colados


class Contracts(unittest.TestCase):
    def setUp(self):
        self.idx = UnitIndex.from_doc({"schema": "units/1", "units": build_units(transcript(), 12.0, 0.7, 4)})

    def test_moment_seconds_come_from_units(self):
        m = make_moment(self.idx, "m001", 1, "u0000", "u0009", 1.0, "w0_0", "x")
        self.assertEqual(m["start"], self.idx.units[0].start)
        self.assertEqual(m["end"], self.idx.units[9].end)

    def test_validation_catches_bad_hook_duration_and_ids(self):
        good = make_moment(self.idx, "m001", 1, "u0000", "u0009", 1.0, "w0_0. w0_1", "x")
        doc = make_moments_doc("e", "k", {"name": "t"}, [good])
        self.assertEqual(validate_moments_doc(doc, self.idx, 5, 60), [])
        bad_hook = {**good, "id": "m002", "hook": "texto inventado"}
        short = make_moment(self.idx, "m003", 3, "u0000", "u0000", 1.0, "w0_0", "x")
        errs = validate_moments_doc({**doc, "moments": [good, bad_hook, short]}, self.idx, 5, 60)
        self.assertTrue(any("literal" in e for e in errs))
        self.assertTrue(any("duração" in e for e in errs))
        self.assertTrue(any("ids" in e for e in validate_moments_doc({**doc, "moments": [{**good, "id": "m9", "u_end": "u9999"}]}, self.idx, 5, 60)))

    def test_norm(self):
        self.assertEqual(norm("Hello,  World!"), "hello world")


class Stage(unittest.TestCase):
    def test_cache_hit_then_param_change_misses(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_json(d / "t.json", transcript())
            a = run_stage("units", {"transcript": d / "t.json"}, {}, d / "cache")
            b = run_stage("units", {"transcript": d / "t.json"}, {}, d / "cache")
            c = run_stage("units", {"transcript": d / "t.json"}, {"max_dur": 5.0}, d / "cache")
            self.assertFalse(a.cached); self.assertTrue(b.cached); self.assertFalse(c.cached)
            self.assertNotEqual(a.key, c.key)
            self.assertEqual(read_json(a.path)["schema"], "units/1")


class CampaignFind(unittest.TestCase):
    def _prepare(self):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        saida, legado = root / "Cortes", root / "content"
        write_settings(root / "settings", saida, legado,
                       aliases={"alias-b": "m1/campanhas/ep-b"})
        (saida / "m1/campanhas/ep-a/bruto").mkdir(parents=True)
        (saida / "m1/campanhas/ep-b/cortes").mkdir(parents=True)
        (legado / "m2/campanhas/ep-a/transcricao").mkdir(parents=True)
        return tmp, root / "settings", saida, legado

    def test_find_by_suffix_alias_ambiguity_and_depth(self):
        from core import paths
        tmp, cfg, saida, legado = self._prepare()
        try:
            with settings_root(cfg):
                self.assertEqual(paths.Campaign.find("ep-b").root, saida / "m1/campanhas/ep-b")
                self.assertEqual(paths.Campaign.find("alias-b").root, saida / "m1/campanhas/ep-b")  # alias do YAML
                self.assertEqual(paths.Campaign.find("m2/campanhas/ep-a").root, legado / "m2/campanhas/ep-a")
                with self.assertRaises(SystemExit):
                    paths.Campaign.find("ep-a")          # ambíguo nas duas raízes
                with self.assertRaises(SystemExit):
                    paths.Campaign.find("nao-existe")
        finally:
            tmp.cleanup()

    def test_rejeita_caminho_absoluto_e_traversal(self):
        from core import paths
        tmp, cfg, saida, _legado = self._prepare()
        try:
            with settings_root(cfg):
                for ruim in (str(saida / "m1/campanhas/ep-b"), "../m1/campanhas/ep-b",
                             "m1/../m1/campanhas/ep-b"):
                    with self.assertRaises(SystemExit):
                        paths.Campaign.find(ruim)        # --campaign nunca redireciona output
        finally:
            tmp.cleanup()


class CampaignInit(unittest.TestCase):
    def test_cria_pastas_incluindo_assets_e_e_idempotente(self):
        from types import SimpleNamespace
        from factories.campaign.cli import cmd_init_campaign
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        saida, legado = root / "Cortes", root / "content"
        write_settings(root / "settings", saida, legado, aliases={"nova": "podcast/show/campanha"})
        try:
            with settings_root(root / "settings"):
                cmd_init_campaign(SimpleNamespace(campaign="nova"))
                base = saida / "podcast/show/campanha"
                for nome in ("bruto", "cortes", "transcricao", "documentos", "assets", "identidade", ".clippia"):
                    self.assertTrue((base / nome).is_dir(), f"faltou {nome}/")
                cfg = base / ".clippia" / "campanha.json"
                self.assertTrue(cfg.is_file())
                self.assertEqual(read_json(cfg)["nome"], "campanha")
                r2 = cmd_init_campaign(SimpleNamespace(campaign="nova"))   # idempotente: não sobrescreve
                self.assertEqual(r2["criadas"], [])
                with self.assertRaises(SystemExit):
                    cmd_init_campaign(SimpleNamespace(campaign="../fora"))
        finally:
            tmp.cleanup()


class Metrics(unittest.TestCase):
    def test_iou_and_match(self):
        self.assertAlmostEqual(metrics.iou((0, 10), (5, 15)), 5 / 15)
        self.assertTrue(metrics.matches((0, 40), (5, 25)))       # cobertura do menor
        self.assertFalse(metrics.matches((0, 10), (20, 30)))

    def test_hit_at_k(self):
        ms = [{"rank": 1, "start": 100, "end": 130}, {"rank": 2, "start": 0, "end": 30}]
        h = metrics.hit_at_k(ms, [{"id": "a", "start": 5, "end": 25}], 1)
        self.assertEqual(h["acertos"], 0)
        self.assertEqual(metrics.hit_at_k(ms, [{"id": "a", "start": 5, "end": 25}], 2)["acertos"], 1)


class Methods(unittest.TestCase):
    def setUp(self):
        self.idx = UnitIndex.from_doc({"schema": "units/1", "units": build_units(transcript(), 12.0, 0.7, 4)})

    def test_heuristic_no_overlap_and_valid(self):
        ms = heuristic.find_moments(self.idx, min_dur=15, max_dur=40, top=3)
        self.assertEqual(len(ms), 3)
        spans = sorted((m["start"], m["end"]) for m in ms)
        self.assertTrue(all(a[1] <= b[0] + 1e-6 for a, b in zip(spans, spans[1:])))
        doc = make_moments_doc("e", "k", {"name": "h"}, ms)
        self.assertEqual(validate_moments_doc(doc, self.idx, 15, 40), [])

    def test_llm_ingest_drops_invalid_and_parses_fenced(self):
        raw = llm.parse_raw('texto\n```json\n{"moments":[{"u_start":"u0000","u_end":"u0009","hook":"w0_0","reason":"r"},'
                            '{"u_start":"u0001","u_end":"u0008","hook":"w1_0","reason":"sobrepõe"},'
                            '{"u_start":"u0020","u_end":"u0029","hook":"nada a ver","reason":"x"},'
                            '{"u_start":"u0000","u_end":"u9999","hook":"w0_0","reason":"id falso"}]}\n```')
        out, st = llm.ingest(self.idx, raw, t_min=0, min_dur=5, max_dur=60)
        self.assertEqual(len(out), 1)
        self.assertEqual((st["invalidos"], st["sobrepostos"], st["hook_nao_literal"]), (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
