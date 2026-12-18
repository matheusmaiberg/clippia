"""broll.md: formato fixo (parse/render), consumo (to_items/carregar), cadência de 5 s da receita cheio-limpa e a trava (F6 do PRD swarm-simplificacao)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_plan as BP, preflight  # noqa: E402
from factories.edit import helpers, recipe as R  # noqa: E402

HEADER = "# Plano de B-roll — 007 Teste (versão a)\nClipe: m007 · duração final 41,2 s\n\nPreencher: `clippia download-asset ...`"
ROWS = [
    {"n": 1, "inicio": 3.10, "fim": 5.10, "palavra": "Canelo", "mostrar": "Canelo entrando no ringue", "busca": "Canelo Alvarez ring walk",
     "arquivo": "canelo-walk.mp4", "src_start": 12.0, "status": "ok"},
    {"n": 2, "inicio": 8.25, "fim": 10.25, "palavra": "money", "mostrar": "maços de dólar", "busca": "boxing purse money", "arquivo": None, "src_start": None, "status": "pendente"},
    {"n": 3, "inicio": 13.4, "fim": 15.4, "palavra": "Bivol", "mostrar": "cinturão", "busca": "Bivol belt", "arquivo": None, "src_start": None, "status": "sem_material"},
]
PLUS = {"broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0}}


def _mk(*p):
    return [{"start": a, "end": a + 2.0} for a in p]


class Formato(unittest.TestCase):
    def test_parse_render_ida_e_volta(self):
        txt = BP.render(ROWS, HEADER)
        h, rows = BP.parse_doc(txt)
        self.assertEqual(h, HEADER)
        self.assertEqual(BP.render(rows, h), txt)                 # byte-idêntico
        self.assertEqual(BP.render(BP.parse(BP.render(rows, h)), h), txt)
        self.assertEqual([r["status"] for r in rows], ["ok", "pendente", "sem_material"])
        self.assertIsNone(rows[1]["arquivo"])
        self.assertEqual(rows[0]["src_start"], 12.0)

    def test_pipe_no_texto_nao_quebra_a_tabela(self):
        r = [{**ROWS[1], "mostrar": "a | b"}]
        self.assertEqual(BP.parse(BP.render(r))[0]["mostrar"], "a / b")

    def test_parse_linha_ruim_da_erro_com_numero(self):
        txt = BP.render(ROWS, HEADER)
        linhas = txt.split("\n")
        k = next(i for i, ln in enumerate(linhas) if ln.startswith("| 2 |"))
        casos = {
            "status": linhas[k].replace("pendente", "feito"),
            "inicio": linhas[k].replace("8.25", "abc"),
            "cols": linhas[k] + " extra |",
            "ordem": linhas[k].replace("10.25", "8.00"),
            "ok_sem_arquivo": linhas[k].replace("pendente", "ok"),
        }
        for nome, nova in casos.items():
            ruim = "\n".join(linhas[:k] + [nova] + linhas[k + 1:])
            with self.assertRaises(BP.PlanoInvalido, msg=nome) as cm:
                BP.parse(ruim)
            self.assertEqual(cm.exception.linha, k + 1, nome)
            self.assertIn(f"linha {k + 1}", str(cm.exception))
        with self.assertRaises(BP.PlanoInvalido):
            BP.parse("# sem tabela\n")

    def test_to_items_so_ok_com_arquivo(self):
        it = BP.to_items(ROWS)
        self.assertEqual(len(it), 1)
        self.assertEqual((it[0]["file"], it[0]["start"], it[0]["end"], it[0]["src_start"]), ("canelo-walk.mp4", 3.1, 5.1, 12.0))
        self.assertEqual(BP.to_items(ROWS, existe=lambda n: False), [])

    def test_rf6_to_items_emite_t_palavra_tipo_consulta_quando_a_linha_tem(self):
        from factories.edit import broll_texts as BT
        self.assertIs(BP.textos_do_plano, BT.textos_do_plano)                # shim do split preservado
        linhas = BP.linhas([{"inicio": 3.8, "fim": 5.8, "palavra": "belt", "t": 4.0, "contexto": "ctx", "busca_codigo": "championship belt", "tipo": "evento"}])
        self.assertEqual((linhas[0]["t_palavra"], linhas[0]["tipo"], linhas[0]["consulta"]), (4.0, "evento", "championship belt"))
        ok = [{**linhas[0], "arquivo": "belt.mp4", "src_start": 1.0, "status": "ok"}]
        it = BP.to_items(ok)
        self.assertEqual((it[0]["t_palavra"], it[0]["tipo"], it[0]["consulta"]), (4.0, "evento", "championship belt"))
        antigo = BP.to_items(ROWS)                                           # linha do `.md` (sem os campos): saída de antes, sem chave nova
        self.assertEqual(set(antigo[0]), {"file", "start", "end", "src_start", "termo"})

    def test_caminho_na_pasta_da_versao(self):
        with tempfile.TemporaryDirectory() as d:
            p = BP.path(Path(d) / "007 Teste", "a")
            self.assertEqual((p.parent.name, p.parent.parent.name, p.name), ("a", "_fontes", "broll.md"))


class Trava(unittest.TestCase):
    def _plano(self, rows, existe=lambda n: True):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "broll.md"
            p.write_text(BP.render(rows, HEADER), encoding="utf-8")
            return BP.carregar(p, existe)

    def test_pendente_trava(self):
        pl = self._plano(ROWS)
        cod = [(f["nivel"], f["codigo"]) for f in pl["achados"]]
        self.assertEqual(cod, [("ERRO", "broll_pendente")])
        self.assertIn("boxing purse money", pl["achados"][0]["msg"])
        self.assertIn("broll_pendente", preflight.BROLL_TRAVA)

    def test_ok_com_arquivo_ausente_e_pendente(self):
        pl = self._plano([ROWS[0]], existe=lambda n: False)
        self.assertEqual([f["codigo"] for f in pl["achados"]], ["broll_pendente"])
        self.assertEqual(pl["items"], [])

    def test_sem_material_nao_cobre(self):
        pl = self._plano([ROWS[2]])
        self.assertEqual(pl["achados"], [])
        self.assertEqual(pl["items"], [])
        cod = [f["codigo"] for f in preflight.broll_findings({"broll": pl["items"]}, PLUS, 20.0)]
        self.assertEqual(cod, ["broll_obrigatorio"])
        cod = [f["codigo"] for f in preflight.broll_findings({"broll": _mk(3.0)}, PLUS, 20.0)]      # um ok + um sem_material no meio: a lacuna acusa
        self.assertEqual(cod, ["broll_lacuna"])

    def test_plano_invalido_e_erro(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "broll.md"
            p.write_text("| n | x |\n|---|---|\n", encoding="utf-8")
            pl = BP.carregar(p)
        self.assertEqual([f["codigo"] for f in pl["achados"]], ["broll_plano_invalido"])
        self.assertIn("broll_plano_invalido", preflight.BROLL_TRAVA)

    def test_ignore_broll_libera(self):
        for c in ("broll_pendente", "broll_plano_invalido", "broll_lacuna"):
            self.assertIn(c, preflight.BROLL_TRAVA)           # só `--ignore-broll` libera; `--ignore-preflight` não
        for c in ("broll_ia", "broll_ausente", "broll_plano_ignorado"):
            self.assertNotIn(c, preflight.BROLL_TRAVA)

    def test_clip_json_manual_manda(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "broll.md"
            p.write_text(BP.render(ROWS, HEADER), encoding="utf-8")
            manual = {"broll": [{"file": "x.mp4", "start": 5.0, "end": 7.0, "src_start": 0}]}
            spec_b, ach = helpers._plano_broll(None, manual, PLUS, Path(d), p)
            self.assertIs(spec_b, manual)
            self.assertEqual([(f["nivel"], f["codigo"]) for f in ach], [("AVISO", "broll_plano_ignorado")])
            spec_b, ach = helpers._plano_broll(None, {}, {"broll": {"enabled": False}}, Path(d), p)    # receita sem B-roll: ignora o plano
            self.assertEqual((spec_b, ach), ({}, []))


class Cadencia(unittest.TestCase):
    def test_cadencia_5s_simple_plus(self):
        cod = lambda b, d: [x["codigo"] for x in preflight.broll_findings({"broll": b}, PLUS, d)]
        self.assertEqual(cod(_mk(5.0), 12.0), [])                     # 0-5 (5 s) e 7-12 (5 s): passa
        self.assertEqual(cod(_mk(5.0), 12.6), ["broll_lacuna"])       # 7-12,6 = 5,6 s de fala
        self.assertEqual(cod(_mk(5.5), 12.5), ["broll_lacuna"])       # 0-5,5 = 5,5 s
        self.assertEqual(cod(_mk(5.0, 12.0), 19.0), [])               # 2 s de B-roll + 5 s de fala = 7 s início a início passa
        self.assertEqual(cod(_mk(5.0, 12.2), 19.0), ["broll_lacuna"])
        self.assertEqual(cod(_mk(5.0, 10.0), 17.0), [])               # 3 s de fala entre os dois: início a início 5 s = limite, sem AVISO
        self.assertEqual(cod(_mk(5.0, 9.0), 16.0), ["broll_proximo"])  # só 2 s de fala: abaixo do spacing de 3 s (AVISO)

    def test_outras_receitas_mantem_15s(self):
        self.assertEqual(preflight.broll_cadencia({"broll": {"enabled": True}}), (15.0, 2.0, 4.0))
        self.assertEqual(preflight.broll_cadencia(None), (15.0, 2.0, 4.0))
        cod = [x["codigo"] for x in preflight.broll_findings({"broll": _mk(5.0)}, {"broll": {"enabled": True}}, 20.0)]
        self.assertEqual(cod, [])                                      # 7-20 = 13 s <= 15
        for nome in ("podcasts/dividido", "podcasts/standard"):
            try:
                rec = R.load(nome)
            except (SystemExit, FileNotFoundError):
                continue
            self.assertEqual(preflight.broll_cadencia(rec), (15.0, 2.0, 4.0), nome)

    def test_receita_simple_plus_declara_a_cadencia(self):
        rec = R.load("podcasts/cheio/limpa")
        self.assertEqual(preflight.broll_cadencia(rec), (5.0, 2.0, 3.0))
        from factories.edit import broll_slots, validar
        p = broll_slots.params(rec)
        self.assertEqual((p["gap_max_s"], p["spacing_s"], p["density_cap_s"], p["max_s"]), (5.0, 3.0, 5.0, 2.0))
        self.assertEqual([f for f in validar.validate_recipe(rec) if f["nivel"] == "ERRO"], [])


class IdentidadeEMescla(unittest.TestCase):
    """RF3/RF4/RF8 (F2): identidade receita-aware, `mesclar` validado com aviso, sugestões no retorno."""

    def _montar(self, d, recipe, textos_fn, indice=None):
        from types import SimpleNamespace
        class C:
            name = "fake"
            root = Path(d)

            def documento(self, nome):
                raise AssertionError("gatilhos injetados: documento() não pode ser chamado")
        words = [{"w": w, "s": round(i * 0.4, 2), "e": round(i * 0.4 + 0.35, 2)} for i, w in enumerate(
            "Canelo fought Bivol at the arena in Las Vegas and the money was huge for everybody there. "
            "Then the champion walked into the ring with the belt and the crowd went crazy before the bell. "
            "After that he trained at the gym every morning for the rematch with the old coach and his brother.".split())]
        gat = SimpleNamespace(busca_sufixo="", pessoas=[], broll_eventos=[], stoplist=set())
        md = Path(d) / "broll.md"
        res = BP.montar_plano_broll(C(), textos_fn, {"segments": [[0.0, words[-1]["e"]]]}, recipe, words, md,
                                    cid="C99", mid="m001", titulo="T", versao="a", numero=99,
                                    indice=[] if indice is None else indice, gatilhos=gat, registro={})
        return res, md

    def test_rf3_trocar_cada_invalida_o_plano_anterior(self):
        chamadas = []

        def textos(pts):
            chamadas.append(len(pts))
            return {k: {"mostrar": "cena", "busca": "busca"} for k in range(len(pts))}, "m", None

        base = {"speed": 1.0, "broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0}}
        outro = {**base, "broll": {**base["broll"], "cada_s": 17.0}}
        with tempfile.TemporaryDirectory() as d:
            r1, md = self._montar(d, base, textos)
            h1 = md.read_text(encoding="utf-8")
            r_same, _ = self._montar(d, base, textos)               # mesma receita: reaproveita sem IA
            r2, _ = self._montar(d, outro, textos)                  # mesma linha do tempo, outra receita
            h2 = md.read_text(encoding="utf-8")
        self.assertTrue(r1["regerado"])                             # 1ª geração
        self.assertFalse(r_same["regerado"])                        # identidade bate: plano antigo vale
        self.assertTrue(r2["regerado"])                             # identidade divergiu: não reaproveita como `igual`
        self.assertNotEqual(h1.splitlines()[2], h2.splitlines()[2])
        self.assertEqual(len(chamadas), 2)                          # IA só na 1ª e na montagem com outra receita

    def test_rf4_mesclar_so_preserva_fim_conferido_e_arquivo_valido(self):
        nova = [{"n": 1, "inicio": 3.8, "fim": 5.8, "palavra": "belt", "mostrar": "x", "busca": "y", "arquivo": None, "src_start": None, "status": "pendente"}]
        indice_ok = [{"arquivo": "belt.mp4", "nome": "belt.mp4", "dur_s": 8.0, "termos": {},
                      "flags": {"revisado_humano": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        velha_ok = {"n": 1, "inicio": 3.8, "fim": 5.8, "palavra": "belt", "mostrar": "velho", "busca": "y",
                    "arquivo": "belt.mp4", "src_start": 1.0, "status": "ok"}
        avisos = []
        out = BP.mesclar(nova, [velha_ok], indice=indice_ok, avisos=avisos)
        self.assertEqual((out[0]["status"], out[0]["arquivo"]), ("ok", "belt.mp4"))
        self.assertEqual(avisos, [])
        avisos = []                                                 # fim divergiu: volta a pendente com aviso nomeado
        out = BP.mesclar(nova, [{**velha_ok, "fim": 6.5}], indice=indice_ok, avisos=avisos)
        self.assertEqual(out[0]["status"], "pendente")
        self.assertTrue(any("não preservada" in a and "fim" in a for a in avisos))
        avisos = []                                                 # arquivo fora da porta do PRD-1: idem
        out = BP.mesclar(nova, [velha_ok], indice=[], avisos=avisos)
        self.assertEqual(out[0]["status"], "pendente")
        self.assertTrue(any("biblioteca" in a for a in avisos))

    def test_rf4_i2_nome_duplicado_no_indice_nao_rebaixa_ok_valido(self):
        # I2: dois itens com o mesmo `nome` — o 1º não é promovível, o 2º é. A linha guarda o nome:
        # basta um match promovível (o código antigo retornava no primeiro match por nome/base).
        nova = [{"n": 1, "inicio": 3.8, "fim": 5.8, "palavra": "belt", "mostrar": "x", "busca": "y", "arquivo": None, "src_start": None, "status": "pendente"}]
        flags_ruim = {"revisado_humano": False, "sensitive": False, "ai_generated": False, "licenca": "third-party"}
        flags_boa = {**flags_ruim, "revisado_humano": True}
        indice = [{"arquivo": "asset:111111111111", "nome": "belt.mp4", "dur_s": 8.0, "termos": {}, "flags": flags_ruim},
                  {"arquivo": "asset:222222222222", "nome": "belt.mp4", "dur_s": 8.0, "termos": {}, "flags": flags_boa}]
        velha = {"n": 1, "inicio": 3.8, "fim": 5.8, "palavra": "belt", "mostrar": "velho", "busca": "y",
                 "arquivo": "belt.mp4", "src_start": 1.0, "status": "ok"}
        avisos = []
        out = BP.mesclar(nova, [velha], indice=indice, avisos=avisos)
        self.assertEqual((out[0]["status"], out[0]["arquivo"]), ("ok", "belt.mp4"))
        self.assertEqual(avisos, [])
        # E o match exato por `arquivo` vence o nome: linha com o asset não promovível não herda o promovível homônimo.
        velha_ruim = {**velha, "arquivo": "asset:111111111111"}
        avisos = []
        out = BP.mesclar(nova, [velha_ruim], indice=indice, avisos=avisos)
        self.assertEqual(out[0]["status"], "pendente")
        self.assertTrue(any("biblioteca" in a for a in avisos))

    def test_rf8_candidatos_vao_para_o_retorno_nao_para_o_md(self):
        def textos(pts):
            return {k: {"mostrar": "cena belt", "busca": "belt"} for k in range(len(pts))}, "m", None

        indice = [{"arquivo": "asset:0123456789ab", "nome": "belt.mp4", "dur_s": 8.0, "termos": {"belt": 4.0},
                   "origem": "assets/ep", "flags": {"revisado_humano": False, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        recipe = {"speed": 1.0, "broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0}}
        with tempfile.TemporaryDirectory() as d:
            res, md = self._montar(d, recipe, textos, indice=indice)
            self.assertTrue(res["sugestoes"])                       # candidato não promovível aparece no retorno...
            self.assertNotIn("asset:0123456789ab", md.read_text(encoding="utf-8"))   # ...nunca no `.md`


class LotesIA(unittest.TestCase):
    """RF5/G3 (F3): lotes de 8 pontos; falha degrada só o lote; custo = lotes executados."""

    def _pts(self, n=20):
        return [{"palavra": f"w{i}", "contexto": "ctx", "busca_codigo": ""} for i in range(n)]

    def _ask(self, falhas):
        from types import SimpleNamespace
        chamadas = {"n": 0}

        def ask(capability, prompt_id, user, validate, **kw):
            chamadas["n"] += 1
            if chamadas["n"] in falhas:
                raise falhas[chamadas["n"]]
            ids = [ln.split(":")[0].lstrip("- ") for ln in user.splitlines() if ln.startswith("- p")]
            data = {"pontos": [{"id": i, "mostrar": "cena", "busca": "busca"} for i in ids]}
            self.assertIsNone(validate(data))
            return SimpleNamespace(data=data, model="modelo-lote")

        return ask, chamadas

    def test_budget_exceeded_degrada_so_o_lote_e_para(self):
        from core.llm_budget import BudgetExceeded
        from factories.edit import broll_texts as BT
        ask, chamadas = self._ask({2: BudgetExceeded("teto")})
        textos, modelo, erro, lotes = BT.textos_do_plano(ask, self._pts(20))
        self.assertEqual(sorted(textos), list(range(8)))             # só o 1º lote veio
        self.assertEqual(modelo, "modelo-lote")
        self.assertIn("BudgetExceeded", erro)
        self.assertEqual((lotes, chamadas["n"]), (2, 2))             # executados = tentados; o 3º lote nem chama

    def test_erro_de_um_lote_nao_derruba_os_outros(self):
        from factories.edit import broll_texts as BT
        ask, chamadas = self._ask({2: RuntimeError("modelo caiu")})
        textos, modelo, erro, lotes = BT.textos_do_plano(ask, self._pts(20))
        self.assertEqual(sorted(textos), list(range(8)) + list(range(16, 20)))
        self.assertIn("RuntimeError", erro)
        self.assertEqual((lotes, chamadas["n"]), (3, 3))

    def test_montar_com_budget_exceeded_gera_sem_ia_sem_falhar_e_conta_lotes(self):
        from core.llm_budget import BudgetExceeded
        from types import SimpleNamespace
        from factories.edit import broll_texts as BT

        def ask(capability, prompt_id, user, validate, **kw):
            raise BudgetExceeded("sem orçamento")

        class C:
            name = "fake"

            def documento(self, nome):
                raise AssertionError("gatilhos injetados")  # noqa: B904

        words = [{"w": " belt", "s": float(i), "e": float(i) + 0.4, "p": 1.0} for i in range(80)]
        recipe = {"speed": 1.0, "broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0}}
        gat = SimpleNamespace(busca_sufixo="", pessoas=[], broll_eventos=[], stoplist=set())
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "broll.md"
            res = BP.montar_plano_broll(C(), lambda pts: BT.textos_do_plano(ask, pts),
                                        {"segments": [[0.0, 80.0]]}, recipe, words, md,
                                        cid="C99", mid="m001", titulo="T", versao="a", numero=99,
                                        indice=[], gatilhos=gat, registro={})
            self.assertEqual(res["requisicoes_llm"], 1)               # 1 lote tentado, degradou, não chamou os outros
            self.assertTrue(res["sem_ia"])
            self.assertIn("BudgetExceeded", res["erro_llm"])
            _, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
            self.assertGreater(len(rows), 8)
            self.assertTrue(all("[sem_ia]" in r["mostrar"] for r in rows))   # clipe não falhou: plano saiu degradado


class InjecaoDependencias(unittest.TestCase):
    """RF7/G1: `montar_plano_broll` roda sem Campaign real quando índice/gatilhos/textos vêm injetados."""

    def test_montar_sem_campanha_real(self):
        from types import SimpleNamespace
        class CProibido:
            name = "fake"
            root = Path(tempfile.gettempdir())

            def documento(self, nome):
                raise AssertionError("documento() não pode ser chamado com gatilhos injetados")

        words = [{"w": " belt", "s": float(i), "e": float(i) + 0.4, "p": 1.0} for i in range(30)]
        recipe = {"speed": 1.0, "broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0}}
        gat = SimpleNamespace(busca_sufixo="", pessoas=[], broll_eventos=[], stoplist=set())
        textos = lambda pts: ({k: {"mostrar": "cena", "busca": "belt"} for k in range(len(pts))}, "modelo-x", None)  # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "broll.md"
            res = BP.montar_plano_broll(CProibido(), textos, {"segments": [[0.0, 30.0]]}, recipe, words, md,
                                        cid="C99", mid="m001", titulo="T", versao="a", numero=99,
                                        indice=[], gatilhos=gat, registro={})
            self.assertTrue(md.is_file())
            self.assertGreater(res["pontos"], 0)
            self.assertEqual(res["requisicoes_llm"], 1)
            _, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
            self.assertEqual(len(rows), res["pontos"])


if __name__ == "__main__":
    unittest.main()
