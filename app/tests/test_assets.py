import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import manifest  # noqa: E402


def touch(p: Path, data: bytes):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class Assets(unittest.TestCase):
    def test_scan_new_move_missing_duplicate_inbox(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            touch(root / "sons/whoosh/a.wav", b"AAAA")
            touch(root / "sons/whoosh/copia.wav", b"AAAA")        # duplicado do a.wav
            touch(root / "imagens/memes/b.png", b"BBBB")
            touch(root / "imagens/memes/notas.txt", b"x")          # extensão fora do tipo
            touch(root / "_entrada/solto.mp3", b"CC")
            r = manifest.scan(root, do_probe=False)
            self.assertEqual((len(r["novos"]), len(r["duplicados"]), len(r["ignorados"]), len(r["na_entrada"])), (2, 1, 1, 1))
            itens = manifest.load(root)
            sha = next(k for k, v in itens.items() if v["tipo"] == "sons")
            self.assertEqual(itens[sha]["s3_key"], f"sons/{sha[:2]}/{sha}.wav")
            self.assertIn("whoosh", itens[sha]["tags"])
            # mover mantém identidade e metadados
            itens[sha]["licenca"] = "livre"; manifest.save(root, itens)
            (root / "sons/impacto").mkdir(); (root / "sons/whoosh/a.wav").rename(root / "sons/impacto/a.wav")
            (root / "sons/whoosh/copia.wav").unlink()
            r2 = manifest.scan(root, do_probe=False)
            self.assertEqual(len(r2["movidos"]), 1)
            self.assertEqual(manifest.load(root)[sha]["licenca"], "livre")
            # sumiu -> ausente, sem apagar o item
            (root / "sons/impacto/a.wav").unlink()
            r3 = manifest.scan(root, do_probe=False)
            self.assertEqual(r3["ausentes"], ["sons/impacto/a.wav"])
            self.assertIn(sha, manifest.load(root))

    def test_usable_blocks_unknown_ai_logo_and_missing(self):
        base = {"tipo": "imagens", "path": "imagens/x.png", "licenca": "livre", "ia_gerado": False, "contem_logo": False}
        self.assertEqual(manifest.usable(base), [])
        self.assertTrue(manifest.usable({**base, "licenca": "desconhecida"}))
        self.assertTrue(manifest.usable({**base, "ia_gerado": None}))
        self.assertTrue(manifest.usable({**base, "ia_gerado": True}))
        self.assertTrue(manifest.usable({**base, "contem_logo": None}))
        self.assertEqual(manifest.usable({**base, "tipo": "sons", "contem_logo": None}), [])   # logo só vale p/ visual
        self.assertTrue(manifest.usable({**base, "ausente": True}))


def visual(tags, logos=(), sens="", foco=(0.5, 0.3)):
    return {"acao": "x " + " ".join(tags), "tags": list(tags), "cena": "ringue", "enquadramento": "rosto", "pessoas": 1,
            "foco": {"x": foco[0], "y": foco[1]}, "logos": list(logos), "textos": [], "energia": "alta", "tom": ["triunfo"],
            "cor": "colorida", "sensivel": sens, "lido_por": "teste"}


class ImageMeta(unittest.TestCase):
    def test_sidecar_drives_logo_gate_and_find_ranks_and_filters(self):
        from factories.assets import meta
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            specs = {"a.jpg": visual(["knockout", "fight"]), "b.jpg": visual(["portrait"]),
                     "c.jpg": visual(["knockout"], logos=["Everlast"]), "d.jpg": visual(["knockout", "fight"], sens="relação pessoal")}
            for i, (name, v) in enumerate(specs.items()):
                touch(root / "imagens/p" / name, bytes([i]) * 8)
                meta.save(root / "imagens/p" / name, {"schema": "image-meta/1", "defaults": {"licenca": "livre", "ia_gerado": False},
                                                       "fonte": {"pagina": "http://x"}, "visual": v})
            manifest.scan(root, do_probe=False)
            itens = manifest.load(root)
            by = {it["nome"]: it for it in itens.values()}
            self.assertEqual(manifest.usable(by["a.jpg"]), [])
            self.assertIn("contém logo (só o logo da campanha/`CampaignPolicy` é permitido)", manifest.usable(by["c.jpg"]))   # logo vem do visual
            res = meta.find(root, itens, ["knockout", "fight"], folder="imagens/p")
            self.assertEqual([Path(r[1]).name for r in res], ["a.jpg", "b.jpg"])     # c bloqueada, d sensível; b score 0 mas liberada
            self.assertEqual(res[0][0], 6.0)       # 2 tags x2 + 2 termos no texto
            self.assertEqual(len(meta.find(root, itens, ["knockout"], folder="imagens/p", allow_sensitive=True, allow_blocked=True)), 4)
            self.assertEqual([Path(r[1]).name for r in meta.find(root, itens, ["knockout"], folder="imagens/p", exclude={"imagens/p/a.jpg"})], ["b.jpg"])
            self.assertEqual(meta.pending(root, itens), [])
            self.assertTrue(meta.validate_visual({**visual(["x"]), "foco": {"x": 2, "y": 0}}))


if __name__ == "__main__":
    unittest.main()
