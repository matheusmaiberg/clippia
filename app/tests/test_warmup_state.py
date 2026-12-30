"""F1 warmup: estado por conta (warmup-state/1) atômico + status CLI."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.warmup.state import (  # noqa: E402
    WarmupState,
    WarmupStateError,
    carregar_estado,
    caminho_estado,
    salvar_estado,
)


def estado_exemplo() -> WarmupState:
    return WarmupState(
        conta="kazlic-tiktok",
        sessoes_por_dia={"2026-12-31": 1},
        ultima_sessao_at="2026-12-30T10:00:00+00:00",
        acoes={"@Kazlic|like": {"ultima_vez": "2026-12-30T10:00:00+00:00"}},
        comentarios_por_dia={"2026-12-31": 1},
        seguindo=["@Kazlic"],
    )


class WarmupStateLoadSaveTests(unittest.TestCase):
    def test_ausente_retorna_default_vazio(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "warmup"
            estado = carregar_estado("kazlic-tiktok", base)
            self.assertEqual(estado.sessoes_por_dia, {})
            self.assertIsNone(estado.ultima_sessao_at)
            self.assertEqual(estado.acoes, {})
            self.assertEqual(estado.comentarios_por_dia, {})
            self.assertEqual(estado.seguindo, [])
            self.assertEqual(estado, WarmupState(conta="kazlic-tiktok"))

    def test_round_trip_atomico(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "warmup"
            original = estado_exemplo()
            salvar_estado("kazlic-tiktok", original, base)
            caminho = caminho_estado("kazlic-tiktok", base)
            self.assertEqual(caminho, base / "kazlic-tiktok" / "estado.json")
            self.assertTrue(caminho.is_file())
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            self.assertEqual(dados["schema"], "clippia/scraper/warmup-state/1")
            self.assertEqual(dados["conta"], "kazlic-tiktok")
            # round-trip preserva tudo e não deixa .tmp para trás
            self.assertEqual(carregar_estado("kazlic-tiktok", base), original)
            self.assertEqual(list(caminho.parent.glob("*.tmp")), [])
            # sobrescrita atômica
            outro = estado_exemplo()
            outro.sessoes_por_dia = {"2026-12-31": 2}
            outro.seguindo = []
            salvar_estado("kazlic-tiktok", outro, base)
            self.assertEqual(carregar_estado("kazlic-tiktok", base), outro)

    def test_corrompido_levanta_erro_nomeado_sem_resetar(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "warmup"
            caminho = caminho_estado("kazlic-tiktok", base)
            caminho.parent.mkdir(parents=True)
            caminho.write_text("{nao-e-json", encoding="utf-8")
            with self.assertRaises(WarmupStateError) as ctx:
                carregar_estado("kazlic-tiktok", base)
            self.assertEqual(ctx.exception.code, "estado_ilegivel")
            self.assertIn("estado_ilegivel", str(ctx.exception))
            # arquivo intacto: nunca "começa do zero" em silêncio
            self.assertEqual(caminho.read_text(encoding="utf-8"), "{nao-e-json")

    def test_schema_ou_tipos_errados_sao_erro_nomeado(self):
        casos = [
            {"schema": "outro/1", "conta": "kazlic-tiktok"},
            {"schema": "clippia/scraper/warmup-state/1", "conta": "kazlic-tiktok",
             "sessoes_por_dia": ["2026-12-31"]},
            {"schema": "clippia/scraper/warmup-state/1", "conta": "kazlic-tiktok",
             "sessoes_por_dia": {"2026-12-31": "um"}},
            {"schema": "clippia/scraper/warmup-state/1", "conta": "kazlic-tiktok",
             "acoes": {"@Kazlic|like": "2026-12-30"}},
            {"schema": "clippia/scraper/warmup-state/1", "conta": "kazlic-tiktok",
             "acoes": {"@Kazlic|like": {"ultima_vez": 123}}},
            {"schema": "clippia/scraper/warmup-state/1", "conta": "kazlic-tiktok",
             "seguindo": "@Kazlic"},
            ["nao-mapa"],
        ]
        for dados in casos:
            with self.subTest(dados=str(dados)[:60]):
                with tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp) / "warmup"
                    caminho = caminho_estado("kazlic-tiktok", base)
                    caminho.parent.mkdir(parents=True)
                    caminho.write_text(json.dumps(dados), encoding="utf-8")
                    with self.assertRaises(WarmupStateError) as ctx:
                        carregar_estado("kazlic-tiktok", base)
                    self.assertEqual(ctx.exception.code, "estado_ilegivel")

    def test_estado_como_diretorio_e_erro_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "warmup"
            caminho_estado("kazlic-tiktok", base).mkdir(parents=True)
            with self.assertRaises(WarmupStateError) as ctx:
                carregar_estado("kazlic-tiktok", base)
            self.assertEqual(ctx.exception.code, "estado_ilegivel")


def cfg_yaml(tmp: Path) -> Path:
    dados = {
        "warmup": {
            "enabled": True,
            "passivo_pct": 80,
            "tetos_globais": {
                "max_sessoes_dia": 1,
                "gap_min_horas_entre_sessoes": 20,
                "dias_descanso_prob": 0.0,
                "max_like_sessao": 1,
                "max_follow_sessao": 1,
                "cooldown_like_h": 72,
                "cooldown_follow_h": 8760,
            },
            "contas": {
                "kazlic-tiktok": {
                    "plataforma": "tiktok",
                    "browser": "clippia-kazlic-gmail-com",
                    "username_esperado": "@kazliccmindset",
                    "enabled": True,
                    "allowlist": [
                        {"handle": "@Kazlic", "url": "https://www.tiktok.com/@Kazlic"},
                    ],
                }
            },
        }
    }
    caminho = tmp / "scraper.yaml"
    caminho.write_text(yaml.safe_dump(dados), encoding="utf-8")
    return caminho


class WarmupStatusCliTests(unittest.TestCase):
    def test_status_imprime_json_sem_escrever(self):
        from factories.scraper.cli import cmd_warmup_status

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = tmp_path / "warmup"
            salvar_estado("kazlic-tiktok", estado_exemplo(), base)
            antes = caminho_estado("kazlic-tiktok", base).read_bytes()
            a = SimpleNamespace(account="kazlic-tiktok", date="2026-12-31")
            saida = io.StringIO()
            with redirect_stdout(saida):
                resultado = cmd_warmup_status(
                    a, config_path=cfg_yaml(tmp_path), warmup_root=base)
            dados = json.loads(saida.getvalue())
            self.assertEqual(dados["conta"], "kazlic-tiktok")
            self.assertEqual(dados["sessoes_hoje"], 1)
            self.assertEqual(dados["teto_restante"], 0)
            self.assertEqual(
                dados["proxima_sessao_elegivel"], "2026-12-31T06:00:00+00:00")
            self.assertEqual(len(dados["cooldowns"]), 1)
            self.assertEqual(dados["cooldowns"][0]["alvo"], "@Kazlic")
            self.assertEqual(dados["cooldowns"][0]["tipo"], "like")
            self.assertEqual(
                dados["cooldowns"][0]["libera_em"], "2027-01-02T10:00:00+00:00")
            self.assertEqual(resultado["sessoes_hoje"], 1)
            self.assertEqual(caminho_estado("kazlic-tiktok", base).read_bytes(), antes)

    def test_status_sem_sessao_proxima_elegivel_nula(self):
        from factories.scraper.cli import cmd_warmup_status

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = tmp_path / "warmup"
            a = SimpleNamespace(account="kazlic-tiktok", date="2026-12-31")
            saida = io.StringIO()
            with redirect_stdout(saida):
                cmd_warmup_status(a, config_path=cfg_yaml(tmp_path), warmup_root=base)
            dados = json.loads(saida.getvalue())
            self.assertEqual(dados["sessoes_hoje"], 0)
            self.assertEqual(dados["teto_restante"], 1)
            self.assertIsNone(dados["proxima_sessao_elegivel"])
            self.assertEqual(dados["cooldowns"], [])
            self.assertFalse(base.exists())  # zero escrita também no status

    def test_status_conta_desconhecida_e_erro_json(self):
        from factories.scraper.cli import cmd_warmup_status

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = SimpleNamespace(account="nao-existe", date="2026-12-31")
            saida = io.StringIO()
            with redirect_stdout(saida):
                with self.assertRaises(SystemExit) as ctx:
                    cmd_warmup_status(
                        a, config_path=cfg_yaml(tmp_path),
                        warmup_root=tmp_path / "warmup")
            self.assertNotEqual(ctx.exception.code, 0)
            self.assertEqual(json.loads(saida.getvalue())["erro"], "conta_nao_encontrada")


if __name__ == "__main__":
    unittest.main()
