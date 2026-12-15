#!/usr/bin/env python3
"""
Phase 1a: Back up all WP-JSON endpoints, sitemaps, theme assets, and rendered HTML
for https://www.guiame1966.net, and emit a complete manifest of media URLs.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = "https://www.guiame1966.net"
ROOT = Path("/Volumes/NVMe/Users/renzo/gemini/gemini/guiame1966")
BACKUP = ROOT / "backup"
WP_JSON_DIR = BACKUP / "wp-json"
HTML_DIR = BACKUP / "html"
THEME_DIR = BACKUP / "theme"
RAW_DIR = BACKUP / "raw"

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

for d in (WP_JSON_DIR, HTML_DIR, THEME_DIR, RAW_DIR):
    d.mkdir(parents=True, exist_ok=True)


def fetch_bytes(url: str, retries: int = 3):
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                last_err = e
                continue
            return e.code, dict(e.headers), e.read()
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None, {}, str(e).encode("utf-8")
    return None, {}, str(last_err).encode("utf-8")


def fetch_paginated_json(endpoint: str):
    items = []
    page = 1
    while True:
        url = f"{BASE}/wp-json/wp/v2/{endpoint}?per_page=100&page={page}"
        st, hdrs, body = fetch_bytes(url)
        if st != 200:
            if page == 1:
                print(f"  WARN: {endpoint} returned {st}")
            break
        batch = json.loads(body.decode("utf-8", errors="replace"))
        if not batch:
            break
        items.extend(batch)
        total_pages = int(hdrs.get("X-WP-TotalPages") or hdrs.get("x-wp-totalpages") or 1)
        if page >= total_pages:
            break
        page += 1
    return items


def url_to_rel_html_path(url: str) -> Path:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.strip("/")
    if not path:
        return HTML_DIR / "index.html"
    return HTML_DIR / path / "index.html"


def main():
    # 1. WP-JSON root & endpoints
    print("=== 1. Fetching WP-JSON ===")
    st, _, body = fetch_bytes(f"{BASE}/wp-json/")
    if st == 200:
        (WP_JSON_DIR / "site-info.json").write_bytes(body)
        print("  Saved site-info.json")

    endpoints = ["pages", "posts", "categories", "tags", "media", "envira-gallery", "users", "types"]
    data = {}
    for ep in endpoints:
        if ep == "types":
            st, _, b = fetch_bytes(f"{BASE}/wp-json/wp/v2/types")
            if st == 200:
                (WP_JSON_DIR / "types.json").write_bytes(b)
                print("  Saved types.json")
            continue
        items = fetch_paginated_json(ep)
        data[ep] = items
        (WP_JSON_DIR / f"{ep}.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"  Saved {ep}.json ({len(items)} items)")

    # 2. Robots & Sitemaps
    print("\n=== 2. Fetching robots & sitemaps ===")
    sitemap_urls = [
        f"{BASE}/robots.txt",
        f"{BASE}/wp-sitemap.xml",
    ]
    st, _, sm_body = fetch_bytes(f"{BASE}/wp-sitemap.xml")
    if st == 200:
        (RAW_DIR / "wp-sitemap.xml").write_bytes(sm_body)
        sub_sitemaps = re.findall(r"<loc>([^<]+)</loc>", sm_body.decode("utf-8", errors="replace"))
        sitemap_urls.extend(sub_sitemaps)
    for u in dict.fromkeys(sitemap_urls):
        st, _, b = fetch_bytes(u)
        fname = u.rstrip("/").split("/")[-1]
        if st == 200:
            (RAW_DIR / fname).write_bytes(b)
            print(f"  Saved {fname} ({len(b)} bytes)")

    # 3. Theme assets (discover from homepage + style.css)
    print("\n=== 3. Fetching homepage & theme assets ===")
    st, hdrs, home_bytes = fetch_bytes(f"{BASE}/")
    assert st == 200, f"Homepage fetch failed: {st}"
    (HTML_DIR / "index.html").write_bytes(home_bytes)
    home_html = home_bytes.decode("utf-8", errors="replace")
    print(f"  Homepage saved ({len(home_bytes)} bytes, rate-limit remaining: {hdrs.get('X-WS-RateLimit-Remaining')})")

    theme_paths = set(re.findall(r"https?://(?:www\.)?guiame1966\.net(/wp-content/themes/guiame1966/[^\"'\s)?#]+)", home_html))
    # Also fetch style.css and inspect url(...)
    style_url = f"{BASE}/wp-content/themes/guiame1966/style.css"
    st, _, style_bytes = fetch_bytes(style_url)
    if st == 200:
        theme_paths.add("/wp-content/themes/guiame1966/style.css")
        style_txt = style_bytes.decode("utf-8", errors="replace")
        for ref in re.findall(r"url\(['\"]?([^'\")?#]+)", style_txt):
            if ref.startswith("http"):
                continue
            resolved = urllib.parse.urljoin("/wp-content/themes/guiame1966/", ref)
            theme_paths.add(resolved)

    for tp in sorted(theme_paths):
        rel = tp.lstrip("/")
        dest = THEME_DIR / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        st, _, b = fetch_bytes(BASE + tp)
        if st == 200:
            dest.write_bytes(b)
            print(f"  Theme asset OK: {tp} ({len(b)} bytes)")
        else:
            print(f"  Theme asset {st}: {tp}")

    # 4. Collect all public HTML URLs to snapshot
    print("\n=== 4. Fetching all pages, posts, and category archives ===")
    html_urls = set()
    html_urls.add(f"{BASE}/")
    for p in data.get("pages", []):
        if p.get("link"):
            html_urls.add(p["link"])
    for p in data.get("posts", []):
        if p.get("link"):
            html_urls.add(p["link"])
    for c in data.get("categories", []):
        if c.get("link"):
            html_urls.add(c["link"])

    # Also parse nav links from homepage
    for href in re.findall(r'href=["\'](https?://(?:www\.)?guiame1966\.net/[^"\'#?]+)["\']', home_html):
        if "/wp-content/" not in href and "/wp-includes/" not in href and "/wp-json/" not in href and "/feed/" not in href:
            html_urls.add(href.replace("http://", "https://"))

    # Fetch all HTML URLs with 4 polite workers; also discover paginated links (e.g. /page/2/)
    fetched_html = {f"{BASE}/": home_html}
    failed_html = []
    queue = sorted(u for u in html_urls if u != f"{BASE}/")
    visited = {f"{BASE}/"}

    while queue:
        batch = [u for u in queue if u not in visited]
        queue = []
        if not batch:
            break
        for u in batch:
            visited.add(u)

        def _get(u):
            st, h, b = fetch_bytes(u)
            return u, st, h, b

        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_get, u) for u in batch]
            for f in as_completed(futs):
                u, st, h, b = f.result()
                if st == 200:
                    dest = url_to_rel_html_path(u)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(b)
                    txt = b.decode("utf-8", errors="replace")
                    fetched_html[u] = txt
                    # Discover pagination links like /page/2/
                    for pg in re.findall(r'href=["\'](https?://(?:www\.)?guiame1966\.net/[^"\'#?]+/page/\d+/?)["\']', txt):
                        pg_norm = pg.replace("http://", "https://")
                        if pg_norm not in visited:
                            queue.append(pg_norm)
                else:
                    failed_html.append({"url": u, "status": st})
        print(f"  HTML fetched so far: {len(fetched_html)} (failed: {len(failed_html)})")

    # 5. Build complete uploads/media URL manifest
    print("\n=== 5. Building media manifest ===")
    upload_urls = set()
    # From WP-JSON media
    for m in data.get("media", []):
        su = m.get("source_url")
        if su and "/wp-content/uploads/" in su:
            upload_urls.add(su.replace("http://", "https://"))

    # From all fetched HTML + JSON content
    upload_re = re.compile(r"https?://(?:www\.)?guiame1966\.net(/wp-content/uploads/[^\"'\s<>\\?#)]+)", re.I)
    for txt in fetched_html.values():
        for rel in upload_re.findall(txt):
            # Clean trailing punctuation if any
            rel = rel.rstrip(".,;")
            upload_urls.add(BASE + rel)
    for key in ("pages", "posts"):
        for item in data.get(key, []):
            rendered = (item.get("content") or {}).get("rendered", "")
            for rel in upload_re.findall(rendered):
                rel = rel.rstrip(".,;")
                upload_urls.add(BASE + rel)

    # Separate original files vs WordPress resized variants (-WxH.ext)
    # Keep ALL referenced URLs, plus track which are originals vs resized
    size_variant_re = re.compile(r"-\d+x\d+(?=\.[a-zA-Z0-9]+$)")
    originals = set()
    variants = set()
    for u in upload_urls:
        if size_variant_re.search(u):
            variants.add(u)
            # Also ensure original un-suffixed image is considered if it exists
        else:
            originals.add(u)

    manifest = {
        "html_count": len(fetched_html),
        "failed_html": failed_html,
        "total_upload_urls": len(upload_urls),
        "original_upload_urls": sorted(originals),
        "variant_upload_urls": sorted(variants),
        "all_upload_urls": sorted(upload_urls),
    }
    (BACKUP / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Manifest saved: {len(fetched_html)} HTML snapshots, {len(originals)} original uploads, {len(variants)} size-variant uploads")


if __name__ == "__main__":
    main()
