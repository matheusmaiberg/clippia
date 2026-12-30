"""F1 warmup: bloco ``warmup:`` em settings/scraper.yaml + loader nomeado."""
from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.config import ScraperConfig, ScraperConfigError, load_scraper_config  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def warmup_dict() -> dict:
    return {
        "warmup": {
            "enabled": True,
            "passivo_pct": 80,
            "faixas": {
                "gap_entre_acoes_s": [6, 40],
                "dwell_watch_s": [15, 90],
                "dwell_scroll_s": [3, 12],
                "duracao_sessao_min_s": [480, 900],
            },
            "tetos_globais": {
                "max_sessoes_dia": 1,
                "gap_min_horas_entre_sessoes": 20,
                "dias_descanso_prob": 0.15,
                "max_like_sessao": 1,
                "max_follow_sessao": 1,
                "cooldown_like_h": 72,
                "cooldown_follow_h": 8760,
            },
            "comentarios": {
                "enabled": False,
                "max_por_sessao": 1,
                "max_por_dia": 1,
                "cooldown_alvo_h": 168,
                "reply_so_criador_ou_pinado": True,
                "max_comentarios_contexto": 10,
                "validade_rascunho_h": 24,
                "dwell_ler_comentarios_s": [20, 60],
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


def carregar(dados: dict) -> ScraperConfig:
    with tempfile.TemporaryDirectory() as tmp:
        caminho = Path(tmp) / "scraper.yaml"
        caminho.write_text(yaml.safe_dump(dados), encoding="utf-8")
        return load_scraper_config(caminho)


class WarmupConfigValidTests(unittest.TestCase):
    def test_bloco_valido_normaliza_tipos(self):
        cfg = carregar(warmup_dict())
        w = cfg.warmup
        self.assertTrue(w.enabled)
        self.assertEqual(w.passivo_pct, 80)
        self.assertEqual(w.faixas.gap_entre_acoes_s, (6, 40))
        self.assertEqual(w.faixas.dwell_watch_s, (15, 90))
        self.assertEqual(w.faixas.dwell_scroll_s, (3, 12))
        self.assertEqual(w.faixas.duracao_sessao_min_s, (480, 900))
        self.assertEqual(w.tetos_globais.max_sessoes_dia, 1)
        self.assertEqual(w.tetos_globais.gap_min_horas_entre_sessoes, 20)
        self.assertEqual(w.tetos_globais.dias_descanso_prob, 0.15)
        self.assertEqual(w.tetos_globais.max_like_sessao, 1)
        self.assertEqual(w.tetos_globais.max_follow_sessao, 1)
        self.assertEqual(w.tetos_globais.cooldown_like_h, 72)
        self.assertEqual(w.tetos_globais.cooldown_follow_h, 8760)
        self.assertFalse(w.comentarios.enabled)
        self.assertEqual(w.comentarios.max_por_sessao, 1)
        self.assertEqual(w.comentarios.max_por_dia, 1)
        self.assertEqual(w.comentarios.cooldown_alvo_h, 168)
        self.assertTrue(w.comentarios.reply_so_criador_ou_pinado)
        self.assertEqual(w.comentarios.max_comentarios_contexto, 10)
        self.assertEqual(w.comentarios.validade_rascunho_h, 24)
        self.assertEqual(w.comentarios.dwell_ler_comentarios_s, (20, 60))
        conta = w.contas["kazlic-tiktok"]
        self.assertEqual(conta.plataforma, "tiktok")
        self.assertEqual(conta.browser, "clippia-kazlic-gmail-com")
        self.assertEqual(conta.username_esperado, "@kazliccmindset")
        self.assertTrue(conta.enabled)
        self.assertEqual(len(conta.allowlist), 1)
        self.assertEqual(conta.allowlist[0].handle, "@Kazlic")
        self.assertEqual(conta.allowlist[0].url, "https://www.tiktok.com/@Kazlic")

    def test_settings_do_repo_tem_bloco_warmup_valido(self):
        cfg = load_scraper_config(REPO / "settings" / "scraper.yaml")
        w = cfg.warmup
        self.assertTrue(w.enabled)
        self.assertEqual(w.passivo_pct, 80)
        self.assertFalse(w.comentarios.enabled)
        conta = w.contas["kazlic-tiktok"]
        self.assertEqual(conta.browser, "clippia-kazlic-gmail-com")
        self.assertEqual(conta.username_esperado, "@kazliccmindset")
        self.assertIn("@Kazlic", [a.handle for a in conta.allowlist])

    def test_ausente_usa_defaults_desligado_e_vazio(self):
        cfg = carregar({"discover": {"searches": [{"term": "podcast"}]}})
        self.assertFalse(cfg.warmup.enabled)
        self.assertEqual(cfg.warmup.contas, {})
        self.assertEqual(cfg.warmup.passivo_pct, 80)
        cfg_padrao = load_scraper_config(None)
        self.assertFalse(cfg_padrao.warmup.enabled)
        self.assertEqual(cfg_padrao.warmup.contas, {})

    def test_plataformas_permitidas(self):
        for plat in ("tiktok", "instagram", "youtube", "x"):
            dados = warmup_dict()
            dados["warmup"]["contas"]["kazlic-tiktok"]["plataforma"] = plat
            cfg = carregar(dados)
            self.assertEqual(cfg.warmup.contas["kazlic-tiktok"].plataforma, plat)


class WarmupConfigInvalidTests(unittest.TestCase):
    def assert_campo(self, dados: dict, campo: str):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            caminho.write_text(yaml.safe_dump(dados), encoding="utf-8")
            with self.assertRaises(ScraperConfigError) as ctx:
                load_scraper_config(caminho)
        self.assertIn(campo, str(ctx.exception))

    def test_faixas_invalidas_nomeiam_campo(self):
        casos = []
        d = warmup_dict(); d["warmup"]["faixas"]["dwell_watch_s"] = [90, 15]; casos.append((d, "warmup.faixas.dwell_watch_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["dwell_watch_s"] = [0, 15]; casos.append((d, "warmup.faixas.dwell_watch_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["gap_entre_acoes_s"] = [True, 40]; casos.append((d, "warmup.faixas.gap_entre_acoes_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["gap_entre_acoes_s"] = [1.5, 40]; casos.append((d, "warmup.faixas.gap_entre_acoes_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["dwell_scroll_s"] = [3]; casos.append((d, "warmup.faixas.dwell_scroll_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["dwell_scroll_s"] = [3, 12, 20]; casos.append((d, "warmup.faixas.dwell_scroll_s"))
        d = warmup_dict(); d["warmup"]["faixas"]["duracao_sessao_min_s"] = "480-900"; casos.append((d, "warmup.faixas.duracao_sessao_min_s"))
        d = warmup_dict(); d["warmup"]["comentarios"]["dwell_ler_comentarios_s"] = [60, 20]; casos.append((d, "warmup.comentarios.dwell_ler_comentarios_s"))
        for dados, campo in casos:
            with self.subTest(campo=campo):
                self.assert_campo(dados, campo)

    def test_passivo_pct_e_tetos_invalidos_nomeiam_campo(self):
        casos = []
        for valor in (101, -1, True, "80", 80.5):
            d = warmup_dict(); d["warmup"]["passivo_pct"] = valor; casos.append((d, "warmup.passivo_pct"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["max_sessoes_dia"] = -1; casos.append((d, "warmup.tetos_globais.max_sessoes_dia"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["max_like_sessao"] = True; casos.append((d, "warmup.tetos_globais.max_like_sessao"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["max_follow_sessao"] = 1.5; casos.append((d, "warmup.tetos_globais.max_follow_sessao"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["cooldown_like_h"] = -72; casos.append((d, "warmup.tetos_globais.cooldown_like_h"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["gap_min_horas_entre_sessoes"] = -1; casos.append((d, "warmup.tetos_globais.gap_min_horas_entre_sessoes"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["dias_descanso_prob"] = 1.5; casos.append((d, "warmup.tetos_globais.dias_descanso_prob"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["dias_descanso_prob"] = -0.1; casos.append((d, "warmup.tetos_globais.dias_descanso_prob"))
        d = warmup_dict(); d["warmup"]["tetos_globais"]["dias_descanso_prob"] = True; casos.append((d, "warmup.tetos_globais.dias_descanso_prob"))
        d = warmup_dict(); d["warmup"]["comentarios"]["max_por_dia"] = -1; casos.append((d, "warmup.comentarios.max_por_dia"))
        for dados, campo in casos:
            with self.subTest(campo=campo, dados=str(dados)[:80]):
                self.assert_campo(dados, campo)

    def test_conta_sem_trava_ou_allowlist_nomeia_campo(self):
        casos = []
        d = warmup_dict(); del d["warmup"]["contas"]["kazlic-tiktok"]["browser"]; casos.append((d, "warmup.contas.kazlic-tiktok.browser"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["browser"] = "  "; casos.append((d, "warmup.contas.kazlic-tiktok.browser"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["browser"] = 123; casos.append((d, "warmup.contas.kazlic-tiktok.browser"))
        d = warmup_dict(); del d["warmup"]["contas"]["kazlic-tiktok"]["username_esperado"]; casos.append((d, "warmup.contas.kazlic-tiktok.username_esperado"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["username_esperado"] = ""; casos.append((d, "warmup.contas.kazlic-tiktok.username_esperado"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["plataforma"] = "twitch"; casos.append((d, "warmup.contas.kazlic-tiktok.plataforma"))
        d = warmup_dict(); del d["warmup"]["contas"]["kazlic-tiktok"]["plataforma"]; casos.append((d, "warmup.contas.kazlic-tiktok.plataforma"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["enabled"] = "true"; casos.append((d, "warmup.contas.kazlic-tiktok.enabled"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["enabled"] = 1; casos.append((d, "warmup.contas.kazlic-tiktok.enabled"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"] = []; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        d = warmup_dict(); del d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"]; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"] = [{"handle": "@Kazlic"}]; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"] = [{"handle": " ", "url": "https://x"}]; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"] = [{"handle": "@Kazlic", "url": 42}]; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["allowlist"] = ["@Kazlic"]; casos.append((d, "warmup.contas.kazlic-tiktok.allowlist"))
        for dados, campo in casos:
            with self.subTest(campo=campo):
                self.assert_campo(dados, campo)

    def test_tipos_e_campos_desconhecidos_nomeiam_campo(self):
        casos = []
        d = warmup_dict(); d["warmup"] = ["nao-mapa"]; casos.append((d, "warmup"))
        d = warmup_dict(); d["warmup"]["enabled"] = "true"; casos.append((d, "warmup.enabled"))
        d = warmup_dict(); d["warmup"]["enabled"] = 1; casos.append((d, "warmup.enabled"))
        d = warmup_dict(); d["warmup"]["faixas"] = [1, 2]; casos.append((d, "warmup.faixas"))
        d = warmup_dict(); d["warmup"]["tetos_globais"] = "x"; casos.append((d, "warmup.tetos_globais"))
        d = warmup_dict(); d["warmup"]["comentarios"]["enabled"] = "false"; casos.append((d, "warmup.comentarios.enabled"))
        d = warmup_dict(); d["warmup"]["campo_desconhecido"] = 1; casos.append((d, "warmup.campo_desconhecido"))
        d = warmup_dict(); d["warmup"]["faixas"]["foo_s"] = [1, 2]; casos.append((d, "warmup.faixas.foo_s"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"]["foo"] = 1; casos.append((d, "warmup.contas.kazlic-tiktok.foo"))
        d = warmup_dict(); d["warmup"]["contas"] = ["kazlic-tiktok"]; casos.append((d, "warmup.contas"))
        d = warmup_dict(); d["warmup"]["contas"]["kazlic-tiktok"] = "tiktok"; casos.append((d, "warmup.contas.kazlic-tiktok"))
        for dados, campo in casos:
            with self.subTest(campo=campo):
                self.assert_campo(dados, campo)


if __name__ == "__main__":
    unittest.main()
