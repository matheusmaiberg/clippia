import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import recipe as R, resolve  # noqa: E402
from core.contracts import UnitIndex, make_moment, make_moments_doc, parts_duration, validate_moment, validate_moments_doc  # noqa: E402
from factories.moments import features, llm  # noqa: E402
from factories.stages.units import build_units  # noqa: E402


def make(n_units=60, texts=None):
    """n_units frases de 5 palavras (0,5 s por palavra => 2,5 s por unidade, 0,2 s de pausa entre frases)."""
    ws, t = [], 0.0
    for k in range(n_units):
        txt = (texts or {}).get(k)
        toks = txt.split() if txt else [f"w{k}_{i}" for i in range(5)]
        for i, w in enumerate(toks):
            ws.append({"w": " " + (w + "." if i == len(toks) - 1 and not w.endswith((".", "?", "!")) else w), "s": t, "e": t + 0.45, "p": 1.0})
            t += 0.5
        t += 0.2
    tr = {"duration": t, "segments": [{"words": ws}]}
    idx = UnitIndex.from_doc({"schema": "units/1", "units": build_units(tr, 12.0, 0.15, 1)})
    return idx, ws


def parts(**kw):
    return [{"role": "hook", "u_start": kw.get("hook", "u0030"), "u_end": kw.get("hook_end", kw.get("hook", "u0030"))},
            {"role": "setup", "u_start": "u0001", "u_end": "u0002"},
            {"role": "tension", "u_start": "u0003", "u_end": "u0010", "drop": ["u0005"]},
            {"role": "payoff", "u_start": "u0011", "u_end": "u0011"}]


class MomentParts(unittest.TestCase):
    def setUp(self):
        self.idx, self.words = make()

    def moment(self, **kw):
        p = kw.pop("p", parts())
        return make_moment(self.idx, "m001", 1, "x", "x", 1.0, kw.pop("hook", "w30_0 w30_1"), "r", parts=p, **kw)

    def test_story_bounds_and_duration_come_from_parts(self):
        m = self.moment()
        self.assertEqual((m["u_start"], m["u_end"]), ("u0001", "u0030"))
        # hook 2,5 + setup 5,2 + tensão (8 unidades - 1 drop => dois grupos) + payoff 2,5
        # unidade 2,45 s, pausa 0,25 s: gancho 2,45 + setup 5,15 + tensão (u3-4: 5,15 e u6-10: 13,25; u5 dropada) + payoff 2,45
        self.assertAlmostEqual(m["dur"], 28.45, places=2)
        self.assertAlmostEqual(parts_duration(self.idx, m["parts"]), 28.45, places=2)
        self.assertEqual(validate_moment(m, self.idx, 15, 60), [])

    def test_rejects_duplicate_units_bad_roles_non_literal_hook_and_long_hook_and_far_story(self):
        dup = self.moment(p=parts() + [{"role": "payoff", "u_start": "u0002", "u_end": "u0002"}])
        self.assertTrue(any("mais de uma parte" in e for e in validate_moment(dup, self.idx, 5, 90)))
        bad_order = self.moment(p=[parts()[1], parts()[0], parts()[2], parts()[3]])
        self.assertTrue(any("primeira 'hook'" in e for e in validate_moment(bad_order, self.idx, 5, 90)))
        m = self.moment(hook="texto inventado")
        self.assertTrue(any("literal" in e for e in validate_moment(m, self.idx, 15, 60)))
        long_hook = self.moment(p=parts(hook="u0030", hook_end="u0031"), hook="w30_0")        # 2 unidades = 5 s
        self.assertTrue(any("hook falado" in e for e in validate_moment(long_hook, self.idx, 5, 90)))
        far = self.moment(p=parts(hook="u0059"), hook="w59_0")                              # u0001..u0059 > 120 s
        self.assertTrue(any("história de" in e for e in validate_moment(far, self.idx, 5, 200)))
        short = self.moment()
        self.assertTrue(any("duração tocada" in e for e in validate_moment(short, self.idx, 40, 60)))

    def test_doc_validation_accepts_contiguous_and_assembled(self):
        contiguous = make_moment(self.idx, "m002", 2, "u0040", "u0048", 0.5, "w40_0 w40_1", "r")
        doc = make_moments_doc("e", "k", {"name": "t"}, [self.moment(), contiguous])
        self.assertEqual(validate_moments_doc(doc, self.idx, min_dur=15.0), [])


class SegmentsFromParts(unittest.TestCase):
    def test_playback_order_cold_open_and_drop(self):
        idx, words = make()
        cr = R.load("podcasts/standard")["cut_rules"]
        segs = resolve.segments_from_parts(idx, words, parts(), cr)
        self.assertGreater(segs[0][0], segs[1][0])                 # gancho (u0030) toca ANTES do setup, embora venha depois na origem
        starts = [s[0] for s in segs]
        self.assertEqual(starts[1:], sorted(starts[1:]))
        covered = [w["w"].strip() for w in words if any(a <= w["s"] and w["e"] <= b for a, b in segs)]
        self.assertFalse(any(w.startswith("w5_") for w in covered))   # u0005 foi dropada
        self.assertTrue(any(w.startswith("w30_") for w in covered))
        for a, b in segs:                                           # nenhuma palavra cortada ao meio
            for w in words:
                self.assertFalse(a < w["s"] < b < w["e"] or w["s"] < a < w["e"] < b)


class Ingest(unittest.TestCase):
    def test_ingest_parts_overlay_title_validation(self):
        idx, _ = make()
        good = {"parts": parts(), "hook": "w30_0 w30_1", "overlay": ["he said it", "never again"], "title": "A honest title", "sense_check": "ok"}
        bad_overlay = {"parts": [{**p} for p in parts()], "hook": "w30_0", "overlay": ["ESSA LINHA É LONGA DEMAIS PARA A TELA"], "title": "日本語のタイトル"}
        bad_parts = {"parts": [{"role": "hook", "u_start": "u9999", "u_end": "u9999"}], "hook": "x"}
        out, st = llm.ingest(idx, [good, bad_parts, bad_overlay], t_min=0, min_dur=15, max_dur=60)
        self.assertEqual(st["montados"], 1)                         # bad_overlay se sobrepõe à história do 1º e cai
        self.assertEqual(st["invalidos"], 1)
        self.assertEqual(out[0]["overlay"], ["HE SAID IT", "NEVER AGAIN"])
        self.assertEqual(out[0]["parts"][0]["role"], "hook")
        out2, st2 = llm.ingest(idx, [bad_overlay], t_min=0, min_dur=15, max_dur=60)
        self.assertEqual(st2["overlay_invalido"], 1)
        self.assertNotIn("overlay", out2[0])
        self.assertEqual(out2[0].get("title", ""), "")               # título com japonês é descartado


class Features(unittest.TestCase):
    def test_marks_prefer_short_strong_complete_lines_and_penalize_open_endings(self):
        texts = {k: f"filler talk number {k} goes on and on and on." for k in range(40)}
        texts[10] = "He knocked me out in 10 seconds!"
        texts[20] = "And then we went to the"
        texts[21] = "That is why I never fought him again."
        idx, _ = make(40, texts)
        mk = features.marks(idx, 0, top_frac=0.1)
        self.assertIn("H", mk.get("u0010", ""))
        self.assertNotIn("P", mk.get("u0020", ""))                   # frase aberta nunca é payoff
        self.assertLess(features.hook_score(idx, 20), features.hook_score(idx, 10))
        self.assertGreater(features.payoff_score(idx, 21), features.payoff_score(idx, 20))


class ReviewGuards(unittest.TestCase):
    def setUp(self):
        self.idx, self.words = make()
        self.cr = R.load("podcasts/standard")["cut_rules"]

    def test_hook_unit_inside_tension_range_is_caught_as_duplicate(self):
        p = parts(hook="u0007")                                   # u0007 está dentro de u0003-u0010 e não foi dropada
        m = make_moment(self.idx, "m1", 1, "x", "x", 1, "w7_0", "r", parts=p)
        self.assertTrue(any("mais de uma parte" in e for e in validate_moment(m, self.idx, 5, 90)))
        p[2]["drop"] = ["u0005", "u0007"]                         # com drop na tension o cold open é válido
        ok = make_moment(self.idx, "m1", 1, "x", "x", 1, "w7_0", "r", parts=p)
        self.assertEqual(validate_moment(ok, self.idx, 5, 90), [])

    def test_body_parts_must_advance_in_source(self):
        p = parts()
        p[1], p[2] = p[2], p[1]                                   # tension (u3-u10) antes do setup (u1-u2)
        m = make_moment(self.idx, "m1", 1, "x", "x", 1, "w30_0", "r", parts=p)
        self.assertTrue(any("fora da ordem da origem" in e for e in validate_moment(m, self.idx, 5, 90)))

    def test_normalize_segments_merges_touching_and_clamps_word_overlap(self):
        self.assertEqual(resolve.normalize_segments([(10.0, 12.0), (12.0, 15.0), (30.0, 33.0)]), [(10.0, 15.0), (30.0, 33.0)])
        self.assertEqual(resolve.normalize_segments([(20.0, 22.07), (21.39, 25.0)]), [(20.0, 25.0)])          # após encurtar o fim da palavra sobreposta, ficam contínuos e viram um
        far = resolve.normalize_segments([(50.0, 60.0), (10.0, 20.0)])                      # cold open: ordem de reprodução preservada
        self.assertEqual(far, [(50.0, 60.0), (10.0, 20.0)])

    def test_find_phrase_played_uses_playback_order_and_skips_dropped_gaps(self):
        ws = [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 1} for i, w in enumerate("a b mike tyson c d e mike tyson f".split())]
        play = [(3.5, 4.9), (0.0, 2.4)]                             # toca a 2ª ocorrência (origem 3,5 s) ANTES da 1ª (origem 1,0 s)
        self.assertEqual(resolve.find_phrase_played(ws, "mike tyson", play), 3.5)
        self.assertEqual(resolve.find_phrase_played(ws, "mike tyson", play, occurrence=2), 1.0)
        self.assertIsNone(resolve.find_phrase_played(ws, "mike tyson", [(2.6, 3.4)]))   # frase só existe fora do que toca

    def test_ingest_rejects_string_overlay_sponsor_and_malformed_json(self):
        texts = {k: "regular words here that are fine." for k in range(60)}
        texts[12] = "this is presented by Acme today."
        idx, _ = make(60, texts)
        base = {"parts": parts(), "hook": "w30_0 w30_1"}
        idx2, _ = make()
        out, st = llm.ingest(idx2, [{**base, "overlay": "HE SAID IT"}, {**base, "overlay": ["BAD{\\tag}"]}, "nao e objeto", {"hook": 5}], t_min=0, min_dur=15, max_dur=60)
        self.assertEqual(st["invalidos"], 2)                        # "nao e objeto" e hook não-string
        self.assertNotIn("overlay", out[0])
        self.assertEqual(st["overlay_invalido"], 1)
        sp = {"parts": [{"role": "hook", "u_start": "u0040", "u_end": "u0040"}, {"role": "setup", "u_start": "u0010", "u_end": "u0014"},
                        {"role": "tension", "u_start": "u0015", "u_end": "u0020"}, {"role": "payoff", "u_start": "u0021", "u_end": "u0021"}], "hook": "regular words"}
        out2, st2 = llm.ingest(idx, [sp], t_min=0, min_dur=5, max_dur=90)
        self.assertEqual((len(out2), st2.get("patrocinio")), (0, 1))
        with self.assertRaises(ValueError):
            llm.parse_raw('{"outra": []}')


class LeadTrim(unittest.TestCase):
    def test_leading_interjection_is_cut_but_real_sentences_are_kept(self):
        cr = R.load("podcasts/standard")["cut_rules"]
        mk = lambda toks: [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 1} for i, w in enumerate(toks)]
        ws = mk("Let's go. What did you think about it?".split())
        self.assertEqual(resolve.trim_lead(ws, 0, len(ws) - 1, [__import__("re").compile(x) for x in cr["lead_trim_regex"]], 3), 2)
        ws2 = mk("Yeah I think so. And then".split())                    # 'Yeah I think so.' tem 4 palavras: fica
        self.assertEqual(resolve.trim_lead(ws2, 0, len(ws2) - 1, [__import__("re").compile(x) for x in cr["lead_trim_regex"]], 3), 0)
        ws3 = mk("Go. Now".split())                                      # 'Go.' não está na lista
        self.assertEqual(resolve.trim_lead(ws3, 0, 1, [__import__("re").compile(x) for x in cr["lead_trim_regex"]], 3), 0)


class SliverGuard(unittest.TestCase):
    def test_snap_edges_trims_leftover_of_other_shot_only_when_no_word_starts_there(self):
        from factories.edit import camera
        words = [{"w": "a", "s": 1.30, "e": 1.6}, {"w": "b", "s": 5.0, "e": 5.4}, {"w": "c", "s": 9.2, "e": 9.6}]
        # 1ª tomada 0,0-1,2 (sobra de anúncio, sem palavra começando) e última 9,0-9,9 com palavra terminando dentro dela
        self.assertEqual(camera.snap_edges([0.0, 1.1, 9.0, 9.9], words), [1.1, 9.0, 9.9])
        # palavra que COMEÇA dentro da 1ª tomada: não apara
        w2 = [{"w": "x", "s": 0.3, "e": 0.8}] + words
        self.assertEqual(camera.snap_edges([0.0, 1.1, 9.0, 9.9], w2)[0], 0.0)
        # tomada longa não é sobra
        self.assertEqual(camera.snap_edges([0.0, 3.0, 9.9], words), [0.0, 3.0, 9.9])

    def test_ad_reads_are_sponsor(self):
        from factories.moments.heuristic import RE_SPONSOR
        for t in ("your team right now using our code on Fathead.", "and using the code doublecoverage25 to get 25 % off.", "Please support us, support Fathead."):
            self.assertTrue(RE_SPONSOR.search(t), t)
        self.assertFalse(RE_SPONSOR.search("He hit me and I woke up."))


class PeoplePops(unittest.TestCase):
    def setUp(self):
        from factories.edit import people
        from factories.edit.timeline import Timeline
        self.people, self.Timeline = people, Timeline
        toks = "so one day mike tyson called logan and then mike tyson called jake paul about floyd mayweather".split()
        self.words = [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 1} for i, w in enumerate(toks)]
        self.reg = {"mike-tyson": {"nomes": ["mike tyson", "tyson"], "pasta": "p/tyson"},
                    "logan-paul": {"nomes": ["logan paul", "logan"], "pasta": "p/logan"},
                    "jake-paul": {"nomes": ["jake paul", "jake"], "pasta": None},
                    "floyd": {"nomes": ["floyd mayweather"], "pasta": "p/semfoto"}}
        mk = lambda path, **kw: {"tipo": "imagens", "path": path, "licenca": "livre", "ia_gerado": False, **kw}
        self.itens = {"a": mk("p/tyson/recortes/solo.png"), "b": mk("p/logan/recortes/logan.png"),
                      "c": mk("p/tyson/recortes/ia_nao_revisada.png", ia_gerado=None)}
        self.cfg = {"lead_s": 0.3, "duration_s": 2.2, "side": "right", "height": 700, "y": 860}

    def test_first_mention_only_and_playback_order(self):
        tl = self.Timeline([(0.0, 9.0)], 1.0)
        fm = self.people.first_mentions(self.words, tl.segments, self.reg)
        self.assertEqual([(p, n) for _, p, n in fm], [("mike-tyson", "mike tyson"), ("logan-paul", "logan"), ("jake-paul", "jake paul"), ("floyd", "floyd mayweather")])
        self.assertEqual(fm[0][0], 1.5)                                   # só a 1ª vez que o Tyson é nomeado

    def test_cold_open_order_uses_playback_not_source_order(self):
        tl = self.Timeline([(3.0, 6.0), (0.0, 2.9)], 1.0)                  # a parte da origem posterior toca primeiro
        fm = self.people.first_mentions(self.words, tl.segments, self.reg)
        self.assertEqual(fm[0][1], "logan-paul")                          # 'logan' está em 3,0 s da origem, toca antes de 'mike tyson'

    def test_pops_blocked_assets_missing_photo_and_overlap(self):
        tl = self.Timeline([(0.0, 9.0)], 1.0)
        pops, warns = self.people.plan_pops(self.words, tl, self.reg, self.itens, self.cfg)
        self.assertEqual([p["person"] for p in pops], ["mike-tyson", "logan-paul"])
        self.assertTrue(pops[1]["at"] >= pops[0]["at"] + 2.2)             # sem sobreposição (adiado)
        self.assertTrue(any("jake paul" in w and "sem foto" in w for w in warns))
        self.assertTrue(any("floyd mayweather" in w for w in warns))
        self.assertEqual(pops[0]["file"], "{assets}/p/tyson/recortes/solo.png")  # o asset com IA não revisada é ignorado
        skip, _ = self.people.plan_pops(self.words, tl, self.reg, self.itens, self.cfg, skip_files={"p/tyson/recortes/solo.png"})
        self.assertEqual([p["person"] for p in skip], ["logan-paul"])


class AdEdgesAndOverlayNames(unittest.TestCase):
    def test_trim_ad_edges(self):
        from factories.edit import camera
        words = [{"w": " What", "s": 0.02, "e": 0.38}, {"w": " was", "s": 0.38, "e": 0.74}, {"w": " it", "s": 0.74, "e": 0.9}, {"w": " like", "s": 0.9, "e": 1.08}]
        a, b, w = camera.trim_ad_edges([0.0, 0.46, 5.0], ["ad", None], words)
        self.assertAlmostEqual(a, 0.66, places=2)                         # 1ª palavra que começa depois do corte, com padding
        self.assertTrue(w and "What" in w[0])
        a, b, w = camera.trim_ad_edges([0.0, 4.0, 5.0], [None, "ad"], [{"w": " x", "s": 3.0, "e": 3.8}])
        self.assertAlmostEqual(b, 3.88, places=2)
        with self.assertRaises(SystemExit):
            camera.trim_ad_edges([0.0, 1.0, 2.0, 3.0], [None, "ad", None], [])

    def test_name_in_overlay_counts_as_first_appearance_and_possessive_matches(self):
        from factories.edit import people
        from factories.edit.timeline import Timeline
        reg = {"george-foreman": {"nomes": ["george foreman", "foreman"], "pasta": "p/f"}}
        itens = {"a": {"tipo": "imagens", "path": "p/f/recortes/f.png", "licenca": "livre", "ia_gerado": False, "contem_logo": False}}
        words = [{"w": " George", "s": 5.0, "e": 5.3, "p": 1}, {"w": " Foreman", "s": 5.3, "e": 5.8, "p": 1}]
        tl = Timeline([(4.0, 8.0)], 1.0)
        cfg = {"lead_s": 0.3, "duration_s": 2.2, "side": "right", "height": 700, "y": 860}
        pops, _ = people.plan_pops(words, tl, reg, itens, cfg, overlay=["FOREMAN'S EASY FIGHT?"])
        self.assertEqual((len(pops), pops[0]["at"]), (1, 0.4))             # na tela em 0,4 s, não na fala (1,0 s)
        pops2, _ = people.plan_pops(words, tl, reg, itens, cfg)
        self.assertEqual(pops2[0]["at"], 0.7)                              # sem overlay, vale a fala (1,0 s - 0,3)


class CaptionWindow(unittest.TestCase):
    def test_words_starting_after_the_cut_get_no_caption(self):
        from factories.edit import captions
        from factories.edit.timeline import Timeline
        cap = R.load("podcasts/standard")["captions"]
        ws = [{"w": " number", "s": 1.0, "e": 1.3, "p": 1}, {"w": " 50.", "s": 1.3, "e": 1.8, "p": 1},
              {"w": " It", "s": 1.88, "e": 1.9, "p": 1}, {"w": " was", "s": 1.9, "e": 1.96, "p": 1}]   # 'It was' começa depois do fim do trecho (1,85)
        ev = captions.events(ws, Timeline([(0.9, 1.85)], 1.0), cap)
        text = " ".join(e[2] for e in ev).upper()
        self.assertIn("50", text)
        self.assertNotIn("IT", text.replace("ITS", ""))


class LeadWords(unittest.TestCase):
    def test_leading_crutch_words_are_skipped_but_never_empty_the_segment(self):
        ws = [{"w": " " + w, "s": i * 0.4, "e": i * 0.4 + 0.3, "p": 1} for i, w in enumerate("So but by the time".split())]
        self.assertEqual(resolve.trim_lead_words(ws, 0, 4, {"so", "well"}), 1)
        ws2 = [{"w": " So", "s": 0, "e": 0.3, "p": 1}]
        self.assertEqual(resolve.trim_lead_words(ws2, 0, 0, {"so"}), 0)


class LeadWords(unittest.TestCase):
    def test_leading_crutch_words_are_skipped_but_never_empty_the_segment(self):
        ws = [{"w": " " + w, "s": i * 0.4, "e": i * 0.4 + 0.3, "p": 1} for i, w in enumerate("So but by the time".split())]
        self.assertEqual(resolve.trim_lead_words(ws, 0, 4, {"so", "well"}), 1)
        ws2 = [{"w": " So", "s": 0, "e": 0.3, "p": 1}]
        self.assertEqual(resolve.trim_lead_words(ws2, 0, 0, {"so"}), 0)


class Preflight(unittest.TestCase):
    def setUp(self):
        from factories.edit import preflight
        from factories.edit.timeline import Timeline
        self.pf, self.Timeline = preflight, Timeline
        self.reg = {"george-foreman": {"nomes": ["george foreman", "foreman"], "pasta": None},
                    "muhammad-ali": {"nomes": ["muhammad ali", "ali"], "pasta": None}}

    def script(self, sentences):
        words, t = [], 0.0
        for s in sentences:
            for w in s.split():
                words.append({"w": " " + w, "s": t, "e": t + 0.4, "p": 1}); t += 0.5
            t += 0.3
        tl = self.Timeline([(0.0, t)], 1.0)
        return self.pf.build_script({"cameras": [[0.0, t, 960.0]]}, words, tl), tl

    def test_ali_foreman_case_is_a_blocking_error(self):
        sc, _ = self.script(["I was always an Ali fan.", "So but by the time I had fought him he had changed."])
        fs = self.pf.findings(sc, ["GEORGE FOREMAN CHOSE", "HIM: NO. 50 OF 51"], self.reg)
        self.assertTrue(any(f["codigo"] == "referente_ambiguo" and f["nivel"] == "ERRO" for f in fs))

    def test_pronoun_with_explicit_name_in_same_sentence_is_not_ambiguous(self):
        sc, _ = self.script(["I was always an Ali fan.", "I haven't spoken to Foreman, but he actually called me."])
        fs = self.pf.findings(sc, [], self.reg)
        self.assertFalse(any(f["codigo"] == "referente_ambiguo" for f in fs))

    def test_pronoun_without_anyone_named_and_clean_case(self):
        sc, _ = self.script(["He picked me to fight.", "I thought I won."])
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" for f in self.pf.findings(sc, [], self.reg)))
        fs = self.pf.findings(sc, ["GEORGE FOREMAN CHOSE HIM"], self.reg)            # nomeado na tela: resolve
        self.assertFalse([f for f in fs if f["nivel"] == "ERRO"])

    def test_plural_pronouns_profanity_sponsor_and_opener(self):
        sc, _ = self.script(["I swear on it.", "And they was like, damn this shit is crazy.", "Use code doublecoverage25 today."])
        fs = self.pf.findings(sc, [], self.reg)
        codes = {f["codigo"] for f in fs}
        self.assertNotIn("pronome_sem_referente", codes)                              # 'they' é plural: não conta
        self.assertTrue({"palavrao", "patrocinio", "comeca_no_meio"} <= codes)
        self.assertIn("ERRO", {f["nivel"] for f in fs if f["codigo"] == "patrocinio"})

    def test_dead_air_markdown_mostra_gap_palavra_e_corte_aplicado_com_origem(self):
        md = self.pf.dead_air_markdown({
            "enabled": True, "min_gap_s": 0.45, "keep_s": 0.25,
            "gap_palavra": [{"de": 1.0, "ate": 2.0, "dur_s": 1.0}],
            "corte_aplicado": [{"de": 1.125, "ate": 1.875, "removido_s": 0.75,
                                "gap_de": 1.0, "gap_ate": 2.0, "gap_dur_s": 1.0,
                                "origem_inicio": "margem_palavra", "origem_fim": "margem_palavra"}],
        })
        self.assertIn("gap_palavra (word timestamps", md)
        self.assertIn("corte_aplicado", md)
        self.assertIn("margem_palavra", md)
        # dois valores nomeados: gap por palavra (diagnostico) vs corte aplicado
        self.assertIn("origem 1.00-2.00s", md)   # gap_palavra
        self.assertIn("origem 1.12-1.88s", md)   # corte aplicado
        self.assertIn("removido ~0.75s", md)
        self.assertIn("origem=margem_palavra", md)

    def test_sem_janela_camera_avisa_quando_camera_plan_nao_foi_aplicado(self):
        fs = self.pf.camera_findings([(10.0, 14.0)], [[10.0, 12.0, 0.5]], True)
        self.assertTrue(any(f["codigo"] == "sem_janela_camera" for f in fs))
        self.assertEqual(self.pf.camera_findings([(10.0, 14.0)], [[10.0, 14.0, 0.5]], True), [])
        self.assertEqual(self.pf.camera_findings([(10.0, 14.0)], [], False), [])

    def test_corte_estendido_sem_phases_e_erro(self):
        sc, _ = self.script(["So he said yes."])
        segs = [(i * 6.0, i * 6.0 + 3.0) for i in range(4)]
        fs = self.pf.narrative_findings({}, sc, segs, [], 45.0)
        self.assertTrue(any(f["codigo"] == "fases_obrigatorias" and f["nivel"] == "ERRO" for f in fs))
        curto = self.pf.narrative_findings({}, sc, [(0.0, 8.0)], [], 8.0)
        self.assertTrue(any(f["codigo"] == "sem_fases" and f["nivel"] == "AVISO" for f in curto))


class SplitPhotos(unittest.TestCase):
    def test_photo_follows_who_is_being_named_and_respects_hold_limits(self):
        from factories.edit import people
        from factories.edit.timeline import Timeline
        toks = ("one two three four five six mike tyson seven eight nine ten eleven twelve logan thirteen fourteen fifteen sixteen seventeen "
                "mike tyson again eighteen nineteen twenty").split()
        words = [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4, "p": 1} for i, w in enumerate(toks)]
        tl = Timeline([(0.0, len(toks) * 0.5)], 1.0)
        reg = {"mike-tyson": {"nomes": ["mike tyson"], "pasta": "p/t"}, "logan-paul": {"nomes": ["logan"], "pasta": "p/l"}}
        mk = lambda path: {"tipo": "imagens", "path": path, "licenca": "livre", "ia_gerado": False}
        itens = {k: mk(k) for k in ("p/t/a.jpg", "p/t/b.jpg", "p/l/c.jpg")}
        vis = {"acao": "x", "tags": ["portrait"], "cena": "retrato", "enquadramento": "rosto", "pessoas": 1, "foco": {"x": .5, "y": .3},
               "textos": [], "energia": "baixa", "tom": [], "cor": "colorida", "sensivel": "", "lido_por": "t"}
        orig = people.AMeta.load
        people.AMeta.load = lambda p: {"visual": vis}
        try:
            ph, w = people.plan_photos(words, tl, reg, itens, {"min_hold_s": 2.5, "max_hold_s": 8.0}, overlay=[])
        finally:
            people.AMeta.load = orig
        who = [p["person"] for p in ph]
        self.assertEqual(who[0], "mike-tyson")                         # a 1ª foto ocupa o começo
        self.assertIn("logan-paul", who)
        self.assertEqual(who.count("mike-tyson") >= 2, True)           # Tyson volta quando é nomeado de novo
        self.assertTrue(all(b["start"] >= a["end"] - 1e-6 for a, b in zip(ph, ph[1:])))
        self.assertTrue(all(p["end"] - p["start"] <= 8.0 + 1e-6 for p in ph))


class Seams(unittest.TestCase):
    def make_audio(self, spec):
        """spec: [(duração_s, amplitude 0..1)] -> Audio a partir de um wav sintético (ruído em 'fala', silêncio no vale)."""
        import tempfile, wave
        import numpy as np
        from factories.edit import seams
        rng = np.random.default_rng(1)
        chunks = [(rng.standard_normal(int(d * 16000)) * amp * 8000).astype(np.int16) for d, amp in spec]
        x = np.concatenate(chunks)
        f = Path(tempfile.mkdtemp()) / "t.wav"
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(x.tobytes())
        return seams.Audio(f)

    def test_snap_moves_boundary_into_the_silence_and_reports_missing_valley(self):
        from factories.edit import seams
        au = self.make_audio([(1.0, 1.0), (0.12, 0.0005), (1.0, 1.0)])         # fala | vale 1,00-1,12 s | fala
        words = [{"w": " a", "s": 0.0, "e": 0.95, "p": 1}, {"w": " b", "s": 1.13, "e": 2.1, "p": 1}]
        t, found, db = seams.snap(au, words, 0.97, "end")                        # borda proposta ainda dentro da fala
        self.assertTrue(found)
        self.assertTrue(1.0 <= t <= 1.12, t)
        self.assertLess(db, au.threshold())
        au2 = self.make_audio([(2.0, 1.0), (1.0, 0.0005)])                        # fala contínua em 0-2 s (silêncio só depois: define o piso)
        # Rodada 5: borda DENTRO de palavra longa EXPANDE até o fim inteiro dela e o
        # silêncio seguinte (nunca corta fonema) — antes devolvia t=1,0 sem vale.
        t2, found2, _ = seams.snap(au2, [{"w": " x", "s": 0.0, "e": 2.0, "p": 1}], 1.0, "end")
        self.assertTrue(found2)
        self.assertGreaterEqual(t2, 1.98)

    def test_trim_dead_air_fallback_margem_quando_sem_vale(self):
        from factories.edit import seams
        # gap por palavra (1.0s) mas audio alto continuo: snap nao acha vale => fallback por margem de palavra.
        words = [{"w": " a", "s": 0.0, "e": 1.0, "p": 1}, {"w": " b", "s": 2.0, "e": 3.0, "p": 1}]
        segs = [(0.0, 3.2)]  # cauda 0.2s (< min_gap_s): apenas o gap interno conta
        au = self.make_audio([(4.0, 1.0), (1.0, 0.0005)])  # fala continua 0-4s; silencio 4-5s define o piso
        out, rep = seams.trim_dead_air(words, segs, au=au, keep_s=0.25, min_gap_s=0.45)
        self.assertEqual(len(rep), 1)
        r = rep[0]
        # gap por palavra detectado (diagnostico)
        self.assertAlmostEqual(r["gap_de"], 1.0, places=2)
        self.assertAlmostEqual(r["gap_ate"], 2.0, places=2)
        self.assertAlmostEqual(r["gap_dur_s"], 1.0, places=2)
        # corte aplicado: fallback por margem de palavra (sem vale) - nao pula o gap
        self.assertEqual(r["origem_inicio"], "margem_palavra")
        self.assertEqual(r["origem_fim"], "margem_palavra")
        self.assertAlmostEqual(r["de"], 1.125, places=2)
        self.assertAlmostEqual(r["ate"], 1.875, places=2)
        # de fato removeu o tempo morto (nao engoliu fala; manteve margem)
        self.assertGreater(r["removido_s"], 0.5)
        self.assertEqual(len(out), 2)
        self.assertAlmostEqual(out[0][1], 1.125, places=2)
        self.assertAlmostEqual(out[1][0], 1.875, places=2)

    def test_trim_dead_air_snap_quando_ha_vale(self):
        from factories.edit import seams
        # gap por palavra (1.0s) e silencio real no audio: snap encontra vale => origem snap.
        words = [{"w": " a", "s": 0.0, "e": 1.0, "p": 1}, {"w": " b", "s": 2.0, "e": 3.0, "p": 1}]
        segs = [(0.0, 3.2)]  # cauda 0.2s (< min_gap_s): apenas o gap interno conta
        au = self.make_audio([(1.0, 1.0), (1.0, 0.0005), (2.0, 1.0)])  # fala | vale 1.0-2.0s | fala
        out, rep = seams.trim_dead_air(words, segs, au=au, keep_s=0.25, min_gap_s=0.45)
        self.assertEqual(len(rep), 1)
        r = rep[0]
        self.assertEqual(r["origem_inicio"], "snap")
        self.assertEqual(r["origem_fim"], "snap")
        self.assertAlmostEqual(r["gap_de"], 1.0, places=2)
        self.assertAlmostEqual(r["gap_ate"], 2.0, places=2)
        # corte ficou dentro do vale (nao invadiu palavra)
        self.assertGreaterEqual(r["de"], 1.0)
        self.assertLessEqual(r["ate"], 2.0)
        self.assertEqual(len(out), 2)

    def test_trim_dead_air_sem_audio_usa_margem_palavra(self):
        from factories.edit import seams
        words = [{"w": " a", "s": 0.0, "e": 1.0, "p": 1}, {"w": " b", "s": 2.0, "e": 3.0, "p": 1}]
        out, rep = seams.trim_dead_air(words, [(0.0, 3.2)], au=None, keep_s=0.25, min_gap_s=0.45)
        self.assertEqual(len(rep), 1)
        self.assertEqual(rep[0]["origem_inicio"], "margem_palavra")
        self.assertEqual(rep[0]["origem_fim"], "margem_palavra")
        self.assertAlmostEqual(rep[0]["de"], 1.125, places=2)
        self.assertAlmostEqual(rep[0]["ate"], 1.875, places=2)

    def test_seam_levels_and_findings(self):
        from factories.edit import preflight, seams
        au = self.make_audio([(1.0, 1.0), (0.2, 0.0005), (1.0, 1.0)])
        quiet = seams.seam_levels(au, [(0.0, 1.1), (1.15, 2.1)])                  # emenda dentro do vale dos dois lados
        loud = seams.seam_levels(au, [(0.0, 0.9), (1.5, 2.1)])                    # emenda em fala
        self.assertEqual(preflight.seam_findings(quiet, au.threshold()), [])
        self.assertTrue(preflight.seam_findings(loud, au.threshold()))


class SentenceChanges(unittest.TestCase):
    def test_lost_negation_and_condition_are_errors_but_plain_trim_is_not(self):
        from factories.edit import preflight
        idx, words = make(3, {0: "Well I did not win but it was close.", 1: "If I ate right I would win.", 2: "Nothing else matters here."})
        by = {}
        for k, w in enumerate(words):
            by.setdefault(k // 8, []).append(w)
        u0 = idx.units[0]; u1 = idx.units[1]
        # toca só 'but it was close.' da frase 0 (perde 'not' e 'but'? não: toca 'but') e 'I ate right I would win.' da 1 (perde 'if')
        a0 = words[u0.w0 + 5]["s"]; a1 = words[u1.w0 + 1]["s"]
        segs = [(a0 - 0.01, words[u0.w1]["e"] + 0.05), (a1 - 0.01, words[u1.w1]["e"] + 0.05)]
        fs, rows = preflight.sentence_changes(words, idx, segs)
        lost = {t for r in rows for t in r["perdeu_protegida"]}
        self.assertIn("not", lost)
        self.assertTrue(any(f["codigo"] == "ressalva_cortada" for f in fs))
        self.assertIn("if", lost)


class FaceDetect(unittest.TestCase):
    def test_skin_mask_flags_warm_skin_and_ignores_blue(self):
        import numpy as np
        from factories.edit import camera
        img = np.array([[[200, 150, 120]], [[30, 60, 200]]], dtype=np.float32)
        m = camera.skin_mask(img)
        self.assertTrue(bool(m[0, 0]))             # tom de pele
        self.assertFalse(bool(m[1, 0]))            # azul do jogo

    def test_largest_blob_picks_the_biggest_component(self):
        import numpy as np
        from factories.edit import camera
        mask = np.zeros((10, 10), dtype=bool)
        mask[1:3, 1:3] = True                       # 2x2 = 4
        mask[5:8, 6:9] = True                       # 3x3 = 9
        pts, area = camera._largest_blob(mask)
        self.assertEqual(area, 9)
        self.assertTrue(all(5 <= y < 8 and 6 <= x < 9 for y, x in pts))

    def test_plan_uses_face_roi_plus_offset_when_configured(self):
        import tempfile
        from pathlib import Path as P
        from factories.edit import camera
        cam_dir = P(tempfile.mkdtemp())
        (cam_dir / "cameras.json").write_text('{"emiru": {"cx": 1155, "ref": "emiru.jpg"}}', encoding="utf-8")
        orig_sc, orig_fc = camera.scene_cuts, camera.face_cx
        camera.scene_cuts = lambda src, a, b: []                     # uma tomada só
        camera.face_cx = lambda src, t, roi, sw: 500.0               # rosto "detectado"
        try:
            cams, warns, segs = camera.plan(P("x.mp4"), [(0.0, 4.0)], cam_dir, 960.0,
                                            roi=(0.78, 0.0, 1.0, 0.62), source_w=1280, face_offset_x=31)
        finally:
            camera.scene_cuts, camera.face_cx = orig_sc, orig_fc
        self.assertEqual(cams, [[0.0, 4.0, 531]])                    # 500 + offset 31, sem tocar nas refs
        self.assertEqual(warns, [])

    def test_plan_falls_back_to_default_when_no_face_in_roi(self):
        import tempfile
        from pathlib import Path as P
        from factories.edit import camera
        cam_dir = P(tempfile.mkdtemp())
        (cam_dir / "cameras.json").write_text('{"emiru": {"cx": 1155, "ref": "emiru.jpg"}}', encoding="utf-8")
        orig_sc, orig_fc = camera.scene_cuts, camera.face_cx
        camera.scene_cuts = lambda src, a, b: []
        camera.face_cx = lambda src, t, roi, sw: None                # sem rosto
        try:
            cams, warns, _ = camera.plan(P("x.mp4"), [(0.0, 4.0)], cam_dir, 960.0,
                                         roi=(0.78, 0.0, 1.0, 0.62), source_w=1280)
        finally:
            camera.scene_cuts, camera.face_cx = orig_sc, orig_fc
        self.assertEqual(cams, [[0.0, 4.0, 960.0]])
        self.assertTrue(any("sem rosto" in w for w in warns))


if __name__ == "__main__":
    unittest.main()
