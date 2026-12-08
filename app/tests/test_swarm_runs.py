"""Semântica de run/cache e resolução de episódio/caminhos do swarm (Fase 0 do PRD candidatos v3).

Nenhum teste depende de rede, LLM, render ou de campanha local: tudo em tmp.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import settings  # noqa: E402
from core.paths import Campaign  # noqa: E402

S = settings.load()


def campanha(td, fontes: dict | None = None):
    """Campanha mínima em tmp: documentos/ e bruto/ existem; fontes.yaml opcional."""
    root = Path(td)
    (root / S.paths.pastas["documentos"]).mkdir(parents=True, exist_ok=True)
    (root / S.paths.pastas["bruto"]).mkdir(exist_ok=True)
    c = Campaign(root=root)
    if fontes:
        linhas = ["fontes:"]
        for fid, arquivo in fontes.items():
            linhas += [f"  {fid}:", f"    arquivo: {arquivo}"]
        c.documento(S.naming.documentos["fontes"]).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return c


def _idx(partes_uids):
    """UnitIndex mínimo: 4 unidades de 10 s e span por uid."""
    units = [SimpleNamespace(uid=f"u{i:04d}", start=float(i * 10), end=float(i * 10 + 10)) for i in range(4)]
    pos = {u.uid: i for i, u in enumerate(units)}
    return SimpleNamespace(units=units, pos=pos, span=lambda a, b: (pos[a], pos[b]))


class FindRunTests(unittest.TestCase):
    def test_new_cria_dir_distinto_e_preserva_o_existente(self):
        from factories.agents.swarm import runner
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            antigo = c.runs / "20261206-012041_swarm"
            antigo.mkdir(parents=True)
            (antigo / "episode_map.json").write_text("{}", encoding="utf-8")
            novo = runner.find_run(c, None, new=True)
            self.assertNotEqual(novo, antigo)
            self.assertTrue(novo.is_dir())
            self.assertTrue((antigo / "episode_map.json").exists())

    def test_dois_new_no_mesmo_segundo_nao_estoura(self):
        from factories.agents.swarm import runner

        class Fixo:
            @classmethod
            def now(cls):
                return datetime(2026, 12, 7, 1, 0, 0)

        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            with patch("core.paths.datetime", Fixo):
                a = runner.find_run(c, None, new=True)
                b = runner.find_run(c, None, new=True)
            self.assertNotEqual(a, b)
            self.assertTrue(a.is_dir() and b.is_dir())

    def test_default_ignora_run_novo_vazio(self):
        from factories.agents.swarm import runner
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            bom = c.runs / "20261206-012041_swarm"
            bom.mkdir(parents=True)
            (bom / "episode_map.json").write_text("{}", encoding="utf-8")
            (c.runs / "20261207-012833_swarm").mkdir()          # --new que morreu antes de gravar fase
            self.assertEqual(runner.find_run(c, None), bom)

    def test_run_nao_aceita_caminho(self):
        from factories.agents.swarm import runner
        for ruim in ("..\\x", "C:\\x", "a/b", "../x"):
            with self.assertRaises(SystemExit):
                runner.validate_run(ruim)

    def test_run_e_new_sao_exclusivos(self):
        from factories.agents.swarm import runner
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            (c.runs / "20261206-012041_swarm").mkdir(parents=True)
            with self.assertRaises(SystemExit):
                runner.find_run(c, "20261206-012041_swarm", new=True)


class EpisodeTests(unittest.TestCase):
    def test_default_com_uma_live_vira_o_id_dela(self):
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td, {"benavidez": "raw.mp4"})
            self.assertEqual(c.episode_id(), "benavidez")
            self.assertEqual(c.episode_id("episodio"), "benavidez")
            self.assertEqual(c.transcript().name, "benavidez.json")
            self.assertEqual(c.audio().name, "benavidez.wav")

    def test_duas_lives_exigem_episode_e_listam_ids(self):
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td, {"live-a": "raw.mp4", "live-b": "edited.mp4"})
            with self.assertRaises(SystemExit) as e:
                c.episode_id()
            self.assertIn("live-a", str(e.exception))
            self.assertIn("live-b", str(e.exception))

    def test_episodio_explicito_unknown_lista_opcoes(self):
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td, {"benavidez": "raw.mp4"})
            with self.assertRaises(SystemExit) as e:
                c.episode_id("xyz")
            self.assertIn("benavidez", str(e.exception))

    def test_explicito_aceito(self):
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td, {"benavidez": "raw.mp4"})
            self.assertEqual(c.episode_id("benavidez"), "benavidez")

    def test_sem_fontes_yaml_preserva_o_default(self):
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            self.assertEqual(c.episode_id(), "episodio")
            self.assertEqual(c.transcript().name, "episodio.json")


class RelativePathTests(unittest.TestCase):
    def test_creator_grava_caminho_relativo(self):
        from factories.agents.swarm.agentes import creator
        from core.cliplayout import clip_dir
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            clip_folder = clip_dir(c, "1 Teste")  # novo layout: 001 Teste
            p = clip_folder / "clip.json"
            ctx = SimpleNamespace(c=c)
            self.assertEqual(creator._rel(ctx, p), "cortes/001 Teste/clip.json")
            self.assertNotIn(":", creator._rel(ctx, p))

    def test_resolve_path_relativo_absoluto_e_pasta_movida(self):
        from factories.agents.swarm.make import resolve_path
        from core.cliplayout import clip_dir
        with tempfile.TemporaryDirectory() as td_a, tempfile.TemporaryDirectory() as td_b:
            a = campanha(td_a)
            clip_folder = clip_dir(a, "1 Teste")  # novo layout: 001 Teste
            alvo = clip_folder / S.naming.clipes["metadados"] / "clip-ai-draft.json"
            alvo.parent.mkdir(parents=True)
            alvo.write_text("{}", encoding="utf-8")
            self.assertEqual(resolve_path(a, "cortes/001 Teste/" + S.naming.clipes["metadados"] + "/clip-ai-draft.json"), alvo)
            self.assertEqual(resolve_path(a, str(alvo)), alvo)
            # campanha mudou de lugar: o absoluto antigo não existe, mas o sufixo a partir de cortes/ sim
            b = campanha(td_b)
            shutil.move(str(a.cortes), str(b.cortes))
            b_clip_folder = clip_dir(b, "1 Teste")
            achado = resolve_path(b, str(alvo))
            self.assertEqual(achado, b_clip_folder / S.naming.clipes["metadados"] / "clip-ai-draft.json")
            self.assertTrue(achado.exists())


class RulesReviewerPathTests(unittest.TestCase):
    def _cand(self):
        partes = [{"u_start": f"u{i:04d}", "u_end": f"u{i:04d}"} for i in range(4)]
        return {"risks": [], "moment": {"dur": 40.0, "parts": partes}}

    def test_spec_relativo_com_phases_nao_vira_fases_obrigatorias(self):
        from factories.agents.swarm.agentes import rules_reviewer
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            rel = "cortes/C01/" + S.naming.clipes["metadados"] + "/clip-ai-draft.json"
            p = c.resolve_rel(rel)
            p.parent.mkdir(parents=True)
            p.write_text('{"phases": [{"name": "hook", "start_s": 0}]}', encoding="utf-8")
            pk = {"draft": {"spec": rel}, "descartes": []}
            codes = [f["code"] for f in rules_reviewer.code_findings(self._cand(), pk, None, _idx(None), c)]
            self.assertNotIn("fases_obrigatorias", codes)

    def test_spec_ilegivel_e_aviso_nao_erro(self):
        from factories.agents.swarm.agentes import rules_reviewer
        with tempfile.TemporaryDirectory() as td:
            c = campanha(td)
            pk = {"draft": {"spec": "cortes/C09/_fontes/nao-existe.json"}, "descartes": []}
            achados = rules_reviewer.code_findings(self._cand(), pk, None, _idx(None), c)
            codigos = [f["code"] for f in achados]
            self.assertIn("spec_ilegivel", codigos)
            self.assertNotIn("fases_obrigatorias", codigos)
            self.assertEqual([f["nivel"] for f in achados if f["code"] == "spec_ilegivel"], ["AVISO"])


if __name__ == "__main__":
    unittest.main()
