#!/usr/bin/env python3
"""Build the DrivePinner docs website from Markdown (stdlib only, no dependencies).

    python3 site/docs/_build.py            # from the repository root (or anywhere)

English source: docs/*.md (docs/README.md is the overview).
Turkish source: site/docs/_tr/*.md (index.md is the overview). Every Turkish heading carries an
explicit id ({#same-id-as-english}) so anchors such as offline.html#badges-in-finder work in both
languages; the build warns when the two languages' heading ids differ.

Output (committed, so GitHub Pages needs no build step):
    site/docs/en/*.html, site/docs/tr/*.html   the pages
    site/docs/index.html, site/docs/<page>.html redirects to the visitor's language
    site/docs/search.json                       client-side search index
    site/sitemap.xml                            landing page + every docs page + privacy/terms

Supported Markdown: ATX headings (with optional {#id}), paragraphs, **bold**, *italic*, `code`,
links, images, fenced code blocks, ordered/unordered (nested) lists, pipe tables, blockquotes,
GitHub callouts (> [!TIP] / [!NOTE] / [!WARNING] / [!IMPORTANT] / [!CAUTION]) and <p><img …></p>
image rows. Screenshots docs/img/x.png are served as site/img/x.webp (+ x-sm.webp).
"""
import datetime
import html
import json
import re
import struct
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent          # site/docs
SITE = HERE.parent                              # site
REPO = SITE.parent                              # repository root
EN_SRC = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / "docs"
TR_SRC = HERE / "_tr"
IMG = SITE / "img"
BASE = "https://drivepinner.fxerkan.com/"
GH = "https://github.com/fxerkan/drivepinner"
DOCKER_HUB = "https://hub.docker.com/r/fxerkan/drivepinner"
LANGS = ("en", "tr")

# (slug, english source file, icon, {lang: sidebar title}, group)
PAGES = [
    ("index", "README.md", "i-book", {"en": "Overview", "tr": "Genel bakış"}, 0),
    ("getting-started", "getting-started.md", "i-globe", {"en": "Getting started", "tr": "Başlangıç"}, 0),
    ("add-drive", "add-drive.md", "i-plug", {"en": "Add a drive", "tr": "Sürücü ekleme"}, 0),
    ("offline", "offline.md", "i-pin", {"en": "Offline files", "tr": "Offline dosyalar"}, 1),
    ("encrypted-folders", "encrypted-folders.md", "i-lock", {"en": "Encrypted folders", "tr": "Şifreli klasörler"}, 1),
    ("analyze", "analyze.md", "i-chart", {"en": "Analyze", "tr": "Analiz"}, 1),
    ("organize", "organize.md", "i-chart", {"en": "Organize My Files", "tr": "Dosyalarımı Düzenle"}, 1),
    ("copy-move-compare", "copy-move-compare.md", "i-sync", {"en": "Copy, move and compare", "tr": "Kopyalama, taşıma ve karşılaştırma"}, 1),
    ("mobile-lan", "mobile-lan.md", "i-phone", {"en": "Phone and LAN access", "tr": "Telefon ve yerel ağ erişimi"}, 1),
    ("docker", "docker.md", "i-server", {"en": "Docker / Linux / CasaOS", "tr": "Docker / Linux / CasaOS"}, 2),
    ("troubleshooting", "troubleshooting.md", "i-shield", {"en": "Troubleshooting", "tr": "Sorun giderme"}, 2),
]
SLUGS = {p[0] for p in PAGES}
LEGAL = ("privacy", "terms")                    # hand-written pages in site/ (privacy policy, terms of service)
SRC_TO_SLUG = {p[1]: p[0] for p in PAGES}

UI = {
    "en": {
        "groups": ["Get started", "Features", "Run & fix"],
        "docs": "Docs", "home": "Home", "docsTitle": "DrivePinner Docs",
        "skip": "Skip to content", "menu": "Documentation menu", "close": "Close",
        "search": "Search docs", "searchPh": "Search the documentation…", "searchShort": "Search",
        "onPage": "On this page", "prev": "Previous", "next": "Next",
        "edit": "Edit this page on GitHub", "langLabel": "Language", "navLabel": "Documentation",
        "themeDark": "Switch to dark theme", "themeLight": "Switch to light theme",
        "copy": "Copy", "copied": "Copied", "anchor": "Link to this section",
        "callout": {"tip": "Tip", "note": "Note", "warning": "Warning", "important": "Important", "caution": "Caution"},
        "slogan": "Pin every drive, even offline.", "mit": "MIT license", "issues": "Report an issue", "privacy": "Privacy", "terms": "Terms",
        "breadcrumb": "Breadcrumb", "zoom": "Open the full-size screenshot",
        "otherLang": "Türkçe", "locale": "en_US",
        "redirect": "Choose your language:",
    },
    "tr": {
        "groups": ["Başlarken", "Özellikler", "Kurulum ve sorunlar"],
        "docs": "Belgeler", "home": "Ana sayfa", "docsTitle": "DrivePinner Belgeleri",
        "skip": "İçeriğe geç", "menu": "Belge menüsü", "close": "Kapat",
        "search": "Belgelerde ara", "searchPh": "Belgelerde arayın…", "searchShort": "Ara",
        "onPage": "Bu sayfada", "prev": "Önceki", "next": "Sonraki",
        "edit": "Bu sayfayı GitHub’da düzenle", "langLabel": "Dil", "navLabel": "Belgeler",
        "themeDark": "Koyu temaya geç", "themeLight": "Açık temaya geç",
        "copy": "Kopyala", "copied": "Kopyalandı", "anchor": "Bu bölümün bağlantısı",
        "callout": {"tip": "İpucu", "note": "Not", "warning": "Uyarı", "important": "Önemli", "caution": "Dikkat"},
        "slogan": "Her sürücü elinizde, internetsiz bile.", "mit": "MIT lisansı", "issues": "Sorun bildir", "privacy": "Gizlilik", "terms": "Koşullar",
        "breadcrumb": "Konum", "zoom": "Ekran görüntüsünü tam boyutta aç",
        "otherLang": "English", "locale": "tr_TR",
        "redirect": "Dilinizi seçin:",
    },
}

# English paragraphs shown as callouts (the English Markdown is shared with GitHub, so the build adds
# them; the Turkish source uses > [!TIP] directly). Key: page -> [(paragraph prefix, kind)].
CALLOUTS_EN = {
    "getting-started": [("**Settings › About** lists", "tip")],
    "add-drive": [("**Sign in with …** is a normal link", "tip")],
    "offline": [("Every night (Settings", "tip")],
    "encrypted-folders": [("Without the password the files", "warning")],
    "analyze": [("Select junk and press **Delete**", "note")],
    "copy-move-compare": [("A move first shows how many files", "note")],
    "mobile-lan": [("Some things are only possible on the Mac itself", "note")],
    "docker": [("The whole address, the address without", "tip"),
               ("`docker stop` / `docker compose down`", "warning")],
    "troubleshooting": [("**Settings › About** shows the versions", "tip")],
}

# ------------------------------------------------------------------------------------- images
_dims_cache = {}


def webp_size(path):
    """(width, height) of a WebP file, read from its header."""
    if path in _dims_cache:
        return _dims_cache[path]
    data = path.read_bytes()[:40]
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"not a WebP file: {path}")
    kind = data[12:16]
    if kind == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
    elif kind == b"VP8L":
        b = struct.unpack("<I", data[21:25])[0]
        w, h = (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    elif kind == b"VP8 ":
        w, h = struct.unpack("<HH", data[26:30])
        w, h = w & 0x3FFF, h & 0x3FFF
    else:
        raise ValueError(f"unknown WebP chunk {kind!r}: {path}")
    _dims_cache[path] = (w, h)
    return w, h


def image_html(src, alt, ctx, eager=False):
    """A screenshot as a zoomable figure with a caption."""
    name = Path(src).stem
    full = IMG / f"{name}.webp"
    small = IMG / f"{name}-sm.webp"
    if not full.exists():
        ctx["warnings"].append(f"missing image site/img/{name}.webp (from {src})")
        return f'<p><img src="{html.escape(src)}" alt="{html.escape(alt)}"></p>'
    w, h = webp_size(full)
    url = f"../../img/{name}.webp"
    srcset = f' srcset="../../img/{name}-sm.webp {webp_size(small)[0]}w, {url} {w}w"' if small.exists() else ""
    portrait = h > w
    sizes = "(max-width: 640px) 70vw, 320px" if portrait else "(max-width: 900px) 100vw, 780px"
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    alt_e = html.escape(alt, quote=True)
    cls = "shot portrait" if portrait else "shot"
    ctx["images"].append(name)
    return (f'<figure class="{cls}"><a class="zoom" href="{url}" aria-label="{html.escape(ctx["ui"]["zoom"])}: {alt_e}">'
            f'<img src="{url}"{srcset} sizes="{sizes}" width="{w}" height="{h}" alt="{alt_e}" {load} decoding="async"></a>'
            f'<figcaption>{html.escape(alt)}</figcaption></figure>')


# ------------------------------------------------------------------------------------- inline
def slugify(text):
    """GitHub-style heading anchor."""
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def plain(md_text):
    """Inline Markdown -> plain text."""
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md_text)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", t).strip()


def rewrite_link(href, ctx):
    lang = ctx["lang"]
    if re.match(r"^(https?:|mailto:)", href) or href.startswith("#"):
        return href
    m = re.match(r"^(?:\./)?([\w.-]+\.md)(#.*)?$", href)
    if m:
        name, frag = m.group(1), m.group(2) or ""
        if name == "problem.md":
            return f"../../index.html?lang={lang}#problem"
        slug = "index" if name in ("README.md", "index.md") else name[:-3]
        if slug not in SLUGS:
            ctx["warnings"].append(f"link to unknown doc {href}")
            return f"{GH}/blob/main/docs/{name}{frag}"
        ctx["links"].append((slug, frag[1:]))
        return f"{slug}.html{frag}"
    if href.startswith("../"):
        return f"{GH}/blob/main/{href[3:]}"
    ctx["warnings"].append(f"unhandled relative link {href}")
    return href


def inline(text, ctx):
    codes = []

    def keep_code(m):
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    t = re.sub(r"`([^`]+)`", keep_code, text)
    t = html.escape(t, quote=False)

    def img(m):
        return image_html(m.group(2), html.unescape(m.group(1)), ctx)

    t = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", img, t)

    def link(m):
        href = rewrite_link(html.unescape(m.group(2)), ctx)
        ext = href.startswith("http")
        attrs = ' rel="noopener"' if ext else ""
        return f'<a href="{html.escape(href, quote=True)}"{attrs}>{m.group(1)}</a>'

    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], t)
    return t


# ------------------------------------------------------------------------------------- blocks
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
FENCE_RE = re.compile(r"^(\s*)(```+|~~~+)\s*([\w+-]*)\s*$")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*(?:\{#([\w-]+)\})?\s*#*\s*$")


def is_block_start(line):
    s = line.lstrip()
    return bool(HEAD_RE.match(line) or FENCE_RE.match(line) or s.startswith("|") or s.startswith(">")
                or LIST_RE.match(line) or s.startswith("<p") or re.match(r"^!\[[^\]]*\]\([^)]+\)\s*$", s))


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def parse_list(lines, i, ctx):
    """Parse a list starting at lines[i]; returns (html, next index)."""
    m = LIST_RE.match(lines[i])
    base = len(m.group(1))
    ordered = m.group(2)[0].isdigit()
    start = int(m.group(2)[:-1]) if ordered else 1
    items = []
    while i < len(lines):
        m = LIST_RE.match(lines[i])
        if not m or len(m.group(1)) != base or m.group(2)[0].isdigit() != ordered:
            break
        content_indent = len(lines[i]) - len(m.group(3))
        body = [m.group(3)]
        i += 1
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                # blank: continue only if the next non-blank line belongs to this item
                j = i
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and indent_of(lines[j]) >= content_indent:
                    body.extend([""] * (j - i))
                    i = j
                    continue
                break
            lm = LIST_RE.match(line)
            if lm and len(lm.group(1)) <= base:
                break
            if indent_of(line) >= min(content_indent, base + 2):
                body.append(line[min(indent_of(line), content_indent):])
            elif is_block_start(line):
                break
            else:  # lazy continuation
                body.append(line.strip())
            i += 1
        inner = render_blocks(body, ctx)
        # tight item: a single paragraph -> no <p>
        tight = re.fullmatch(r"<p>(.*?)</p>(.*)", inner, re.S)
        if tight and "<p>" not in tight.group(2):
            inner = tight.group(1) + tight.group(2)
        items.append(f"<li>{inner}</li>")
    tag = "ol" if ordered else "ul"
    st = f' start="{start}"' if ordered and start != 1 else ""
    return f"<{tag}{st}>{''.join(items)}</{tag}>", i


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    cells, cur, in_code = [], "", False
    for ch in s:
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
    cells.append(cur.strip())
    return cells


def render_table(rows, ctx):
    head = split_row(rows[0])
    aligns = []
    for c in split_row(rows[1]):
        c = c.strip()
        aligns.append("center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":") else "")
    body = [split_row(r) for r in rows[2:]]
    # Overview page: a "guide | description" table of doc links becomes a card grid.
    if ctx["slug"] == "index" and body and all(re.match(r"^\[[^\]]+\]\([\w.-]+\.md\)$", r[0]) for r in body):
        icons = {p[1]: p[2] for p in PAGES}
        cards = []
        for r in body:
            m = re.match(r"^\[([^\]]+)\]\(([\w.-]+\.md)\)$", r[0])
            href = rewrite_link(m.group(2), ctx)
            icon = icons.get(m.group(2), "i-book")
            cards.append(f'<li><a href="{href}"><svg class="ic" aria-hidden="true"><use href="#{icon}"/></svg>'
                         f'<b>{inline(m.group(1), ctx)}</b><span>{inline(r[1], ctx)}</span></a></li>')
        return f'<ul class="guides doc-cards">{"".join(cards)}</ul>'
    out = ['<div class="table-wrap"><table>']
    out.append("<thead><tr>" + "".join(
        f'<th scope="col"{f" style=text-align:{aligns[k]}" if k < len(aligns) and aligns[k] else ""}>{inline(c, ctx)}</th>'
        for k, c in enumerate(head)) + "</tr></thead><tbody>")
    for r in body:
        cells = []
        for k, c in enumerate(r):
            label = html.escape(plain(head[k]) if k < len(head) else "", quote=True)
            cells.append(f'<td data-label="{label}">{inline(c, ctx)}</td>')
        out.append("<tr>" + "".join(cells) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def render_code(code, lang, ctx):
    label = html.escape(ctx["ui"]["copy"])
    lang_attr = f' data-lang="{lang}"' if lang else ""
    return (f'<div class="code"{lang_attr}><pre><code>{html.escape(code)}</code></pre>'
            f'<button type="button" class="copy"><svg class="ic" aria-hidden="true"><use href="#i-copy"/></svg>'
            f'<span>{label}</span></button></div>')


def render_callout(kind, inner_html, ctx):
    title = ctx["ui"]["callout"].get(kind, kind.title())
    icon = {"warning": "i-alert", "caution": "i-alert", "important": "i-alert"}.get(kind, "i-bulb")
    return (f'<aside class="callout {kind}" role="note" aria-label="{html.escape(title)}">'
            f'<p class="callout-title"><svg class="ic" aria-hidden="true"><use href="#{icon}"/></svg>{html.escape(title)}</p>'
            f'{inner_html}</aside>')


def render_raw_p(line, ctx):
    """<p …> HTML lines from GitHub-flavoured docs."""
    if "assets/" in line:
        return ""                                   # GitHub-only logo/wordmark
    imgs = re.findall(r"<img\s[^>]*>", line)
    if imgs:
        figs = []
        for tag in imgs:
            src = re.search(r'src="([^"]+)"', tag).group(1)
            alt = (re.search(r'alt="([^"]*)"', tag) or [None, ""])[1]
            figs.append(image_html(src, html.unescape(alt), ctx))
        return f'<div class="shots">{"".join(figs)}</div>' if len(figs) > 1 else figs[0]
    text = re.sub(r"<[^>]+>", "", line).strip()
    return f'<p class="lead">{html.escape(text)}</p>' if text else ""


def render_blocks(lines, ctx):
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        fm = FENCE_RE.match(line)
        if fm:
            fence, lang, ind = fm.group(2), fm.group(3), len(fm.group(1))
            code, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith(fence[:3]):
                code.append(lines[i][ind:] if lines[i][:ind].strip() == "" else lines[i])
                i += 1
            out.append(render_code("\n".join(code), lang, ctx))
            i += 1
            continue
        hm = HEAD_RE.match(line)
        if hm:
            level, text, hid = len(hm.group(1)), hm.group(2), hm.group(3)
            if level == 1:
                ctx["title"] = plain(text)
                out.append(f"<h1>{inline(text, ctx)}</h1>")
            else:
                hid = hid or slugify(plain(text))
                base, n = hid, 1
                while hid in ctx["ids"]:
                    hid = f"{base}-{n}"
                    n += 1
                ctx["ids"].append(hid)
                if level <= 3:
                    ctx["toc"].append((level, hid, plain(text)))
                out.append(f'<h{level} id="{hid}">{inline(text, ctx)}'
                           f'<a class="anchor" href="#{hid}" aria-label="{html.escape(ctx["ui"]["anchor"])}: {html.escape(plain(text), quote=True)}">#</a></h{level}>')
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(render_table(rows, ctx))
            continue
        if s.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            cm = re.match(r"^\[!(\w+)\]\s*$", quote[0].strip()) if quote else None
            if cm:
                out.append(render_callout(cm.group(1).lower(), render_blocks(quote[1:], ctx), ctx))
            else:
                out.append(f"<blockquote>{render_blocks(quote, ctx)}</blockquote>")
            continue
        if LIST_RE.match(line):
            frag, i = parse_list(lines, i, ctx)
            out.append(frag)
            continue
        if s.startswith("<p"):
            out.append(render_raw_p(s, ctx))
            i += 1
            continue
        im = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)\s*$", s)
        if im:
            out.append(image_html(im.group(2), im.group(1), ctx, eager=not ctx["images"]))
            i += 1
            continue
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not is_block_start(lines[i]):
            para.append(lines[i].strip())
            i += 1
        text = " ".join(para)
        if not ctx["desc"] and ctx["title"]:
            ctx["desc"] = plain(text)
        kind = next((k for pre, k in ctx["callouts"] if text.startswith(pre)), None)
        p = f"<p>{inline(text, ctx)}</p>"
        out.append(render_callout(kind, p, ctx) if kind else p)
    return "".join(out)


def convert(md, slug, lang):
    ctx = {"lang": lang, "slug": slug, "ui": UI[lang], "title": "", "desc": "", "ids": [], "toc": [],
           "images": [], "links": [], "warnings": [],
           "callouts": CALLOUTS_EN.get(slug, []) if lang == "en" else []}
    return render_blocks(md.splitlines(), ctx), ctx


def section_text_from_html(body_html):
    """Plain text per section (h2/h3 boundaries) from the rendered HTML, for search."""
    parts = re.split(r'(<h[23] id="[^"]+">.*?</h[23]>)', body_html)
    out = [{"a": "", "h": "", "x": ""}]
    for part in parts:
        hm = re.match(r'<h[23] id="([^"]+)">(.*?)<a class="anchor"', part)
        if hm:
            out.append({"a": hm.group(1), "h": html.unescape(re.sub(r"<[^>]+>", "", hm.group(2))).strip(), "x": ""})
            continue
        t = re.sub(r"<figcaption>.*?</figcaption>", " ", part)
        t = re.sub(r"<button.*?</button>", " ", t, flags=re.S)
        t = re.sub(r'<p class="callout-title">.*?</p>', " ", t)
        t = re.sub(r"<h1>.*?</h1>", " ", t)
        t = html.unescape(re.sub(r"<[^>]+>", " ", t))
        out[-1]["x"] += " " + t
    for s in out:
        s["x"] = re.sub(r"\s+", " ", s["x"]).strip()
    return [s for s in out if s["x"] or s["h"]]


# ------------------------------------------------------------------------------------- page shell
SPRITE = """<svg width="0" height="0" class="sprite" aria-hidden="true" focusable="false"><defs><linearGradient id="g-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#5b3df5"/></linearGradient><linearGradient id="g-pin" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff7a59"/><stop offset="1" stop-color="#f43f5e"/></linearGradient></defs>
<symbol id="logo" viewBox="0 0 512 512"><rect x="24" y="24" width="464" height="464" rx="112" fill="url(#g-bg)"/><path fill="#fff" d="M150 352h214a74 74 0 0 0 10-147 106 106 0 0 0-203-24 84 84 0 0 0-21 171z"/><path fill="url(#g-pin)" d="M300 150a62 62 0 0 0-62 62c0 46 62 112 62 112s62-66 62-112a62 62 0 0 0-62-62z"/><circle cx="300" cy="211" r="22" fill="#fff"/></symbol>
<symbol id="i-github" viewBox="0 0 16 16"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></symbol>
<symbol id="i-docker" viewBox="0 0 24 24"><path fill="currentColor" d="M13.98 11.08h2.12a.19.19 0 0 0 .19-.19V9.01a.19.19 0 0 0-.19-.19h-2.12a.19.19 0 0 0-.19.19v1.88c0 .1.09.19.19.19m-2.95-5.43h2.12a.19.19 0 0 0 .19-.19V3.58a.19.19 0 0 0-.19-.19h-2.12a.19.19 0 0 0-.19.19v1.88c0 .1.08.19.19.19m0 2.71h2.12a.19.19 0 0 0 .19-.18V6.29a.19.19 0 0 0-.19-.18h-2.12a.19.19 0 0 0-.19.18v1.89c0 .1.08.18.19.18m-2.93 0h2.12a.19.19 0 0 0 .19-.18V6.29a.18.18 0 0 0-.19-.18H8.1a.18.18 0 0 0-.18.18v1.89c0 .1.08.18.18.18m-2.96 0h2.11a.19.19 0 0 0 .19-.18V6.29a.18.18 0 0 0-.19-.18H5.14a.19.19 0 0 0-.19.18v1.89c0 .1.09.18.19.18m5.89 2.72h2.12a.19.19 0 0 0 .19-.19V9.01a.19.19 0 0 0-.19-.19h-2.12a.19.19 0 0 0-.19.19v1.88c0 .1.08.19.19.19m-2.93 0h2.12a.19.19 0 0 0 .19-.19V9.01a.19.19 0 0 0-.19-.19H8.1a.18.18 0 0 0-.18.19v1.88c0 .1.08.19.18.19m-2.96 0h2.11a.19.19 0 0 0 .19-.19V9.01a.19.19 0 0 0-.19-.19H5.14a.19.19 0 0 0-.19.19v1.88c0 .1.09.19.19.19m-2.92 0h2.12a.19.19 0 0 0 .18-.19V9.01a.19.19 0 0 0-.18-.19H2.22a.19.19 0 0 0-.19.19v1.88c0 .1.08.19.19.19m21.54-1.19c-.06-.05-.67-.51-1.95-.51-.34 0-.68.03-1.01.09-.25-1.7-1.65-2.53-1.71-2.56l-.34-.2-.23.33c-.28.44-.49.92-.61 1.43-.23.97-.09 1.88.4 2.66-.59.33-1.55.41-1.74.42H.75a.75.75 0 0 0-.75.75c-.01 1.4.22 2.79.69 4.11.54 1.43 1.35 2.48 2.4 3.12 1.18.72 3.1 1.13 5.27 1.13.98 0 1.96-.09 2.93-.27a12.25 12.25 0 0 0 3.82-1.39c.98-.57 1.87-1.29 2.62-2.15 1.26-1.42 2.01-3.01 2.56-4.42h.22c1.37 0 2.22-.55 2.69-1.01.31-.3.55-.66.71-1.06l.1-.29z"/></symbol>
<symbol id="i-arrow" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M5 12h14m-6-6 6 6-6 6"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" d="M6.5 6.5l11 11m0-11-11 11"/></symbol>
<symbol id="i-copy" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></g></symbol>
<symbol id="i-sun" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></g></symbol>
<symbol id="i-moon" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></symbol>
<symbol id="i-menu" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M4 7h16M4 12h16M4 17h16"/></symbol>
<symbol id="i-search" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/></g></symbol>
<symbol id="i-edit" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="M4 20h4L19 9l-4-4L4 16v4zm9-13 4 4"/></symbol>
<symbol id="i-bulb" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="M9 18h6m-5 3h4M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1.1 2V16h5v-.2c.1-.8.5-1.5 1.1-2A6 6 0 0 0 12 3z"/></symbol>
<symbol id="i-alert" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="M12 4 2.8 19.5h18.4L12 4zm0 6v4.5m0 2.6v.1"/></symbol>
<symbol id="i-book" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15zM4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/></symbol>
<symbol id="i-globe" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/></g></symbol>
<symbol id="i-plug" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M9 2v5m6-5v5M6 7h12v4a6 6 0 0 1-12 0V7zm6 10v5"/></symbol>
<symbol id="i-pin" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="M12 21s6-6 6-11a6 6 0 0 0-12 0c0 5 6 11 6 11z"/><circle cx="12" cy="10" r="2.2" fill="none" stroke="currentColor" stroke-width="1.8"/></symbol>
<symbol id="i-lock" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/></g></symbol>
<symbol id="i-chart" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3v9h9a9 9 0 1 1-9-9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15V3.5z"/></g></symbol>
<symbol id="i-sync" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M20 11a8 8 0 0 0-14.3-4.9L4 8m0-4v4h4M4 13a8 8 0 0 0 14.3 4.9L20 16m0 4v-4h-4"/></symbol>
<symbol id="i-phone" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.8"><rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path stroke-linecap="round" d="M10.5 18.5h3"/></g></symbol>
<symbol id="i-server" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3.5" y="4" width="17" height="7" rx="2"/><rect x="3.5" y="13" width="17" height="7" rx="2"/><path stroke-linecap="round" d="M7 7.5h.01M7 16.5h.01"/></g></symbol>
<symbol id="i-shield" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="M12 3 5 6v5c0 4.5 3 8.5 7 10 4-1.5 7-5.5 7-10V6l-7-3z"/><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="m9 12 2 2 4-4"/></symbol>
</svg>"""

HEAD_SCRIPT = ("<script>(function(){try{var d=document.documentElement,t=localStorage.getItem('dp-theme');"
               "if(t!=='light'&&t!=='dark')t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';"
               "d.dataset.theme=t;}catch(e){d.dataset.theme='light';}})();</script>")


def e(s):
    return html.escape(s, quote=True)


def wordmark():
    return '<span class="wordmark" aria-hidden="true"><b class="wm-d">Drive</b><b class="wm-p">Pinn</b><b class="wm-e">er</b></span>'


def page_html(lang, slug, body, ctx, version):
    ui = UI[lang]
    other = "tr" if lang == "en" else "en"
    idx = [p[0] for p in PAGES].index(slug)
    page = PAGES[idx]
    short = page[3][lang]
    title = ctx["title"] or short
    doc_title = ui["docsTitle"] if slug == "index" else f"{title} — {ui['docsTitle']}"
    desc = ctx["desc"]
    if len(desc) > 158:
        desc = desc[:155].rsplit(" ", 1)[0].rstrip(",;:—-") + "…"
    url = f"{BASE}docs/{lang}/{slug}.html"
    alt_url = f"{BASE}docs/{other}/{slug}.html"
    src_path = f"docs/{page[1]}" if lang == "en" else f"site/docs/_tr/{slug}.md"
    edit = f"{GH}/edit/main/{src_path}"

    # sidebar
    nav = []
    for g, gname in enumerate(ui["groups"]):
        links = []
        for p in PAGES:
            if p[4] != g:
                continue
            cur = ' aria-current="page"' if p[0] == slug else ""
            links.append(f'<li><a href="{p[0]}.html"{cur}><svg class="ic" aria-hidden="true"><use href="#{p[2]}"/></svg>{e(p[3][lang])}</a></li>')
        nav.append(f'<div class="side-group"><p class="side-title" id="sg{g}">{e(gname)}</p><ul aria-labelledby="sg{g}">{"".join(links)}</ul></div>')
    side_extra = (f'<ul class="side-ext"><li><a href="../../index.html?lang={lang}">{e(ui["home"])}</a></li>'
                  f'<li><a href="{GH}" rel="noopener">GitHub</a></li><li><a href="{DOCKER_HUB}" rel="noopener">Docker Hub</a></li></ul>')

    # toc
    toc = ""
    if ctx["toc"]:
        items = "".join(f'<li class="l{lvl}"><a href="#{hid}">{e(txt)}</a></li>' for lvl, hid, txt in ctx["toc"])
        toc = f'<nav class="toc" aria-labelledby="toc-title"><p class="toc-title" id="toc-title">{e(ui["onPage"])}</p><ul>{items}</ul></nav>'

    # prev / next
    pn = []
    if idx > 0:
        p = PAGES[idx - 1]
        pn.append(f'<a class="pn prev" href="{p[0]}.html" rel="prev"><small>{e(ui["prev"])}</small><span>{e(p[3][lang])}</span></a>')
    else:
        pn.append("<span></span>")
    if idx < len(PAGES) - 1:
        p = PAGES[idx + 1]
        pn.append(f'<a class="pn next" href="{p[0]}.html" rel="next"><small>{e(ui["next"])}</small><span>{e(p[3][lang])}</span></a>')

    crumbs = ""
    if slug != "index":
        crumbs = (f'<nav class="crumbs" aria-label="{e(ui["breadcrumb"])}"><ol><li><a href="index.html">{e(ui["docs"])}</a></li>'
                  f'<li><span aria-current="page">{e(short)}</span></li></ol></nav>')

    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "TechArticle", "headline": title, "description": desc, "inLanguage": lang, "url": url,
         "image": f"{BASE}og.png", "isPartOf": {"@type": "WebSite", "name": "DrivePinner", "url": BASE},
         "about": {"@type": "SoftwareApplication", "name": "DrivePinner", "softwareVersion": version},
         "author": {"@type": "Person", "name": "fxerkan", "url": "https://github.com/fxerkan"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "DrivePinner", "item": BASE},
            {"@type": "ListItem", "position": 2, "name": ui["docs"], "item": f"{BASE}docs/{lang}/index.html"}]
            + ([{"@type": "ListItem", "position": 3, "name": short, "item": url}] if slug != "index" else [])}]}

    return f"""<!doctype html>
<html lang="{lang}" data-version="{version}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(doc_title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="{lang}" href="{url}">
<link rel="alternate" hreflang="{other}" href="{alt_url}">
<link rel="alternate" hreflang="x-default" href="{BASE}docs/en/{slug}.html">
<meta name="theme-color" content="#f6f7fb" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0a0c18" media="(prefers-color-scheme: dark)">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="../../img/logo.svg" type="image/svg+xml">
<link rel="icon" href="../../favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="../../apple-touch-icon.png">
<meta property="og:type" content="article">
<meta property="og:site_name" content="DrivePinner">
<meta property="og:title" content="{e(doc_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="{ui['locale']}">
<meta property="og:locale:alternate" content="{UI[other]['locale']}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(doc_title)}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{BASE}og.png">
{HEAD_SCRIPT}
<link rel="stylesheet" href="../../styles.css">
<link rel="stylesheet" href="../docs.css">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body class="docs" data-page="{slug}">
<a class="skip" href="#content">{e(ui['skip'])}</a>
{SPRITE}
<header class="top dtop" id="top">
  <div class="dtop-in">
    <button type="button" class="icon-btn side-btn" id="sideBtn" aria-controls="sidebar" aria-expanded="false" aria-label="{e(ui['menu'])}"><svg class="ic" aria-hidden="true"><use href="#i-menu"/></svg></button>
    <a class="brand" href="index.html" aria-label="DrivePinner — {e(ui['docs'])}"><svg class="brand-logo" aria-hidden="true"><use href="#logo"/></svg>{wordmark()}<span class="brand-docs">{e(ui['docs'])}</span></a>
    <nav class="dnav" aria-label="{e(ui['navLabel'])}">
      <a href="index.html" aria-current="true">{e(ui['docs'])}</a>
      <a href="../../index.html?lang={lang}">{e(ui['home'])}</a>
      <a href="{GH}" rel="noopener">GitHub</a>
      <a href="{DOCKER_HUB}" rel="noopener">Docker Hub</a>
    </nav>
    <div class="top-tools">
      <button type="button" class="search-btn" id="searchBtn" aria-haspopup="dialog" aria-label="{e(ui['search'])}"><svg class="ic" aria-hidden="true"><use href="#i-search"/></svg><span class="sb-label">{e(ui['searchShort'])}</span><kbd class="sb-kbd" aria-hidden="true">⌘K</kbd></button>
      <div class="lang" role="group" aria-label="{e(ui['langLabel'])}">
        {''.join((f'<a href="../{l}/{slug}.html" hreflang="{l}" lang="{l}" data-lang="{l}"' + (' aria-current="true"' if l == lang else '') + f' aria-label="{"Türkçe" if l == "tr" else "English"}">{l.upper()}</a>') for l in ("tr", "en"))}
      </div>
      <button type="button" class="icon-btn" id="themeBtn" aria-label="{e(ui['themeDark'])}"><svg class="ic ic-moon" aria-hidden="true"><use href="#i-moon"/></svg><svg class="ic ic-sun" aria-hidden="true"><use href="#i-sun"/></svg></button>
    </div>
  </div>
</header>
<div class="dlayout">
  <aside class="sidebar" id="sidebar" aria-label="{e(ui['navLabel'])}">
    <div class="side-head"><span>{e(ui['docs'])}</span><button type="button" class="icon-btn side-close" id="sideClose" aria-label="{e(ui['close'])}"><svg class="ic" aria-hidden="true"><use href="#i-x"/></svg></button></div>
    <nav aria-label="{e(ui['navLabel'])}">{''.join(nav)}</nav>
    {side_extra}
  </aside>
  <div class="side-backdrop" id="sideBackdrop" hidden></div>
  <main class="dmain" id="content" tabindex="-1">
    {crumbs}
    <article class="prose">
{body}
    </article>
    <div class="doc-meta"><a class="edit" href="{edit}" rel="noopener"><svg class="ic" aria-hidden="true"><use href="#i-edit"/></svg>{e(ui['edit'])}</a></div>
    <nav class="prevnext" aria-label="{e(ui['prev'])} / {e(ui['next'])}">{''.join(pn)}</nav>
    <footer class="dfoot">
      <p>{wordmark()} <span>· {e(ui['slogan'])}</span></p>
      <p><a href="../../index.html?lang={lang}">{e(ui['home'])}</a> · <a href="{GH}" rel="noopener">GitHub</a> · <a href="{DOCKER_HUB}" rel="noopener">Docker Hub</a> · <a href="{GH}/issues" rel="noopener">{e(ui['issues'])}</a> · <a href="{GH}/blob/main/LICENSE" rel="noopener">{e(ui['mit'])}</a> · <a href="../../privacy.html?lang={lang}">{e(ui['privacy'])}</a> · <a href="../../terms.html?lang={lang}">{e(ui['terms'])}</a> · v{version}</p>
    </footer>
  </main>
  {toc}
</div>
<dialog class="search-dlg" id="searchDlg" aria-label="{e(ui['search'])}">
  <div class="search-box">
    <div class="search-field"><svg class="ic" aria-hidden="true"><use href="#i-search"/></svg>
      <input id="searchInput" type="search" role="combobox" aria-expanded="false" aria-controls="searchList" aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="{e(ui['searchPh'])}" aria-label="{e(ui['search'])}">
      <button type="button" class="search-esc" id="searchClose" aria-label="{e(ui['close'])}">Esc</button></div>
    <ul id="searchList" role="listbox" aria-label="{e(ui['search'])}"></ul>
    <p class="search-status" id="searchStatus" role="status" aria-live="polite"></p>
  </div>
</dialog>
<dialog class="lightbox" id="lightbox" aria-label="Screenshot">
  <figure><img id="lbImg" alt=""><figcaption id="lbCap"></figcaption></figure>
  <button type="button" class="lb-btn lb-prev" id="lbPrev" aria-label="{e(ui['prev'])}"><svg class="ic" aria-hidden="true"><use href="#i-arrow"/></svg></button>
  <button type="button" class="lb-btn lb-next" id="lbNext" aria-label="{e(ui['next'])}"><svg class="ic" aria-hidden="true"><use href="#i-arrow"/></svg></button>
  <button type="button" class="lb-btn lb-close" id="lbClose" aria-label="{e(ui['close'])}"><svg class="ic" aria-hidden="true"><use href="#i-x"/></svg></button>
</dialog>
<script src="../docs.js" defer></script>
</body>
</html>
"""


def redirect_html(slug):
    """site/docs/<slug>.html: send the visitor to their language, keeping ?query and #anchor."""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DrivePinner Docs</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{BASE}docs/en/{slug}.html">
<link rel="alternate" hreflang="en" href="{BASE}docs/en/{slug}.html">
<link rel="alternate" hreflang="tr" href="{BASE}docs/tr/{slug}.html">
<script>(function(){{var l;try{{l=new URLSearchParams(location.search).get('lang')||localStorage.getItem('dp-lang');}}catch(e){{}}
if(l!=='tr'&&l!=='en')l=/^tr\\b/i.test(navigator.language||'')?'tr':'en';
location.replace(l+'/{slug}.html'+location.hash);}})();</script>
<style>body{{font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:3rem auto;max-width:32rem;padding:0 1rem}}</style>
</head>
<body>
<p>Choose your language / Dilinizi seçin:</p>
<p><a href="en/{slug}.html">English</a> · <a href="tr/{slug}.html" lang="tr">Türkçe</a></p>
</body>
</html>
"""


def write_sitemap(today):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
             "  <url>", f"    <loc>{BASE}</loc>",
             f'    <xhtml:link rel="alternate" hreflang="en" href="{BASE}?lang=en"/>',
             f'    <xhtml:link rel="alternate" hreflang="tr" href="{BASE}?lang=tr"/>',
             f'    <xhtml:link rel="alternate" hreflang="x-default" href="{BASE}"/>',
             f"    <lastmod>{today}</lastmod>", "  </url>"]
    for slug, *_ in PAGES:
        for lang in LANGS:
            lines += ["  <url>", f"    <loc>{BASE}docs/{lang}/{slug}.html</loc>"]
            for l2 in LANGS:
                lines.append(f'    <xhtml:link rel="alternate" hreflang="{l2}" href="{BASE}docs/{l2}/{slug}.html"/>')
            lines.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{BASE}docs/en/{slug}.html"/>')
            lines += [f"    <lastmod>{today}</lastmod>", "  </url>"]
    for slug in LEGAL:  # site/privacy.html, site/terms.html: both languages in one page (?lang= picks one)
        lines += ["  <url>", f"    <loc>{BASE}{slug}.html</loc>"]
        for l2 in LANGS:
            lines.append(f'    <xhtml:link rel="alternate" hreflang="{l2}" href="{BASE}{slug}.html?lang={l2}"/>')
        lines += [f'    <xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{slug}.html"/>',
                  f"    <lastmod>{today}</lastmod>", "  </url>"]
    lines.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    version = (REPO / "VERSION").read_text().strip() if (REPO / "VERSION").exists() else ""
    if not version:
        m = re.search(r'data-version="([^"]+)"', (SITE / "index.html").read_text(encoding="utf-8"))
        version = m.group(1) if m else ""
    if version:  # keep the home page's version in step with VERSION
        home = SITE / "index.html"
        s = home.read_text(encoding="utf-8")
        s = re.sub(r'(data-version="|"softwareVersion": "|<span data-version>)[0-9][^"<]*', rf"\g<1>{version}", s)
        home.write_text(s, encoding="utf-8")
    today = datetime.date.today().isoformat()
    index = {}
    ids = {}
    warnings = []
    for lang in LANGS:
        (HERE / lang).mkdir(exist_ok=True)
        index[lang] = []
        for slug, src, *_ in PAGES:
            path = EN_SRC / src if lang == "en" else TR_SRC / f"{slug}.md"
            if not path.exists():
                warnings.append(f"[{lang}] missing source {path}")
                continue
            body, ctx = convert(path.read_text(encoding="utf-8"), slug, lang)
            ids[(lang, slug)] = ctx["ids"]
            warnings += [f"[{lang}/{slug}] {w}" for w in ctx["warnings"]]
            (HERE / lang / f"{slug}.html").write_text(page_html(lang, slug, body, ctx, version), encoding="utf-8")
            title = ctx["title"]
            for s in section_text_from_html(body):
                index[lang].append({"p": slug, "t": title, "a": s["a"], "h": s["h"], "x": s["x"]})
            for target, frag in ctx["links"]:
                if frag:
                    ids.setdefault(("_links", lang), []).append((slug, target, frag))
    # cross-checks: Turkish ids match English; anchors in links exist
    for slug, *_ in PAGES:
        en, tr = ids.get(("en", slug)), ids.get(("tr", slug))
        if en is not None and tr is not None and en != tr:
            warnings.append(f"[{slug}] heading ids differ\n    en: {en}\n    tr: {tr}")
    for lang in LANGS:
        for src, target, frag in ids.get(("_links", lang), []):
            if frag not in ids.get((lang, target), []):
                warnings.append(f"[{lang}/{src}] link to {target}.html#{frag}: no such anchor")
    for slug, *_ in PAGES:
        (HERE / f"{slug}.html").write_text(redirect_html(slug), encoding="utf-8")
    (HERE / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    write_sitemap(today)
    n = sum(len(v) for v in index.values())
    print(f"built {len(PAGES)} pages x {len(LANGS)} languages, {n} search sections, version {version}")
    for w in warnings:
        print("warning:", w)
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
