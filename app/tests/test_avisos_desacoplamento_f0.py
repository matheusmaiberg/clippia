"""Fase 0 (caracterização) do PRD avisos-regras-desacoplamento.

Testes mínimos para travar o comportamento atual crítico antes da Fase 1.
Sem mídia real, sem .clippia, sem rede.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.contracts import UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402
from core.policy import CampaignPolicy  # noqa: E402
from factories.agents.swarm.agentes import pregate  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from factories.edit import post  # noqa: E402
from factories.stages.units import build_units  # noqa: E402


def _idx(texts: dict[int, str] | None = None, n: int = 12):
    """UnitIndex sintético (mesmo padrão de test_parts.make, sem depender dele)."""
    ws, t = [], 0.0
    for k in range(n):
        txt = (texts or {}).get(k, f"neutral phrase number {k} goes here now")
        toks = txt.split()
        for i, w in enumerate(toks):
            punct = "." if i == len(toks) - 1 and not w.endswith((".", "?", "!")) else ""
            ws.append({"w": " " + w + punct, "s": t, "e": t + 0.45, "p": 1.0})
            t += 0.5
        t += 0.2
    tr = {"duration": t, "segments": [{"words": ws}]}
    return UnitIndex.from_doc({"schema": "units/1", "units": build_units(tr, 12.0, 0.15, 1)}), ws


def _moment(idx: UnitIndex, *, hook_k: int = 0, body_start: int = 1, body_end: int = 6, overlay=None):
    us = idx.units
    parts = [
        {"role": "hook", "u_start": us[hook_k].uid, "u_end": us[hook_k].uid},
        {"role": "payoff", "u_start": us[body_start].uid, "u_end": us[body_end].uid},
    ]
    m = {
        "id": "m001",
        "u_start": us[min(hook_k, body_start)].uid,
        "u_end": us[max(hook_k, body_end)].uid,
        "start": us[min(hook_k, body_start)].start,
        "end": us[max(hook_k, body_end)].end,
        "dur": sum(us[k].dur for k in [hook_k] + list(range(body_start, body_end + 1))),
        "parts": parts,
        "hook_uid": us[hook_k].uid,
        "hook": us[hook_k].text,
        "overlay": overlay or [],
    }
    return m


def _ctx(tmp: Path, idx: UnitIndex, *, t_min: float = 0.0):
    c = Campaign(root=tmp)
    (c.cameras).mkdir(parents=True, exist_ok=True)
    (c.documentos).mkdir(parents=True, exist_ok=True)
    (c.interno).mkdir(parents=True, exist_ok=True)
    return Ctx(
        c=c,
        idx=idx,
        units_key="units_test",
        episode="ep1",
        client=object(),
        catalog={},
        routing={"capabilities": {}},
        params={"t_min": t_min},
    )


class PregateProcessCharacterization(unittest.TestCase):
    def test_limpo_quando_nada_detectado(self):
        idx, words = _idx()
        m = _moment(idx)
        with tempfile.TemporaryDirectory() as td:
            gate = pregate.Gate(_ctx(Path(td), idx), [], [])
            out, info = gate.process(m, words)
        self.assertIsNotNone(out)
        self.assertEqual(info["estado"], "limpo")
        self.assertEqual(info["acoes"], [])
        self.assertEqual(info["anotacoes"], [])

    def test_anuncio_inteiro_descarta_objetivo(self):
        # >= 50% das unidades com sponsor => anuncio_inteiro => descartado (nunca anotado)
        sponsor = "use code doublecoverage25 promo code now please"
        idx, words = _idx({k: sponsor for k in range(8)}, n=8)
        m = _moment(idx, hook_k=0, body_start=1, body_end=7)
        with tempfile.TemporaryDirectory() as td:
            gate = pregate.Gate(_ctx(Path(td), idx), [], [])
            out, info = gate.process(m, words)
        self.assertIsNone(out)
        self.assertEqual(info["estado"], "descartado")
        self.assertEqual(info["motivo"], "anuncio_inteiro")
        self.assertIn("patrocínio", info["detalhe"])

    def test_pronome_sem_dono_sem_conserto_vira_anotacao_nao_descarta(self):
        # pronome no hook, sem pessoa nomeada, sem stories/alts/refs -> sem conserto => anotado.
        idx, words = _idx({0: "He picked me to fight that night", 1: "it was a crazy moment for sure",
                           2: "the crowd went wild after that", 3: "nobody expected it at all",
                           4: "the arena was completely silent", 5: "then everything changed fast",
                           6: "people still talk about it"}, n=8)
        m = _moment(idx, hook_k=0, body_start=1, body_end=6)
        with tempfile.TemporaryDirectory() as td:
            gate = pregate.Gate(_ctx(Path(td), idx), [], [])
            out, info = gate.process(m, words)
        self.assertIsNotNone(out, "risco não-objetivo não deve descartar")
        self.assertEqual(info["estado"], "anotado")
        self.assertTrue(any(a["code"] == "pronome_sem_dono" for a in info["anotacoes"]))

    def test_faixa_excluida_descarta_objetivo(self):
        # t_min acima do início do momento => touches_blocked por antes_do_t_min.
        idx, words = _idx()
        m = _moment(idx)
        with tempfile.TemporaryDirectory() as td:
            gate = pregate.Gate(_ctx(Path(td), idx, t_min=99999.0), [], [])
            out, info = gate.process(m, words)
        self.assertIsNone(out)
        self.assertEqual(info["estado"], "descartado")
        self.assertEqual(info["motivo"], "faixa_excluida")


class PostValidateStaleCodigos(unittest.TestCase):
    def _seed(self):
        spec = json.loads((Path(__file__).parent / "fixtures" / "post" / "clip_c08.json").read_text(encoding="utf-8"))
        policy = CampaignPolicy(name="david-benavidez", hashtags_base=("DoubleCoverage",), marcas_bloqueadas=("Nike",),
                                checklist=("- [ ] Legenda com #DoubleCoverage", "- [ ] Texto de tela em inglês"))
        return post.seed(spec, policy, words=[], creditos=[], base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "x"}, agora="2026-01-01T00:00:00", recipe={}), spec, policy

    def test_validate_codigos_principais(self):
        p, _spec, policy = self._seed()
        p["hashtags"] = []  # remove hashtag obrigatória
        p["titulo"] = p["titulo"] + " <b>"
        achados = post.validate(p, policy)
        codigos = {f["codigo"] for f in achados if f["nivel"] == "ERRO"}
        self.assertIn("hashtag_obrigatoria", codigos)
        self.assertIn("yt_caractere_proibido", codigos)

    def test_stale_texto_erro_e_trecho_aviso(self):
        p, spec, _policy = self._seed()
        spec2 = dict(spec)
        spec2["title"] = spec["title"] + " changed"
        st = post.stale(p, spec2)
        self.assertTrue(any(f["codigo"] == "post_stale" and f["nivel"] == "ERRO" for f in st))

        # trecho move > tolerância => AVISO post_stale_trechos
        spec3 = dict(spec)
        spec3["segments"] = [[a + 1.0, b + 1.0] for a, b in spec["segments"]]
        st2 = post.stale(p, spec3)
        self.assertTrue(any(f["codigo"] == "post_stale_trechos" and f["nivel"] == "AVISO" for f in st2))


if __name__ == "__main__":
    unittest.main()
