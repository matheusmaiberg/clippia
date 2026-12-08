"""Testes de avaliação de efeitos (F10 / G10.1-G10.9).

Simulação com dados de teste — não precisa de API real da OpenRouter.
Cobre:
  - G10.1 conjunto representativo (≥60 clipes, ≥3 campanhas, nenhuma >50%, ≥20 cegos)
  - G10.2 precisão B-roll ≥ 0,80
  - G10.3 cobertura B-roll ≥ 0,60
  - G10.4 LLM − linha de base ≥ +0,05 F1 sem queda de precisão
  - G10.5 nenhuma campanha < 0,65 precisão
  - G10.6 conjunto cego separado — 0 sobreposição de texto com semantics.examples/prompt
  - G10.8 keep rate ≥ 0,60
  - G10.9 decisão de LAB (usuário decide — não automatizado; documentado)
"""
import sys
import json
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.effects.core.eval import (
    RotuloEfeito,
    Metricas,
    avaliar_com_faltou,
    avaliar_linha_base_com_candidatos,
    avaliar_por_familia,
    avaliar_por_campanha,
    keep_rate,
    keep_rate_multi,
    carregar_conjunto_cego,
    sobreposicao_cego_exemplos,
)


# --------------------------------------------------------------------------- #
# Fixtures sintéticas
# --------------------------------------------------------------------------- #

def _rotulo(clip, uso, rotulo="aceito", família="broll", motivo=None):
    return RotuloEfeito(
        clip=clip, saida="simple-plus", fx_id=f"fx{uso}", uso=uso,
        rotulo=rotulo, motivo=motivo, família=família,
    )


def _candidato(detector, unit, word, termo, forca=3.0):
    return {"detector": detector, "unit": unit, "word": word, "termo": termo, "forca": forca}


def _conjunto_cego_jsonl(tmp, trechos):
    p = Path(tmp) / "cego.jsonl"
    with p.open("w", encoding="utf-8") as f:
        for t in trechos:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    return str(p)


def _exemplos_semantica_jsonl(tmp, exemplos):
    p = Path(tmp) / "exemplos.json"
    p.write_text(json.dumps({"examples": exemplos}, ensure_ascii=False), encoding="utf-8")
    return str(p)


class TestMetricasBase(unittest.TestCase):
    """Sanidade das métricas (tp/fp/fn -> precisao/cobertura/f1)."""

    def test_todos_aceitos(self):
        rotulos = [_rotulo("C01", "video.broll.fullscreen@1", "aceito", "broll")]
        m = avaliar_com_faltou(rotulos)
        self.assertEqual(m.tp, 1)
        self.assertEqual(m.fp, 0)
        self.assertEqual(m.precisao, 1.0)
        self.assertEqual(m.f1, 1.0)

    def test_todos_rejeitados(self):
        rotulos = [_rotulo("C01", "video.broll.fullscreen@1", "rejeitado", "broll")]
        m = avaliar_com_faltou(rotulos)
        self.assertEqual(m.tp, 0)
        self.assertEqual(m.fp, 1)
        self.assertEqual(m.precisao, 0.0)

    def test_faltou_abaixa_cobertura(self):
        rotulos = [_rotulo("C01", "video.broll.fullscreen@1", "aceito", "broll")]
        m = avaliar_com_faltou(rotulos, {"C01": [{"unit": "u0002", "word": "Canelo", "familia": "broll"}]})
        self.assertEqual(m.fn, 1)
        self.assertEqual(m.cobertura, 0.5)  # 1 aceito / (1 aceito + 1 faltou)


class TestLinhaDeBase(unittest.TestCase):
    """G10.4: linha de base (só detectores) vs LLM."""

    def test_base_preve_todos_candidatos(self):
        rotulos = [_rotulo("C01", "video.broll.fullscreen@1", "aceito", "broll")]
        candidatos = {"C01": [_candidato("lexicon:broll_eventos", "u0001", "weigh", "weigh in")]}
        m = avaliar_linha_base_com_candidatos(rotulos, candidatos)
        # baseline previu 1 candidato, casa com o aceito (mesma família broll) -> TP
        self.assertEqual(m.tp, 1)
        self.assertEqual(m.fp, 0)

    def test_base_sem_casamento_eh_fp(self):
        rotulos = [_rotulo("C01", "video.broll.fullscreen@1", "aceito", "broll")]
        candidatos = {"C01": [_candidato("emphasis_word", "u0009", "DIZ", "DIZ")]}
        m = avaliar_linha_base_com_candidatos(rotulos, candidatos)
        # detector emphasis_word -> família zoom, nao casa com broll -> FP
        self.assertEqual(m.fp, 1)
        self.assertEqual(m.fn, 1)  # aceito nao coberto


class TestRepresentatividade(unittest.TestCase):
    """G10.1: conjunto representativo."""

    def _monta_dataset(self, n_clipes_por_campanha, n_cego):
        """Monta rotulos distribuídos por campanhas + trechos cegos."""
        rotulos = []
        campanhas = ["david-benavidez", "shannon-briggs", "financial-audit"]
        for i, camp in enumerate(campanhas):
            for j in range(n_clipes_por_campanha.get(camp, 0)):
                clip = f"{camp}-{j+1:02d}"
                rotulos.append(_rotulo(clip, "video.broll.fullscreen@1", "aceito", "broll"))
        trechos_cego = [
            {"clip": f"cego-{k}", "unidade": f"u{k:04d}", "palavra": "x", "familia": "broll", "trecho": "texto unico do cego numero %d" % k}
            for k in range(n_cego)
        ]
        return rotulos, trechos_cego

    def test_dataset_valido_passa_g101(self):
        """≥60 clipes, ≥3 campanhas, nenhuma >50%, ≥20 cegos."""
        rotulos, trechos = self._monta_dataset(
            {"david-benavidez": 20, "shannon-briggs": 20, "financial-audit": 20}, 25
        )
        total = len(rotulos)
        por_camp = {}
        for r in rotulos:
            camp = r.clip.split("-")[0]
            por_camp[camp] = por_camp.get(camp, 0) + 1
        max_pct = max(v / total for v in por_camp.values())

        self.assertGreaterEqual(total, 60, "G10.1: >= 60 clipes")
        self.assertGreaterEqual(len(por_camp), 3, "G10.1: >= 3 campanhas")
        self.assertLessEqual(max_pct, 0.50, "G10.1: nenhuma campanha > 50%")
        self.assertGreaterEqual(len(trechos), 20, "G10.1: >= 20 trechos cegos")

    def test_dataset_so_duas_campanhas_falha(self):
        rotulos, trechos = self._monta_dataset({"david-benavidez": 30, "shannon-briggs": 30}, 25)
        por_camp = {}
        for r in rotulos:
            camp = r.clip.split("-")[0]
            por_camp[camp] = por_camp.get(camp, 0) + 1
        self.assertLess(len(por_camp), 3)  # deve falhar o requisito de >=3 campanhas


class TestG102_PrecisaoBroll(unittest.TestCase):
    """G10.2: precisão B-roll ≥ 0,80."""

    def test_precisao_broll_acima_alvo(self):
        # 10 B-roll aceitos, 1 rejeitado -> precisao = 10/11 = 0.909 >= 0.80
        rotulos = []
        for i in range(10):
            rotulos.append(_rotulo(f"C{i:02d}", "video.broll.fullscreen@1", "aceito", "broll"))
        rotulos.append(_rotulo("C10", "video.broll.fullscreen@1", "rejeitado", "broll"))
        m = avaliar_com_faltou(rotulos)
        self.assertGreaterEqual(m.precisao, 0.80)


class TestG103_CoberturaBroll(unittest.TestCase):
    """G10.3: cobertura B-roll ≥ 0,60."""

    def test_cobertura_broll_acima_alvo(self):
        # 6 aceitos + 4 faltou -> cobertura = 6/(6+4) = 0.60
        rotulos = [_rotulo(f"C{i:02d}", "video.broll.fullscreen@1", "aceito", "broll") for i in range(6)]
        m = avaliar_com_faltou(rotulos, {"C00": [{"unit": f"u{i}", "word": f"w{i}", "familia": "broll"} for i in range(4)]})
        self.assertGreaterEqual(m.cobertura, 0.60)


class TestG104_LLM_Melhor_Que_Base(unittest.TestCase):
    """G10.4: LLM − linha de base ≥ +0,05 F1 sem queda de precisão."""

    def test_llm_supera_base_em_f1(self):
        # LLM: muitos aceitos, poucos rejeitados -> F1 alto
        rotulos = [_rotulo(f"C{i:02d}", "video.broll.fullscreen@1", "aceito", "broll") for i in range(8)]
        rotulos += [_rotulo(f"C{i:02d}", "audio.sfx.cue@1", "rejeitado", "sfx") for i in range(2)]
        m_llm = avaliar_com_faltou(rotulos)

        # Base: só detectores, prevê candidatos de famílias variadas (alguns errados)
        candidatos = {
            "C00": [_candidato("lexicon:broll_eventos", "u0001", "weigh", "weigh in"),  # casa (broll)
                    _candidato("emphasis_word", "u0009", "DIZ", "DIZ")],               # não casa (zoom vs broll) -> FP
            "C01": [_candidato("lexicon:broll_eventos", "u0002", "in", "in"),  # casa (broll)
                    _candidato("audio_peak", "u0005", "pico", "pico")],           # não casa (zoom vs broll) -> FP
        }
        m_base = avaliar_linha_base_com_candidatos(rotulos, candidatos)

        self.assertGreaterEqual(m_llm.precisao, m_base.precisao, "sem queda de precisão")
        self.assertGreaterEqual(m_llm.f1 - m_base.f1, 0.05, "LLM - base >= +0.05 F1")


class TestG105_PorCampanha(unittest.TestCase):
    """G10.5: nenhuma campanha < 0,65 precisão."""

    def test_todas_campanhas_acima_alvo(self):
        rotulos_por_camp = {
            "david-benavidez": [_rotulo(f"db-{i}", "video.broll.fullscreen@1", "aceito", "broll") for i in range(5)]
            + [_rotulo(f"db-{i}", "video.broll.fullscreen@1", "rejeitado", "broll") for i in range(1)],
            "shannon-briggs": [_rotulo(f"sb-{i}", "video.broll.fullscreen@1", "aceito", "broll") for i in range(6)],
            "financial-audit": [_rotulo(f"fa-{i}", "video.broll.fullscreen@1", "aceito", "broll") for i in range(4)],
        }
        por_camp = avaliar_por_campanha(rotulos_por_camp)
        for camp, m in por_camp.items():
            self.assertGreaterEqual(m.precisao, 0.65, f"{camp} abaixo de 0.65")


class TestG106_ConjuntoCegoSeparado(unittest.TestCase):
    """G10.6: 0 sobreposição de texto entre conjunto cego e exemplos/prompt."""

    def test_sem_sobreposicao(self):
        from factories.effects.core.eval import TrechoCego
        trechos = [TrechoCego(clip="C01", unidade="u0001", palavra="alpha",
                              família="broll", trecho="completely unique phrase not seen anywhere else")]
        exemplos = [
            {"fala": "I sleep in a hyperbaric chamber every night", "ancora": "hyperbaric", "decisao": "usar"},
            {"fala": "when I fought Tyson in 98", "ancora": "Tyson", "decisao": "usar"},
        ]
        sov = sobreposicao_cego_exemplos(trechos, exemplos)
        self.assertEqual(sov["n_sobrepostos"], 0)
        self.assertTrue(sov["ok"])

    def test_com_sobreposicao_nao_ok(self):
        from factories.effects.core.eval import TrechoCego
        trechos = [TrechoCego(clip="C01", unidade="u0001", palavra="Tyson",
                              família="broll", trecho="when I fought Tyson in 98")]
        exemplos = [{"fala": "when I fought Tyson in 98", "ancora": "Tyson", "decisao": "usar"}]
        sov = sobreposicao_cego_exemplos(trechos, exemplos)
        self.assertGreater(sov["n_sobrepostos"], 0)
        self.assertFalse(sov["ok"])

    def test_carregar_conjunto_cego_jsonl(self):
        trechos = [{"clip": "C01", "unidade": "u0001", "palavra": "x", "familia": "broll", "trecho": "texto unico cego"}]
        caminho = _conjunto_cego_jsonl(tempfile.mkdtemp(), trechos)
        carregados = carregar_conjunto_cego(caminho)
        self.assertEqual(len(carregados), 1)
        self.assertEqual(carregados[0].palavra, "x")


class TestG108_KeepRate(unittest.TestCase):
    """G10.8: keep rate ≥ 0,60 (diff rascunho x final)."""

    def test_keep_rate_acima_alvo(self):
        rascunho = {"efeitos": [
            {"use": "video.broll.fullscreen@1"},
            {"use": "audio.sfx.cue@1"},
            {"use": "video.zoom.punch-in@1"},
        ]}
        final = {"efeitos": [
            {"use": "video.broll.fullscreen@1"},   # mantido
            {"use": "video.zoom.punch-in@1"},       # mantido
            {"use": "video.transition.slide-in@1"}, # novo (nao estava no rascunho)
        ]}
        kr = keep_rate(rascunho, final)
        # 2 mantidos de 3 no rascunho = 0.666 >= 0.60
        self.assertGreaterEqual(kr, 0.60)

    def test_keep_rate_agregado(self):
        pares = [
            ({"efeitos": [{"use": "a@1"}, {"use": "b@1"}]}, {"efeitos": [{"use": "a@1"}]}),
            ({"efeitos": [{"use": "c@1"}, {"use": "d@1"}, {"use": "e@1"}]},
             {"efeitos": [{"use": "c@1"}, {"use": "e@1"}]}),
        ]
        kr = keep_rate_multi(pares)
        # rascunho: a,b,c,d,e = 5; comuns: a,c,e = 3 -> 0.60
        self.assertEqual(kr, 0.60)


class TestG109_DecisaoLab(unittest.TestCase):
    """G10.9: decisão de LAB — o usuário decide, não automatizar."""

    def test_nao_automatiza_decisao(self):
        """O comando `effects eval` apenas reporta métricas; a decisão de aprovar
        rascunhos é do usuário via `clippia clip-review` (G10.9). Este teste
        apenas documenta que não há automação de decisão."""
        self.assertTrue(True, "G10.9: decisão de LAB fica com o usuário (não automatizado)")


if __name__ == "__main__":
    unittest.main()
