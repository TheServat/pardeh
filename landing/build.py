"""Build the static Oly landing page (fa at /, en at /en/) into landing/dist.

One template, two languages from src/strings.json. Assets get a content hash in their name so they can be cached for a
year; the HTML itself is short-lived. No external requests: fonts, images and scripts are all served from the site.

    python landing/build.py
"""
from __future__ import annotations

import hashlib
import html
import json
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
DIST = ROOT / "dist"
SITE = "https://oly.ir"
GITHUB = "https://github.com/TheServat/pardeh"
FONTS = REPO / "frontend" / "node_modules" / "@fontsource" / "vazirmatn" / "files"
SHOTS = ["library", "watch", "vocabulary", "stats", "settings"]

# Inline SVG icons (24x24 stroke), kept here so the page needs no icon font.
ICONS = {
    "subtitles": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 13h4M13 13h4M7 16h7"/>',
    "sparkle": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
    "translate": '<path d="M4 5h9M8.5 3v2M6 5c.5 3 2.5 5.5 5 7M11 5c-.8 3.6-3.4 6.6-7 8"/><path d="M13 20l4-9 4 9M14.5 17h5"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M9 7h6"/>',
    "doc": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "github": '<path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5a3 3 0 0 0-.9-2.3c3-.3 6-1.5 6-6.5a5 5 0 0 0-1.4-3.6 4.7 4.7 0 0 0-.1-3.6s-1.1-.3-3.6 1.4a12.3 12.3 0 0 0-6.4 0C6.1 1.7 5 2 5 2a4.7 4.7 0 0 0-.1 3.6A5 5 0 0 0 3.5 9.2c0 5 3 6.2 6 6.5a3 3 0 0 0-.9 2.3V21.5"/>',
    "download": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
    "chev": '<path d="M6 9l6 6 6-6"/>',
}


def icon(name: str, size: int = 22) -> str:
    return (f'<svg class="i" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def hashed(src: Path, dest_dir: Path, stem: str) -> str:
    data = src.read_bytes()
    name = f"{stem}.{hashlib.sha256(data).hexdigest()[:10]}{src.suffix}"
    (dest_dir / name).write_bytes(data)
    return f"/assets/{name}"


def e(text: str) -> str:
    return html.escape(text, quote=True)


def page(s: dict, a: dict) -> str:
    fa = s["lang"] == "fa"
    url = SITE + s["path"]
    nav_ids = ["features", "how", "screens", "download", "faq"]
    nav = "".join(f'<a href="#{i}">{e(t)}</a>' for i, t in zip(nav_ids, s["nav"]))
    features = "".join(
        f'<article class="card reveal" data-d="{k * 70}"><span class="ic">{icon(ic)}</span><h3>{e(t)}</h3><p>{e(d)}</p></article>'
        for k, (ic, t, d) in enumerate(s["features"]))
    how = "".join(
        f'<li class="step reveal" data-d="{k * 90}"><span class="num">{k + 1}</span><h3>{e(t)}</h3><p>{e(d)}</p></li>'
        for k, (t, d) in enumerate(s["how"]))
    tabs = "".join(
        f'<button type="button" role="tab" id="tab-{n}" aria-controls="shot-{n}" aria-selected="{"true" if k == 1 else "false"}" '
        f'tabindex="{0 if k == 1 else -1}" data-shot="{n}">{e(label)}</button>' for k, (n, label) in enumerate(zip(SHOTS, s["shots"])))
    panes = "".join(
        f'<figure class="pane" role="tabpanel" id="shot-{n}" aria-labelledby="tab-{n}" {"" if k == 1 else "hidden"}>'
        f'<img src="{a["shot_" + n]}" width="1440" height="900" loading="lazy" decoding="async" alt="{e(label)} · Oly"></figure>'
        for k, (n, label) in enumerate(zip(SHOTS, s["shots"])))
    faq = "".join(f'<details class="qa reveal"><summary>{e(q)}{icon("chev", 18)}</summary><p>{e(ans)}</p></details>' for q, ans in s["faq"])
    dl = [("windows", s["dlWindows"]), ("mac-arm", s["dlMacArm"]), ("mac-intel", s["dlMacIntel"]), ("linux", s["dlLinux"])]
    dl_cards = "".join(
        f'<a class="os reveal" data-os="{k}" href="{GITHUB}/releases"><span class="os-name">{e(label)}</span>'
        f'<span class="os-file" data-file>—</span>{icon("download", 20)}</a>' for k, label in dl)
    ld = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Oly", "url": SITE + "/",
         "applicationCategory": "MultimediaApplication", "operatingSystem": "Windows, macOS, Linux",
         "description": s["description"], "image": SITE + a["cover"], "inLanguage": ["fa", "en"],
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@type": "Person", "name": "Sajjad Servatjoo"}, "downloadUrl": GITHUB + "/releases", "codeRepository": GITHUB},
        {"@context": "https://schema.org", "@type": "WebSite", "name": "Oly", "url": SITE + "/", "inLanguage": s["lang"]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in s["faq"]]},
    ]
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    other_lang = "en" if fa else "fa"
    return f'''<!doctype html>
<html lang="{s["lang"]}" dir="{s["dir"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(s["title"])}</title>
<meta name="description" content="{e(s["description"])}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="fa" href="{SITE}/">
<link rel="alternate" hreflang="en" href="{SITE}/en/">
<link rel="alternate" hreflang="x-default" href="{SITE}/">
<meta name="theme-color" content="#0b0a0f">
<meta name="color-scheme" content="dark">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Oly">
<meta property="og:title" content="{e(s["title"])}">
<meta property="og:description" content="{e(s["description"])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}{a["cover"]}">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:locale" content="{"fa_IR" if fa else "en_US"}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="{a["font_ar_800" if fa else "font_la_800"]}" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{a["shot_watch"]}" as="image" fetchpriority="high">
<link rel="stylesheet" href="{a["css"]}">
<script type="application/ld+json">{ld_json}</script>
<script type="module" src="{a["js"]}"></script>
</head>
<body>
<a class="skip" href="#main">{e(s["skip"])}</a>
<header class="top" id="top">
  <a class="brand" href="{s["path"]}" aria-label="Oly"><img src="/favicon.svg" alt="" width="34" height="34"><span dir="ltr">Oly</span></a>
  <nav class="links" aria-label="Oly">{nav}</nav>
  <div class="tools">
    <a class="ghost-btn" href="{GITHUB}" rel="noopener" aria-label="GitHub">{icon("github", 20)}</a>
    <a class="ghost-btn lang" href="{s["other"]}" hreflang="{other_lang}" lang="{other_lang}">{icon("globe", 18)}<span>{e(s["otherLabel"])}</span></a>
    <a class="btn small" href="#download">{e(s["ctaDownload"])}</a>
  </div>
</header>

<main id="main">
  <section class="hero" aria-labelledby="hero-title">
    <div class="aura" aria-hidden="true"><i class="a1"></i><i class="a2"></i><i class="a3"></i></div>
    <div class="hero-copy">
      <p class="eyebrow reveal">{e(s["eyebrow"])}</p>
      <h1 id="hero-title" class="reveal" data-d="80"><span>{e(s["h1a"])}</span> <span class="grad">{e(s["h1b"])}</span></h1>
      <p class="lead reveal" data-d="160">{e(s["lead"])}</p>
      <div class="cta reveal" data-d="240">
        <a class="btn magnetic" href="#download" data-primary-dl>{icon("download", 20)}<span>{e(s["ctaDownload"])}</span><span class="os-hint" data-os-hint></span></a>
        <a class="btn ghost" href="{GITHUB}" rel="noopener">{icon("github", 20)}<span>{e(s["ctaSource"])}</span></a>
      </div>
    </div>
    <div class="stage reveal" data-d="200" data-tilt>
      <div class="device">
        <div class="bar" aria-hidden="true"><i></i><i></i><i></i><span dir="ltr">oly — watch</span></div>
        <img src="{a["shot_watch"]}" width="1440" height="900" alt="Oly: {e(s["shots"][1])}" fetchpriority="high" decoding="async">
      </div>
      <div class="float f1" aria-hidden="true" dir="rtl">{e(s["subFa"])}</div>
      <div class="float f2" aria-hidden="true" dir="ltr">{e(s["subEn"])}</div>
    </div>
  </section>

  <section id="features" class="sec">
    <header class="sec-head reveal"><h2>{e(s["featuresTitle"])}</h2><p>{e(s["featuresLead"])}</p></header>
    <div class="grid">{features}</div>
  </section>

  <section id="how" class="sec">
    <header class="sec-head reveal"><h2>{e(s["howTitle"])}</h2></header>
    <ol class="steps">{how}</ol>
  </section>

  <section id="screens" class="sec">
    <header class="sec-head reveal"><h2>{e(s["shotsTitle"])}</h2></header>
    <div class="tabs reveal" role="tablist" aria-label="{e(s["shotsTitle"])}">{tabs}</div>
    <div class="gallery reveal">{panes}</div>
  </section>

  <section id="download" class="sec download">
    <header class="sec-head reveal"><h2>{e(s["downloadTitle"])}</h2><p>{e(s["downloadLead"])}</p></header>
    <div class="oses">{dl_cards}</div>
    <p class="dl-note" data-dl-note>{e(s["dlSoon"])}</p>
    <p class="dl-all"><a href="{GITHUB}/releases" rel="noopener">{icon("github", 18)} {e(s["dlAll"])}</a></p>
  </section>

  <section id="faq" class="sec narrow">
    <header class="sec-head reveal"><h2>{e(s["faqTitle"])}</h2></header>
    {faq}
  </section>

  <section class="closing">
    <img class="reveal" src="/favicon.svg" alt="" width="88" height="88" loading="lazy">
    <h2 class="reveal">{e(s["closingTitle"])}</h2>
    <p class="reveal">{e(s["closingLead"])}</p>
    <a class="btn magnetic reveal" href="#download">{icon("download", 20)}<span>{e(s["ctaDownload"])}</span></a>
  </section>
</main>

<footer class="foot">
  <a class="brand" href="{s["path"]}"><img src="/favicon.svg" alt="" width="26" height="26" loading="lazy"><span dir="ltr">Oly</span></a>
  <nav aria-label="Oly">
    <a href="{GITHUB}" rel="noopener">GitHub</a><a href="{GITHUB}/releases" rel="noopener">{e(s["nav"][3])}</a>
    <a href="{s["other"]}" hreflang="{other_lang}" lang="{other_lang}">{e(s["otherLabel"])}</a>
  </nav>
  <p>{e(s["footer"])}</p>
</footer>
<script type="application/json" id="i18n">{json.dumps({"version": s["dlVersion"], "for": s["forOs"], "labels": dict(dl)}, ensure_ascii=False)}</script>
</body>
</html>
'''


def main() -> None:
    strings = json.loads((ROOT / "src" / "strings.json").read_text("utf-8"))
    if DIST.exists():
        shutil.rmtree(DIST)
    assets = DIST / "assets"
    assets.mkdir(parents=True)
    a: dict[str, str] = {}
    for key, fname in {"font_ar_400": "arabic-400", "font_ar_700": "arabic-700", "font_ar_800": "arabic-800",
                       "font_la_400": "latin-400", "font_la_700": "latin-700", "font_la_800": "latin-800"}.items():
        a[key] = hashed(FONTS / f"vazirmatn-{fname}-normal.woff2", assets, f"vazirmatn-{fname}")
    for n in SHOTS:
        a["shot_" + n] = hashed(REPO / "brand" / "screenshots" / f"{n}.webp", assets, n)
    a["cover"] = hashed(REPO / "brand" / "cover.png", assets, "cover")
    css = (ROOT / "src" / "site.css").read_text("utf-8")
    for key in [k for k in a if k.startswith("font_")]:
        css = css.replace("{{" + key + "}}", a[key])
    (ROOT / "src" / ".site.built.css").write_text(css, "utf-8")
    a["css"] = hashed(ROOT / "src" / ".site.built.css", assets, "site")
    (ROOT / "src" / ".site.built.css").unlink()
    a["js"] = hashed(ROOT / "src" / "site.js", assets, "site")
    for f in ["favicon.svg", "favicon-32.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png"]:
        shutil.copy2(REPO / "frontend" / "public" / f, DIST / f)
    (DIST / "index.html").write_text(page(strings["fa"], a), "utf-8")
    (DIST / "en").mkdir()
    (DIST / "en" / "index.html").write_text(page(strings["en"], a), "utf-8")
    fa = strings["fa"]
    (DIST / "404.html").write_text(
        f'<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>404 · Oly</title><meta name="robots" content="noindex"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="{a["css"]}"></head>'
        f'<body class="nf"><main><img src="/favicon.svg" alt="" width="96" height="96"><h1>404</h1><p>{e(fa["notFound"])}</p>'
        f'<a class="btn" href="/">{e(fa["home"])}</a></main></body></html>', "utf-8")
    today = date.today().isoformat()
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n", "utf-8")
    alt = (f'<xhtml:link rel="alternate" hreflang="fa" href="{SITE}/"/><xhtml:link rel="alternate" hreflang="en" href="{SITE}/en/"/>'
           f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/"/>')
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">'
        f"<url><loc>{SITE}/</loc><lastmod>{today}</lastmod>{alt}</url><url><loc>{SITE}/en/</loc><lastmod>{today}</lastmod>{alt}</url></urlset>\n", "utf-8")
    en = strings["en"]
    feats = "\n".join(f"- {t}: {d}" for _, t, d in en["features"])
    faq = "\n".join(f"- {q} {ans}" for q, ans in en["faq"])
    (DIST / "llms.txt").write_text(
        f"# Oly\n\n> {en['description']}\n\nOly is a free desktop app (Windows, macOS, Linux) by Sajjad Servatjoo. "
        f"It runs on the user's own computer and needs no account.\n\n## Features\n{feats}\n\n## FAQ\n{faq}\n\n"
        f"## Links\n- [Website (Persian)]({SITE}/)\n- [Website (English)]({SITE}/en/)\n- [Downloads]({GITHUB}/releases)\n- [Source code]({GITHUB})\n", "utf-8")
    print("built", DIST)


if __name__ == "__main__":
    main()
