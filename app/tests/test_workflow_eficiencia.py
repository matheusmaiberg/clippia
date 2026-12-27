"""PRD workflow-eficiencia: F1 contact-sheet (cache só-música), F2 gatilhos --if-needed/run default,
F3 reúso lendo item.visual + dedupe de download, F4 cache no-op no make_ids. Sem rede, sem ffmpeg real."""
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402
from factories.download import asset as DL  # noqa: E402
from factories.edit import broll_reuse as RU  # noqa: E402
from factories.edit import contact_sheet as CS  # noqa: E402
from tests.test_effects_gatilhos import LEGADO, _monta_campanha  # noqa: E402
import factories.effects.cli as CLI  # noqa: E402


class ContactSheet(unittest.TestCase):
    def test_visual_key_ignora_music(self):
        base = {"segments": [[0, 10]], "hook": ["x"], "music": {"file": "a", "volume": 0.2}}
        outra = {**base, "music": {"file": "b", "start_s": 4.0, "volume": 0.253}}
        self.assertEqual(CS.visual_key(base, {}), CS.visual_key(outra, {}))

    def test_visual_key_muda_com_hook(self):
        a = {"segments": [[0, 10]], "hook": ["x"]}
        b = {"segments": [[0, 10]], "hook": ["y"]}
        self.assertNotEqual(CS.visual_key(a, {}), CS.visual_key(b, {}))

    def test_frame_numbers_limitado_e_ordenado(self):
        brolls = [{"start": 5.0, "end": 7.0}, {"start": 15.0, "end": 17.0}]
        frames = CS.frame_numbers(28.0, brolls, 30)
        self.assertTrue(4 <= len(frames) <= 6)
        self.assertEqual(frames, sorted(frames))
        self.assertTrue(all(0 <= f < 28 * 30 for f in frames))

    @unittest.skipUnless(Path("C:/Windows/Fonts/arial.ttf").is_file(), "arial.ttf ausente")
    def test_generate_rotula_tiles_com_timestamp_antes_do_tile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contact = root / "contact.jpg"
            cmds = []

            def fake_runner(cmd, **kw):
                cmds.append(list(cmd))
                Path(cmd[-1]).write_bytes(b"fake-jpeg")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            plan = SimpleNamespace(filter="[0:v]null[v]", inputs=[["-i", "video.mp4"]])
            frames = CS.generate(plan, root, contact, 28.0, [], 30, runner=fake_runner)
            filtro = contact.with_suffix(".filter.txt").read_text(encoding="utf-8")
            self.assertTrue(contact.is_file())
            self.assertEqual(frames, CS.frame_numbers(28.0, [], 30))
            self.assertIn("drawtext", filtro)
            self.assertIn(r"fontfile='C\:/Windows/Fonts/arial.ttf'", filtro)
            self.assertIn(r"%{pts\:hms}", filtro)
            self.assertLess(filtro.index("drawtext"), filtro.index("tile="))
            self.assertTrue(cmds)

    def test_cached_invalida_legado_sem_tile_labels_e_aceita_novo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contact = root / "contact.jpg"
            contact.write_bytes(b"fake-jpeg")
            spec = {"segments": [[0, 10]], "hook": ["x"]}
            recipe = {}
            fonte = root / "arial.ttf"
            fonte.write_bytes(b"fake-font")
            with mock.patch.object(CS, "_FONT_CANDIDATES", (str(fonte),)):
                CS.save_metadata(contact, spec, recipe, None, [0, 10])
            meta = CS.metadata_path(contact)
            doc = json.loads(meta.read_text(encoding="utf-8"))
            self.assertEqual(doc["schema"], "contact-sheet/1")
            self.assertIs(doc["tile_labels"], True)
            hit = CS.cached(contact, spec, recipe)
            self.assertIsNotNone(hit)
            self.assertEqual(hit["frames"], [0, 10])
            self.assertTrue(hit["cache"])
            # legado: mesma visual_key, sem tile_labels -> miss uma vez (schema não sobe)
            doc.pop("tile_labels")
            meta.write_text(json.dumps(doc), encoding="utf-8")
            self.assertIsNone(CS.cached(contact, spec, recipe))
            doc["tile_labels"] = None  # explícito None = legado: também miss
            meta.write_text(json.dumps(doc), encoding="utf-8")
            self.assertIsNone(CS.cached(contact, spec, recipe))

    def test_sem_fonte_metadata_diz_tile_labels_false_e_cache_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contact = root / "contact.jpg"
            contact.write_bytes(b"fake-jpeg")
            spec = {"segments": [[0, 10]], "hook": ["x"]}
            with mock.patch.object(CS, "_FONT_CANDIDATES", (str(root / "fonte-inexistente.ttf"),)):
                CS.save_metadata(contact, spec, {}, None, [0, 10])
                doc = json.loads(CS.metadata_path(contact).read_text(encoding="utf-8"))
                self.assertIs(doc["tile_labels"], False)
                hit = CS.cached(contact, spec, {})
                self.assertIsNotNone(hit)
                self.assertEqual(hit["frames"], [0, 10])
            self.assertIsNotNone(CS.cached(contact, spec, {}))


class ReusoItemVisual(unittest.TestCase):
    def test_build_index_le_visual_do_item_sem_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            br, mf = root / "assets" / "ep1" / "broll", root / "assets" / "ep1" / "_manifest"
            br.mkdir(parents=True)
            mf.mkdir(parents=True)
            (br / "tommy.mp4").write_bytes(b"x")
            sha = "a" * 40
            item = {"file": "tommy.mp4", "sha1": sha, "duration_s": 2.0,
                    "defaults": {"license": "third-party", "ai_generated": False},
                    "visual": {"description": "Tommy entering the arena", "tags": ["tommy", "arena"],
                               "read_by": "fake 2026-12-13"},
                    "used_in": []}
            (mf / "manifesto.json").write_text(json.dumps(
                {"schema": "episode-assets/2", "episode": "ep1", "items": {sha: item}}), encoding="utf-8")
            idx = RU.build_index(root, domain="general")
            self.assertEqual([i["nome"] for i in idx], ["tommy.mp4"])
            self.assertIn("tommy", idx[0]["termos"])
            self.assertIn("arena", idx[0]["termos"])


class DedupeDownload(unittest.TestCase):
    def _camp(self, tmp: Path):
        root = tmp
        br = root / "assets" / "ep1" / "broll"
        mf = root / "assets" / "ep1" / "_manifest"
        br.mkdir(parents=True)
        mf.mkdir(parents=True)
        (br / "clip.mp4").write_bytes(b"x")
        sha = "b" * 40
        item = {"file": "clip.mp4", "sha1": sha, "duration_s": 2.0, "video_id": "Re20_92NPlk",
                "url": "https://www.youtube.com/shorts/Re20_92NPlk",
                "clip": {"requested": {"start_s": 15.95, "dur_s": 1.8}, "actual": {"duration_s": 1.8}},
                "frames": "clip.mp4.frames.jpg",
                "visual": {"description": "homem treinando no ringue", "tags": ["treino"],
                           "tone": ["animado"], "framing": "close-up", "scene": "ring",
                           "read_by": "fake-vision 2026-12-13"}, "used_in": []}
        (mf / "manifesto.json").write_text(json.dumps(
            {"schema": "episode-assets/2", "episode": "ep1", "items": {sha: item}}), encoding="utf-8")

        class Fake:
            pass
        f = Fake()
        f.root = root
        return f

    def test_reutiliza_com_tolerancia_de_duracao(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = self._camp(Path(tmp))
            achado = DL._asset_reutilizavel(f, "ep1", "https://www.youtube.com/shorts/Re20_92NPlk", 15.95, 2.0)
            self.assertIsNotNone(achado)
            self.assertEqual(achado["sku"] if "sku" in achado else achado["arquivo"].name, "clip.mp4")

    def test_nao_reutiliza_trecho_diferente(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = self._camp(Path(tmp))
            self.assertIsNone(DL._asset_reutilizavel(f, "ep1", "https://www.youtube.com/shorts/OUTRO12345", 15.95, 2.0))


class GatilhosIfNeeded(unittest.TestCase):
    def test_if_needed_pula_quando_aprovado_e_approve_sem_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                CLI.cmd_gatilhos_draft(Namespace(campaign="meu-camp", episode="episodio",
                                                 from_legacy=str(LEGADO), if_needed=False))
                antes = sorted(p.name for p in (camp / ".clippia" / "runs").iterdir())
                # approve sem --run: usa o mais recente com rascunho
                CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run="", replace=False))
                self.assertTrue((camp / "documentos" / "gatilhos.yaml").exists())
                # --if-needed: já aprovado -> nenhum run novo, nenhum LLM
                r = CLI.cmd_gatilhos_draft(Namespace(campaign="meu-camp", episode="episodio",
                                                     from_legacy="", if_needed=True))
                self.assertEqual(r["modo"], "ja_aprovado")
                depois = sorted(p.name for p in (camp / ".clippia" / "runs").iterdir())
                self.assertEqual(antes, depois)
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


class MakeIdsCache(unittest.TestCase):
    def test_segunda_execucao_nao_rerenderiza(self):
        from tests.test_swarm_make_simple_plus import Base

        class Cache(Base):
            def render_fn(self, c, spec, recipe, versao, cid):
                self.render_chamadas.append((spec, recipe, versao, cid))
                mp4 = Path(__file__).with_name("_cache_probe.mp4")
                mp4.write_bytes(b"fake-mp4")
                self._mp4 = mp4
                return {"ok": True, "rn": "simple-plus-a", "mp4": str(mp4), "md": None, "wall_s": 0.1, "falha": ""}

        case = Cache(methodName="run")
        Cache.setUpClass()
        case.setUp()
        idx = [{"arquivo": "asset:abc123def456", "nome": "x.mp4", "dur_s": 20.0,
                "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep",
                "flags": {"revisado": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        try:
            out1, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out1[0]["status"], "renderizado", out1[0].get("motivos"))
            self.assertEqual(len(case.render_chamadas), 1)
            out2, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out2[0]["status"], "renderizado")
            self.assertEqual(len(case.render_chamadas), 1, "segunda execução deveria reutilizar o MP4 (cache F4)")
            self.assertTrue(out2[0]["passos"]["render"].get("cache"))
        finally:
            if getattr(case, "_mp4", None) and case._mp4.exists():
                case._mp4.unlink()
            case.tearDown()

    def test_plano_broll_mutado_rerenderiza(self):
        """Editar o `broll.md` (src_start de uma linha ok) entre execuções muda o plano resolvido:
        a 2ª execução NÃO pode devolver o MP4 cacheado; a 3ª (plano já estável) volta a bater no cache."""
        from factories.edit import broll_plan as BP
        from tests.test_swarm_make_simple_plus import Base

        class Cache(Base):
            def render_fn(self, c, spec, recipe, versao, cid):
                self.render_chamadas.append((spec, recipe, versao, cid))
                mp4 = self.root / "_cache_probe.mp4"
                mp4.write_bytes(b"fake-mp4")
                return {"ok": True, "rn": "simple-plus-a", "mp4": str(mp4), "md": None, "wall_s": 0.1, "falha": ""}

        case = Cache(methodName="run")
        Cache.setUpClass()
        case.setUp()
        # `footage` (não `imagem`): é o termo da busca que o CtxFalso gera ("search footage pN"); e `flags`
        # da porta do PRD-1 (`_arquivo_valido`) — sem os dois, o planejador deixa as linhas pendentes e o
        # pré-voo reprova antes do cache (elicitação F0a; o fixture do experimento era pré-PRD-2).
        idx = [{"arquivo": "asset:abc123def456", "nome": "x.mp4", "dur_s": 20.0,
                "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep",
                "flags": {"revisado": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        try:
            out1, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out1[0]["status"], "renderizado", out1[0].get("motivos"))
            self.assertEqual(len(case.render_chamadas), 1)
            md = Path(out1[0]["broll_md"])
            h, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
            ok = next(r for r in rows if r["status"] == "ok")
            ok["src_start"] = float(ok["src_start"] or 0.0) + 1.0
            md.write_bytes(BP.render(rows, h).encode("utf-8"))
            out2, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out2[0]["status"], "renderizado", out2[0].get("motivos"))
            self.assertEqual(len(case.render_chamadas), 2, "plano mutado deveria re-renderizar, não reusar o MP4 cacheado")
            self.assertFalse(out2[0]["passos"]["render"].get("cache"))
            out3, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(len(case.render_chamadas), 2, "plano idêntico ao da 2ª execução deveria reutilizar o MP4")
            self.assertTrue(out3[0]["passos"]["render"].get("cache"))
        finally:
            case.tearDown()

    def test_plano_broll_arquivo_mutado_rerenderiza(self):
        """Trocar o `arquivo` de uma linha `ok` do `broll.md` entre execuções muda a identidade resolvida
        (`file`) ⇒ re-renderiza; execução idêntica seguinte volta ao cache (PRD-3 RF1/G0)."""
        from factories.edit import broll_plan as BP
        from tests.test_swarm_make_simple_plus import Base

        class Cache(Base):
            def render_fn(self, c, spec, recipe, versao, cid):
                self.render_chamadas.append((spec, recipe, versao, cid))
                mp4 = self.root / "_cache_probe.mp4"
                mp4.write_bytes(b"fake-mp4")
                return {"ok": True, "rn": "simple-plus-a", "mp4": str(mp4), "md": None, "wall_s": 0.1, "falha": ""}

        case = Cache(methodName="run")
        Cache.setUpClass()
        case.setUp()
        _flags = {"revisado": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}
        idx = [{"arquivo": "asset:abc123def456", "nome": "x.mp4", "dur_s": 20.0,
                "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep", "flags": _flags},
               {"arquivo": "asset:def789abc123", "nome": "y.mp4", "dur_s": 20.0,
                "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep", "flags": _flags}]
        try:
            out1, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out1[0]["status"], "renderizado", out1[0].get("motivos"))
            self.assertEqual(len(case.render_chamadas), 1)
            md = Path(out1[0]["broll_md"])
            h, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
            ok = next(r for r in rows if r["status"] == "ok")
            ok["arquivo"] = "asset:def789abc123"
            md.write_bytes(BP.render(rows, h).encode("utf-8"))
            out2, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(out2[0]["status"], "renderizado", out2[0].get("motivos"))
            self.assertEqual(len(case.render_chamadas), 2, "arquivo mutado deveria re-renderizar, não reusar o MP4 cacheado")
            self.assertFalse(out2[0]["passos"]["render"].get("cache"))
            out3, _ = case.rodar(render=True, indice=idx)
            self.assertEqual(len(case.render_chamadas), 2, "plano idêntico ao da 2ª execução deveria reutilizar o MP4")
            self.assertTrue(out3[0]["passos"]["render"].get("cache"))
        finally:
            case.tearDown()

    def test_identidade_broll_ignora_termo_n_e_muda_com_conteudo(self):
        """Identidade da chave (PRD-3 F0a): `termo`/`n`/label NÃO entram (re-render espúrio); mudar o
        CONTEÚDO do arquivo mantendo o nome muda o sha1 ⇒ chave muda. Cobre spec.broll e linhas do .md."""
        from factories.agents.swarm import make
        from factories.edit import broll_plan as BP
        from tests.test_swarm_make_simple_plus import Base

        case = Base(methodName="run")
        Base.setUpClass()
        case.setUp()
        try:
            bruto = case.root / "clip.mp4"
            bruto.write_bytes(b"conteudo-v1")
            recipe = {"broll": {"enabled": True}}
            folder = case.root / "pasta-clipe"
            md = case.root / "broll-test.md"

            def mat_spec(termo):
                return make._material_broll_render(
                    case.c, {"episode": "ep", "broll": [{"file": str(bruto), "start": 1.0, "end": 3.0,
                                                         "src_start": 0.5, "termo": termo, "label": termo}]},
                    recipe, folder, md, "ep")

            m1 = mat_spec("alpha")
            self.assertEqual(m1, mat_spec("outro-termo"), "termo/label não podem entrar na identidade")
            bruto.write_bytes(b"conteudo-v2-diferente")
            self.assertNotEqual(m1, mat_spec("alpha"), "conteúdo novo com o mesmo nome deve mudar a chave (sha1)")
            self.assertEqual(m1["items"][0]["file"], mat_spec("alpha")["items"][0]["file"])

            row = {"n": 1, "inicio": 1.0, "fim": 3.0, "palavra": "alpha", "mostrar": "m", "busca": "b",
                   "arquivo": str(bruto), "src_start": 0.5, "status": "ok"}
            md.write_bytes(BP.render([row]).encode("utf-8"))
            spec_sem_broll = {"episode": "ep"}
            md1 = make._material_broll_render(case.c, spec_sem_broll, recipe, folder, md, "ep")
            row2 = {**row, "n": 7, "palavra": "outra-palavra"}
            md.write_bytes(BP.render([row2]).encode("utf-8"))
            md2 = make._material_broll_render(case.c, spec_sem_broll, recipe, folder, md, "ep")
            self.assertEqual(md1, md2, "`n`/`palavra` (termo) não podem entrar na identidade da chave")
            row3 = {**row, "arquivo": str(case.root / "outro.mp4")}
            md.write_bytes(BP.render([row3]).encode("utf-8"))
            self.assertNotEqual(md1, make._material_broll_render(case.c, spec_sem_broll, recipe, folder, md, "ep"),
                                "trocar `arquivo` de linha ok deve mudar a chave")
        finally:
            case.tearDown()


if __name__ == "__main__":
    unittest.main()
