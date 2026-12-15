#!/usr/bin/env python3
"""
Phase 1b: Download all original media uploads (photos, MP3s, MP4s, PDFs, DOCX)
and any additional theme/plugin images referenced in the backed-up HTML snapshots.
Polite concurrency + automatic retries + resume-safe (skips already-downloaded files).
"""
import json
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
MEDIA_DIR = BACKUP / "media"
HTML_DIR = BACKUP / "html"
THEME_DIR = BACKUP / "theme"

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
SIZE_RE = re.compile(r"-\d+x\d+(?:_c)?(?=\.[a-zA-Z0-9]+$)")


def fetch_bytes(url: str, retries: int = 4):
    # Properly percent-encode non-ASCII chars in URL paths
    parsed = urllib.parse.urlsplit(url)
    encoded_path = urllib.parse.quote(urllib.parse.unquote(parsed.path), safe="/:@!$&'()*+,;=-._~")
    safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, encoded_path, parsed.query, parsed.fragment))
    for attempt in range(retries):
        try:
            req = urllib.request.Request(safe_url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2.5 * (attempt + 1))
                continue
            return e.code, dict(e.headers), b""
        except Exception:
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            return None, {}, b""
    return None, {}, b""


def main():
    manifest = json.loads((BACKUP / "manifest.json").read_text(encoding="utf-8"))
    originals = set(manifest["original_upload_urls"])
    variants = set(manifest["variant_upload_urls"])

    # Also check if any variant has a base file NOT already in originals
    # (e.g. Envira cropped _c variants or uploads missing from wp/v2/media)
    extra_needed = set()
    for v in variants:
        base_guess = SIZE_RE.sub("", v)
        if base_guess not in originals:
            # Try original first, fall back to variant if 404
            extra_needed.add((base_guess, v))

    # Also scan all 134 HTML files for any extra theme assets (/wp-content/themes/guiame1966/...)
    theme_urls = set()
    theme_re = re.compile(r"https?://(?:www\.)?guiame1966\.net(/wp-content/themes/guiame1966/[^\"'\s<>?#)]+)", re.I)
    for html_file in HTML_DIR.rglob("*.html"):
        txt = html_file.read_text(encoding="utf-8", errors="replace")
        for rel in theme_re.findall(txt):
            theme_urls.add(BASE + rel)

    print(f"Theme assets discovered across HTML: {len(theme_urls)}")
    for tu in sorted(theme_urls):
        rel = urllib.parse.unquote(urllib.parse.urlsplit(tu).path).lstrip("/")
        dest = THEME_DIR / rel
        if dest.exists() and dest.stat().st_size > 0:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        st, _, b = fetch_bytes(tu)
        if st == 200:
            dest.write_bytes(b)
            print(f"  Extra theme asset OK: {rel} ({len(b)} bytes)")
        else:
            print(f"  Extra theme asset {st}: {rel}")

    # Build final download queue of upload URLs
    to_download = sorted(originals)
    print(f"\nOriginal upload files to download: {len(to_download)}")
    print(f"Orphan variant candidates to check: {len(extra_needed)}")

    ok_count = 0
    skipped_count = 0
    failed = []
    total_bytes = 0

    def download_one(url: str):
        rel = urllib.parse.unquote(urllib.parse.urlsplit(url).path).lstrip("/")
        dest = MEDIA_DIR / rel
        if dest.exists() and dest.stat().st_size > 0:
            return url, "skipped", dest.stat().st_size, None
        st, hdrs, b = fetch_bytes(url)
        if st == 200 and b:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b)
            return url, "ok", len(b), hdrs.get("X-WS-RateLimit-Remaining")
        return url, f"err:{st}", 0, hdrs.get("X-WS-RateLimit-Remaining")

    # Download originals with 6 polite workers
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(download_one, u) for u in to_download]
        for idx, f in enumerate(as_completed(futs), 1):
            u, status, nbytes, rl = f.result()
            total_bytes += nbytes
            if status == "ok":
                ok_count += 1
            elif status == "skipped":
                skipped_count += 1
            else:
                failed.append({"url": u, "status": status})
            if idx % 100 == 0 or idx == len(to_download):
                print(f"  Progress: {idx}/{len(to_download)} (ok={ok_count}, skipped={skipped_count}, failed={len(failed)}, MB={total_bytes/1048576:.1f}, rl={rl})")

    # Check orphan variants (try un-suffixed original first; if 404, download variant itself)
    orphan_ok = 0
    for base_guess, variant_url in sorted(extra_needed):
        rel_base = urllib.parse.unquote(urllib.parse.urlsplit(base_guess).path).lstrip("/")
        if (MEDIA_DIR / rel_base).exists():
            continue
        _, st_b, n_b, _ = download_one(base_guess)
        if st_b in ("ok", "skipped"):
            orphan_ok += 1
            total_bytes += n_b
            continue
        _, st_v, n_v, _ = download_one(variant_url)
        if st_v in ("ok", "skipped"):
            orphan_ok += 1
            total_bytes += n_v
        else:
            failed.append({"url": variant_url, "status": st_v, "base_tried": base_guess})

    report = {
        "originals_attempted": len(to_download),
        "ok": ok_count,
        "skipped": skipped_count,
        "orphan_variants_recovered": orphan_ok,
        "failed_count": len(failed),
        "failed": failed,
        "total_mb": round(total_bytes / 1048576, 2),
    }
    (BACKUP / "media-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n=== DONE ===\n{json.dumps({k: v for k, v in report.items() if k != 'failed'}, indent=2)}")
    if failed:
        print("Failed samples:", failed[:10])


if __name__ == "__main__":
    main()
