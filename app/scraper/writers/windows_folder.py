"""Arte do Windows da pasta da campanha (RF9, §7.7): capa + folder.ico + desktop.ini.

Recebe os bytes da capa do chamador (nunca baixa por URL). Valida tudo em
memória antes de escrever um byte sequer: magic (jpeg/png/webp) define a
extensão, o PIL abre a imagem e exige largura >= 640 — menor ou inválida =
``WindowsFolderError`` nomeado com zero escrita (``validate_cover`` expõe essa
validação pura p/ quem precisa rejeitar antes de escrever qualquer coisa).
Capa de outra extensão nunca é apagada (só warning). Escrita atômica e idempotente:
mesmos bytes → ``changed`` vazio e arquivos intactos. `attrib +h +s` nos
arquivos da raiz via runner injetável; falha vira warning, nunca erro.
"""
from __future__ import annotations

import hashlib
import io
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..vault import _atomic_write

__all__ = [
    "DESKTOP_INI",
    "CoverValidation",
    "WindowsFolderError",
    "WindowsFolderResult",
    "validate_cover",
    "write_windows_folder",
]

DESKTOP_INI = (
    "[.ShellClassInfo]\r\n"
    "IconResource=folder.ico,0\r\n"
    "\r\n"
    "[ViewState]\r\n"
    "Mode=\r\n"
    "Vid=\r\n"
    "FolderType=Generic\r\n"
)

_TAMANHOS_ICO = (16, 32, 48, 64, 128, 256)
_EXT_GERENCIADAS = ("jpg", "png", "webp")
_LARGURA_MINIMA = 640


class WindowsFolderError(RuntimeError):
    """Falha nomeada da arte do Windows; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class CoverValidation:
    """Resultado da validação pura da capa (extensão, dimensões, ICO gerado)."""

    ext: str
    ico_bytes: bytes
    largura: int
    altura: int


@dataclass(frozen=True)
class WindowsFolderResult:
    capa_path: Path | None = None
    ico_path: Path | None = None
    ini_path: Path | None = None
    changed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    capa_sha1: str = ""
    largura: int = 0
    altura: int = 0


def _sniff_ext_dados(data: bytes) -> tuple[str, str] | None:
    """(extensão, formato PIL) pelo magic; None = formato não suportado."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg", "JPEG"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "WEBP"
    return None


def _validar_e_gerar_ico(cover: bytes) -> tuple[str, bytes, int, int]:
    """(ext, ico_bytes, largura, altura) — tudo em memória, zero escrita.

    Magic divergente do que o PIL enxerga, imagem truncada ou ilegível =
    `capa_invalida`; largura < 640 = `capa_muito_pequena`.
    """
    sniff = _sniff_ext_dados(cover)
    if sniff is None:
        raise WindowsFolderError(
            "capa_formato_nao_suportado", "capa não é jpeg/png/webp (magic desconhecido)"
        )
    ext, formato_esperado = sniff
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: não deve ocorrer; Pillow é dependência do projeto
        raise WindowsFolderError("capa_pil_indisponivel", f"Pillow indisponível: {exc}") from exc
    try:
        with Image.open(io.BytesIO(cover)) as imagem:
            imagem.load()
            if imagem.format != formato_esperado:
                raise WindowsFolderError(
                    "capa_invalida",
                    f"magic diz {formato_esperado}, PIL enxerga {imagem.format}",
                )
            largura, altura = imagem.size
            if largura < _LARGURA_MINIMA:
                raise WindowsFolderError(
                    "capa_muito_pequena", f"capa com {largura}px de largura (< {_LARGURA_MINIMA})"
                )
            trabalho = imagem if imagem.mode in ("RGB", "RGBA") else imagem.convert("RGBA")
            if largura != altura:
                # Ícone de pasta é quadrado: crop central, sem distorcer nem
                # deixar o PIL gerar molduras 256x192 fora dos tamanhos pedidos.
                lado = min(largura, altura)
                trabalho = trabalho.crop(
                    ((largura - lado) // 2, (altura - lado) // 2, (largura + lado) // 2, (altura + lado) // 2)
                )
            buf = io.BytesIO()
            trabalho.save(
                buf, format="ICO", sizes=[(s, s) for s in _TAMANHOS_ICO]
            )
            ico_bytes = buf.getvalue()
    except WindowsFolderError:
        raise
    except Exception as exc:
        raise WindowsFolderError("capa_invalida", f"capa ilegível pelo PIL: {exc}") from exc
    return ext, ico_bytes, largura, altura


def validate_cover(cover_bytes: bytes) -> CoverValidation:
    """Validação pura da capa (magic + formato PIL + largura ≥640), zero escrita.

    Extraída do writer (fix round 1, Important 2) para o CLI poder rejeitar
    capa inválida/pequena ANTES de journal e de qualquer writer — inclusive
    em dry-run. O writer reutiliza esta mesma validação.
    """
    ext, ico_bytes, largura, altura = _validar_e_gerar_ico(bytes(cover_bytes))
    return CoverValidation(ext=ext, ico_bytes=ico_bytes, largura=largura, altura=altura)


def write_windows_folder(
    root: Path | str,
    cover_bytes: bytes | None,
    *,
    enabled: bool = True,
    attr_runner: Callable[..., Any] | None = None,
) -> WindowsFolderResult:
    """Grava `identidade/capa.<ext>`, `folder.ico` e `desktop.ini` na raiz.

    `enabled=False` ou `cover_bytes is None` = zero escrita (None com warning
    `capa_ausente`). Capa pré-existente de OUTRA extensão é sempre preservada
    (warning `capa_antiga_preservada:<ext>`): o nome `capa.*` não prova
    proveniência, então o writer nunca unlinka — mesma extensão segue o fluxo
    normal (atômica/idempotente). `attrib +h +s` roda só nos arquivos da raiz
    efetivamente (re)gravados; falha = `attrib_falhou:<nome>`.
    """
    raiz = Path(root)
    if not enabled:
        return WindowsFolderResult()
    if cover_bytes is None:
        return WindowsFolderResult(warnings=["capa_ausente"])
    capa = bytes(cover_bytes)
    validacao = validate_cover(capa)
    ext, ico_bytes, largura, altura = (
        validacao.ext, validacao.ico_bytes, validacao.largura, validacao.altura,
    )
    sha1 = hashlib.sha1(capa).hexdigest()

    capa_path = raiz / "identidade" / f"capa.{ext}"
    ico_path = raiz / "folder.ico"
    ini_path = raiz / "desktop.ini"
    desejados = [
        (capa_path, f"identidade/capa.{ext}", capa),
        (ico_path, "folder.ico", ico_bytes),
        (ini_path, "desktop.ini", DESKTOP_INI.encode("utf-8")),
    ]

    changed: list[str] = []
    warnings: list[str] = []
    gravados: list[Path] = []
    for path, rel, dados in desejados:
        if path.is_file() and path.read_bytes() == dados:
            continue
        _atomic_write(path, dados, replace=True)
        changed.append(rel)
        gravados.append(path)

    # Fix round 1 (Important 1): nunca unlinkar capa.* de outra extensão —
    # pode ser arquivo manual do usuário. Preserva e avisa, por extensão.
    for antiga_ext in _EXT_GERENCIADAS:
        if antiga_ext == ext:
            continue
        antiga = raiz / "identidade" / f"capa.{antiga_ext}"
        if antiga.is_file():
            warnings.append(f"capa_antiga_preservada:{antiga_ext}")

    runner: Callable[..., Any] = attr_runner or subprocess.run
    for path in (ico_path, ini_path):
        if path not in gravados:
            continue
        try:
            proc = runner(
                ["attrib", "+h", "+s", str(path)],
                capture_output=True, text=True, encoding="utf-8", timeout=30,
            )
            rc = getattr(proc, "returncode", 1)
        except Exception:
            rc = 1
        if rc != 0:
            warnings.append(f"attrib_falhou:{path.name}")

    return WindowsFolderResult(
        capa_path=capa_path,
        ico_path=ico_path,
        ini_path=ini_path,
        changed=changed,
        warnings=warnings,
        capa_sha1=sha1,
        largura=largura,
        altura=altura,
    )
