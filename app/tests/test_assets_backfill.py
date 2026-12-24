"""assets-describe-episode (backfill de visão em manifesto de episódio + adoção de órfãos):
re-descreve magros a partir da folha .frames.jpg sem tocar no mp4, gera folha via sheet()
quando falta, não sobrescreve visual rico, para na 1ª falha de visão (sem loop), faz backup
datado do manifesto e adota órfãos com origem_legada (sem inventar URL, sem mover arquivo)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import backfill  # noqa: E402
from factories.assets import describe as D  # noqa: E402
from factories.assets import meta as assets_meta  # noqa: E402

VISUAL = {
    "description": "Fighter holding the belts inside the ring",
    "how_to_use": "Victory b-roll", "do_not_use": "",
    "pairs_with": ["crowd"], "hook_lines": [], "objects": ["belts"],
    "tags": ["victory", "belts"], "scene": "ring", "framing": "half-body",
    "people": ["The Fighter"], "people_count": 1, "focus": {"x": 0.5, "y": 0.4},
    "text_in_image": [], "energy": "high", "tone": ["intense"], "color": "color",
    "sensitive": "", "read_by": "fake-vision 2026-12-20", "domains": ["combat-sports"],
    "not_for": [],
}


def fake_describer(chamadas, bloco=None, err=None, exc=None):
    def d(folha):
        chamadas.append(folha)
        if exc is not None:
            raise exc
        return (dict(VISUAL) if bloco is None else bloco), err
    return d


class Fabrica(unittest.TestCase):
    """Cria <camp>/assets/<ep>/broll + _manifest com manifesto episode-assets/2 cru."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "camp"
        self.broll = self.root / "assets" / "ep1" / "broll"
        self.mdir = self.root / "assets" / "ep1" / "_manifest"
        self.broll.mkdir(parents=True)
        self.mdir.mkdir(parents=True)

    def grava(self, itens, folhas=()):
        for nome, dados in itens.items():
            (self.broll / nome).write_bytes(dados)
        for nome in folhas:
            (self.mdir / nome).write_bytes(b"\xff\xd8\xff folha")
        man = {"schema": "episode-assets/2", "episode": "ep1", "items": {}}
        for nome, dados in itens.items():
            import hashlib
            sha = hashlib.sha1(dados).hexdigest()
            man["items"][sha] = {"file": nome, "sha1": sha, "note": "nota " + nome,
                                 "visual": {"description": "nota " + nome, "focus": {"x": 0.5, "y": 0.5},
                                            "read_by": "campanha"},
                                 "frames": nome + ".frames.jpg"}
        (self.mdir / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")
        return man

    def le(self):
        return json.loads((self.mdir / "manifesto.json").read_text(encoding="utf-8"))


class Backfill(Fabrica):
    def test_magro_redescrito_rico_intocado_backup_e_idempotente(self):
        man = self.grava({"magro.mp4": b"video-magros", "rico.mp4": b"video-ricos"},
                         folhas=("magro.mp4.frames.jpg", "rico.mp4.frames.jpg"))
        # segundo item vira rico de stock (tags+read_by Nemotron, description != note)
        itens = man["items"]
        rico = next(it for it in itens.values() if it["file"] == "rico.mp4")
        rico["note"] = "nota antiga"
        rico["visual"] = dict(VISUAL)
        (self.mdir / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")
        chamadas = []
        res = backfill.backfill_episode(self.root, "ep1", describer=fake_describer(chamadas),
                                        log=lambda *x: None)
        self.assertEqual((res["descritas"], res["ja_estavam"], res["erros"]), (1, 1, []))
        self.assertEqual([c.name for c in chamadas], ["magro.mp4.frames.jpg"])
        depois = self.le()
        magro = next(it for it in depois["items"].values() if it["file"] == "magro.mp4")
        self.assertEqual(magro["visual"]["description"], VISUAL["description"])
        self.assertEqual(magro["describe_status"], "described")
        self.assertEqual(assets_meta.validate_visual(magro["visual"]), [])
        self.assertEqual(D.visual_erros(magro["visual"]), [])
        rico2 = next(it for it in depois["items"].values() if it["file"] == "rico.mp4")
        self.assertEqual(rico2["visual"], assets_meta.normalize_visual(VISUAL))  # intocado
        self.assertTrue(res["backup"] and Path(res["backup"]).is_file(), "backup datado")
        self.assertTrue(list(self.mdir.glob("manifesto.bak-*.json")))
        # idempotente: rodar de novo não redescreve ninguém
        chamadas2 = []
        res2 = backfill.backfill_episode(self.root, "ep1", describer=fake_describer(chamadas2),
                                         log=lambda *x: None)
        self.assertEqual((res2["descritas"], res2["alvos"], chamadas2), (0, 0, []))

    def test_gera_folha_quando_falta_e_pendente_quando_impossivel(self):
        self.grava({"magro.mp4": b"video-magros"})   # sem folha
        chamadas = []

        def sheet_fn(video, out):
            out.write_bytes(b"\xff\xd8\xff folha gerada")
            return True

        res = backfill.backfill_episode(self.root, "ep1", describer=fake_describer(chamadas),
                                        sheet_fn=sheet_fn, log=lambda *x: None)
        self.assertEqual(res["descritas"], 1)
        self.assertTrue((self.mdir / "magro.mp4.frames.jpg").is_file())

        # folha impossível (sem vídeo localizável nem sheet): pendente explícito, lote segue
        self.grava({"sumido.mp4": b"dados"})         # arquivo NÃO criado em broll/
        import hashlib
        sha = hashlib.sha1(b"dados").hexdigest()
        item = self.le()["items"][sha]
        item["file"] = "sumido.mp4"
        res2 = backfill.backfill_episode(self.root, "ep1", describer=fake_describer([]),
                                         sheet_fn=lambda v, o: False, log=lambda *x: None)
        self.assertEqual(res2["descritas"], 0)
        self.assertTrue(any("folha ausente" in m for _a, m in res2["erros"]))
        pend = self.le()["items"][sha]
        self.assertEqual(pend["describe_status"], "pending")

    def test_falha_de_visao_para_na_primeira_e_salva_o_que_deu(self):
        self.grava({"a.mp4": b"video-a", "b.mp4": b"video-b"},
                   folhas=("a.mp4.frames.jpg", "b.mp4.frames.jpg"))
        chamadas = []

        def desc(folha):
            chamadas.append(folha)
            if folha.name.startswith("b.mp4"):
                raise RuntimeError("HTTP 503 content safety screening unavailable")
            return dict(VISUAL), None

        res = backfill.backfill_episode(self.root, "ep1", describer=desc, log=lambda *x: None)
        self.assertTrue(res["parou_em_erro"])
        self.assertEqual(res["descritas"], 1)        # a.mp4 (ordem) já estava salvo
        self.assertIn("503", res["erros"][0][1])
        depois = self.le()
        self.assertEqual(sorted(i.get("describe_status") for i in depois["items"].values()
                                if i.get("describe_status")), ["described", "pending"])
        pend = next(i for i in depois["items"].values() if i.get("describe_status") == "pending")
        self.assertEqual(pend["visual"]["read_by"], "")   # nunca parece descrito

    def test_dry_run_nao_escreve_nada(self):
        self.grava({"magro.mp4": b"video-magros"}, folhas=("magro.mp4.frames.jpg",))
        antes = (self.mdir / "manifesto.json").read_bytes()
        res = backfill.backfill_episode(self.root, "ep1", describer=fake_describer([]),
                                        dry_run=True, log=lambda *x: None)
        self.assertEqual(res["alvos"], 1)
        self.assertEqual((self.mdir / "manifesto.json").read_bytes(), antes)
        self.assertEqual(list(self.mdir.glob("manifesto.bak-*.json")), [])


class Adocao(Fabrica):
    def test_adota_orfao_sem_mover_sem_url_e_idempotente(self):
        self.mdir.mkdir(parents=True, exist_ok=True)
        (self.broll / "soltos.mp4").write_bytes(b"video-solto-1234567890")
        chamadas = []

        def sheet_fn(video, out):
            out.write_bytes(b"\xff\xd8\xff folha do solto")
            return True

        res = backfill.adotar_orfaos_episodio(self.root, "ep1", self.broll,
                                              describer=fake_describer(chamadas),
                                              sheet_fn=sheet_fn, log=lambda *x: None)
        self.assertEqual((res["adotados"], res["erros"]), (1, []))
        self.assertTrue((self.broll / "soltos.mp4").exists())          # não moveu
        item = next(iter(self.le()["items"].values()))
        self.assertEqual(item["file"], "soltos.mp4")
        self.assertIn("origem_legada", item)
        self.assertEqual(item["url"], "")                              # nunca inventa URL
        self.assertEqual(item["source"]["page"], "")
        self.assertEqual(item["describe_status"], "described")
        self.assertEqual(D.visual_erros(item["visual"]), [])
        # idempotente: rodar de novo pula por nome/sha1, não duplica nem redescreve
        res2 = backfill.adotar_orfaos_episodio(self.root, "ep1", self.broll,
                                               describer=fake_describer(chamadas),
                                               sheet_fn=sheet_fn, log=lambda *x: None)
        self.assertEqual(res2["adotados"], 0)
        self.assertEqual(len(self.le()["items"]), 1)
        self.assertEqual(len(chamadas), 1)

    def test_visual_invalido_vira_pendente_e_segue_para_o_proximo(self):
        (self.broll / "um.mp4").write_bytes(b"video-um-1111111111")
        (self.broll / "dois.mp4").write_bytes(b"video-dois-222222222")

        def sheet_fn(video, out):
            out.write_bytes(b"\xff\xd8\xff folha")
            return True

        def desc(folha):
            if "um.mp4" in folha.name:
                return {"description": "x"}, None     # inválido (tags/read_by/scene…)
            return dict(VISUAL), None

        res = backfill.adotar_orfaos_episodio(self.root, "ep1", self.broll, describer=desc,
                                              sheet_fn=sheet_fn, log=lambda *x: None)
        self.assertEqual(res["adotados"], 2)
        self.assertEqual(len(res["erros"]), 1)
        its = {i["file"]: i for i in self.le()["items"].values()}
        self.assertEqual(its["um.mp4"]["describe_status"], "pending")
        self.assertEqual(its["dois.mp4"]["describe_status"], "described")

    def test_falha_de_visao_excecao_para_o_lote(self):
        (self.broll / "um.mp4").write_bytes(b"video-um-1111111111")

        def sheet_fn(video, out):
            out.write_bytes(b"\xff\xd8\xff folha")
            return True

        res = backfill.adotar_orfaos_episodio(
            self.root, "ep1", self.broll,
            describer=fake_describer([], exc=RuntimeError("HTTP 503 indisponível")),
            sheet_fn=sheet_fn, log=lambda *x: None)
        self.assertTrue(res["parou_em_erro"])
        self.assertEqual(res["adotados"], 0)


class Parser(unittest.TestCase):
    def test_parser_tem_assets_describe_episode(self):
        import argparse
        from factories.assets import cli as assets_cli
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        assets_cli.register(sub)
        a = p.parse_args(["assets-describe-episode", "--campaign", "x"])
        self.assertEqual(a.campaign, "x")
        self.assertFalse(a.dry_run)
        self.assertFalse(a.adopt_orphans)
        a2 = p.parse_args(["assets-describe-episode", "--campaign", "x", "--episode", "ep1",
                           "--dry-run", "--adopt-orphans", "--limit", "3"])
        self.assertEqual((a2.episode, a2.limit), ("ep1", 3))


if __name__ == "__main__":
    unittest.main()
