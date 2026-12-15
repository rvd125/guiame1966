#!/usr/bin/env python3
"""
Phase 2: Build the clean, modern, self-contained static rebuild of guiame1966.net
strictly from backup/ into site/.

- Preserves all 30 pages, 95 posts, 4 categories, 21 Envira photo galleries,
  memorial sidebar, and all audio/video/document assets.
- Preserves original Spanish prose verbatim while cleaning broken HTML spacers,
  dead WordPress shortcodes, quirks mode, 3s splash loader, flashing obituary CSS,
  and mixed-content / defunct .com audio URLs.
- Generates fast 480px JPEG thumbnails for gallery grids while keeping 100% original
  full-resolution images for the Lightbox viewer.
"""
import html as html_lib
import json
import os
import re
import shutil
import urllib.parse
from datetime import datetime
from pathlib import Path

import lxml.html
from PIL import Image, ImageOps

ROOT = Path("/Volumes/NVMe/Users/renzo/gemini/gemini/guiame1966")
BACKUP = ROOT / "backup"
WP_JSON = BACKUP / "wp-json"
RAW_HTML = BACKUP / "html"
RAW_MEDIA = BACKUP / "media"
RAW_THEME = BACKUP / "theme"
SITE = ROOT / "site"
SITE_MEDIA = SITE / "media"
SITE_THUMBS = SITE / "media" / "thumbs"
SITE_ASSETS = SITE / "assets"
BASE_URL = "https://rvd125.github.io/guiame1966"

SIZE_RE = re.compile(r"-\d+x\d+(?:_c)?(?=\.[a-zA-Z0-9]+$)")
DEAD_SHORTCODES_RE = re.compile(
    r"\[(?:text-slider|/?one-half-first|/?one-half)\]", re.IGNORECASE
)
DOMAIN_UPLOAD_RE = re.compile(
    r"https?://(?:www\.)?guiame1966\.(?:net|com)(/wp-content/uploads/[^\s\"'<>?#)]+)",
    re.IGNORECASE,
)
DOMAIN_LINK_RE = re.compile(
    r"^https?://(?:www\.)?guiame1966\.(?:net|com)(/.*)?$", re.IGNORECASE
)

SPANISH_MONTHS = [
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]

AUDIO_TITLES = {
    "index-himno.mp3": "Himno de la Guardia Civil del Perú",
    "moran-marcha.mp3": "La Marcha de Morán",
    "instructores.mp3": "Marcha — Instructores",
    "el-condor-pasa.mp3": "El Cóndor Pasa",
    "historia-marcha-triunfal-aida.mp3": "Marcha Triunfal de Aida",
    "marcha-mix-peru.mp3": "Marcha Mix Perú",
    "album.mp3": "Música del Álbum Promocional",
}

DOC_GALLERY_SLUGS = {
    "revistas-publicadas",
    "boletin",
    "convocatorias",
    "integrantes",
    "organizacion-bodas-de-oro",
    "humor-policial",
}

NAV_ITEMS = [
    {"label": "Inicio", "path": ""},
    {
        "label": "Nosotros",
        "children": [
            {"label": "Quienes somos", "path": "quienes-somos"},
            {"label": "Misión, visión y valores", "path": "mision-vision-y-valores"},
            {"label": "Instructores", "path": "instructores"},
            {"label": "Relación de aspirantes 1962", "path": "relacion-de-aspirantes-1962"},
            {"label": "Relación de cadetes 1963", "path": "relacion-de-cadetes-1963"},
            {"label": "Revistas publicadas", "path": "revistas-publicadas"},
        ],
    },
    {
        "label": "Historia",
        "children": [
            {"label": "Guardia Civil del Perú", "path": "guardia-civil-del-peru"},
            {"label": "Tnte. Guillermo Alcántara", "path": "tnte-guillermo-alcantara"},
            {"label": "Qué significa GUIAME", "path": "que-significa-guiame"},
        ],
    },
    {"label": "Distintivos", "path": "distintivos"},
    {
        "label": "Junta Directiva",
        "children": [
            {"label": "Integrantes", "path": "integrantes"},
            {"label": "Contáctenos", "path": "contactenos"},
            {"label": "Organización Bodas de Oro", "path": "organizacion-bodas-de-oro"},
        ],
    },
    {
        "label": "Informativo",
        "children": [
            {"label": "Artículos de interés", "path": "articulos-de-interes"},
            {"label": "Boletín", "path": "boletin"},
            {"label": "Poemas de José Montoya Luján", "path": "poemas-de-jose-montoya-lujan"},
            {"label": "Fiestas", "path": "fiestas"},
            {"label": "Convocatorias", "path": "convocatorias"},
            {"label": "Escritos José Valdivia", "path": "category/escritos-jose-valvivia"},
            {"label": "Mario Cabanillas", "path": "mario-cabanillas"},
            {"label": "Fernando Dianderas Ottone", "path": "fernando-dianderas-ottone"},
        ],
    },
    {"label": "Obituario", "path": "obituario"},
    {
        "label": "Fotos",
        "children": [
            {"label": "Aspirantes", "path": "aspirantes"},
            {"label": "Álbum Fotográfico", "path": "album-fotografico"},
            {"label": "Bodas de Oro", "path": "bodas-de-oro"},
            {"label": "Bodas de Diamante", "path": "bodas-de-diamante"},
        ],
    },
    {"label": "Humor Policial", "path": "humor-policial"},
]


def format_spanish_date(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return f"{dt.day} de {SPANISH_MONTHS[dt.month]} de {dt.year}"
    except Exception:
        return iso_str[:10]


def rel_prefix(page_rel_path: str) -> str:
    """Return './' for root index.html, '../' for depth 1, '../../' for depth 2, etc."""
    clean = page_rel_path.strip("/")
    if not clean:
        return ""
    depth = len(clean.split("/"))
    return "../" * depth


def url_encode_rel(rel_path: str) -> str:
    """URL-encode path segments safely for href/src attributes."""
    return "/".join(urllib.parse.quote(seg, safe=":@!$&'()*+,;=-._~") for seg in rel_path.split("/"))


class MediaIndex:
    def __init__(self):
        self.files = {}  # lower rel path -> actual rel path under media/
        self.thumbs = {}  # actual rel path under media/ -> rel path under media/thumbs/

    def sync_and_index(self):
        SITE_ASSETS.mkdir(parents=True, exist_ok=True)
        SITE_MEDIA.mkdir(parents=True, exist_ok=True)
        SITE_THUMBS.mkdir(parents=True, exist_ok=True)

        # Copy emblem & generate favicon from load_logo.png
        logo_src = RAW_THEME / "wp-content/themes/guiame1966/media/load_logo.png"
        if logo_src.exists():
            emblem_dst = SITE_ASSETS / "emblem.png"
            shutil.copy2(logo_src, emblem_dst)
            try:
                with Image.open(logo_src) as im:
                    im = im.convert("RGBA")
                    im.thumbnail((128, 128), Image.Resampling.LANCZOS)
                    im.save(SITE_ASSETS / "favicon.png", "PNG", optimize=True)
            except Exception as e:
                print(f"  WARN favicon generation: {e}")

        # Copy all downloaded uploads from backup/media/wp-content/uploads -> site/media/wp-content/uploads
        src_uploads = RAW_MEDIA / "wp-content" / "uploads"
        dst_uploads = SITE_MEDIA / "wp-content" / "uploads"
        copied = 0
        if src_uploads.exists():
            for src in src_uploads.rglob("*"):
                if not src.is_file():
                    continue
                rel = src.relative_to(RAW_MEDIA).as_posix()
                dst = SITE_MEDIA / rel
                if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    copied += 1
                self.files[rel.lower()] = rel
        print(f"Media indexed: {len(self.files)} files ({copied} newly synced)")

    def resolve(self, raw_url: str) -> str | None:
        """Resolve a guiame1966.(net|com) /wp-content/uploads/... URL to local media/ rel path."""
        m = DOMAIN_UPLOAD_RE.search(raw_url)
        if not m:
            return None
        path = urllib.parse.unquote(m.group(1)).lstrip("/")
        # 1. Exact match
        if path.lower() in self.files:
            return "media/" + self.files[path.lower()]
        # 2. Strip WordPress resize suffix (-300x200 or -640x480_c)
        base = SIZE_RE.sub("", path)
        if base.lower() in self.files:
            return "media/" + self.files[base.lower()]
        return None

    def get_thumb(self, media_rel: str) -> str:
        """Return a 480px JPEG thumbnail path under media/thumbs/ (creating it on demand)."""
        if media_rel in self.thumbs:
            return self.thumbs[media_rel]
        src = SITE / media_rel
        if not src.exists() or src.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            return media_rel
        rel_sub = media_rel.removeprefix("media/")
        thumb_rel = "media/thumbs/" + str(Path(rel_sub).with_suffix(".jpg").as_posix())
        thumb_dst = SITE / thumb_rel
        if not thumb_dst.exists():
            try:
                thumb_dst.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(src) as im:
                    im = ImageOps.exif_transpose(im)
                    if im.mode in ("RGBA", "LA", "P"):
                        bg = Image.new("RGB", im.size, (255, 255, 255))
                        if im.mode == "P":
                            im = im.convert("RGBA")
                        bg.paste(im, mask=im.split()[-1] if "A" in im.mode else None)
                        im = bg
                    elif im.mode != "RGB":
                        im = im.convert("RGB")
                    im.thumbnail((520, 520), Image.Resampling.LANCZOS)
                    im.save(thumb_dst, "JPEG", quality=82, optimize=True)
            except Exception:
                self.thumbs[media_rel] = media_rel
                return media_rel
        self.thumbs[media_rel] = thumb_rel
        return thumb_rel


def extract_memorial_text() -> str:
    """Read the live mourning notice text from backed-up homepage sidebar."""
    home = (RAW_HTML / "index.html").read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<span class="blink">(.*?)</span>', home, re.S | re.I)
    if m:
        txt = re.sub(r"<[^>]+>", "", m.group(1))
        return html_lib.unescape(re.sub(r"\s+", " ", txt).strip())
    return "EN MEMORIA DE NUESTROS HERMANOS DE PROMOCIÓN QUE PARTIERON A LA GLORIA"


def render_nav(prefix: str, active_path: str) -> str:
    parts = []
    for item in NAV_ITEMS:
        if "children" in item:
            child_active = any(c["path"] == active_path for c in item["children"])
            cls = "nav-item has-dropdown" + (" active" if child_active else "")
            sub = []
            for c in item["children"]:
                href = f"{prefix}{c['path']}/" if c["path"] else (prefix or "./")
                c_cls = ' class="active"' if c["path"] == active_path else ""
                sub.append(f'<li{c_cls}><a href="{href}">{html_lib.escape(c["label"])}</a></li>')
            parts.append(
                f'<li class="{cls}">'
                f'<button type="button" class="nav-dropdown-btn" aria-expanded="false">'
                f'{html_lib.escape(item["label"])} <span class="nav-caret" aria-hidden="true"></span>'
                f"</button>"
                f'<ul class="nav-submenu">{"".join(sub)}</ul>'
                f"</li>"
            )
        else:
            p = item["path"]
            href = f"{prefix}{p}/" if p else (prefix or "./")
            cls = "nav-item" + (" active" if p == active_path else "")
            parts.append(
                f'<li class="{cls}"><a class="nav-link" href="{href}">{html_lib.escape(item["label"])}</a></li>'
            )
    return "".join(parts)


def render_sidebar(prefix: str, memorial_text: str) -> str:
    return f"""<aside class="sidebar" aria-label="Información y enlaces de interés">
  <div class="sidebar-box memorial-box">
    <span class="memorial-tag">Condolencias</span>
    <p>{html_lib.escape(memorial_text)}</p>
    <a href="{prefix}obituario/">Ver Obituario Promocional</a>
  </div>

  <div class="sidebar-box">
    <h2 class="sidebar-title">Enlaces Institucionales</h2>
    <ul class="sidebar-links">
      <li><a href="https://www.youtube.com/watch?v=ayffZPLBoVE" target="_blank" rel="noopener noreferrer">La Policía del Perú</a></li>
      <li><a href="https://www.facebook.com/direcciondepensiones.pnp/videos/778932405482613/" target="_blank" rel="noopener noreferrer">Guardia Civil del Perú</a></li>
      <li><a href="https://www.youtube.com/watch?v=pKa9UOD_M4g" target="_blank" rel="noopener noreferrer">Caballeros de la Ley</a></li>
      <li><a href="https://www.pnp.gob.pe/" target="_blank" rel="noopener noreferrer">PNP — Policía Nacional del Perú</a></li>
      <li><a href="http://asociacionlossinchis.org/" target="_blank" rel="noopener noreferrer">Asoc. Los Sinchis</a></li>
      <li><a href="http://www.casinodepolicia.org/" target="_blank" rel="noopener noreferrer">Casino de Policía</a></li>
      <li><a href="http://www.acenespargc.org/" target="_blank" rel="noopener noreferrer">Acenespar GC</a></li>
      <li><a href="https://www.pnp.gob.pe/info_legal/normas.html" target="_blank" rel="noopener noreferrer">Normas legales de interés ciudadano</a></li>
      <li><a href="https://www.mininter.gob.pe/serviciosDirectorio-de-Comisar%C3%ADas" target="_blank" rel="noopener noreferrer">Directorio de Comisarías (MININTER)</a></li>
    </ul>
  </div>

  <div class="sidebar-box">
    <h2 class="sidebar-title">Prensa y Radios en Vivo</h2>
    <ul class="sidebar-links">
      <li><a href="https://www.nytimes.com/" target="_blank" rel="noopener noreferrer">The New York Times</a></li>
      <li><a href="https://www.wsj.com/" target="_blank" rel="noopener noreferrer">Wall Street Journal</a></li>
      <li><a href="https://www.prensaescrita.com/" target="_blank" rel="noopener noreferrer">Prensa Escrita</a></li>
      <li><a href="https://rpp.pe/radioenvivo" target="_blank" rel="noopener noreferrer">RPP Noticias</a></li>
      <li><a href="https://www.radionacional.com.pe/envivo" target="_blank" rel="noopener noreferrer">Radio Nacional</a></li>
      <li><a href="https://www.radios.com.pe/exitosa-lima/" target="_blank" rel="noopener noreferrer">Radio La Exitosa</a></li>
      <li><a href="https://www.radiolakalle.pe/" target="_blank" rel="noopener noreferrer">Radio La Kalle</a></li>
    </ul>
  </div>

  <div class="sidebar-box">
    <h2 class="sidebar-title">Videos</h2>
    <ul class="sidebar-links">
      <li><a href="https://www.youtube.com/watch?v=cmZpySNPgsU" target="_blank" rel="noopener noreferrer">La Guardia Civil nunca muere</a></li>
      <li><a href="http://guardiacivildelperu.4t.com/videos.html" target="_blank" rel="noopener noreferrer">Guardia Civil del Perú</a></li>
    </ul>
  </div>
</aside>"""


def render_shell(
    *,
    title: str,
    description: str,
    page_rel_path: str,
    active_nav_path: str,
    main_html: str,
    memorial_text: str,
    og_image_rel: str = "assets/emblem.png",
) -> str:
    prefix = rel_prefix(page_rel_path)
    full_title = (
        "GUIAME 1966 — Promoción 1966 Tnte. GC Guillermo Alcántara Mena"
        if page_rel_path == ""
        else f"{title} — GUIAME 1966"
    )
    desc_clean = re.sub(r"\s+", " ", description).strip()[:160]
    if not desc_clean:
        desc_clean = "Asociación de Oficiales de la Guardia Civil del Perú — Promoción Agosto 1966 «Teniente GC Guillermo Alcántara Mena»."

    emblem_src = f"{prefix}assets/emblem.png"
    favicon_src = f"{prefix}assets/favicon.png"
    canonical_url = f"{BASE_URL}/{page_rel_path}/" if page_rel_path else f"{BASE_URL}/"
    og_img = f"{BASE_URL}/{url_encode_rel(og_image_rel)}"
    home_href = prefix or "./"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html_lib.escape(full_title)}</title>
  <meta name="description" content="{html_lib.escape(desc_clean)}">
  <link rel="canonical" href="{html_lib.escape(canonical_url)}">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="es_PE">
  <meta property="og:site_name" content="GUIAME 1966">
  <meta property="og:url" content="{html_lib.escape(canonical_url)}">
  <meta property="og:title" content="{html_lib.escape(full_title)}">
  <meta property="og:description" content="{html_lib.escape(desc_clean)}">
  <meta property="og:image" content="{html_lib.escape(og_img)}">
  <link rel="icon" type="image/png" href="{favicon_src}">
  <link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body style="--watermark-url: url('{emblem_src}');">
  <a class="skip-link" href="#contenido-principal">Ir al contenido principal</a>

  <header class="site-header">
    <div class="header-inner">
      <a class="header-brand" href="{home_href}">
        <img class="header-emblem" src="{emblem_src}" alt="Escudo GUIAME 1966" width="62" height="62">
        <div>
          <div class="site-title">GUIAME 1966</div>
          <div class="site-subtitle">Promoción 1966 · Tnte. GC Guillermo Alcántara Mena</div>
        </div>
      </a>
    </div>
  </header>

  <nav class="site-nav" aria-label="Menú principal">
    <div class="nav-inner">
      <button type="button" class="nav-toggle" aria-expanded="false" aria-controls="menu-principal">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z"/></svg>
        <span>Menú</span>
      </button>
      <ul id="menu-principal" class="nav-list">
        {render_nav(prefix, active_nav_path)}
      </ul>
    </div>
  </nav>

  <div class="page-shell">
    <main id="contenido-principal" class="main-card">
      {main_html}
    </main>
    {render_sidebar(prefix, memorial_text)}
  </div>

  <footer class="site-footer">
    <div class="footer-inner">
      <div>
        <p><strong>GUIAME 1966</strong> — Asociación de Oficiales de la Guardia Civil del Perú · Promoción Agosto 1966 «Tnte. GC Guillermo Alcántara Mena»</p>
        <p style="opacity: 0.82; font-size: 0.82rem; margin-top: 4px;">Partida Electrónica SUNARP N.º 11265645-2001 · Lima, Perú</p>
      </div>
      <div class="footer-links">
        <a href="{home_href}">Inicio</a>
        <a href="{prefix}articulos-de-interes/">Artículos</a>
        <a href="{prefix}obituario/">Obituario</a>
        <a href="{prefix}album-fotografico/">Álbum Fotográfico</a>
        <a href="{prefix}bodas-de-diamante/">Bodas de Diamante</a>
      </div>
    </div>
  </footer>

  <button type="button" class="back-to-top" aria-label="Volver arriba" title="Volver arriba">↑</button>
  <script src="{prefix}assets/app.js" defer></script>
</body>
</html>
"""


def clean_caption(raw_cap: str, fallback_prefix: str, index: int) -> str:
    cap = html_lib.unescape((raw_cap or "").strip())
    # Hide purely generic filename captions like "IMG_1234" or "portada" from ugly grid text, keep nice ones
    if not cap:
        return ""
    if re.fullmatch(r"(?:IMG|DSC|P|WA|WhatsApp Image)[_\-\s0-9a-zA-Z.]+", cap, re.I):
        return ""
    return cap


def transform_content(
    raw_html_fragment: str,
    *,
    page_slug: str,
    page_title: str,
    prefix: str,
    media: MediaIndex,
    known_routes: set[str],
) -> tuple[str, list[str], str | None]:
    """
    Clean a page/post's entry-content HTML fragment:
    - Extracts audio files into a list (removed from inline body to render as clean .audio-bar)
    - Converts Envira galleries into clean .gallery-section photo grids with Lightbox
    - Strips dead WordPress shortcodes ([text-slider], [one-half-first], etc.)
    - Cleans empty &nbsp; spacer paragraphs and empty headings without altering prose
    - Wraps <table> in responsive .table-wrap
    - Rewrites all internal guiame1966.(net|com) links and media URLs to local relative paths
    Returns: (cleaned_html, audio_rel_paths, first_image_rel_path)
    """
    audio_paths = []
    first_img_rel = None

    if not raw_html_fragment or not raw_html_fragment.strip():
        return "", audio_paths, None

    # Strip dead shortcodes only
    cleaned = DEAD_SHORTCODES_RE.sub("", raw_html_fragment)

    # Parse fragment safely inside a wrapper div
    wrapper = lxml.html.fragment_fromstring(f"<div>{cleaned}</div>")

    # 1. Extract and remove <audio> tags
    for audio_el in list(wrapper.xpath(".//audio")):
        srcs = []
        if audio_el.get("src"):
            srcs.append(audio_el.get("src"))
        for src_el in audio_el.xpath(".//source"):
            if src_el.get("src"):
                srcs.append(src_el.get("src"))
        for s in srcs:
            resolved = media.resolve(s)
            if resolved and resolved not in audio_paths:
                audio_paths.append(resolved)
        parent = audio_el.getparent()
        if parent is not None:
            parent.remove(audio_el)

    # 2. Replace Envira galleries with clean responsive photo grids
    gallery_counter = 0
    for envira_wrap in list(wrapper.xpath('.//div[contains(@class, "envira-gallery-wrap")]')):
        gallery_counter += 1
        group_id = f"gal-{page_slug}-{gallery_counter}"
        items = []
        seen_hrefs = set()

        for a_el in envira_wrap.xpath('.//a[contains(@class, "envira-gallery-link")]'):
            href = a_el.get("href") or ""
            img_el = a_el.find(".//img")
            fallback_src = ""
            if img_el is not None:
                fallback_src = img_el.get("data-envira-src") or img_el.get("src") or ""
            resolved = media.resolve(href) or media.resolve(fallback_src)
            if not resolved or resolved in seen_hrefs:
                continue
            seen_hrefs.add(resolved)
            raw_cap = a_el.get("data-envira-caption") or a_el.get("title") or ""
            items.append((resolved, raw_cap))

        # Remove immediately following <noscript> fallback Envira emits
        nxt = envira_wrap.getnext()
        if nxt is not None and nxt.tag == "noscript":
            nxt.getparent().remove(nxt)

        if not items:
            envira_wrap.getparent().remove(envira_wrap)
            continue

        if first_img_rel is None:
            first_img_rel = items[0][0]

        grid_cls = "photo-grid"
        if len(items) == 1:
            grid_cls += " single-photo"
        elif len(items) == 2:
            grid_cls += " two-photos"
        if page_slug in DOC_GALLERY_SLUGS:
            grid_cls += " doc-gallery"

        cards_html = []
        for idx, (full_rel, raw_cap) in enumerate(items, 1):
            full_href = f"{prefix}{url_encode_rel(full_rel)}"
            thumb_rel = full_rel if len(items) <= 2 else media.get_thumb(full_rel)
            thumb_src = f"{prefix}{url_encode_rel(thumb_rel)}"
            cap_text = clean_caption(raw_cap, page_title, idx)
            alt_text = cap_text if cap_text else f"{page_title} — fotografía {idx}"
            cap_html = f'<figcaption class="photo-caption">{html_lib.escape(cap_text)}</figcaption>' if (cap_text and len(items) > 1 and not cap_text.lower().startswith("bodas de oro (")) else ""
            lb_cap = cap_text if not cap_text.lower().startswith("bodas de oro (") else f"{page_title} — foto {idx}"
            cards_html.append(
                f'<figure class="photo-card">'
                f'<a href="{full_href}" data-lightbox="{group_id}" data-caption="{html_lib.escape(lb_cap)}">'
                f'<img src="{thumb_src}" alt="{html_lib.escape(alt_text)}" loading="lazy" decoding="async">'
                f"</a>"
                f"{cap_html}"
                f"</figure>"
            )

        meta_bar = (
            f'<div class="gallery-meta"><span>Galería fotográfica ({len(items)} imágenes)</span>'
            f"<span>Haz clic en cualquier imagen para ampliarla</span></div>"
            if len(items) > 2
            else ""
        )
        gal_html = (
            f'<section class="gallery-section" aria-label="Galería de imágenes">'
            f"{meta_bar}"
            f'<div class="{grid_cls}">{"".join(cards_html)}</div>'
            f"</section>"
        )
        new_node = lxml.html.fragment_fromstring(gal_html)
        envira_wrap.getparent().replace(envira_wrap, new_node)

    # Remove any stray <noscript> tags left by Envira
    for ns in list(wrapper.xpath(".//noscript")):
        ns.getparent().remove(ns)

    # 3. Fix remaining inline <img> tags (resolve local uploads, strip remote srcset, ensure alt)
    img_idx = 0
    for img_el in list(wrapper.xpath(".//img")):
        # Skip images inside our newly generated .gallery-section
        if img_el.xpath("ancestor::section[contains(@class, 'gallery-section')]"):
            continue
        img_idx += 1
        src = img_el.get("src") or ""
        resolved = media.resolve(src)
        if resolved:
            if first_img_rel is None:
                first_img_rel = resolved
            img_el.set("src", f"{prefix}{url_encode_rel(resolved)}")
            for attr in ("srcset", "sizes", "fetchpriority"):
                if attr in img_el.attrib:
                    del img_el.attrib[attr]
            img_el.set("loading", "lazy")
            img_el.set("decoding", "async")
            if not (img_el.get("alt") or "").strip():
                img_el.set("alt", f"{page_title} — imagen {img_idx}")
        elif DOMAIN_UPLOAD_RE.search(src):
            # Original server returned 404 for this image; drop dead broken <img>
            parent = img_el.getparent()
            if parent is not None:
                parent.remove(img_el)

    # 4. Fix <video> / <source> tags
    for vid in list(wrapper.xpath(".//video")):
        vid.set("controls", "controls")
        vid.set("preload", "metadata")
        if "autoplay" in vid.attrib:
            del vid.attrib["autoplay"]
        if vid.get("src"):
            r = media.resolve(vid.get("src"))
            if r:
                vid.set("src", f"{prefix}{url_encode_rel(r)}")
        for s_el in vid.xpath(".//source"):
            if s_el.get("src"):
                r = media.resolve(s_el.get("src"))
                if r:
                    s_el.set("src", f"{prefix}{url_encode_rel(r)}")
        for a_el in vid.xpath(".//a"):
            if a_el.text and DOMAIN_UPLOAD_RE.search(a_el.text):
                a_el.text = "Descargar video"

    # 5. Rewrite internal <a href="..."> links & media links
    for a_el in list(wrapper.xpath(".//a[@href]")):
        if a_el.xpath("ancestor::section[contains(@class, 'gallery-section')]"):
            continue
        href = (a_el.get("href") or "").strip()
        if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        r_media = media.resolve(href)
        if r_media:
            a_el.set("href", f"{prefix}{url_encode_rel(r_media)}")
            # If link wraps an image, hook lightbox!
            if a_el.find("img") is not None and r_media.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                a_el.set("data-lightbox", f"inline-{page_slug}")
            continue
        m_dom = DOMAIN_LINK_RE.match(href)
        if m_dom:
            subpath = (m_dom.group(1) or "/").strip("/")
            if subpath == "" or subpath == "inicio":
                a_el.set("href", prefix or "./")
            elif subpath in known_routes:
                a_el.set("href", f"{prefix}{subpath}/")
            else:
                # Keep relative if it looks like a site slug
                a_el.set("href", f"{prefix}{subpath}/")
        elif href.startswith("http://") or href.startswith("https://"):
            a_el.set("target", "_blank")
            a_el.set("rel", "noopener noreferrer")

    # 6. Wrap <table> elements in .table-wrap and strip fixed pixel widths
    for tbl in list(wrapper.xpath(".//table")):
        if tbl.getparent() is not None and tbl.getparent().get("class") == "table-wrap":
            continue
        for attr in ("width", "style"):
            if attr in tbl.attrib:
                del tbl.attrib[attr]
        wrap_div = lxml.html.Element("div", {"class": "table-wrap"})
        parent = tbl.getparent()
        idx = list(parent).index(tbl)
        parent.remove(tbl)
        wrap_div.append(tbl)
        parent.insert(idx, wrap_div)

    # 7. Clean empty spacer paragraphs (&nbsp; only) and empty headings (h2/h3/h4)
    for el in list(wrapper.xpath(".//p | .//h2 | .//h3 | .//h4")):
        if el.xpath(".//img | .//video | .//iframe | .//table | .//section | .//a[@href]"):
            continue
        txt = "".join(el.itertext()).replace("\xa0", "").strip()
        if not txt:
            p = el.getparent()
            if p is not None:
                p.remove(el)

    # Remove inline <style> or <script> inside body content if any
    for tag in list(wrapper.xpath(".//script | .//style")):
        p = tag.getparent()
        if p is not None:
            p.remove(tag)

    # Serialize inner HTML of wrapper
    inner = (wrapper.text or "") + "".join(
        lxml.html.tostring(child, encoding="unicode", method="html") for child in wrapper
    )
    return inner.strip(), audio_paths, first_img_rel


def render_audio_bars(audio_paths: list[str], prefix: str) -> str:
    if not audio_paths:
        return ""
    bars = []
    for ap in audio_paths:
        fname = Path(ap).name.lower()
        label = AUDIO_TITLES.get(fname, f"Audio: {Path(ap).stem.replace('-', ' ').title()}")
        src = f"{prefix}{url_encode_rel(ap)}"
        bars.append(
            f'<div class="audio-bar">'
            f'  <span class="audio-label">♪ {html_lib.escape(label)}</span>'
            f'  <audio controls preload="none"><source src="{src}" type="audio/mpeg">Tu navegador no soporta audio HTML5.</audio>'
            f"</div>"
        )
    return "\n".join(bars)


def extract_entry_content_from_backup(html_file: Path) -> str | None:
    if not html_file.exists():
        return None
    raw = html_file.read_text(encoding="utf-8", errors="replace")
    m = re.search(
        r'<div class="entry-content">(.*?)</div>\s*<!-- /entry content -->',
        raw,
        re.S | re.I,
    )
    if m:
        return m.group(1)
    return None


def extract_section_audio_from_backup(html_file: Path, media: MediaIndex) -> list[str]:
    """Catch <audio> tags that the WP theme placed outside .entry-content (e.g., archive pages)."""
    if not html_file.exists():
        return []
    raw = html_file.read_text(encoding="utf-8", errors="replace")
    found = []
    for u in re.findall(r'<source[^>]+src=["\']([^"\']+\.mp3[^"\']*)["\']', raw, re.I):
        r = media.resolve(u)
        if r and r not in found:
            found.append(r)
    return found


def strip_text(html_str: str) -> str:
    if not html_str:
        return ""
    txt = re.sub(r"<[^>]+>", " ", html_str)
    return html_lib.unescape(re.sub(r"\s+", " ", txt).strip())


def build_archive_main(
    *,
    heading: str,
    posts_list: list[dict],
    categories_map: dict[int, dict],
    prefix: str,
    audio_paths: list[str],
    show_category_filters: bool = True,
    intro_note: str = "",
) -> str:
    audio_html = render_audio_bars(audio_paths, prefix)

    # Filter pills
    pills_html = ""
    if show_category_filters:
        cat_counts = {}
        for p in posts_list:
            for cid in p.get("categories", []):
                cat_counts[cid] = cat_counts.get(cid, 0) + 1
        pills = [
            f'<button type="button" class="filter-pill active" data-cat="all" aria-pressed="true">Todos ({len(posts_list)})</button>'
        ]
        for cid, cobj in sorted(categories_map.items(), key=lambda kv: -cat_counts.get(kv[0], 0)):
            cnt = cat_counts.get(cid, 0)
            if cnt == 0:
                continue
            cname = "General" if cobj["slug"] == "sin-categoria" else cobj["name"]
            pills.append(
                f'<button type="button" class="filter-pill" data-cat="{cobj["slug"]}" aria-pressed="false">'
                f"{html_lib.escape(cname)} ({cnt})</button>"
            )
        pills_html = f'<div class="filter-pills" role="group" aria-label="Filtrar por categoría">{"".join(pills)}</div>'

    cards = []
    for p in posts_list:
        title = html_lib.unescape(p["title"]["rendered"]).strip()
        slug = p["slug"]
        date_str = format_spanish_date(p["date"])
        cat_slugs = [categories_map[c]["slug"] for c in p.get("categories", []) if c in categories_map]
        cat_names = [
            ("General" if categories_map[c]["slug"] == "sin-categoria" else categories_map[c]["name"])
            for c in p.get("categories", [])
            if c in categories_map
        ]
        cat_label = cat_names[0] if cat_names else "Artículo"
        excerpt = strip_text(p.get("excerpt", {}).get("rendered", ""))
        if not excerpt:
            excerpt = strip_text(p.get("content", {}).get("rendered", ""))
        if len(excerpt) > 190:
            excerpt = excerpt[:187].rsplit(" ", 1)[0] + "…"
        search_blob = f"{title} {excerpt} {' '.join(cat_names)} {date_str}"
        cards.append(
            f'<article class="post-card" data-cats="{",".join(cat_slugs)}" data-search="{html_lib.escape(search_blob)}">'
            f'  <div class="post-card-meta"><span>{html_lib.escape(date_str)}</span><span>{html_lib.escape(cat_label)}</span></div>'
            f'  <h2><a href="{prefix}{slug}/">{html_lib.escape(title)}</a></h2>'
            f'  <p>{html_lib.escape(excerpt) if excerpt else "Ver publicación completa."}</p>'
            f'  <a class="read-more" href="{prefix}{slug}/">Leer artículo →</a>'
            f"</article>"
        )

    intro_html = f'<p style="text-align:center; color:var(--gc-muted); margin-top:-8px;">{html_lib.escape(intro_note)}</p>' if intro_note else ""
    return f"""<h1 class="page-title">{html_lib.escape(heading)}</h1>
{intro_html}
{audio_html}
<div class="archive-controls">
  <label for="archive-search" class="skip-link">Buscar artículos</label>
  <input id="archive-search" class="archive-search" type="search" placeholder="Buscar por título, autor o tema…" autocomplete="off">
  {pills_html}
  <p class="archive-count">Mostrando {len(posts_list)} de {len(posts_list)} artículos</p>
</div>
<div class="post-grid">
  {"".join(cards)}
</div>"""


def main():
    print("=== Building GUIAME 1966 Static Site ===")
    pages = json.loads((WP_JSON / "pages.json").read_text(encoding="utf-8"))
    posts = json.loads((WP_JSON / "posts.json").read_text(encoding="utf-8"))
    categories = json.loads((WP_JSON / "categories.json").read_text(encoding="utf-8"))

    categories_map = {c["id"]: c for c in categories}
    # Sort posts newest first
    posts.sort(key=lambda p: p.get("date", ""), reverse=True)

    media = MediaIndex()
    media.sync_and_index()
    memorial_text = extract_memorial_text()

    # Collect all valid generated route slugs
    known_routes = set()
    for p in pages:
        if p["slug"] != "inicio":
            known_routes.add(p["slug"])
    for p in posts:
        known_routes.add(p["slug"])
    for c in categories:
        known_routes.add(f"category/{c['slug']}")
    known_routes.add("category/escritos-jose-valdivia")

    generated_urls = []

    # 1. Generate all 30 Pages
    print(f"\nGenerating {len(pages)} pages...")
    for p in pages:
        slug = p["slug"]
        title = html_lib.unescape(p["title"]["rendered"]).strip()
        is_home = slug == "inicio"
        rel_path = "" if is_home else slug
        out_file = SITE / ("index.html" if is_home else f"{slug}/index.html")
        backup_html = RAW_HTML / ("index.html" if is_home else f"{slug}/index.html")
        prefix = rel_prefix(rel_path)

        # Special archive pages
        if slug == "articulos-de-interes":
            audio_paths = extract_section_audio_from_backup(backup_html, media)
            main_html = build_archive_main(
                heading="Artículos de interés",
                posts_list=posts,
                categories_map=categories_map,
                prefix=prefix,
                audio_paths=audio_paths,
                show_category_filters=True,
            )
            desc = f"Archivo de {len(posts)} artículos, cartas y reflexiones de la Promoción GUIAME 1966."
            og_img = "assets/emblem.png"
        elif slug == "escritos-jose-valvivia":
            val_cat = next((c for c in categories if c["slug"] == "escritos-jose-valvivia"), None)
            val_posts = [x for x in posts if val_cat and val_cat["id"] in x.get("categories", [])]
            main_html = build_archive_main(
                heading="Escritos José Valdivia",
                posts_list=val_posts,
                categories_map=categories_map,
                prefix=prefix,
                audio_paths=[],
                show_category_filters=False,
            )
            desc = f"Colección de {len(val_posts)} escritos de José Carlos Manuel Valdivia Sotomayor — GUIAME 1966."
            og_img = "assets/emblem.png"
        else:
            raw_entry = extract_entry_content_from_backup(backup_html)
            if raw_entry is None:
                raw_entry = (p.get("content") or {}).get("rendered", "")
            body_html, audio_paths, first_img = transform_content(
                raw_entry,
                page_slug=slug,
                page_title=title,
                prefix=prefix,
                media=media,
                known_routes=known_routes,
            )
            # Also catch page-level audio outside entry-content
            for extra_a in extract_section_audio_from_backup(backup_html, media):
                if extra_a not in audio_paths:
                    audio_paths.append(extra_a)

            if not body_html:
                body_html = (
                    '<div class="empty-notice">'
                    "<p>Esta sección aún no cuenta con contenido publicado.</p>"
                    "</div>"
                )

            audio_html = render_audio_bars(audio_paths, prefix)
            main_html = (
                f'<article class="page-article">'
                f'  <h1 class="page-title">{html_lib.escape(title)}</h1>'
                f"  {audio_html}"
                f'  <div class="entry-content">{body_html}</div>'
                f"</article>"
            )
            desc = strip_text(body_html)[:160] or f"{title} — Promoción GUIAME 1966."
            og_img = first_img or "assets/emblem.png"

        page_doc = render_shell(
            title=title,
            description=desc,
            page_rel_path=rel_path,
            active_nav_path=rel_path,
            main_html=main_html,
            memorial_text=memorial_text,
            og_image_rel=og_img,
        )
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(page_doc, encoding="utf-8")
        generated_urls.append(rel_path)

    # 2. Generate all 95 Posts
    print(f"Generating {len(posts)} posts...")
    for idx, p in enumerate(posts):
        slug = p["slug"]
        title = html_lib.unescape(p["title"]["rendered"]).strip()
        rel_path = slug
        out_file = SITE / f"{slug}/index.html"
        backup_html = RAW_HTML / f"{slug}/index.html"
        prefix = rel_prefix(rel_path)

        raw_entry = extract_entry_content_from_backup(backup_html)
        if raw_entry is None:
            raw_entry = (p.get("content") or {}).get("rendered", "")
        body_html, audio_paths, first_img = transform_content(
            raw_entry,
            page_slug=slug,
            page_title=title,
            prefix=prefix,
            media=media,
            known_routes=known_routes,
        )
        for extra_a in extract_section_audio_from_backup(backup_html, media):
            if extra_a not in audio_paths:
                audio_paths.append(extra_a)

        date_str = format_spanish_date(p["date"])
        cat_links = []
        for cid in p.get("categories", []):
            if cid in categories_map:
                c = categories_map[cid]
                cname = "General" if c["slug"] == "sin-categoria" else c["name"]
                cat_links.append(
                    f'<a class="badge-cat" href="{prefix}category/{c["slug"]}/">{html_lib.escape(cname)}</a>'
                )

        prev_post = posts[idx + 1] if idx + 1 < len(posts) else None
        next_post = posts[idx - 1] if idx > 0 else None
        nav_parts = []
        if prev_post:
            pt = html_lib.unescape(prev_post["title"]["rendered"]).strip()
            nav_parts.append(
                f'<a class="nav-prev" href="{prefix}{prev_post["slug"]}/">'
                f'<span class="nav-label">← Artículo anterior</span>{html_lib.escape(pt)}</a>'
            )
        else:
            nav_parts.append("<span></span>")
        if next_post:
            nt = html_lib.unescape(next_post["title"]["rendered"]).strip()
            nav_parts.append(
                f'<a class="nav-next" href="{prefix}{next_post["slug"]}/">'
                f'<span class="nav-label">Artículo siguiente →</span>{html_lib.escape(nt)}</a>'
            )
        else:
            nav_parts.append("<span></span>")

        audio_html = render_audio_bars(audio_paths, prefix)
        main_html = (
            f'<article class="post-article">'
            f'  <h1 class="page-title">{html_lib.escape(title)}</h1>'
            f'  <div class="post-meta"><span>Publicado el {html_lib.escape(date_str)}</span>{"".join(cat_links)}</div>'
            f"  {audio_html}"
            f'  <div class="entry-content">{body_html}</div>'
            f'  <nav class="post-nav" aria-label="Navegación entre artículos">{"".join(nav_parts)}</nav>'
            f"</article>"
        )
        desc = strip_text(body_html)[:160] or f"{title} — Artículos de interés GUIAME 1966."
        page_doc = render_shell(
            title=title,
            description=desc,
            page_rel_path=rel_path,
            active_nav_path="articulos-de-interes",
            main_html=main_html,
            memorial_text=memorial_text,
            og_image_rel=first_img or "assets/emblem.png",
        )
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(page_doc, encoding="utf-8")
        generated_urls.append(rel_path)

    # 3. Generate Category Archives (+ clean spelling alias for escritos-jose-valdivia)
    print(f"Generating {len(categories)} category archives (+ alias)...")
    for c in categories:
        cslug = c["slug"]
        cname = "Artículos Generales" if cslug == "sin-categoria" else c["name"]
        cposts = [p for p in posts if c["id"] in p.get("categories", [])]
        rel_path = f"category/{cslug}"
        prefix = rel_prefix(rel_path)
        main_html = build_archive_main(
            heading=cname,
            posts_list=cposts,
            categories_map=categories_map,
            prefix=prefix,
            audio_paths=[],
            show_category_filters=False,
        )
        page_doc = render_shell(
            title=cname,
            description=f"{cname} ({len(cposts)} artículos) — GUIAME 1966.",
            page_rel_path=rel_path,
            active_nav_path=rel_path if cslug == "escritos-jose-valvivia" else "articulos-de-interes",
            main_html=main_html,
            memorial_text=memorial_text,
        )
        out_file = SITE / f"{rel_path}/index.html"
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(page_doc, encoding="utf-8")
        generated_urls.append(rel_path)

        if cslug == "escritos-jose-valvivia":
            alias_path = "category/escritos-jose-valdivia"
            alias_out = SITE / f"{alias_path}/index.html"
            alias_out.parent.mkdir(parents=True, exist_ok=True)
            alias_out.write_text(page_doc, encoding="utf-8")
            generated_urls.append(alias_path)

    # 4. Generate 404.html, robots.txt, sitemap.xml
    not_found_main = (
        '<article class="page-article">'
        '  <h1 class="page-title">Página no encontrada</h1>'
        '  <div class="empty-notice">'
        '    <p>La página solicitada no existe o fue movida.</p>'
        '    <p style="margin-top:14px;"><a href="./">Volver al inicio de GUIAME 1966</a> · '
        '    <a href="articulos-de-interes/">Ver artículos de interés</a></p>'
        "  </div>"
        "</article>"
    )
    (SITE / "404.html").write_text(
        render_shell(
            title="Página no encontrada",
            description="Página no encontrada en GUIAME 1966.",
            page_rel_path="",
            active_nav_path="",
            main_html=not_found_main,
            memorial_text=memorial_text,
        ),
        encoding="utf-8",
    )

    (SITE / ".nojekyll").write_text("", encoding="utf-8")

    (SITE / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )

    sm_lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in sorted(set(generated_urls)):
        loc = f"{BASE_URL}/{u}/" if u else f"{BASE_URL}/"
        sm_lines.append(f"  <url><loc>{loc}</loc></url>")
    sm_lines.append("</urlset>\n")
    (SITE / "sitemap.xml").write_text("\n".join(sm_lines), encoding="utf-8")

    print(f"\n=== BUILD COMPLETE: {len(generated_urls)} HTML pages generated in {SITE} ===")


if __name__ == "__main__":
    main()
