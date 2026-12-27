#!/usr/bin/env python3
"""Fixture deterministica do gerador_legenda.py (stdlib apenas).

Roda com:  python test_gerador_legenda.py        (ou: python -m unittest)
Cobre: cobertura exata, tempos reais corrigidos por speed, keyword abrindo
bloco, reticencias em frase cortada, fallback por caracteres declarado,
palavra fora do intervalo = erro (modo estrito), --ignorar-fora declarado,
palavra cruzando fronteira = erro, chave de perfil faltando = erro.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("gerador_legenda.py")

# Valores de perfil = entrada do teste (matcher-brainrot atual); o gerador nao
# embute nenhum -- so ecoa o que recebe.
PERFIL = {
    "fontSize": 0.026, "fontWeight": 800, "color": "#ffffff",
    "textCase": "upper", "strokeColor": "#000000", "strokeWidth": 0.004,
    "shadow": True, "offsetY": 0.10, "spokenColor": "#ffd60a",
    "spokenWeight": 900, "keywordColor": "#ff2a2a", "keywordWeight": 900,
    "saidOpacity": 0.55, "upcomingOpacity": 0.92, "popSeconds": 0.12,
    "tracking": 0, "maxWidth": 0.95,
}

PALAVRAS_AB = [
    {"w": "the", "s": 10.0, "e": 10.3},
    {"w": "jaw", "s": 10.3, "e": 10.7},       # keyword -> abre bloco
    {"w": "broke", "s": 10.7, "e": 11.1},
    {"w": "again", "s": 11.1, "e": 11.5},
    {"w": "with", "s": 11.5, "e": 11.8},
    {"w": "iron", "s": 11.8, "e": 12.2},      # keyword -> abre bloco
    {"w": "power", "s": 12.2, "e": 12.8},
    {"w": "and", "s": 20.0, "e": 20.2},
    {"w": "Joshua", "s": 20.2, "e": 20.5},    # keyword (caixa nao importa)
    {"w": "and", "s": 20.5, "e": 20.7},       # fim de clip sem ponto -> ...
]
# Clip A: fonte [10,15), speed 1,25, timeline [0,4). Clip B: fonte [20,23),
# speed 1,0, timeline [4,5, 7,5).
CLIPS_AB = [
    {"id": "A", "sourceStart": 10.0, "speed": 1.25, "start": 0.0, "duration": 4.0},
    {"id": "B", "sourceStart": 20.0, "speed": 1.0, "start": 4.5, "duration": 3.0},
]


def words_doc(palavras):
    return {"segments": [{"words": palavras}]}


class GeradorLegendaTest(unittest.TestCase):
    def rodar(self, palavras, clips, perfil=None, keywords="jaw,iron,joshua",
              ignorar_fora=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        (raiz / "words.json").write_text(json.dumps(words_doc(palavras)),
                                         encoding="utf-8")
        (raiz / "clips.json").write_text(json.dumps({"clips": clips}),
                                         encoding="utf-8")
        (raiz / "perfil.json").write_text(
            json.dumps(PERFIL if perfil is None else perfil), encoding="utf-8")
        cmd = [sys.executable, str(SCRIPT),
               "--words", str(raiz / "words.json"),
               "--clips", str(raiz / "clips.json"),
               "--keywords", keywords,
               "--perfil", str(raiz / "perfil.json")]
        if ignorar_fora:
            cmd.append("--ignorar-fora")
        return subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8")

    def plano_ok(self, *args, **kwargs):
        resultado = self.rodar(*args, **kwargs)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        return json.loads(resultado.stdout)

    def test_cobertura_tempos_keywords_reticencias(self):
        plano = self.plano_ok(PALAVRAS_AB, CLIPS_AB)
        blocos = plano["blocos"]
        self.assertEqual(plano["total_blocos"], 6)
        self.assertEqual([b["text"] for b in blocos],
                         ["the", "jaw broke again", "with", "iron power...",
                          "and", "Joshua and..."])
        # cobertura exata: 10 palavras, 1x cada
        faladas = [p["w"] for b in blocos for p in b["palavras"]]
        self.assertEqual(faladas, [p["w"] for p in PALAVRAS_AB])
        # tempos corrigidos por speed (clip A speed 1,25)
        self.assertEqual((blocos[0]["start"], blocos[0]["end"]), (0.0, 0.24))
        self.assertEqual((blocos[1]["start"], blocos[1]["end"]), (0.24, 1.2))
        kw = blocos[1]["palavras"][0]
        self.assertEqual((kw["w"], kw["start"], kw["end"], kw["keyword"]),
                         ("jaw", 0.0, 0.32, True))
        self.assertEqual((blocos[3]["start"], blocos[3]["end"]), (1.44, 2.24))
        self.assertEqual((blocos[5]["start"], blocos[5]["end"]), (4.7, 5.2))
        # fim de clip sem pontuacao final = frase cortada (clips A e B)
        self.assertTrue(blocos[5]["cortada"])
        self.assertTrue(blocos[3]["cortada"])
        # keyword sempre abre o bloco; bloco <= 3 palavras; sem \n
        for b in blocos:
            self.assertLessEqual(len(b["palavras"]), 3)
            self.assertNotIn("\n", b["text"])
            for j, p in enumerate(b["palavras"]):
                if p["keyword"]:
                    self.assertEqual(j, 0)
        # timeline monotonica, sem sobrepor
        for ant, prox in zip(blocos, blocos[1:]):
            self.assertGreaterEqual(prox["start"], ant["end"])
        # lote: 1 captions_add com todos + patch completo por bloco
        self.assertEqual(len(plano["captions_add"]["captions"]), 6)
        patch = blocos[1]["clip_update_patch"]["text"]
        self.assertEqual(patch["content"], "jaw broke again")
        self.assertEqual(patch["fontSize"], 0.026)
        self.assertEqual(patch["wordLooks"]["spoken"]["color"], "#ffd60a")
        self.assertEqual(patch["wordLooks"]["keyword"]["color"], "#ff2a2a")
        self.assertEqual(patch["words"][0],
                         {"from": 0, "to": 3, "start": 0.0, "end": 0.32,
                          "keyword": True})
        ultima = patch["words"][-1]
        self.assertEqual(ultima["to"], len("jaw broke again"))
        self.assertEqual(blocos[5]["clip_update_patch"]["text"]["words"][-1]["to"],
                         len("Joshua and..."))
        self.assertEqual(plano["metadados"]["fallback_caracteres"], 0)
        self.assertEqual(plano["metadados"]["palavras_fora_de_todos_clips"], 0)

    def test_fallback_caracteres_declarado(self):
        palavras = [
            {"w": "hello", "s": 30.0, "e": 30.5},
            {"w": "beautiful"},                       # sem s/e -> fallback
            {"w": "world.", "s": 31.5, "e": 32.0},
        ]
        clips = [{"id": "C", "sourceStart": 30.0, "speed": 1.0,
                  "start": 10.0, "duration": 3.0}]
        plano = self.plano_ok(palavras, clips, keywords="")
        self.assertEqual(plano["metadados"]["fallback_caracteres"], 1)
        bloco = plano["blocos"][0]
        self.assertEqual(bloco["text"], "hello beautiful world.")
        self.assertFalse(bloco["cortada"])
        meio = bloco["palavras"][1]
        self.assertEqual((meio["w"], meio["start"], meio["end"],
                          meio["tempo_fallback"]),
                         ("beautiful", 0.5, 1.5, True))
        self.assertFalse(bloco["palavras"][0]["tempo_fallback"])

    def test_palavra_fora_do_intervalo_e_erro_estrito(self):
        palavras = PALAVRAS_AB + [{"w": "stray", "s": 16.0, "e": 16.3}]
        resultado = self.rodar(palavras, CLIPS_AB)
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("fora do intervalo", resultado.stderr)
        self.assertIn("stray", resultado.stderr)
        self.assertEqual(resultado.stdout, "")

    def test_ignorar_fora_declarado_no_plano(self):
        palavras = PALAVRAS_AB + [{"w": "stray", "s": 16.0, "e": 16.3}]
        plano = self.plano_ok(palavras, CLIPS_AB, ignorar_fora=True)
        self.assertEqual(plano["metadados"]["modo_fora"], "ignorar-declarado")
        self.assertEqual(plano["metadados"]["palavras_fora_de_todos_clips"], 1)
        self.assertEqual(plano["metadados"]["fora_amostra"][0]["w"], "stray")
        self.assertEqual(plano["total_blocos"], 6)

    def test_palavra_cruzando_fronteira_e_erro(self):
        palavras = PALAVRAS_AB + [{"w": "cross", "s": 14.9, "e": 15.2}]
        resultado = self.rodar(palavras, CLIPS_AB)
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("fronteira", resultado.stderr)

    def test_perfil_sem_chave_obrigatoria_e_erro(self):
        perfil = {k: v for k, v in PERFIL.items() if k != "fontSize"}
        resultado = self.rodar(PALAVRAS_AB, CLIPS_AB, perfil=perfil)
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("fontSize", resultado.stderr)


    def test_fontfamily_opcional_entra_no_patch(self):
        perfil = dict(PERFIL, fontFamily="Montserrat")
        plano = self.plano_ok(PALAVRAS_AB, CLIPS_AB, perfil=perfil)
        patch = plano["blocos"][0]["clip_update_patch"]["text"]
        self.assertEqual(patch["fontFamily"], "Montserrat")


if __name__ == "__main__":
    unittest.main(verbosity=2)
