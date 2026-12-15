#!/usr/bin/env python3
"""
Phase 3: Exhaustive static verification of every generated HTML page in site/.
Checks:
- Proper <!DOCTYPE html> at start of every page
- Exactly one <h1> per page
- Meta description + Open Graph tags present
- Zero broken relative links or missing local images/audio/video/assets
- Zero leftover remote guiame1966.(net|com) /wp-content/uploads/ URLs
- Zero mixed-content http:// media sources
- Zero dead shortcodes ([text-slider], [one-half-first], [one-half])
"""
import json
import re
import urllib.parse
from pathlib import Path

import lxml.html

SITE = Path("/Volumes/NVMe/Users/renzo/gemini/gemini/guiame1966/site")
DEAD_SC = re.compile(r"\[(?:text-slider|/?one-half-first|/?one-half)\]", re.I)
OLD_UPLOAD_RE = re.compile(r"https?://(?:www\.)?guiame1966\.(?:net|com)/wp-content/", re.I)


def main():
    html_files = sorted(SITE.rglob("*.html"))
    issues = {
        "bad_doctype": [],
        "h1_mismatch": [],
        "missing_meta_desc": [],
        "missing_og": [],
        "dead_shortcodes": [],
        "remote_uploads_left": [],
        "http_media": [],
        "broken_local_links": [],
        "broken_local_media": [],
        "empty_img_alt": [],
    }
    stats = {
        "html_pages": len(html_files),
        "gallery_photos": 0,
        "audio_players": 0,
        "video_players": 0,
        "local_links_checked": 0,
        "local_media_checked": 0,
    }

    for f in html_files:
        rel_f = f.relative_to(SITE).as_posix()
        raw = f.read_text(encoding="utf-8", errors="replace")

        if not raw.lstrip().startswith("<!DOCTYPE html>"):
            issues["bad_doctype"].append(rel_f)
        if DEAD_SC.search(raw):
            issues["dead_shortcodes"].append(rel_f)
        if OLD_UPLOAD_RE.search(raw):
            issues["remote_uploads_left"].append(rel_f)

        doc = lxml.html.fromstring(raw)

        h1s = doc.xpath("//h1")
        if len(h1s) != 1:
            issues["h1_mismatch"].append({"page": rel_f, "count": len(h1s)})

        if not doc.xpath('//meta[@name="description"]/@content'):
            issues["missing_meta_desc"].append(rel_f)
        if not doc.xpath('//meta[@property="og:title"]/@content'):
            issues["missing_og"].append(rel_f)

        stats["gallery_photos"] += len(doc.xpath("//a[@data-lightbox]"))
        stats["audio_players"] += len(doc.xpath("//audio"))
        stats["video_players"] += len(doc.xpath("//video"))

        # Check all local media (img, source, link stylesheet/icon, script)
        for tag, attr in [("img", "src"), ("source", "src"), ("video", "src"), ("script", "src"), ("link", "href")]:
            for el in doc.xpath(f"//{tag}[@{attr}]"):
                val = (el.get(attr) or "").strip()
                if not val or val.startswith("data:"):
                    continue
                if val.startswith("http://"):
                    issues["http_media"].append({"page": rel_f, "tag": tag, "url": val})
                    continue
                if val.startswith("https://"):
                    continue
                stats["local_media_checked"] += 1
                clean = urllib.parse.unquote(val.split("#")[0].split("?")[0])
                target = (f.parent / clean).resolve()
                if not target.exists():
                    issues["broken_local_media"].append({"page": rel_f, "tag": tag, "ref": val})

        for img in doc.xpath("//img"):
            if img.get("alt") is None or not img.get("alt").strip():
                issues["empty_img_alt"].append({"page": rel_f, "src": img.get("src")})

        # Check all local <a href>
        for a in doc.xpath("//a[@href]"):
            href = (a.get("href") or "").strip()
            if not href or href.startswith("#") or href.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            stats["local_links_checked"] += 1
            clean = urllib.parse.unquote(href.split("#")[0].split("?")[0])
            target = (f.parent / clean).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                issues["broken_local_links"].append({"page": rel_f, "href": href})

    total_bytes = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file())
    stats["site_total_mb"] = round(total_bytes / 1048576, 2)
    stats["thumbs_count"] = len(list((SITE / "media/thumbs").rglob("*.jpg"))) if (SITE / "media/thumbs").exists() else 0

    summary = {
        "stats": stats,
        "issue_counts": {k: len(v) for k, v in issues.items()},
        "issues_sample": {k: v[:10] for k, v in issues.items() if v},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    (SITE.parent / "verify-report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
