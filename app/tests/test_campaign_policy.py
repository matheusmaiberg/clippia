"""Caracterização dos defaults atuais de campanha, antes de trocá-los por policy.

Estes testes documentam o comportamento que queremos MUDAR; cada mudança posterior
atualiza o teste correspondente no mesmo commit. Nenhum teste depende de rede, ffmpeg,
Whisper, OpenRouter ou de campanha local específica.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import settings, sources  # noqa: E402
from core.policy import FilePolicy  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.edit import post, preflight as edit_preflight, render as edit_render  # noqa: E402
from factories.moments.cli import resolve_t_min  # noqa: E402


RECIPE = {"speed": 1.0, "post": {"base_tags": ["DoubleCoverage", "fortnite"], "title_max": 100}}
SPEC = {"id": "C01", "nome": "teste", "title": "Test title", "hook": [], "tags": ["fortnite"], "segments": [(0.0, 10.0)]}


class Characterization(unittest.TestCase):
    def test_hashtags_herdam_base_tags_da_receita(self):
        # Sem vazamento de DoubleCoverage de outra campanha
        self.assertEqual(post.hashtags(SPEC, RECIPE), "#fortnite")

    def test_checklist_tem_regras_do_double_coverage(self):
        md = post.make_md(SPEC, RECIPE, "split", 10.0, [(0.0, 10.0)])
        self.assertNotIn("`#DoubleCoverage` na legenda", md)


class FilePolicyTests(unittest.TestCase):
    def test_le_config_regras_e_faixas(self):
        # Fallback legado: arquivos na raiz da campanha ainda são lidos.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text(json.dumps({
                "t_min": 0, "hashtags_base": ["fortnitecreative", "uefn"],
                "marca_dagua": "nenhuma", "falantes": ["EMIRU", "EXTRAEMILY"],
                "checklist": ["- [ ] English only"],
                "fontes": {"emiru_20042s": "bruto/emiru.mp4"},
            }), encoding="utf-8")
            (root / "REGRAS.md").write_text("# Regras", encoding="utf-8")
            (root / "exclusoes.json").write_text(json.dumps({
                "schema": "exclusoes/1", "ranges": [{"start": 10, "end": 20, "motivo": "teste"}]}), encoding="utf-8")
            p = FilePolicy().load(Campaign(root=root))
        self.assertEqual(p.t_min, 0.0)
        self.assertEqual(p.hashtags_base, ("fortnitecreative", "uefn"))
        self.assertEqual(p.marca_dagua, "nenhuma")
        self.assertEqual(p.falantes, ("EMIRU", "EXTRAEMILY"))
        self.assertEqual(p.checklist, ("- [ ] English only",))
        self.assertEqual(p.fonte("emiru_20042s"), "bruto/emiru.mp4")
        self.assertEqual(p.regras_text, "# Regras")
        self.assertTrue(p.bloqueia(15, 16))
        self.assertFalse(p.bloqueia(25, 26))
        self.assertEqual(len(p.fontes_sha1), 3)

    def test_novo_layout_documentos_interno_e_bruto(self):
        nomes = settings.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / nomes.paths.pastas["documentos"]).mkdir(parents=True)
            (root / nomes.paths.interno).mkdir()
            (root / nomes.paths.pastas["bruto"]).mkdir()
            c = Campaign(root=root)
            c.documento(nomes.naming.documentos["regras"]).write_text("# Regras novas", encoding="utf-8")
            c.config("campanha.json").write_text(json.dumps({
                "t_min": 2.5, "hashtags_base": ["uefn"], "falantes": ["EMIRU"],
                "marca_dagua": "nenhuma", "checklist": ["- [ ] English only"],
            }), encoding="utf-8")
            c.config("exclusoes.json").write_text(json.dumps({
                "schema": "exclusoes/1", "ranges": [{"start": 3, "end": 4, "motivo": "x"}]}), encoding="utf-8")
            c.documento(nomes.naming.documentos["fontes"]).write_text(
                "fontes:\n"
                "  live-a:\n"
                f"    arquivo: {nomes.naming.fontes['download']}\n"
                "    offset_s: 12.5\n"
                "    tipo: download\n", encoding="utf-8")
            self.assertEqual(c.documento(nomes.naming.documentos["regras"]),
                             root / nomes.paths.pastas["documentos"] / nomes.naming.documentos["regras"])
            self.assertEqual(c.bruto, root / nomes.paths.pastas["bruto"])
            p = FilePolicy().load(c)
        self.assertEqual(p.regras_text, "# Regras novas")
        self.assertEqual(p.t_min, 2.5)
        self.assertEqual(p.hashtags_base, ("uefn",))
        self.assertEqual(p.marca_dagua, "nenhuma")
        self.assertEqual(p.fonte("live-a"), f"{nomes.paths.pastas['bruto']}/{nomes.naming.fontes['download']}")
        self.assertEqual(p.fontes_offset_s, (("live-a", 12.5),))
        self.assertEqual(p.offset("live-a"), 12.5)
        self.assertTrue(p.bloqueia(3.5, 3.8))
        self.assertEqual(len(p.fontes_sha1), 4)

    def test_defaults_sem_arquivo_preservam_legado(self):
        with tempfile.TemporaryDirectory() as td:
            p = FilePolicy().load(Campaign(root=Path(td)))
        self.assertEqual(p.t_min, 0.0)
        self.assertEqual(p.marca_dagua, "arquivo")
        self.assertEqual(p.hashtags_base, ())
        self.assertEqual(p.falantes, ())
        self.assertEqual(p.checklist, ())
        self.assertEqual(p.exclusoes, ())
        self.assertEqual(p.fontes_sha1, ())


class CaptionPorPlataformaTests(unittest.TestCase):
    """Item 1: `clip.caption_by_platform` (mapa plataforma->template) + `description_yt_tpl`."""

    def _policy(self, bloco):
        from core.policy import CampaignPolicy, clip_template_de
        return CampaignPolicy(name="guillaume-dulude", clip_template=clip_template_de({"clip": bloco}))

    def test_mapa_resolve_por_plataforma_e_cai_para_generico(self):
        from core.policy import clip_template_de
        tpl = clip_template_de({"clip": {
            "caption_tpl": "{hook} generico.",
            "caption_by_platform": {
                "Instagram": "{hook} Follow @guillaume.dulude for more.",
                "tiktok": "{hook} Follow @dr.guillaume.dulude for more.",
                "": "ignorar", "x": 123, "youtube": "  ",
            },
            "description_yt_tpl": "{hook} Descricao YT @DrGuillaumeDulude.",
        }})
        self.assertEqual(tpl.caption_map(), {
            "instagram": "{hook} Follow @guillaume.dulude for more.",
            "tiktok": "{hook} Follow @dr.guillaume.dulude for more.",
        })
        spec = {"hook": ["Finding anyone?"], "title": "T"}
        self.assertEqual(tpl.caption_for(spec, "instagram"),
                         "Finding anyone? Follow @guillaume.dulude for more.")
        self.assertEqual(tpl.caption_for(spec, "tiktok"),
                         "Finding anyone? Follow @dr.guillaume.dulude for more.")
        # Facebook sem chave declarada: cai para o genérico.
        self.assertEqual(tpl.caption_for(spec, "facebook"), "Finding anyone? generico.")
        self.assertEqual(tpl.description_yt_for(spec), "Finding anyone? Descricao YT @DrGuillaumeDulude.")

    def test_aplicar_preenche_descricao_do_molde_e_respeita_explicito(self):
        p = self._policy({
            "caption_tpl": "{hook} generico.",
            "description_yt_tpl": "{hook} Descricao do molde.",
        })
        spec = {"hook": ["L1"], "title": "T"}
        aplicados = p.clip_template.aplicar(spec)
        self.assertEqual(spec["description_yt"], "L1 Descricao do molde.")
        self.assertIn("description_yt", aplicados)
        # Explícito do autor vence os dois moldes.
        spec2 = {"hook": ["L1"], "caption_short": "do autor", "description_yt": "descrita pelo autor"}
        self.assertEqual(p.clip_template.aplicar(spec2), [])
        self.assertEqual(spec2["description_yt"], "descrita pelo autor")

    def test_seed_grava_caption_por_plataforma_e_facebook_usa_base(self):
        p = self._policy({
            "caption_tpl": "{hook} Dr. Guillaume Dulude explains it. Follow for more.",
            "caption_by_platform": {
                "instagram": "{hook} Dr. Guillaume Dulude (@guillaume.dulude) explains it. "
                             "Follow @guillaume.dulude for more psychology that actually helps.",
                "tiktok": "{hook} @dr.guillaume.dulude explains it. "
                          "Follow @dr.guillaume.dulude for more psychology that actually helps.",
            },
            "description_yt_tpl": "{hook} Follow @DrGuillaumeDulude for more.",
        })
        spec = {"id": "C09", "title": "Finding anyone?", "hook": ["Finding anyone?"],
                "segments": [(0.0, 10.0)], "keywords": ["psychology"]}
        out = post.seed(spec, p, words=[], creditos=[],
                        base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                        agora="2026-12-15T00:00:00", recipe={})
        self.assertEqual(post.efetivo(out, "instagram")["legenda"],
                         "Finding anyone? Dr. Guillaume Dulude (@guillaume.dulude) explains it. "
                         "Follow @guillaume.dulude for more psychology that actually helps.")
        self.assertEqual(post.efetivo(out, "tiktok")["legenda"],
                         "Finding anyone? @dr.guillaume.dulude explains it. "
                         "Follow @dr.guillaume.dulude for more psychology that actually helps.")
        # Sem chave declarada, facebook cai para a legenda base (genérica).
        self.assertNotIn("facebook", out["plataformas"])
        self.assertEqual(post.efetivo(out, "facebook")["legenda"], out["legenda_curta"])
        # Descrição do YouTube sai do molde quando o spec não a declara.
        self.assertEqual(out["descricao_yt"], "Finding anyone? Follow @DrGuillaumeDulude for more.")

    def test_campanha_sem_chave_nova_comporta_como_hoje(self):
        p = self._policy({"caption_tpl": "{hook} generico."})
        spec = {"id": "C09", "title": "T", "hook": ["L1"], "caption_short": "legenda do autor",
                "segments": [(0.0, 10.0)], "keywords": ["psychology"]}
        out = post.seed(spec, p, words=[], creditos=[],
                        base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                        agora="2026-12-15T00:00:00", recipe={})
        self.assertEqual(out["plataformas"], {"youtube": {"visibilidade": "private"}})
        self.assertEqual(post.efetivo(out, "instagram")["legenda"], "legenda do autor")
        self.assertEqual(post.efetivo(out, "tiktok")["legenda"], "legenda do autor")

    def test_caption_explicita_diferente_da_generica_vence_by_platform(self):
        # Revisor: autoral (IA/usuário) SEMPRE vence o template declarado ("Write your own caption").
        p = self._policy({
            "caption_tpl": "{hook} generico.",
            "caption_by_platform": {
                "instagram": "{hook} Follow @guillaume.dulude for more.",
                "tiktok": "{hook} Follow @dr.guillaume.dulude for more.",
            },
        })
        spec = {"id": "C09", "title": "T", "hook": ["L1"], "caption_short": "AUTORAL explicita",
                "segments": [(0.0, 10.0)], "keywords": ["psychology"]}
        out = post.seed(spec, p, words=[], creditos=[],
                        base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                        agora="2026-12-15T00:00:00", recipe={})
        self.assertNotIn("instagram", out["plataformas"])
        self.assertNotIn("tiktok", out["plataformas"])
        self.assertEqual(post.efetivo(out, "instagram")["legenda"], "AUTORAL explicita")
        self.assertEqual(post.efetivo(out, "tiktok")["legenda"], "AUTORAL explicita")

    def test_caption_igual_a_generica_do_aplicar_perde_para_by_platform(self):
        # caption_short idêntica à genérica renderizada = veio do aplicar(); o template da plataforma vence.
        p = self._policy({
            "caption_tpl": "{hook} generico.",
            "caption_by_platform": {
                "instagram": "{hook} Follow @guillaume.dulude for more.",
                "tiktok": "{hook} Follow @dr.guillaume.dulude for more.",
            },
        })
        spec = {"id": "C09", "title": "T", "hook": ["L1"], "caption_short": "L1 generico.",
                "segments": [(0.0, 10.0)], "keywords": ["psychology"]}
        out = post.seed(spec, p, words=[], creditos=[],
                        base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                        agora="2026-12-15T00:00:00", recipe={})
        self.assertEqual(post.efetivo(out, "instagram")["legenda"], "L1 Follow @guillaume.dulude for more.")
        self.assertEqual(post.efetivo(out, "tiktok")["legenda"], "L1 Follow @dr.guillaume.dulude for more.")


class FindTMinTests(unittest.TestCase):
    def test_explicito_vence_e_sem_explicito_usa_campanha(self):
        p = SimpleNamespace(t_min=0.0)
        self.assertEqual(resolve_t_min(None, p), 0.0)
        self.assertEqual(resolve_t_min(434.0, p), 434.0)


class PostPolicyTests(unittest.TestCase):
    def test_hashtags_vem_da_policy(self):
        p = SimpleNamespace(hashtags_base=("fortnitecreative", "uefn"))
        self.assertEqual(post.hashtags(SPEC, RECIPE, policy=p), "#fortnitecreative #uefn")

    def test_handles_da_policy_entram_no_seed_sem_caption(self):
        # Rodada guillaume: seed sem caption_short gerava só o título (sem handle/CTA do brief).
        p = SimpleNamespace(hashtags_base=("uefn",), marcas_bloqueadas=(), checklist=(),
                            handles=("drguillaumedulude",), name="tmp")
        spec = {"id": "C01", "title": "Respect is a science", "segments": [(0.0, 10.0)], "keywords": ["respect"]}
        out = post.seed(spec, p, words=[], creditos=[],
                        base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                        agora="2026-12-15T00:00:00", recipe={})
        self.assertIn("Follow @drguillaumedulude for more", out["legenda_curta"])
        # Com caption_short do creator (sem ordem de CTA no brief), seed não mexe.
        spec2 = {**spec, "caption_short": "A quiet short."}
        out2 = post.seed(spec2, p, words=[], creditos=[],
                         base={"versao": "b", "clip_json": "clip.yaml", "clip_json_sha1": "0" * 40},
                         agora="2026-12-15T00:00:00", recipe={})
        self.assertEqual(out2["legenda_curta"], "A quiet short.")

    def test_make_md_so_seo_sem_checklist_nem_plataformas(self):
        # post.md = só o pacote SEO: hashtags da policy, sem checklist, sem seções por
        # plataforma (TikTok/Reels/X), sem cabeçalho técnico (duração/trechos) e sem CTA.
        p = SimpleNamespace(hashtags_base=("fortnitecreative", "uefn"), checklist=("- [ ] English only",))
        spec = {**SPEC, "cta_question": "Which line would you cross?"}
        md = post.make_md(spec, RECIPE, "split", 10.0, [(0.0, 10.0)], policy=p)
        self.assertIn("#fortnitecreative", md)
        self.assertNotIn("- [ ] English only", md)
        self.assertNotIn("#DoubleCoverage", md)
        self.assertNotIn("## TikTok", md)
        self.assertNotIn("## Instagram Reels", md)
        self.assertNotIn("## YouTube Shorts", md)
        self.assertNotIn("trechos da origem", md)
        self.assertNotIn("Which line would you cross?", md)

    def test_make_md_com_campos_seo_imprime_o_pacote(self):
        spec = {**SPEC, "caption_short": "Legenda curta aqui",
                "description_yt": "Descrição completa do vídeo.",
                "keywords": ["respect", "boundaries"], "hashtags": ["respect"]}
        md = post.make_md(spec, RECIPE, "split", 10.0, [(0.0, 10.0)])
        self.assertIn("## Pacote de postagem (SEO)", md)
        self.assertIn("Legenda curta aqui", md)
        self.assertIn("Descrição completa do vídeo.", md)
        self.assertIn("respect, boundaries", md)

    def test_make_md_spec_antigo_sem_seo_cai_pra_titulo_e_tags(self):
        # Sem description_yt/caption_short/keywords o seo_block é "" — o post.md
        # legado montava título+tags; o fallback mantém esse mínimo (não fica vazio).
        md = post.make_md(SPEC, RECIPE, "split", 10.0, [(0.0, 10.0)])
        self.assertIn("## Pacote de postagem (SEO)", md)
        self.assertIn("Test title", md)
        self.assertIn("#fortnite", md)

    def test_make_md_mantem_creditos_obrigatorios(self):
        spec = {**SPEC, "description_yt": "Descrição."}
        md = post.make_md(spec, RECIPE, "split", 10.0, [(0.0, 10.0)], ["Foto: alguém (CC BY)"])
        self.assertIn("## Créditos de imagem", md)
        self.assertIn("- Foto: alguém (CC BY)", md)


class SourceTests(unittest.TestCase):
    def test_source_relativo_e_absoluto(self):
        with tempfile.TemporaryDirectory() as td:
            # .resolve(): o Windows do CI cria tmp em caminho curto 8.3 (RUNNER~1);
            # find_source devolve o caminho longo, então comparamos no mesmo formato.
            root = Path(td).resolve()
            c = Campaign(root=root)
            rel = f"{c.bruto.name}/emiru_2944650569_20042-27560.mp4"
            self.assertEqual(edit_render.find_source(c, {"source": rel}), c.bruto / "emiru_2944650569_20042-27560.mp4")
            self.assertEqual(edit_render.find_source(c, {"source": str(c.bruto / "emiru_2944650569_20042-27560.mp4")}),
                             c.bruto / "emiru_2944650569_20042-27560.mp4")

    def test_duas_lives_exigem_episode_e_offset_vem_do_yaml(self):
        nomes = settings.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / nomes.paths.pastas["documentos"]).mkdir(parents=True)
            (root / nomes.paths.pastas["bruto"]).mkdir()
            c = Campaign(root=root)
            c.documento(nomes.naming.documentos["fontes"]).write_text(
                "fontes:\n"
                "  live-a:\n"
                f"    arquivo: {nomes.naming.fontes['download']}\n"
                "    offset_s: 12.5\n"
                "    tipo: download\n"
                "  live-b:\n"
                f"    arquivo: {nomes.naming.fontes['exportado']}\n"
                "    offset_s: 30.0\n"
                "    tipo: exportado\n", encoding="utf-8")
            self.assertEqual(set(sources.ids(c)), {"live-a", "live-b"})
            with self.assertRaises(SystemExit) as ctx:
                sources.escolher(c, "")
            self.assertIn("--episode", str(ctx.exception))
            with self.assertRaises(SystemExit):
                sources.caminho(c, "inexistente")
            a = sources.escolher(c, "live-a")
            self.assertEqual((a.arquivo, a.offset_s), (c.bruto / nomes.naming.fontes["download"], 12.5))
            self.assertEqual(sources.offset(c, "live-b"), 30.0)
            self.assertEqual(sources.caminho(c, "live-b"), c.bruto / nomes.naming.fontes["exportado"])



class PreflightPolicyTests(unittest.TestCase):
    def test_to_markdown_inclui_regras_da_policy(self):
        md = edit_preflight.to_markdown(SPEC, [], [], [], 10.0, regras="# Regras do jogo")
        self.assertIn("# Regras do jogo", md)
        md2 = edit_preflight.to_markdown(SPEC, [], [], [], 10.0)
        self.assertNotIn("## Regras da campanha", md2)



class GamingRecipeTests(unittest.TestCase):
    def test_receita_gaming_split_uefn(self):
        from factories.edit import recipe as edit_recipe
        from core.naming import output_stem
        r = edit_recipe.load("gaming/gameplay")
        self.assertEqual(r["name"], "gaming/gameplay")
        self.assertEqual(r["post"]["base_tags"], ["fortnitecreative", "uefn"])
        self.assertFalse(r["layout"]["auto_photos"])
        self.assertEqual(r["layout"]["fallback_q"], [])
        self.assertEqual(r["sfx"], [])
        self.assertEqual(output_stem("gaming/gameplay", "a"), "gameplay-a")


if __name__ == "__main__":
    unittest.main()
