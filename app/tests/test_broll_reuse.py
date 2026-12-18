"""Reaproveitamento da biblioteca de B-roll: índice só leitura, ranking por palavra-chave, janelas por src_start (F6 do PRD swarm-simplificacao)."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_reuse as RU  # noqa: E402


def _sha(n: str) -> str:
    return hashlib.sha1(n.encode()).hexdigest()


def _lib(root: Path):
    """Biblioteca falsa: assets/ep1/{broll,_manifest}. canelo (6 s), money (1,5 s), ia (marcado IA), ausente (sem arquivo)."""
    br, mf = root / "assets" / "ep1" / "broll", root / "assets" / "ep1" / "_manifest"
    br.mkdir(parents=True)
    mf.mkdir(parents=True)
    itens = {}
    specs = {"canelo.mp4": (6.0, ["canelo", "ring"], "Canelo Alvarez entering the ring"),
             "money.mp4": (1.5, ["money", "cash"], "cash on a table"),
             "ia.mp4": (4.0, ["canelo"], "canelo gerado"),
             "ausente.mp4": (4.0, ["canelo"], "canelo sumiu")}
    for nome, (dur, tags, acao) in specs.items():
        sha = _sha(nome)
        if nome != "ausente.mp4":
            (br / nome).write_bytes(b"x")
        itens[sha] = {"arquivo": nome, "sha1": sha, "dur_s": dur, "note": acao}
        meta = {"schema": "video-meta/1", "tecnico": {"sha1": sha, "dur_s": dur},
                "human_reviewed": {"by": "tester", "at": "2026-12-15"},
                "defaults": {"licenca": "third-party", "ia_gerado": nome == "ia.mp4"},
                "visual": {"acao": acao, "tags": tags, "lido_por": "tester 2026-12-15"}}
        (mf / f"{nome}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mf / "manifesto.json").write_text(json.dumps({"schema": "episode-assets/1", "episode": "ep1", "itens": itens}), encoding="utf-8")


def _pt(palavra, mostrar="", busca="", a=3.0, b=5.0):
    return {"palavra": palavra, "mostrar": mostrar, "busca": busca, "inicio": a, "fim": b}


class Reuso(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        _lib(self.root)
        self.idx = RU.build_index(self.root)

    def tearDown(self):
        self._t.cleanup()

    def test_indice_ignora_ia_e_arquivo_ausente(self):
        nomes = sorted(i["nome"] for i in self.idx)
        self.assertEqual(nomes, ["canelo.mp4", "money.mp4"])
        self.assertTrue(all(i["arquivo"].startswith("asset:") for i in self.idx))

    def test_reuso_ranking_palavra_chave(self):
        r = RU.rank(_pt("Canelo", "Canelo entrando no ringue", "Canelo Alvarez ring walk"), self.idx)
        self.assertEqual(r[0]["nome"], "canelo.mp4")
        self.assertEqual(r[0]["src_start"], 0.0)
        self.assertEqual(RU.rank(_pt("respect", "", "respect"), self.idx), [])        # sem acerto: pendente
        m = RU.rank(_pt("money", "cash on table", "money cash", 3.0, 4.5), self.idx)
        self.assertEqual(m[0]["nome"], "money.mp4")

    def test_duracao_do_arquivo_precisa_caber(self):
        self.assertEqual(RU.rank(_pt("money", "cash", "money cash", 3.0, 5.0), self.idx), [])   # money.mp4 tem 1,5 s; o ponto pede 2 s

    def test_reuso_mesmo_arquivo_varios_clipes(self):
        a = RU.rank(_pt("Canelo", busca="Canelo ring"), self.idx, usados=[])
        b = RU.rank(_pt("Canelo", busca="Canelo ring"), self.idx, usados=[])      # outro clipe: usados vazio, sem penalidade
        self.assertEqual((a[0]["arquivo"], a[0]["score"]), (b[0]["arquivo"], b[0]["score"]))
        self.assertTrue(a[0]["livre"])

    def test_reuso_src_start_distinto_e_penalidade_so_no_mesmo_clipe(self):
        top = RU.rank(_pt("Canelo", busca="Canelo ring"), self.idx)[0]
        ref, base = top["arquivo"], top["score"]
        usados = [{"arquivo": ref, "src_start": 0.0, "dur": 2.0}]
        r2 = RU.rank(_pt("Canelo", busca="Canelo ring"), self.idx, usados)[0]
        self.assertEqual((r2["arquivo"], r2["src_start"], r2["livre"], r2["score"]), (ref, 2.0, True, base))   # janela livre, sem penalidade
        usados += [{"arquivo": ref, "src_start": 2.0, "dur": 2.0}, {"arquivo": ref, "src_start": 4.0, "dur": 2.0}]   # arquivo de 6 s esgotado
        r3 = RU.rank(_pt("Canelo", busca="Canelo ring"), self.idx, usados)
        for c in r3:                                                              # repetição dentro do clipe: penalizada (não proibida)
            self.assertFalse(c["livre"])
            self.assertEqual(c["score"], round(base - RU.PENALIDADE_REPETICAO, 2))

    def test_preencher_usa_janelas_diferentes_no_mesmo_clipe(self):
        rows = [{"n": i + 1, "inicio": 3.0 + 7 * i, "fim": 5.0 + 7 * i, "palavra": "Canelo", "mostrar": "Canelo ring", "busca": "Canelo ring",
                 "arquivo": None, "src_start": None, "status": "pendente"} for i in range(3)]
        rows.append({**rows[0], "n": 4, "palavra": "x", "mostrar": "x", "busca": "zzz", "inicio": 30.0, "fim": 32.0})
        n = RU.preencher(rows, self.idx)
        self.assertEqual(n, 3)
        self.assertEqual([r["src_start"] for r in rows[:3]], [0.0, 2.0, 4.0])
        self.assertTrue(all(r["status"] == "ok" for r in rows[:3]))
        self.assertEqual(rows[3]["status"], "pendente")

    def test_somente_leitura(self):
        antes = sorted((str(p.relative_to(self.root)), p.stat().st_mtime_ns) for p in self.root.rglob("*"))
        RU.preencher([{"n": 1, "inicio": 3.0, "fim": 5.0, "palavra": "Canelo", "mostrar": "", "busca": "ring", "arquivo": None, "src_start": None, "status": "pendente"}],
                     RU.build_index(self.root))
        self.assertEqual(antes, sorted((str(p.relative_to(self.root)), p.stat().st_mtime_ns) for p in self.root.rglob("*")))


class TermosDoMeta(unittest.TestCase):
    def test_pessoas_como_numero_nao_quebra_e_nome_conta(self):
        from factories.edit.broll_reuse import _termos_do_meta
        self.assertNotIn("golovkin", _termos_do_meta({"visual": {"pessoas": 3, "tags": ["gym"]}}, []))
        self.assertEqual(_termos_do_meta({"visual": {"pessoas": ["Gennady Golovkin"]}}, [])["golovkin"], 2.0)


def _lib_dominios(root: Path):
    """Biblioteca falsa com `domains`/`not_for` no visual: canelo (combat-sports, not_for business),
    money (finance), geral (sem domains = serve pra tudo)."""
    br, mf = root / "assets" / "ep1" / "broll", root / "assets" / "ep1" / "_manifest"
    br.mkdir(parents=True)
    mf.mkdir(parents=True)
    specs = {"canelo.mp4": (6.0, ["canelo", "ring"], "Canelo entering the ring", ["combat-sports"], ["business"]),
             "money.mp4": (4.0, ["money", "cash"], "cash on a table", ["finance"], []),
             "geral.mp4": (5.0, ["crowd", "event"], "event crowd", [], [])}
    itens = {}
    for nome, (dur, tags, acao, domains, not_for) in specs.items():
        sha = _sha(nome)
        (br / nome).write_bytes(b"x")
        itens[sha] = {"arquivo": nome, "sha1": sha, "dur_s": dur, "note": acao}
        meta = {"schema": "video-meta/1", "tecnico": {"sha1": sha, "dur_s": dur},
                "defaults": {"licenca": "third-party", "ia_gerado": False},
                "visual": {"acao": acao, "tags": tags, "domains": domains, "not_for": not_for, "lido_por": "tester 2026-12-15"}}
        (mf / f"{nome}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mf / "manifesto.json").write_text(json.dumps({"schema": "episode-assets/1", "episode": "ep1", "itens": itens}), encoding="utf-8")


class ReusoFiltroDominio(unittest.TestCase):
    """F3 do PRD asset-library-catalog: build_index aplica o filtro de domínio (campanha do contexto do clipe;
    default 'general' = sem filtro). Asset com not_for no domínio ativo é descartado; sem domains serve pra tudo."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        _lib_dominios(self.root)

    def tearDown(self):
        self._t.cleanup()

    def test_dominio_business_exclui_combat_e_finance(self):
        idx = RU.build_index(self.root, domain="business")
        self.assertEqual([i["nome"] for i in idx], ["geral.mp4"])

    def test_dominio_combat_sports_inclui_canelo_e_geral(self):
        idx = RU.build_index(self.root, domain="combat-sports")
        self.assertEqual(sorted(i["nome"] for i in idx), ["canelo.mp4", "geral.mp4"])

    def test_default_sem_campanha_general_sem_filtro(self):
        idx = RU.build_index(self.root)          # raiz tmp fora das raízes configuradas -> general
        self.assertEqual(sorted(i["nome"] for i in idx), ["canelo.mp4", "geral.mp4", "money.mp4"])

    def test_rank_respeita_o_indice_filtrado(self):
        idx = RU.build_index(self.root, domain="business")
        self.assertEqual(RU.rank(_pt("Canelo", busca="Canelo ring"), idx), [])   # canelo fora do índice
        self.assertEqual(RU.rank(_pt("crowd", busca="event crowd"), idx)[0]["nome"], "geral.mp4")


def _lib_um(root: Path, nome="canelo.mp4", dur=6.0, *, ai=False, licenca="third-party",
            read_by="tester 2026-12-15", sensitive="", tags=("canelo", "ring"), acao="Canelo entering the ring",
            human_reviewed=None):
    """1 asset de episódio (manifesto + sidecar v2) com proveniência parametrizável (gate RF3/F1)."""
    br, mf = root / "assets" / "ep1" / "broll", root / "assets" / "ep1" / "_manifest"
    br.mkdir(parents=True, exist_ok=True)
    mf.mkdir(parents=True, exist_ok=True)
    sha = _sha(nome)
    (br / nome).write_bytes(b"x")
    item_man = {"file": nome, "sha1": sha, "duration_s": dur, "note": acao}
    if human_reviewed is not None:
        item_man["human_reviewed"] = human_reviewed
    (mf / "manifesto.json").write_text(json.dumps({
        "schema": "episode-assets/2", "episode": "ep1",
        "items": {sha: item_man}}), encoding="utf-8")
    (mf / f"{nome}.meta.json").write_text(json.dumps({
        "schema": "video-meta/2", "technical": {"duration_s": dur, "sha1": sha},
        "defaults": {"license": licenca, "ai_generated": ai},
        "visual": {"description": acao, "tags": list(tags), "read_by": read_by, "sensitive": sensitive}}), encoding="utf-8")
    return sha


def _linha(palavra="Canelo", busca="Canelo ring", a=3.0, b=5.0):
    return {"n": 1, "inicio": a, "fim": b, "palavra": palavra, "mostrar": "", "busca": busca,
            "arquivo": None, "src_start": None, "status": "pendente"}


class GatePromocao(unittest.TestCase):
    """PRD broll-biblioteca F1 (RF3/P3): `preencher` só promove `ok` com proveniência revisada
    (usable() vazio + ai_generated False + confirmação humana + sem sensitive); o resto vira sugestão na linha."""

    def _caso(self, nome_teste, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            _lib_um(Path(tmp), **kw)
            idx = RU.build_index(Path(tmp))
            self.assertEqual([i["nome"] for i in idx], [kw.get("nome", "canelo.mp4")])
            row = _linha()
            n = RU.preencher([row], idx)
            return nome_teste, n, row, idx[0]

    def test_ai_none_nunca_vira_ok(self):
        _, n, row, item = self._caso("ai_none", ai=None)
        self.assertEqual(n, 0)
        self.assertEqual(row["status"], "pendente")
        self.assertIsNone(row["arquivo"])
        self.assertIn("sugestao", row)
        self.assertEqual(row["sugestao"]["arquivo"], item["arquivo"])
        self.assertEqual(row["sugestao"]["origem"], item["origem"])
        self.assertGreaterEqual(row["sugestao"]["score"], RU.LIMIAR)
        self.assertIsNone(row["sugestao"]["flags"]["ai_generated"])

    def test_sem_read_by_nunca_vira_ok(self):
        _, n, row, _ = self._caso("sem_read_by", read_by="")
        self.assertEqual((n, row["status"]), (0, "pendente"))
        self.assertIn("sugestao", row)
        self.assertFalse(row["sugestao"]["flags"]["revisado_humano"])
        self.assertFalse(row["sugestao"]["flags"]["descrito_visao"])

    def test_sensitive_nunca_vira_ok(self):
        _, n, row, _ = self._caso("sensitive", sensitive="logo de terceiro")
        self.assertEqual((n, row["status"]), (0, "pendente"))
        self.assertIn("sugestao", row)
        self.assertTrue(row["sugestao"]["flags"]["sensitive"])

    def test_licenca_desconhecida_nunca_vira_ok(self):
        for lic in (None, "unknown"):
            _, n, row, _ = self._caso("lic", licenca=lic)
            self.assertEqual((n, row["status"]), (0, "pendente"), lic)
            self.assertIn("sugestao", row)

    def test_plenamente_revisado_promove_como_antes(self):
        _, n, row, item = self._caso("ok", human_reviewed={"by": "tester", "at": "2026-12-15"})
        self.assertEqual((n, row["status"]), (1, "ok"))
        self.assertEqual(row["arquivo"], item["arquivo"])
        self.assertEqual(row["src_start"], 0.0)
        self.assertNotIn("sugestao", row)
        topo = RU.rank(_linha(), [item])[0]
        self.assertEqual(row["arquivo"], topo["arquivo"])
        self.assertEqual(item["flags"], {"revisado_humano": True, "descrito_visao": True, "sensitive": False,
                                         "ai_generated": False, "licenca": "third-party", "duration_s": 6.0})

    def test_candidato_revisado_prefere_sobre_o_primeiro_nao_revisado(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _lib_um(root, nome="semrevisao.mp4", ai=None, read_by="")
            # segundo episódio com o mesmo termo, revisado: o gate escolhe ele, não o 1º por score
            br, mf = root / "assets" / "ep2" / "broll", root / "assets" / "ep2" / "_manifest"
            br.mkdir(parents=True); mf.mkdir(parents=True)
            sha = _sha("revisado.mp4")
            (br / "revisado.mp4").write_bytes(b"x")
            (mf / "manifesto.json").write_text(json.dumps({
                "schema": "episode-assets/2", "episode": "ep2",
                "items": {sha: {"file": "revisado.mp4", "sha1": sha, "duration_s": 6.0, "note": "",
                                "human_reviewed": {"by": "tester", "at": "2026-12-15"}}}}), encoding="utf-8")
            (mf / "revisado.mp4.meta.json").write_text(json.dumps({
                "schema": "video-meta/2", "technical": {"duration_s": 6.0, "sha1": sha},
                "defaults": {"license": "free", "ai_generated": False},
                "visual": {"description": "Canelo ring", "tags": ["canelo", "ring"], "read_by": "tester 2026-12-15"}}), encoding="utf-8")
            idx = RU.build_index(root)
            row = _linha()
            self.assertEqual(RU.preencher([row], idx), 1)
            self.assertEqual(row["status"], "ok")
            self.assertTrue(row["arquivo"].endswith(_sha("revisado.mp4")[:12]))


class ConfirmacaoHumana(unittest.TestCase):
    """Task 2: `read_by` da visão é evidência, nunca revisão — promoção exige `human_reviewed`.
    Fix round 1: credencial legada (`revisado: True` à mão / `human_reviewed: true` sem forma)
    NÃO promove — só `normalize_human_reviewed` {by, at} conta (review Important)."""

    def test_flag_legada_revisado_sem_revisado_humano_nao_promove(self):
        item = {"flags": {"revisado": True, "sensitive": False,
                          "ai_generated": False, "licenca": "third-party"}, "arquivo": Path("x.mp4")}
        self.assertFalse(RU._promovivel(item))

    def test_human_reviewed_true_puro_nao_promove(self):
        flags = RU._flags({"visual": {"read_by": "visao x", "sensitive": ""},
                           "defaults": {"license": "third-party", "ai_generated": False},
                           "human_reviewed": True})
        self.assertFalse(flags["revisado_humano"])
        self.assertFalse(RU._promovivel({"flags": flags, "arquivo": Path("x.mp4")}))
        flags2 = RU._flags({"visual": {"read_by": "visao x", "sensitive": ""},
                            "defaults": {"license": "third-party", "ai_generated": False},
                            "human_reviewed": {"by": "op", "at": "2026-12-18"}})
        self.assertTrue(flags2["revisado_humano"])


    def test_read_by_da_visao_sem_confirmacao_humana_nao_promove(self):
        item = {"flags": {"revisado_humano": False, "descrito_visao": True, "sensitive": False,
                          "ai_generated": False, "licenca": "third-party"}, "arquivo": Path("x.mp4")}
        self.assertFalse(RU._promovivel(item))
        ok = {"flags": {**item["flags"], "revisado_humano": True}, "arquivo": Path("x.mp4")}
        self.assertTrue(RU._promovivel(ok))

    def test_human_reviewed_sobrevive_normalizacao_e_projecao(self):
        from core.hashing import sha1_file
        from factories.assets import api, catalog
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saida = root / "Cortes"
            camp = saida / "podcast" / "show" / "camp"
            br, mf = camp / "assets" / "ep1" / "broll", camp / "assets" / "ep1" / "_manifest"
            br.mkdir(parents=True); mf.mkdir(parents=True)
            (br / "x.mp4").write_bytes(b"video-x")
            sha = sha1_file(br / "x.mp4")
            item_ep = {"file": "x.mp4", "sha1": sha, "duration_s": 6.0,
                       "human_reviewed": {"by": "op", "at": "2026-12-18"},
                       "defaults": {"license": "third-party", "ai_generated": False},
                       "visual": {"description": "Canelo ring", "tags": ["canelo", "ring"],
                                  "read_by": "visao 2026-12-18", "sensitive": ""}}
            # 1) normalização do manifesto (round-trip)
            out = RU.AS.normalize_episode_manifest(
                {"schema": "episode-assets/2", "episode": "ep1", "items": {sha: item_ep}})
            self.assertEqual(out["items"][sha]["human_reviewed"], {"by": "op", "at": "2026-12-18"})
            (mf / "manifesto.json").write_text(json.dumps(
                {"schema": "episode-assets/2", "episode": "ep1", "items": {sha: item_ep}}), encoding="utf-8")
            sources = {"assets_root": root / "biblioteca", "saida": saida,
                       "catalogo": root / "biblioteca" / "_catalogo"}
            catalog.build(sources)
            # 2) projeção do catálogo (api.projection + índice persistido)
            proj = {p["sha1"]: p for p in api.projection(sources)}
            self.assertEqual(proj[sha]["human_reviewed"], {"by": "op", "at": "2026-12-18"})
            idx_json = json.loads((sources["catalogo"] / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx_json["items"][sha]["human_reviewed"], {"by": "op", "at": "2026-12-18"})
            # 3) projeção consumida pelo reuso: build_index expõe flags dos dois sinais
            idx = RU.build_index(camp, catalog_sources=sources)
            self.assertEqual([i["nome"] for i in idx], ["x.mp4"])
            self.assertTrue(idx[0]["flags"]["revisado_humano"])
            self.assertTrue(idx[0]["flags"]["descrito_visao"])
            self.assertTrue(RU._promovivel(idx[0]))


class QueryScore(unittest.TestCase):
    """F1 (RF4/P4): `mostrar` (PT) fora do score; dígitos de ano deixam de ser descartados no `tokens`."""

    def test_mostrar_nao_muda_o_candidato(self):
        with tempfile.TemporaryDirectory() as tmp:
            _lib_um(Path(tmp))
            idx = RU.build_index(Path(tmp))
            base = _pt("Canelo", mostrar="Canelo entrando no ringue", busca="Canelo ring")
            outra = _pt("Canelo", mostrar="texto em português sem relação alguma", busca="Canelo ring")
            self.assertEqual(RU.rank(base, idx), RU.rank(outra, idx))
            # decisivo: termo SÓ no `mostrar` (PT) não entra no score — sem palavra/busca não há candidato
            self.assertEqual(RU.rank(_pt("zzzz", mostrar="canelo ring", busca=""), idx), [])

    def test_tokens_mantem_ano(self):
        self.assertIn("2012", RU.tokens("Ali Tyson 2012 fight"))
        self.assertNotIn("2012", RU.tokens("Ali Tyson 2024 fight"))
        self.assertNotIn("123", RU.tokens("canal 123 fight"))   # número comum continua fora

    def test_ano_distingue_ranking(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _lib_um(root, nome="fight-2012.mp4", acao="fight 2012", tags=("fight",))
            br, mf = root / "assets" / "ep1" / "broll", root / "assets" / "ep1" / "_manifest"
            sha24 = _sha("fight-2024.mp4")
            (br / "fight-2024.mp4").write_bytes(b"x")
            (mf / "fight-2024.mp4.meta.json").write_text(json.dumps({
                "schema": "video-meta/2", "technical": {"duration_s": 6.0, "sha1": sha24},
                "defaults": {"license": "free", "ai_generated": False},
                "visual": {"description": "fight 2024", "tags": ["fight"], "read_by": "tester 2026-12-15"}}), encoding="utf-8")
            man = json.loads((mf / "manifesto.json").read_text(encoding="utf-8"))
            man["items"][sha24] = {"file": "fight-2024.mp4", "sha1": sha24, "duration_s": 6.0, "note": "fight 2024"}
            (mf / "manifesto.json").write_text(json.dumps(man), encoding="utf-8")
            idx = RU.build_index(root)
            r = RU.rank(_pt("fight", busca="fight 2012"), idx)
            self.assertEqual([c["nome"] for c in r], ["fight-2012.mp4", "fight-2024.mp4"])
            self.assertGreater(r[0]["score"], r[1]["score"])


class CatalogoVisivel(unittest.TestCase):
    """F2 (RF1/RF2/P1+P5): asset só no catálogo/biblioteca entra em `build_index` (projeção com
    `duration_s` em memória), ranqueável, com filtro de duração e origem `biblioteca`."""

    def _fixture(self, tmp: Path):
        from core.hashing import sha1_file
        from factories.assets import catalog
        from tests.test_assets_catalog import settings_root, write_settings

        saida = tmp / "Cortes"
        camp = saida / "podcast" / "show" / "camp"
        (camp / "assets" / "ep1" / "broll").mkdir(parents=True)
        (camp / "assets" / "ep1" / "_manifest").mkdir(parents=True)
        # base global = a própria biblioteca tmp: é a base que as fontes DEFAULT resolvem
        # (biblioteca_root()/path), igual ao layout real (manifesto global + _catalogo sob a biblioteca)
        assets_root = tmp / "biblioteca"
        vid = assets_root / "videos" / "ali-tyson-1990.mp4"
        vid.parent.mkdir(parents=True)
        vid.write_bytes(b"video-ali-1990")
        sha = sha1_file(vid)
        (assets_root / "manifesto.json").write_text(json.dumps({
            "schema": "assets/2", "updated": "2026-12-15T00:00:00",
            "items": {sha: {"id": sha, "type": "video", "path": "videos/ali-tyson-1990.mp4",
                            "name": vid.name, "ext": ".mp4", "license": "free", "ai_generated": False,
                            "duration_s": 8.0, "tags": ["boxing"], "missing": False,
                            "visual": {"description": "Ali Tyson 1990 fight", "tags": ["boxing", "fight"],
                                       "read_by": "tester 2026-12-15", "sensitive": ""}}}}), encoding="utf-8")
        sources = {"assets_root": assets_root, "saida": saida, "catalogo": tmp / "biblioteca" / "_catalogo"}
        catalog.build(sources)   # índice persistido NÃO tem duration_s (projeção enriquece em memória)
        settings_dir = tmp / "settings"
        write_settings(settings_dir, saida, biblioteca=(tmp / "biblioteca").as_posix())
        return camp, sources, settings_root(settings_dir), sha

    def test_projecao_traz_duration_s_fora_do_indice(self):
        from factories.assets import api
        with tempfile.TemporaryDirectory() as tmp:
            _, sources, _, sha = self._fixture(Path(tmp))
            proj = api.projection(sources)
            it = {p["sha1"]: p for p in proj}[str(sha)]
            self.assertEqual(it["duration_s"], 8.0)
            self.assertEqual(it["nome"], "ali-tyson-1990.mp4")

    def test_asset_do_catalogo_aparece_no_indice_e_rankeia(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, _, ctx, sha = self._fixture(Path(tmp))
            with ctx:
                idx = RU.build_index(camp)
                nomes = [i["nome"] for i in idx]
                self.assertIn("ali-tyson-1990.mp4", nomes)
                item = idx[nomes.index("ali-tyson-1990.mp4")]
                self.assertEqual(item["arquivo"], f"asset:{str(sha)[:12]}")
                self.assertEqual(item["origem"], "biblioteca")
                self.assertEqual(item["dur_s"], 8.0)
                r = RU.rank(_pt("Ali", busca="Ali Tyson 1990 boxing"), idx)
                self.assertEqual(r[0]["nome"], "ali-tyson-1990.mp4")
                self.assertEqual(RU.rank(_pt("Ali", busca="Ali Tyson 1990 boxing", a=0.0, b=9.0), idx), [])  # 8 s < 9 s

    def test_sidecar_legado_de_cortes_continua_no_indice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "cortes" / "C01" / "assets" / "_manifest"
            mdir.mkdir(parents=True)
            (root / "cortes" / "C01" / "assets" / "legado.mp4").write_bytes(b"x")
            sha = _sha("legado.mp4")
            (mdir / "legado.mp4.meta.json").write_text(json.dumps({
                "schema": "video-meta/2", "technical": {"duration_s": 5.0, "sha1": sha},
                "defaults": {"license": "free", "ai_generated": False},
                "visual": {"description": "legacy crowd", "tags": ["crowd"], "read_by": "tester 2026-12-15"}}), encoding="utf-8")
            idx = RU.build_index(root)
            self.assertEqual([i["nome"] for i in idx], ["legado.mp4"])
            self.assertEqual(idx[0]["origem"], "cortes/C01")


def _reaponta_legado(settings_dir: Path, legado: Path) -> None:
    """`write_settings` fixa legado='content'; este teste precisa da raiz legada tmp."""
    import yaml
    p = settings_dir / "paths.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["roots"]["legado"] = legado.as_posix()
    p.write_text(yaml.safe_dump(d), encoding="utf-8")


class GuardaRootsEAvisos(unittest.TestCase):
    """Fix round 1 (revisão I1/I2 + minors M3/M4): guarda sobre roots() (saida+legado), degradação
    da projeção sempre com aviso nomeado (nunca silêncio), flag dur_desconhecida, dedup por caminho."""

    def test_campanha_sob_raiz_legada_entra_na_projecao(self):
        fx = CatalogoVisivel(methodName="test_sidecar_legado_de_cortes_continua_no_indice")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            _, _, ctx, sha = fx._fixture(tmp)
            legado = tmp / "legado"
            camp_leg = legado / "podcast" / "show" / "camp"
            (camp_leg / "assets" / "ep1" / "broll").mkdir(parents=True)
            (camp_leg / "assets" / "ep1" / "_manifest").mkdir(parents=True)
            _reaponta_legado(tmp / "settings", legado)
            with ctx:
                idx = RU.build_index(camp_leg)
            self.assertIn("ali-tyson-1990.mp4", [i["nome"] for i in idx])

    def test_fora_das_raizes_projecao_degrada_com_aviso(self):
        with tempfile.TemporaryDirectory() as tmp:
            _lib_um(Path(tmp))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                idx = RU.build_index(Path(tmp))   # tmp fora de roots.saida/roots.legado configurados
            self.assertIn("projeção do catálogo", buf.getvalue())
            self.assertEqual([i["nome"] for i in idx], ["canelo.mp4"])   # varredura segue funcionando

    def test_falha_da_projecao_default_avisa_e_segue(self):
        fx = CatalogoVisivel(methodName="test_sidecar_legado_de_cortes_continua_no_indice")
        with tempfile.TemporaryDirectory() as tmp:
            camp, _, ctx, _ = fx._fixture(Path(tmp))
            with ctx, mock.patch.object(RU.api, "projection", side_effect=OSError("boom disco")):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    idx = RU.build_index(camp)
            self.assertEqual(idx, [])
            self.assertIn("projeção do catálogo falhou", buf.getvalue())
            self.assertIn("boom disco", buf.getvalue())

    def test_falha_da_projecao_explicita_levanta_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(RU.api, "projection", side_effect=OSError("boom disco")):
                with self.assertRaisesRegex(SystemExit, "projeção do catálogo"):
                    RU.build_index(Path(tmp), catalog_sources={})

    def test_dur_desconhecida_quando_sem_duracao(self):
        with tempfile.TemporaryDirectory() as tmp:
            _lib_um(Path(tmp), dur=None)
            idx = RU.build_index(Path(tmp))
            self.assertIsNone(idx[0]["dur_s"])
            self.assertTrue(idx[0]["flags"]["dur_desconhecida"])
            r = RU.rank(_pt("Canelo", busca="Canelo ring"), idx)   # sem duração: aceita, como hoje (R1)
            self.assertTrue(r[0]["flags"]["dur_desconhecida"])
        with tempfile.TemporaryDirectory() as tmp:
            _lib_um(Path(tmp), dur=6.0)
            idx = RU.build_index(Path(tmp))
            self.assertNotIn("dur_desconhecida", idx[0]["flags"])

    def test_dedup_mesmo_arquivo_ref_path_e_asset(self):
        from core.hashing import sha1_file
        from factories.assets import catalog
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "cortes" / "C01" / "assets" / "_manifest"
            mdir.mkdir(parents=True)
            arq = root / "cortes" / "C01" / "assets" / "legado.mp4"
            arq.write_bytes(b"x")
            (mdir / "legado.mp4.meta.json").write_text(json.dumps({
                "schema": "video-meta/2", "technical": {"duration_s": 5.0},   # SEM sha1: ref = caminho
                "defaults": {"license": "free", "ai_generated": False},
                "visual": {"description": "legacy crowd", "tags": ["crowd"], "read_by": "tester 2026-12-15"}}), encoding="utf-8")
            sha = sha1_file(arq)
            (root / "manifesto.json").write_text(json.dumps({
                "schema": "assets/2", "updated": "2026-12-15T00:00:00",
                "items": {sha: {"id": sha, "type": "video", "path": "cortes/C01/assets/legado.mp4",
                                "name": "legado.mp4", "ext": ".mp4", "license": "free", "ai_generated": False,
                                "duration_s": 5.0, "missing": False,
                                "visual": {"description": "legacy crowd", "tags": ["crowd"],
                                           "read_by": "tester 2026-12-15", "sensitive": ""}}}}), encoding="utf-8")
            sources = {"assets_root": root, "saida": root, "catalogo": root / "bibcat" / "_catalogo"}
            catalog.build(sources)
            idx = RU.build_index(root, catalog_sources=sources)
            self.assertEqual([i["nome"] for i in idx], ["legado.mp4"])   # 1 item, não 2 (path-ref + asset:)


if __name__ == "__main__":
    unittest.main()
