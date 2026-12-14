"""F5: `referents` no clip.json (ficha do episode_map) chegam ao pré-voo como `moment_referents` (G5.1-G5.3) e o schema aceita o campo."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import helpers, preflight, validar  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

REG = {"george-foreman": {"nomes": ["george foreman", "foreman"], "pasta": None},
       "muhammad-ali": {"nomes": ["muhammad ali", "ali"], "pasta": None}}
REFS = [{"pronoun": "him", "refers_to": "George Foreman"}]


def _script(sentences):
    words, t = [], 0.0
    for s in sentences:
        for w in s.split():
            words.append({"w": " " + w, "s": t, "e": t + 0.4, "p": 1})
            t += 0.5
        t += 0.3
    return preflight.build_script({"cameras": [[0.0, t, 960.0]]}, words, Timeline([(0.0, t)], 1.0))


def _ids(refs):
    return helpers._ids_referentes([r["refers_to"] for r in refs], REG)


class Referentes(unittest.TestCase):
    def test_g51_sem_referents_o_preflight_e_identico(self):
        sc = _script(["I was always an Ali fan.", "So but by the time I had fought him he had changed."])
        ov = ["GEORGE FOREMAN CHOSE", "HIM: NO. 50 OF 51"]
        self.assertIsNone(_ids([]))
        self.assertEqual(preflight.findings(sc, ov, REG, moment_referents=_ids([])), preflight.findings(sc, ov, REG))

    def test_g52_um_referente_nao_da_referente_ambiguo(self):
        sc = _script(["I was always an Ali fan.", "So but by the time I had fought him he had changed."])
        ov = ["GEORGE FOREMAN CHOSE", "HIM: NO. 50 OF 51"]
        self.assertEqual(_ids(REFS), ["george-foreman"])
        self.assertTrue(any(f["codigo"] == "referente_ambiguo" for f in preflight.findings(sc, ov, REG)))
        self.assertFalse(any(f["codigo"] == "referente_ambiguo" for f in preflight.findings(sc, ov, REG, moment_referents=_ids(REFS))))

    def test_g53_pronome_sem_ref_nomeado_mas_referente_unico_da_ficha_resolve(self):
        # Novo comportamento (fase 4): distinct==0 também consulta a ficha; candidato único
        # resolve o pronome (sem afrouxar: sem mapa/lista, continua ERRO — ver teste abaixo).
        sc = _script(["He picked me to fight.", "I thought I won."])
        fs = preflight.findings(sc, [], REG, moment_referents=_ids(REFS))
        self.assertFalse(any(f["codigo"] in ("pronome_sem_referente", "referente_ambiguo") for f in fs))
        fs2 = preflight.findings(sc, [], REG)
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" and f["nivel"] == "ERRO" for f in fs2))

    def test_pronome_sem_referente_da_ficha_continua_erro(self):
        # Mapa por pronome exato sem entrada para 'he' (him != he aqui) -> ERRO preservado.
        sc = _script(["He picked me to fight."])
        fs = preflight.findings(sc, [], REG, pronoun_referents={"him": ["george-foreman"]})
        self.assertTrue(any(f["codigo"] == "pronome_sem_referente" and f["nivel"] == "ERRO" for f in fs))

    def test_referentes_multiplos_sem_nomeado_vira_ambiguo(self):
        sc = _script(["He picked me."])
        fs = preflight.findings(sc, [], REG, pronoun_referents={"he": ["george-foreman", "muhammad-ali"]})
        self.assertTrue(any(f["codigo"] == "referente_ambiguo" and f["nivel"] == "ERRO" for f in fs))

    def test_nome_desconhecido_vira_none(self):
        self.assertIsNone(helpers._ids_referentes(["Fulano de Tal"], REG))

    def test_schema_aceita_referents_sem_aviso(self):
        spec = {"schema": "clip/1", "recipe": "podcasts/simple/plus", "segments": [[0.0, 5.0]], "referents": REFS}
        self.assertEqual([f for f in validar.validate_clip(spec) if "referents" in f.get("msg", "") + f.get("caminho", "")], [])

    def test_make_grava_referents_das_fichas_que_cruzam_o_corte(self):
        from factories.agents.swarm import make
        u = lambda a, b: types.SimpleNamespace(start=a, end=b)
        idx = types.SimpleNamespace(units=[u(0, 10), u(10, 20), u(20, 30)], pos={"u1": 0, "u2": 1, "u3": 2})
        emap = {"stories": [{"u_start": "u1", "u_end": "u1", "referents": [{"pronoun": "him", "refers_to": "George Foreman", "at_uid": "u1"}, {"pronoun": "he", "refers_to": "?"}]},
                            {"u_start": "u3", "u_end": "u3", "referents": [{"pronoun": "he", "refers_to": "Outro"}]}]}
        with mock.patch.object(make, "load_episode_map", return_value=emap), mock.patch("core.units_index.units_for", return_value=(None, idx)):
            out = make.referentes_do_momento(None, "ep", Path("."), {"segments": [[2.0, 8.0]]})
        self.assertEqual(out, REFS)
        with mock.patch.object(make, "load_episode_map", return_value=None):
            self.assertEqual(make.referentes_do_momento(None, "ep", Path("."), {"segments": [[2.0, 8.0]]}), [])


if __name__ == "__main__":
    unittest.main()
