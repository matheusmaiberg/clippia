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
CHAVES_DE_TEXTO = ("title", "titles_alt", "hook", "cta_question", "caption_short", "description_yt", "keywords", "hashtags", "tags", "broll", "triggers")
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

    def test_modelo_fora_da_politica_reprova(self):
        p = exemplo()
        p["origem"]["modelo"] = "openai/gpt-4o"
        self.assertEqual(codigos(validar.validate_post(p)), ["schema_valor"])

    def test_modelo_nvidia_aceito(self):
        p = exemplo()
        p["origem"]["modelo"] = "nvidia/nemotron-3-super-120b-a12b"
        self.assertEqual(validar.validate_post(p), [])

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
        self.assertIn("_fontes/post.yaml", primeira)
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

    def test_clip_yaml_valida(self):
        # Layout novo: spec é clip.yaml — base.clip_json aceita yaml/yml (bug postsend × schema post/1)
        base = dict(self.BASE, clip_json="clip.yaml")
        p = post.seed(spec_c08(), POLICY, words=[], creditos=[], base=base, agora=AGORA, recipe={})
        self.assertEqual(validar.validate_post(p), [])
        self.assertEqual(erros(post.validate(p, POLICY)), [])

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
    """A1: `base.campos_sha1` diz QUAIS campos mudaram; `base.trechos` compara numericamente (tolerância 0,25 s)."""

    def _post(self, spec):
        return post.seed(spec, POLICY, words=[], creditos=[], base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "0" * 40},
                         agora=AGORA, recipe={})

    def _move(self, spec, d):
        return {**spec, "segments": [[a + d, b] for a, b in spec["segments"]]}

    def test_projecao_ignora_receita_cameras_e_trechos(self):
        spec = spec_c08()
        h = post.texto_sha1(spec)
        self.assertEqual(h, post.texto_sha1({**spec, "recipe": "podcasts/outra", "cameras": [[1, 2, 3]]}))
        self.assertEqual(h, post.texto_sha1(self._move(spec, 5)))                    # trechos não entram no hash de texto
        self.assertNotIn("segments", post.campos_sha1(spec))

    def test_cada_campo_de_texto_muda_o_hash_e_e_citado(self):
        """Mata M6 (TEXTO_KEYS sem hook/broll/triggers) e M28 (cta_question ignorado): TODA chave conta, e é citada pelo nome."""
        spec = spec_c08()
        self.assertEqual(set(post.TEXTO_KEYS), set(CHAVES_DE_TEXTO))                 # lista literal: um teste que lê a constante não pega a mutação
        for k in CHAVES_DE_TEXTO:
            with self.subTest(k):
                novo = {**spec, k: ["mudou"] if isinstance(spec.get(k), list) else "mudou"}
                self.assertNotEqual(post.texto_sha1(novo), post.texto_sha1(spec))
                fs = post.stale(self._post(spec), novo)
                self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "post_stale")])
                self.assertIn(k, fs[0]["msg"].split("campos:")[1].replace(" ", "").split(","))

    def test_campo_novo_que_nao_existia_tambem_acusa(self):
        spec = spec_c08()
        fs = post.stale(self._post(spec), {**spec, "titles_alt": ["x"]})
        self.assertIn("titles_alt", fs[0]["msg"])

    def test_forma_dos_campos_base(self):
        spec = spec_c08()
        b = self._post(spec)["base"]
        self.assertEqual(set(b["campos_sha1"]), {k for k in CHAVES_DE_TEXTO if k in spec})
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{12}", v) for v in b["campos_sha1"].values()))
        self.assertEqual(b["trechos"], [[round(a, 2), round(c, 2)] for a, c in spec["segments"]])
        self.assertEqual(validar.validate_post(self._post(spec)), [])

    def test_sem_mudanca(self):
        spec = spec_c08()
        self.assertEqual(post.stale(self._post(spec), spec), [])
        self.assertEqual(post.stale(self._post(spec), {**spec, "recipe": "podcasts/outra"}), [])

    def test_post_que_diverge_de_proposito_do_clip_nao_acusa(self):
        """O achado A1: créditos na descrição e título trocado pela IA NÃO são stale; stale compara o clip.json, não o texto do post."""
        spec = spec_c08()
        p = self._post(spec)
        p["titulo"] = "Titulo escolhido pela IA"
        p["descricao_yt"] += "\n\nCredits: Example"
        p["cta"]["pergunta"] = "Other question?"
        self.assertEqual(post.stale(p, spec), [])

    def test_titulo_mudou_e_erro_citando_so_o_campo(self):
        spec = spec_c08()
        fs = post.stale(self._post(spec), {**spec, "title": "Novo título"})
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "post_stale")])
        self.assertTrue(fs[0]["msg"].endswith("campos: title"), fs[0]["msg"])

    def test_g_stale_trechos_mais_de_025_e_so_aviso(self):
        spec = spec_c08()
        fs = post.stale(self._post(spec), self._move(spec, 0.3))
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("AVISO", "post_stale_trechos")])

    def test_ruido_de_trecho_ate_025_nao_acusa(self):
        spec = spec_c08()
        for d in (0.01, 0.1, 0.25, -0.25):
            with self.subTest(d):
                self.assertEqual(post.stale(self._post(spec), self._move(spec, d)), [])
        self.assertEqual(codigos(post.stale(self._post(spec), self._move(spec, 0.26)), "AVISO"), ["post_stale_trechos"])
        self.assertEqual(codigos(post.stale(self._post(spec), self._move(spec, -0.26)), "AVISO"), ["post_stale_trechos"])

    def test_fim_do_trecho_tambem_conta(self):
        spec = spec_c08()
        novo = {**spec, "segments": [[a, b + 1] for a, b in spec["segments"]]}
        self.assertEqual(codigos(post.stale(self._post(spec), novo), "AVISO"), ["post_stale_trechos"])

    def test_contagem_de_trechos_mudou(self):
        spec = spec_c08()
        for novo in ({**spec, "segments": spec["segments"][:-1]}, {**spec, "segments": spec["segments"] + [[1.0, 2.0]]}):
            self.assertEqual(codigos(post.stale(self._post(spec), novo), "AVISO"), ["post_stale_trechos"])

    def test_texto_e_trechos_juntos_dao_erro_e_aviso(self):
        spec = spec_c08()
        novo = {**self._move(spec, 2), "title": "N"}
        fs = post.stale(self._post(spec), novo)
        self.assertEqual(sorted((f["nivel"], f["codigo"]) for f in fs), [("AVISO", "post_stale_trechos"), ("ERRO", "post_stale")])

    def test_base_inconsistente_e_erro_conservador(self):
        spec = spec_c08()
        p = self._post(spec)
        p["base"]["texto_sha1"] = "0" * 40
        fs = post.stale(p, spec)
        self.assertEqual(codigos(fs), ["post_stale"])
        self.assertIn("inconsistente", fs[0]["msg"])


class Puras2(unittest.TestCase):
    def test_nao_muta_o_spec_nem_creditos_do_chamador(self):
        """Mata M14 (seed sem deepcopy dos créditos): o `post` devolvido não compartilha objetos com a entrada."""
        cr = [{"texto": "Example", "tipo": "foto"}]
        p = post.seed(spec_c08(), POLICY, words=[], creditos=cr, base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "0" * 40},
                      agora=AGORA, recipe={})
        p["creditos"][0]["texto"] = "alterado"
        self.assertEqual(cr, [{"texto": "Example", "tipo": "foto"}])

    def test_schema_e_lido_na_importacao_nao_na_chamada(self):
        """A2: com o cache do loader limpo, `validate_post` não abre arquivo (o schema já está na memória)."""
        validar._schema.cache_clear()
        p = exemplo()

        def proibido(*a, **k):
            raise AssertionError("I/O em função pura")
        with mock.patch.object(builtins, "open", proibido), mock.patch.object(io, "open", proibido):
            self.assertEqual(validar.validate_post(p), [])


class TextoDeUmaLinha(unittest.TestCase):
    """M1/M2: nada do post.json quebra a linha, o título ou o comentário do cabeçalho do post.md."""

    def _com(self, mut):
        p = exemplo()
        mut(p)
        return p

    def test_schema_barra_quebra_de_linha_onde_o_campo_e_uma_linha(self):
        casos = {
            "titulo": lambda p: p.update(titulo="L1\n## Fake"),
            "titulo_cr": lambda p: p.update(titulo="L1\rL2"),
            "titulo_com_lf_final": lambda p: p.update(titulo="ok\n"),
            "titulos_alt": lambda p: p.update(titulos_alt=["a\nb"]),
            "credito": lambda p: p["creditos"][0].update(texto="a\n## Injected"),
            "licenca": lambda p: p["creditos"][0].update(licenca="a\nb"),
            "yt_titulo": lambda p: p["plataformas"]["youtube"].update(titulo="a\nb"),
            "campanha": lambda p: p.update(campanha="x --> <img src=x> <!--"),
            "campanha_maiuscula": lambda p: p.update(campanha="Camp"),
            "campanha_vazia": lambda p: p.update(campanha=""),
            "campanha_com_lf_final": lambda p: p.update(campanha="ok\n"),
        }
        for nome, mut in casos.items():
            with self.subTest(nome):
                self.assertIn("schema_valor", codigos(validar.validate_post(self._com(mut))))

    def test_cr_em_qualquer_string_e_erro(self):
        """Mata M2 do revisor: `\\r` no descricao_yt/legenda/checklist/override iria cru para o md."""
        casos = {"$.descricao_yt": lambda p: p.update(descricao_yt=p["descricao_yt"].replace("\n", "\r\n")),
                 "$.legenda_curta": lambda p: p.update(legenda_curta=p["legenda_curta"] + "\r"),
                 "$.checklist[0]": lambda p: p.update(checklist=["- [ ] a\r"]),
                 "$.plataformas.x.texto": lambda p: p["plataformas"]["x"].update(texto="#DoubleCoverage a\rb")}
        for caminho, mut in casos.items():
            with self.subTest(caminho):
                fs = [f for f in post.validate(self._com(mut), POLICY) if f["codigo"] == "caractere_cr"]
                self.assertEqual([f["caminho"] for f in fs], [caminho])

    def test_render_neutraliza_o_que_o_schema_nao_restringe(self):
        p = self._com(lambda p: p.update(checklist=["- [ ] ok", "<b>raw</b>", "# virou titulo", "```\nfora da cerca", "a\n## Injected"]))
        md = post.render_md(p)
        sec = md.split("## Antes de postar\n")[1].split("\n")
        self.assertNotIn("<b>", md)
        self.assertEqual(sec[0], "- [ ] ok")
        self.assertTrue(all(not l.startswith(("#", "```")) for l in sec[1:]), sec)
        self.assertEqual([l for l in md.split("\n") if l.startswith("## ")].count("## Antes de postar"), 1)
        self.assertNotIn("\n## Injected", md)

    def test_render_de_post_nao_validado_nao_injeta(self):
        """Defesa em profundidade: mesmo sem passar pelo schema, nada vira título/seção/HTML/fim de comentário."""
        p = self._com(lambda p: p.update(titulo="L1\n## Fake section\n<script>x</script>", campanha="x --> <img src=x> <!--",
                                         titulos_alt=["```\n# x"]))
        p["creditos"][0].update(texto="foo\n## Injected", licenca="a\n- [x] done")
        md = post.render_md(p)
        linhas = md.split("\n")
        self.assertEqual(linhas[0].count("-->"), 1)
        self.assertTrue(linhas[0].endswith("-->"))
        self.assertNotIn("<img", linhas[0])
        fora = re.sub(r"^(`{3,})\n.*?\n\1$", "", md, flags=re.S | re.M).split("\n")          # o texto DENTRO das cercas é cru de propósito (WYSIWYG)
        self.assertNotIn("<script>", "\n".join(fora))
        self.assertFalse(any(l.startswith("## Fake") or l.startswith("## Injected") or l.startswith("- [x]") for l in fora))
        self.assertTrue(linhas[1].startswith("# C08 · L1 "))
        self.assertEqual(sum(l.startswith("# ") for l in fora), 1)

    def test_render_nao_altera_texto_valido(self):
        """O golden já prova; aqui: o texto bom do checklist e dos créditos passa idêntico."""
        md = post.render_md(exemplo())
        for t in exemplo()["checklist"]:
            self.assertIn("\n" + t + "\n", md)


class HashtagObrigatoria(unittest.TestCase):
    """M3: a hashtag da campanha vale em CADA texto postado, não só no X."""
    ONDE = {
        "youtube": ("$.plataformas.youtube.descricao", lambda p, t: p["plataformas"]["youtube"].update(descricao=t)),
        "instagram": ("$.plataformas.instagram.legenda", lambda p, t: p["plataformas"].update(instagram={"legenda": t})),
        "tiktok": ("$.plataformas.tiktok.legenda", lambda p, t: p["plataformas"].update(tiktok={"legenda": t})),
        "x": ("$.plataformas.x.texto", lambda p, t: p["plataformas"]["x"].update(texto=t)),
    }

    def _fs(self, plataforma, texto):
        p = exemplo()
        self.ONDE[plataforma][1](p, texto)
        if plataforma == "youtube":
            p["creditos"] = []
        return [f for f in post.validate(p, POLICY) if f["codigo"] == "hashtag_obrigatoria"]

    def test_ausente_em_cada_plataforma(self):
        for pl, (caminho, _) in self.ONDE.items():
            with self.subTest(pl):
                fs = self._fs(pl, "Benavidez knocked out a champion #boxing")
                self.assertEqual([f["caminho"] for f in fs], [caminho])

    def test_presente_em_cada_plataforma(self):
        for pl in self.ONDE:
            with self.subTest(pl):
                self.assertEqual(self._fs(pl, "Benavidez knocked out a champion #doublecoverage #boxing"), [])

    def test_falsos_acertos_nao_contam_em_nenhuma_plataforma(self):
        ruins = ["#DoubleCoverage_2024 go", "#DoubleCoverageNow go", "https://x.com/#DoubleCoverage", "a/#DoubleCoverage", "##DoubleCoverage",
                 "#DoubleCoverageé", "#Double​Coverage"]
        for pl in self.ONDE:
            for txt in ruins:
                with self.subTest(f"{pl}: {txt!r}"):
                    self.assertEqual(len(self._fs(pl, txt)), 1)

    def test_pontuacao_e_fim_de_texto_contam(self):
        for txt in ("go #DoubleCoverage.", "(#DoubleCoverage)", "#DoubleCoverage, #boxing", "x\n#DoubleCoverage", "#DoubleCoverage"):
            with self.subTest(txt):
                self.assertEqual(self._fs("instagram", txt), [])

    def test_array_hashtags_ignora_caixa(self):
        """Mata M19 do revisor: `doublecoverage` no array vale (a caixa do array não importa)."""
        p = exemplo()
        p["hashtags"] = ["doublecoverage", "boxing", "Benavidez"]
        self.assertEqual([f for f in post.validate(p, POLICY) if f["codigo"] == "hashtag_obrigatoria"], [])
        p["hashtags"] = ["DoubleCoverageX", "boxing", "Benavidez"]
        self.assertEqual([f["caminho"] for f in post.validate(p, POLICY) if f["codigo"] == "hashtag_obrigatoria"], ["$.hashtags"])


class MarcaBloqueada(unittest.TestCase):
    def _ok(self, mut, policy=POLICY):
        p = exemplo()
        mut(p)
        return post.validate(p, policy)

    def _cods(self, txt):
        return codigos(self._ok(lambda p: p.update(titulo=txt)))

    def test_variantes_da_marca(self):
        for txt in ("NIKE gym", "nike gym", "#NikeAir gym", "Nikes gym", "Nike's gym", "nike.com gym", "Ni​ke gym", "N‍ike gym",
                    "Ｎｉｋｅ gym", "Nіke gym", "Nikе gym", "Νike gym"):
            with self.subTest(txt):
                self.assertIn("marca_bloqueada", self._cods(txt))

    def test_palavras_parecidas_nao_acusam(self):
        for txt in ("Nikita gym", "Mike gym", "Nikesh gym", "Unikey gym", "Pike gym"):
            with self.subTest(txt):
                self.assertNotIn("marca_bloqueada", self._cods(txt))

    def test_marca_no_array_hashtags_e_na_licenca(self):
        fs = self._ok(lambda p: p.update(hashtags=["DoubleCoverage", "NikeAir", "boxing"]))
        self.assertEqual([f["caminho"] for f in fs if f["codigo"] == "marca_bloqueada"], ["$.hashtags[1]"])
        fs = self._ok(lambda p: p["creditos"][0].update(licenca="Nike partner"))
        self.assertEqual([f["caminho"] for f in fs if f["codigo"] == "marca_bloqueada"], ["$.creditos[0].licenca"])

    def test_marca_em_cada_campo_de_override(self):
        def mut(p):
            p["plataformas"]["youtube"].update(titulo="Nike a", descricao="Nike b #DoubleCoverage\nCredits: " + p["creditos"][0]["texto"], tags=["Nike"])
            p["plataformas"]["instagram"] = {"legenda": "Nike #DoubleCoverage"}
        achados = {f["caminho"] for f in self._ok(mut) if f["codigo"] == "marca_bloqueada"}
        self.assertEqual(achados, {"$.plataformas.youtube.titulo", "$.plataformas.youtube.descricao", "$.plataformas.youtube.tags[0]",
                                   "$.plataformas.instagram.legenda"})

    def test_sem_marca_na_campanha_nada_acusa(self):
        self.assertNotIn("marca_bloqueada", codigos(self._ok(lambda p: p.update(titulo="NIKE #NikeAir"), SEM_BASE)))

    def test_homoglifo_e_erro_mesmo_fora_de_marca(self):
        """Letra cirílica/grega dentro de palavra latina = ERRO `homoglifo` (não só AVISO nao_ingles)."""
        for txt in ("Bоxing story", "Benavіdez story", "Ρro fight"):
            with self.subTest(txt):
                self.assertIn("homoglifo", self._cods(txt))
        self.assertNotIn("homoglifo", self._cods("Café fight"))                   # acento latino não é homóglifo
        self.assertNotIn("homoglifo", self._cods("Бокс fight"))     # palavra TODA cirílica: japones/nao_ingles cuidam


class IaNoTexto(unittest.TestCase):
    """M5: has_ai_term com lista de termos + NFKC; e o validate olha todos os campos."""

    def test_casos_que_acusam(self):
        for txt in ("A.I. story", "a story by A.I.", "AI-made", "#AIart", "OpenAI fight", "openai fight", "GPT4 fight", "gpt-4 fight", "GPT fight",
                    "made with ChatGPT", "Claude wrote it", "BoxingAI", "ＡＩ story", "A​I story", "A.I story", "generated clip",
                    "Midjourney art", "deepfake clip", "IA gerada"):
            with self.subTest(txt):
                self.assertTrue(compliance.has_ai_term(txt), txt)

    def test_casos_que_nao_acusam(self):
        for txt in ("Claude Shannon invented it", "claude e. shannon", "Claude E. Shannon", "Said no", "Aid fight", "main event", "Aiden Hall",
                    "#Aiden", "Kauai", "HAWAII", "again", "paid", "IAm the champ", "Gptx", "artificially"):
            with self.subTest(txt):
                self.assertFalse(compliance.has_ai_term(txt), txt)

    def test_claude_sozinho_ainda_acusa(self):
        self.assertTrue(compliance.has_ai_term("Claude is an assistant"))
        self.assertTrue(compliance.has_ai_term("Claude Monet used it"))        # só Shannon é exceção

    def test_validate_olha_todos_os_textos(self):
        """Mata M5 do revisor (menciona_ia só no título): o termo em CADA campo vira ERRO naquele caminho."""
        casos = {
            "$.titulo": lambda p: p.update(titulo="AI generated fight"),
            "$.legenda_curta": lambda p: p.update(legenda_curta=p["legenda_curta"] + " made by AI"),
            "$.descricao_yt": lambda p: p.update(descricao_yt=p["descricao_yt"] + "\nmade by AI"),
            "$.cta.pergunta": lambda p: p["cta"].update(pergunta="Is AI the future?"),
            "$.titulos_alt[0]": lambda p: p.update(titulos_alt=["AI fight"]),
            "$.tags_yt[0]": lambda p: p.update(tags_yt=["AI boxing"]),
            "$.hashtags[1]": lambda p: p.update(hashtags=["DoubleCoverage", "AIart", "boxing"]),
            "$.creditos[0].licenca": lambda p: p["creditos"][0].update(licenca="made by AI"),
            "$.creditos[0].texto": lambda p: p["creditos"][0].update(texto="AI footage"),
            "$.plataformas.youtube.titulo": lambda p: p["plataformas"]["youtube"].update(titulo="AI fight"),
            "$.plataformas.youtube.descricao": lambda p: p["plataformas"]["youtube"].update(descricao="AI. #DoubleCoverage"),
            "$.plataformas.youtube.tags[0]": lambda p: p["plataformas"]["youtube"].update(tags=["AI"]),
            "$.plataformas.instagram.legenda": lambda p: p["plataformas"].update(instagram={"legenda": "AI #DoubleCoverage"}),
            "$.plataformas.tiktok.legenda": lambda p: p["plataformas"].update(tiktok={"legenda": "AI #DoubleCoverage"}),
            "$.plataformas.x.texto": lambda p: p["plataformas"]["x"].update(texto="AI #DoubleCoverage"),
        }
        for caminho, mut in casos.items():
            with self.subTest(caminho):
                p = exemplo()
                mut(p)
                fs = [f for f in post.validate(p, POLICY) if f["codigo"] == "menciona_ia"]
                self.assertIn(caminho, [f["caminho"] for f in fs])

    def test_shannon_na_campanha_shannon_nao_e_erro(self):
        p = exemplo()
        p["titulo"] = "Claude Shannon and the bit"
        self.assertNotIn("menciona_ia", codigos(post.validate(p, POLICY)))


class IdiomaCjk(unittest.TestCase):
    def test_cjk_em_todas_as_formas_e_erro(self):
        for txt in ("ｶﾀｶﾅ", "㐀", "한국어", "。", "、", "・", "あ", "カ", "中", "ᄀ"):
            with self.subTest(txt):
                fs = compliance.english_findings("t", "Boxing " + txt)
                self.assertIn(("ERRO", "japones"), [(f["nivel"], f["codigo"]) for f in fs])

    def test_acento_combinante_e_visto_e_so_aviso(self):
        fs = compliance.english_findings("t", "Café fight")
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("AVISO", "nao_ingles")])

    def test_ascii_e_largura_cheia_latina_nao_sao_cjk(self):
        self.assertEqual([f["codigo"] for f in compliance.english_findings("t", "Boxing Ａ fight")], ["nao_ingles"])


class LimitesDePlataforma(unittest.TestCase):
    def _p(self, mut):
        p = exemplo()
        mut(p)
        return post.validate(p, POLICY)

    def test_x_peso_emoji_url_e_ascii(self):
        self.assertEqual(post.x_peso("abc"), 3)
        self.assertEqual(post.x_peso("\U0001F94A"), 2)
        self.assertEqual(post.x_peso("café"), 4)
        self.assertEqual(post.x_peso("https://example.com/" + "a" * 200), 23)
        self.assertEqual(post.x_peso("go https://a.co/x and http://b.co"), 3 + 23 + 5 + 23)
        self.assertEqual(post.x_peso("中文"), 4)

    def test_x_280_conta_peso_nao_caracteres(self):
        base = "#DoubleCoverage "                                  # 16
        ok = self._p(lambda p: p["plataformas"]["x"].update(texto=base + "\U0001F94A" * 132))        # 16 + 264 = 280
        self.assertNotIn("x_280", codigos(ok))
        ruim = self._p(lambda p: p["plataformas"]["x"].update(texto=base + "\U0001F94A" * 133))      # 282
        self.assertIn("x_280", codigos(ruim))

    def test_x_280_url_longa_vale_23(self):
        txt = "#DoubleCoverage https://example.com/" + "a" * 100 + " " + "b" * 240            # 400+ caracteres, peso 16+23+1+240 = 280
        self.assertNotIn("x_280", codigos(self._p(lambda p: p["plataformas"]["x"].update(texto=txt))))
        self.assertIn("x_280", codigos(self._p(lambda p: p["plataformas"]["x"].update(texto=txt + "b"))))

    def test_x_fallback_para_legenda_curta_tambem_pesa(self):
        def mut(p):
            del p["plataformas"]["x"]
            p["legenda_curta"] = "#DoubleCoverage " + "\U0001F94A" * 140
        self.assertIn("x_280", codigos(self._p(mut)))

    def test_tags_yt_borda_de_500_com_separador_e_aspas(self):
        def com(tags):
            return lambda p: p.update(tags_yt=tags)
        sem_espaco = ["a" * 100] * 4 + ["a" * 92]                  # ", " => 492 + 8 = 500
        self.assertNotIn("tags_yt_500", codigos(self._p(com(sem_espaco))))
        self.assertIn("tags_yt_500", codigos(self._p(com(["a" * 100] * 4 + ["a" * 93]))))     # 501 (com "," seria 497: mata M20)
        # com espaço: cada tag ganha 2 (aspas do YouTube)
        com_espaco = ["a b" * 33 + "a"] * 4                          # 100 chars cada, 4 tags: 400 + 6 + 8 = 414
        self.assertEqual(post.tags_len(com_espaco), 414)
        self.assertNotIn("tags_yt_500", codigos(self._p(com(com_espaco))))
        self.assertEqual(post.tags_len(["a b"] * 5), 5 * 3 + 4 * 2 + 5 * 2)
        # só as aspas estouram: 5 x 98 + 4 x 2 = 498 sem aspas, 508 com
        aspas = ["ab " * 32 + "ab"] * 5
        self.assertEqual(len(", ".join(aspas)), 498)
        self.assertIn("tags_yt_500", codigos(self._p(com(aspas))))

    def test_seed_poda_tags_pela_mesma_conta(self):
        spec = {**spec_c08(), "keywords": ["word " + ("k%02d" % i) * 8 for i in range(25)]}
        p = post.seed(spec, POLICY, words=[], creditos=[], base={"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "0" * 40},
                      agora=AGORA, recipe={})
        self.assertLessEqual(post.tags_len(p["tags_yt"]), 500)
        self.assertEqual(codigos(self._p(lambda q: q.update(tags_yt=p["tags_yt"]))).count("tags_yt_500"), 0)

    def test_hashtags_ig_nao_conta_hash_de_url_nem_csharp(self):
        def mut(p):
            p["plataformas"]["instagram"] = {"legenda": "#DoubleCoverage C# " + "https://x.com/#a " * 40 + "a#b &#39;"}
        self.assertNotIn("hashtags_ig_30", codigos(self._p(mut)))
        def mut2(p):
            p["plataformas"]["instagram"] = {"legenda": "#DoubleCoverage " + " ".join(f"#t{i}" for i in range(30))}
        self.assertIn("hashtags_ig_30", codigos(self._p(mut2)))
        def mut3(p):
            p["plataformas"]["instagram"] = {"legenda": "#DoubleCoverage " + " ".join(f"#t{i}" for i in range(29))}
        self.assertNotIn("hashtags_ig_30", codigos(self._p(mut3)))                       # 30 exatos passam

    def test_youtube_nao_aceita_angulares(self):
        fs = self._p(lambda p: p.update(titulo="A > B fight"))
        self.assertEqual([f["caminho"] for f in fs if f["codigo"] == "yt_caractere_proibido"], ["$.titulo"])
        fs = self._p(lambda p: p.update(descricao_yt=p["descricao_yt"] + " <b>"))
        self.assertEqual([f["caminho"] for f in fs if f["codigo"] == "yt_caractere_proibido"], ["$.descricao_yt"])
        fs = self._p(lambda p: p["plataformas"]["youtube"].update(titulo="a<b"))
        self.assertEqual([f["caminho"] for f in fs if f["codigo"] == "yt_caractere_proibido"], ["$.plataformas.youtube.titulo"])
        self.assertNotIn("yt_caractere_proibido", codigos(self._p(lambda p: p["plataformas"]["x"].update(texto="#DoubleCoverage a > b"))))

    def test_capa_nan_e_inf_sao_erro(self):
        for v in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(v):
                p = exemplo()
                p["capa"]["t_s"] = v
                self.assertIn("schema_valor", codigos(validar.validate_post(p)))
        self.assertEqual(validar.validate_post(exemplo()), [])


class CasaLegenda(unittest.TestCase):
    def _av(self, mut):
        p = exemplo()
        mut(p)
        return [f for f in post.validate(p, POLICY) if f["codigo"] == "casa_legenda"]

    def test_limite_de_150_sem_hashtags(self):
        """Mata M2 (150->1000)."""
        self.assertEqual(self._av(lambda p: p.update(legenda_curta="a" * 150 + " #DoubleCoverage")), [])
        fs = self._av(lambda p: p.update(legenda_curta="a" * 151 + " #DoubleCoverage"))
        self.assertEqual([(f["nivel"], f["caminho"]) for f in fs], [("AVISO", "$.legenda_curta")])

    def test_hashtags_nao_contam(self):
        """Mata M9 (casa_legenda sem tirar hashtags)."""
        self.assertEqual(self._av(lambda p: p.update(legenda_curta="a" * 100 + " " + " ".join(f"#tag{i}" for i in range(20)) + " #DoubleCoverage")), [])

    def test_override_do_instagram_tambem(self):
        fs = self._av(lambda p: p["plataformas"].update(instagram={"legenda": "b" * 200 + " #DoubleCoverage"}))
        self.assertEqual([f["caminho"] for f in fs], ["$.plataformas.instagram.legenda"])


class EscopoDasRegras(unittest.TestCase):
    """Mutações do revisor M8/M11/M12: overrides valem, crédito vai na descrição EFETIVA, visibilidade vem do JSON."""

    def test_credito_procurado_na_descricao_efetiva(self):
        p = exemplo()
        p["plataformas"]["youtube"]["descricao"] = "Sem credito #DoubleCoverage"
        self.assertIn("credito_ausente", codigos(post.validate(p, POLICY)))                 # a base tem; o que vai ao ar não
        q = exemplo()
        cr = q["creditos"][0]["texto"]
        q["descricao_yt"] = "Sem credito #DoubleCoverage"
        q["plataformas"]["youtube"]["descricao"] = f"Com credito {cr} #DoubleCoverage"
        self.assertNotIn("credito_ausente", codigos(post.validate(q, POLICY)))              # a base não tem; o que vai ao ar sim

    def test_visibilidade_do_json_vai_ao_md(self):
        for v in ("public", "unlisted", "private"):
            p = exemplo()
            p["plataformas"]["youtube"]["visibilidade"] = v
            self.assertIn(f"\nVisibilidade: {v}\n", post.render_md(p))
        p = exemplo()
        p["plataformas"] = {}
        self.assertIn("\nVisibilidade: private\n", post.render_md(p))

    def test_ia_e_marca_em_override_de_plataforma(self):
        """Mata M8 (_textos ignora overrides): override do TikTok com marca e IA é achado; a base limpa não esconde."""
        p = exemplo()
        p["plataformas"]["tiktok"] = {"legenda": "Nike AI #DoubleCoverage"}
        fs = post.validate(p, POLICY)
        self.assertIn(("$.plataformas.tiktok.legenda", "menciona_ia"), [(f["caminho"], f["codigo"]) for f in fs])
        self.assertIn(("$.plataformas.tiktok.legenda", "marca_bloqueada"), [(f["caminho"], f["codigo"]) for f in fs])

    def test_marca_nao_diferencia_caixa(self):
        """Mata M4 (regex de marca sem re.I)."""
        p = exemplo()
        p["titulo"] = "NIKE fight"
        self.assertIn("marca_bloqueada", codigos(post.validate(p, POLICY)))


class NaoTemChamadorDeProducao(unittest.TestCase):
    """G1.5: as funções novas ficam sem chamador de produção na F1 (e `make_md` segue vivo)."""
    NOVOS = re.compile(r"\bpost\.(render_md|seed|efetivo|stale|cabecalho_ok|conteudo_sha1|texto_sha1|validate|LIMITES|TEXTO_KEYS)\b"
                       r"|\bvalidate_post\b|\benglish_findings\b")

    def test_so_testes_e_os_proprios_modulos(self):
        app = Path(__file__).resolve().parents[1]
        dono = {"post.py", "validar.py", "compliance.py", "post_io.py", "postpack.py"}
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
