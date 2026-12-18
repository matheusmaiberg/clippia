"""Mineração por frase (R1–R11): fronteira, beats, dedupe, cobertura, novidade, IDs, tela."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.contracts import Unit, UnitIndex, validate_moments_doc, make_moments_doc  # noqa: E402
from factories.moments import mining  # noqa: E402


def mkidx(texts, step=5.0):
    units, t = [], 0.0
    for k, txt in enumerate(texts):
        n = len(txt.split())
        units.append(Unit(f"u{k:04d}", k * 10, k * 10 + n - 1, t, t + step, txt))
        t += step
    return UnitIndex(units)


BASE = [
    "Emiru found a secret game mode.",
    "I bought this upgrade, it costs twenty dollars.",
    "I remember when I was young and played with my brother.",
    "I died and lost the round.",
    "The chat donated and everyone reacted.",
    "The sky is blue today.",
    "We won the match, victory royale.",
    "This is how to build a tower in ten seconds.",
    "They argued for ten minutes about the rules.",
    "That was the best part by far.",
    "Oh my god look at this.",
    "And then everything changed.",
]


def cand(k, beat="outro", score=100.0, tokens=(), tri=None, start=None):
    start = k * 30.0 if start is None else start
    return {"i": k * 10, "j": k * 10 + 5, "start": start, "end": start + 25.0, "dur": 25.0,
            "score": score, "beat": beat, "tokens": set(tokens),
            "tri": set(tri if tri is not None else {(str(k), "a", "b")}),
            "flags": [], "pauses": 0, "wpm": 150.0, "hook_val": 1.0, "payoff": 1.0,
            "profanity": 0.0, "subject_ok": True}


class TestFronteira(unittest.TestCase):
    def test_spans_comecam_e_terminam_em_frase(self):
        idx = mkidx(BASE)
        spans = list(mining.iter_phrase_spans(idx, min_dur=22, max_dur=60))
        self.assertTrue(spans)
        for i, j in spans:
            self.assertTrue(mining.starts_sentence(idx, i))
            self.assertTrue(mining.ends_sentence(idx.units[j]))

    def test_nao_termina_no_meio_da_frase(self):
        idx = mkidx(["This is so", "crazy right now.", "Another complete sentence here."])
        spans = list(mining.iter_phrase_spans(idx, min_dur=0, max_dur=60))
        self.assertIn((0, 1), spans)          # fecha em "."
        self.assertNotIn((0, 0), spans)       # "...so" não fecha frase
        self.assertIn((0, 2), spans)          # começa na 1ª frase e fecha na última
        self.assertNotIn((1, 2), spans)       # não começa no meio de uma frase


class TestBeats(unittest.TestCase):
    def test_taxonomia(self):
        self.assertEqual(mining.classify_beat("I bought the upgrade for twenty dollars."), "preco_upgrade")
        self.assertEqual(mining.classify_beat("I remember when I was young."), "historia_pessoal")
        self.assertEqual(mining.classify_beat("I died and lost the round."), "fail_morte")
        self.assertEqual(mining.classify_beat("The chat donated again."), "reacao_chat")
        self.assertEqual(mining.classify_beat("We won the victory royale."), "vitoria")
        self.assertEqual(mining.classify_beat("The sky is blue."), "outro")

    def test_reacao_acustica_nao_apaga_beat_tematico(self):
        self.assertEqual(mining.classify_beat("I bought the upgrade.", reaction=True), "preco_upgrade")
        self.assertEqual(mining.classify_beat("The sky is blue.", reaction=True), "reacao_chat")


class TestSelecao(unittest.TestCase):
    def test_dedupe_jaccard(self):
        a = cand(0, tri={("a", "b", "c")})
        b = cand(1, tri={("a", "b", "c")})
        out = mining.select([a, b], top=None)
        self.assertEqual(len(out), 1)

    def test_dedupe_mesmo_assunto_perto_no_tempo(self):
        a = cand(0, beat="pull_raro", start=0)
        b = cand(1, beat="pull_raro", start=60, tokens={"legendary"})
        a["tokens"] = {"legendary"}
        out = mining.select([a, b], top=None)
        self.assertEqual(len(out), 1)

    def test_mesmo_assunto_longe_no_tempo_nao_e_duplicata(self):
        a = cand(0, beat="pull_raro", start=0, tokens={"legendary"})
        b = cand(1, beat="pull_raro", start=1200, tokens={"legendary"})
        out = mining.select([a, b], top=None)
        self.assertEqual(len(out), 2)

    def test_min_score_e_teto_por_beat(self):
        cs = []
        for beat in ("pull_raro", "preco_upgrade", "fail_morte", "vitoria"):
            for k in range(10):
                cs.append(cand(len(cs), beat=beat, score=100 - len(cs)))
        out = mining.select(cs, top=None, min_score=0, max_per_beat_frac=0.1, max_outro_frac=0.1)
        counts = {}
        for c in out:
            counts[c["beat"]] = counts.get(c["beat"], 0) + 1
        self.assertTrue(out)
        self.assertLessEqual(max(counts.values()), 4)   # 10% de 40

    def test_min_score_corta_material_fraco(self):
        cs = [cand(0, score=10), cand(1, score=2)]
        self.assertEqual(len(mining.select(cs, top=None, min_score=5)), 1)

    def test_cobertura_por_bloco(self):
        # bloco 0 tem os dois melhores; bloco 1 tem o pior. Com cobertura, os dois blocos aparecem.
        cs = [cand(0, score=100, start=10), cand(1, score=90, start=200),
              cand(2, score=50, start=110)]
        out = mining.select(cs, top=2, block_s=100)
        blocks = {int(((c["start"] + c["end"]) / 2) // 100) for c in out}
        self.assertGreaterEqual(len(blocks), 2)   # não pegou dois do mesmo bloco


class TestFindPhrases(unittest.TestCase):
    def test_integracao_ids_estaveis_e_contrato(self):
        idx = mkidx(BASE)
        ms, met = mining.find_phrases(idx, min_dur=22, max_dur=60, subjects=["EMIRU"],
                                      top=None, block_s=0)
        self.assertTrue(ms)
        self.assertEqual(met["selecionados"], len(ms))
        self.assertEqual(validate_moments_doc(make_moments_doc("e", "s", {"name": "phrases"}, ms),
                                              idx, 22, 60), [])
        ms2, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, subjects=["EMIRU"],
                                     top=None, block_s=0)
        self.assertEqual([m["id"] for m in ms], [m["id"] for m in ms2])
        for m in ms:
            self.assertRegex(m["id"], r"^m-u\d{4}-[0-9a-f]{4}$")
            self.assertTrue(m.get("overlay") and m.get("title") and m.get("cta_question"))

    def test_exclude_used_remove_trecho_e_novelty_derruba_score(self):
        idx = mkidx(BASE)
        used = [(0.0, idx.units[-1].end)]
        sem, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, used_ranges=used,
                                     exclude_used=True, top=None, block_s=0)
        self.assertEqual(sem, [])
        base, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0)
        novo, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, used_ranges=used, novelty=True,
                                      top=None, block_s=0)
        self.assertEqual(len(base), len(novo))
        self.assertLessEqual(max(m["score"] for m in novo), max(m["score"] for m in base))


class TestReacaoWeight(unittest.TestCase):
    def test_reacao_weight_default_equivale_ao_peso_do_mining(self):
        idx = mkidx(BASE)
        signals = {u.uid: {"excitacao": 0.0, "reacao": False, "grito": False} for u in idx.units}
        signals["u0000"] = {"excitacao": 1.0, "reacao": True, "grito": True}
        signals["u0001"] = {"excitacao": 0.8, "reacao": True, "grito": False}
        default, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0,
                                         signals=signals, reacao_weight=None)
        explicit, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0,
                                          signals=signals, reacao_weight=mining.WEIGHTS["reacao"])
        self.assertEqual([m["score"] for m in default], [m["score"] for m in explicit])

    def test_reacao_weight_zero_remove_bonus_de_reacao(self):
        idx = mkidx(BASE)
        signals = {u.uid: {"excitacao": 0.0, "reacao": False, "grito": False} for u in idx.units}
        signals["u0000"] = {"excitacao": 1.0, "reacao": True, "grito": True}
        signals["u0001"] = {"excitacao": 0.8, "reacao": True, "grito": False}
        boosted, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0,
                                         signals=signals, reacao_weight=3.0)
        zeroed, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0,
                                        signals=signals, reacao_weight=0.0)
        self.assertGreaterEqual(max(m["score"] for m in boosted), max(m["score"] for m in zeroed))
        self.assertGreater(max(m["score"] for m in boosted), max(m["score"] for m in zeroed))

    def test_reacao_weight_sem_sinais_nao_muda(self):
        idx = mkidx(BASE)
        a, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0, reacao_weight=9.0)
        b, _ = mining.find_phrases(idx, min_dur=22, max_dur=60, top=None, block_s=0, reacao_weight=None)
        self.assertEqual([m["score"] for m in a], [m["score"] for m in b])


if __name__ == "__main__":
    unittest.main()
