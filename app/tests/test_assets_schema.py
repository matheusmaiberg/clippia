"""Schema v2 (inglês) da biblioteca de assets + leitura compatível com os arquivos v1 (português).

`factories/assets/schema.py` normaliza v1 e v2 para v2 na carga; quem grava usa sempre v2.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import manifest as AM  # noqa: E402
from factories.assets import meta as AMeta  # noqa: E402
from factories.assets import schema as S  # noqa: E402
from core.cliplayout import load_episode_manifest, save_episode_manifest  # noqa: E402

V1_IMAGE = {
    "schema": "image-meta/1",
    "fonte": {"site": "Wikimedia Commons", "pagina": "https://x", "titulo": "T", "licenca": "CC0",
              "autor": "Autor", "descricao_fonte": "desc original", "data": "2021-01-01"},
    "arquivo": {"largura": 1600, "altura": 1132, "aspecto": 1.413},
    "defaults": {"licenca": "livre", "ia_gerado": False},
    "visual": {"acao": "Tyson com cinturões", "tags": ["victory", "belts"], "cena": "ringue",
               "enquadramento": "meio-corpo", "pessoas": 1, "foco": {"x": 0.5, "y": 0.4},
               "logos": ["luva"], "textos": [], "energia": "alta", "tom": ["intenso"],
               "cor": "colorida", "sensivel": "", "lido_por": "claude-vision 2026-11-30"},
}


class NormalizeVisualTests(unittest.TestCase):
    def test_v1_visual_vira_v2(self):
        v = S.normalize_visual(V1_IMAGE["visual"])
        self.assertEqual(v["description"], "Tyson com cinturões")
        self.assertEqual(v["scene"], "ring")
        self.assertEqual(v["framing"], "half-body")
        self.assertEqual(v["energy"], "high")
        self.assertEqual(v["color"], "color")
        self.assertEqual(v["people_count"], 1)
        self.assertEqual(v["people"], [])
        self.assertEqual(v["focus"], {"x": 0.5, "y": 0.4})
        self.assertEqual(v["read_by"], "claude-vision 2026-11-30")
        self.assertNotIn("logos", v)               # logo removido do schema (decisão 2026-12-11)

    def test_pessoas_lista_vira_people_e_count_(self):
        v = S.normalize_visual({"pessoas": ["Mike Tyson", "Don King"], "tags": ["x"]})
        self.assertEqual(v["people"], ["Mike Tyson", "Don King"])
        self.assertEqual(v["people_count"], 2)

    def test_idempotente(self):
        v2 = S.normalize_visual(V1_IMAGE["visual"])
        self.assertEqual(S.normalize_visual(v2), v2)

    def test_vazio(self):
        v = S.normalize_visual(None)
        self.assertEqual(v["tags"], [])
        self.assertIsNone(v["people_count"])


class NormalizeItemTests(unittest.TestCase):
    def test_v1_item_vira_v2_(self):
        it = S.normalize_item({"id": "abc", "tipo": "imagens", "licenca": "livre", "ia_gerado": False,
                               "fonte": "https://x", "notas": "n", "adicionado": "2026-01-01",
                               "ausente": False, "duracao_s": 2.5, "largura": 1080, "altura": 1920,
                               "path": "imagens/p/x.jpg", "nome": "x.jpg"})
        self.assertEqual(it["type"], "image")
        self.assertEqual(it["license"], "free")
        self.assertEqual(it["ai_generated"], False)
        self.assertEqual(it["source"], "https://x")
        self.assertEqual(it["notes"], "n")
        self.assertEqual(it["added"], "2026-01-01")
        self.assertFalse(it["missing"])
        self.assertEqual(it["duration_s"], 2.5)
        self.assertEqual(it["width"], 1080)
        self.assertEqual(it["height"], 1920)
        self.assertEqual(it["name"], "x.jpg")

    def test_type_of_aceita_v1_e_v2(self):
        self.assertEqual(S.type_of({"tipo": "sons"}), "sfx")
        self.assertEqual(S.type_of({"type": "image"}), "image")

    def test_usable_aceita_item_v1(self):
        why = AM.usable({"tipo": "sons", "licenca": "desconhecida", "ia_gerado": None, "ausente": False})
        self.assertEqual(len(why), 2)


class EpisodeManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_arquivo_v1_em_disco_e_lido_como_v2(self):
        mdir = self.tmp / "assets" / "ep1" / "_manifest"
        mdir.mkdir(parents=True)
        (mdir / "manifesto.json").write_text(json.dumps({
            "schema": "episode-assets/1", "episode": "ep1",
            "itens": {"abc": {"arquivo": "a.mp4", "sha1": "abc", "dur_s": 3.0, "w": 1080, "h": 1920,
                              "usado_em": ["001 X"], "baixado_em": "2026-01-01"}}}), encoding="utf-8")
        m = load_episode_manifest(self.tmp, "ep1")
        self.assertEqual(m["schema"], "episode-assets/2")
        self.assertEqual(m["items"]["abc"]["file"], "a.mp4")
        self.assertEqual(m["items"]["abc"]["duration_s"], 3.0)
        self.assertEqual(m["items"]["abc"]["used_in"], ["001 X"])
        self.assertEqual(m["items"]["abc"]["downloaded_at"], "2026-01-01")
        # save grava v2 no disco
        save_episode_manifest(self.tmp, "ep1", m)
        raw = json.loads((mdir / "manifesto.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["schema"], "episode-assets/2")
        self.assertIn("items", raw)
        self.assertNotIn("itens", raw)


class LibraryManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "assets"
        (self.root / "imagens" / "p").mkdir(parents=True)
        (self.root / "imagens" / "p" / "x.jpg").write_bytes(b"img")

    def test_manifesto_v1_disco_lido_v2_scan_grava_v2(self):
        sha = "ab" * 20
        (self.root / "manifesto.json").write_text(json.dumps({
            "schema": "assets/1", "atualizado": "2026-01-01",
            "itens": {sha: {"id": sha, "tipo": "imagens", "path": "imagens/p/x.jpg", "nome": "x.jpg",
                            "licenca": "livre", "ia_gerado": False, "ausente": False}}}), encoding="utf-8")
        itens = AM.load(self.root)
        self.assertEqual(itens[sha]["type"], "image")
        self.assertEqual(itens[sha]["license"], "free")
        AM.scan(self.root, do_probe=False)
        raw = json.loads((self.root / "manifesto.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["schema"], "assets/2")
        self.assertIn("items", raw)
        self.assertEqual(raw["items"][sha]["type"], "image")

    def test_sidecar_v1_disco_lido_como_v2(self):
        img = self.root / "imagens" / "p" / "x.jpg"
        (Path(str(img) + ".meta.json")).write_text(json.dumps(V1_IMAGE), encoding="utf-8")
        m = AMeta.load(img)
        self.assertEqual(m["schema"], "image-meta/2")
        self.assertEqual(m["source"]["page"], "https://x")
        self.assertEqual(m["source"]["license"], "CC0")
        self.assertEqual(m["defaults"]["license"], "free")
        self.assertEqual(m["visual"]["scene"], "ring")
        self.assertEqual(m["file"]["width"], 1600)
        # save grava v2
        AMeta.save(img, m)
        raw = json.loads(Path(str(img) + ".meta.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["schema"], "image-meta/2")
        self.assertNotIn("fonte", raw)

    def test_score_em_ingles_sobre_sidecar_v1(self):
        img = self.root / "imagens" / "p" / "x.jpg"
        (Path(str(img) + ".meta.json")).write_text(json.dumps(V1_IMAGE), encoding="utf-8")
        m = AMeta.load(img)
        self.assertGreater(AMeta.score(m, AMeta.terms("victory belts")), 0)
        self.assertGreater(AMeta.score(m, AMeta.terms("ring")), 0)      # cena v1 "ringue" -> "ring"
        self.assertEqual(AMeta.score(m, AMeta.terms("zzzz")), 0.0)


class DomainsEnumTests(unittest.TestCase):
    def test_enum_domains(self):
        self.assertEqual(S.DOMAINS, ["combat-sports", "sports", "business", "finance", "gaming",
                                     "entertainment", "music", "general"])
        self.assertIn("finance", S.DOMAINS)          # Q2: finance separado de business

    def test_schemas_novos(self):
        self.assertEqual(S.SCHEMA_ASSET, "asset/1")
        self.assertEqual(S.SCHEMA_CATALOG_INDEX, "catalog-index/1")


class NormalizeVisualDomainsTests(unittest.TestCase):
    def test_domains_fora_do_enum_sao_descartados(self):
        v = S.normalize_visual({"tags": ["x"], "domains": ["combat-sports", "bogus", "Business", 42, "combat-sports"],
                                "not_for": ["gaming", None, "finance"]})
        self.assertEqual(v["domains"], ["combat-sports", "business"])     # case normalizado, duplicado sai
        self.assertEqual(v["not_for"], ["gaming", "finance"])             # não-string cai fora

    def test_domains_not_for_default(self):
        v = S.normalize_visual(None)
        self.assertEqual(v["domains"], [])
        self.assertEqual(v["not_for"], [])

    def test_idempotente_com_domains(self):
        v2 = S.normalize_visual({"tags": ["x"], "domains": ["combat-sports", "bogus"], "not_for": ["business"]})
        self.assertEqual(S.normalize_visual(v2), v2)


class NormalizeItemDomainsTests(unittest.TestCase):
    def test_item_carrega_domains_not_for(self):
        it = S.normalize_item({"id": "abc", "type": "sfx", "domains": ["music", "nope"], "not_for": "general"})
        self.assertEqual(it["domains"], ["music"])
        self.assertEqual(it["not_for"], ["general"])

    def test_item_sem_domains_default_vazio(self):
        it = S.normalize_item({"id": "abc", "type": "sfx"})
        self.assertEqual(it["domains"], [])
        self.assertEqual(it["not_for"], [])


ASSET = {
    "schema": "asset/1", "id": "ab" * 20, "type": "image", "path": "imagens/p/x.jpg", "name": "x.jpg",
    "ext": ".jpg", "bytes": 123, "s3_key": "imagens/ab/" + "ab" * 20 + ".jpg", "license": "free",
    "ai_generated": False, "source": "https://x", "notes": "", "added": "2026-01-01", "missing": False,
    "tags": ["knockout"], "domains": ["combat-sports", "bogus"], "not_for": ["business", "finance"],
    "used_in": ["podcast/x:cortes/017"], "sidecar": "imagens/p/x.jpg.meta.json",
    "visual": {"tags": ["knockout"], "scene": "ring", "domains": ["combat-sports", "nope"]},
}


class NormalizeAssetTests(unittest.TestCase):
    def test_normaliza_campos(self):
        a = S.normalize_asset(ASSET)
        self.assertEqual(a["schema"], "asset/1")
        self.assertEqual(a["id"], "ab" * 20)
        self.assertEqual(a["type"], "image")
        self.assertEqual(a["license"], "free")
        self.assertEqual(a["domains"], ["combat-sports"])                  # fora do enum é descartado
        self.assertEqual(a["not_for"], ["business", "finance"])
        self.assertEqual(a["used_in"], ["podcast/x:cortes/017"])
        self.assertEqual(a["visual"]["domains"], ["combat-sports"])
        self.assertFalse(a["missing"])

    def test_idempotente(self):
        a = S.normalize_asset(ASSET)
        self.assertEqual(S.normalize_asset(a), a)

    def test_nunca_levanta(self):
        self.assertEqual(S.normalize_asset(None)["schema"], "asset/1")
        self.assertEqual(S.normalize_asset("lixo")["id"], "")
        a = S.normalize_asset({"id": 5, "type": 7, "domains": "music", "used_in": None})
        self.assertEqual(a["id"], "5")
        self.assertEqual(a["domains"], ["music"])
        self.assertEqual(a["used_in"], [])

    def test_sfx_sem_visual(self):
        a = S.normalize_asset({"id": "cd" * 20, "type": "sfx", "domains": ["music"], "not_for": ["combat-sports"]})
        self.assertNotIn("visual", a)
        self.assertEqual(a["domains"], ["music"])

    def test_id_cai_em_sha1(self):
        a = S.normalize_asset({"sha1": "ef" * 20, "type": "music"})
        self.assertEqual(a["id"], "ef" * 20)


class NormalizeCatalogIndexTests(unittest.TestCase):
    def test_normaliza_itens(self):
        idx = S.normalize_catalog_index({"schema": "catalog-index/1", "updated": "2026-12-12T04:00:00",
                                         "items": {"ab": {"type": "imagens", "path": "imagens/p/x.jpg",
                                                          "license": "livre", "ai_generated": False, "tags": ["knockout"],
                                                          "domains": ["combat-sports", "xxx"], "missing": 0}}})
        self.assertEqual(idx["schema"], "catalog-index/1")
        self.assertEqual(idx["updated"], "2026-12-12T04:00:00")
        it = idx["items"]["ab"]
        self.assertEqual(it["type"], "image")
        self.assertEqual(it["license"], "free")
        self.assertEqual(it["domains"], ["combat-sports"])
        self.assertFalse(it["missing"])

    def test_idempotente_e_nunca_levanta(self):
        m = S.normalize_catalog_index({"items": {"ab": {"type": "image", "domains": ["music"]}}})
        self.assertEqual(S.normalize_catalog_index(m), m)
        self.assertEqual(S.normalize_catalog_index(None)["items"], {})
        self.assertEqual(S.normalize_catalog_index({"items": "lixo"})["items"], {})


class HumanReviewedTests(unittest.TestCase):
    def test_human_reviewed_sobrevive_normalizacao(self):
        sha = "a" * 40
        m = {"schema": "episode-assets/2", "episode": "ep1", "items": {sha: {
            "file": "x.mp4", "sha1": sha, "human_reviewed": {"by": "op", "at": "2026-12-18", "extra": "cai"},
            "visual": {"description": "ring", "tags": [], "read_by": "visao 2026-12-18"}}}}
        out = S.normalize_episode_manifest(m)
        self.assertEqual(out["items"][sha]["human_reviewed"], {"by": "op", "at": "2026-12-18"})
        self.assertEqual(S.normalize_episode_manifest(out), out)      # idempotente
        # asset/1 e índice do catálogo também preservam (projeção nasce daí)
        a = S.normalize_asset({"id": sha, "type": "video", "human_reviewed": {"by": "op", "at": "2026-12-18"}})
        self.assertEqual(a["human_reviewed"], {"by": "op", "at": "2026-12-18"})
        idx = S.normalize_catalog_index({"items": {sha: {"type": "video",
                                                         "human_reviewed": {"by": "op", "at": "2026-12-18"}}}})
        self.assertEqual(idx["items"][sha]["human_reviewed"], {"by": "op", "at": "2026-12-18"})

    def test_sem_human_reviewed_nao_inventa_marcador(self):
        out = S.normalize_episode_manifest({"items": {"b" * 40: {"file": "y.mp4", "visual": {"read_by": "visao"}}}})
        self.assertNotIn("human_reviewed", out["items"]["b" * 40])


VISUAL_BASE = {"description": "d", "tags": ["x"], "scene": "ring", "framing": "close-up",
               "focus": {"x": 0.5, "y": 0.5}, "energy": "high", "tone": ["intense"], "color": "color",
               "sensitive": "", "read_by": ""}


class ValidateVisualDomainsTests(unittest.TestCase):
    def test_visual_sem_domains_continua_valido(self):      # sidecars antigos não quebram (domains não é REQUIRED)
        self.assertEqual(AMeta.validate_visual(VISUAL_BASE), [])

    def test_domains_validos_e_not_for_ok(self):
        v = {**VISUAL_BASE, "domains": ["combat-sports", "sports"], "not_for": ["business", "finance"]}
        self.assertEqual(AMeta.validate_visual(v), [])

    def test_domains_fora_do_enum_nao_quebram_validacao_normalizada(self):
        # a normalização descarta fora do enum antes de validar; o validate só garante o contrato do bloco normalizado
        v = {**VISUAL_BASE, "domains": ["bogus"]}
        self.assertEqual(AMeta.validate_visual(v), [])
        self.assertEqual(S.normalize_visual(v)["domains"], [])


if __name__ == "__main__":
    unittest.main()
