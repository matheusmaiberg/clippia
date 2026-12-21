"""G3: fatos, `etapas.yaml` e avaliador genérico (próximo comando por estado)."""
from __future__ import annotations

import ast
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.paths import Campaign  # noqa: E402
from factories.context import avaliador, fatos  # noqa: E402
from fixtures.context import build  # noqa: E402

ETAPAS_YAML = APP / "factories" / "context" / "etapas.yaml"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.etapas = avaliador.carregar()

    def nova(self) -> Campaign:
        return Campaign(build.campanha_nova(self.tmp / "N1"))

    def avaliar(self, c: Campaign) -> avaliador.Avaliacao:
        return avaliador.avaliar(self.etapas, fatos.coletar(c), c.name)

    def proximo(self, c: Campaign) -> str:
        avaliacao = self.avaliar(c)
        self.assertIsNotNone(avaliacao.proximo, "nenhum próximo comando")
        return avaliacao.proximo.proximo


class TestProximoPorEstado(Base):
    """G3.1 (G-FONTE): 8 estados -> próximo comando exato, já expandido."""

    def test_1_sem_fontes_yaml(self):
        root = self.tmp / "vazia"
        root.mkdir(parents=True)
        c = Campaign(root)
        self.assertEqual(self.proximo(c), "editar documentos/fontes.yaml (episódio episodio)")

    def test_2_sem_download(self):
        c = self.nova()
        (c.root / "bruto" / "raw.mp4").unlink()
        self.assertEqual(self.proximo(c), f"clippia download-episode --campaign {c.name} --url <link> --arquivo raw.mp4")

    def test_3_sem_transcricao(self):
        c = self.nova()
        (c.root / "transcricao" / "ep1.json").unlink()
        self.assertEqual(self.proximo(c), f"clippia transcribe --campaign {c.name} --episode ep1")

    def test_4_saude_erro(self):
        c = self.nova()
        p = c.interno / "transcript_health" / "ep1.json"
        dados = json.loads(p.read_text(encoding="utf-8"))
        dados["status"] = "erro"
        p.write_text(json.dumps(dados), encoding="utf-8")
        self.assertEqual(self.proximo(c), f"clippia transcribe --campaign {c.name} --episode ep1 --repair-gaps")

    def test_5_so_runs_velhos(self):
        c = self.nova()
        p = c.root / "transcricao" / "ep1.json"
        p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # sha muda -> runs velhos
        f = fatos.coletar(c)
        self.assertFalse(f.get("ep.ep1.momento_pronto"))
        self.assertEqual(self.proximo(c), f"clippia swarm-run --campaign {c.name} --episode ep1 --new")

    def test_6_portao_pendente(self):
        c = self.nova()
        p = c.runs / "20260101-000001_swarm" / "critic.approved.json"
        p.write_text(p.read_text(encoding="utf-8").replace('"d1"', '"outro"'), encoding="utf-8")
        self.assertEqual(self.proximo(c), f"clippia swarm-approve critic --campaign {c.name} --episode ep1 --ids <ids>")

    def test_7_clipe_com_preflight_erro(self):
        c = self.nova()
        for pasta in ("003 Clip Tres", "004 Clip Quatro"):
            shutil.rmtree(c.cortes / pasta)  # specs prontos; só o pré-voo do 001 falha
        self.assertEqual(self.proximo(c), f"/clip-preflight --campaign {c.name} --clip 001")

    def test_8_clipe_renderizado_sem_review(self):
        c = self.nova()
        for pasta in ("002 Clip Dois", "003 Clip Tres", "004 Clip Quatro"):
            shutil.rmtree(c.cortes / pasta)
        (c.cortes / "001 Clip Um" / "_fontes" / "b" / "review.json").unlink()
        (c.cortes / "001 Clip Um" / "_fontes" / "b" / "preflight.md").write_text(
            "# Pré-voo\n\n## Achados determinísticos\n\n", encoding="utf-8"
        )
        self.assertEqual(
            self.proximo(c),
            f"clippia clip-review --campaign {c.name} --clip 001 --saida r --estado aprovado|rejeitado",
        )

    def test_quem_do_proximo(self):
        c = self.nova()
        self.assertEqual(self.avaliar(c).proximo.quem, "ia")


class TestFatos(Base):
    def test_conteudo_da_n1(self):
        f = fatos.coletar(self.nova())
        self.assertEqual(f.episodios, ("ep1",))
        self.assertEqual(f.numeros_clipes, (1, 2, 3, 4))
        self.assertTrue(f.get("ep.ep1.fonte_declarada"))
        self.assertTrue(f.get("ep.ep1.download"))
        self.assertTrue(f.get("ep.ep1.transcricao"))
        self.assertTrue(f.get("ep.ep1.wav"))
        self.assertEqual(f.get("ep.ep1.saude"), "ok")
        self.assertTrue(f.get("ep.ep1.momento_pronto"))
        self.assertTrue(f.get("ep.ep1.portao_aprovado"))
        self.assertTrue(f.get("clipe.001.spec"))
        self.assertEqual(f.get("clipe.001.review"), "aprovado")
        self.assertEqual(f.get("clipe.002.review"), "desatualizado")
        self.assertEqual(f.get("clipe.003.review"), "")
        self.assertTrue(f.get("clipe.004.rascunho_ia"))
        self.assertTrue(f.get("clipe.001.post_ok"))
        self.assertTrue(f.get("clipe.003.postado"))
        self.assertEqual(f.get("clipe.001.saida"), "r")
        self.assertEqual(f.get("ep.ep1.runs_total"), 3)

    def test_g3_5_degrada_porta_que_levanta(self):
        c = self.nova()
        with mock.patch("factories.context.fatos.review.ler", side_effect=RuntimeError("boom")):
            f = fatos.coletar(c)
        self.assertTrue(any(a.codigo == "leitor_falhou" and a.caminho == "review" for a in f.avisos))
        self.assertEqual(f.get("clipe.001.review"), fatos.DESCONHECIDO)
        self.assertTrue(f.get("clipe.001.spec"))  # demais portas intactas
        avaliacao = avaliador.avaliar(self.etapas, f, c.name)
        review = [e for e in avaliacao.entradas if e.id == "review"]
        self.assertTrue(review)
        self.assertTrue(all(e.status == "?" for e in review))
        self.assertEqual([e.status for e in avaliacao.entradas if e.id == "spec"], ["ok", "ok", "falta", "falta"])


class TestEtapasYaml(Base):
    def _escrever(self, dados) -> Path:
        p = self.tmp / "etapas.yaml"
        p.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return p

    def _minimo(self, **etapa) -> dict:
        base = {
            "id": "teste",
            "nivel": "episodio",
            "ok": {"fato": "ep.{e}.download", "igual": True},
            "quem": "ia",
            "proximo": "clippia words 0 1 --campaign {c}",
        }
        base.update(etapa)
        return {"schema": "context-etapas/1", "etapas": [base]}

    def test_padrao_valido(self):
        self.assertTrue(self.etapas)
        self.assertEqual(self.etapas[0].id, "fontes")

    def test_g3_2_etapa_nova_so_no_yaml(self):
        """Etapa extra entra no modelo sem tocar em `.py` (render: F4/G4)."""
        dados = yaml.safe_load(ETAPAS_YAML.read_text(encoding="utf-8"))
        dados["etapas"].append(
            {
                "id": "teste_extra",
                "nivel": "episodio",
                "ok": {"fato": "ep.{e}.alinhado", "igual": True},
                "bloqueia": False,
                "quem": "ia",
                "proximo": "clippia words 0 1 --campaign {c}",
            }
        )
        etapas = avaliador.carregar(self._escrever(dados))
        c = self.nova()
        avaliacao = avaliador.avaliar(etapas, fatos.coletar(c), c.name)
        extra = [e for e in avaliacao.entradas if e.id == "teste_extra"]
        self.assertEqual(len(extra), 1)
        self.assertEqual(extra[0].status, "ok")
        self.assertEqual(extra[0].proximo, f"clippia words 0 1 --campaign {c.name}")

    def test_g3_3_id_repetido(self):
        dados = self._minimo()
        dados["etapas"].append(dict(dados["etapas"][0]))
        with self.assertRaises(SystemExit) as cm:
            avaliador.carregar(self._escrever(dados))
        self.assertEqual(cm.exception.code, 2)

    def test_g3_3_fato_fora_do_catalogo(self):
        dados = self._minimo(ok={"fato": "ep.{e}.nao_existe", "igual": True})
        with self.assertRaises(SystemExit) as cm:
            avaliador.carregar(self._escrever(dados))
        self.assertEqual(cm.exception.code, 2)

    def test_g3_3_chave_desconhecida(self):
        dados = self._minimo()
        dados["etapas"][0]["surpresa"] = 1
        with self.assertRaises(SystemExit) as cm:
            avaliador.carregar(self._escrever(dados))
        self.assertEqual(cm.exception.code, 2)

    def test_g3_3_condicao_fora_do_vocabulario(self):
        for cond in (
            {"fato": "ep.{e}.download", "maior": 1},
            {"fato": "ep.{e}.download"},
            {"fato": "ep.{e}.download", "igual": True, "em": [True]},
            {"nada": {"fato": "ep.{e}.download", "igual": True}},
        ):
            with self.subTest(cond=cond):
                with self.assertRaises(SystemExit) as cm:
                    avaliador.carregar(self._escrever(self._minimo(ok=cond)))
                self.assertEqual(cm.exception.code, 2)

    def test_g3_3_nivel_invalido(self):
        with self.assertRaises(SystemExit) as cm:
            avaliador.carregar(self._escrever(self._minimo(nivel="planeta")))
        self.assertEqual(cm.exception.code, 2)

    def test_g3_4_acao_humana_nunca_vira_comando_da_ia(self):
        proibidos = ("clip-review", "gatilhos-approve", "swarm-approve", "download-episode", "campaign-tracking")
        for etapa in self.etapas:
            if any(p in etapa.proximo for p in proibidos):
                with self.subTest(etapa=etapa.id):
                    self.assertEqual(etapa.quem, "usuario")

    def test_g3_6_avaliador_nao_conhece_id_de_etapa(self):
        ids = {e.id for e in self.etapas}
        arvore = ast.parse((APP / "factories" / "context" / "avaliador.py").read_text(encoding="utf-8"))
        literais = {n.value for n in ast.walk(arvore) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertEqual(ids & literais, set())


class TestCondicoes(Base):
    def setUp(self):
        super().setUp()
        self.f = fatos.coletar(self.nova())
        self.ctx = {"c": "N1", "e": "ep1", "n": "001", "saida": "r"}

    def test_todos_algum_nao(self):
        self.assertIs(
            avaliador.avaliar_condicao(
                {"todos": [{"fato": "ep.{e}.download", "igual": True}, {"fato": "ep.{e}.wav", "igual": True}]},
                self.f,
                self.ctx,
            ),
            True,
        )
        self.assertIs(
            avaliador.avaliar_condicao(
                {"algum": [{"fato": "ep.{e}.download", "igual": False}, {"fato": "ep.{e}.wav", "igual": True}]},
                self.f,
                self.ctx,
            ),
            True,
        )
        self.assertIs(
            avaliador.avaliar_condicao({"nao": {"fato": "ep.{e}.download", "igual": False}}, self.f, self.ctx),
            True,
        )

    def test_existe_em_min(self):
        self.assertIs(avaliador.avaliar_condicao({"fato": "ep.{e}.saude", "existe": True}, self.f, self.ctx), True)
        self.assertIs(avaliador.avaliar_condicao({"fato": "ep.{e}.saude", "em": ["ok"]}, self.f, self.ctx), True)
        self.assertIs(avaliador.avaliar_condicao({"fato": "clipe.{n}.preflight_erros", "min": 1}, self.f, self.ctx), True)

    def test_desconhecido_propaga(self):
        self.assertEqual(
            avaliador.avaliar_condicao({"fato": "ep.{e}.units_atual_sha1", "igual": "x"}, self.f, self.ctx),
            False,
        )
        with mock.patch("factories.context.fatos.review.ler", side_effect=RuntimeError("boom")):
            f = fatos.coletar(self.nova())
        self.assertEqual(
            avaliador.avaliar_condicao({"fato": "clipe.{n}.review", "em": ["aprovado"]}, f, self.ctx),
            fatos.DESCONHECIDO,
        )
        self.assertEqual(
            avaliador.avaliar_condicao({"nao": {"fato": "clipe.{n}.review", "em": ["aprovado"]}}, f, self.ctx),
            fatos.DESCONHECIDO,
        )


if __name__ == "__main__":
    unittest.main()
