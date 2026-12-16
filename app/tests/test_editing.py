import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import captions, graph, recipe as R, resolve  # noqa: E402
from factories.edit.render import output_root, short_name  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402
from core.contracts import UnitIndex  # noqa: E402
from factories.stages.units import build_units  # noqa: E402


def words(spec):
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e in spec]


class TimelineTests(unittest.TestCase):
    def test_offsets_and_mapping(self):
        tl = Timeline([(10, 14), (20, 26)], 2.0)
        self.assertEqual(tl.offsets, [0.0, 4.0])
        self.assertEqual(tl.pre_dur, 10.0)
        self.assertEqual(tl.final_dur, 5.0)
        self.assertEqual(tl.to_pre(22), 6.0)
        self.assertEqual(tl.to_final(22), 3.0)
        self.assertIsNone(tl.to_pre(17))          # trecho cortado


class RecipeTests(unittest.TestCase):
    def test_standard_loads_and_override_merges(self):
        r = R.load("podcasts/standard")
        self.assertEqual((r["speed"], r["zoom"]["amount"], r["zoom"]["duration"]), (1.15, 0.30, 2.5))
        r2 = R.load("podcasts/standard", {"zoom": {"amount": 0.2}})
        self.assertEqual((r2["zoom"]["amount"], r2["zoom"]["duration"]), (0.2, 2.5))   # merge profundo
        self.assertEqual(short_name("podcasts/standard"), "interludio-simples")      # nome antigo -> canônico (interludio/simples)


class CaptionTests(unittest.TestCase):
    def setUp(self):
        self.r = R.load("podcasts/standard")

    def test_events_never_overlap_and_groups_fit_width(self):
        ws = words([(w, i * 0.12, i * 0.12 + 0.05) for i, w in enumerate("a bb ccc dddd UNIVERSITY boys of the hood.".split())])
        tl = Timeline([(0, 1.5)], 1.15)
        ev = captions.events(ws, tl, self.r["captions"])
        self.assertTrue(all(b[0] >= a[1] - 1e-9 for a, b in zip(ev, ev[1:])))
        import re
        plain = [re.sub(r"\{[^}]*\}", "", e[2]) for e in ev]
        self.assertTrue(all(len(p) <= self.r["captions"]["max_chars"] for p in plain))

    def _cap_kinetic(self, **kw):
        cap = {"enabled": True, "case": "asis", "font": "Arial", "max_chars": 30, "words_per_group": 3,
               "hold_after_s": 0.35, "min_event_s": 0.08, "highlight": False,
               "kinetic": {"enabled": True, "emphasis_font": "Georgia", "emphasis_color": "E5322D",
                           "emphasis_rule": "longest", "pop_ms": 120}}
        cap.update(kw)
        return cap

    def test_kinetic_revela_palavra_a_palavra_e_mantem_montada(self):
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great.", 0.6, 0.85)])
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), self._cap_kinetic())
        import re
        plain = [re.sub(r"\{[^}]*\}", "", e[2]).strip() for e in ev]
        self.assertEqual(plain, ["make", "make something", "make something great"])
        self.assertTrue(all(b[0] >= a[1] - 1e-9 for a, b in zip(ev, ev[1:])))  # sem sobreposição

    def test_kinetic_enfase_longest_vermelha_italica_e_permanente(self):
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great.", 0.6, 0.85)])
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), self._cap_kinetic())
        emph = re.compile(r"\{\\fnGeorgia\\i1\\c&H2D32E5&[^}]*\}something")
        self.assertIsNone(emph.search(ev[0][2]))         # ainda não revelada
        self.assertIsNotNone(emph.search(ev[1][2]))      # entra já enfatizada
        self.assertIsNotNone(emph.search(ev[2][2]))      # permanece enfatizada na frase montada
        self.assertIn(r"\t(0,120,\fscx60\fscy60)", ev[2][2])  # pop na palavra nova (great)

    def test_kinetic_sem_palavra_longa_sem_enfase(self):
        ws = words([("a", 0.0, 0.2), ("to", 0.25, 0.4), ("be.", 0.45, 0.65)])
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), self._cap_kinetic())
        self.assertTrue(all(r"\fn" not in e[2] for e in ev))

    def test_kinetic_regra_last(self):
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great.", 0.6, 0.85)])
        cap = self._cap_kinetic()
        cap["kinetic"] = {**cap["kinetic"], "emphasis_rule": "last"}
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap)
        self.assertIsNotNone(re.search(r"\{\\fnGeorgia\\i1\\c&H2D32E5&[^}]*\}great", ev[-1][2]))
        self.assertIsNone(re.search(r"\{\\fnGeorgia\\i1\\c&H2D32E5&[^}]*\}something", ev[-1][2]))

    def _anchor(self, fx, **kw):
        d = {"points": [(0.0, float(fx), 760.0)], "half_px": 190, "gap_px": 36,
             "side": "auto", "canvas_w": 1080, "margin_l": 40, "margin_r": 64}
        d.update(kw)
        return d

    def test_face_anchor_rosto_esquerdo_legenda_a_direita(self):
        ws = words([("hi", 0.0, 0.2), ("there", 0.25, 0.45)])
        cap = self._cap_kinetic()
        cap["kinetic"] = {"enabled": False}
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(300))
        self.assertTrue(ev)
        self.assertTrue(all(e[2].startswith(r"{\pos(526,760)\an4}") for e in ev))

    def test_face_anchor_rosto_direito_legenda_a_esquerda(self):
        ws = words([("hi", 0.0, 0.2), ("there", 0.25, 0.45)])
        cap = self._cap_kinetic()
        cap["kinetic"] = {"enabled": False}
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(800))
        self.assertTrue(all(e[2].startswith(r"{\pos(574,760)\an6}") for e in ev))

    def test_face_anchor_sem_espaco_cai_no_padrao(self):
        # vertical: largura = maior palavra ("understandably", 14) — não cabe em nenhum lado a partir do centro
        ws = words([("understandably", 0.0, 0.3), ("happened.", 0.35, 0.6)])
        cap = self._cap_kinetic()
        cap["kinetic"] = {"enabled": False}
        cap["max_chars"] = 40
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(540))
        self.assertTrue(all(r"\pos(" not in e[2] for e in ev))

    def test_face_anchor_vertical_empilha_palavras(self):
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great", 0.6, 0.85), ("today", 0.9, 1.1)])
        cap = self._cap_kinetic()
        cap["words_per_group"] = 4
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(300))
        linhas = re.sub(r"\{[^}]*\}", "", ev[-1][2]).split(r"\N")
        self.assertEqual([l.strip() for l in linhas], ["make", "something", "great", "today"])

    def test_faceplace_converte_desvio_shift_e_ttopo(self):
        from factories.edit import faceplace
        doc = {"chaves": [[0.0, 900.0], [1.0, 1000.0], [2.0, 1100.0]], "janela_px": 500.0, "fonte_w": 1920}
        recipe = {"canvas": {"w": 1080, "h": 1920},
                  "framing": {"mask": {"width": 1000, "aspect": "4:5", "offset_y": 207, "face_shift_px": 180}},
                  "captions": {"face_anchor": {"enabled": True}}}
        pts = faceplace.face_centers(doc, recipe)
        # escala 1000/500=2 · mediana 1000 · desvio clamp ±120 · centro 540-180=360 · topo (1920-1250)/2+207=542, fy=542+.16*1250=742
        self.assertEqual([round(x, 1) for _, x, _ in pts], [240.0, 360.0, 480.0])
        self.assertTrue(all(abs(y - 742.0) < 0.6 for _, _, y in pts))
        self.assertEqual(faceplace.mask_shift_px(recipe), 180.0)
        self.assertIsNone(faceplace.face_centers({}, recipe))
        self.assertIsNone(faceplace.face_centers({"chaves": [[0.0, 900.0]], "janela_px": 0}, recipe))

    def test_faceplace_gaze_tercos_pelo_olhar(self):
        import copy
        from factories.edit import faceplace
        doc = {"chaves": [[0.0, 1000.0, 0.3, 0.3], [1.0, 1000.0, 0.3, 0.3], [2.0, 1000.0, -0.3, -0.3], [3.0, 1000.0, -0.3, -0.3]],
               "janela_px": 500.0, "fonte_w": 1920}
        recipe = {"canvas": {"w": 1080, "h": 1920},
                  "framing": {"mask": {"width": 1000, "aspect": "4:5", "offset_y": 207}},
                  "captions": {"face_anchor": {"enabled": True, "face_side": "gaze", "face_lines": [0.25, 0.5, 0.75],
                                               "grid_cols": [0.25, 0.5, 0.75], "grid_rows": [0.16, 0.35, 0.54]}}}
        pts = faceplace.face_centers(doc, recipe)
        self.assertAlmostEqual(pts[0][1], 270.0, places=1)     # olhando p/ direita -> rosto na 1ª linha vertical
        self.assertAlmostEqual(pts[-1][1], 810.0, places=1)    # olhando p/ esquerda -> rosto na última
        self.assertAlmostEqual(pts[0][2], 742.0, places=1)     # nariz abaixo do centro -> 1ª linha horizontal
        self.assertAlmostEqual(pts[-1][2], 1217.0, places=1)   # nariz acima -> última linha
        adj = faceplace.adjust_crop_keys(doc, recipe)
        self.assertAlmostEqual(adj[0][1], 1135.0, places=1)    # crop anda p/ a direita: rosto cai à esquerda
        self.assertAlmostEqual(adj[-1][1], 865.0, places=1)
        # grade de 5 linhas é só dado: snap cai nas extremas da lista, clampadas à janela (rosto inteiro dentro)
        recipe5 = copy.deepcopy(recipe)
        recipe5["captions"]["face_anchor"]["face_lines"] = [0.15, 0.325, 0.5, 0.675, 0.85]
        pts5 = faceplace.face_centers(doc, recipe5)
        self.assertAlmostEqual(pts5[0][1], 230.0, places=1)   # janela 40..1040, meia-largura 190 -> [230, 850]
        self.assertAlmostEqual(pts5[-1][1], 850.0, places=1)

    def test_stack_vertical_sem_anchor(self):
        # layout desacoplado: vertical funciona sem âncora (posição padrão, sem \pos)
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great", 0.6, 0.85)])
        cap = self._cap_kinetic()
        cap["stack"] = "vertical"
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap)
        linhas = re.sub(r"\{[^}]*\}", "", ev[-1][2]).split(r"\N")
        self.assertEqual([l.strip() for l in linhas], ["make", "something", "great"])
        self.assertTrue(all(r"\pos(" not in e[2] for e in ev))

    def test_faceplace_nose_center_desloca_pela_direcao_do_olhar(self):
        import copy
        from factories.edit import faceplace
        doc = {"chaves": [[0.0, 1000.0, 0.3, 0.0]], "janela_px": 500.0, "fonte_w": 1920}
        base = {"canvas": {"w": 1080, "h": 1920},
                "framing": {"mask": {"width": 1000, "aspect": "4:5", "offset_y": 207}},
                "captions": {"face_anchor": {"enabled": True, "face_half_px": 190}}}
        self.assertAlmostEqual(faceplace.face_centers(doc, base)[0][1], 540.0, places=1)
        com_nose = copy.deepcopy(base)
        com_nose["captions"]["face_anchor"]["nose_center"] = True
        # nariz +0.3 (direita do centro) x largura final do rosto (2*190) = +114
        self.assertAlmostEqual(faceplace.face_centers(doc, com_nose)[0][1], 654.0, places=1)

    def test_arc_pos_por_palavra_em_circulo(self):
        # arco = um evento por palavra na sua posição (libass só honra o 1º \pos do evento);
        # palavra horizontal ancorada pela letra-guia no raio do arco (sem rotação)
        import math
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great", 0.6, 0.85)])
        cap = self._cap_kinetic()
        cap["stack"] = "arc"
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(300))
        self.assertEqual(len(ev), 3)
        pts = []
        for e in ev:
            m = re.search(r"\\pos\((\d+),(\d+)\)\\an4", e[2])   # lado direito: 1ª letra na âncora, palavra estende p/ fora
            self.assertIsNotNone(m)
            self.assertNotIn(r"\frz", e[2])                      # sem rotação da palavra (só posição)
            pts.append((int(m.group(1)), int(m.group(2))))
        dists = [round(math.hypot(x - 300, y - 760)) for x, y in pts]
        self.assertTrue(all(abs(d - 226) <= 2 for d in dists))        # raio = half 190 + gap 36 (até a borda)
        self.assertTrue(pts[0][1] < pts[1][1] < pts[2][1])            # ordem de leitura de cima p/ baixo
        self.assertTrue(all(e[1] > ev[0][0] + 0.5 for e in ev[1:]))  # acumulam até o fim do grupo

    def test_stack_cycle_alterna_layout_por_frase(self):
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great.", 0.6, 0.85),
                    ("today", 0.9, 1.1), ("we", 1.15, 1.3), ("celebrate", 1.35, 1.6)])
        cap = self._cap_kinetic()
        cap["stack_cycle"] = ["vertical", "arc"]
        ev = captions.events(ws, Timeline([(0, 3.0)], 1.0), cap, face_anchor=self._anchor(300))
        g1 = [e for e in ev if e[0] < 0.9]   # grupo 1: vertical (tag de grupo \an4, joiner \N)
        g2 = [e for e in ev if e[0] >= 0.9]  # grupo 2: arco (pos por palavra; lado direito = \an4)
        self.assertTrue(g1 and all(r"\an4" in e[2] and r"\N" in e[2] for e in g1[1:]))
        self.assertTrue(g2 and all(r"\pos(" in e[2] for e in g2))

    def test_faceplace_anchor_midpoint_olhos_nariz(self):
        import copy
        from factories.edit import faceplace
        doc = {"chaves": [[0.0, 1000.0, 0.3, 0.0, 0.15, 0.05, 600.0]], "janela_px": 500.0, "fonte_w": 1920, "fonte_h": 1080}
        recipe = {"canvas": {"w": 1080, "h": 1920},
                  "framing": {"mask": {"width": 1000, "aspect": "4:5", "offset_y": 207}},
                  "captions": {"face_anchor": {"enabled": True, "face_half_px": 190}}}
        self.assertAlmostEqual(faceplace.face_centers(doc, recipe)[0][1], 540.0, places=1)
        r2 = copy.deepcopy(recipe)
        r2["captions"]["face_anchor"]["anchor_point"] = "midpoint"
        pt = faceplace.face_centers(doc, r2)[0]
        self.assertAlmostEqual(pt[1], 540.0 + 0.15 * 380, places=1)          # 597
        # fy vem da altura real do ponto médio (600px da fonte): frac na janela .596 -> 542+.596*1250 ≈ 1287
        self.assertAlmostEqual(pt[2], 1287.0, delta=2.0)

    def test_arc_lado_esquerdo_ancora_na_ultima_letra(self):
        import re
        ws = words([("make", 0.0, 0.25), ("something", 0.3, 0.55), ("great", 0.6, 0.85)])
        cap = self._cap_kinetic()
        cap["stack"] = "arc"
        ev = captions.events(ws, Timeline([(0, 2.0)], 1.0), cap, face_anchor=self._anchor(800))
        # rosto à direita: arco nasce à esquerda dele com a última letra na âncora (\an6, direita do bloco no ponto)
        self.assertTrue(all(re.search(r"\\pos\(\d+,\d+\)\\an6", e[2]) for e in ev))
        xs = [int(re.search(r"\\pos\((\d+),", e[2]).group(1)) for e in ev]
        self.assertTrue(all(x < 800 for x in xs))

    def test_hook_duration_is_in_final_seconds(self):
        ass = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], 1.15), self.r, ["A", "B"])
        hook = next(l for l in ass.splitlines() if ",Hook,," in l)
        self.assertIn("0:00:00.10,0:00:03.22", hook)           # 2.8 s finais x 1.15 na linha pré-aceleração

    def test_elegante_l2_georgia_dourada_sem_eyebrow(self):
        # Receita janela-elegante sem eyebrow (campanha sem marca na tela): a L2 segue
        # Georgia itálica dourada da receita, nunca o amarelo sans do ramo simples.
        r = R.load("podcasts/janela-elegante", {"hook": {"eyebrow": ""}})
        ass = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], r["speed"]), r, ["Respect is a science", "know when to cross"])
        hook = next(l for l in ass.splitlines() if ",Hook,," in l)
        self.assertIn(r"\fnGeorgia", hook)
        self.assertIn(r"\i1", hook)
        self.assertIn("&H43CDF8&", hook)                        # F8CD43 em ordem ASS (BBGGRR)
        self.assertNotIn("&H0000FFFF&", hook)                   # YEL do ramo simples não aparece

    def test_luxury_l1_preta_e_legenda_branca_sem_contorno(self):
        # Luxury: hook.line1_color preta no fundo branco; legenda mora sobre o vídeo
        # escuro, então é BRANCA sem contorno, sombra leve (decisão do usuário).
        r = R.load("podcasts/luxury")
        ass = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], r["speed"]), r, ["I saw a crocodile", "a hundred of them"])
        hook = next(l for l in ass.splitlines() if ",Hook,," in l)
        self.assertIn("&H111111&", hook)                          # L1 preta (111111 -> BBGGRR idêntico)
        self.assertIn("&H43CDF8&", hook)                          # L2 dourada intocada
        cap = next(l for l in ass.splitlines() if l.startswith("Style: Cap,"))
        self.assertIn(",&H00FFFFFF,&H00FFFFFF,&H00000000,", cap)  # texto branco, sem contorno
        self.assertIn(",1,0,1,2,40,64,414,1", cap)                # bold, outline 0, shadow 1
        r2 = R.load("podcasts/janela-elegante")                   # retrocompat: sem knobs, branco/preto
        ass2 = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], r2["speed"]), r2, ["A", "B"])
        self.assertIn(",&H00FFFFFF,&H00FFFFFF,&H00000000,", next(l for l in ass2.splitlines() if l.startswith("Style: Cap,")))

    def test_l2_font_sem_line2_color_eh_erro_nomeado(self):
        # YAML 100%: line2_font declarado sem line2_color não cai no YEL silencioso.
        r = R.load("podcasts/janela-elegante")
        del r["hook"]["line2_color"]
        with self.assertRaises(SystemExit) as cm:
            captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], r["speed"]), r, ["A", "B"])
        self.assertIn("line2_color", str(cm.exception))

    def test_eyebrow_sem_cor_ou_tamanho_eh_erro_nomeado(self):
        # YAML 100%: eyebrow presente declara eyebrow_color + eyebrow_size (sem 969696/28 mágicos).
        for faltante in ("eyebrow_color", "eyebrow_size"):
            with self.subTest(faltante=faltante):
                r = R.load("podcasts/janela-elegante")
                del r["hook"][faltante]
                with self.assertRaises(SystemExit) as cm:
                    captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], r["speed"]), r, ["A", "B"])
                self.assertIn(faltante, str(cm.exception))
    def test_hook_case_default_asis_preserves_authored_text(self):
        # Sem `hook.case` (default novo) e com "asis": o texto do spec sai como autorado —
        # frase normal continua normal, texto já maiúsculo (specs legados) continua maiúsculo.
        ws = words([("hi.", 0, 0.3)])
        tl = Timeline([(0, 1)], 1.15)
        for case in (None, "asis"):
            r = R.load("podcasts/standard")
            if case:
                r["hook"]["case"] = case
            ass = captions.build_ass(ws, tl, r, ["fame doesn't pay", "the bills"])
            self.assertIn("fame doesn't pay", ass)
            self.assertNotIn("FAME DOESN'T PAY", ass)
            ass_up = captions.build_ass(ws, tl, r, ["FAME DOESN'T PAY", "THE BILLS"])
            self.assertIn("FAME DOESN'T PAY", ass_up)

    def test_hook_case_upper_forces_uppercase(self):
        r = R.load("podcasts/standard")
        r["hook"]["case"] = "upper"
        ass = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], 1.15), r, ["fame doesn't pay", "the bills"])
        self.assertIn("FAME DOESN'T PAY", ass)
        self.assertIn("THE BILLS", ass)


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.cr = R.load("podcasts/standard")["cut_rules"]
        ws = [("one.", 1.0, 1.3), ("you", 1.5, 1.6), ("know", 1.6, 1.8), ("what", 1.8, 1.9), ("I'm", 1.9, 2.0), ("saying?", 2.0, 2.3),
              ("two", 2.6, 2.9), ("three", 2.9, 3.2), ("four", 3.2, 3.5), ("five", 3.5, 3.8), ("six.", 3.8, 4.1), ("after", 4.2, 4.5)]
        self.words = words(ws)
        tr = {"duration": 5, "segments": [{"words": self.words}]}
        self.idx = UnitIndex.from_doc({"schema": "units/1", "units": build_units(tr, 12.0, 0.2, 1)})

    def test_filler_unit_is_jump_cut_and_pad_does_not_cross_neighbors(self):
        segs = resolve.segments_from_units(self.idx, self.words, 0, len(self.idx) - 2, self.cr)
        self.assertGreaterEqual(len(segs), 2)                  # "you know what I'm saying?" saiu
        for a, b in segs:
            for w in self.words:                               # nenhuma palavra cortada ao meio
                self.assertFalse(a < w["s"] < b < w["e"] or w["s"] < a < w["e"] < b)
        text_in = [w["w"].strip() for w in self.words if any(a <= w["s"] and w["e"] <= b for a, b in segs)]
        self.assertNotIn("saying?", text_in)

    def test_find_phrase(self):
        self.assertEqual(resolve.find_phrase(self.words, "Three FOUR", 0, 10), 2.9)
        self.assertIsNone(resolve.find_phrase(self.words, "nao existe", 0, 10))


class GraphTests(unittest.TestCase):
    def test_graph_order_and_speed_at_the_end(self):
        r = R.load("podcasts/standard")
        tl = Timeline([(10, 14), (20, 26)], r["speed"])
        sfx = [{**r["sfx"][0], "file": "x.mp3"}]
        pops = [{"file": "p.png", "at": 2.0, "duration": 2.2, "side": "right", "height": 700, "y": 860}]
        plan = graph.build(r, {}, tl, Path("src.mp4"), "standard.ass", Path("wm.png"), pops, sfx, [[10, 12, 750]])
        f = plan.filter
        order = ["concat=n=2", "overlay=x='(main_w-overlay_w)/2':y='(main_h-overlay_h)/2'", "overlay=x='W-", "color=c=white", "ass=standard.ass", "setpts=PTS/1.15", "amix"]
        pos = [f.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("if(between(t,0.000,2.000),750,960)", f)
        self.assertEqual(plan.audio_label, "[aln]")            # loudnorm de entrega fecha a cadeia de áudio
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aln]", f)
        self.assertEqual(len(plan.inputs), 2 + 1 + 1 + 1)       # 2 trechos + marca + pop + sfx


class ClipIds(unittest.TestCase):
    def test_next_id_considers_cut_folders_and_blind_ids(self):
        import json, tempfile
        from core.paths import Campaign
        from factories.edit.render import next_clip_id
        from core.cliplayout import clip_dir
        with tempfile.TemporaryDirectory() as d:
            c = Campaign(Path(d))
            clip_dir(c, "3 Teste")       # cria pasta via cliplayout (novo layout: 003 Teste)
            clip_dir(c, "5 Outro")       # outra pasta com prefixo numérico (novo layout: 005 Outro)
            self.assertEqual(next_clip_id(c), "C06")
            (c.runs / "blind_x").mkdir(parents=True)     # settings/paths.yaml -> internas.runs
            (c.runs / "blind_x" / "chave.json").write_text(json.dumps({"itens": {"C01": {}, "C21": {}}}), encoding="utf-8")
            self.assertEqual(next_clip_id(c), "C22")


class GoldenAndSplit(unittest.TestCase):
    def test_split_graph_layout_and_photo_windows(self):
        r = R.load("podcasts/dividido")
        tl = Timeline([(10, 14), (20, 26)], r["speed"])
        photos = [{"file": "a.jpg", "fit": "cover", "focus_x": 0.3, "start": 0.0, "end": 4.0},
                  {"file": "b.png", "fit": "cutout", "start": 4.0, "end": tl.final_dur}]
        plan = graph.build(r, {}, tl, Path("s.mp4"), "split.ass", Path("wm.png"), [], [], [], photos)
        f = plan.filter
        self.assertIn("vstack=inputs=2[bg]", f)
        self.assertIn("crop=1080:960:x='clip((960)", f)
        self.assertIn("enable='between(t,0.000,4.600)'", f)       # 4.0 s finais x 1.15
        self.assertEqual(len(plan.inputs), 2 + 1 + 2)             # trechos + marca + 2 fotos (sem pop/sfx aqui)
        with self.assertRaises(SystemExit):
            graph.build(r, {}, tl, Path("s.mp4"), "split.ass", Path("wm.png"), [], [], [], [])   # split sem foto

    def test_split_recipe_flags(self):
        r = R.load("podcasts/dividido")
        self.assertEqual((r["layout"]["type"], r["hook"]["enabled"], r["pop"]["enabled"], r["captions"]["align"]), ("split", False, False, 5))
        ass = captions.build_ass(words([("hi.", 0, 0.3)]), Timeline([(0, 1)], 1.15), r, ["A", "B"])
        self.assertNotIn(",Hook,,", ass)                          # sem hook
        self.assertIn(",8,2,5,40,120,", ass)                      # outline 8, alinhamento 5, margem direita 120


class SplitVideo(unittest.TestCase):
    def clips(self):
        return [{"start": 0.0, "end": 4.0, "file": "luta.mp4", "src_start": 132.0, "crop": [480, 427, 580, 0], "evidence": "e", "r9": "ok", "upscale": 2.25},
                {"start": 4.0, "end": 9.0, "file": "luta.mp4", "src_start": 298.6, "crop": [585, 520, 405, 0], "evidence": "e", "r9": "ok", "upscale": 1.85}]

    def test_recipe_is_standalone_and_graph(self):
        r = R.load("podcasts/dividido/video")
        self.assertEqual((r["layout"]["type"], r["name"]), ("split-video", "podcasts/dividido/video"))
        self.assertNotIn("photo_bg", r["layout"])                  # autônoma: não herda nada do split de fotos
        tl = Timeline([(10, 14), (20, 26)], r["speed"])
        plan = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [], None, self.clips())
        f = plan.filter
        self.assertIn("vstack=inputs=2[bg]", f)
        self.assertIn("crop=480:427:580:0", f)
        self.assertIn("enable='between(t,4.6000,10.3500)'", f)    # 4.0 e 9.0 s finais x 1.15
        self.assertEqual(len(plan.inputs), 2 + 1 + 2)              # trechos + marca + 2 vídeos
        self.assertEqual(plan.inputs[3][:2], ["-ss", "132.000"])
        with self.assertRaises(SystemExit):
            graph.build(r, {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [], None, [])

    def test_video_findings(self):
        from factories.edit import preflight as P
        ly = R.load("podcasts/dividido/video")["layout"]
        ok = P.video_findings(self.clips(), {"rights": "licensed", "logo_boxes": []}, ly)
        self.assertEqual([f["codigo"] for f in ok if f["nivel"] == "ERRO"], [])
        src = {"rights": "third-party", "logo_boxes": [{"nome": "HBO", "box": [600, 0, 700, 100]}]}
        cl = self.clips(); cl[1]["r9"] = "negativo"; cl[0]["start"] = 0.5
        codes = {f["codigo"] for f in P.video_findings(cl, src, ly) if f["nivel"] == "ERRO"}
        self.assertEqual(codes, {"video_logo_no_crop", "imagem_negativa", "split_comeca_sem_video"})
        self.assertIn("video_terceiros", {f["codigo"] for f in P.video_findings(self.clips(), src, ly)})
        self.assertEqual(P.video_findings([], src, ly)[0]["codigo"], "split_sem_video")


class OutputDirTests(unittest.TestCase):
    def test_output_root_never_fontes(self):
        from core import settings
        s = settings.load()
        c = Path(s.paths.pastas["cortes"]) / f"{s.naming.clipes['prefixo']}02"
        meta = s.naming.clipes["metadados"]
        self.assertEqual(output_root(c), c)
        self.assertEqual(output_root(c / meta), c)
        self.assertEqual(output_root(c / meta / meta), c)


class SettingsPathsTests(unittest.TestCase):
    def test_alias_shannon_briggs_vem_da_configuracao(self):
        from core import paths, settings
        alias = settings.load().campaigns.aliases["shannon-briggs"]
        try:
            c = paths.Campaign.find("shannon-briggs")
        except SystemExit:
            self.skipTest("campanha shannon-briggs indisponível nesta máquina")
        self.assertTrue(Path(str(c.root).replace("\\", "/")).as_posix().endswith(alias))


class CameraPlanTests(unittest.TestCase):
    """Plano único de câmera: cortes, zoom por tempo, half escalado, freeze, smoothing por-span."""

    def _recipe(self, decl=True, zoom=None, **fa):
        fa_base = {"enabled": True}
        fa_base.update(fa)
        r = {"canvas": {"w": 1080, "h": 1920},
             "framing": {"mask": {"width": 1000, "aspect": "4:5", "offset_y": 207}},
             "captions": {"face_anchor": fa_base},
             "zoom": zoom if zoom is not None else {"amount": 0, "duration": 1.5}}
        if decl:
            r["effects"] = [{"use": "video.zoom.cut-alternate@1",
                             "params": {"amount": 0.12, "push_s": 0, "start_zoomed": True}}]
        return r

    def _doc(self, chaves, trechos=((0, 10),), blocos=({"de": 0},)):
        return {"chaves": [list(k) for k in chaves], "janela_px": 500.0, "fonte_w": 1920,
                "trechos": [list(t) for t in trechos], "blocos": [dict(b) for b in blocos]}

    def test_cortes_do_doc_blocos_mais_emendas(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10), (20, 26)], 1.0)
        doc = self._doc([[0.0, 900.0]], trechos=((0, 10), (20, 26)), blocos=({"de": 0}, {"de": 24.0}))
        plan = CameraPlan.build(self._recipe(), tl, doc)
        self.assertEqual(plan.cuts, [10.0, 14.0])   # emenda em 10 (duração do 1º trecho) + bloco de=24 origem -> 10+4

    def test_doc_malformado_falha_cedo_no_init(self):
        # Ruling: parse eager é contrato (fail-fast), não regressão de laziness da base.
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        with self.assertRaisesRegex(ValueError, r"chaves\[0\]\[0\]"):
            CameraPlan(self._recipe(), tl, {"chaves": [["abc", 900]]})

    def test_cortes_fallback_por_chaves_e_cameras(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 4), (10, 20)], 1.0)
        keys = [[0.0, 900.0], [8.0, 900.0], [8.0, 1300.0], [12.0, 1300.0]]
        plan = CameraPlan.build(self._recipe(), tl, None, track_keys=keys)
        self.assertEqual(plan.cuts, [4.0, 8.0])    # emenda de segmento + degrau seco em 8
        plan_cam = CameraPlan.build(self._recipe(), tl, None, cameras=[[12.0, 18.0, 900.0]])
        self.assertEqual(plan_cam.cuts, [4.0, 6.0])  # emenda + início da janela (origem 12 -> concat 4+2)

    def test_zoom_factor_at_por_tempo(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[0.0, 900.0]], blocos=({"de": 0}, {"de": 5.0}))
        plan = CameraPlan.build(self._recipe(), tl, doc)
        self.assertEqual(plan.cuts, [5.0])
        self.assertAlmostEqual(plan.zoom_factor_at(2.5), 1.06, places=6)   # plano zoomado: rampa até o fim do plano
        self.assertAlmostEqual(plan.zoom_factor_at(7.5), 1.0, places=6)    # plano normal
        plan_inv = CameraPlan.build({**self._recipe(), "effects": [
            {"use": "video.zoom.cut-alternate@1", "params": {"amount": 0.12, "push_s": 0, "start_zoomed": False}}]}, tl, doc)
        self.assertAlmostEqual(plan_inv.zoom_factor_at(2.5), 1.0, places=6)
        self.assertAlmostEqual(plan_inv.zoom_factor_at(7.5), 1.06, places=6)
        plan_push = CameraPlan.build({**self._recipe(), "effects": [
            {"use": "video.zoom.cut-alternate@1", "params": {"amount": 0.12, "push_s": 2.0, "start_zoomed": True}}]}, tl, doc)
        self.assertAlmostEqual(plan_push.zoom_factor_at(1.0), 1.06, places=6)  # push teto 2s: metade em 1s
        self.assertAlmostEqual(plan_push.zoom_factor_at(3.0), 1.12, places=6)  # e segura no topo

    def test_zoom_factor_at_fora_do_intervalo_bate_com_a_expressao(self):
        # Fora dos intervalos a expressão ffmpeg zera cada termo -> fator 1.0 (fonte única = build do efeito)
        import importlib
        zfa = importlib.import_module("factories.effects.lib.video.zoom.cut-alternate.build").zoom_factor_at
        for t in (-1.0, 10.0, 11.0):   # t<0, t==end_s, t>end_s (cuts=[5], end=10, start zoomed)
            self.assertAlmostEqual(zfa([5.0], 0.12, True, 0, 10.0, t), 1.0, places=6)
        self.assertAlmostEqual(zfa([5.0], 0.12, True, 0, 10.0, 5.0), 1.0, places=6)  # início do plano normal
        self.assertAlmostEqual(zfa([], 0.12, True, 0, 0.0, 0.0), 1.0, places=6)      # end_s=0 sem cortes
        self.assertAlmostEqual(zfa([5.0], 0.12, True, 0, 0.0, 7.0), 1.0, places=6)   # end_s=0 além do corte
        self.assertAlmostEqual(zfa([5.0], 0.0, True, 0, 10.0, 2.5), 1.0, places=6)   # amount=0 declarado: sempre 1

    def test_start_zoomed_string_e_faceplace_wrapper_com_declaracao(self):
        from factories.edit import faceplace
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[2.5, 1000.0], [7.5, 1000.0]], blocos=({"de": 0}, {"de": 5.0}))
        for valor in ("false", "0"):
            rec = {**self._recipe(), "effects": [{"use": "video.zoom.cut-alternate@1",
                                                  "params": {"amount": 0.12, "push_s": 0, "start_zoomed": valor}}]}
            plan = CameraPlan.build(rec, tl, doc)
            self.assertFalse(plan.z_start_zoomed)
            self.assertAlmostEqual(plan.zoom_factor_at(2.5), 1.0, places=6)
            self.assertAlmostEqual(plan.zoom_factor_at(7.5), 1.06, places=6)
        # wrapper (tl=None) com declaração: pontos de 4 elementos com half escalado pelo plano
        pts = faceplace.face_centers(doc, self._recipe(decl=True))
        self.assertTrue(all(len(p) == 4 for p in pts))
        self.assertAlmostEqual(pts[0][3], 190 * 1.06, places=1)

    def test_half_escalado_pelo_zoom_quando_declarado(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[2.5, 1000.0], [7.5, 1000.0]], blocos=({"de": 0}, {"de": 5.0}))
        pts = CameraPlan.build(self._recipe(decl=True), tl, doc).face_points()
        self.assertTrue(all(len(p) == 4 for p in pts))
        self.assertAlmostEqual(pts[0][3], 190 * 1.06, places=1)   # zoomado em 2.5s: half acompanha o rosto
        self.assertAlmostEqual(pts[1][3], 190.0, places=1)        # plano normal: half cheio
        pts_sem = CameraPlan.build(self._recipe(decl=False), tl, doc).face_points()
        self.assertTrue(all(len(p) == 3 for p in pts_sem))        # sem declaração: formato legado intacto

    def test_anchor_carrega_cuts_e_half_por_ponto(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[2.5, 1000.0]], blocos=({"de": 0}, {"de": 5.0}))
        anc = CameraPlan.build(self._recipe(decl=True), tl, doc).anchor()
        self.assertEqual(anc["cuts"], [5.0])
        self.assertEqual(len(anc["points"][0]), 4)

    def test_freeze_congela_crop_na_rampa_do_zoom(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[0.0, 900.0], [4.0, 900.0], [4.0, 1200.0], [10.0, 1200.0]],
                        blocos=({"de": 0}, {"de": 4.0}))
        keys = [[0.0, 900.0], [4.0, 900.0], [4.0, 1200.0], [10.0, 1200.0]]
        plan = CameraPlan.build(self._recipe(decl=True), tl, doc)
        expr = plan.freeze_cx_expr("CX", keys=keys)
        self.assertIn("if(lt(t,4.000),CX,if(lt(t,4.250),900,", expr)          # janela 0,25s congelada no cx do corte
        self.assertIn("clip((t-4.250)/0.3,0,1)", expr)                       # retomada com blend 0,3s
        self.assertEqual(CameraPlan.build(self._recipe(decl=False), tl, doc).freeze_cx_expr("CX", keys=keys), "CX")

    def test_smoothing_nunca_atravessa_fronteira_de_bloco(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[4.0, 800.0], [5.0, 1200.0], [6.0, 1200.0]], blocos=({"de": 0}, {"de": 5.0}))
        pts = CameraPlan.build(self._recipe(decl=False, smooth_s=10.0), tl, doc).face_points()
        self.assertAlmostEqual(pts[0][1], 420.0, places=1)   # sozinho no span: nao mistura com o plano seguinte
        self.assertAlmostEqual(pts[1][1], 540.0, places=1)

    def test_vote_window_s_controla_troca_de_lado_do_gaze(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[0.0, 1000.0, 0.5, 0.0], [1.0, 1000.0, -0.5, 0.0],
                         [2.0, 1000.0, 0.5, 0.0], [3.0, 1000.0, 0.5, 0.0]])
        gaze = {"face_side": "gaze", "face_lines": [0.25, 0.5, 0.75]}
        pts_curto = CameraPlan.build(self._recipe(decl=False, vote_window_s=0.5, **gaze), tl, doc).face_points()
        pts_padrao = CameraPlan.build(self._recipe(decl=False, **gaze), tl, doc).face_points()
        self.assertAlmostEqual(pts_curto[1][1], 810.0, places=1)   # janela curta: so o voto de t=1 (olhar p/ esquerda)
        self.assertAlmostEqual(pts_padrao[1][1], 270.0, places=1)  # janela 1.5s: vizinhos + votam junto -> 1ª linha

    def test_vote_window_s_tracking_vence_legado_e_default(self):
        from factories.edit.camera_plan import CameraPlan
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[0.0, 1000.0, 0.5, 0.0], [1.0, 1000.0, -0.5, 0.0],
                         [2.0, 1000.0, 0.5, 0.0], [3.0, 1000.0, 0.5, 0.0]])
        gaze = {"face_side": "gaze", "face_lines": [0.25, 0.5, 0.75]}
        # tracking=0.5 vence legado=1.5 explicito
        rec = self._recipe(decl=False, vote_window_s=1.5, **gaze)
        rec["tracking"] = {"vote_window_s": 0.5}
        plan = CameraPlan.build(rec, tl, doc)
        self.assertEqual(plan.vote_window_s, 0.5)
        self.assertAlmostEqual(plan.face_points()[1][1], 810.0, places=1)
        # tracking=1.5 vence legado=0.5 (precedencia nos dois sentidos)
        rec2 = self._recipe(decl=False, vote_window_s=0.5, **gaze)
        rec2["tracking"] = {"vote_window_s": 1.5}
        plan2 = CameraPlan.build(rec2, tl, doc)
        self.assertEqual(plan2.vote_window_s, 1.5)
        self.assertAlmostEqual(plan2.face_points()[1][1], 270.0, places=1)
        # so o legado (compat C06): vale o valor antigo
        plan3 = CameraPlan.build(self._recipe(decl=False, vote_window_s=0.5, **gaze), tl, doc)
        self.assertEqual(plan3.vote_window_s, 0.5)
        # nenhum dos dois: default 1.5
        plan4 = CameraPlan.build(self._recipe(decl=False, **gaze), tl, doc)
        self.assertEqual(plan4.vote_window_s, 1.5)

    def test_zoom_expr_sem_declaracao_eh_o_intro_legado_e_com_declaracao_combina(self):
        from factories.edit.camera_plan import CameraPlan
        r = R.load("podcasts/standard")   # zoom amount 0.30, duration 2.5, speed 1.15 -> intro legado conhecido
        tl = Timeline([(0, 10)], r["speed"])
        doc = self._doc([[0.0, 900.0]], blocos=({"de": 0}, {"de": 5.0}))
        intro = "(1+0.3*pow(1-min(t/2.875,1),2))"
        self.assertEqual(CameraPlan.build(r, tl, doc).zoom_expr(), intro)
        r2 = {**r, "effects": [{"use": "video.zoom.cut-alternate@1",
                                "params": {"amount": 0.12, "push_s": 0, "start_zoomed": True}}]}
        expr = CameraPlan.build(r2, tl, doc).zoom_expr()
        self.assertTrue(expr.startswith(f"({intro})*("))
        self.assertIn("0.1200", expr)

    def test_intro_expr_sem_timeline_eh_neutro_e_freeze_sem_chaves_eh_noop(self):
        from factories.edit.camera_plan import CameraPlan
        rec = self._recipe(decl=False, zoom={"amount": 0.3, "duration": 2.5})
        plan_sem_tl = CameraPlan.build(rec, None, self._doc([[0.0, 900.0]]))
        self.assertEqual(plan_sem_tl.intro_expr(), "1")    # amount!=0 mas sem tl: neutro, sem crash
        self.assertEqual(plan_sem_tl.zoom_expr(), "1")
        tl = Timeline([(0, 10)], 1.0)
        doc = self._doc([[0.0, 900.0]], blocos=({"de": 0}, {"de": 5.0}))
        plan = CameraPlan.build(self._recipe(decl=True), tl, doc)
        self.assertEqual(plan.freeze_cx_expr("CX", keys=[]), "CX")                    # chaves vazias: no-op
        self.assertIn("clip((t-5.250)/0.3,0,1)", plan.freeze_cx_expr("CX", keys=None))  # doc tem chave: congela nela
        vazio = CameraPlan.build(self._recipe(decl=True), tl, self._doc([], blocos=({"de": 0}, {"de": 5.0})))
        self.assertEqual(vazio.freeze_cx_expr("CX"), "CX")                           # doc sem chaves: no-op

    def test_graph_build_com_declaracao_e_track_doc_aplica_zoom_e_freeze(self):
        r = R.load("podcasts/standard")
        tl = Timeline([(10, 20)], r["speed"])
        doc = {"chaves": [[0.0, 900.0], [4.0, 900.0], [4.0, 1200.0], [10.0, 1200.0]],
               "janela_px": 500.0, "fonte_w": 1920, "trechos": [[10, 20]],
               "blocos": [{"de": 10.0}, {"de": 14.0}]}   # corte do doc em t=4.0 (concat)
        keys = [[0.0, 900.0], [4.0, 900.0], [4.0, 1200.0], [10.0, 1200.0]]
        kw = dict(src_w=1920, src_h=1080, track=keys, track_doc=doc)
        f_decl = graph.build({**r, "effects": [{"use": "video.zoom.cut-alternate@1",
                                                "params": {"amount": 0.12, "push_s": 0, "start_zoomed": True}}]},
                             {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [], **kw).filter
        self.assertIn("(1+0.3*pow(1-min(t/2.875,1),2))", f_decl)   # intro-settle legado presente
        self.assertIn("0.1200", f_decl)                            # fator do cut-alternate multiplicado
        self.assertIn("if(lt(t,4.250),900,", f_decl)               # freeze no corte do doc, sobre as chaves do grafo
        self.assertIn("clip((t-4.250)/0.3,0,1)", f_decl)
        f_sem = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [], **kw).filter
        self.assertIn("(1+0.3*pow(1-min(t/2.875,1),2))", f_sem)   # sem declaração: só o intro, sem zoom/freeze novos
        self.assertNotIn("0.1200", f_sem)
        self.assertNotIn("clip((t-4.250)", f_sem)

    def test_legenda_quebra_grupo_no_corte_de_camera(self):
        cap = {"enabled": True, "case": "asis", "font": "Arial", "max_chars": 99, "words_per_group": 10,
               "hold_after_s": 0.35, "min_event_s": 0.08, "highlight": False, "kinetic": {"enabled": False}}
        ws = words([("aa", 2.7, 2.85), ("bb", 2.9, 2.99), ("cc", 3.05, 3.2), ("dd", 3.25, 3.4)])
        base = {"points": [(0.0, 300.0, 760.0)], "half_px": 190, "gap_px": 36, "side": "auto",
                "canvas_w": 1080, "margin_l": 40, "margin_r": 40}
        ev1 = captions.events(ws, Timeline([(0, 5.0)], 1.0), cap, face_anchor=base)
        self.assertEqual(len(ev1), 1)   # sem cuts/decisão nova: um grupo só
        ev2 = captions.events(ws, Timeline([(0, 5.0)], 1.0), cap, face_anchor={**base, "cuts": [3.0]})
        self.assertEqual(len(ev2), 2)   # corte no meio do grupo: reancora no plano novo


if __name__ == "__main__":
    unittest.main()
