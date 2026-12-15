"""Build the static Pisheyar landing page (fa at /, en at /en/) into landing/dist.

One template, two languages from src/strings.json. Assets get a content hash in their name so they can be cached for a
year; the HTML itself is short-lived. Fonts, images and scripts are served from the site; the only external request is
Google Analytics, and only after the visitor accepts it in the consent banner.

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
SITE = "https://pisheyar.com"
GITHUB = "https://github.com/TheServat/pardeh"
# Google Analytics 4 measurement id of the pisheyar.com web stream; loaded only after the visitor accepts (src/consent.js).
GA_ID = "G-RXXJDHL8EL"
FONTS = REPO / "frontend" / "node_modules" / "@fontsource" / "vazirmatn" / "files"
BG_WORDS = [("planet", "سیاره"), ("habit", "عادت"), ("story", "داستان"), ("dream", "رؤیا"), ("learn", "یادگیری"), ("word", "واژه"),
            ("light", "نور"), ("journey", "سفر"), ("quiet", "آرام"), ("memory", "حافظه"), ("voice", "صدا"), ("star", "ستاره"),
            ("morning", "صبح"), ("friend", "دوست"), ("question", "پرسش"), ("change", "تغییر"), ("simple", "ساده"), ("city", "شهر"),
            ("ocean", "اقیانوس"), ("brave", "شجاع"), ("music", "موسیقی"), ("window", "پنجره"), ("time", "زمان"), ("language", "زبان")]
SHOTS = ["library", "watch", "vocabulary", "stats", "settings"]

# Inline SVG icons (24x24 stroke), kept here so the page needs no icon font.
ICONS = {
    "subtitles": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 13h4M13 13h4M7 16h7"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M9 7h6"/>',
    "cards": '<rect x="3" y="7" width="14" height="12" rx="2.5"/><path d="M7 7V5.5A2.5 2.5 0 0 1 9.5 3H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/>',
    "doc": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
    "library": '<rect x="3" y="4" width="18" height="12" rx="2.5"/><path d="M8 20h8M10.5 8.5v3l3-1.5z"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "github": '<path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5a3 3 0 0 0-.9-2.3c3-.3 6-1.5 6-6.5a5 5 0 0 0-1.4-3.6 4.7 4.7 0 0 0-.1-3.6s-1.1-.3-3.6 1.4a12.3 12.3 0 0 0-6.4 0C6.1 1.7 5 2 5 2a4.7 4.7 0 0 0-.1 3.6A5 5 0 0 0 3.5 9.2c0 5 3 6.2 6 6.5a3 3 0 0 0-.9 2.3V21.5"/>',
    "download": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
    "windows": '<path d="M3 5.5l7.5-1v7H3zM12 4.3L21 3v8.5h-9zM3 13h7.5v7L3 18.6zM12 13h9v8.2l-9-1.3z"/>',
    "laptop": '<rect x="4.5" y="5" width="15" height="10.5" rx="1.8"/><path d="M2.5 19h19"/>',
    "term": '<rect x="3" y="4.5" width="18" height="15" rx="3"/><path d="M7.5 10l3 2.5-3 2.5M13 15h4"/>',
    "check": '<path d="M5 12.5l4.2 4.2L19 7"/>',
    "chev": '<path d="M6 9l6 6 6-6"/>',
    "play": '<path d="M8 5.5v13l11-6.5z"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "cloud": '<path d="M7 18a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 10.5a3.8 3.8 0 0 1-.5 7.5z"/>',
    "sync": '<path d="M20 11a8 8 0 0 0-14-4.5L4 9M4 13a8 8 0 0 0 14 4.5L20 15M4 4v5h5M20 20v-5h-5"/>',
    "chip": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20a6 6 0 0 1 12 0M16 5.2a3.2 3.2 0 0 1 0 5.6M18 14.5A6 6 0 0 1 21 20"/>',
    "wave": '<path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 11v2"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
}
SCENE_ART = {
    "planet": ('<g class="stars"><circle cx="30" cy="30" r="1.4"/><circle cx="84" cy="62" r="1"/><circle cx="130" cy="24" r="1.6"/><circle cx="170" cy="70" r="1"/>'
               '<circle cx="64" cy="104" r="1.2"/><circle cx="288" cy="28" r="1.5"/><circle cx="262" cy="118" r="1"/><circle cx="196" cy="34" r="1.2"/></g>'
               '<g class="planet"><circle cx="228" cy="78" r="30" fill="#f59a4e"/><path d="M228 48a30 30 0 0 0 0 60 21 30 0 0 1 0-60z" fill="#0e0c24" opacity=".28"/>'
               '<ellipse cx="228" cy="78" rx="54" ry="11" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="2.4" transform="rotate(-18 228 78)"/></g>'
               '<circle cx="52" cy="70" r="9" fill="#b8b2ff" opacity=".55"/>'),
    "sunrise": ('<circle cx="160" cy="118" r="38" fill="#ffd9a8"/><circle cx="160" cy="118" r="26" fill="#f59a4e"/>'
                '<rect x="40" y="52" width="70" height="9" rx="4.5" fill="#fff" opacity=".35"/><rect x="214" y="38" width="58" height="9" rx="4.5" fill="#fff" opacity=".3"/>'
                '<path d="M0 150c40-24 80-26 120-8 40 16 80 12 110-6 30-12 66-10 90 6v58H0z" fill="#2a2660"/>'
                '<path d="M0 172c50-14 100-10 150 2 50 10 110 6 170-8v34H0z" fill="#171437"/>'),
    "city": ('<circle cx="262" cy="42" r="15" fill="#fff" opacity=".88"/><circle cx="268" cy="38" r="13" fill="#2f2a78"/>'
             '<g class="stars"><circle cx="40" cy="30" r="1.3"/><circle cx="110" cy="52" r="1"/><circle cx="170" cy="22" r="1.5"/><circle cx="214" cy="64" r="1"/></g>'
             '<g fill="#14113a"><rect x="14" y="108" width="36" height="92"/><rect x="58" y="84" width="30" height="116"/><rect x="96" y="120" width="40" height="80"/>'
             '<rect x="144" y="70" width="34" height="130"/><rect x="186" y="104" width="44" height="96"/><rect x="238" y="90" width="32" height="110"/><rect x="276" y="116" width="34" height="84"/></g>'
             '<g fill="#f59a4e" opacity=".85"><rect x="22" y="120" width="5" height="6"/><rect x="34" y="136" width="5" height="6"/><rect x="66" y="98" width="5" height="6"/>'
             '<rect x="68" y="124" width="5" height="6"/><rect x="152" y="86" width="5" height="6"/><rect x="164" y="112" width="5" height="6"/><rect x="196" y="120" width="5" height="6"/>'
             '<rect x="248" y="108" width="5" height="6"/><rect x="286" y="132" width="5" height="6"/><rect x="108" y="136" width="5" height="6"/></g>'),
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


def words(text: str, hit: str | None = None) -> str:
    """Split a subtitle into word spans so the script can reveal it word by word; `hit` marks the tappable word."""
    out = []
    for w in text.split(" "):
        mark = " data-hit" if hit and w.strip(".,!?").lower() == hit.lower() else ""
        out.append(f'<span class="w"{mark}>{e(w)}</span>')
    return " ".join(out)


def scene(s: dict, k: int, sc: dict) -> str:
    first = " on hit showcard" if k == 0 else ""
    art = SCENE_ART[sc["art"]]
    return (
        f'<div class="scene{first}" data-art="{sc["art"]}">'
        f'<svg class="art" viewBox="0 0 320 200" preserveAspectRatio="xMidYMid slice" focusable="false">{art}</svg>'
        f'<div class="subs"><div class="dict"><div class="dict-in"><div class="dh"><b dir="ltr">{e(sc["word"])}</b><i dir="ltr">{e(sc["ipa"])} · {e(sc["pos"])}</i></div>'
        f'<p class="dm" dir="rtl" lang="fa">{e(sc["mean"])}</p>'
        f'<span class="save"><span class="s1">{icon("book", 14)}{e(s["dictSave"])}</span><span class="s2">{icon("check", 14)}{e(s["dictSaved"])}</span></span></div></div>'
        f'<span class="cursor" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M5 3l14 8-6 1.8L10 19z" fill="#fff" stroke="#0e0c24" stroke-width="1.6" stroke-linejoin="round"/></svg></span>'
        f'<p class="line en" dir="ltr" lang="en">{words(sc["en"], sc["word"])}</p>'
        f'<p class="line fa" dir="rtl" lang="fa">{words(sc["fa"])}</p></div></div>')


def page(s: dict, a: dict) -> str:
    fa = s["lang"] == "fa"
    url = SITE + s["path"]
    nav = "".join(f'<a href="#{i}">{e(t)}</a>' for i, t in zip(s["navIds"], s["nav"]))
    mk = s["mock"]
    fx = s["fx"]
    pct = ["۷۲٪", "۴۸٪", "۹۰٪"] if fa else ["72%", "48%", "90%"]

    scenes = "".join(scene(s, k, sc) for k, sc in enumerate(s["scenes"]))
    hero_stage = f'''<div class="stage-wrap" data-tilt>
      <div class="px" data-depth="0.05" data-live><div class="chip c1" aria-hidden="true">{icon("chip", 18)}<span>{e(s["chipLocal"])}</span></div></div>
      <div class="px" data-depth="-0.07" data-live><div class="chip c2" aria-hidden="true">{icon("book", 18)}<span>{e(s["chipWords"])}</span></div></div>
      <div class="stage" data-demo role="img" aria-label="{e(s["demoLabel"])}">
        <div class="tb" aria-hidden="true"><i></i><i></i><i></i><span dir="ltr">{e(s["demoBar"])}</span></div>
        <div class="frame" aria-hidden="true">{scenes}
          <div class="ctrl"><span class="pl">{icon("play", 16)}</span><span class="pbar"><i data-progress></i></span><span class="cc">EN</span><span class="cc on">فا</span></div>
        </div>
      </div>
    </div>'''

    # How it works: three small animated mockups that loop while visible.
    p0, p1 = mk["pairs"]
    tap = mk["tapWord"]
    cur = ('<span class="cursor" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24"><path d="M5 3l14 8-6 1.8L10 19z" fill="#fff" '
           'stroke="#0e0c24" stroke-width="1.6" stroke-linejoin="round"/></svg></span>')
    tap_en = p1[0].replace(tap, f'<b class="tapw">{tap}{cur}</b>')
    m1 = (f'<div class="mock m1"><div class="urlbar">{icon("link", 18)}<span class="typed" dir="ltr"><span class="t">{e(mk["url"])}</span><span class="caret"></span></span>'
          f'<span class="addbtn">{e(mk["add"])}</span></div>'
          f'<div class="added"><span class="thumb"></span><span class="meta"><i></i><i></i></span><span class="okc">{icon("check", 16)}<span>{e(mk["added"])}</span></span></div></div>')
    stage_rows = "".join(
        f'<div class="srow r{k}"><span class="sl">{e(t)}</span><span class="pb"><i></i></span><span class="sd">{icon("check", 14)}</span></div>'
        for k, t in enumerate(mk["stages"]))
    pairs = "".join(f'<div class="pair q{k}"><p class="e" dir="ltr" lang="en">{e(en)}</p><p class="f" dir="rtl" lang="fa"><span>{e(fa_t)}</span></p></div>'
                    for k, (en, fa_t) in enumerate(mk["pairs"]))
    m2 = f'<div class="mock m2"><div class="stages">{stage_rows}</div><div class="pairs">{pairs}</div></div>'
    m3 = (f'<div class="mock m3"><div class="mini"><div class="mdict" dir="rtl" lang="fa"><b dir="ltr" lang="en">{e(tap)}</b> {e(mk["tapMean"])}</div>'
          f'<p class="e" dir="ltr" lang="en">{tap_en}</p><p class="f" dir="rtl" lang="fa">{e(p1[1])}</p></div>'
          f'<span class="tapcap">{e(mk["tap"])}</span></div>')
    mocks = [m1, m2, m3]
    how = "".join(
        f'<li class="step"><div class="mock-wrap" aria-hidden="true">{mocks[k]}</div>'
        f'<div class="step-txt"><span class="num">{k + 1 if not fa else "۱۲۳"[k]}</span><h3>{e(t)}</h3><p>{e(d)}</p></div></li>'
        for k, (t, d) in enumerate(s["how"]))

    # Feature mockups (decorative, animated with CSS while visible).
    f0 = (f'<div class="fv fv0" aria-hidden="true"><div class="fsubs"><p dir="ltr" lang="en">{e(s["scenes"][0]["en"])}</p><p dir="rtl" lang="fa">{e(s["scenes"][0]["fa"])}</p></div>'
          f'<div class="ctl"><span>{e(fx["subSize"])}</span><span class="sl"><i></i></span><span>{e(fx["subSync"])}</span><span class="sl s2"><i></i></span></div></div>')
    f1 = (f'<div class="fv fv1" aria-hidden="true"><p dir="ltr" lang="en">Build a daily <b>habit</b>.</p>'
          f'<div class="fcard"><b dir="ltr" lang="en">{e(fx["cardWord"])}</b><span dir="rtl" lang="fa">{e(fx["cardMean"])}</span></div></div>')
    grades = "".join(f'<span class="g{k}">{e(g)}</span>' for k, g in enumerate(fx["grades"]))
    f2 = (f'<div class="fv fv2" aria-hidden="true"><div class="flip"><span class="face fr" dir="ltr" lang="en">{e(fx["cardWord"])}</span>'
          f'<span class="face bk" dir="rtl" lang="fa">{e(fx["cardMean"])}</span></div><div class="grades">{grades}</div></div>')
    chs = "".join(f'<span class="ch ch{k}">{e(t)}</span>' for k, t in enumerate(fx["chapters"]))
    f3 = (f'<div class="fv fv3" aria-hidden="true"><div class="sum"><b>{e(fx["summary"])}</b><i></i><i></i><i class="short"></i></div>'
          f'<div class="chs"><span class="track"><i></i></span><span class="dots"><b></b><b></b><b></b></span><span class="chl">{chs}</span></div></div>')
    tiles = "".join(
        f'<div class="tile t{k}"><span class="th"></span><b>{e(v)}</b><span class="pg"><i></i></span><em>{pct[k]} {e(fx["understood"])}</em></div>'
        for k, v in enumerate(fx["videos"]))
    f4 = f'<div class="fv fv4" aria-hidden="true">{tiles}</div>'
    fvs = [f0, f1, f2, f3, f4]
    features = "".join(
        f'<article class="card c{k}"><div class="card-text"><span class="ic">{icon(ic)}</span><h3>{e(t)}</h3><p>{e(d)}</p></div>{fvs[k]}</article>'
        for k, (ic, t, d) in enumerate(s["features"]))

    tabs = "".join(
        f'<button type="button" role="tab" id="tab-{nm}" aria-controls="shot-{nm}" aria-selected="{"true" if k == 1 else "false"}" '
        f'tabindex="{0 if k == 1 else -1}" data-shot="{nm}">{e(label)}</button>' for k, (nm, label) in enumerate(zip(SHOTS, s["shots"])))
    panes = "".join(
        f'<figure class="pane" role="tabpanel" id="shot-{nm}" aria-labelledby="tab-{nm}" {"" if k == 1 else "hidden"}>'
        f'<img src="{a["shot_" + nm]}" width="1440" height="900" loading="lazy" decoding="async" alt="{e(label)} · Pisheyar"></figure>'
        for k, (nm, label) in enumerate(zip(SHOTS, s["shots"])))

    pv = s["privacy"]
    pa = s["privacyArt"]
    priv_list = "".join(f'<li>{icon("check", 18)}<span>{e(t)}</span></li>' for t, _ in pv)
    priv_art = (f'<div class="pcomp" aria-hidden="true"><div class="pbox you"><span class="pname">{icon("laptop", 20)}{e(pa["you"])}</span>'
                + "".join(f'<span class="pitem i{k}">{icon(ic, 16)}{e(t)}</span>' for k, (ic, t) in enumerate(zip(["library", "subtitles", "book"], pa["items"])))
                + f'</div><div class="wire"><span class="dot"></span><span class="gate">{icon("lock", 18)}</span></div>'
                f'<div class="pbox net"><span class="pname">{icon("cloud", 20)}{e(pa["cloud"])}</span><span class="stay">{e(pa["stay"])}</span></div></div>')

    mcards = "".join(
        f'<article class="mcard"><span class="mic">{icon("chip" if k < len(s["models"]) - 1 else "cloud", 22)}</span><div><h3><span dir="ltr">{e(nm)}</span><small>{e(role)}</small></h3><p>{e(desc)}</p></div>'
        f'<span class="tag {"loc" if k < len(s["models"]) - 1 else "opt"}">{e(tag)}</span></article>'
        for k, (nm, role, desc, tag) in enumerate(s["models"]))
    rt = s["route"]
    nodes = rt["nodes"]
    route = (
        f'<div class="route" data-route="local"><div class="route-head"><h3>{e(rt["title"])}</h3>'
        f'<div class="seg" role="group" aria-label="{e(rt["title"])}"><button type="button" data-mode="local" aria-pressed="true">{e(rt["local"])}</button>'
        f'<button type="button" data-mode="online" aria-pressed="false">{e(rt["online"])}</button></div></div>'
        f'<ol class="flow"><li class="nd"><span class="nic">{icon("play", 18)}</span><b>{e(nodes[0])}</b></li><li class="cn"><i></i></li>'
        f'<li class="nd"><span class="nic">{icon("wave", 18)}</span><b>{e(nodes[1])}</b><span class="nb loc">{e(rt["badgeLocal"])}</span></li><li class="cn"><i></i></li>'
        f'<li class="nd tr"><span class="nic"><span class="v-loc">{icon("chip", 18)}</span><span class="v-on">{icon("cloud", 18)}</span></span><b>{e(nodes[2])}</b>'
        f'<span class="nb loc v-loc">{e(rt["badgeLocal"])}</span><span class="nb on v-on">{e(rt["badgeOnline"])}</span></li><li class="cn c3"><i></i></li>'
        f'<li class="nd"><span class="nic">{icon("subtitles", 18)}</span><b>{e(nodes[3])}</b></li></ol>'
        f'<p class="rnote" aria-live="polite"><span class="v-loc">{e(rt["noteLocal"])}</span><span class="v-on">{e(rt["noteOnline"])}</span></p></div>')

    hb = s["hubMock"]
    hub_rows = "".join(
        f'<div class="hrow"><span class="av a{k}"></span><span class="ht"><b>{e(t)}</b><small>{e(lang)} · {e(lv)}</small></span><span class="hbtn">{e(hb["use"])}</span></div>'
        for k, (t, lang, lv) in enumerate(hb["rows"]))
    hub_pts = "".join(f'<li><b>{e(t)}</b><span>{e(d)}</span></li>' for t, d in s["hub"])
    hub_mock = (f'<div class="hubwin" aria-hidden="true"><div class="tb"><i></i><i></i><i></i><span dir="ltr">pisheyar.com</span><span class="sy">{icon("sync", 16)}</span></div>'
                f'<div class="hv"><span class="hthumb"></span><b dir="ltr">{e(hb["video"])}</b></div><p class="hh">{icon("users", 16)}{e(hb["find"])}</p>'
                f'<div class="hrows"><span class="hsel"></span>{hub_rows}</div></div>')

    phone = (f'<div class="phone" aria-hidden="true"><div class="pscreen"><div class="pvid" data-art="sunrise"><svg class="art" viewBox="0 0 320 200" preserveAspectRatio="xMidYMid slice" focusable="false">{SCENE_ART["sunrise"]}</svg>'
             f'<div class="psubs"><p dir="ltr" lang="en">{e(s["scenes"][1]["en"])}</p><p dir="rtl" lang="fa">{e(s["scenes"][1]["fa"])}</p></div></div>'
             f'<div class="pwords"><span dir="ltr">habits</span><span dir="ltr">quietly</span><span dir="ltr">grow</span></div>'
             f'<div class="pcard"><b dir="ltr" lang="en">{e(fx["cardWord"])}</b><span dir="rtl" lang="fa">{e(fx["cardMean"])}</span></div></div></div>')

    faq = "".join(f'<details class="qa"><summary>{e(q)}{icon("chev", 18)}</summary><p>{e(ans)}</p></details>' for q, ans in s["faq"])
    dl = [("windows", s["dlWindows"]), ("mac-arm", s["dlMacArm"]), ("mac-intel", s["dlMacIntel"]), ("linux", s["dlLinux"])]
    os_icon = {"windows": "windows", "mac-arm": "laptop", "mac-intel": "laptop", "linux": "term"}
    dl_cards = "".join(
        f'<a class="os" data-os="{k}" href="{GITHUB}/releases"><span class="os-ic">{icon(os_icon[k], 26)}</span>'
        f'<span class="os-name">{e(label)}</span><span class="os-file" data-file>&nbsp;</span>'
        f'<span class="os-go">{icon("download", 18)}</span></a>' for k, label in dl)
    ld = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Pisheyar", "url": SITE + "/",
         "applicationCategory": "MultimediaApplication", "operatingSystem": "Windows, macOS, Linux",
         "description": s["description"], "image": SITE + a["cover"], "inLanguage": ["fa", "en"],
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@type": "Person", "name": "Sajjad Servatjoo"}, "downloadUrl": GITHUB + "/releases", "codeRepository": GITHUB},
        {"@context": "https://schema.org", "@type": "WebSite", "name": "Pisheyar", "url": SITE + "/", "inLanguage": s["lang"]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in s["faq"]]},
    ]
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    other_lang = "en" if fa else "fa"
    # No-JS fallback for the background: a few static words (the canvas layer replaces them when scripts run).
    wordfield = "".join(f'<span dir="{"rtl" if k % 2 else "ltr"}" lang="{"fa" if k % 2 else "en"}">{e(BG_WORDS[k][1] if k % 2 else BG_WORDS[k][0])}</span>' for k in range(10))
    bg_json = json.dumps([list(x) for x in BG_WORDS], ensure_ascii=False)
    trust = "".join(f"<li>{icon('check', 16)}{e(t)}</li>" for t in s["trust"])
    return f'''<!doctype html>
<html lang="{s["lang"]}" dir="{s["dir"]}" data-ga="{GA_ID}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(s["title"])}</title>
<meta name="description" content="{e(s["description"])}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="fa" href="{SITE}/">
<link rel="alternate" hreflang="en" href="{SITE}/en/">
<link rel="alternate" hreflang="x-default" href="{SITE}/">
<meta name="theme-color" content="#f6f4fc">
<meta name="color-scheme" content="light">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Pisheyar">
<meta property="og:title" content="{e(s["title"])}">
<meta property="og:description" content="{e(s["description"])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}{a["cover"]}">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:locale" content="{"fa_IR" if fa else "en_US"}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="{a["font_ar_800" if fa else "font_la_800"]}" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{a["css"]}">
<script type="application/ld+json">{ld_json}</script>
<script type="module" src="{a["js"]}"></script>
<script type="module" src="{a["bg"]}"></script>
<script type="module" src="{a["consent"]}"></script>
</head>
<body>
<div class="wordfield" aria-hidden="true">{wordfield}</div>
<a class="skip" href="#main">{e(s["skip"])}</a>
<header class="top" id="top">
  <a class="brand" href="{s["path"]}" aria-label="Pisheyar"><img src="/favicon.svg" alt="" width="34" height="34"><span dir="ltr">Pisheyar</span></a>
  <nav class="links" id="nav" aria-label="Pisheyar">{nav}<a class="btn nav-cta" href="#download">{e(s["ctaDownload"])}</a></nav>
  <div class="tools">
    <a class="ghost-btn gh" href="{GITHUB}" rel="noopener" aria-label="GitHub">{icon("github", 20)}</a>
    <a class="ghost-btn lang" href="{s["other"]}" hreflang="{other_lang}" lang="{other_lang}" aria-label="{e(s["otherLabel"])}">{icon("globe", 18)}<span>{e(s["otherLabel"])}</span></a>
    <a class="btn small top-cta" href="#download">{e(s["ctaDownload"])}</a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="nav" aria-label="{e(s["menu"])}"><span class="bars" aria-hidden="true"></span></button>
  </div>
</header>

<main id="main">
  <section class="hero" aria-labelledby="hero-title">
    <div class="hero-bg" aria-hidden="true" data-live>
      <span class="orb o1"></span><span class="orb o2"></span>
      <svg class="waves" viewBox="0 0 1200 120" preserveAspectRatio="none" focusable="false"><path d="M0 60c100-40 200-40 300 0s200 40 300 0 200-40 300 0 200 40 300 0v60H0z"/></svg>
    </div>
    <div class="hero-copy">
      <h1 id="hero-title"><span class="l1">{e(s["h1a"])}</span> <span class="l2">{e(s["h1b"])}</span></h1>
      <p class="h1-sub" lang="{s["h1subLang"]}" dir="{"ltr" if s["h1subLang"] == "en" else "rtl"}">{e(s["h1sub"])}</p>
      <p class="lead">{e(s["lead"])}</p>
      <div class="cta">
        <a class="btn" href="#download" data-primary-dl>{icon("download", 20)}<span>{e(s["ctaDownload"])}</span><span class="os-hint" data-os-hint></span></a>
        <a class="btn ghost" href="#how">{e(s["ctaHow"])}</a>
      </div>
      <ul class="trust">{trust}</ul>
    </div>
    {hero_stage}
  </section>

  <section id="how" class="sec how">
    <header class="sec-head"><h2>{e(s["howTitle"])}</h2><p>{e(s["howLead"])}</p></header>
    <ol class="steps" data-live>{how}</ol>
  </section>

  <section id="features" class="sec">
    <header class="sec-head"><h2>{e(s["featuresTitle"])}</h2><p>{e(s["featuresLead"])}</p></header>
    <div class="bento" data-live>{features}</div>
  </section>

  <section id="screens" class="sec shots">
    <header class="sec-head"><h2>{e(s["shotsTitle"])}</h2></header>
    <div class="tabs" role="tablist" aria-label="{e(s["shotsTitle"])}">{tabs}</div>
    <div class="gallery">{panes}</div>
  </section>

  <section id="privacy" class="night priv">
    <div class="night-in two" data-live>
      <div class="copy"><h2>{e(s["privacyTitle"])}</h2><p class="lead">{e(s["privacyLead"])}</p><ul class="ticks">{priv_list}</ul></div>
      {priv_art}
    </div>
  </section>

  <section id="models" class="sec">
    <header class="sec-head"><h2>{e(s["modelsTitle"])}</h2><p>{e(s["modelsLead"])}</p></header>
    <div class="models" data-live><div class="mlist">{mcards}</div>{route}</div>
  </section>

  <section id="hub" class="sec hub">
    <div class="two" data-live>
      <div class="copy"><h2>{e(s["hubTitle"])}</h2><p class="lead">{e(s["hubLead"])}</p><ul class="hpts">{hub_pts}</ul></div>
      {hub_mock}
    </div>
  </section>

  <section id="mobile" class="night mob">
    <div class="night-in two" data-live>
      <div class="copy"><span class="badge">{e(s["mobileBadge"])}</span><h2>{e(s["mobileTitle"])}</h2><p class="lead">{e(s["mobileLead"])}</p><p class="mnote">{e(s["mobileNote"])}</p></div>
      <div class="px phone-wrap" data-depth="-0.05">{phone}</div>
    </div>
  </section>

  <section id="download" class="sec download">
    <header class="sec-head"><h2>{e(s["downloadTitle"])}</h2><p>{e(s["downloadLead"])}</p></header>
    <div class="oses">{dl_cards}</div>
    <p class="dl-note" data-dl-note>{e(s["dlSoon"])}</p>
    <p class="dl-all"><a href="{GITHUB}/releases" rel="noopener">{icon("github", 18)} {e(s["dlAll"])}</a></p>
  </section>

  <section id="faq" class="sec narrow">
    <header class="sec-head"><h2>{e(s["faqTitle"])}</h2></header>
    {faq}
  </section>
</main>

<footer class="foot">
  <a class="brand" href="{s["path"]}"><img src="/favicon.svg" alt="" width="26" height="26" loading="lazy"><span dir="ltr">Pisheyar</span></a>
  <nav aria-label="Pisheyar">
    <a href="{GITHUB}" rel="noopener">GitHub</a><a href="{GITHUB}/releases" rel="noopener">{e(s["nav"][4])}</a>
    <a href="{s["other"]}" hreflang="{other_lang}" lang="{other_lang}">{e(s["otherLabel"])}</a>
  </nav>
  <p>{e(s["footer"])} <button type="button" class="linkish" data-consent-open>{e(s["consentSettings"])}</button></p>
</footer>
<section id="consent" class="consent" role="dialog" aria-live="polite" aria-labelledby="consent-t" hidden>
  <p id="consent-t">{e(s["consentText"])}</p>
  <div class="consent-act"><button type="button" class="btn small" data-consent="accept">{e(s["consentAccept"])}</button><button type="button" class="btn small ghost" data-consent="reject">{e(s["consentReject"])}</button></div>
</section>
<script type="application/json" id="bgwords">{bg_json}</script>
<script type="application/json" id="i18n">{json.dumps({"version": s["dlVersion"], "for": s["forOs"], "labels": dict(dl)}, ensure_ascii=False)}</script>
</body>
</html>
'''


def main() -> None:
    strings = json.loads((ROOT / "src" / "strings.json").read_text("utf-8"))
    # Empty dist instead of deleting it: a dev server whose working directory is dist keeps the folder locked on Windows.
    DIST.mkdir(exist_ok=True)
    for child in DIST.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    assets = DIST / "assets"
    assets.mkdir()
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
    a["bg"] = hashed(ROOT / "src" / "bg.js", assets, "bg")
    a["consent"] = hashed(ROOT / "src" / "consent.js", assets, "consent")
    for f in ["favicon.svg", "favicon-32.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png"]:
        shutil.copy2(REPO / "frontend" / "public" / f, DIST / f)
    (DIST / "index.html").write_text(page(strings["fa"], a), "utf-8")
    (DIST / "en").mkdir()
    (DIST / "en" / "index.html").write_text(page(strings["en"], a), "utf-8")
    fa = strings["fa"]
    (DIST / "404.html").write_text(
        f'<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>404 · Pisheyar</title><meta name="robots" content="noindex"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="{a["css"]}"></head>'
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
        f"# Pisheyar\n\n> {en['description']}\n\nPisheyar is a free desktop app (Windows, macOS, Linux) by Sajjad Servatjoo. "
        f"It runs on the user's own computer and needs no account.\n\n## Features\n{feats}\n\n## FAQ\n{faq}\n\n"
        f"## Links\n- [Website (Persian)]({SITE}/)\n- [Website (English)]({SITE}/en/)\n- [Downloads]({GITHUB}/releases)\n- [Source code]({GITHUB})\n", "utf-8")
    print("built", DIST)


if __name__ == "__main__":
    main()
