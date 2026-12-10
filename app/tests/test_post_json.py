"""post.json (PRD docs/prds/post-json): F0 rede de proteção e F1 contrato puro."""
import builtins
import copy
import io
import json
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import compliance  # noqa: E402
from core.cliplayout import artifact, clip_dir, layout_of  # noqa: E402
from core.hashing import sha1_json, sha1_text  # noqa: E402
from core.paths import Campaign  # noqa: E402
from core.policy import CampaignPolicy  # noqa: E402
from factories.edit import post, validar  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "post"
GOLDEN = Path(__file__).parent / "golden" / "post"
POLICY = CampaignPolicy(name="david-benavidez", hashtags_base=("DoubleCoverage",), marcas_bloqueadas=("Nike",),
                        checklist=("- [ ] Legenda com #DoubleCoverage", "- [ ] Texto de tela em inglês", "- [ ] Sem IA, sem botting, sem imagem negativa"))
SEM_BASE = CampaignPolicy(name="outra")
AGORA = "2026-12-09T19:45:02"


def exemplo() -> dict:
    """JSON de exemplo do PRD §7.3, copiado para a fixture (sem o texto do PRD como dependência)."""
    return json.loads((FIXTURES / "exemplo_prd.post.json").read_text(encoding="utf-8"))


def spec_c08() -> dict:
    return json.loads((FIXTURES / "clip_c08.json").read_text(encoding="utf-8"))


def erros(findings):
    return [f for f in findings if f["nivel"] == "ERRO"]


def codigos(findings, nivel="ERRO"):
    return sorted(f["codigo"] for f in findings if f["nivel"] == nivel)


class Baseline(unittest.TestCase):
    """F0: registra o ANTES. Na F2 estes valores mudam de propósito (G-SEMREDUNDANTE)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)
        self.folder = clip_dir(self.c, "8 Clipe-008")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _onde(self, nome: str, versao: str = "e") -> str:
        p = artifact(self.folder, "C08", versao, nome)
        return "raiz" if p.parent == self.folder else p.relative_to(self.folder).parent.as_posix()

    def test_layout_novo(self):
        self.assertEqual(layout_of(self.folder), "novo")

    def test_nomes_que_hoje_vao_para_a_raiz(self):
        """Hoje TODO .md com versão e o post.md vão para a raiz (P2 do PRD); post.json ainda não existe como nome fixo."""
        antes = {n: self._onde(n) for n in ("simple-plus-e.mp4", "simple-plus-e.md", "post.md", "simple.md", "interlude.md", "split.md")}
        self.assertEqual(antes, {n: "raiz" for n in antes})

    def test_nomes_que_hoje_ficam_em_fontes(self):
        for n in ("clip.json", "saida.json", "preflight.md", "review.json"):
            self.assertEqual(self._onde(n), "_fontes/e", n)

    def test_post_json_hoje_cai_na_pasta_da_versao(self):
        """Caracterização do defeito: sem nome fixo, post.json iria para _fontes/<v>/ (F2 muda para _fontes/)."""
        self.assertEqual(self._onde("post.json"), "_fontes/e")


class Fixture(unittest.TestCase):
    def test_clip_c08_sem_caminho_do_usuario(self):
        txt = (FIXTURES / "clip_c08.json").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", txt.replace("https://", "").replace("http://", "")))
        spec = json.loads(txt)
        self.assertEqual(spec["schema"], "clip/1")
        self.assertEqual(spec["id"], "C08")


class EnglishFindings(unittest.TestCase):
    def test_ascii_e_emoji_passam(self):
        self.assertEqual(compliance.english_findings("legenda", "Benavidez knocked him out \U0001F94A #boxing — wow"), [])

    def test_cjk_e_erro_japones(self):
        fs = compliance.english_findings("legenda", "Benavidez ボクシング")
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "japones")])

    def test_letra_nao_ascii_e_aviso(self):
        fs = compliance.english_findings("titulo", "Café fight")
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("AVISO", "nao_ingles")])

    def test_formato_do_achado(self):
        f = compliance.english_findings("titulo", "Café")[0]
        self.assertEqual(set(f), {"nivel", "codigo", "caminho", "msg"})
        self.assertEqual(f["caminho"], "titulo")

    def test_caption_ok_vive_no_core_e_o_swarm_importa(self):
        from factories.agents.swarm.agentes import seo as swarm_seo
        self.assertIs(swarm_seo.CAPTION_OK, compliance.CAPTION_OK)


class SchemaPost(unittest.TestCase):
    def test_exemplo_do_prd_valida(self):
        self.assertEqual(validar.validate_post(exemplo()), [])

    def test_campo_extra_e_erro_desconhecido(self):
        p = exemplo()
        p["extra"] = 1
        fs = validar.validate_post(p)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "schema_campo_desconhecido")])

    def test_campo_extra_aninhado_tambem(self):
        p = exemplo()
        p["cta"]["markdown"] = "x"
        self.assertEqual(codigos(validar.validate_post(p)), ["schema_campo_desconhecido"])

    def test_modelo_sem_free_reprova(self):
        p = exemplo()
        p["origem"]["modelo"] = "openai/gpt-4o"
        self.assertEqual(codigos(validar.validate_post(p)), ["schema_valor"])

    def test_titulo_de_140_caracteres_reprova(self):
        p = exemplo()
        p["titulo"] = "x" * 140
        self.assertEqual(codigos(validar.validate_post(p)), ["schema_valor"])

    def test_obrigatorio_ausente(self):
        p = exemplo()
        del p["base"]
        self.assertEqual(codigos(validar.validate_post(p)), ["schema_obrigatorio"])

    def test_etiqueta_errada(self):
        p = exemplo()
        p["schema"] = "post/2"
        self.assertTrue(erros(validar.validate_post(p)))


class Golden(unittest.TestCase):
    """G-GOLDEN: mesmo post.json => post.md byte-idêntico. `len()` conta code points (emoji = 1); contagens do md seguem isso."""
    CASOS = ("completo", "minimo")

    def _par(self, nome):
        return json.loads((GOLDEN / f"{nome}.post.json").read_text(encoding="utf-8")), (GOLDEN / f"{nome}.md").read_bytes()

    def test_bytes_identicos_ao_golden(self):
        for nome in self.CASOS:
            with self.subTest(nome):
                p, esperado = self._par(nome)
                self.assertEqual(post.render_md(p).encode("utf-8"), esperado)

    def test_idempotente(self):
        for nome in self.CASOS:
            with self.subTest(nome):
                p, _ = self._par(nome)
                self.assertEqual(post.render_md(p), post.render_md(copy.deepcopy(p)))
                self.assertEqual(post.render_md(p), post.render_md(p))

    def test_ordem_das_chaves_nao_importa(self):
        for nome in self.CASOS:
            with self.subTest(nome):
                p, esperado = self._par(nome)
                itens = list(p.items())
                random.Random(7).shuffle(itens)
                self.assertEqual(post.render_md(dict(itens)).encode("utf-8"), esperado)

    def test_sem_cr_sem_bom_um_lf_no_fim(self):
        for nome in self.CASOS:
            with self.subTest(nome):
                _, b = self._par(nome)
                self.assertNotIn(b"\r", b)
                self.assertFalse(b.startswith(b"\xef\xbb\xbf"))
                self.assertTrue(b.endswith(b"\n") and not b.endswith(b"\n\n"))

    def test_goldens_validam_e_tem_sha_honesto(self):
        for nome in self.CASOS:
            with self.subTest(nome):
                p, _ = self._par(nome)
                self.assertEqual(validar.validate_post(p), [])
                self.assertEqual(p["origem"]["conteudo_sha1"], post.conteudo_sha1(p))

    def test_secao_vazia_nao_aparece(self):
        p, _ = self._par("minimo")
        md = post.render_md(p)
        for titulo in ("## Créditos", "## Títulos alternativos", "## Antes de postar", "## Capa"):
            self.assertNotIn(titulo, md)

    def test_completo_tem_contagens_por_code_point(self):
        p, _ = self._par("completo")
        md = post.render_md(p)
        self.assertIn(f"## Instagram Reels ({len(p['legenda_curta'])}/2200)", md)
        self.assertIn(f"Título ({len(p['titulo'])}/100):", md)

    def test_texto_com_crase_tripla_nao_quebra_a_cerca(self):
        p, _ = self._par("minimo")
        p["legenda_curta"] = "veja ```isto``` #boxing"
        md = post.render_md(p)
        self.assertIn("````\nveja ```isto``` #boxing\n````", md)

    def test_cabecalho_ok(self):
        p, _ = self._par("completo")
        md = post.render_md(p)
        self.assertTrue(post.cabecalho_ok(md))
        self.assertFalse(post.cabecalho_ok(md.replace("# C08", "# C09")))        # corpo editado
        self.assertFalse(post.cabecalho_ok(md.split("\n", 1)[1]))                # sem cabeçalho (legado)
        self.assertFalse(post.cabecalho_ok(md.replace("\n", "\r\n")))
        self.assertFalse(post.cabecalho_ok(""))

    def test_cabecalho_traz_json_sha1_e_corpo_sha1(self):
        p, _ = self._par("completo")
        md = post.render_md(p)
        primeira, corpo = md.split("\n", 1)
        self.assertIn(f"json_sha1={sha1_json(p)}", primeira)
        self.assertIn(f"corpo_sha1={sha1_text(corpo)}", primeira)
        self.assertIn("--campaign david-benavidez --clip C08", primeira)


class Puras(unittest.TestCase):
    """G1.4: nada abre arquivo."""

    def test_render_validate_seed_efetivo_nao_abrem_arquivo(self):
        p = exemplo()
        spec = spec_c08()

        def proibido(*a, **k):
            raise AssertionError("I/O em função pura")
        with mock.patch.object(builtins, "open", proibido), mock.patch.object(io, "open", proibido):
            post.render_md(p)
            post.validate(p, POLICY)
            post.efetivo(p, "youtube")
            post.stale(p, spec)
            post.seed(spec, POLICY, words=[], creditos=[], base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "0" * 40},
                      agora=AGORA, recipe={})
            post.seed({"id": "C01", "segments": [[0.0, 5.0]]}, POLICY, words=[{"w": "Hello", "s": 0.0, "e": 0.4}], creditos=[],
                      base={"versao": "", "clip_json": "clip.json", "clip_json_sha1": "0" * 40}, agora=AGORA, recipe={})

    def test_nao_muta_a_entrada(self):
        p = exemplo()
        antes = copy.deepcopy(p)
        post.render_md(p)
        post.validate(p, POLICY)
        post.efetivo(p, "x")
        self.assertEqual(p, antes)


class Efetivo(unittest.TestCase):
    def test_youtube_usa_override_ou_base(self):
        p = exemplo()
        e = post.efetivo(p, "youtube")
        self.assertEqual(e, {"titulo": p["titulo"], "descricao": p["descricao_yt"], "tags": p["tags_yt"], "visibilidade": "private"})
        p["plataformas"]["youtube"].update(titulo="Outro", tags=["a"], descricao="d", visibilidade="unlisted")
        self.assertEqual(post.efetivo(p, "youtube"), {"titulo": "Outro", "descricao": "d", "tags": ["a"], "visibilidade": "unlisted"})

    def test_visibilidade_default_private(self):
        p = exemplo()
        p["plataformas"] = {}
        self.assertEqual(post.efetivo(p, "youtube")["visibilidade"], "private")

    def test_instagram_tiktok_x(self):
        p = exemplo()
        self.assertEqual(post.efetivo(p, "instagram"), {"legenda": p["legenda_curta"]})
        self.assertEqual(post.efetivo(p, "tiktok"), {"legenda": p["legenda_curta"]})
        self.assertEqual(post.efetivo(p, "x"), {"texto": p["plataformas"]["x"]["texto"]})
        del p["plataformas"]["x"]
        self.assertEqual(post.efetivo(p, "x"), {"texto": p["legenda_curta"]})

    def test_plataforma_desconhecida(self):
        with self.assertRaises(ValueError):
            post.efetivo(exemplo(), "orkut")


class Compliance(unittest.TestCase):
    """G-COMPLIANCE: o validador reprova o que a campanha proíbe."""

    def _com(self, mut, policy=POLICY):
        p = exemplo()
        mut(p)
        return post.validate(p, policy)

    def test_caso_valido_nao_tem_erro(self):
        self.assertEqual(erros(post.validate(exemplo(), POLICY)), [])

    def test_1_hashtag_obrigatoria_fora_do_x(self):
        fs = self._com(lambda p: p["plataformas"]["x"].update(texto="Benavidez knocked out a champion #boxing"))
        hit = [f for f in fs if f["codigo"] == "hashtag_obrigatoria"]
        self.assertEqual(len(hit), 1, fs)
        self.assertIn("x", hit[0]["caminho"])

    def test_2_hashtag_obrigatoria_fora_de_hashtags(self):
        fs = self._com(lambda p: p.update(hashtags=["boxing", "Benavidez"]))
        self.assertTrue([f for f in fs if f["codigo"] == "hashtag_obrigatoria" and f["caminho"] == "$.hashtags"], fs)

    def test_hashtag_nao_casa_prefixo(self):
        fs = self._com(lambda p: p["plataformas"]["x"].update(texto="Fight #DoubleCoverageNow #boxing"))
        self.assertIn("hashtag_obrigatoria", codigos(fs))

    def test_3_marca_bloqueada_na_descricao(self):
        fs = self._com(lambda p: p.update(descricao_yt=p["descricao_yt"].replace("Wild Card gym", "Nike gym")))
        self.assertIn("marca_bloqueada", codigos(fs))

    def test_4_ia_no_titulo(self):
        self.assertIn("menciona_ia", codigos(self._com(lambda p: p.update(titulo="AI generated fight story"))))

    def test_5_japones_na_legenda(self):
        self.assertIn("japones", codigos(self._com(lambda p: p.update(legenda_curta=p["legenda_curta"] + " ボクシング"))))

    def test_nao_ingles_e_so_aviso(self):
        fs = self._com(lambda p: p.update(titulo="Café fight story"))
        self.assertEqual(erros(fs), [])
        self.assertIn("nao_ingles", codigos(fs, "AVISO"))

    def test_6_credito_fora_da_descricao(self):
        fs = self._com(lambda p: p["creditos"].append({"texto": "Outro Canal — footage", "tipo": "video"}))
        self.assertIn("credito_ausente", codigos(fs))

    def test_7_tags_acima_de_500(self):
        fs = self._com(lambda p: p.update(tags_yt=[("tag%d" % i) * 14 for i in range(9)]))
        self.assertIn("tags_yt_500", codigos(fs))

    def test_8_x_acima_de_280(self):
        fs = self._com(lambda p: p["plataformas"]["x"].update(texto="#DoubleCoverage " + "a" * 270))
        self.assertIn("x_280", codigos(fs))

    def test_9_cta_sem_interrogacao(self):
        fs = self._com(lambda p: p["cta"].update(pergunta="Tell me about it"))
        self.assertIn("cta", codigos(fs))

    def test_ig_acima_de_30_hashtags(self):
        fs = self._com(lambda p: p["plataformas"].update(instagram={"legenda": "#DoubleCoverage " + " ".join(f"#t{i}" for i in range(30))}))
        self.assertIn("hashtags_ig_30", codigos(fs))

    def test_sem_hashtags_base_nao_exige_double_coverage(self):
        def mut(p):
            p["plataformas"]["x"]["texto"] = "Benavidez knocked out a champion #boxing"
            p["hashtags"] = ["boxing", "Benavidez", "WildCard"]
        self.assertEqual(erros(self._com(mut, SEM_BASE)), [])

    def test_marca_so_vale_se_a_campanha_bloqueia(self):
        def mut(p):
            p["descricao_yt"] = p["descricao_yt"].replace("Wild Card gym", "Nike gym")
        self.assertNotIn("marca_bloqueada", codigos(self._com(mut, SEM_BASE)))

    def test_erro_de_schema_aparece_pelo_validate(self):
        fs = self._com(lambda p: p.update(extra=1))
        self.assertIn("schema_campo_desconhecido", codigos(fs))

    def test_casa_e_checklist_sao_aviso(self):
        def mut(p):
            p["checklist"] = ["- [ ] outro"]
            p["descricao_yt"] = p["descricao_yt"][:200]
            p["hashtags"] = ["DoubleCoverage"]
        fs = self._com(mut)
        av = codigos(fs, "AVISO")
        self.assertIn("checklist_desatualizado", av)
        self.assertIn("casa_descricao", av)
        self.assertIn("casa_hashtags", av)


class Seed(unittest.TestCase):
    BASE = {"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "d4891de018b9e88d95f4b7d6b105bf325d81de16"}

    def _seed(self, spec=None, creditos=(), policy=POLICY, words=(), recipe=None):
        return post.seed(spec if spec is not None else spec_c08(), policy, words=list(words), creditos=list(creditos),
                         base=dict(self.BASE), agora=AGORA, recipe=recipe or {})

    def test_c08_valida_sem_erro_e_usa_os_campos_do_clip(self):
        spec = spec_c08()
        p = self._seed()
        self.assertEqual(validar.validate_post(p), [])
        self.assertEqual(erros(post.validate(p, POLICY)), [])
        self.assertEqual(p["titulo"], spec["title"])
        self.assertEqual(p["legenda_curta"], spec["caption_short"])
        self.assertEqual(p["descricao_yt"], spec["description_yt"])
        self.assertEqual(p["tags_yt"], spec["keywords"])
        self.assertEqual(p["hashtags"], ["DoubleCoverage", "boxing", "Benavidez", "WildCard", "underdog"])
        self.assertEqual(p["cta"], {"pergunta": spec["cta_question"], "fixar": True})
        self.assertEqual(p["clip"], "C08")
        self.assertEqual(p["campanha"], "david-benavidez")
        self.assertEqual(p["plataformas"], {"youtube": {"visibilidade": "private"}})
        self.assertEqual(p["checklist"], list(POLICY.checklist))
        self.assertEqual(p["origem"]["gerado_por"], "render")
        self.assertEqual(p["origem"]["em"], AGORA)
        self.assertEqual(p["origem"]["conteudo_sha1"], post.conteudo_sha1(p))
        self.assertEqual(p["base"]["texto_sha1"], post.texto_sha1(spec))
        self.assertEqual(p["base"]["versao"], "e")

    def test_deterministico(self):
        self.assertEqual(self._seed(), self._seed())

    def test_nao_muta_o_spec(self):
        spec = spec_c08()
        antes = copy.deepcopy(spec)
        self._seed(spec)
        self.assertEqual(spec, antes)

    def test_credito_entra_na_descricao_antes_da_linha_de_hashtags(self):
        cr = {"texto": "Example Channel — Sparring footage (https://www.youtube.com/watch?v=EXAMPLE)", "tipo": "broll", "licenca": "terceiros"}
        p = self._seed(creditos=[cr])
        self.assertEqual(p["creditos"], [cr])
        self.assertIn("\n\nCredits: " + cr["texto"] + "\n\n#DoubleCoverage", p["descricao_yt"])
        self.assertEqual(erros(post.validate(p, POLICY)), [])

    def test_credito_ja_na_descricao_nao_duplica(self):
        cr = [{"texto": "Example", "tipo": "foto"}]
        p0 = self._seed(creditos=cr)
        p1 = post.seed({**spec_c08(), "description_yt": p0["descricao_yt"]}, POLICY, words=[], creditos=cr,
                       base=dict(self.BASE), agora=AGORA, recipe={})
        self.assertEqual(p1["descricao_yt"].count("Example"), 1)

    def test_hashtags_sem_duplicar_case_insensitive_e_sem_filtro_doublecoverage(self):
        spec = {**spec_c08(), "hashtags": ["#doublecoverage", "Boxing", "boxing", "x"]}
        p = self._seed(spec)
        self.assertEqual(p["hashtags"], ["DoubleCoverage", "Boxing"])      # "x" não casa [A-Za-z0-9]{2,30}

    def test_base_tags_da_receita_so_sem_hashtags_base(self):
        spec = {"id": "C01", "campaign": "outra", "title": "T", "segments": [[0, 5]]}
        rec = {"post": {"base_tags": ["fortnitecreative", "uefn"]}}
        p = self._seed(spec, policy=SEM_BASE, recipe=rec, words=[])
        self.assertEqual(p["hashtags"][:2], ["fortnitecreative", "uefn"])
        p2 = self._seed(spec, policy=POLICY, recipe=rec, words=[])
        self.assertEqual(p2["hashtags"][0], "DoubleCoverage")
        self.assertNotIn("uefn", p2["hashtags"])

    def test_spec_minimo_usa_compose(self):
        frase = "He was called the fat kid at the gym . Then he knocked out a champion ."
        words = [{"w": w, "s": k * 0.5, "e": k * 0.5 + 0.4} for k, w in enumerate(frase.split())]
        spec = {"id": "C01", "segments": [[0.0, 8.0]], "hook": ["FAT KID", "KNOCKOUT"]}
        p = self._seed(spec, words=words)
        self.assertEqual(validar.validate_post(p), [])
        self.assertEqual(erros(post.validate(p, POLICY)), [])
        self.assertTrue(p["titulo"])
        self.assertIn("#DoubleCoverage", p["descricao_yt"].splitlines()[-1])
        self.assertTrue(p["legenda_curta"].startswith(p["titulo"]))
        self.assertEqual(p["campanha"], "david-benavidez")           # vem da política (o spec não tem campaign)

    def test_tags_acima_de_500_sao_podadas(self):
        spec = {**spec_c08(), "keywords": [("kw%02d " % i) * 8 for i in range(25)]}
        p = self._seed(spec)
        self.assertLessEqual(len(", ".join(p["tags_yt"])), 500)
        self.assertEqual(validar.validate_post(p), [])


class Stale(unittest.TestCase):
    def _post(self, spec):
        return post.seed(spec, POLICY, words=[], creditos=[], base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "0" * 40},
                         agora=AGORA, recipe={})

    def test_projecao_ignora_receita_e_arredonda_trechos(self):
        spec = spec_c08()
        h = post.texto_sha1(spec)
        self.assertEqual(h, post.texto_sha1({**spec, "recipe": "podcasts/outra", "cameras": [[1, 2, 3]]}))
        # dentro do mesmo inteiro arredondado (borda de .5 vira outro inteiro: fragilidade conhecida, ver progresso.md)
        a = {**spec, "segments": [[10.2, 20.4]]}
        self.assertEqual(post.texto_sha1(a), post.texto_sha1({**spec, "segments": [[10.3, 20.3]]}))
        self.assertNotEqual(h, post.texto_sha1({**spec, "segments": [[a + 2, b] for a, b in spec["segments"]]}))
        self.assertNotEqual(h, post.texto_sha1({**spec, "title": "Outro"}))

    def test_sem_mudanca(self):
        spec = spec_c08()
        self.assertEqual(post.stale(self._post(spec), spec), [])
        self.assertEqual(post.stale(self._post(spec), {**spec, "recipe": "podcasts/outra"}), [])

    def test_titulo_mudou_e_erro_citando_o_campo(self):
        spec = spec_c08()
        fs = post.stale(self._post(spec), {**spec, "title": "Novo título"})
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "post_stale")])
        self.assertIn("title", fs[0]["msg"])

    def test_so_trechos_com_spec_base_e_aviso(self):
        spec = spec_c08()
        novo = {**spec, "segments": [[a + 2, b] for a, b in spec["segments"]]}
        fs = post.stale(self._post(spec), novo, spec_base=spec)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("AVISO", "post_stale_trechos")])

    def test_spec_base_com_texto_e_trechos_e_erro(self):
        spec = spec_c08()
        novo = {**spec, "title": "N", "segments": [[a + 2, b] for a, b in spec["segments"]]}
        fs = post.stale(self._post(spec), novo, spec_base=spec)
        self.assertEqual(codigos(fs), ["post_stale"])
        self.assertIn("title", fs[0]["msg"])

    def test_sem_spec_base_e_mudanca_indeterminada_e_erro_conservador(self):
        spec = spec_c08()
        novo = {**spec, "segments": [[a + 2, b] for a, b in spec["segments"]]}
        fs = post.stale(self._post(spec), novo)
        self.assertEqual(codigos(fs), ["post_stale"])
        self.assertIn("indeterminado", fs[0]["msg"])


class NaoTemChamadorDeProducao(unittest.TestCase):
    """G1.5: as funções novas ficam sem chamador de produção na F1 (e `make_md` segue vivo)."""
    NOVOS = re.compile(r"\bpost\.(render_md|seed|efetivo|stale|cabecalho_ok|conteudo_sha1|texto_sha1|validate|LIMITES|TEXTO_KEYS)\b"
                       r"|\bvalidate_post\b|\benglish_findings\b")

    def test_so_testes_e_os_proprios_modulos(self):
        app = Path(__file__).resolve().parents[1]
        dono = {"post.py", "validar.py", "compliance.py"}
        achados = []
        for p in app.rglob("*.py"):
            if "tests" in p.parts or "__pycache__" in p.parts or p.name in dono:
                continue
            for n, linha in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if self.NOVOS.search(linha):
                    achados.append(f"{p.relative_to(app)}:{n}")
        self.assertEqual(achados, [])

    def test_make_md_continua_existindo(self):
        self.assertTrue(hasattr(post, "make_md"))


if __name__ == "__main__":
    unittest.main()
