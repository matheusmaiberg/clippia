"""Fase 3 (fontes de campanha canônicas) do PRD avisos-regras-desacoplamento.

Caracterização da resolução de campanha ANTES da canonicalização: FilePolicy/
CampaignPolicy como fonte única, campaign_cfg.load() como composição sobre ela,
evidence.exclude_ranges e policy.exclusoes lendo o mesmo exclusoes.json, e os
detectores de compliance com definição única em core.compliance.

Estes testes pinam o comportamento atual (incluindo quirks) e devem passar
antes E depois do refactor no-op da Fase 3.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import campaign_cfg, compliance as core_compliance, settings  # noqa: E402
from core.paths import Campaign  # noqa: E402
from core.policy import FilePolicy, resolve_t_min  # noqa: E402
from factories.agents.swarm.agentes import evidence  # noqa: E402


class _TmpCampaign(unittest.TestCase):
    """Campanha temporária em layout legado (arquivos na raiz), como nos testes de policy."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        self.c = Campaign(root=self.root)

    def write_cfg(self, cfg: dict) -> None:
        (self.root / "campanha.json").write_text(json.dumps(cfg), encoding="utf-8")

    def write_regras(self, texto: str) -> None:
        (self.root / "REGRAS.md").write_text(texto, encoding="utf-8")

    def write_exclusoes(self, exc: dict) -> None:
        (self.root / "exclusoes.json").write_text(json.dumps(exc), encoding="utf-8")

    def write_yt_meta(self, chapters: list) -> None:
        p = self.c.transcricao / "yt_meta.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"chapters": chapters}), encoding="utf-8")


class FilePolicyResolution(_TmpCampaign):
    def test_normalizacoes_e_quirks(self):
        self.write_cfg({
            "t_min": 12,
            "hashtags_base": [" #Foo ", "#Bar", "  ", "Baz"],
            "marcas_bloqueadas": [" Coca ", ""],
            "falantes": ["caleb", "Ana"],
            "checklist": [1, "x"],
            "handles": ["@a ", " b", ""],
            "marca_dagua": "",
        })
        p = FilePolicy().load(self.c)
        self.assertIsInstance(p.t_min, float)
        self.assertEqual(p.t_min, 12.0)
        self.assertEqual(p.hashtags_base, ("Foo", "Bar", "Baz"))
        # Quirk atual: marcas sem strip nem filtro (nem "" é descartada).
        self.assertEqual(p.marcas_bloqueadas, (" Coca ", ""))
        self.assertEqual(p.falantes, ("CALEB", "ANA"))
        self.assertEqual(p.checklist, ("1", "x"))
        self.assertEqual(p.handles, ("a", "b"))
        self.assertEqual(p.marca_dagua, "arquivo")

    def test_handles_singular_e_nao_lista(self):
        casos = [
            ({"handle": "@solo"}, ("solo",)),
            ({"handles": "solo"}, ()),
            ({"handles": "solo", "handle": "@h"}, ("h",)),
            ({"handles": 123}, ()),
            ({}, ()),
        ]
        for cfg, esperado in casos:
            with self.subTest(cfg=cfg), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "campanha.json").write_text(json.dumps(cfg), encoding="utf-8")
                p = FilePolicy().load(Campaign(root=root))
                self.assertEqual(p.handles, esperado)

    def test_t_min_ausente_nulo_e_zero(self):
        for cfg, esperado in [({}, 0.0), ({"t_min": None}, 0.0), ({"t_min": 0}, 0.0), ({"t_min": 2.5}, 2.5)]:
            with self.subTest(cfg=cfg), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "campanha.json").write_text(json.dumps(cfg), encoding="utf-8")
                self.assertEqual(FilePolicy().load(Campaign(root=root)).t_min, esperado)

    def test_defaults_nao_dict_e_dict(self):
        for cfg, esperado in [({"defaults": ["x"]}, {}), ({"defaults": {"speed": 1.1}}, {"speed": 1.1}), ({}, {})]:
            with self.subTest(cfg=cfg), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "campanha.json").write_text(json.dumps(cfg), encoding="utf-8")
                self.assertEqual(FilePolicy().load(Campaign(root=root)).defaults, esperado)

    def test_exclusoes_ordem_duplicados_e_bloqueia_fronteiras(self):
        self.write_exclusoes({"ranges": [
            {"start": 30, "end": 40, "motivo": "a"},
            {"start": 10, "end": 20},
            {"start": 30, "end": 40},
        ]})
        p = FilePolicy().load(self.c)
        # Ordem do arquivo e duplicados preservados (helpers emite um achado por par).
        self.assertEqual(p.exclusoes, ((30.0, 40.0), (10.0, 20.0), (30.0, 40.0)))
        self.assertFalse(p.bloqueia(40, 50))    # começa onde a faixa acaba: não sobrepõe
        self.assertFalse(p.bloqueia(0, 10))     # termina onde a faixa começa: não sobrepõe
        self.assertFalse(p.bloqueia(20, 30))    # entre as faixas, só encosta nas bordas
        self.assertTrue(p.bloqueia(39, 41))
        self.assertTrue(p.bloqueia(15, 16))

    def test_resolve_t_min_precedencia_e_reexport_unico(self):
        from factories.moments.cli import resolve_t_min as moments_resolve  # noqa: PLC0415

        self.assertIs(moments_resolve, resolve_t_min)
        self.assertEqual(resolve_t_min(None, SimpleNamespace(t_min=7.5)), 7.5)
        self.assertEqual(resolve_t_min(3.0, SimpleNamespace(t_min=7.5)), 3.0)
        self.assertEqual(resolve_t_min(None, SimpleNamespace()), 0.0)
        self.assertEqual(resolve_t_min(None, SimpleNamespace(t_min=None)), 0.0)


class CampaignCfgComposition(_TmpCampaign):
    def test_load_compoe_policy_sobre_raw_e_preserva_chaves_do_swarm(self):
        self.write_cfg({
            "t_min": 12,
            "hashtags_base": ["#Foo"],
            "marcas_bloqueadas": ["MarcaX"],
            "falantes": ["caleb"],
            "handles": "solo-string",
            "marca_dagua": "",
            "checklist": ["item"],
            "defaults": {"speed": 1.1},
            "injetar_regras": True,
            "perfil": "podcast de teste",
            "episodio_url": "https://example.invalid/ep",
            "seo_foco": ["tema"],
            "swarm": {"fit": {"stretch": False}},
            "sinais": {"ativado": True},
            "dur_min": 20, "dur_max": 40, "dur_alvo": 30,
            "postiz": {"group": "G"},
            "credito_post": "Foto: X",
            "chave_desconhecida": 123,
        })
        self.write_regras("# Regras da campanha")
        self.write_exclusoes({
            "chapter_patterns": ["sponsor"],
            "ranges": [{"start": 300, "end": 310}, {"start": 50, "end": 60}, {"start": 300, "end": 310}],
        })
        out = campaign_cfg.load(self.c)
        # Campos da CampaignPolicy normalizados vencem o raw.
        self.assertEqual(out["name"], self.c.name)
        self.assertEqual(out["t_min"], 12.0)
        self.assertEqual(out["hashtags_base"], ["Foo"])
        self.assertEqual(out["marcas_bloqueadas"], ["MarcaX"])
        self.assertEqual(out["falantes"], ["CALEB"])
        self.assertEqual(out["handles"], [])           # quirk: string não-lista sem `handle`
        self.assertEqual(out["marca_dagua"], "arquivo")  # "" do raw -> default da policy
        self.assertEqual(out["checklist"], ["item"])
        self.assertEqual(out["defaults"], {"speed": 1.1})
        self.assertEqual(out["regras_text"], "# Regras da campanha")
        # Só ranges (chapter_patterns não entram no dict), na ordem do arquivo.
        self.assertEqual(out["exclusoes"], [[300.0, 310.0], [50.0, 60.0], [300.0, 310.0]])
        self.assertEqual(out["fontes"], {})
        self.assertEqual(out["fontes_offset_s"], {})
        # Chaves só-do-swarm/raw preservadas como vieram.
        self.assertEqual(out["perfil"], "podcast de teste")
        self.assertIs(out["injetar_regras"], True)
        self.assertEqual(out["swarm"], {"fit": {"stretch": False}})
        self.assertEqual(out["sinais"], {"ativado": True})
        self.assertEqual((out["dur_min"], out["dur_max"], out["dur_alvo"]), (20, 40, 30))
        self.assertEqual(out["episodio_url"], "https://example.invalid/ep")
        self.assertEqual(out["seo_foco"], ["tema"])
        self.assertEqual(out["postiz"], {"group": "G"})
        self.assertEqual(out["credito_post"], "Foto: X")
        self.assertEqual(out["chave_desconhecida"], 123)
        self.assertEqual(campaign_cfg.banda_dur(self.c), (20.0, 40.0, 30.0))
        self.assertTrue(campaign_cfg.banda_configurada(self.c))

    def test_load_sem_arquivos_defaults(self):
        out = campaign_cfg.load(self.c)
        self.assertEqual(out["t_min"], 0.0)  # float da policy, não o None do DEFAULTS
        self.assertIsInstance(out["t_min"], float)
        self.assertIs(out["injetar_regras"], False)
        self.assertEqual(out["hashtags_base"], [])
        self.assertEqual(out["regras_text"], "")
        self.assertEqual(out["exclusoes"], [])
        self.assertEqual(out["marca_dagua"], "arquivo")
        self.assertEqual(out["perfil"], "")
        self.assertEqual(out["fontes"], {})
        self.assertEqual(out["defaults"], {})
        self.assertEqual(campaign_cfg.banda_dur(self.c), (25.0, 60.0, 60.0))
        self.assertFalse(campaign_cfg.banda_configurada(self.c))

    def test_load_fontes_legado_do_campanha_json(self):
        self.write_cfg({
            "fontes": {"emiru_20042s": "bruto/emiru.mp4"},
            "fontes_offset_s": {"emiru_20042s": 12.5},
        })
        out = campaign_cfg.load(self.c)
        self.assertEqual(out["fontes"], {"emiru_20042s": "bruto/emiru.mp4"})
        self.assertEqual(out["fontes_offset_s"], {"emiru_20042s": 12.5})

    def test_load_layout_novo_documentos_e_interno(self):
        nomes = settings.load()
        (self.root / nomes.paths.pastas["documentos"]).mkdir(parents=True)
        (self.root / nomes.paths.interno).mkdir()
        (self.root / nomes.paths.pastas["bruto"]).mkdir()
        c = self.c
        c.documento(nomes.naming.documentos["regras"]).write_text("# Regras novas", encoding="utf-8")
        c.config("campanha.json").write_text(json.dumps({"t_min": 2.5, "hashtags_base": ["uefn"]}), encoding="utf-8")
        c.config("exclusoes.json").write_text(json.dumps(
            {"schema": "exclusoes/1", "ranges": [{"start": 3, "end": 4, "motivo": "x"}]}), encoding="utf-8")
        c.documento(nomes.naming.documentos["fontes"]).write_text(
            "fontes:\n"
            "  live-a:\n"
            f"    arquivo: {nomes.naming.fontes['download']}\n"
            "    offset_s: 12.5\n"
            "    tipo: download\n", encoding="utf-8")
        out = campaign_cfg.load(c)
        self.assertEqual(out["t_min"], 2.5)
        self.assertEqual(out["hashtags_base"], ["uefn"])
        self.assertEqual(out["regras_text"], "# Regras novas")
        self.assertEqual(out["exclusoes"], [[3.0, 4.0]])
        self.assertEqual(out["fontes"], {"live-a": f"{nomes.paths.pastas['bruto']}/{nomes.naming.fontes['download']}"})
        self.assertEqual(out["fontes_offset_s"], {"live-a": 12.5})

    def test_regras_text_so_com_injetar(self):
        casos = [
            ({"injetar_regras": True}, "# Regras", "# Regras"),
            ({"injetar_regras": False}, "# Regras", ""),
            ({}, "# Regras", ""),
            ({"injetar_regras": True}, None, ""),
        ]
        for cfg, regras, esperado in casos:
            with self.subTest(cfg=cfg, regras=regras), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "campanha.json").write_text(json.dumps(cfg), encoding="utf-8")
                if regras is not None:
                    (root / "REGRAS.md").write_text(regras, encoding="utf-8")
                self.assertEqual(campaign_cfg.regras_text(Campaign(root=root)), esperado)

    def test_regras_text_bom_removido_na_leitura(self):
        self.write_cfg({"injetar_regras": True})
        (self.root / "REGRAS.md").write_bytes(b"\xef\xbb\xbf# Regras com BOM")
        self.assertEqual(campaign_cfg.regras_text(self.c), "# Regras com BOM")

    def test_swarm_params_t_min(self):
        self.write_cfg({"t_min": 12})
        self.assertEqual(campaign_cfg.swarm_params(self.c, {})["t_min"], 12.0)
        self.assertEqual(campaign_cfg.swarm_params(self.c, {}, t_min=3.0)["t_min"], 3.0)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text("{}", encoding="utf-8")
            self.assertEqual(campaign_cfg.swarm_params(Campaign(root=root), {})["t_min"], 0.0)


class EvidenceExclusoes(_TmpCampaign):
    CHAPTERS = [
        {"title": "Intro", "start_time": 0},
        {"title": "Sponsor Block", "start_time": 100},
        {"title": "Main", "start_time": 200},
    ]

    def test_exclude_ranges_une_capitulos_patterns_e_ranges(self):
        self.write_yt_meta(self.CHAPTERS)
        self.write_exclusoes({
            "chapter_patterns": ["sponsor"],
            "ranges": [{"start": 300, "end": 310}, {"start": 50, "end": 60}, {"start": 300, "end": 310}],
        })
        # Apresentação do evidence: ordenada e sem duplicados (capítulos + patterns + ranges).
        self.assertEqual(evidence.exclude_ranges(self.c),
                         [(50.0, 60.0), (100.0, 200.0), (300.0, 310.0)])
        self.assertEqual(evidence.exclude_ranges(self.c, pattern="main"),
                         [(50.0, 60.0), (100.0, 200.0), (200.0, 1e9), (300.0, 310.0)])
        # Mesma fonte (exclusoes.json), apresentação da policy: ordem do arquivo, com duplicados.
        p = FilePolicy().load(self.c)
        self.assertEqual(p.exclusoes, ((300.0, 310.0), (50.0, 60.0), (300.0, 310.0)))
        self.assertLessEqual(set(p.exclusoes), set(evidence.exclude_ranges(self.c)))

    def test_sem_exclusoes_so_pattern_da_chamada(self):
        self.write_yt_meta(self.CHAPTERS)
        self.assertEqual(evidence.exclude_ranges(self.c), [])
        self.assertEqual(evidence.exclude_ranges(self.c, pattern="intro"), [(0.0, 100.0)])

    def test_sem_yt_meta_so_ranges(self):
        self.write_exclusoes({"ranges": [{"start": 300, "end": 310}, {"start": 50, "end": 60}, {"start": 300, "end": 310}]})
        self.assertEqual(evidence.exclude_ranges(self.c), [(50.0, 60.0), (300.0, 310.0)])

    def test_blocked_prioridades_e_fronteiras(self):
        u = SimpleNamespace(start=5.0, end=8.0)
        self.assertEqual(evidence.blocked(u, 10.0, [(0.0, 100.0)]), "antes_do_t_min")
        self.assertEqual(evidence.blocked(u, 0.0, [(0.0, 100.0)]), "faixa_excluida")
        self.assertIsNone(evidence.blocked(u, 0.0, [(8.0, 100.0)]))  # encosta no fim: livre
        self.assertIsNone(evidence.blocked(SimpleNamespace(start=100.0, end=110.0), 0.0, [(0.0, 100.0)]))
        idx = SimpleNamespace(units=[u])
        self.assertEqual(evidence.touches_blocked(idx, [0], 0.0, [(0.0, 100.0)]), "faixa_excluida")
        self.assertIsNone(evidence.touches_blocked(idx, [], 0.0, [(0.0, 100.0)]))

    def test_blocked_e_bloqueia_concordam_na_sobreposicao(self):
        from core.policy import CampaignPolicy  # noqa: PLC0415

        pol = CampaignPolicy(exclusoes=((10.0, 20.0),))
        for start, end in [(0.0, 10.0), (9.0, 11.0), (15.0, 16.0), (20.0, 30.0), (10.0, 20.0)]:
            u = SimpleNamespace(start=start, end=end)
            with self.subTest(start=start, end=end):
                self.assertEqual(evidence.blocked(u, 0.0, list(pol.exclusoes)) == "faixa_excluida",
                                 pol.bloqueia(start, end))


class InvalidChapterPatterns(_TmpCampaign):
    """No-op em config inválida: `chapter_patterns` ruim no exclusoes.json tinha
    semântica por consumidor ANTES da Fase 3 — a FilePolicy/campaign_cfg o
    ignoravam por completo; o evidence só o iterava preguiçosamente por capítulo
    (zero capítulos = nunca tocava o valor; patterns ruins estouram ANTES de
    ranges ruins). Estes pins travam essa ordem/exceções antigas."""

    CHAPTERS = [
        {"title": "Intro", "start_time": 0},
        {"title": "Sponsor Block", "start_time": 100},
        {"title": "Main", "start_time": 200},
    ]

    def test_filepolicy_e_campaign_cfg_ignoram_patterns_invalidos(self):
        self.write_exclusoes({"chapter_patterns": None, "ranges": [{"start": 50, "end": 60}]})
        for pat in (None, 5, True):
            with self.subTest(pat=pat):
                self.write_exclusoes({"chapter_patterns": pat, "ranges": [{"start": 50, "end": 60}]})
                self.assertEqual(FilePolicy().load(self.c).exclusoes, ((50.0, 60.0),))
                self.assertEqual(campaign_cfg.load(self.c)["exclusoes"], [[50.0, 60.0]])

    def test_filepolicy_range_ruim_levanta_valueerror_mesmo_com_patterns_nulos(self):
        self.write_exclusoes({"chapter_patterns": None, "ranges": [{"start": "ruim", "end": 60}]})
        with self.assertRaises(ValueError):
            FilePolicy().load(self.c)

    def test_evidence_patterns_nao_iteravel_sem_capitulos_nao_levanta(self):
        # Sem yt_meta: chapter_list é [] e o valor de chapter_patterns nunca é iterado.
        for pat in (None, 5):
            with self.subTest(pat=pat):
                self.write_exclusoes({
                    "chapter_patterns": pat,
                    "ranges": [{"start": 300, "end": 310}, {"start": 50, "end": 60}],
                })
                self.assertEqual(evidence.exclude_ranges(self.c), [(50.0, 60.0), (300.0, 310.0)])

    def test_evidence_patterns_nulos_com_capitulos_levanta_typeerror_antigo(self):
        self.write_yt_meta(self.CHAPTERS)
        # Range ruim NÃO vence: o loop de patterns (None não iterável) estoura primeiro.
        self.write_exclusoes({"chapter_patterns": None, "ranges": [{"start": "ruim", "end": 60}]})
        with self.assertRaises(TypeError):
            evidence.exclude_ranges(self.c)
        # Com range válido, o erro antigo continua sendo o TypeError do loop.
        self.write_exclusoes({"chapter_patterns": None, "ranges": [{"start": 50, "end": 60}]})
        with self.assertRaises(TypeError):
            evidence.exclude_ranges(self.c)

    def test_evidence_regex_invalido_vence_range_invalido(self):
        self.write_yt_meta(self.CHAPTERS)
        self.write_exclusoes({"chapter_patterns": ["["], "ranges": [{"start": "ruim", "end": 60}]})
        with self.assertRaises(re.error):
            evidence.exclude_ranges(self.c)

    def test_evidence_patterns_string_itera_caracteres(self):
        # Legado: string em chapter_patterns é iterada caractere a caractere como regexes.
        self.write_yt_meta(self.CHAPTERS)
        self.write_exclusoes({"chapter_patterns": "main", "ranges": []})
        self.assertEqual(evidence.exclude_ranges(self.c),
                         [(0.0, 100.0), (100.0, 200.0), (200.0, 1e9)])


class ComplianceUnico(_TmpCampaign):
    def test_edit_reexporta_o_mesmo_objeto(self):
        from factories.edit import compliance as edit_compliance  # noqa: PLC0415

        self.assertIs(edit_compliance.has_ai_term, core_compliance.has_ai_term)
        self.assertIs(edit_compliance.text_findings, core_compliance.text_findings)
        self.assertIs(edit_compliance.cta_errors, core_compliance.cta_errors)
        self.assertIs(edit_compliance.english_findings, core_compliance.english_findings)

    def test_load_brands_inclui_marcas_da_policy(self):
        self.write_cfg({"marcas_bloqueadas": ["MarcaZZZ123"]})
        self.assertIn("MarcaZZZ123", core_compliance.load_brands(campaign=self.c))
        self.assertNotIn("MarcaZZZ123", core_compliance.load_brands())
        achados = core_compliance.text_findings(
            {"eyebrow": "MarcaZZZ123 here"}, {"eyebrow"}, brands=["MarcaZZZ123"])
        self.assertEqual([a["codigo"] for a in achados], ["marca_no_texto"])


if __name__ == "__main__":
    unittest.main()
