"""Testes para core.cliplayout — porta única de caminhos de clipes."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import warnings
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import (
    parse_clip_ref,
    clip_dir,
    layout_of,
    version_dir,
    artifact,
    next_version,
    safe_title,
    folder_name,
    resolve_asset,
    scan_clips,
    iter_clip_folders,
    is_valid_clip_ref,
    parse_clip_number,
)
from core.paths import Campaign


class ParseClipRefTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp
        self.cortes = self.campaign_root / "cortes"
        self.cortes.mkdir()

    def test_legacy_C01(self):
        """C01 resolve para pasta legada C01."""
        (self.cortes / "C01").mkdir()
        cr = parse_clip_ref(self.campaign_root, "C01")
        self.assertEqual(cr.number, 1)
        self.assertEqual(cr.layout, "legado")
        self.assertEqual(cr.folder.name, "C01")

    def test_lowercase_c1(self):
        """c1 resolve para pasta legada C01."""
        (self.cortes / "C01").mkdir()
        cr = parse_clip_ref(self.campaign_root, "c1")
        self.assertEqual(cr.number, 1)
        self.assertEqual(cr.layout, "legado")

    def test_number_1(self):
        """1 resolve para pasta legada C01."""
        (self.cortes / "C01").mkdir()
        cr = parse_clip_ref(self.campaign_root, "1")
        self.assertEqual(cr.number, 1)
        self.assertEqual(cr.layout, "legado")

    def test_number_001(self):
        """001 resolve para pasta legada C01."""
        (self.cortes / "C01").mkdir()
        cr = parse_clip_ref(self.campaign_root, "001")
        self.assertEqual(cr.number, 1)
        self.assertEqual(cr.layout, "legado")

    def test_number_with_title(self):
        """001 Título resolve para pasta legada C01 (título ignorado no legado)."""
        (self.cortes / "C01").mkdir()
        cr = parse_clip_ref(self.campaign_root, "001 Título do Clipe")
        self.assertEqual(cr.number, 1)
        self.assertEqual(cr.layout, "legado")

    def test_absolute_path(self):
        """Caminho absoluto de pasta existente."""
        (self.cortes / "C02").mkdir()
        cr = parse_clip_ref(self.campaign_root, str(self.cortes / "C02"))
        self.assertEqual(cr.number, 2)
        self.assertEqual(cr.layout, "legado")

    def test_new_layout_creates_folder(self):
        """Número sem pasta existente cria nova pasta no layout novo."""
        cr = parse_clip_ref(self.campaign_root, "3")
        self.assertEqual(cr.number, 3)
        self.assertEqual(cr.layout, "novo")
        self.assertEqual(cr.folder.name, "003")

    def test_new_layout_with_title(self):
        """Número com título cria pasta no layout novo com título."""
        cr = parse_clip_ref(self.campaign_root, "3 Meu Título")
        self.assertEqual(cr.number, 3)
        self.assertEqual(cr.layout, "novo")
        self.assertEqual(cr.folder.name, "003 Meu Título")

    def test_ambiguous_legacy_and_new(self):
        """Duas pastas com mesmo número (legado + novo) = ERRO."""
        (self.cortes / "C01").mkdir()
        (self.cortes / "001 Título").mkdir()
        with self.assertRaises(SystemExit) as cm:
            parse_clip_ref(self.campaign_root, "1")
        self.assertIn("clipe_ambiguo", str(cm.exception))

    def test_folder_without_prefix_ignored_with_warning(self):
        """Pasta sem prefixo numérico é ignorada com aviso."""
        (self.cortes / "outra-coisa").mkdir()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            clips = scan_clips(self.campaign_root)
            self.assertEqual(len(clips), 0)
            self.assertTrue(any("ignorada" in str(x.message) for x in w))


class ClipDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)

    def test_creates_new_layout_folder(self):
        """clip_dir cria pasta no layout novo se não existe."""
        folder = clip_dir(self.c, "5")
        self.assertTrue(folder.exists())
        self.assertEqual(folder.name, "005")

    def test_creates_new_layout_folder_with_title(self):
        """clip_dir cria pasta no layout novo com título."""
        folder = clip_dir(self.c, "5 Meu Clipe")
        self.assertTrue(folder.exists())
        self.assertEqual(folder.name, "005 Meu Clipe")

    def test_uses_existing_legacy_folder(self):
        """clip_dir usa pasta legada existente."""
        (self.c.cortes / "C07").mkdir(parents=True)
        folder = clip_dir(self.c, "C07")
        self.assertTrue(folder.exists())
        self.assertEqual(folder.name, "C07")


class LayoutOfTests(unittest.TestCase):
    def test_new_layout(self):
        """Pasta NNN Título é layout novo."""
        folder = Path("001 Título")
        self.assertEqual(layout_of(folder), "novo")

    def test_legacy_layout(self):
        """Pasta C## é layout legado."""
        folder = Path("C01")
        self.assertEqual(layout_of(folder), "legado")

    def test_not_a_clip(self):
        """Pasta sem padrão reconhecido retorna vazio."""
        folder = Path("outra-coisa")
        self.assertEqual(layout_of(folder), "")


class VersionDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)

    def test_new_layout_uses_subfolder(self):
        """Layout novo usa _fontes/<v>/."""
        from core.cliplayout import clip_dir
        clip_folder = clip_dir(self.c, "1 Teste")
        vdir = version_dir(clip_folder, "a")
        self.assertEqual(vdir.name, "a")
        self.assertIn("_fontes" + os.sep + "a", str(vdir))

    def test_legacy_uses_metadados_root(self):
        """Layout legado usa _fontes/."""
        (self.c.cortes / "C01").mkdir(parents=True)
        clip_folder = clip_dir(self.c, "C01")
        vdir = version_dir(clip_folder, "a")
        self.assertEqual(vdir.name, "_fontes")


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)

    def test_new_layout_mp4_in_root(self):
        """Layout novo: MP4 na raiz do clipe (com versão)."""
        from core.cliplayout import clip_dir
        clip_folder = clip_dir(self.c, "1 Teste")
        mp4 = artifact(clip_folder, "C01", "a", "standard-a.mp4")
        self.assertEqual(mp4, clip_folder / "standard-a.mp4")

    def test_new_layout_metadados_in_version_dir(self):
        """Layout novo: metadados em _fontes/<v>/."""
        from core.cliplayout import clip_dir
        clip_folder = clip_dir(self.c, "1 Teste")
        clip_json = artifact(clip_folder, "C01", "a", "clip.json")
        self.assertIn("_fontes" + os.sep + "a" + os.sep + "clip.json", str(clip_json))

    def test_legacy_mp4_in_root(self):
        """Layout legado: MP4 na raiz."""
        (self.c.cortes / "C01").mkdir(parents=True)
        clip_folder = clip_dir(self.c, "C01")
        mp4 = artifact(clip_folder, "C01", "", "standard.mp4")
        self.assertEqual(mp4, clip_folder / "standard.mp4")


class NextVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)

    def test_new_layout_unique_per_clip(self):
        """Layout novo: versão única por clipe (não por receita)."""
        from core.cliplayout import clip_dir
        clip_folder = clip_dir(self.c, "1 Teste")
        # Criar algumas versões
        (clip_folder / "standard-a.mp4").touch()
        (clip_folder / "interlude-b.mp4").touch()
        v = next_version(clip_folder, "standard")
        self.assertEqual(v, "c")  # a e b já usados

    def test_legacy_per_recipe(self):
        """Layout legado: versão por receita."""
        (self.c.cortes / "C01").mkdir(parents=True)
        clip_folder = clip_dir(self.c, "C01")
        (clip_folder / "standard-a.mp4").touch()
        v = next_version(clip_folder, "standard")
        self.assertEqual(v, "b")  # a já usado para standard


class SafeTitleTests(unittest.TestCase):
    def test_normal_title(self):
        """Título normal é mantido (dois-pontos é removido no Windows)."""
        self.assertEqual(safe_title("Benavidez: Why Train At 3 AM?"), "Benavidez Why Train At 3 AM")

    def test_reserved_name(self):
        """Nome reservado do Windows ganha underscores."""
        self.assertEqual(safe_title("CON"), "_CON_")
        self.assertEqual(safe_title("PRN"), "_PRN_")

    def test_long_title_truncated(self):
        """Título longo é truncado a 60 chars."""
        long_title = "a" * 100
        self.assertEqual(len(safe_title(long_title)), 60)

    def test_forbidden_chars_removed(self):
        """Caracteres proibidos são removidos (incluindo dois-pontos)."""
        self.assertEqual(safe_title('teste<>:"/\\|?*fim'), "teste fim")

    def test_trailing_dot_space_removed(self):
        """Ponto e espaço no final são removidos."""
        self.assertEqual(safe_title("teste. "), "teste")

    def test_emoji_and_accents(self):
        """Emoji e acentos são mantidos (não são proibidos no Windows moderno)."""
        # Caracteres Unicode são permitidos, só os proibidos do Windows são removidos
        self.assertIn("😀", safe_title("teste 😀"))


class FolderNameTests(unittest.TestCase):
    def test_format_no_hyphen(self):
        """Formato novo: NNN Título (sem hífen)."""
        self.assertEqual(folder_name(1, "Teste"), "001 Teste")
        self.assertEqual(folder_name(12, "Outro"), "012 Outro")

    def test_no_title(self):
        """Sem título: apenas NNN."""
        self.assertEqual(folder_name(1, ""), "001")


class ScanClipsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp
        self.cortes = self.campaign_root / "cortes"
        self.cortes.mkdir()

    def test_legacy_and_new_mixed(self):
        """Varre pastas legadas e novas, ordena por número."""
        (self.cortes / "C03").mkdir()
        (self.cortes / "001 Primeiro").mkdir()
        (self.cortes / "C02").mkdir()
        clips = scan_clips(self.campaign_root)
        self.assertEqual(len(clips), 3)
        self.assertEqual([c.number for c in clips], [1, 2, 3])
        self.assertEqual(clips[0].layout, "novo")
        self.assertEqual(clips[1].layout, "legado")
        self.assertEqual(clips[2].layout, "legado")


class IterClipFoldersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp
        self.cortes = self.campaign_root / "cortes"
        self.cortes.mkdir()

    def test_filter_by_layout(self):
        """Filtra por layout."""
        (self.cortes / "C01").mkdir()
        (self.cortes / "002 Novo").mkdir()
        novos = list(iter_clip_folders(self.campaign_root, "novo"))
        legados = list(iter_clip_folders(self.campaign_root, "legado"))
        self.assertEqual(len(novos), 1)
        self.assertEqual(len(legados), 1)
        self.assertEqual(novos[0].number, 2)
        self.assertEqual(legados[0].number, 1)


class ValidationTests(unittest.TestCase):
    """Testes para as novas funções de validação."""

    def test_is_valid_clip_ref_legacy_formats(self):
        """Formatos legados válidos: C01, c1, 1, 001."""
        self.assertTrue(is_valid_clip_ref("C01"))
        self.assertTrue(is_valid_clip_ref("c1"))
        self.assertTrue(is_valid_clip_ref("1"))
        self.assertTrue(is_valid_clip_ref("001"))
        self.assertTrue(is_valid_clip_ref("C14"))

    def test_is_valid_clip_ref_new_format_with_title(self):
        """Formato novo com título: '001 Título'."""
        self.assertTrue(is_valid_clip_ref("001 Título"))
        self.assertTrue(is_valid_clip_ref("1 Meu Clipe"))
        self.assertTrue(is_valid_clip_ref("C01 Título"))

    def test_is_valid_clip_ref_invalid(self):
        """Formatos inválidos."""
        self.assertFalse(is_valid_clip_ref(""))
        self.assertFalse(is_valid_clip_ref("   "))
        self.assertFalse(is_valid_clip_ref("outra-coisa"))
        self.assertFalse(is_valid_clip_ref("C"))  # sem número
        self.assertFalse(is_valid_clip_ref("C/01"))  # caminho
        self.assertFalse(is_valid_clip_ref("C\\01"))  # caminho windows
        self.assertFalse(is_valid_clip_ref("caminho/para/C01"))  # caminho relativo

    def test_parse_clip_number(self):
        """Extrai número do clipe de referências válidas."""
        self.assertEqual(parse_clip_number("C01"), 1)
        self.assertEqual(parse_clip_number("c1"), 1)
        self.assertEqual(parse_clip_number("1"), 1)
        self.assertEqual(parse_clip_number("001"), 1)
        self.assertEqual(parse_clip_number("001 Título"), 1)
        self.assertEqual(parse_clip_number("C14"), 14)
        self.assertIsNone(parse_clip_number(""))
        self.assertIsNone(parse_clip_number("outra-coisa"))
        self.assertIsNone(parse_clip_number("C/01"))


class ContentHashEncodeTests(unittest.TestCase):
    def test_encode_entra_no_hash(self):
        """Troca só-de-encode (veryfast->fast) muda o hash; mesmo encode não muda."""
        from core.cliplayout import content_hash
        spec = {"id": "C001", "recipe": "podcasts/janela-elegante"}
        h_fast = content_hash(spec, "podcasts/janela-elegante", 5, [], {"preset": "fast", "crf": 20})
        h_fast2 = content_hash(spec, "podcasts/janela-elegante", 5, [], {"preset": "fast", "crf": 20})
        h_very = content_hash(spec, "podcasts/janela-elegante", 5, [], {"preset": "veryfast", "crf": 20})
        self.assertEqual(h_fast, h_fast2)
        self.assertNotEqual(h_fast, h_very)

    def test_engine_entra_no_hash(self):
        """Rodada 9-C: marcador do motor (captions/graph) entra no hash — fix de
        captions.py muda a identidade e libera re-render (não barra como idêntico)."""
        from core.cliplayout import content_hash, engine_marker
        spec = {"id": "C001", "recipe": "podcasts/janela-elegante"}
        enc = {"preset": "fast", "crf": 20}
        h1 = content_hash(spec, "podcasts/janela-elegante", 5, [], enc, engine="motor-v1")
        h2 = content_hash(spec, "podcasts/janela-elegante", 5, [], enc, engine="motor-v2")
        self.assertNotEqual(h1, h2)
        self.assertEqual(h1, content_hash(spec, "podcasts/janela-elegante", 5, [], enc, engine="motor-v1"))
        self.assertTrue(engine_marker())   # default lê os arquivos reais, estável no processo
        self.assertEqual(content_hash(spec, "podcasts/janela-elegante", 5, [], enc),
                         content_hash(spec, "podcasts/janela-elegante", 5, [], enc))


class VersoesSpecSemSaidaTests(unittest.TestCase):
    def _clip(self, tmp: Path) -> Path:
        pasta = tmp / "001 Teste"
        pasta.mkdir()
        return pasta

    def test_lista_spec_sem_saida_quando_ha_renderizada(self):
        """Rodada 9-E (só listagem/dry-run): spec sem saida.json ao lado de versão
        renderizada = candidato a órfão; a renderizada nunca é candidata."""
        import tempfile
        from core.cliplayout import versoes_spec_sem_saida
        with tempfile.TemporaryDirectory() as d:
            pasta = self._clip(Path(d))
            for v, saida in (("a", True), ("b", False), ("c", False)):
                vd = pasta / "_fontes" / v
                vd.mkdir(parents=True)
                (vd / "clip.yaml").write_text("schema: clip/1\n", encoding="utf-8")
                if saida:
                    (vd / "saida.json").write_text("{}", encoding="utf-8")
            self.assertEqual([p.name for p in versoes_spec_sem_saida(pasta)], ["b", "c"])

    def test_spec_unico_sem_saida_nao_eh_candidato(self):
        """Sem nenhuma versão renderizada, o spec único é fluxo pré-render (faces/track)."""
        import tempfile
        from core.cliplayout import versoes_spec_sem_saida
        with tempfile.TemporaryDirectory() as d:
            pasta = self._clip(Path(d))
            vd = pasta / "_fontes" / "a"
            vd.mkdir(parents=True)
            (vd / "clip.yaml").write_text("schema: clip/1\n", encoding="utf-8")
            self.assertEqual(versoes_spec_sem_saida(pasta), [])


if __name__ == "__main__":
    unittest.main()