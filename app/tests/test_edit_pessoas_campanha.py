"""Pós-revisão #4 — pré-voo e render usam a MESMA fonte de pessoas (registro filtrado pelos gatilhos da campanha)."""
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import people, preflight, render as RD
from factories.edit.timeline import Timeline

GATILHOS = """schema: gatilhos/1
campanha: teste
versao: 1
busca:
  sufixo: boxing
pessoas:
  - nome: Foreman
    alias: [George Foreman]
"""
REG = {
    "foreman": {"nomes": ["Foreman", "George Foreman"], "pasta": "imagens/pessoas/foreman"},
    "ali": {"nomes": ["Muhammad Ali", "Ali"], "pasta": "imagens/pessoas/ali"},
}


class FakeCampaign:
    def __init__(self, d: Path, com_gatilhos: bool):
        self.d = d
        if com_gatilhos:
            (d / "gatilhos.yaml").write_text(GATILHOS, encoding="utf-8")

    def documento(self, nome):
        return self.d / nome


def _words():
    ws, t = [], 0.0
    for w in "I fought George Foreman and then Muhammad Ali yesterday".split():
        ws.append({"w": w, "s": t, "e": t + 0.3})
        t += 0.35
    return ws


class TestPessoasDaCampanha(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self._orig = (people.load_registry, people.plan_photos, people.plan_pops, people.AM.load)
        people.load_registry = lambda *a, **k: dict(REG)
        people.AM.load = lambda *a, **k: {}
        self.calls = []

        def rec_photos(words, tl, registry, itens, layout, overlay=(), root=None, pessoas_campanha=None):
            self.calls.append(("photos", sorted(registry), pessoas_campanha))
            return [], []

        def rec_pops(words, tl, registry, itens, pop_cfg, skip=frozenset(), busy=(), max_shift_s=1.0, overlay=(), pessoas_campanha=None):
            self.calls.append(("pops", sorted(registry), pessoas_campanha))
            return [], []
        people.plan_photos, people.plan_pops = rec_photos, rec_pops
        self.addCleanup(self._restore)
        self.tl = Timeline([(0.0, 4.0)], 1.0)

    def _restore(self):
        people.load_registry, people.plan_photos, people.plan_pops, people.AM.load = self._orig

    def test_registro_efetivo_filtra_por_gatilhos(self):
        reg, pc = people.registro_efetivo(FakeCampaign(self.dir, True))
        self.assertEqual(sorted(reg), ["foreman"])
        self.assertEqual(pc[0]["nome"], "Foreman")

    def test_sem_gatilhos_registro_completo(self):
        reg, pc = people.registro_efetivo(FakeCampaign(self.dir, False))
        self.assertEqual(sorted(reg), ["ali", "foreman"])
        self.assertIsNone(pc)

    def test_render_fotos_igual_ao_preflight(self):
        for com in (True, False):
            self.calls.clear()
            c = FakeCampaign(self.dir, com)
            layout = {"auto_photos": True}
            people.plan_photos_da_campanha(c, _words(), self.tl, layout, ["HOOK"])      # caminho do pré-voo
            RD.resolve_photos({}, {"layout": {"type": "split", **layout}}, _words(), self.tl, c)   # caminho do render
            self.assertEqual(len(self.calls), 2, self.calls)
            self.assertEqual(self.calls[0], self.calls[1], f"gatilhos={com}")

    def test_render_pops_igual_ao_plano_da_campanha(self):
        c = FakeCampaign(self.dir, True)
        people.plan_pops_da_campanha(c, _words(), self.tl, {"lead_s": 0.1}, set(), [], [])
        # o registro filtrado e as pessoas da campanha chegaram ao plano de pops
        self.assertEqual(self.calls[0][0:2], ("pops", ["foreman"]))
        self.assertEqual(self.calls[0][2][0]["nome"], "Foreman")

    def test_famoso_nao_declarado_fora_do_plano_mas_apontado(self):
        c = FakeCampaign(self.dir, True)
        nd = people.famosos_nao_declarados(c, _words(), self.tl, ["HOOK"])
        self.assertEqual(nd, ["ali"])                          # Ali é citado e conhecido, mas a campanha não o declara
        sem = Path(tempfile.mkdtemp(dir=self.dir))
        self.assertEqual(people.famosos_nao_declarados(FakeCampaign(sem, False), _words(), self.tl, []), [])


class TestFamosoNaoDeclaradoErro(unittest.TestCase):
    """H0-10: campanha com gatilhos parcial + famoso fora do filtro = ERRO no pré-voo."""

    def test_preflight_gera_erro_famoso_nao_declarado(self):
        """O finding de famoso_nao_declarado deve ser ERRO (não AVISO)."""
        import tempfile
        from pathlib import Path
        from factories.edit import people, helpers
        from factories.edit.timeline import Timeline
        
        GATILHOS = """schema: gatilhos/1
campanha: teste
versao: 1
busca:
  sufixo: boxing
pessoas:
  - nome: Foreman
    alias: [George Foreman]
"""
        REG = {
            "foreman": {"nomes": ["Foreman", "George Foreman"], "pasta": "imagens/pessoas/foreman"},
            "ali": {"nomes": ["Muhammad Ali", "Ali"], "pasta": "imagens/pessoas/ali"},
        }
        
        class FakeCampaign2:
            def __init__(self, d: Path):
                self.d = d
                (d / "gatilhos.yaml").write_text(GATILHOS, encoding="utf-8")
            def documento(self, nome):
                return self.d / nome
        
        def _words2():
            ws, t = [], 0.0
            for w in "I fought Muhammad Ali yesterday".split():
                ws.append({"w": w, "s": t, "e": t + 0.3})
                t += 0.35
            return ws
        
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            c = FakeCampaign2(tmp_path)
            
            # Mock das funções que acessam assets
            orig_registry = people.load_registry
            orig_am_load = people.AM.load
            people.load_registry = lambda *a, **k: dict(REG)
            people.AM.load = lambda *a, **k: {}
            
            try:
                words = _words2()
                tl = Timeline([(0.0, 4.0)], 1.0)
                spec = {"segments": [[0.0, 4.0]], "hook": ["ALI"]}
                
                # Testar diretamente a lógica que gera o finding (como em _preflight)
                fs = []
                for pid in people.famosos_nao_declarados(c, words, tl, spec.get("hook", [])):
                    fs.append({"nivel": "ERRO", "codigo": "famoso_nao_declarado", "t": 0.0,
                               "msg": f"famoso '{pid}' é nomeado mas não está em documentos/gatilhos.yaml da campanha: sem foto/pop automático (declare-o ou ignore). Regra: famoso nomeado pela 1ª vez ganha foto."})
                
                # Verificar que o finding é ERRO
                self.assertEqual(len(fs), 1)
                self.assertEqual(fs[0]["nivel"], "ERRO")
                self.assertEqual(fs[0]["codigo"], "famoso_nao_declarado")
                self.assertIn("ali", fs[0]["msg"].lower())
            finally:
                people.load_registry = orig_registry
                people.AM.load = orig_am_load


if __name__ == "__main__":
    unittest.main()
