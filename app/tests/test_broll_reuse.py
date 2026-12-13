"""Reaproveitamento da biblioteca de B-roll: índice só leitura, ranking por palavra-chave, janelas por src_start (F6 do PRD swarm-simplificacao)."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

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
        meta = {"schema": "video-meta/1", "tecnico": {"sha1": sha, "dur_s": dur}, "defaults": {"ia_gerado": nome == "ia.mp4"},
                "visual": {"acao": acao, "tags": tags}}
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
        meta = {"schema": "video-meta/1", "tecnico": {"sha1": sha, "dur_s": dur}, "defaults": {"ia_gerado": False},
                "visual": {"acao": acao, "tags": tags, "domains": domains, "not_for": not_for}}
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


if __name__ == "__main__":
    unittest.main()
