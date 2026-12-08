"""Testes do agente de seleção e avaliação de intenção (F9 / G9.5-G9.11).

  - fx_selector: 2 passos, âncora unit+word (nunca segundos), 1 reparo + descarte.
  - Replay determinístico (G9.11): mesma resposta gravada -> mesma saída.
  - Passo 1 <= 1.500 tokens, índice <= 6.000 chars (G9.10 / G6.5).
  - effects eval com rótulos: alucinação após validação = 0 (G9.6), antes <= 5% (G9.7).
"""
import sys
import json
import tempfile
import unittest
from pathlib import Path
from argparse import Namespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings
from factories.effects.core.registry import Registry
from factories.effects.agents.fx_selector import Selecionador, _ClienteFixo, COD_SEGUNDOS

REG = Registry.discover()


def _index_texto() -> str:
    linhas = []
    for eid in sorted(REG.effects.keys()):
        eff = REG.effects[eid]
        if eff.ai_selectable:
            sem = eff.semantics or {}
            resumo = sem.get("llm_summary", "")[:60]
            linhas.append(f"{eid} | slot={eff.slot} | {resumo}")
    return "\n".join(linhas)


CANDIDATOS = [
    {"detector": "lexicon:broll_eventos", "unit": "u0001", "word": "weigh", "termo": "weigh in", "forca": 4.0},
    {"detector": "person_first_mention", "unit": "u0005", "word": "david", "termo": "David Benavidez", "forca": 5.0},
    {"detector": "emphasis_word", "unit": "u0009", "word": "DIZ", "termo": "DIZ", "forca": 3.5},
]
UNIDADES = {"u0001": "weigh in", "u0005": "david benavidez", "u0009": "DIZ"}

RESP_STEP1 = json.dumps({
    "escolhas": [{"use": "macro.broll.smooth@1", "anchor": {"unit": "u0001", "word": "weigh"}, "porque": "evento filmável"}],
    "descartes": [{"candidato": CANDIDATOS[1], "motivo": "sem b-roll necessário"}],
})
RESP_STEP2 = json.dumps({
    "use": "macro.broll.smooth@1", "anchor": {"unit": "u0001", "word": "weigh"},
    "params": {"asset": "asset:000000000001"}, "porque": "evento filmável",
})


class TestSelecionador(unittest.TestCase):
    def test_passo1_escolhe_efeito_e_ancora_por_unidade(self):
        sel = Selecionador(registry=REG, index_texto=_index_texto(),
                           client=_ClienteFixo([RESP_STEP1, RESP_STEP2]))
        res = sel.selecionar(CANDIDATOS, UNIDADES)
        self.assertEqual(len(res["escolhas"]), 1)
        esc = res["escolhas"][0]
        self.assertEqual(esc["use"], "macro.broll.smooth@1")
        self.assertEqual(esc["anchor"], {"unit": "u0001", "word": "weigh"})
        self.assertEqual(esc["porque"], "evento filmável")
        self.assertIn("origem", esc)

    def test_nao_devolve_segundos_g95(self):
        com_segundos = json.dumps({
            "escolhas": [{"use": "macro.broll.smooth@1",
                          "anchor": {"unit": "u0001", "word": "weigh", "at": 2.5},
                          "porque": "x"}],
            "descartes": [],
        })
        sel = Selecionador(registry=REG, index_texto=_index_texto(),
                           client=_ClienteFixo([com_segundos, RESP_STEP2]))
        res = sel.selecionar(CANDIDATOS, UNIDADES)
        self.assertEqual(len(res["escolhas"]), 0, "resposta com segundos deve ser descartada")
        self.assertGreaterEqual(res["reparo"], 1)

    def test_efeito_nao_esta_no_indice_eh_descartado(self):
        fora = json.dumps({
            "escolhas": [{"use": "video.inexistente@1", "anchor": {"unit": "u0001", "word": "x"}, "porque": "x"}],
            "descartes": [],
        })
        sel = Selecionador(registry=REG, index_texto=_index_texto(),
                           client=_ClienteFixo([fora]))
        res = sel.selecionar(CANDIDATOS, UNIDADES)
        self.assertEqual(len(res["escolhas"]), 0)

    def test_replay_deterministico_g911(self):
        def roda():
            sel = Selecionador(registry=REG, index_texto=_index_texto(),
                               client=_ClienteFixo([RESP_STEP1, RESP_STEP2]))
            return sel.selecionar(CANDIDATOS, UNIDADES)
        r1 = roda()
        r2 = roda()
        self.assertEqual(r1["escolhas"], r2["escolhas"])
        self.assertEqual(r1["descartes"], r2["descartes"])

    def test_indice_dentro_limite_g910(self):
        self.assertLessEqual(len(_index_texto()), 6000)

    def test_tokens_passo1_dentro_limite_g910(self):
        sel = Selecionador(registry=REG, index_texto=_index_texto(),
                           client=_ClienteFixo([RESP_STEP1, RESP_STEP2]))
        sel.selecionar(CANDIDATOS, UNIDADES)
        self.assertLessEqual(sel.tokens_passo1, 1500)

    def test_um_reparo_entao_descarte(self):
        invalido = json.dumps({"escolhas": [{"use": "macro.broll.smooth@1"}], "descartes": []})
        # passo 1 sem anchor -> invalido; reparo repete (mesma resposta invalida) -> descarte
        sel = Selecionador(registry=REG, index_texto=_index_texto(),
                           client=_ClienteFixo([invalido]))
        res = sel.selecionar(CANDIDATOS, UNIDADES)
        self.assertEqual(len(res["escolhas"]), 0)
        self.assertGreaterEqual(res["reparo"], 1)


# ------------------------------ eval-effects (G9.6 / G9.7) ------------------------------

def _monta_campanha(tmp: Path | str, nome: str = "meu-camp"):
    tmp = Path(tmp)
    s = tmp / "settings"
    s.mkdir(parents=True, exist_ok=True)
    saida = str(tmp / "saida").replace("\\", "/")
    (s / "paths.yaml").write_text(
        'roots:\n  saida: "' + saida + '"\n  legado: "content"\n  biblioteca: ""\n'
        'pastas:\n  bruto: "bruto"\n  cortes: "cortes"\n  transcricao: "transcricao"\n  documentos: "documentos"\n  assets: "assets"\n'
        'interno: ".clippia"\ninternas:\n  runs: "runs"\n  avaliacao: "avaliacao"\n  cameras: "cameras"\n  identidade: "identidade"\n  cache: "cache"\n',
        encoding="utf-8",
    )
    (s / "naming.yaml").write_text(
        "fontes:\n  download: \"raw.mp4\"\n  exportado: \"edited.mp4\"\n"
        "clipes:\n  prefixo: \"C\"\n  metadados: \"_fontes\"\n  assets: \"assets\"\n  manifesto: \"_manifest\"\n"
        "documentos:\n  regras: \"REGRAS.md\"\n  fontes: \"fontes.yaml\"\n",
        encoding="utf-8",
    )
    (s / "campaigns.yaml").write_text(f"aliases:\n  {nome}: \"x/{nome}\"\n", encoding="utf-8")
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = s
    settings.reload()
    camp = tmp / "saida" / "x" / nome
    (camp / "documentos").mkdir(parents=True, exist_ok=True)
    (camp / "cortes").mkdir(parents=True, exist_ok=True)
    return camp, antigo


class TestEvalEfeitos(unittest.TestCase):
    def _escreve_review(self, c, clip, efeitos, faltou=None):
        from core.cliplayout import clip_dir
        meta = clip_dir(c, clip) / "_fontes" / "a"
        meta.mkdir(parents=True, exist_ok=True)
        rev = {"schema": "clip-review/1", "clip": clip, "saida": "simple-plus",
               "mp4_sha1": "aa", "clip_json_sha1": "bb",
               "atual": {"estado": "aprovado"}, "efeitos": efeitos, "faltou": faltou or [],
               "historico": []}
        import json as _json
        (meta / "review.json").write_text(_json.dumps(rev), encoding="utf-8")

    def test_alucinacao_apos_validacao_zero_g96(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(tmp)
            try:
                from factories.effects import cli as CLI
                from core.paths import Campaign
                c = Campaign.find("meu-camp")
                self._escreve_review(c, "C01", {"fx01": {"rotulo": "aceito"}})
                self._escreve_review(c, "C02", {"fx01": {"rotulo": "aceito"}})
                doc = CLI.cmd_eval_effects(Namespace(campaign="meu-camp", episode="episodio", conjunto_cego=""))
                # todos os efeitos escolhidos foram aceitos pelo usuário -> alucinação após validação = 0 (G9.6)
                self.assertEqual(doc["alucinacao_apos_validacao"], 0.0)
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()

    def test_alucinacao_antes_validacao_menor_que_5pc_g97(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(tmp)
            try:
                from factories.effects import cli as CLI
                from core.paths import Campaign
                c = Campaign.find("meu-camp")
                self._escreve_review(c, "C01", {"fx01": {"rotulo": "aceito"}})
                self._escreve_review(c, "C02", {"fx01": {"rotulo": "aceito"}})
                doc = CLI.cmd_eval_effects(Namespace(campaign="meu-camp", episode="episodio", conjunto_cego=""))
                self.assertLessEqual(doc["alucinacao_antes_validacao"], 0.05)
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


# --------------------------------------------- swarm-fx (G9.8) ---------------------------------------------

class TestSwarmFx(unittest.TestCase):
    def _monta_clip(self, c):
        """Cria clip C01 com clip.json, transcricao e documentos/gatilhos.yaml."""
        import json as _json
        from core.cliplayout import clip_dir
        (c.transcricao).mkdir(parents=True, exist_ok=True)
        # documentos/gatilhos.yaml (sem ele, swarm-fx sai com fx_sem_gatilhos)
        gatilhos = {
            "schema": "gatilhos/1", "campanha": c.name, "versao": 1,
            "busca": {"sufixo": "x", "aliases": ["x"]},
            "pessoas": [{"nome": "x", "alias": ["x"]}],
            "broll_eventos": ["weigh in"], "stoplist": ["respeito"],
        }
        (c.documento("gatilhos.yaml")).write_text(_json.dumps(gatilhos), encoding="utf-8")
        # transcricao/episodio.aligned.json
        ep = c.episode_id("episodio")
        (c.transcricao / f"{ep}.aligned.json").write_text(
            _json.dumps({"segments": [{"words": [
                {"w": "weigh", "s": 1.0, "e": 1.2}, {"w": "in", "s": 1.2, "e": 1.4}]}]}),
            encoding="utf-8",
        )
        # cortes/001 Qualquer Titulo/_fontes/a/clip.json (resolvido por "C01")
        clip_folder = clip_dir(c, "001 Qualquer Titulo")
        meta = clip_folder / "_fontes" / "a"
        meta.mkdir(parents=True, exist_ok=True)
        (meta / "clip.json").write_text(_json.dumps({
            "schema": "clip/1", "id": "C01", "campaign": c.name, "episode": ep,
            "recipe": "podcasts/standard-interludes", "segments": [[0.0, 10.0]],
        }), encoding="utf-8")

    def test_swarm_fx_grava_draft_e_preflight_sem_render(self):
        """G9.8: swarm-fx grava clip-ai-draft.json (ai_draft=true) e roda --preflight-only, sem render."""
        import json as _json
        from unittest import mock
        from factories.effects import cli as CLI

        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(tmp)
            try:
                from core.paths import Campaign
                c = Campaign.find("meu-camp")
                self._monta_clip(c)

                # Selecionador fixo (sem LLM real) -> um efeito escolhido
                escolha = {
                    "escolhas": [{"use": "macro.broll.smooth@1",
                                  "anchor": {"unit": "u0000", "word": "weigh"}, "porque": "evento"}],
                    "descartes": [],
                }

                preflight_criado = []
                def fake_run(cmd, **kwargs):
                    if "--preflight-only" in cmd:
                        preflight_criado.append(cmd)
                        # simula preflight.md gravado pelo render real
                        p = Path(cmd[cmd.index("--spec") + 1]).parent / "preflight.md"
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text("pre-fake", encoding="utf-8")
                        class R:
                            returncode = 0
                            stdout = ""
                        return R()
                    raise AssertionError("render nao deve ser chamado: " + str(cmd))

                sel_fix = {"escolhas": [
                    {"id": "fx001", "use": "macro.broll.smooth@1",
                     "anchor": {"unit": "u0000", "word": "weigh"},
                     "params": {"asset": "asset:000000000001"}, "porque": "evento", "origem": "ia"}],
                    "descartes": [], "reparo": 0, "tokens_passo1": 50,
                }

                with mock.patch("factories.effects.cli.subprocess.run", side_effect=fake_run), \
                     mock.patch.object(CLI.Selecionador, "selecionar", return_value=sel_fix):
                    res = CLI.cmd_swarm_fx(Namespace(
                        campaign="meu-camp", episode="episodio", clip="C01", resposta_gravada="replay-swarm-fx"))

                from core.cliplayout import artifact, clip_dir
                draft = artifact(clip_dir(c, "C01"), "C01", "", "clip-ai-draft.json")
                self.assertTrue(draft.exists(), "clip-ai-draft.json não gravado")
                dados = _json.loads(draft.read_text(encoding="utf-8"))
                self.assertTrue(dados.get("ai_draft"), "ai_draft deve ser true")
                self.assertEqual(len(dados.get("efeitos", [])), 1)
                self.assertEqual(dados["efeitos"][0]["use"], "macro.broll.smooth@1")
                self.assertEqual(dados["efeitos"][0]["anchor"], {"unit": "u0000", "word": "weigh"})
                self.assertTrue(preflight_criado, "--preflight-only nao foi invocado")
                self.assertTrue(any("--preflight-only" in cmd for cmd in preflight_criado))
                preflight_md = clip_dir(c, "C01") / "_fontes" / "a" / "preflight.md"
                self.assertTrue(preflight_md.exists(), "preflight.md nao gravado")
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


if __name__ == "__main__":
    unittest.main()
