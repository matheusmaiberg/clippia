"""Elicitação 8 problemas (assets-audit): P2 read_by forjável, P3 updated/índice stale,
P5 windows, P1 merge manifesto×sidecar, P4 folha+prompt v3, P6 stage/retry, P7 _folha dur_s, P8 observabilidade."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import asset_schema as AS  # noqa: E402
from factories.assets import describe as D  # noqa: E402


class ReadBy(unittest.TestCase):
    def test_formatos_falsos_rejeitados_e_legitimo_aceito(self):
        self.assertFalse(AS.read_by_valido("sean-omalley campanha"))
        self.assertFalse(AS.read_by_valido("clippia"))
        self.assertFalse(AS.read_by_valido(""))
        self.assertFalse(AS.read_by_valido("modelo 2026-13-40"))   # data inexistente
        self.assertFalse(AS.read_by_valido("modelo 2026-1-1"))     # sem zero à esquerda
        self.assertTrue(AS.read_by_valido("nvidia/nemotron-3.5-super-vl-120b-a12b 2026-12-20"))
        self.assertTrue(AS.read_by_valido("fake-vision 2026-12-20"))

    def _visual(self, read_by):
        return {"description": "Fighter in the ring", "tags": ["ring"], "scene": "ring",
                "framing": "half-body", "focus": {"x": 0.5, "y": 0.5}, "energy": "high",
                "tone": ["intense"], "color": "color", "sensitive": "", "read_by": read_by}

    def test_gate_visual_erros_exige_formato(self):
        self.assertIn("read_by", " ".join(D.visual_erros(self._visual("clippia"))))
        self.assertIn("read_by", " ".join(D.visual_erros(self._visual("sean-omalley campanha"))))
        self.assertEqual(D.visual_erros(self._visual("modelo-x 2026-12-20")), [])


class Windows(unittest.TestCase):
    def test_normaliza_ordena_e_descarta_invalidos(self):
        v = AS.normalize_visual({
            "description": "x",
            "windows": [
                {"start_s": 4, "end_s": 6, "description": "second"},
                {"start_s": 0, "end_s": 2, "description": "first"},
                {"start_s": 9, "end_s": 3, "description": "invertida"},
                {"start_s": 1, "end_s": 2},                       # sem description
                "lixo",
                {"start_s": 0, "end_s": 2, "description": "first"},  # duplicada
            ]}, duration_s=8.0)
        self.assertEqual(v["windows"], [
            {"start_s": 0.0, "end_s": 2.0, "description": "first"},
            {"start_s": 4.0, "end_s": 6.0, "description": "second"},
        ])

    def test_fora_da_duracao_descarta_e_sem_windows_vira_lista_vazia(self):
        v = AS.normalize_visual({"windows": [{"start_s": 7, "end_s": 9, "description": "fora"}]},
                                duration_s=8.0)
        self.assertEqual(v["windows"], [])
        self.assertEqual(AS.normalize_visual({})["windows"], [])
        # idempotente
        v2 = AS.normalize_visual(v, duration_s=8.0)
        self.assertEqual(v2["windows"], [])

    def test_manifesto_episodio_normaliza_windows_com_duracao_do_item(self):
        m = AS.normalize_episode_manifest({
            "updated": "2026-12-20T10:00:00", "episode": "ep1",
            "items": {"a" * 40: {"file": "x.mp4", "duration_s": 5.0,
                                 "visual": {"description": "x", "windows": [
                                     {"start_s": 0, "end_s": 2, "description": "ok"},
                                     {"start_s": 4, "end_s": 9, "description": "estoura"}]}}}})
        w = m["items"]["a" * 40]["visual"]["windows"]
        self.assertEqual(w, [{"start_s": 0.0, "end_s": 2.0, "description": "ok"}])


class UpdatedRoundtrip(unittest.TestCase):
    def test_normalize_episodio_preserva_updated(self):
        m = AS.normalize_episode_manifest({"updated": "2026-12-20T10:00:00", "episode": "ep1", "items": {}})
        self.assertEqual(m["updated"], "2026-12-20T10:00:00")
        m2 = AS.normalize_episode_manifest(m)
        self.assertEqual(m2["updated"], "2026-12-20T10:00:00")

    def test_save_carimba_e_load_preserva(self):
        from core.cliplayout import load_episode_manifest, save_episode_manifest
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "camp"
            save_episode_manifest(root, "ep1", {"episode": "ep1", "items": {}})
            bruto = json.loads((root / "assets" / "ep1" / "_manifest" / "manifesto.json").read_text(encoding="utf-8"))
            self.assertTrue(bruto["updated"], "save_episode_manifest carimba updated")
            self.assertEqual(load_episode_manifest(root, "ep1")["updated"], bruto["updated"])

    def test_indice_stale_quando_manifesto_muda_depois_do_build(self):
        from core.cliplayout import save_episode_manifest
        from factories.assets import catalog
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            saida = base / "saida"
            man_dir = saida / "camp" / "assets" / "ep1" / "_manifest"
            man_dir.mkdir(parents=True)
            (man_dir / "manifesto.json").write_text(json.dumps(
                {"schema": "episode-assets/2", "episode": "ep1", "items": {}}), encoding="utf-8")
            sources = {"assets_root": base / "lib", "saida": saida, "catalogo": base / "catalogo"}
            (base / "lib").mkdir()
            catalog.build(sources)
            self.assertIsNotNone(catalog.load_index(sources))
            save_episode_manifest(saida / "camp", "ep1", {"episode": "ep1", "items": {}})
            self.assertIsNone(catalog.load_index(sources),
                              "manifesto mais novo que o índice => stale detectável, nunca silencioso")


class BrollReuseMergeFlagsJanela(unittest.TestCase):
    def _camp(self, td, visual_manif, sidecar):
        from factories.edit import broll_reuse
        root = Path(td) / "camp"
        broll = root / "assets" / "ep1" / "broll"
        mdir = root / "assets" / "ep1" / "_manifest"
        broll.mkdir(parents=True)
        mdir.mkdir(parents=True)
        (broll / "x.mp4").write_bytes(b"video-x-p1")
        sha = "a" * 40
        man = {"schema": "episode-assets/2", "episode": "ep1", "updated": "2026-12-20T00:00:00",
               "items": {sha: {"file": "x.mp4", "sha1": sha, "duration_s": 10.0,
                               "visual": visual_manif,
                               "defaults": {"license": "free", "ai_generated": False}}}}
        (mdir / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")
        if sidecar is not None:
            (mdir / "x.mp4.meta.json").write_text(json.dumps(sidecar), encoding="utf-8")
        idx = broll_reuse.build_index(root)
        self.assertEqual(len(idx), 1, idx)
        return broll_reuse, idx[0]

    def test_p1_manifesto_vazio_nao_sombreia_sidecar_rico(self):
        with tempfile.TemporaryDirectory() as td:
            _br, item = self._camp(td, {"description": "", "tags": []},
                                   {"visual": {"description": "knockout punch celebration",
                                               "tags": ["knockout"]}})
            self.assertIn("knockout", item["termos"])
            self.assertEqual(item["termos"].get("knockout"), 2.0)   # tag do sidecar rico enxergada

    def test_p1_manifesto_rico_nao_rebaixado_por_sidecar_magro(self):
        with tempfile.TemporaryDirectory() as td:
            _br, item = self._camp(td, {"description": "victory parade confetti", "tags": ["victory"]},
                                   {"visual": {"description": "", "tags": []}})
            self.assertIn("victory", item["termos"])
            self.assertIn("confetti", item["termos"])

    def test_p2_flags_revisado_so_modelo_com_data(self):
        from factories.edit import broll_reuse
        base = {"defaults": {"license": "free", "ai_generated": False}}
        self.assertFalse(broll_reuse._flags({**base, "visual": {"read_by": "sean-omalley campanha"}})["revisado"])
        self.assertFalse(broll_reuse._flags({**base, "visual": {"read_by": "clippia"}})["revisado"])
        self.assertTrue(broll_reuse._flags({**base, "visual": {"read_by": "modelo-x 2026-12-20"}})["revisado"])
        item = {"flags": broll_reuse._flags({**base, "visual": {"read_by": "clippia"}})}
        self.assertFalse(broll_reuse._promovivel(item))

    def test_p5_janela_usa_windows_e_sem_windows_legado(self):
        from factories.edit import broll_reuse
        item = {"arquivo": "asset:x", "dur_s": 20.0,
                "windows": [{"start_s": 2.0, "end_s": 5.0, "description": "a"},
                            {"start_s": 8.0, "end_s": 12.0, "description": "b"}]}
        self.assertEqual(broll_reuse._janela(item, 2.0, []), (2.0, True))
        usados = [{"arquivo": "asset:x", "src_start": 2.0, "dur": 2.0}]
        self.assertEqual(broll_reuse._janela(item, 2.0, usados), (8.0, True))
        sem = {"arquivo": "asset:x", "dur_s": 20.0}
        self.assertEqual(broll_reuse._janela(sem, 2.0, []), (0.0, True))
        self.assertEqual(broll_reuse._janela({**sem, "windows": []}, 2.0, usados),
                         broll_reuse._janela(sem, 2.0, usados))


VISUAL8 = {
    "description": "Fighter holding the belts inside the ring",
    "how_to_use": "Victory b-roll", "do_not_use": "",
    "pairs_with": ["crowd"], "hook_lines": [], "objects": ["belts"],
    "tags": ["victory", "belts"], "scene": "ring", "framing": "half-body",
    "people": ["The Fighter"], "people_count": 1, "focus": {"x": 0.5, "y": 0.4},
    "text_in_image": [], "energy": "high", "tone": ["intense"], "color": "color",
    "sensitive": "", "read_by": "fake-vision 2026-12-20", "domains": ["combat-sports"],
    "not_for": [],
}


class FolhaPrompt(unittest.TestCase):
    def test_p4_sheet_grid_2s_8s_20s(self):
        from factories.download.asset import sheet_grid
        self.assertEqual(sheet_grid(2.0), (2, 1, 2, 1.0))
        cols, rows, n, fps = sheet_grid(8.0)
        self.assertEqual((cols, rows, n), (4, 3, 12))
        self.assertAlmostEqual(fps, 12 / 8.0)
        cols, rows, n, fps = sheet_grid(20.0)
        self.assertEqual((cols, rows, n), (4, 3, 12))
        self.assertAlmostEqual(fps, 12 / 20.0)

    def test_p4_sheet_com_timestamp_e_grade_no_vf(self):
        # Folha delegada ao core (Task 3 sheets-avancadas): tiles PNG rotulados
        # (drawtext timestamp+shot) montados pelo tile do make_sheet — sem fps= uniforme.
        from types import SimpleNamespace
        from factories.download.asset import sheet
        capt = {"vfs": []}

        def runner(cmd, **kw):
            capt["vfs"].append(cmd[cmd.index("-vf") + 1])
            Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
            Path(cmd[-1]).write_bytes(b"jpg")
            return SimpleNamespace(returncode=0)

        with tempfile.TemporaryDirectory() as td:
            fonte = Path(td) / "arial.ttf"
            fonte.write_bytes(b"fake-font")
            out = Path(td) / "f.jpg"
            self.assertTrue(sheet(Path(td) / "v.mp4", out, runner, dur_s=8.0, font=str(fonte)))
            vfs = capt["vfs"]
            self.assertTrue(any("drawtext" in vf for vf in vfs))                # timestamp por tile
            self.assertTrue(any(vf.startswith("tile=") for vf in vfs))          # grade do core
            self.assertFalse(any(vf.startswith("fps=") for vf in vfs))          # sem amostragem uniforme
            self.assertFalse(any("pts" in vf for vf in vfs))                    # rotulo literal, nao pts:hms

    def test_p4_prompt_v3_pede_segmentacao_grade_e_windows(self):
        from core import prompt_store
        from factories.assets import describe as D2
        self.assertEqual(D2.PROMPT_VERSION, 3)
        p = prompt_store.load("asset_describe", 3)
        body = p.render(FILE_NAME="x.jpg")
        self.assertIn("CONTACT SHEET", body)
        self.assertIn("left to right, top to bottom", body)
        self.assertIn("SEGMENT BY SEGMENT", body)
        self.assertIn('"windows"', body)
        self.assertIn("inside a single tile", body)   # semântica do focus p/ folha

    @unittest.skipUnless(__import__("shutil").which("ffmpeg") and __import__("shutil").which("ffprobe"),
                         "ffmpeg/ffprobe ausentes")
    def test_p4_folha_real_cobre_duracao_sem_grade_forcada(self):
        import subprocess
        from factories.download.asset import sheet
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            vid = base / "curto.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                            "-i", "color=c=red:s=128x128:d=2:r=10", str(vid)],
                           check=True, timeout=60)
            out = base / "f.jpg"
            self.assertTrue(sheet(vid, out, dur_s=2.0, font="C:/Windows/Fonts/arial.ttf"))
            probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                    "-show_entries", "stream=width,height", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True, timeout=30).stdout.strip()
            w, h = [int(x) for x in probe.split(",")[:2]]
            # cena-aware sem cortes: 1 quadro no meio dos 2s, tile 400x400 (quadrado -> altura-alvo 400)
            self.assertEqual((w, h), (400, 400))

    def test_p7_folha_recebe_duracao_sondada(self):
        from unittest import mock
        from factories.assets import backfill
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "camp"
            broll = root / "assets" / "ep1" / "broll"
            mdir = root / "assets" / "ep1" / "_manifest"
            broll.mkdir(parents=True)
            mdir.mkdir(parents=True)
            (broll / "m.mp4").write_bytes(b"video-m")
            sha = "b" * 40
            man = {"schema": "episode-assets/2", "episode": "ep1",
                   "items": {sha: {"file": "m.mp4", "sha1": sha, "note": "nota",
                                   "visual": {"description": "nota", "read_by": "campanha"},
                                   "frames": "m.mp4.frames.jpg"}}}
            (mdir / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")
            vistos = {}

            def sheet_fn(video, out, dur_s=None):
                vistos["dur_s"] = dur_s
                out.write_bytes(b"folha")
                return True

            with mock.patch.object(backfill.assets_manifest, "probe",
                                   lambda _v: {"duration_s": 8.0}):
                res = backfill.backfill_episode(
                    root, "ep1", describer=lambda f: (dict(VISUAL8), None),
                    sheet_fn=sheet_fn, log=lambda *x: None)
            self.assertEqual(res["descritas"], 1)
            self.assertEqual(vistos["dur_s"], 8.0)


class ExtraOrdenacaoVersao(unittest.TestCase):
    def test_episode_do_clip_v10_vence_v9(self):
        from factories.download.asset import _episode_do_clip
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            fontes = base / "_fontes"
            for ver, ep in (("v9", "ep9"), ("v10", "ep10")):
                d = fontes / ver
                d.mkdir(parents=True)
                (d / "clip.json").write_text(json.dumps({"episode": ep}), encoding="utf-8")
            self.assertEqual(_episode_do_clip(base, fontes), "ep10")


class Observabilidade(unittest.TestCase):
    def _ep(self, td):
        root = Path(td) / "camp"
        broll = root / "assets" / "ep1" / "broll"
        mdir = root / "assets" / "ep1" / "_manifest"
        broll.mkdir(parents=True)
        mdir.mkdir(parents=True)
        return root, broll, mdir

    def test_p8_falha_de_visao_grava_describe_error_no_item(self):
        from factories.assets import backfill
        with tempfile.TemporaryDirectory() as td:
            root, broll, mdir = self._ep(td)
            (broll / "m.mp4").write_bytes(b"video-m")
            (mdir / "m.mp4.frames.jpg").write_bytes(b"folha")
            sha = "c" * 40
            man = {"schema": "episode-assets/2", "episode": "ep1",
                   "items": {sha: {"file": "m.mp4", "sha1": sha, "note": "nota",
                                   "visual": {"description": "nota", "read_by": "campanha"},
                                   "frames": "m.mp4.frames.jpg"}}}
            (mdir / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")

            def boom(_f):
                raise RuntimeError("HTTP 503 content safety screening unavailable")

            backfill.backfill_episode(root, "ep1", describer=boom, log=lambda *x: None)
            depois = json.loads((mdir / "manifesto.json").read_text(encoding="utf-8"))
            item = depois["items"][sha]
            self.assertEqual(item["describe_status"], "pending")
            self.assertIn("503", item["describe_error"])   # motivo gravado, não só no log

    def test_p8_resumo_episodios_pct_ricos_e_divergencia(self):
        from factories.assets import catalog
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            saida = base / "saida"
            camp = saida / "camp"
            broll = camp / "assets" / "ep1" / "broll"
            mdir = camp / "assets" / "ep1" / "_manifest"
            broll.mkdir(parents=True)
            mdir.mkdir(parents=True)
            (base / "lib").mkdir()
            itens = {}
            for nome, visual, extra in (
                ("rico.mp4", dict(VISUAL8), {}),
                ("magro.mp4", {"description": "", "tags": [], "read_by": ""}, {}),
                ("div.mp4", {"description": "", "tags": [], "read_by": ""},
                 {"sidecar": "div.mp4.meta.json"}),
            ):
                (broll / nome).write_bytes(("video-" + nome).encode())
                import hashlib
                sha = hashlib.sha1(("video-" + nome).encode()).hexdigest()
                itens[sha] = {"file": nome, "sha1": sha, "duration_s": 2.0,
                              "visual": visual, **extra}
            (mdir / "manifesto.json").write_text(json.dumps(
                {"schema": "episode-assets/2", "episode": "ep1", "items": itens}), encoding="utf-8")
            (mdir / "div.mp4.meta.json").write_text(json.dumps(
                {"visual": dict(VISUAL8)}), encoding="utf-8")   # sidecar rico: catálogo mescla
            sources = {"assets_root": base / "lib", "saida": saida, "catalogo": base / "catalogo"}
            catalog.build(sources)   # persiste o visual mesclado (asset/1) que o resumo consulta
            res = catalog.resumo_episodios(sources)
            self.assertEqual(len(res), 1, res)
            r = res[0]
            self.assertEqual((r["total"], r["ricos"], r["magros"]), (3, 1, 2))
            self.assertAlmostEqual(r["pct_ricos"], 33.3)
            self.assertEqual(r["divergencias"], 1)   # div.mp4: manifesto magro × catálogo rico


class ExtraPathsCanonicos(unittest.TestCase):
    def test_absoluto_e_relativo_da_mesma_copia_nao_duplicam(self):
        from factories.assets import catalog
        e = {"paths": []}
        catalog._anexa_path(e, "podcast/show/luta/assets/ep001/broll/ko.mp4")
        catalog._anexa_path(e, "podcast/show/luta/assets/ep001/broll/ko.mp4")
        catalog._anexa_path(e, "PODCAST/SHOW/./luta/assets/ep001/broll/ko.mp4")
        self.assertEqual(len(e["paths"]), 1, e["paths"])
        catalog._anexa_path(e, "outra/copia.mp4")
        self.assertEqual(len(e["paths"]), 2)


if __name__ == "__main__":
    unittest.main()
