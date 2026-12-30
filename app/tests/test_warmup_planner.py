"""F1 warmup: planejador puro (RF2-RF5, RF10, RF12-RF14) + CLI plan."""
from __future__ import annotations

import hashlib
import io
import json
import math
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.config import (  # noqa: E402
    ScraperConfig,
    WarmupAlvo,
    WarmupComentarios,
    WarmupConfig,
    WarmupConta,
    WarmupFaixas,
    WarmupTetos,
)
from scraper.models import canonical_json  # noqa: E402
from scraper.warmup.models import plan_sha1  # noqa: E402
from scraper.warmup.planner import WarmupPlanError, planejar  # noqa: E402
from scraper.warmup.state import WarmupState  # noqa: E402

DATA = date(2026, 12, 31)
ATIVAS = {"like", "follow", "comment"}
PASSIVAS = {"open_feed", "watch", "scroll", "view_profile", "pause"}


def config(
    *,
    enabled: bool = True,
    passivo_pct: int = 80,
    prob_descanso: float = 0.0,
    max_sessoes_dia: int = 1,
    max_like: int = 1,
    max_follow: int = 1,
    comentarios_enabled: bool = False,
    comentarios_max_sessao: int = 1,
    comentarios_max_dia: int = 1,
    conta_enabled: bool = True,
    allowlist: tuple[str, ...] = ("@A", "@B", "@C", "@D"),
    faixas: WarmupFaixas | None = None,
) -> ScraperConfig:
    warmup = WarmupConfig(
        enabled=enabled,
        passivo_pct=passivo_pct,
        faixas=faixas or WarmupFaixas(),
        tetos_globais=WarmupTetos(
            max_sessoes_dia=max_sessoes_dia,
            dias_descanso_prob=prob_descanso,
            max_like_sessao=max_like,
            max_follow_sessao=max_follow,
        ),
        comentarios=WarmupComentarios(
            enabled=comentarios_enabled,
            max_por_sessao=comentarios_max_sessao,
            max_por_dia=comentarios_max_dia,
        ),
        contas={
            "kazlic-tiktok": WarmupConta(
                plataforma="tiktok",
                browser="clippia-kazlic-gmail-com",
                username_esperado="@kazliccmindset",
                enabled=conta_enabled,
                allowlist=tuple(
                    WarmupAlvo(handle=h, url=f"https://www.tiktok.com/{h}")
                    for h in allowlist
                ),
            )
        },
    )
    return ScraperConfig(warmup=warmup)


def estado_vazio() -> WarmupState:
    return WarmupState(conta="kazlic-tiktok")


class PlannerDeterminismoTests(unittest.TestCase):
    def test_mesma_seed_mesmo_sha1(self):
        cfg = config()
        p1 = planejar("kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed="seed-fixa")
        p2 = planejar("kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed="seed-fixa")
        self.assertEqual(p1, p2)
        self.assertEqual(plan_sha1(p1), plan_sha1(p2))
        esperado = hashlib.sha1(canonical_json(p1).encode("utf-8")).hexdigest()
        self.assertEqual(plan_sha1(p1), esperado)

    def test_seeds_diferentes_variam_tempos(self):
        cfg = config()
        tempos = set()
        for i in range(20):
            plano = planejar(
                "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed=f"seed-{i}")
            tempos.add(tuple(
                (a["tipo"], a["dwell_s"], a["gap_s"]) for a in plano["acoes"]))
        self.assertGreater(len(tempos), 1)

    def test_plano_tem_schema_e_campos_do_contrato(self):
        plano = planejar(
            "kazlic-tiktok", config(), estado_vazio(), data=DATA, seed="s1")
        self.assertEqual(plano["schema"], "clippia/scraper/warmup-plan/1")
        self.assertEqual(plano["conta"], "kazlic-tiktok")
        self.assertEqual(plano["plataforma"], "tiktok")
        self.assertEqual(plano["data"], "2026-12-31")
        self.assertEqual(plano["seed"], "s1")
        self.assertEqual(plano["passivo_pct"], 80)
        self.assertFalse(plano["dia_de_descanso"])
        self.assertEqual(plano["acoes"][0]["tipo"], "open_feed")
        self.assertEqual(plano["acoes"][0]["gap_s"], 0)
        for acao in plano["acoes"]:
            self.assertIs(type(acao["dwell_s"]), int)
            self.assertIs(type(acao["gap_s"]), int)


class PlannerVarreduraTests(unittest.TestCase):
    def test_rf3_rf4_valem_em_200_seeds(self):
        cfg = config()
        w = cfg.warmup
        dwell_por_tipo = {
            "watch": w.faixas.dwell_watch_s,
            "open_feed": w.faixas.dwell_scroll_s,
            "scroll": w.faixas.dwell_scroll_s,
            "view_profile": w.faixas.dwell_watch_s,
            "pause": w.faixas.dwell_scroll_s,
            "like": w.faixas.dwell_watch_s,
            "follow": w.faixas.dwell_watch_s,
        }
        for i in range(200):
            seed = f"varredura-{i}"
            plano = planejar(
                "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed=seed)
            with self.subTest(seed=seed):
                acoes = plano["acoes"]
                ativas = [a for a in acoes if a["tipo"] in ATIVAS]
                passivas = [a for a in acoes if a["tipo"] in PASSIVAS]
                self.assertEqual(
                    plano["contadores"],
                    {"passivas": len(passivas), "ativas": len(ativas)})
                self.assertLessEqual(len(ativas), 2)  # tetos default 1+1, sem comment
                self.assertNotIn("comment", [a["tipo"] for a in acoes])
                if ativas:
                    preciso = math.ceil(len(ativas) * 80 / 20)
                    self.assertGreaterEqual(len(passivas), preciso)
                    idx = [j for j, a in enumerate(acoes) if a["tipo"] in ATIVAS]
                    self.assertGreaterEqual(idx[0], 2)  # nunca 1ª; >=2 passivas antes
                    self.assertEqual(acoes[idx[0] - 1]["tipo"] in PASSIVAS, True)
                    self.assertEqual(acoes[idx[0] - 2]["tipo"] in PASSIVAS, True)
                    for ant, prox in zip(idx, idx[1:]):
                        self.assertGreaterEqual(prox - ant, 3)  # >=2 passivas entre
                alvos_ativas = [a["alvo"] for a in ativas]
                self.assertEqual(len(alvos_ativas), len(set(alvos_ativas)))
                alvos_dirigidos = [a["alvo"] for a in acoes if a["alvo"] != "feed"]
                self.assertEqual(len(alvos_dirigidos), len(set(alvos_dirigidos)))
                for j, acao in enumerate(acoes):
                    lo, hi = dwell_por_tipo[acao["tipo"]]
                    self.assertGreaterEqual(acao["dwell_s"], lo)
                    self.assertLessEqual(acao["dwell_s"], hi)
                    if j == 0:
                        self.assertEqual(acao["gap_s"], 0)
                    else:
                        glo, ghi = w.faixas.gap_entre_acoes_s
                        self.assertGreaterEqual(acao["gap_s"], glo)
                        self.assertLessEqual(acao["gap_s"], ghi)
                total = sum(a["dwell_s"] + a["gap_s"] for a in acoes)
                self.assertGreaterEqual(total, w.faixas.duracao_sessao_min_s[0])

    def test_rf3_com_passivo_pct_50(self):
        cfg = config(passivo_pct=50)
        for i in range(50):
            plano = planejar(
                "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed=f"p50-{i}")
            ativas = plano["contadores"]["ativas"]
            if ativas:
                self.assertGreaterEqual(
                    plano["contadores"]["passivas"], math.ceil(ativas * 50 / 50))


class PlannerDescansoEKillSwitchTests(unittest.TestCase):
    def test_dia_de_descanso_prob_1_e_reproduzivel(self):
        cfg = config(prob_descanso=1.0)
        plano = planejar(
            "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed="qualquer")
        self.assertTrue(plano["dia_de_descanso"])
        self.assertEqual(plano["acoes"], [])
        self.assertEqual(plano["contadores"], {"passivas": 0, "ativas": 0})
        plano2 = planejar(
            "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed="qualquer")
        self.assertEqual(plan_sha1(plano), plan_sha1(plano2))

    def test_dia_de_descanso_segue_a_formula_semeada(self):
        cfg = config(prob_descanso=0.15)
        achou = False
        for i in range(200):
            seed = f"descanso-{i}"
            sorteio = random.Random(f"{seed}:{DATA.isoformat()}:kazlic-tiktok:descanso").random()
            plano = planejar(
                "kazlic-tiktok", cfg, estado_vazio(), data=DATA, seed=seed)
            self.assertEqual(plano["dia_de_descanso"], sorteio < 0.15)
            achou = achou or plano["dia_de_descanso"]
        self.assertTrue(achou)

    def test_kill_switch_global(self):
        with self.assertRaises(WarmupPlanError) as ctx:
            planejar("kazlic-tiktok", config(enabled=False), estado_vazio(),
                     data=DATA, seed="s")
        self.assertEqual(ctx.exception.code, "warmup_desativado")

    def test_kill_switch_por_conta(self):
        with self.assertRaises(WarmupPlanError) as ctx:
            planejar("kazlic-tiktok", config(conta_enabled=False), estado_vazio(),
                     data=DATA, seed="s")
        self.assertEqual(ctx.exception.code, "conta_desativada")

    def test_conta_nao_encontrada(self):
        with self.assertRaises(WarmupPlanError) as ctx:
            planejar("outra-conta", config(), estado_vazio(), data=DATA, seed="s")
        self.assertEqual(ctx.exception.code, "conta_nao_encontrada")

    def test_teto_diario(self):
        estado = WarmupState(
            conta="kazlic-tiktok", sessoes_por_dia={"2026-12-31": 1})
        with self.assertRaises(WarmupPlanError) as ctx:
            planejar("kazlic-tiktok", config(), estado, data=DATA, seed="s")
        self.assertEqual(ctx.exception.code, "teto_diario")


class PlannerCooldownTests(unittest.TestCase):
    def test_like_em_cooldown_fica_fora(self):
        cfg = config(max_like=1, max_follow=0)
        estado = WarmupState(
            conta="kazlic-tiktok",
            acoes={
                f"{h}|like": {"ultima_vez": "2026-12-30T23:00:00+00:00"}
                for h in ("@A", "@B", "@C", "@D")
            },
        )
        plano = planejar("kazlic-tiktok", cfg, estado, data=DATA, seed="s")
        self.assertNotIn("like", [a["tipo"] for a in plano["acoes"]])

    def test_like_fora_do_cooldown_pode_entrar(self):
        cfg = config(max_like=1, max_follow=0, allowlist=("@A",))
        estado = WarmupState(
            conta="kazlic-tiktok",
            acoes={"@A|like": {"ultima_vez": "2026-12-01T00:00:00+00:00"}},
        )
        plano = planejar("kazlic-tiktok", cfg, estado, data=DATA, seed="s")
        self.assertIn("like", [a["tipo"] for a in plano["acoes"]])

    def test_ja_seguindo_fica_fora_do_follow(self):
        cfg = config(max_like=0, max_follow=1, allowlist=("@A", "@B"))
        estado = WarmupState(conta="kazlic-tiktok", seguindo=["@A", "@B"])
        plano = planejar("kazlic-tiktok", cfg, estado, data=DATA, seed="s")
        tipos = [a["tipo"] for a in plano["acoes"]]
        self.assertNotIn("follow", tipos)
        self.assertEqual(plano["contadores"]["ativas"], 0)


def rascunho(**kw) -> dict:
    base = {
        "draft_id": "draft-1",
        "conta": "kazlic-tiktok",
        "alvo": "@A",
        "status": "aprovado",
        "texto": "opinião ácida específica sobre o post",
        "texto_sha1": hashlib.sha1(
            "opinião ácida específica sobre o post".encode("utf-8")).hexdigest(),
        "expira_em": "2027-01-10T00:00:00+00:00",
    }
    base.update(kw)
    return base


class PlannerCommentTests(unittest.TestCase):
    def cfg_comment(self, **kw) -> ScraperConfig:
        kw.setdefault("comentarios_enabled", True)
        kw.setdefault("max_like", 0)
        kw.setdefault("max_follow", 0)
        kw.setdefault("allowlist", ("@A",))
        return config(**kw)

    def test_comment_so_com_rascunho_aprovado_valido(self):
        plano = planejar(
            "kazlic-tiktok", self.cfg_comment(), estado_vazio(),
            data=DATA, seed="s", rascunhos_aprovados=[rascunho()])
        comments = [a for a in plano["acoes"] if a["tipo"] == "comment"]
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0]["alvo"], "@A")
        self.assertEqual(comments[0]["draft_id"], "draft-1")
        self.assertEqual(comments[0]["texto_sha1"], rascunho()["texto_sha1"])
        self.assertNotIn("texto", comments[0])
        self.assertNotIn("opinião ácida", canonical_json(plano))

    def test_sem_rascunho_nao_ha_comment(self):
        plano = planejar(
            "kazlic-tiktok", self.cfg_comment(), estado_vazio(),
            data=DATA, seed="s")
        self.assertNotIn("comment", [a["tipo"] for a in plano["acoes"]])

    def test_comentarios_desligados_nao_ha_comment_mesmo_com_draft(self):
        plano = planejar(
            "kazlic-tiktok", self.cfg_comment(comentarios_enabled=False),
            estado_vazio(), data=DATA, seed="s",
            rascunhos_aprovados=[rascunho()])
        self.assertNotIn("comment", [a["tipo"] for a in plano["acoes"]])

    def test_draft_pendente_expirado_ou_de_outra_conta_nao_entra(self):
        sem_status = rascunho(); del sem_status["status"]
        sem_conta = rascunho(); del sem_conta["conta"]
        sem_expira = rascunho(); del sem_expira["expira_em"]
        sem_id = rascunho(); del sem_id["draft_id"]
        for draft in (
            rascunho(status="pendente"),
            rascunho(status="rejeitado"),
            rascunho(status=""),
            sem_status,
            rascunho(expira_em="2026-12-01T00:00:00+00:00"),
            sem_expira,
            rascunho(conta="outra-conta"),
            sem_conta,
            rascunho(alvo="@ForaDaAllowlist"),
            rascunho(texto_sha1="0" * 40),
            sem_id,
        ):
            with self.subTest(draft=str(draft)[:70]):
                plano = planejar(
                    "kazlic-tiktok", self.cfg_comment(), estado_vazio(),
                    data=DATA, seed="s", rascunhos_aprovados=[draft])
                self.assertNotIn(
                    "comment", [a["tipo"] for a in plano["acoes"]])

    def test_teto_diario_de_comentario_bloqueia(self):
        estado = WarmupState(
            conta="kazlic-tiktok", comentarios_por_dia={"2026-12-31": 1})
        plano = planejar(
            "kazlic-tiktok", self.cfg_comment(), estado, data=DATA, seed="s",
            rascunhos_aprovados=[rascunho()])
        self.assertNotIn("comment", [a["tipo"] for a in plano["acoes"]])


def cfg_yaml(tmp: Path, *, enabled: bool = True) -> Path:
    dados = {
        "warmup": {
            "enabled": enabled,
            "passivo_pct": 80,
            "tetos_globais": {"dias_descanso_prob": 0.0},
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


class WarmupPlanCliTests(unittest.TestCase):
    def test_plan_imprime_json_e_nao_escreve_nada(self):
        from factories.scraper.cli import cmd_warmup_plan

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = tmp_path / "warmup"
            a = SimpleNamespace(account="kazlic-tiktok", date="2026-12-31")
            saida = io.StringIO()
            with redirect_stdout(saida):
                resultado = cmd_warmup_plan(
                    a, config_path=cfg_yaml(tmp_path), warmup_root=base)
            dados = json.loads(saida.getvalue())
            self.assertEqual(dados["schema"], "clippia/scraper/warmup-plan/1")
            self.assertEqual(dados["conta"], "kazlic-tiktok")
            self.assertIn("plan_sha1", dados)
            plano = {k: v for k, v in dados.items() if k != "plan_sha1"}
            self.assertEqual(plan_sha1(plano), dados["plan_sha1"])
            self.assertEqual(resultado["plan_sha1"], dados["plan_sha1"])
            self.assertFalse(base.exists())  # zero escrita: nem estado foi criado

    def test_plan_repetido_mesma_data_mesmo_sha1(self):
        from factories.scraper.cli import cmd_warmup_plan

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = cfg_yaml(tmp_path)
            shas = set()
            for _ in range(2):
                a = SimpleNamespace(account="kazlic-tiktok", date="2026-12-31")
                saida = io.StringIO()
                with redirect_stdout(saida):
                    cmd_warmup_plan(
                        a, config_path=cfg, warmup_root=tmp_path / "warmup")
                shas.add(json.loads(saida.getvalue())["plan_sha1"])
            self.assertEqual(len(shas), 1)

    def test_plan_kill_switch_e_erro_json_com_exit_nao_zero(self):
        from factories.scraper.cli import cmd_warmup_plan

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = SimpleNamespace(account="kazlic-tiktok", date="2026-12-31")
            saida = io.StringIO()
            with redirect_stdout(saida):
                with self.assertRaises(SystemExit) as ctx:
                    cmd_warmup_plan(
                        a, config_path=cfg_yaml(tmp_path, enabled=False),
                        warmup_root=tmp_path / "warmup")
            self.assertNotEqual(ctx.exception.code, 0)
            self.assertEqual(json.loads(saida.getvalue())["erro"], "warmup_desativado")

    def test_plan_data_invalida_e_erro_json(self):
        from factories.scraper.cli import cmd_warmup_plan

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            a = SimpleNamespace(account="kazlic-tiktok", date="31-12-2026")
            saida = io.StringIO()
            with redirect_stdout(saida):
                with self.assertRaises(SystemExit) as ctx:
                    cmd_warmup_plan(
                        a, config_path=cfg_yaml(tmp_path),
                        warmup_root=tmp_path / "warmup")
            self.assertNotEqual(ctx.exception.code, 0)
            self.assertEqual(json.loads(saida.getvalue())["erro"], "data_invalida")


if __name__ == "__main__":
    unittest.main()
