# GUIAME 1966 — Full Backup & Modern Static Rebuild

Backup and clean static rebuild of `https://www.guiame1966.net` (*Asociación de Oficiales de la Guardia Civil del Perú — Promoción Agosto 1966 «Teniente GC Guillermo Alcántara Mena»*), created on 15 December 2026 without requiring access to the original server.

## Folder Structure

- `backup/` — Complete raw snapshot of the original WordPress site:
  - `wp-json/` — Full WordPress REST API exports (`pages.json` [30], `posts.json` [95], `categories.json` [4], `media.json` [585], `envira-gallery.json` [21], `site-info.json`, `users.json`, `types.json`)
  - `html/` — 134 live rendered HTML snapshots (all pages, posts, category archives, and paginated pages)
  - `media/wp-content/uploads/` — 661 downloaded media files (148.9 MB: 585 originals + 76 extra gallery/post images, 7 MP3 marches/hymns, 2 MP4 videos, 2 PDFs, 1 `.docx`)
  - `theme/` — Original `guiame1966` theme assets (`style.css`, `bootstrap.css`, `main.js`, fonts, `load_logo.png`)
  - `raw/` — `robots.txt` and WordPress XML sitemaps
- `site/` — Self-contained, deploy-ready modern static site (131 HTML pages, 519 gallery photos with 507 fast thumbnails, 117 audio players, 1 video player, 169.1 MB total):
  - Zero PHP, zero WordPress, zero database required
  - Ready for free static hosting (Cloudflare Pages, Netlify, GitHub Pages, or any static host)
- `scripts/` — Reproducible Python scripts:
  - `backup_api_and_html.py` — Snapshots WP-JSON, sitemaps, theme files, and rendered HTML
  - `download_media.py` — Downloads all original media and referenced uploads
  - `build_site.py` — Generates `site/` from `backup/`
  - `verify_site.py` — Audits every generated HTML page, link, media path, and SEO/accessibility rule

## Preview Locally

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory site
```

Then open `http://127.0.0.1:8765/` in your browser.

## Rebuild After Any Edits

```bash
python3 scripts/build_site.py
python3 scripts/verify_site.py
```

## Deploying for Free

- **Cloudflare Pages:** Upload/connect the `site/` folder directly (no build command needed; output directory = `site`). Point your domain DNS to Cloudflare Pages once you have domain/DNS control.
- **Netlify:** Drag and drop the `site/` folder into Netlify Drop, or publish directory `site`.
- **GitHub Pages:** Serve the contents of `site/` from a `gh-pages` branch or `/docs`.

## Technical Fixes Applied Automatically

- Added valid `<!DOCTYPE html>` and removed the pre-doctype 3-second blocking splash loader (`load_wrapper`).
- Converted all 21 Envira photo galleries to responsive lazy-loaded thumbnail grids with a vanilla-JS lightbox (keyboard arrows, swipe, full-resolution view/download).
- Fixed all broken `http://` mixed-content media links and defunct `guiame1966.com` audio URLs to local relative paths, replacing hidden autoplay `<audio>` with visible Play/Pause audio bars.
- Replaced the low-contrast blinking obituary sidebar widget with a dignified, high-contrast memorial box linked to `/obituario/`.
- Removed dead WordPress shortcodes (`[text-slider]`, `[one-half-first]`, `[one-half]`), empty `&nbsp;` spacer paragraphs, and the third-party `stat.ovh` hit counter.
- Wrapped tables (e.g. `/integrantes/`) in responsive scroll containers to stop mobile clipping, and made the 3-column 1962 roster list adapt across desktop/tablet/phone.
- Added instant Spanish search and category filtering on `/articulos-de-interes/`, custom GUIAME favicon, proper single `<h1>` per page, `<footer>`, meta descriptions, and Open Graph tags.
- Preserved `/category/escritos-jose-valvivia/` and added `/category/escritos-jose-valdivia/` so both URLs work.

## Original Content Items Flagged for Editorial Review

Per your choice, all original Spanish prose was kept verbatim. When ready, you or the association may want to review and update:
1. **Board roster (`/integrantes/`):** Still lists `Jaime Fernadez Davila Romero` as President (misspelled surname and also listed on `/obituario/`), with 2015–2016 scanned president message images and no term dates.
2. **Homepage (`/`):** Still opens with the 1 August 2017 *51st anniversary* text rather than a current welcome or 60th-anniversary (*Bodas de Diamante*, 1966–2026) overview.
3. **Empty sections:** `/contactenos/`, `/fiestas/`, and `/correos-electronicos-y-telefonos/` have no published content on the original server.
4. **Outdated announcements (`/convocatorias/`):** Still invites members to the August 2016 *Bodas de Oro*.
5. **Minor editorial glitches:** Post titled *"Titulo Terrorismo nunca mas"*, duplicate joke (*"El Premio"* / *"Premio"*) on `/humor-policial/`, `"INIDAD DE SALVATAGE"` typo on `/fernando-dianderas-ottone/`, graduation figure discrepancy (110 on 1 Aug 1966 on Home vs 113 on 30 Jul 1966 on *Quienes somos*), and 1 image (`democracia-monarquia-300x140.jpg`) that was already HTTP 404 on the original server.
