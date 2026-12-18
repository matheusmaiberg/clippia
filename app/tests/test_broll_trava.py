import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight  # noqa: E402

ON = {"broll": {"enabled": True}}


class BrollTrava(unittest.TestCase):
    def test_sem_broll_e_erro_com_instrucao_para_a_ia(self):
        f = preflight.broll_findings({"id": "C02"}, ON, 49.7, slots_text="5.11-7.11s «Jose» (pessoa)")
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_obrigatorio")])
        for trecho in ("INSTRUÇÃO PARA A IA", "download-asset", "--clip C02", "_manifest/<arquivo>.frames.jpg", "--preflight-only", "5.11-7.11s"):
            self.assertIn(trecho, f[0]["msg"])
        self.assertNotIn("broll-moments", f[0]["msg"])

    def test_lacuna_maxima_de_15s(self):
        mk = lambda *p: [{"start": a, "end": a + 2} for a in p]
        cod = lambda b, d: [x["codigo"] for x in preflight.broll_findings({"broll": b}, ON, d)]
        self.assertEqual(cod(mk(5), 20), [])                       # 0-5 e 7-20 (13 s)
        self.assertEqual(cod(mk(5), 49.7), ["broll_lacuna"])       # 7-49,7 sem nada
        self.assertEqual(cod(mk(5, 20, 35), 49.7), [])
        self.assertEqual(cod(mk(20), 30), ["broll_lacuna"])        # começo: 0-20 sem B-roll (20 s)
        self.assertEqual(preflight.broll_gaps(mk(5), 49.7), [(7.0, 49.7)])

    def test_teto_de_2s_gancho_e_emenda(self):
        longo = [{"start": 5, "end": 7.5}]
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": longo}, ON, 20)], ["broll_longo"])
        gancho = [{"start": 1.0, "end": 3.0}]
        self.assertIn("broll_no_gancho", [x["codigo"] for x in preflight.broll_findings({"broll": gancho}, ON, 20, hook_end=3.0)])
        emenda = [{"start": 9.0, "end": 11.0}]
        f = preflight.broll_findings({"broll": emenda}, ON, 20, seams=[10.0])
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_na_emenda")])

    def test_hook_persistente_nao_bloqueia_broll(self):
        # headline/hook persistente (duration_s sentinela) ? overlay visual, n?o janela de abertura.
        from factories.edit import broll_slots
        rec_persist = {"hook": {"enabled": True, "start_s": 0.1, "duration_s": 9999, "fade_out_ms": 0}}
        self.assertEqual(broll_slots.hook_guard_end(rec_persist), 0.0)
        # hook real de abertura continua guardado
        rec_abertura = {"hook": {"enabled": True, "start_s": 0.1, "duration_s": 2.8, "fade_out_ms": 300}}
        self.assertAlmostEqual(broll_slots.hook_guard_end(rec_abertura), 3.2, places=3)
        # persist expl?cito tamb?m zera a guarda
        rec_flag = {"hook": {"enabled": True, "start_s": 0.0, "duration_s": 2.0, "persist": True}}
        self.assertEqual(broll_slots.hook_guard_end(rec_flag), 0.0)
        # planner/preflight: B-roll cedo ? ok quando hook ? persistente
        from factories.edit import broll_planner as PL
        from factories.edit.timeline import Timeline
        ws = [{"w": (" word%02d" % i), "s": float(i), "e": float(i)+0.4, "p": 1.0} for i in range(40)]
        tl = Timeline([(0, 40)])
        pl = PL.planejar(ws, tl, {**rec_persist, "broll": {"enabled": True, "cada_s": 17.0, "max_s": 2.0, "spacing_s": 3.0, "gap_max_s": 17.0, "min_s": 1.2, "density_cap_s": 5.0, "tail_guard_s": 1.0, "seam_guard_s": 0.35, "lead_s": 0.2}}, {"broll": [{"start": 7.2, "end": 8.8}, {"start": 12.9, "end": 14.5}]})
        self.assertEqual(pl["gancho_s"], 0.0)
        fs = preflight.broll_findings({"broll": [{"start": 7.2, "end": 8.8}]}, {"broll": {"enabled": True, "max_s": 2.0, "cada_s": 17.0, "gap_max_s": 17.0, "spacing_s": 3.0, "min_s": 1.2}}, 20.0, hook_end=pl["gancho_s"])
        self.assertNotIn("broll_no_gancho", [x["codigo"] for x in fs])

    def test_receita_sem_suporte_proximo_e_desalinhado(self):
        b = [{"start": 5, "end": 7}]
        f = preflight.broll_findings({"broll": b}, {"name": "podcasts/dividido", "broll": {"enabled": False}}, 20)
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_receita_sem_suporte")])
        perto = [{"start": 5, "end": 7}, {"start": 9, "end": 11}, {"start": 15, "end": 17}]
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": perto}, ON, 20)], ["broll_proximo"])
        ok = [{"start": 5.8, "end": 7.8, "t_palavra": 6.0, "termo": "belt"}]
        self.assertEqual(preflight.broll_findings({"broll": ok}, ON, 20), [])
        tarde = [{"start": 6.5, "end": 8.5, "t_palavra": 6.0, "termo": "belt"}]
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": tarde}, ON, 20)], ["broll_desalinhado"])

    def test_ignore_broll_so_libera_a_trava(self):
        for c in ("broll_lacuna", "broll_longo", "broll_no_gancho", "broll_na_emenda", "broll_obrigatorio", "broll_receita_sem_suporte"):
            self.assertIn(c, preflight.BROLL_TRAVA)
        for c in ("broll_ia", "broll_ausente"):
            self.assertNotIn(c, preflight.BROLL_TRAVA)             # regras da campanha: nunca caem com --ignore-broll

    def test_max_s_da_receita_ponta_a_ponta(self):
        """PRD-3 F0b: receita fixture com max_s=3 planeja (params/fit), o pré-voo aprova e o render
        resolve com o MESMO teto — sem literal 2,0 no render. Item de 2,8 s: longo no default, ok no fixture."""
        from factories.edit import broll_slots
        from factories.edit import render
        from factories.edit.timeline import Timeline

        rec3 = {"name": "fixture-max3", "canvas": {"fps": 30}, "broll": {"enabled": True, "max_s": 3.0}}
        p3 = broll_slots.params(rec3)
        self.assertEqual(p3["max_s"], 3.0)
        janela = broll_slots.fit(10.0, [], 40.0, p3)
        self.assertIsNotNone(janela)
        self.assertAlmostEqual(janela[1] - janela[0], 3.0, places=4)      # planner usa o teto da receita

        item = [{"start": 5.0, "end": 7.8}]                                # 2,8 s
        self.assertIn("broll_longo", [x["codigo"] for x in preflight.broll_findings({"broll": item}, ON, 20)])
        self.assertEqual(preflight.broll_findings({"broll": item}, rec3, 20), [])

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "assets").mkdir()
            (d / "assets" / "b.mp4").write_bytes(b"v")
            tl = Timeline([(0, 40)])
            ok, _, _ = render.resolve_extras({"broll": [{"file": "b.mp4", "start": 4.4, "end": 7.2, "src_start": 0}]}, rec3, tl, None, d)
            self.assertEqual(len(ok), 1)
            with self.assertRaises(SystemExit) as cm:
                render.resolve_extras({"broll": [{"file": "b.mp4", "start": 4.0, "end": 7.4, "src_start": 0}]}, rec3, tl, None, d)
            self.assertIn("teto é 3 s", str(cm.exception))

    def test_receita_sem_broll_nao_checa(self):
        self.assertEqual(preflight.broll_findings({}, {"broll": {"enabled": False}}, 50.0), [])
        self.assertEqual(preflight.broll_findings({}, {}, 50.0), [])


class BrollFonte(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.f = self.d / "x.mp4"
        self.f.write_bytes(b"v")
        self.res = lambda n: self.d / n
        self.man = self.d / "_manifest"
        self.man.mkdir(exist_ok=True)
        (self.man / "manifesto.json").write_text(json.dumps({
            "schema": "episode-assets/2", "episode": "ep1", "items": {}
        }), encoding="utf-8")

    def _meta(self, visual=None, defaults=None, file_name="x.mp4"):
        item = {"file": file_name, "sha1": "x" * 40, "duration_s": 10.0,
                "width": 1920, "height": 1080, "frames": f"{file_name}.frames.jpg",
                "used_in": [], "downloaded_at": "2026-01-01T00:00:00",
                "note": "", "url": "", "video_id": "", "title": "",
                "source": {}, "clip": {}, "technical": {}, "defaults": defaults or {},
                "credit": "", "visual": visual or {}}
        m = json.loads((self.man / "manifesto.json").read_text(encoding="utf-8"))
        m["items"]["x" * 40] = item
        (self.man / "manifesto.json").write_text(json.dumps(m), encoding="utf-8")

    def codes(self):
        return [(x["nivel"], x["codigo"]) for x in preflight.broll_source_findings({"broll": [{"file": "x.mp4", "start": 3}]}, self.res)]

    def test_ausente_e_sem_sidecar(self):
        ausente = self.d / "n.mp4"
        self.assertEqual([c for c in preflight.broll_source_findings({"broll": [{"file": "n.mp4"}]}, self.res)], [
            {"nivel": "ERRO", "codigo": "broll_ausente", "t": 0.0, "msg": f"arquivo de B-roll não existe: {ausente}"}])
        self.assertEqual(self.codes(), [("AVISO", "broll_sem_manifesto")])

    def test_revisado_limpo_passa(self):
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": False})
        self.assertEqual(self.codes(), [])

    def test_logo_nao_bloqueia_mas_ia_sim(self):
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": False})
        self.assertEqual(self.codes(), [])                       # regra de logo de B-roll removida (decisão do usuário)
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": True})
        self.assertEqual(self.codes(), [("ERRO", "broll_ia")])

    def test_formato_antigo_ao_lado_do_video_ainda_vale(self):
        # layout antigo: manifesto ao lado do vídeo (mesma pasta)
        mf2 = self.d / "_manifest"
        mf2.mkdir(exist_ok=True)
        item = {"file": "x.mp4", "sha1": "x" * 40, "defaults": {"ai_generated": True}, "visual": {"read_by": "ia 2026-01-01"}}
        (mf2 / "manifesto.json").write_text(json.dumps({"schema": "episode-assets/2", "episode": "ep1", "items": {"x" * 40: item}}), encoding="utf-8")
        self.assertEqual(self.codes(), [("ERRO", "broll_ia")])

    def test_layout_novo_sidecar_em_assets_ep_manifest(self):
        """download-asset grava em assets/<ep>/_manifest/ e o vídeo em assets/<ep>/broll/."""
        ep = self.d / "ep1"
        (ep / "broll").mkdir(parents=True)
        (ep / "_manifest").mkdir()
        v = ep / "broll" / "x.mp4"
        v.write_bytes(b"v")
        self.d = ep
        self.man = ep / "_manifest"
        (self.man / "manifesto.json").write_text(json.dumps({"schema": "episode-assets/2", "episode": "ep1", "items": {}}), encoding="utf-8")
        self.res = lambda n: ep / "broll" / n
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": False})
        got = [(x["nivel"], x["codigo"]) for x in preflight.broll_source_findings({"broll": [{"file": "x.mp4", "start": 3}]}, self.res)]
        self.assertEqual(got, [])

    def test_layout_novo_sem_sidecar_continua_aviso(self):
        ep = self.d / "ep1"
        (ep / "broll").mkdir(parents=True)
        (ep / "_manifest").mkdir()
        (ep / "broll" / "x.mp4").write_bytes(b"v")
        self.d = ep
        self.res = lambda n: ep / "broll" / n
        got = [(x["nivel"], x["codigo"]) for x in preflight.broll_source_findings({"broll": [{"file": "x.mp4", "start": 3}]}, self.res)]
        self.assertEqual(got, [("AVISO", "broll_sem_manifesto")])

    def test_asset_nao_resolvido_vira_erro_broll_ausente(self):
        def res(n):
            raise SystemExit("asset 'x' não encontrado")
        got = preflight.broll_source_findings({"broll": [{"file": "asset:x", "start": 3}]}, res)
        self.assertEqual([(x["nivel"], x["codigo"]) for x in got], [("ERRO", "broll_ausente")])
        self.assertIn("não encontrado", got[0]["msg"])

    def test_broll_meta_delega_a_porta_de_assets(self):
        """F2/RF6 (PRD broll-biblioteca): `broll_meta` lê pela porta única de `assets` e devolve
        o MESMO item normalizado nos dois layouts (legado ao lado / broll/<ep>/_manifest)."""
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": False})
        it = preflight.broll_meta(self.f)
        self.assertIsNotNone(it)
        self.assertEqual(it["file"], "x.mp4")
        self.assertEqual(it["defaults"]["ai_generated"], False)
        ep = self.d / "ep1"
        (ep / "broll").mkdir(parents=True); (ep / "_manifest").mkdir()
        (ep / "broll" / "x.mp4").write_bytes(b"v")
        self.d, self.man = ep, ep / "_manifest"
        (self.man / "manifesto.json").write_text(json.dumps(
            {"schema": "episode-assets/2", "episode": "ep1", "items": {}}), encoding="utf-8")
        self._meta(visual={"read_by": "ia 2026-01-01"}, defaults={"ai_generated": False})
        it2 = preflight.broll_meta(ep / "broll" / "x.mp4")
        self.assertIsNotNone(it2)
        self.assertEqual(it2["file"], "x.mp4")
        self.assertIsNone(preflight.broll_meta(ep / "broll" / "nada.mp4"))

    def test_nao_revisado_e_aviso(self):
        self._meta(visual={"read_by": ""}, defaults={"ai_generated": None})
        self.assertEqual(self.codes(), [("AVISO", "broll_nao_revisado")])


if __name__ == "__main__":
    unittest.main()
