"""Handoff do EP (inglês): onde está tudo + como está configurado + o que dá para mudar.

Contratos: caminhos absolutos dos artefatos, config efetiva com fonte, knobs com
settings/engines.yaml, próximos passos SEM executar clip-review/gatilhos-approve
(são do usuário) e hook best-effort no fim do workflow run (falha não derruba o run).
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from factories.workflow import handoff as H


class _CampFake:
    def __init__(self, root: Path):
        root = root.resolve()   # handoff resolve() todos os paths; no CI Windows o tmp vem com nome curto (RUNNER~1 ~ runneradmin)
        self.root = root
        self.bruto = root / "bruto"
        self.transcricao = root / "transcricao"
        self.documentos = root / "documentos"
        self.runs = root / "runs"
        self.cache_dir = root / ".clippia" / "cache"
        self.interno = root / ".clippia"

    def episode_id(self, episode: str = "") -> str:
        return episode or "ep1"

    def documento(self, nome) -> Path:
        return self.documentos / nome

    def transcript(self, episode: str = "") -> Path:
        return self.transcricao / f"{episode or 'ep1'}.json"

    def audio(self, episode: str = "") -> Path:
        return self.transcricao / "audio" / f"{episode or 'ep1'}.wav"


class HandoffTests(unittest.TestCase):
    def test_md_contem_artefatos_config_e_knobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c = _CampFake(root)
            for d in (c.bruto, c.transcricao / "audio", c.documentos, c.runs):
                d.mkdir(parents=True, exist_ok=True)
            (c.bruto / "raw.mp4").touch()
            (c.documentos / "fontes.yaml").write_text(
                "schema: clippia/fontes/1\nfontes:\n  ep1: {arquivo: raw.mp4, offset_s: 0, tipo: download}\n",
                encoding="utf-8")
            (c.transcricao / "ep1.json").touch()
            (c.transcricao / "audio" / "highlights-ep1.jpg").touch()
            (c.transcricao / "audio" / "highlights-ep1.json").write_text("{}", encoding="utf-8")
            (c.documentos / "moments.md").touch()
            run = c.runs / "2026-01-01_swarm"
            run.mkdir(parents=True)
            (run / "run.json").write_text('{"episode": "ep1"}', encoding="utf-8")
            (run / "moments.json").touch()

            linhas = [{"fase": "transcribe", "estado": "pronta"}, {"fase": "moments", "estado": "pronta"}]
            out = H.gerar(c, "ep1", linhas)

            texto = out.read_text(encoding="utf-8")
            # onde está tudo (caminhos absolutos)
            self.assertIn(str(c.bruto / "raw.mp4"), texto)
            self.assertIn(str(c.transcricao / "ep1.json"), texto)
            self.assertIn(str(c.transcricao / "audio" / "highlights-ep1.jpg"), texto)
            self.assertIn(str(c.documentos / "moments.md"), texto)
            self.assertIn(str(run / "moments.json"), texto)
            # config efetiva + knobs
            self.assertIn("settings/engines.yaml", texto)
            self.assertIn("whisper", texto.lower())
            self.assertIn("per_minute", texto)
            # próximos passos: gatilhos/clip-review são do usuário, nunca automáticos
            self.assertIn("gatilhos-approve", texto)
            self.assertIn("user", texto.lower())
            self.assertTrue(out.name.startswith("handoff-"))
            self.assertTrue(out.is_file())

    def test_hook_best_effort_nao_levanta(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = _CampFake(Path(tmp))

            def boom(*a, **k):
                raise RuntimeError("disco cheio")

            orig = H.gerar
            H.gerar = boom  # type: ignore[assignment]
            try:
                H.hook_best_effort(c, "ep1", [])
            finally:
                H.gerar = orig  # type: ignore[assignment]
            # não levantou: engoliu e avisou (print) — é isso que o teste prova


if __name__ == "__main__":
    unittest.main()
