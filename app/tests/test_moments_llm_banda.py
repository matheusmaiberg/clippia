"""F11.6 / M4 — o prompt do caminho MANUAL (`moments llm-prepare`) usa a banda de duração da CAMPANHA.

O prompt v1 (`moments_v1.md`) está congelado por sha1 e dizia "25 a 45 s" com "mínimo 15, máximo 60"
escritos à mão (o README dos prompts proíbe hardcode de duração): com a banda 25-37 o modelo era chamado a
produzir 38-45 s e o `llm-ingest` DESCARTAVA esses momentos ("duração fora"). Agora o v2 (`moments_v2.md`)
toma a banda por placeholder (`{DUR_MIN}`/`{DUR_MAX}`/`{DUR_RULE}`) e o `llm-prepare` passa a campanha.

Cobre:
  (a) sem banda o prompt do `llm-prepare` diz 25 a 60 s (contrato global);
  (b) com banda 25-37/alvo 30 (campanha sintética) o prompt diz 25 a 37 s;
  (c) o `moments_v1.md` NÃO foi alterado e o índice registra o v2 com o sha1 certo;
  (d) o `llm-ingest` descarta momento fora da banda (comportamento que não pode quebrar);
  (e) nenhum sha1 de prompt existente mudou (cache do LLM do swarm intacto).

ZERO rede, ZERO LLM, ZERO escrita em campanha real: tudo em C:/Users/mathe/AppData/Local/Temp/opencode.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import prompt_store  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.moments import cli as mcli  # noqa: E402
from factories.moments import llm  # noqa: E402

PROMPTS = APP / "prompts"

# sha1 (corpo com quebras de linha normalizadas em LF) dos prompts JÁ EXISTENTES: publicar o v2 não pode
# mexer em nenhum deles — o sha1 do system renderizado entra na chave do cache do LLM do swarm.
SHA1_EXISTENTES = {
    "broll_plan_v1.md": "8c03c8584959afeeef2bc8438bc70bf7d10496df",
    "creator_v3.md": "703a8360766db3c7c8de847379435471454620ed",
    "dur_rule_v2.md": "d1a1c7c3943c338ad617bacb13cf3e640b9dcacb",
    "episode_map_v4.md": "682b462de7f80ab816258a190eb41b70c249a9dc",
    "fichas_v1.md": "bc58d91479fff1675bb501547c8cc61b1866dfaa",
    "fx_selector_v1.md": "46a451835771b93b0c89cfbdaa0fa3bf6749f5df",
    "moment_finder_v4.md": "1784fc85dbd268121186e55157458c7580b45cfe",
    "moments_v1.md": "e48b62009ceb01f0ebab6582337b752d1b90fd7c",
    "nota_v1.md": "e16193116b347f29a2c570a753d17f666b880300",
    "ping_v1.md": "dfa4720d63b01de6de49d8489f94ef62c898ddfa",
    "smoke_v1.md": "ee92ae1538609fdf96ba1191555c2382d2d4af27",
    "visual_check_v1.md": "1e21114709df7232759b84913a8c3aa14f68bb0d",
    "visual_planner_v1.md": "3bc5e2b226e7270f6cadbf8ed9b4fae2fb49f648",
}
SHA1_MOMENTS_V1 = SHA1_EXISTENTES["moments_v1.md"]

# 40 frases de 5 palavras: cada unidade (frase) dura 2,0 s (0,4 s por palavra).
FRASES = [
    "This is the first story", "We paid much that year", "He called me last night",
    "Nobody believed what had happened", "The price went up twice", "I remember that building downtown",
    "They offered me the job", "We lost everything one afternoon", "The contract was already signed",
    "That was the worst mistake", "He showed up with cash", "It sounded like a joke",
    "The lawyer gave us time", "We bought it for half", "Nobody knew what happened next",
    "The invoice arrived on friday", "All of that changed overnight", "She said the truth aloud",
    "The room went completely silent", "He signed the papers early",
    "The market was closed monday", "My old manager called me", "The box was much heavier",
    "We drove there at night", "The answer was hiding nearby", "He never told the truth",
    "The deadline was midnight sharp", "She laughed and changed subject", "The crowd went completely quiet",
    "We paid twice for mistakes", "His brother told the story", "The letter arrived on monday",
    "The lesson came too late", "The shop was empty tonight", "He tried to sound normal",
    "The number did not match", "We were the last standing", "She wanted it on record",
    "The engine stopped mid street", "Nobody wanted to go first",
]


def _sha1(p: Path) -> str:
    """sha1 do texto com CRLF normalizado: o checkout (core.autocrlf) não muda o hash."""
    return hashlib.sha1(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _transcricao() -> dict:
    """Transcrição sintética: 40 frases de 5 palavras (unidades de 2,0 s)."""
    assert all(len(f.split()) == 5 for f in FRASES), "cada frase precisa ter 5 palavras (unidade de 2,0 s)"
    words = []
    for i, frase in enumerate(FRASES):
        partes = frase.split()
        for j, w in enumerate(partes):
            s = i * 2.0 + j * 0.4
            texto = w + "." if j == len(partes) - 1 else w      # ponto final = quebra de frase do estágio `units`
            words.append({"w": texto, "s": round(s, 3), "e": round(s + 0.4, 3)})
    return {"duration": 80.0, "segments": [{"words": words}]}


def _campanha(tmp: Path, config: dict | None) -> Campaign:
    """Campanha sintética em Temp: `campanha.json` na raiz (sem config = contrato global)."""
    root = tmp / "camp"
    (root / "transcricao").mkdir(parents=True, exist_ok=True)
    (root / "transcricao" / "ep.json").write_text(json.dumps(_transcricao()), encoding="utf-8")
    if config is not None:
        (root / "campanha.json").write_text(json.dumps(config), encoding="utf-8")
    return Campaign(root=root)


def _args(**kw) -> SimpleNamespace:
    """Argumentos dos comandos `llm-prepare`/`llm-ingest` (o resto vem do default do parser)."""
    base = dict(campaign="camp", episode="ep", t_min=None, top=10, batch_min=20, check=False,
                executor="subagente", run="")
    base.update(kw)
    return SimpleNamespace(**base)


def _momento(u_start: str, u_end: str, hook: str) -> dict:
    """Momento CONTÍGUO (sem `parts`): o código calcula os segundos pelas unidades."""
    return {"u_start": u_start, "u_end": u_end, "hook": hook, "title": "A title in english",
            "reason": "because", "category": "historia"}


# -------------------------------------------------------------------------------------------------- (a) (b) o prompt
class PromptBandaTests(unittest.TestCase):
    def test_sem_banda_o_prompt_diz_25_a_60(self):
        """Sem campanha vale o contrato global (25-60 s): o texto antigo ("25 a 45 s") estava errado."""
        texto = llm.render_prompt(0.0)
        self.assertIn("25 a 60 s", texto)
        self.assertNotIn("25 a 45", texto)
        self.assertNotIn("{DUR_MIN}", texto)
        self.assertNotIn("{DUR_MAX}", texto)

    def test_com_banda_25_37_o_prompt_diz_25_a_37(self):
        """Campanha sintética com banda 25-37/alvo 30: o prompt pede exatamente a banda dela."""
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            texto = llm.render_prompt(0.0, c)
        self.assertIn("25 a 37 s", texto)
        self.assertNotIn("25 a 60 s", texto)
        self.assertNotIn("{DUR_MIN}", texto)
        self.assertNotIn("{DUR_MAX}", texto)

    def test_o_prompt_nao_tem_numero_de_duracao_escrito_a_mao(self):
        """A banda (e o gancho) vêm por placeholder; nenhum número de duração no texto."""
        corpo = (PROMPTS / "moments_v2.md").read_text(encoding="utf-8")
        self.assertIn("{DUR_MIN}", corpo)
        self.assertIn("{DUR_MAX}", corpo)
        self.assertIn("{DUR_RULE}", corpo)
        for texto in ("25 a 45", "mínimo 15", "máximo 60"):
            self.assertNotIn(texto, corpo)
        # genérico: sem nome de campanha, pessoa ou episódio
        for nome in ("Foreman", "Ali", "ryan-serhant", "Shannon Briggs"):
            self.assertNotIn(nome, corpo)


# -------------------------------------------------------------------------------------------------- (a) (b) o comando llm-prepare
class LlmPrepareBandaTests(unittest.TestCase):
    def _prompt_do_run(self, c: Campaign) -> str:
        with mock.patch("core.paths.Campaign.find", return_value=c):
            mcli.cmd_llm_prepare(_args())
        prompts = sorted(c.runs.glob("*/prompt.md"))
        self.assertEqual(len(prompts), 1)
        return prompts[0].read_text(encoding="utf-8")

    def test_llm_prepare_sem_banda_diz_25_a_60(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), None)
            texto = self._prompt_do_run(c)
        self.assertIn("25 a 60 s", texto)
        self.assertNotIn("25 a 45", texto)

    def test_llm_prepare_com_banda_diz_25_a_37(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            texto = self._prompt_do_run(c)
        self.assertIn("25 a 37 s", texto)
        self.assertNotIn("25 a 60 s", texto)

    def test_llm_prepare_grava_o_sha1_do_prompt_renderizado(self):
        """O `llm_meta.json` guarda o sha1 do prompt QUE FOI GERADO (com a banda da campanha)."""
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            with mock.patch("core.paths.Campaign.find", return_value=c):
                mcli.cmd_llm_prepare(_args())
            meta = json.loads(sorted(c.runs.glob("*/llm_meta.json"))[0].read_text(encoding="utf-8"))
            esperado = llm.render_prompt(meta["t_min"], c)
        self.assertEqual(meta["prompt_sha1"], hashlib.sha1(esperado.encode("utf-8")).hexdigest())


# -------------------------------------------------------------------------------------------------- (c) (e) congelamento
class CongelamentoTests(unittest.TestCase):
    def test_v1_nao_mudou_e_o_indice_tem_o_v2_com_o_sha1_certo(self):
        v1 = PROMPTS / "moments_v1.md"
        v2 = PROMPTS / "moments_v2.md"
        self.assertEqual(_sha1(v1), SHA1_MOMENTS_V1)                 # v1 congelado: não mudou um byte
        indice = json.loads((PROMPTS / "index.json").read_text(encoding="utf-8"))
        entrada = indice["prompts"]["moments_v2"]
        self.assertEqual(entrada["id"], "moments")
        self.assertEqual(entrada["version"], "2")
        self.assertEqual(entrada["inputs"], ["T_MIN"])
        self.assertEqual(entrada["sha1"], _sha1(v2))
        p = prompt_store.load("moments", 2)                          # o prompt_store aceita o v2
        self.assertEqual(p.version, 2)
        self.assertEqual(prompt_store.problems(p.path), [])
        self.assertEqual(prompt_store.load("moments", 1).sha1, hashlib.sha1(v1.read_bytes()).hexdigest())

    def test_nenhum_sha1_de_prompt_existente_mudou(self):
        """O sha1 do system renderizado entra na chave do cache do LLM do swarm: nenhum prompt pode mudar."""
        for nome, esperado in SHA1_EXISTENTES.items():
            with self.subTest(prompt=nome):
                self.assertEqual(_sha1(PROMPTS / nome), esperado)

    def test_o_swarm_continua_lendo_os_prompts_dele(self):
        """O swarm usa `moment_finder_v4` e amigos: publicar o v2 não pode mexer no cache deles."""
        for pid, ver in (("moment_finder", 4), ("episode_map", 4), ("fichas", 1), ("dur_rule", 2),
                         ("broll_plan", 1), ("creator", 3)):
            with self.subTest(prompt=pid):
                p = prompt_store.load(pid, ver)
                self.assertEqual(prompt_store.problems(p.path), [])
                self.assertEqual(_sha1(p.path), SHA1_EXISTENTES[p.path.name])


# -------------------------------------------------------------------------------------------------- (d) o ingest
class IngestBandaTests(unittest.TestCase):
    def test_ingest_descarta_momento_fora_da_banda(self):
        """Com banda 25-37, o momento de 40 s é descartado ("duração fora") e o de 30 s fica."""
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            _, idx = mcli.units_for(c, "ep")
            longo = _momento("u0000", "u0019", FRASES[0] + ".")     # 40 s
            dentro = _momento("u0020", "u0034", FRASES[20] + ".")   # 30 s
            momentos, stats = llm.ingest(idx, [longo, dentro], t_min=0.0, min_dur=25.0, max_dur=37.0)
        self.assertEqual(stats["duracao"], 1)
        self.assertEqual(stats["invalidos"], 1)
        self.assertTrue(any("duração" in e for e in stats["erros"]))
        self.assertEqual(len(momentos), 1)
        self.assertAlmostEqual(momentos[0]["dur"], 30.0, places=3)

    def test_llm_ingest_usa_a_banda_da_campanha(self):
        """O `llm-ingest` valida pela banda da campanha: 40 s fora, 30 s dentro (com banda 25-37)."""
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            with mock.patch("core.paths.Campaign.find", return_value=c):
                mcli.cmd_llm_prepare(_args())
                run = sorted(c.runs.glob("*/llm_meta.json"))[0].parent
                (run / "llm_raw_01.json").write_text(json.dumps({"moments": [
                    _momento("u0000", "u0019", FRASES[0] + "."),      # 40 s -> fora da banda
                    _momento("u0020", "u0034", FRASES[20] + "."),    # 30 s -> dentro
                ]}), encoding="utf-8")
                mcli.cmd_llm_ingest(_args(run=run.name))
            doc = json.loads((run / "moments.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["moments"]), 1)
        self.assertAlmostEqual(doc["moments"][0]["dur"], 30.0, places=3)


if __name__ == "__main__":
    unittest.main()
