"""Baixa imagens do Wikimedia Commons (só licenças que não exigem crédito: domínio público / CC0) e grava, ao lado de cada
imagem, um manifesto `<arquivo>.meta.json` com a fonte, a licença, a descrição original do Commons e um bloco `visual` vazio
para ser preenchido depois de LER a imagem (ver assets/meta.py).
Só rede + escrita em content/assets/. Nada em raw/.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from core.asset_schema import normalize_image_meta
from core.atomicio import read_json, write_json
from core.paths import ASSETS_ROOT

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "clipping-assets/0.2 (projeto pessoal; matheuhsr@gmail.com)"}
PD_OK = re.compile(r"^(public domain|pd\b|pd-|cc0)", re.I)
BY_OK = re.compile(r"^cc by [\d.]+$", re.I)      # CC BY puro: exige crédito, permite obra derivada (recorte) sem share-alike


def _api(**p) -> dict:
    p.update(format="json", formatversion="2")
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(p), headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=40))


def _plain(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html or "").split())


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:90]


def search(query: str, limit: int = 50, offset: int = 0) -> list[dict]:
    d = _api(action="query", generator="search", gsrsearch=query, gsrnamespace=6, gsrlimit=limit, gsroffset=offset,
             prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1600,
             iiextmetadatafilter="LicenseShortName|Artist|ImageDescription|DateTimeOriginal")
    return d.get("query", {}).get("pages", [])


def fetch(query: str, dest: Path, max_n: int, must: str = "", min_w: int = 700, pages: int = 3, allow_by: bool = False) -> list[Path]:
    dest = Path(dest)
    if not dest.is_relative_to(ASSETS_ROOT):
        raise SystemExit(f"assets-fetch só escreve dentro de content/assets/ ({dest})")
    dest.mkdir(parents=True, exist_ok=True)
    got: list[Path] = []
    seen_titles = {normalize_image_meta(read_json(f))["source"]["title"] for f in dest.glob("*.meta.json")}
    for pg in range(pages):
        for page in sorted(search(query, 50, pg * 50), key=lambda x: x.get("index", 0)):
            if len(got) >= max_n:
                return got
            ii = (page.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata", {})
            lic = md.get("LicenseShortName", {}).get("value", "")
            title = page["title"]
            if (not (PD_OK.match(lic) or (allow_by and BY_OK.match(lic))) or ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < min_w
                    or (must and must.lower() not in title.lower()) or title in seen_titles):
                continue
            slug = slugify(title[5:].rsplit(".", 1)[0])
            ext = ".png" if ii["mime"] == "image/png" else ".jpg"
            img = dest / f"{slug}{ext}"
            if img.exists():
                continue
            req = urllib.request.Request(ii.get("thumburl") or ii["url"], headers=UA)
            img.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            w, h = ii.get("thumbwidth", ii["width"]), ii.get("thumbheight", ii["height"])
            write_json(Path(str(img) + ".meta.json"), {
                "schema": "image-meta/2",
                "source": {"site": "Wikimedia Commons", "page": ii["descriptionurl"], "title": title, "license": lic,
                           "author": _plain(md.get("Artist", {}).get("value", "")),
                           "description": _plain(md.get("ImageDescription", {}).get("value", ""))[:400],
                           "date": _plain(md.get("DateTimeOriginal", {}).get("value", ""))},
                "file": {"width": w, "height": h, "aspect": round(w / h, 3)},
                "defaults": {"license": "free" if PD_OK.match(lic) else "licensed", "ai_generated": False},
                "visual": None,
            }, indent=1)
            seen_titles.add(title)
            got.append(img)
    return got
