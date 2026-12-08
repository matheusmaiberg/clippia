"""Testes do registro de aprovação `clippia clip-review` (R1 — GR.1 a GR.7).

Fixture em tmp com campanha mínima, clipe no layout novo, MP4 sintético,
clip.json e saida.json. Não toca cortes reais nem bruto/.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import scan_clips
from core.paths import Campaign
from factories.edit import review as RV


def _sha1(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def _criar_campanha(tmp: Path) -> Campaign:
    root = tmp / "campanha"
    root.mkdir(parents=True)
    (root / "bruto").mkdir()
    (root / "cortes").mkdir()
    (root / "transcricao").mkdir()
    (root / "documentos").mkdir()
    (root / ".clippia").mkdir()
    for sub in ("runs", "avaliacao", "cameras", "identidade", "cache"):
        (root / ".clippia" / sub).mkdir(parents=True, exist_ok=True)
    return Campaign(root)


def _montar_clipe_layout_novo(c: Campaign, numero: int = 1, saida: str = "simple-plus", versao: str = "a") -> Path:
    """Cria clipe `001 Teste/_fontes/<v>/` com MP4, clip.json e saida.json sintéticos."""
    cortes = c.cortes
    folder = cortes / f"{numero:03d} Teste"
    folder.mkdir(parents=True, exist_ok=True)
    vdir = folder / "_fontes" / versao
    vdir.mkdir(parents=True)

    # MP4 sintético (no _fontes/<v>/, como o render faz no layout novo)
    vdir = folder / "_fontes" / versao
    vdir.mkdir(parents=True, exist_ok=True)
    mp4 = vdir / f"{saida}-{versao}.mp4"
    mp4.write_bytes(b"MP4 fake " + str(numero).encode() * 50)

    # clip.json exato
    clip_json = {
        "schema": "clip/1", "id": f"C{numero:02d}", "title": "Teste",
        "recipe": "podcasts/simple/plus", "campaign": c.name, "episode": "ep1",
        "source": "bruto/raw.mp4", "offset_s": 0, "segments": [[0, 30]],
    }
    (vdir / "clip.json").write_text(json.dumps(clip_json, ensure_ascii=False), encoding="utf-8")

    # saida.json (não promovida inicialmente)
    saida_json = {
        "schema": "saida/1", "version": versao, "recipe": saida,
        "mp4_sha1": _sha1(mp4.read_bytes()),
        "clip_json_sha1": _sha1((vdir / "clip.json").read_bytes()),
        "promovida": False,
    }
    (vdir / "saida.json").write_text(json.dumps(saida_json, ensure_ascii=False, indent=1), encoding="utf-8")
    return folder


def _hash_tree(pasta: Path) -> str:
    h = hashlib.sha1()
    for f in sorted(pasta.rglob("*")):
        if f.is_file():
            h.update(f.relative_to(pasta).as_posix().encode())
            h.update(f.read_bytes())
    return h.hexdigest()


class ClipReviewTests:
    """Executa os testes GR.1-GR.7 e imprime resultado."""

    def __init__(self):
        self.passou = 0
        self.falhou = 0

    def _check(self, nome, cond, msg=""):
        if cond:
            self.passou += 1
            print(f"  OK   {nome}")
        else:
            self.falhou += 1
            print(f"  FALHA {nome} — {msg}")

    # ──────────────────────────────────────────────────
    # GR.1: re-render depois da aprovação → desatualizado
    # ──────────────────────────────────────────────────
    def gr1_desatualizado(self):
        print("GR.1: re-render depois da aprovação -> desatualizado")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr1_"))
        try:
            c = _criar_campanha(tmp)
            folder = _montar_clipe_layout_novo(c, 1, "simple-plus", "a")
            mp4 = folder / "_fontes" / "a" / "simple-plus-a.mp4"
            sha_antes = _sha1(mp4.read_bytes())

            # Aprova
            rv = RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {}, {})
            self._check("estado aprovado gravado", rv["atual"]["estado"] == "aprovado")
            self._check("mp4_sha1 preso", rv["mp4_sha1"] == sha_antes)
            self._check("historico tem aprovado", rv["historico"][-1]["estado"] == "aprovado")

            # Re-render: muda o MP4 (simula novo render)
            mp4.write_bytes(b"MP4 fake alterado " + b"x" * 50)
            sha_depois = _sha1(mp4.read_bytes())

            # Re-avalia aprovado: como mp4_sha1 mudou, vira desatualizado
            rv2 = RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {}, {})
            self._check("estado vira desatualizado", rv2["atual"]["estado"] == "desatualizado", f"estado={rv2['atual']['estado']}")
            self._check("mp4_sha1 atualizado", rv2["mp4_sha1"] == sha_depois)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ──────────────────────────────────────────────────
    # GR.2: --estado rejeitado sem --motivo → recusa
    # ──────────────────────────────────────────────────
    def gr2_motivo_obrigatorio(self):
        print("GR.2: --estado rejeitado sem --motivo recusa")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr2_"))
        try:
            c = _criar_campanha(tmp)
            _montar_clipe_layout_novo(c, 1, "simple-plus", "a")

            import argparse
            a = argparse.Namespace(campaign=c.name, clip="C01", saida="simple-plus",
                                   estado="rejeitado", motivo=[], nota="", fx=[], faltou=[], reindex=False)
            try:
                RV.cmd_clip_review(a)
                self._check("recusa rejeitado sem motivo", False, "não levantou SystemExit")
            except SystemExit as e:
                self._check("recusa rejeitado sem motivo", True, f"code={e.code}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ──────────────────────────────────────────────────
    # GR.3: postado derivado do tracking.md
    # ──────────────────────────────────────────────────
    def gr3_postado_derivado(self):
        print("GR.3: postado derivado do tracking.md")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr3_"))
        try:
            c = _criar_campanha(tmp)
            folder = _montar_clipe_layout_novo(c, 1, "simple-plus", "a")

            # tracking.md com publicacao posted
            tracking = c.documentos / "tracking.md"
            tracking.parent.mkdir(parents=True, exist_ok=True)
            tracking.write_text(
                "---\ncampanha: teste\ninfluenciador: teste\ncriado_em: 2026-12-01\natualizado_em: 2026-12-01T00:00:00\n---\n\n"
                "## C01 — Teste\n\n"
                "**Arquivos:**\n"
                "- MP4: `cortes/001 Teste/simple-plus.mp4`\n\n"
                "**Publicações:**\n\n"
                "| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |\n"
                "|---|---|---|---|---|---|---|---|---|\n"
                "| tiktok | posted | https://x/1 | 2026-12-02T00:00-03:00 | 100 | 0.00 | 1 | | |\n",
                encoding="utf-8",
            )

            rv = RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {}, {})
            self._check("estado aprovado (sem tracking interfere)", rv["atual"]["estado"] == "aprovado")

            # estado via gerar_revisoes deve marcar postado
            entradas = RV.gerar_revisoes(c)
            ent = [e for e in entradas if e["saida"] == "simple-plus"]
            self._check("revisoes existem", len(ent) >= 1)
            self._check("estado postado no índice", ent[0]["estado"] == "postado", f"estado={ent[0]['estado']}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ──────────────────────────────────────────────────
    # GR.4: apagar revisoes.jsonl + --reindex → arquivo igual
    # ──────────────────────────────────────────────────
    def gr4_reindex_reproduz_igual(self):
        print("GR.4: apagar revisoes.jsonl + --reindex reproduz igual")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr4_"))
        try:
            c = _criar_campanha(tmp)
            _montar_clipe_layout_novo(c, 1, "simple-plus", "a")
            RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {}, {})

            idx1 = c.avaliacao / "revisoes.jsonl"
            RV.gravar_revisoes(c)
            h1 = _sha1(idx1.read_bytes())

            idx1.unlink()  # apaga o índice derivado
            RV.gravar_revisoes(c)  # --reindex regenera
            h2 = _sha1(idx1.read_bytes())

            self._check("reindex regenera idêntico", h1 == h2)
            self._check("arquivo existe após reindex", idx1.exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ──────────────────────────────────────────────────
    # GR.5: rótulos para avaliação
    # ──────────────────────────────────────────────────
    def gr5_rotulos_avaliacao(self):
        print("GR.5: rótulos para avaliação (aprovado, rejeitado-efeito, rejeitado-gancho, faltou)")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr5_"))
        try:
            c = _criar_campanha(tmp)
            _montar_clipe_layout_novo(c, 1, "simple-plus", "a")

            # aprovado com efeito aceito
            rv = RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {"fx01": {"rotulo": "aceito"}}, [])
            self._check("aprovado + fx aceito", rv["efeitos"]["fx01"]["rotulo"] == "aceito")

            # rejeitado por efeito (motivo de efeito)
            rv2 = RV.avaliar_estado(c, "C01", "simple-plus", "rejeitado", ["efeito_fora_de_hora"], "B-roll cedo",
                                    {"fx01": {"rotulo": "rejeitado", "motivo": "fx_cedo_demais"}}, [])
            self._check("rejeitado por efeito", rv2["atual"]["estado"] == "rejeitado")
            self._check("efeito rejeitado com motivo", rv2["efeitos"]["fx01"]["motivo"] == "fx_cedo_demais")

            # rejeitado por gancho (não é motivo de efeito)
            rv3 = RV.avaliar_estado(c, "C01", "simple-plus", "rejeitado", ["gancho"], "gancho fraco", {}, [])
            self._check("rejeitado por gancho", rv3["atual"]["estado"] == "rejeitado")

            # faltou
            rv4 = RV.avaliar_estado(c, "C01", "simple-plus", "aprovado", [], "", {}, [{"unit": "u0433", "word": "Canelo", "familia": "broll"}])
            self._check("faltou gravado", rv4["faltou"][0]["word"] == "Canelo")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ──────────────────────────────────────────────────
    # GR.6: promoção ao aprovar
    # ──────────────────────────────────────────────────
    def gr6_promocao(self):
        print("GR.6: promoção ao aprovar (MP4 vai pra raiz, anterior volta p/ _fontes/<v>/)")
        tmp = Path(tempfile.mkdtemp(prefix="clipreview_gr6_"))
        try:
            c = _criar_campanha(tmp)
            cortes = c.cortes
            folder = cortes / "001 Teste"
            folder.mkdir(parents=True, exist_ok=True)

            # Versão 'a' já promovida: MP4 em _fontes/a/ + promovida na raiz + saida.json promovida=True
            vdir_a = folder / "_fontes" / "a"
            vdir_a.mkdir(parents=True, exist_ok=True)
            mp4_a = vdir_a / "simple-plus-a.mp4"
            mp4_a.write_bytes(b"MP4 versao a " + b"a" * 50)
            (vdir_a / "clip.json").write_text(json.dumps({"recipe": "simple-plus"}), encoding="utf-8")
            saida_a = {"schema": "saida/1", "version": "a", "recipe": "simple-plus",
                       "mp4_sha1": _sha1(mp4_a.read_bytes()), "clip_json_sha1": "",
                       "promovida": True, "mp4": str(folder / "simple-plus.mp4")}
            (vdir_a / "saida.json").write_text(json.dumps(saida_a, indent=1), encoding="utf-8")
            # MP4 promovido na raiz (cópia da versão a)
            (folder / "simple-plus.mp4").write_bytes(mp4_a.read_bytes())

            # Versão 'b': MP4 em _fontes/b/, saida.json promovida=False
            vdir_b = folder / "_fontes" / "b"
            vdir_b.mkdir(parents=True, exist_ok=True)
            mp4_b = vdir_b / "simple-plus-b.mp4"
            mp4_b.write_bytes(b"MP4 versao b " + b"b" * 50)
            sha_b = _sha1(mp4_b.read_bytes())
            (vdir_b / "clip.json").write_text(json.dumps({"recipe": "simple-plus"}), encoding="utf-8")
            saida_b = {"schema": "saida/1", "version": "b", "recipe": "simple-plus",
                       "mp4_sha1": sha_b, "clip_json_sha1": "", "promovida": False}
            (vdir_b / "saida.json").write_text(json.dumps(saida_b, indent=1), encoding="utf-8")

            # Promover versão b
            from core.cliplayout import parse_clip_ref
            cr = parse_clip_ref(c.root, "C01")
            RV._promover(c, cr, {"saida": "simple-plus", "versao": "b"})

            raiz_mp4 = folder / "simple-plus.mp4"
            self._check("MP4 promovido pra raiz (versão b)", raiz_mp4.exists())
            self._check("MP4 raiz é da versão b", _sha1(raiz_mp4.read_bytes()) == sha_b)
            self._check("versão anterior (a) voltou p/ _fontes/a", (vdir_a / "simple-plus-a.mp4").exists())
            saida_a2 = json.loads((vdir_a / "saida.json").read_text(encoding="utf-8"))
            self._check("saida.a promovida=False", saida_a2.get("promovida") is False)
            saida_b2 = json.loads((vdir_b / "saida.json").read_text(encoding="utf-8"))
            self._check("saida.b promovida=True", saida_b2.get("promovida") is True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def run(self):
        for nome in dir(self):
            if nome.startswith("gr"):
                getattr(self, nome)()
        total = self.passou + self.falhou
        print(f"\nResultado: {self.passou}/{total} passaram, {self.falhou} falharam")
        return self.falhou == 0


if __name__ == "__main__":
    ok = ClipReviewTests().run()
    sys.exit(0 if ok else 1)
