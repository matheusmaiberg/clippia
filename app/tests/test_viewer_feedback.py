"""Registro de resultado + relatorio deterministico lote x reserva (PRD momentos-emocao-feedback, Fase 1).

Fixture sintetica com numeros conhecidos (calculados a mao):
- lote/curiosidade/ctx=true:  A(40,60) B(50,70) C(60,80)  -> stayed media/mediana 50/50; hold 70/70
- reserva/curiosidade/ctx=false: D(10,20) E(30,40)        -> stayed 20/20; hold 30/30
- reserva/tensao/ctx=true: F(hold=90, sem stayed)         -> hold 90/90 (n=1); stayed n=0
- G amostra=50 (< MIN_SAMPLE=100)                         -> nomeado em amostra_insuficiente, fora dos agregados
por viewer_effect curiosidade (A-E): stayed [40,50,60,10,30] media 38 mediana 40;
  hold [60,70,80,20,40] media 54 mediana 60.
por context_ok=true (A,B,C,F): stayed media/mediana 50/50; hold [60,70,80,90] media 75 mediana 75.
"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import core.viewer_feedback as fb


def _entry(clip_id, gate, effect, ctx, stayed=None, hold=None, amostra=1000, **kw):
    e = {
        "schema": fb.SCHEMA,
        "clip_id": clip_id,
        "versao": "C01",
        "gate": gate,
        "viewer_effect": effect,
        "context_ok": ctx,
        "measured_at": "2026-12-20",
        "platform": "youtube",
        "amostra": amostra,
        "fonte": "analytics manual",
    }
    if stayed is not None:
        e["stayed_to_watch"] = stayed
    if hold is not None:
        e["hold_3s"] = hold
    e.update(kw)
    return e


def _fixture():
    return [
        _entry("A", "lote", "curiosidade", True, stayed=40, hold=60),
        _entry("B", "lote", "curiosidade", True, stayed=50, hold=70, variante="v2"),
        _entry("C", "lote", "curiosidade", True, stayed=60, hold=80),
        _entry("D", "reserva", "curiosidade", False, stayed=10, hold=20),
        _entry("E", "reserva", "curiosidade", False, stayed=30, hold=40),
        _entry("F", "reserva", "tensao", True, hold=90),
        _entry("G", "lote", "curiosidade", True, stayed=99, hold=99, amostra=50),
    ]


class TestValidacao(unittest.TestCase):
    def test_fixture_valida_sem_erros(self):
        self.assertEqual(fb.validate_registry(_fixture()), [])

    def test_campo_obrigatorio_faltante_nomeado(self):
        e = _entry("A", "lote", "curiosidade", True, stayed=40)
        del e["platform"]
        erros = fb.validate_registry([e])
        self.assertTrue(any("platform" in x for x in erros), erros)

    def test_gate_fora_do_enum_nomeado(self):
        erros = fb.validate_registry([_entry("A", "pass", "curiosidade", True, stayed=40)])
        self.assertTrue(any("gate" in x for x in erros), erros)

    def test_viewer_effect_fora_do_enum_nomeado(self):
        erros = fb.validate_registry([_entry("A", "lote", "medo", True, stayed=40)])
        self.assertTrue(any("viewer_effect" in x for x in erros), erros)

    def test_sem_nenhuma_metrica_nomeado(self):
        erros = fb.validate_registry([_entry("A", "lote", "curiosidade", True)])
        self.assertTrue(any("stayed_to_watch" in x and "hold_3s" in x for x in erros), erros)

    def test_metrica_fora_da_faixa_nomeada(self):
        erros = fb.validate_registry([_entry("A", "lote", "curiosidade", True, stayed=150)])
        self.assertTrue(any("stayed_to_watch" in x for x in erros), erros)

    def test_data_invalida_nomeada(self):
        e = _entry("A", "lote", "curiosidade", True, stayed=40, measured_at="20/12/2026")
        erros = fb.validate_registry([e])
        self.assertTrue(any("measured_at" in x for x in erros), erros)

    def test_context_ok_indefinido_nomeado(self):
        e = _entry("A", "lote", "curiosidade", True, stayed=40)
        e["context_ok"] = "talvez"
        erros = fb.validate_registry([e])
        self.assertTrue(any("context_ok" in x for x in erros), erros)

    def test_campo_desconhecido_nomeado(self):
        e = _entry("A", "lote", "curiosidade", True, stayed=40, score_secreto=9)
        erros = fb.validate_registry([e])
        self.assertTrue(any("score_secreto" in x for x in erros), erros)

    def test_schema_errado_nomeado(self):
        e = _entry("A", "lote", "curiosidade", True, stayed=40, schema="outro/9")
        erros = fb.validate_registry([e])
        self.assertTrue(any("schema" in x for x in erros), erros)

    def test_amostra_invalida_nomeada(self):
        erros = fb.validate_registry([_entry("A", "lote", "curiosidade", True, stayed=40, amostra=-3)])
        self.assertTrue(any("amostra" in x for x in erros), erros)


class TestRelatorio(unittest.TestCase):
    def test_agregados_por_gate(self):
        r = fb.build_report(_fixture())
        lote = r["por_gate"]["lote"]
        self.assertEqual(lote["n"], 3)
        self.assertEqual(lote["stayed_to_watch"], {"n": 3, "media": 50.0, "mediana": 50.0})
        self.assertEqual(lote["hold_3s"], {"n": 3, "media": 70.0, "mediana": 70.0})
        res = r["por_gate"]["reserva"]
        self.assertEqual(res["n"], 3)
        self.assertEqual(res["stayed_to_watch"], {"n": 2, "media": 20.0, "mediana": 20.0})
        self.assertEqual(res["hold_3s"], {"n": 3, "media": 50.0, "mediana": 40.0})

    def test_agregados_por_viewer_effect_e_context_ok(self):
        r = fb.build_report(_fixture())
        cur = r["por_viewer_effect"]["curiosidade"]
        self.assertEqual(cur["n"], 5)
        self.assertEqual(cur["stayed_to_watch"], {"n": 5, "media": 38.0, "mediana": 40.0})
        self.assertEqual(cur["hold_3s"], {"n": 5, "media": 54.0, "mediana": 60.0})
        ten = r["por_viewer_effect"]["tensao"]
        self.assertEqual(ten["stayed_to_watch"], {"n": 0, "media": None, "mediana": None})
        self.assertEqual(ten["hold_3s"], {"n": 1, "media": 90.0, "mediana": 90.0})
        ctx_t = r["por_context_ok"]["true"]
        self.assertEqual(ctx_t["hold_3s"], {"n": 4, "media": 75.0, "mediana": 75.0})
        self.assertEqual(r["por_context_ok"]["false"]["stayed_to_watch"]["media"], 20.0)

    def test_amostra_insuficiente_nomeada_e_excluida(self):
        r = fb.build_report(_fixture())
        self.assertEqual(r["amostra_insuficiente"], ["G"])
        self.assertEqual(r["n_total"], 7)
        self.assertEqual(r["n_validos"], 6)

    def test_registro_vazio(self):
        r = fb.build_report([])
        self.assertEqual(r["n_total"], 0)
        self.assertEqual(r["por_gate"], {})
        self.assertEqual(r["amostra_insuficiente"], [])
        self.assertIn("sem registros", fb.render_report(r))

    def test_deterministico(self):
        a, b = fb.build_report(_fixture()), fb.build_report(list(reversed(_fixture())))
        self.assertEqual(a, b)
        self.assertEqual(fb.render_report(a), fb.render_report(a))

    def test_relatorio_recusa_registro_invalido(self):
        bad = [_entry("A", "lote", "curiosidade", True, stayed=40, plataforma="x")]
        with self.assertRaises(ValueError):
            fb.build_report(bad)

    def test_render_contem_tabela_sem_score(self):
        txt = fb.render_report(fb.build_report(_fixture()))
        self.assertIn("| lote | 3 |", txt)
        self.assertIn("G", txt)
        self.assertNotIn("score", txt.lower())


class TestCarga(unittest.TestCase):
    def test_load_roundtrip_e_ausente(self):
        with TemporaryDirectory() as td:
            p = Path(td) / "retencao.jsonl"
            self.assertEqual(fb.load_registry(p), [])
            p.write_text("\n".join(json.dumps(e) for e in _fixture()) + "\n", encoding="utf-8")
            got = fb.load_registry(p)
            self.assertEqual(fb.validate_registry(got), [])
            self.assertEqual(fb.build_report(got)["n_validos"], 6)

    def test_load_linha_malformada_nomeia_linha(self):
        with TemporaryDirectory() as td:
            p = Path(td) / "retencao.jsonl"
            p.write_text('{"schema": "retencao/1"}\n{quebrado\n', encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                fb.load_registry(p)
            self.assertIn("2", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
