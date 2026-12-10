"""G3: resolução única de momento (core/moments_doc.resolver). Sem rede, sem ffmpeg."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.moments_doc import resolver, ultimo_run_por_episodio  # noqa: E402
from core.paths import Campaign  # noqa: E402


class Resolver(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.c = Campaign(root=Path(self._t.name))
        for nome, ids in {"20261201-000000_swarm": ["m001", "m009"], "20261202-000000_swarm": ["m001", "m002"]}.items():
            d = self.c.runs / nome
            d.mkdir(parents=True)
            (d / "run.json").write_text(json.dumps({"episode": "ep1"}), encoding="utf-8")
            (d / "moments.json").write_text(json.dumps({"moments": [{"id": i, "run": nome} for i in ids]}), encoding="utf-8")

    def tearDown(self):
        self._t.cleanup()

    def test_run_indicado(self):
        run, m = resolver(self.c, "m001", "20261201-000000_swarm")
        self.assertEqual((run, m["run"]), ("20261201-000000_swarm", "20261201-000000_swarm"))

    def test_sem_run_vale_o_mais_recente_com_o_id(self):
        self.assertEqual(resolver(self.c, "m001")[0], "20261202-000000_swarm")

    def test_id_so_no_run_antigo(self):
        self.assertEqual(resolver(self.c, "m009")[0], "20261201-000000_swarm")

    def test_id_inexistente_mensagens_identicas_as_de_hoje(self):
        with self.assertRaises(SystemExit) as e:
            resolver(self.c, "m404", "20261201-000000_swarm")
        self.assertEqual(str(e.exception), "momento m404 não existe em 20261201-000000_swarm")
        with self.assertRaises(SystemExit) as e:
            resolver(self.c, "m404")
        self.assertEqual(str(e.exception), "momento m404 não existe em nenhum run; informe --run <nome>")

    def test_ultimo_run_por_episodio(self):
        self.assertEqual(ultimo_run_por_episodio(self.c)["ep1"].name, "20261202-000000_swarm")

    def test_core_nao_importa_factories(self):
        src = (Path(__file__).resolve().parents[1] / "core" / "moments_doc.py").read_text(encoding="utf-8")
        self.assertNotIn("factories", src)


if __name__ == "__main__":
    unittest.main()
