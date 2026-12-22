"""Build the static site into dist/ from results/v2, index/, images/ and summaries/.
Usage: python site/build.py   (run from the repo root)"""
import collections, datetime, html, json, os, re, shutil, sys, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
import records
import lists

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BRAND = json.load(open(os.path.join(ROOT, "site/brand.json")))
NAME = BRAND["name"]
E = lambda s: html.escape(str(s if s is not None else ""), quote=True)
BAND = {3: "Major", 2: "Notable", 1: "Minor"}
KIND = {"r": "Revealed", "h": "Hidden again", "i": "Area revealed", "hi": "Area hidden again"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
VERSION = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M")


def nice_date(s):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    if not m or m.group(3) == "0000":
        return s or ""
    mo, d, y = int(m.group(1)), int(m.group(2)), m.group(3)
    if not 1 <= mo <= 12:
        return y
    return (f"{d} " if d else "") + f"{MONTHS[mo - 1]} {y}"


# Agency tags: full names and parent departments, so "DOJ" finds FBI records and "Defense" finds Army, NSA and Joint Chiefs records.
TAGS = {
    "FBI": ["FBI", "Federal Bureau of Investigation", "Justice Department", "DOJ"],
    "CIA": ["CIA", "Central Intelligence Agency"],
    "CENTRAL INTELLIGENCE AGENCY": ["CIA", "Central Intelligence Agency"],
    "HSCA": ["House Select Committee on Assassinations", "HSCA", "Congress"],
    "SSCIA": ["Church Committee", "Senate Select Committee on Intelligence", "SSCIA", "Congress"],
    "SSCSGO": ["Church Committee", "Senate", "Congress"],
    "NSA": ["NSA", "National Security Agency", "Defense Department", "DOD"],
    "ARMY": ["Army", "Military", "Defense Department", "DOD"], "USA": ["Army", "Military", "Defense Department", "DOD"],
    "INSCOM": ["Army Intelligence", "INSCOM", "Military", "Defense Department", "DOD"], "INSCOM/CSF": ["Army Intelligence", "INSCOM", "Military", "Defense Department", "DOD"],
    "JCS": ["Joint Chiefs of Staff", "JCS", "Military", "Defense Department", "DOD"],
    "OSD": ["Secretary of Defense", "OSD", "Pentagon", "Defense Department", "DOD"], "DOD": ["Pentagon", "Defense Department", "DOD"],
    "ROCKCOM": ["Rockefeller Commission"], "ROCK": ["Rockefeller Commission"], "ROCKEFELLER COMMISSION": ["Rockefeller Commission"], "ROCKCOMCOP": ["Rockefeller Commission"],
    "NARA": ["National Archives", "NARA"], "ARRB": ["Assassination Records Review Board", "ARRB"],
    "LBJ": ["LBJ Library", "White House", "President Johnson"], "WH": ["White House"],
    "WC": ["Warren Commission"], "DOS": ["State Department", "DOS"],
    "DOJ": ["Justice Department", "DOJ"], "DEPT. OF JUSTICE": ["Justice Department", "DOJ"],
    "USSS": ["Secret Service", "Treasury"], "KISS/SCOW": ["Gerald Ford Library", "White House"],
}


def tags_of(r):
    m, out = r["meta"], []
    for k in (m.get("agency"), m.get("originator")):
        for t in TAGS.get((k or "").strip().upper(), [k] if k and len(k) <= 12 and "/" not in k else []):
            if t and t not in out:
                out.append(t)
    return out


def agency(m):
    return m.get("agency") or m.get("originator") or ""


def title_of(r):
    m = r["meta"]
    t = m.get("title") or ""
    if not t:
        bits = [m.get("type", "").title(), ("from " + m["from"]) if m.get("from") else "", ("to " + m["to"]) if m.get("to") else ""]
        t = " ".join(b for b in bits if b) or "Untitled record"
    return t


def short(t, n=150):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def find_text(f):
    if f["t"]:
        return f["t"]
    return "A signature, stamp or picture area was covered." if f["k"] == "hi" else "A signature, stamp or picture area became visible."


def kc(k):
    return "h" if k in ("h", "hi") else "r"


# ---------- Overlain look (Combined v2, Pearl blue) ----------
C_INK, C_MU, C_LN, C_SO, C_RV, C_RVI, C_HD, C_HDI, C_ACC = "#0F172A", "#55606E", "#E1E5EB", "#F3F5F8", "#A7F3D0", "#047857", "#FDBA74", "#9A3412", "#2563EB"
NUMWORD = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}


def mark_svg(sz=28, ink="currentColor", bg="#fff", acc=C_ACC, extra=' class="mark" aria-hidden="true"'):
    """Logo D27 "Split year": a page split on its diagonal, the earlier copy dark and barred, the later copy light and readable."""
    ln = lambda x, y, w, c: f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="2.5" fill="{c}"/>'
    s = f'<path d="M6 6h52v52z" fill="{bg}" stroke="{ink}" stroke-width="2.5"/><path d="M6 6v52h52z" fill="{ink}"/>'
    s += "".join(ln(10, y + 4, round((y - 6) * .7, 1), bg) for y in (18, 26, 34, 42))
    s += "".join(ln(26 + i * 6, y, 24 - i * 6, acc if i == 1 else ink) for i, y in enumerate((14, 22, 30)))
    return f'<svg{extra} viewBox="0 0 64 64" width="{sz}" height="{sz}">{s}</svg>'


def flow_svg(n_rev, n_hid):
    def P(x, y, w, h, lines):
        out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="{C_INK}" stroke-width="1.5"/>'
        for i, (f, c) in enumerate(lines):
            out += f'<rect x="{x + 6}" y="{y + 8 + i * 7}" width="{(w - 12) * f:.1f}" height="3.5" fill="{c or C_INK}"{"" if c else " opacity=\".75\""}/>'
        return out
    L = lambda *a: [(x, None) if not isinstance(x, tuple) else x for x in a]
    INK, RV, HD = C_INK, C_RV, C_HD
    def node(x, step, title, c1, c2, art):
        return (f'<g><rect class="nd" x="{x}" y="40" width="180" height="250"/>{art}<text class="t3" x="{x + 16}" y="32">{step}</text>'
                f'<text class="t1" x="{x + 16}" y="226">{title}</text><text class="t2" x="{x + 16}" y="248">{c1}</text><text class="t2" x="{x + 16}" y="266">{c2}</text></g>')
    a1 = (P(36, 92, 56, 74, L(1, .7, (1, INK), .8, .5)) + '<text class="t3" x="40" y="182">2017</text>' + P(66, 80, 56, 74, L(1, .7, (1, RV), .8, .5)) +
          P(96, 68, 56, 74, L(1, .7, (1, RV), (.8, HD), .5)) + '<text class="t3" x="116" y="62">2022</text>')
    six = L(1, .8, (1, INK), .6, 1, .9)
    a2 = P(238, 72, 56, 90, six) + P(326, 72, 56, 90, six) + "".join(f'<path d="M294 {81.5 + i * 7}H326" stroke="{INK}" stroke-width="1" stroke-dasharray="2 2"/>' for i in range(6)) + '<text class="t3" x="244" y="182">p.4 ↔ p.4</text>'
    a3 = (P(446, 70, 80, 104, L(1, .8, (1, INK), .6, 1, .9, 1, .7, (1, INK), .8, .9, .6)) +
          f'<rect x="466" y="82" width="80" height="104" fill="{RV}" opacity=".35" stroke="{INK}" stroke-width="1.5" stroke-dasharray="4 3"/><rect x="472" y="92" width="68" height="4" fill="{C_RVI}"/><rect x="472" y="148" width="68" height="4" fill="{C_RVI}"/>')
    a4 = (P(662, 70, 96, 112, L(1, .8, .9, .6, (1, RV), .9, 1, .7, .9, (.8, HD), .9, .6, .8)) +
          f'<circle cx="742" cy="108" r="22" fill="none" stroke="{INK}" stroke-width="3"/><path d="M758 124l14 14" stroke="{INK}" stroke-width="5"/><text class="t3" x="666" y="200">2 areas read</text>')
    def out(y, col, lab, n, dash=False):
        dd = ' stroke-dasharray="5 4"' if dash else ""
        return (f'<g><rect class="nd" x="880" y="{y}" width="190" height="78"{dd}/><rect x="896" y="{y + 16}" width="14" height="14" fill="{col}"/>'
                f'<text class="t1" x="918" y="{y + 28}">{lab}</text><text class="num{" dim" if dash else ""}" x="896" y="{y + 64}">{n}</text></g>')
    fin = ('<g><rect class="nd" x="1110" y="40" width="170" height="250"/><text class="t3" x="1126" y="32">Step 6</text>' +
           "".join(f'<text class="t2" x="1126" y="{78 + i * 30}">{l}</text><rect x="1186" y="{68 + i * 30}" width="{78 * w:.1f}" height="12" fill="{RV}"/>' for i, (l, w) in enumerate([("Major", .95), ("Notable", .65), ("Minor", .35)])) +
           f'<rect x="1126" y="160" width="138" height="40" fill="{C_SO}" stroke="{C_LN}"/><rect x="1192" y="154" width="3" height="52" fill="{INK}"/><rect x="1186" y="174" width="15" height="12" fill="{INK}"/>'
           '<text class="t1" x="1126" y="236">Ranked and shown</text><text class="t2" x="1126" y="258">Most important first,</text><text class="t2" x="1126" y="276">with a slider</text></g>')
    return ('<svg class="flowsvg" viewBox="0 -10 1290 320" role="img" aria-label="Flow chart: collect every release, match the pages, overlay them, read only what changed, sort each change into revealed, hidden again or unchanged, then rank and show.">'
            '<path class="cn" d="M200 165H230"/><path class="cn" d="M410 165H440"/><path class="cn" d="M620 165H650"/>'
            '<path class="cn" d="M830 165C855 165 855 79 880 79"/><path class="cn" d="M830 165C855 165 855 165 880 165"/><path class="cn mu" d="M830 165C855 165 855 251 880 251"/>'
            '<path class="cn" d="M1070 79C1090 79 1090 140 1110 140"/><path class="cn" d="M1070 165C1090 165 1090 165 1110 165"/>'
            + node(20, "Step 1", "Collect every release", "Each public version,", "archived or saved", a1)
            + node(230, "Step 2", "Match the pages", "Page 4 in 2017 is found", "in 2018, even if it moved", a2)
            + node(440, "Step 3", "Overlay them", "Pixel by pixel, so only", "the differences stand out", a3)
            + node(650, "Step 4", "Read the changes", "Text is read only in", "the areas that changed", a4)
            + '<text class="t3" x="880" y="32">Step 5 · sort each change</text>'
            + out(40, RV, "Revealed", f"{n_rev:,}") + out(126, HD, "Hidden again", f"{n_hid:,}") + out(212, C_LN, "Unchanged", "skipped", True)
            + fin + "</svg>")


def flow_list(n_rev, n_hid):
    st = [("Step 1", "Collect every release", "Each public version, archived or saved."), ("Step 2", "Match the pages", "Page 4 in 2017 is found in 2018, even if it moved."),
          ("Step 3", "Overlay them", "Pixel by pixel, so only the differences stand out."), ("Step 4", "Read the changes", "Text is read only in the areas that changed.")]
    return ('<ol class="flowm">' + "".join(f"<li><small>{a}</small><b>{b}</b><p>{c}</p></li>" for a, b, c in st) +
            f'<li><small>Step 5</small><b>Sort each change</b><div class="outs"><span><span><i class="k krv"></i>Revealed</span><em>{n_rev:,}</em></span>'
            f'<span><span><i class="k khd"></i>Hidden again</span><em>{n_hid:,}</em></span><span class="dim"><span>Unchanged</span><em>skipped</em></span></div></li>'
            '<li><small>Step 6</small><b>Ranked and shown</b><p>Most important first, with a slider on the page.</p></li></ol>')


def xwipe(base, a, b, alt, cls="", link=None):
    """Two releases of one page; drag to wipe. The older copy sits underneath, the newer copy is clipped from the left at --x."""
    return (f'<div class="xwipe {cls}"><img src="/static/feature/{base}-old.webp" alt="{E(alt)}, {a} release" width="1200" height="1270">'
            f'<div class="nw"><img src="/static/feature/{base}-new.webp" alt="{E(alt)}, {b} release" width="1200" height="1270"></div><div class="bar"></div>'
            f'<span class="tg a">{a}</span><span class="tg b">{b}</span>'
            f'<input type="range" min="0" max="100" value="50" step="0.1" aria-label="Wipe between the {a} and {b} releases"></div>')


def nums_html(items):
    return '<div class="nums">' + "".join(f'<div><b data-count="{v}">{v:,}</b><span>{E(l)}</span></div>' for v, l in items) + "</div>"


def page(path, title, body, desc=None, active=None, full=False):
    desc = desc or BRAND["tagline"]
    nav = [("/collections/", "Collections"), ("/reveals/", "Biggest reveals"), ("/hidden/", "Hidden again"), ("/browse/", "Browse records")]
    navh = "".join(f'<a href="{u}"{" aria-current=page class=on" if u == active else ""}>{t}</a>' for u, t in nav)
    mnav = "".join(f'<a href="{u}">{t}</a>' for u, t in nav + [("/how/", "Method")])
    mag = '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="7.5" cy="7.5" r="5.5"/><path d="M12 12l5 5"/></svg>'
    full_html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><meta name="description" content="{E(desc)}"><meta name="theme-color" content="#EEF2FA">
<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:type" content="website">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/site.css?v={VERSION}"></head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="hd"><div class="w"><a class="logo" href="/" aria-label="{E(NAME)} home">{mark_svg(28)}{E(NAME)}</a><nav class="nav" aria-label="Main">{navh}</nav>
<form class="hs" action="/search/" role="search">{mag}<input name="q" placeholder="Search names, agencies, numbers" aria-label="Search"></form>
<a class="cta" href="/how/"{" aria-current=page" if active == "/how/" else ""}>Method</a>
<a class="mi ms" href="/search/" aria-label="Search">{mag}</a><button class="mi mb" type="button" aria-label="Menu" aria-expanded="false" aria-controls="mnav"><svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M2 5h16M2 10h16M2 15h16"/></svg></button></div>
<nav class="mnav" id="mnav" aria-label="Menu" hidden><div class="w"><form action="/search/" role="search"><input name="q" placeholder="Search names, agencies, numbers" aria-label="Search"></form>{mnav}</div></nav></header>
<main id="main"{"" if full else ' class="w pgw"'}>{body}</main>
{lists.footer_html(mark_svg, E(NAME))}<script src="/static/app.js?v={VERSION}" defer></script></body></html>"""
    out = os.path.join(DIST, path.strip("/"), "index.html") if path != "/" else os.path.join(DIST, "index.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(full_html)


def rel_pair(c):
    return f"{c['old']}>{c['new']}"


def build():
    recs, totals, meta = records.load(ROOT)
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)
    shutil.copytree(os.path.join(ROOT, "site/static"), os.path.join(DIST, "static"))
    open(os.path.join(DIST, "static/favicon.svg"), "w").write(mark_svg(64, C_INK, "#fff", C_ACC, ' xmlns="http://www.w3.org/2000/svg"'))
    for f in ("_headers", "_redirects"):
        if os.path.exists(os.path.join(ROOT, "site", f)):
            shutil.copy(os.path.join(ROOT, "site", f), DIST)

    # ---------- flat lists ----------
    finds = []   # (finding, record, comp)
    for r in recs:
        for c in r["comps"]:
            for f in c["findings"]:
                finds.append((f, r, c))
    reveals = sorted([x for x in finds if x[0]["k"] == "r" and x[0]["b"] >= 2 and len(x[0]["t"]) >= 12],
                     key=lambda x: (-x[0]["s"], -x[1]["score"]))
    # one row per record in the reveals list: its strongest passage
    seen, top_reveals = set(), []
    for f, r, c in reveals:
        if r["rif"] in seen:
            continue
        seen.add(r["rif"]); top_reveals.append((f, r, c))
    hidden = sorted([x for x in finds if x[0]["k"] in ("h", "hi") and x[0]["b"] >= 2], key=lambda x: (-x[0]["s"], -x[1]["score"]))
    hid_recs = collections.OrderedDict()
    for f, r, c in hidden:
        hid_recs.setdefault(r["rif"], (r, c, []))[2].append(f)
    n_hidden_text = sum(1 for x in hidden if x[0]["k"] == "h")
    pair_counts = collections.Counter()
    for r in recs:
        for c in r["comps"]:
            pair_counts[rel_pair(c)] += 1

    def rec_row(r):
        c = next(x for x in r["comps"] if x["key"] == r["topcomp"])
        snip = (c.get("summary") or {}).get("headline") or find_text(r["top"])
        return [r["rif"], short(title_of(r), 120), agency(r["meta"]), nice_date(r["meta"].get("date", "")),
                " ".join(sorted({rel_pair(x) for x in r["comps"]})), r["band"], r["n"]["r"], r["n"]["h"], short(snip, 140), r["top"]["k"], " · ".join(tags_of(r)[:3])]

    rows = [rec_row(r) for r in recs]
    os.makedirs(os.path.join(DIST, "data/s"), exist_ok=True)
    json.dump({"rows": rows}, open(os.path.join(DIST, "data/records.json"), "w"), separators=(",", ":"))

    # ---------- search index: token -> record indexes (records are sorted by importance) ----------
    STOP = set("the and for was that with this from have are not but his her has had were which will been they their there would who what when into its than then them about also".split())
    inv = collections.defaultdict(list)
    for i, r in enumerate(recs):
        m = r["meta"]
        text = " ".join([r["rif"], title_of(r), agency(m), m.get("from", ""), m.get("to", ""), m.get("originator", ""), m.get("file", "")] +
                        [f["t"] for c in r["comps"] for f in c["findings"]] +
                        [(c.get("summary") or {}).get(k, "") for c in r["comps"] for k in ("headline", "summary")])
        tagtoks = set(re.findall(r"[a-z0-9]+", " ".join(tags_of(r)).lower()))
        for t in set(re.findall(r"[a-z0-9]+", text.lower())) | tagtoks:
            if len(t) >= 3 and t not in STOP and len(t) <= 30:
                lst = inv[t]
                if len(lst) < 3000 or t in tagtoks:
                    lst.append(i)
    shards = collections.defaultdict(dict)
    for t, lst in inv.items():
        shards[t[:2]][t] = lst
    for k, d in shards.items():
        json.dump(d, open(os.path.join(DIST, f"data/s/{k}.json"), "w"), separators=(",", ":"))

    # ---------- shared fragments ----------
    def reveal_rows(items, start=1):
        out = []
        for n, (f, r, c) in enumerate(items, start):
            head = (c.get("summary") or {}).get("headline")
            out.append(f'<tr class="go" data-href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td>'
                       f'<td><a class="t-title" href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 110))}</a>'
                       f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))} · {c["old"]} → {c["new"]}</div>'
                       + (f'<div style="margin-top:8px">{E(head)}</div>' if head else "") +
                       f'</td><td><span class="chip b{f["b"]}">{BAND[f["b"]]}</span></td>'
                       f'<td class="hide-xs" style="width:45%"><span class="q {kc(f["k"])}">{E(short(find_text(f), 220))}</span></td></tr>')
        return "".join(out)

    head_row = '<thead><tr><th>#</th><th>Record</th><th>Importance</th><th class="hide-xs">What the newer release shows</th></tr></thead>'

    # ---------- release-by-release graphic ----------
    REL_NOTE = {"2017": "First release", "2018": "Second pass", "2021": "Biden review", "2022": "Final review", "2023": "Agency follow-up", "2025": "All classified text lifted"}
    rel_r, rel_h = collections.Counter(), collections.Counter()
    for r in recs:
        for c in r["comps"]:
            for f in c["findings"]:
                if f["b"] >= 2:
                    (rel_h if f["k"] in ("h", "hi") else rel_r)[c["new"]] += 1
    mx_r, mx_h = max(rel_r.values() or [1]), max(rel_h.values() or [1])
    rel_cols = "".join(
        f'<div><div class="lbl plain muted">{REL_NOTE.get(y, "")}</div><div class="yr">{y}</div>'
        f'<div class="rbar"><i style="width:{max(1, 100 * rel_r[y] / mx_r):.1f}%"></i></div><div class="mono rnum">{rel_r[y]:,} revealed</div>'
        f'<div class="rbar h"><i style="width:{(100 * rel_h[y] / mx_h) if rel_h[y] else 0:.1f}%"></i></div><div class="mono rnum">{rel_h[y]:,} hidden again</div></div>'
        for y in ["2017", "2018", "2021", "2022", "2023", "2025"])
    rel_section = f"""<section class="sect"><div class="sect-h"><h2>Release by release</h2><span class="lbl hide-xs">Notable and major changes that each release brought</span></div><div class="tl6">{rel_cols}</div></section>"""

    n_fbi = next((c["n"]["r"] for r in recs if r["rif"] == "124-10287-10403" for c in r["comps"] if c["old"] == "2017" and c["new"] == "2018"), 7)
    # ---------- collections ----------
    COLLS = json.load(open(os.path.join(ROOT, "site/collections.json")))
    STATUS = {"live": "Live", "next": "Next up", "planned": "Planned"}
    # Live collections other than JFK: results/<slug>/ + collections/<slug>.json (a missing or empty results dir is fine)
    EXTRA = {}
    for c in COLLS:
        if c["status"] != "live" or c["slug"] == "jfk":
            continue
        cp = os.path.join(ROOT, "collections", c["slug"] + ".json")
        cfg = json.load(open(cp)) if os.path.exists(cp) else {"versions": [], "documents": [], "comparisons": []}
        cdocs, ctot = records.load_collection(ROOT, c["slug"], cfg["versions"])
        c["url"] = c.get("url") or f"/c/{c['slug']}/"
        EXTRA[c["slug"]] = {"coll": c, "cfg": cfg, "docs": cdocs, "totals": ctot,
                            "vinfo": records.load_json(os.path.join(ROOT, "results", c["slug"], "versions.json"), {}).get("versions", {}),
                            "docinfo": records.load_json(os.path.join(ROOT, "results", c["slug"], "versions.json"), {}).get("documents", {}) if cfg.get("discover") else None}
    # ---------- search: add documents from the other collections ----------
    xrows = []
    for slug, X in EXTRA.items():
        for d in X["docs"]:
            fs = [f for cm in d["comps"] for f in cm["findings"]]
            if not fs:
                continue
            i = len(recs) + len(xrows)
            topf = max(fs, key=lambda f: f["s"])
            band = max(f["b"] for f in fs)
            url = f'{X["coll"]["url"]}r/{d["doc"]}/'
            xrows.append([d["doc"], f'{X["coll"]["name"]}: {d["doc"]}', X["coll"]["name"], "", " ".join(sorted({rel_pair(cm) for cm in d["comps"]})), band,
                          sum(cm["n"]["r"] for cm in d["comps"]), sum(cm["n"]["h"] for cm in d["comps"]), short(find_text(topf), 140), topf["k"], X["coll"]["name"], url])
            text = " ".join([d["doc"], X["coll"]["name"], slug] + [f["t"] for f in fs] + [(cm.get("summary") or {}).get(k, "") for cm in d["comps"] for k in ("headline", "summary")])
            for t in set(re.findall(r"[a-z0-9]+", text.lower())):
                if len(t) >= 3 and t not in STOP and len(t) <= 30:
                    shards[t[:2]].setdefault(t, []).append(i)
    json.dump({"rows": xrows}, open(os.path.join(DIST, "data/xrows.json"), "w"), separators=(",", ":"))
    for k, d in shards.items():
        json.dump(d, open(os.path.join(DIST, f"data/s/{k}.json"), "w"), separators=(",", ":"))

    def span_txt(c):
        ys = c["releases"]
        if c["status"] == "live":
            return f"Live · {len(ys)} releases, {ys[0]}–{ys[-1]}"
        return STATUS[c["status"]].replace(" up", "")
    colls_html = "".join(
        (f'<a href="{c["url"]}" class="on"><i></i>{E(c["name"])} <span>{E(span_txt(c))}</span></a>' if c["status"] == "live" and c["url"]
         else f'<span class="soon"><i></i>{E(c["name"])} <span>{E(span_txt(c))}</span></span>') for c in sorted(COLLS, key=lambda c: c["status"] != "live"))
    n_all = len(meta) or len(recs)
    n_changed = len(recs)
    AG_NAME = {"HSCA": "House Select Committee", "SSCIA": "Senate Church Committee", "SSCSGO": "Senate Church Committee", "ARMY": "Army", "USA": "Army", "ROCKCOM": "Rockefeller Commission", "ROCK": "Rockefeller Commission", "JCS": "Joint Chiefs of Staff", "OSD": "Secretary of Defense", "NARA": "National Archives", "ARRB": "Review Board", "DOS": "State Department", "NATIONAL SECURITY AGENCY": "NSA", "WH": "White House", "LBJ": "LBJ Library", "INSCOM/CSF": "Army Intelligence (INSCOM)"}
    def agname(m):
        a = agency(m) or "Unknown"
        return AG_NAME.get(a.upper(), a)
    ag_rev, ag_n, ag_chg = collections.Counter(), collections.Counter(), collections.Counter()
    for m in meta.values():
        ag_n[agname(m)] += 1
    for r in recs:
        ag_rev[agname(r["meta"])] += sum(c["n"]["r"] for c in r["comps"])
        ag_chg[agname(r["meta"])] += 1
    ag_top = [(a, v) for a, v in ag_rev.most_common(9) if a != "Unknown"][:8]
    ag_max = max([v for _, v in ag_top] or [1])
    ag_rows = "".join(
        f'<tr class="go" data-href="/search/?q={urllib.parse.quote_plus(a)}"><td>{E(a)}</td><td class="mono"><span class="b" style="width:{max(2, 220 * v / ag_max):.0f}px"></span>{v:,}</td><td class="mono">{ag_chg[a]:,} of {ag_n[a]:,}</td></tr>'
        for a, v in ag_top)

    def track(ys, live):
        if not ys:
            return '<div class="track"><i></i><b></b><i></i></div><div class="yrs"><span>Releases to be mapped</span></div>'
        t = "<b></b>".join(f'<i class="{"f" if live else ""}"></i>' for _ in ys)
        return f'<div class="track">{t}</div><div class="yrs">' + "".join(f"<span>{y}</span>" for y in ys) + "</div>"
    ccards = []
    for c in COLLS:
        live = c["status"] == "live"
        cr, ch = (totals["revealed"], n_hidden_text) if c["slug"] == "jfk" else ((EXTRA[c["slug"]]["totals"]["revealed"], EXTRA[c["slug"]]["totals"]["hidden"]) if c["slug"] in EXTRA else (0, 0))
        nums = (f'<div class="cnums"><div><big>{cr:,}</big>Revealed</div><div><big>{ch:,}</big>Hidden again</div></div>' if live
                else '<div class="cnums muted"><div><big>—</big>Revealed</div><div><big>—</big>Hidden again</div></div>')
        inner = (f'<span class="st {c["status"]}">{STATUS[c["status"]]}</span><div class="lbl plain muted">{E(c["publisher"])}</div><h3>{E(c["name"])}</h3>'
                 f'<p style="font-size:15px">{E(c["description"])}</p>{nums}{track(c["releases"], live)}')
        ccards.append(f'<a href="{c["url"]}" class="cc">{inner}</a>' if live and c["url"] else f'<div class="cc off">{inner}</div>')
    n_live = sum(1 for c in COLLS if c["status"] == "live")
    n_all_coll = totals["revealed"] + sum(x["totals"]["revealed"] for x in EXTRA.values())
    page("/collections/", f"Collections · {NAME}", f"""<section class="phead"><p class="crumbs"><span>Collections</span></p><h1>Every release, overlaid.</h1>
<p class="lede">Governments release the same documents more than once. Each collection lines up every version and shows what was revealed, and what was covered again.</p></section>
<div class="band">{nums_html([(n_live, "collections live"), (n_all, "JFK records tracked"), (n_all_coll, "passages revealed"), (len(COLLS) - n_live, "collections in the queue")])}</div>
<section class="cgrid">{''.join(ccards)}</section>""", desc="Collections of government records that were released more than once, compared version by version.", active="/collections/")

    def find_cards(items):
        out = []
        for rif, h, img, k, t, d, kind in items:
            out.append(f'<a href="/r/{rif}/#{h}"><div class="im"><img src="/static/feature/{img}.webp" alt="" loading="lazy"></div><div class="tx">'
                       f'<div class="cmeta"><i class="k {"khd" if kind == "h" else "krv"}"></i>{E(k)}</div><h3>{E(t)}</h3><p>{E(d)}</p></div></a>')
        return '<div class="cards">' + "".join(out) + "</div>"
    finds3 = [
        ("157-10011-10121", "2017-2018", "wiley-old", "CIA · 2017 → 2018 · Hidden again", "A name readable in 2017, blank in 2018",
         "The subject line of a 1974 security memo read Charles William Wiley. A year later it was covered again.", "h"),
        ("124-10287-10403", "2017-2018", "fbi-new", "FBI · 2017 → 2018", "A weapons list behind an anti-Castro raid",
         "Recoilless rifle, 2½ pounds of C-4, time delay devices: the passage the FBI held back in 2017.", "r"),
        ("104-10012-10024", "2018-2022", "cia-new", "CIA · 2018 → 2022", "“He is identified KGB and served in Mexico City from 1961–71”",
         "A counterintelligence memo names a Soviet officer the 2018 release still covered.", "r"),
    ]
    jfk = next(c for c in COLLS if c["slug"] == "jfk")
    REL_ORDER = ["2017", "2018", "2021", "2022", "2023", "2025"]
    rmax = max([rel_r[y] + rel_h[y] for y in REL_ORDER] or [1])
    rel_bars = '<div class="bars">' + "".join(
        f'<a class="r" href="/release/{y}/"><div><b>{y}</b> <span class="mu">{REL_NOTE.get(y, "")}</span></div><div class="t"><i style="width:{100 * rel_r[y] / rmax:.2f}%"></i>'
        f'<em style="left:{100 * rel_r[y] / rmax:.2f}%;width:{(max(100 * rel_h[y] / rmax, .6) if rel_h[y] else 0):.2f}%"></em></div>'
        f'<div class="n">{rel_r[y]:,}{f" <span class=mu>/ {rel_h[y]:,}</span>" if rel_h[y] else ""}</div></a>' for y in REL_ORDER) + "</div>" + \
        '<p class="cmeta key"><span><i class="k krv"></i>Revealed</span><span><i class="k khd"></i>Hidden again</span><span>Notable and major changes only</span></p>'
    ag_bars = '<div class="bars ag">' + "".join(
        f'<a class="r" href="{f"/agency/{re.sub(r'[^a-z0-9]+', '-', a.lower()).strip('-')}/" if ag_chg[a] >= 5 else f"/search/?q={urllib.parse.quote_plus(a)}"}"><div>{E(a)}</div><div class="t"><i style="width:{100 * v / ag_max:.2f}%"></i></div>'
        f'<div class="n">{v:,}</div><div class="n2 mu">{ag_chg[a]:,} of {ag_n[a]:,} records changed</div></a>' for a, v in ag_top) + "</div>"
    nrel = len(jfk["releases"])
    page("/c/jfk/", f"{jfk['name']} · {NAME}", f"""<div class="w"><section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <span>{E(jfk['publisher'])}</span></p>
<h1>{E(jfk['name'])}</h1><p class="lede">Released {NUMWORD.get(nrel, str(nrel)).lower()} times since {jfk['releases'][0]}. Each version is compared with the one before it.</p>
<div class="acts"><a class="btn solid" href="/reveals/">Biggest reveals</a><a class="btn" href="/hidden/">What was hidden again</a><a class="btn" href="/browse/">Browse {n_all:,} records</a></div><p class="xby"><span class="mu">Explore by</span> <a href="/names/">People</a> <a href="/topics/">Topics</a> <a href="/timeline/">Timeline</a> <a href="/files/">File numbers</a> <a href="/round-trips/">Round trips</a></p></section></div>
<div class="band"><div class="w">{nums_html([(n_all, "records"), (n_changed, "records that changed"), (totals["revealed"], "passages revealed"), (n_hidden_text, "passages hidden again")])}</div></div>
<section class="sec"><div class="w"><div class="sh"><h2>Release by release</h2><p>Notable and major changes that each release brought. Pick a year to see its records.</p></div>{rel_bars}</div></section>
<section class="sec pt0"><div class="w"><div class="sh"><h2>By agency</h2><p>Passages revealed, by the agency that made the record. Pick one to see its page.</p></div>{ag_bars}</div></section>
<section class="sec pt0"><div class="w"><div class="sh"><h2>Start here</h2><p>Three changes worth opening first.</p></div>{find_cards(finds3)}</div></section>""",
         desc=f"{jfk['name']}: {totals['revealed']:,} passages revealed across {nrel} releases.", active="/collections/", full=True)

    n_live = sum(1 for c in COLLS if c["status"] == "live")
    all_docs = totals["records_compared"] + sum(len(x["docs"]) for x in EXTRA.values())
    all_rev = totals["revealed"] + sum(x["totals"]["revealed"] for x in EXTRA.values())
    all_hid = n_hidden_text + sum(x["totals"]["hidden"] for x in EXTRA.values())
    tiles = []
    for c in sorted(COLLS, key=lambda c: c["status"] != "live"):
        if c["status"] != "live" or not c.get("url"):
            continue
        ys = c["releases"]
        yrs = f"{len(ys)} releases, {ys[0]}–{ys[-1]}" if len(ys) > 2 else (f"{ys[0]} and {ys[-1]} releases" if len(ys) == 2 else "")
        if c["slug"] == "jfk":
            big, cap = totals["revealed"], "passages revealed"
        else:
            t_ = EXTRA[c["slug"]]["totals"]
            big, cap = (t_["hidden"], "passages hidden again") if EXTRA[c["slug"]]["docinfo"] is not None else (t_["revealed"], "passages revealed")
        tiles.append(f'<a href="{c["url"]}"><span class="by">{E(c["publisher"])}</span><h3>{E(c["name"])}</h3><span class="yrs">{E(yrs)}</span>'
                     f'<b>{big:,}</b><span class="cap">{cap}</span></a>')
    home = f"""<div class="blk"><div class="w"><section class="hero"><div class="copy"><h1>See what the<br>government<br>covered.</h1>
<p>Every release of the same records, laid over the last one. What came out from under the black bars, and what went back under.</p>
<div class="acts"><a class="btn inv" href="/reveals/">See the biggest reveals</a><a class="btn ghost" href="/collections/">Browse collections</a></div></div>
<figure class="herofig">{xwipe("fbi-hero", "2017", "2018", "FBI memo, Miami, April 1966", "crop hint")}
<figcaption><a href="/r/124-10287-10403/#2017-2018">JFK files · FBI memo, Miami, April 1966 <span>{n_fbi} passages revealed in 2018 →</span></a></figcaption></figure></section>
{nums_html([(n_live, "collections live"), (all_docs, "documents compared"), (all_rev, "passages revealed"), (all_hid, "passages hidden again")])}</div></div>
<section class="flow"><div class="w"><div class="sh"><h2>How a comparison is made.</h2><p>No one reads the pages side by side. Every page of every release goes through the same six steps.</p></div>
{flow_svg(all_rev, all_hid)}{flow_list(all_rev, all_hid)}<p class="more"><a href="/how/">More on the method and its limits →</a></p></div></section>
<section class="sec soft"><div class="w"><div class="sh"><h2>{NUMWORD.get(len(tiles), str(len(tiles)))} collections.</h2><p>Each one is every public release of a set of records, compared page by page.</p></div>
<div class="colg">{"".join(tiles)}</div></div></section>
<section class="sec"><div class="w"><div class="sh"><h2>Finds worth a look.</h2><p>Three changes from the JFK files, out of more than {all_rev // 1000 * 1000:,}.</p></div>{find_cards(finds3)}</div></section>"""
    page("/", f"{NAME}: what each new release of government records revealed", home, full=True)

    # ---------- reveals ----------
    rv = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Ranked by importance</div><div class="h1">Biggest reveals</div>
<p class="lead" style="margin-top:18px">The passage that scores highest in each record: text that an earlier release covered and a later one shows. Names, file numbers and long passages rank higher.</p></div>
<div class="stat mint"><span class="lbl">Records with a notable reveal</span><b data-count="{len(top_reveals)}">{len(top_reveals):,}</b></div></section>
<section class="sect"><table class="tbl">{head_row}<tbody>{reveal_rows(top_reveals[:500])}</tbody></table>
<div class="pager"><span class="muted">Showing the top 500.</span><a class="btn ghost" href="/browse/?band=2">Browse all of them</a></div></section>"""

    # ---------- hidden ----------
    hrows = []
    for n, (rif, (r, c, fs)) in enumerate(hid_recs.items(), 1):
        f = fs[0]
        hrows.append(f'<tr class="go" data-href="/r/{rif}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{rif}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 110))}</a>'
                     f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{rif} · {E(agency(r["meta"]))} · shown in {c["old"]}, covered in {c["new"]}</div></td>'
                     f'<td><span class="chip b{f["b"]}">{BAND[f["b"]]}</span></td><td class="mono" style="font-size:13px">{len(fs)}</td>'
                     f'<td class="hide-xs" style="width:42%"><span class="q h">{E(short(find_text(f), 200))}</span></td></tr>')
    hd = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Covered up in a later release</div><div class="h1">Hidden again</div>
<p class="lead" style="margin-top:18px">Text that could be read in an earlier release but is covered in a later one. Some of these are real re-redactions; some are scan or stamp differences. Open the page and drag across it to check.</p></div>
<div class="stat coral"><span class="lbl">Records with something hidden again</span><b data-count="{len(hid_recs)}">{len(hid_recs):,}</b></div></section>
<section class="sect"><table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Importance</th><th>Passages</th><th class="hide-xs">What was covered</th></tr></thead><tbody>{''.join(hrows)}</tbody></table></section>"""

    # ---------- release pages: what each JFK release revealed and covered ----------
    rel_urls = []
    REL_YEARS = ["2017", "2018", "2021", "2022", "2023", "2025"]
    for i, y in enumerate(REL_YEARS):
        rv_y = [x for x in top_reveals if x[2]["new"] == y]
        hd_y = [(rif, rcf) for rif, rcf in hid_recs.items() if rcf[1]["new"] == y]
        recs_y = {r["rif"] for r in recs for c in r["comps"] if c["new"] == y}
        prev = REL_YEARS[i - 1] if i else None
        nxt = REL_YEARS[i + 1] if i + 1 < len(REL_YEARS) else None
        pager = ('<p class="crumbs" style="margin-top:28px">' + (f'<a href="/release/{prev}/">← {prev} release</a>' if prev else "") +
                 ("<span>·</span>" if prev and nxt else "") + (f'<a href="/release/{nxt}/">{nxt} release →</a>' if nxt else "") + "</p>")
        hrow = []
        for n, (rif, (r, c, fs)) in enumerate(hd_y[:100], 1):
            f = fs[0]
            hrow.append(f'<tr class="go" data-href="/r/{rif}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{rif}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 110))}</a>'
                        f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{rif} · {E(agency(r["meta"]))} · shown in {c["old"]}, covered in {c["new"]}</div></td>'
                        f'<td><span class="chip b{f["b"]}">{BAND[f["b"]]}</span></td><td class="hide-xs" style="width:42%"><span class="q h">{E(short(find_text(f), 200))}</span></td></tr>')
        hid_html = (f'<section class="sect"><div class="sect-h"><h2>Covered again in {y}</h2><span class="lbl hide-xs">Readable before {y}, blacked out in {y}</span></div>'
                    f'<table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Importance</th><th class="hide-xs">What was covered</th></tr></thead><tbody>{"".join(hrow)}</tbody></table></section>') if hrow else ""
        rv_html = (f'<section class="sect"><div class="sect-h"><h2>Biggest reveals in {y}</h2><span class="lbl hide-xs">One passage per record, strongest first</span></div>'
                   f'<table class="tbl">{head_row}<tbody>{reveal_rows(rv_y[:200])}</tbody></table>'
                   + (f'<div class="pager"><span class="muted">Showing 200 of {len(rv_y):,}.</span></div>' if len(rv_y) > 200 else "") + "</section>") if rv_y else '<p class="lead" style="padding:40px 0">No notable reveals were found in this release.</p>'
        body = (f'<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>{y} release</span></p>'
                f'<h1>The {y} release</h1><p class="lede">{E(REL_NOTE.get(y, ""))}. What the National Archives\' {y} release of the JFK records showed that the release before it had covered, and what it covered again.</p>{pager}</section>'
                f'<div class="band">{nums_html([(len(recs_y), "records that changed"), (rel_r[y], "notable passages revealed"), (rel_h[y], "notable passages hidden again"), (len(rv_y), "records with a notable reveal")])}</div>'
                + rv_html + hid_html)
        page(f"/release/{y}/", f"The {y} JFK release · {NAME}", body, desc=f"What the {y} release of the JFK Assassination Records revealed: {rel_r[y]:,} notable passages.", active="/collections/")
        rel_urls.append(f"/release/{y}/")

    # ---------- agency pages ----------
    def aslug(a):
        return re.sub(r"[^a-z0-9]+", "-", a.lower()).strip("-")
    ag_pages = []
    ag_set = set()
    for a, _ in ag_rev.most_common():
        if a == "Unknown" or ag_chg[a] < 5 or (re.search(r"[-/]", a) and " " not in a):
            continue
        ag_pages.append(a); ag_set.add(a)
    for a in ag_pages:
        rv_a = [x for x in top_reveals if agname(x[1]["meta"]) == a]
        hd_a = [(rif, rcf) for rif, rcf in hid_recs.items() if agname(rcf[0]["meta"]) == a]
        ar, ah = collections.Counter(), collections.Counter()
        for r in recs:
            if agname(r["meta"]) != a:
                continue
            for c in r["comps"]:
                for f in c["findings"]:
                    if f["b"] >= 2:
                        (ah if f["k"] in ("h", "hi") else ar)[c["new"]] += 1
        am = max([ar[y] + ah[y] for y in REL_YEARS] or [1]) or 1
        bars = '<div class="bars">' + "".join(
            f'<a class="r" href="/release/{y}/"><div><b>{y}</b> <span class="mu">{REL_NOTE.get(y, "")}</span></div><div class="t"><i style="width:{100 * ar[y] / am:.2f}%"></i>'
            f'<em style="left:{100 * ar[y] / am:.2f}%;width:{(max(100 * ah[y] / am, .6) if ah[y] else 0):.2f}%"></em></div>'
            f'<div class="n">{ar[y]:,}{f" <span class=mu>/ {ah[y]:,}</span>" if ah[y] else ""}</div></a>' for y in REL_YEARS) + "</div>"
        hrow = "".join(
            f'<tr class="go" data-href="/r/{rif}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{rif}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 110))}</a>'
            f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{rif} · shown in {c["old"]}, covered in {c["new"]}</div></td>'
            f'<td><span class="chip b{fs[0]["b"]}">{BAND[fs[0]["b"]]}</span></td><td class="hide-xs" style="width:42%"><span class="q h">{E(short(find_text(fs[0]), 200))}</span></td></tr>'
            for n, (rif, (r, c, fs)) in enumerate(hd_a[:50], 1))
        body = (f'<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>Agencies</span></p>'
                f'<h1>{E(a)}</h1><p class="lede">JFK records made by the {E(a)}, and what each release revealed in them or covered again.</p>'
                f'<div class="acts"><a class="btn" href="/search/?q={urllib.parse.quote_plus(a)}">Search its records</a></div></section>'
                f'<div class="band">{nums_html([(ag_n[a], "records"), (ag_chg[a], "records that changed"), (ag_rev[a], "passages revealed"), (len(hd_a), "records with something hidden again")])}</div>'
                f'<section class="sect"><div class="sect-h"><h2>Release by release</h2><span class="lbl hide-xs">Notable and major passages, revealed / hidden again</span></div>{bars}</section>'
                + (f'<section class="sect"><div class="sect-h"><h2>Biggest reveals</h2><span class="lbl hide-xs">One passage per record, strongest first</span></div><table class="tbl">{head_row}<tbody>{reveal_rows(rv_a[:150])}</tbody></table></section>' if rv_a else "")
                + (f'<section class="sect"><div class="sect-h"><h2>Hidden again</h2><span class="lbl hide-xs">Readable in one release, covered in a later one</span></div><table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Importance</th><th class="hide-xs">What was covered</th></tr></thead><tbody>{hrow}</tbody></table></section>' if hrow else ""))
        page(f"/agency/{aslug(a)}/", f"{a} records in the JFK files · {NAME}", body, desc=f"{a}: {ag_rev[a]:,} passages revealed across the JFK releases.", active="/collections/")
        rel_urls.append(f"/agency/{aslug(a)}/")

    # ---------- name pages: people whose names came out from under the black bars ----------
    PEOPLE = [
        ("lee-harvey-oswald", "Lee Harvey Oswald", r"\bOSWALD\b", "The accused assassin."),
        ("jack-ruby", "Jack Ruby", r"\bJACK RUBY\b|\bRUBY, JACK\b|\bRUBENSTEIN\b", "The man who shot Oswald."),
        ("valeriy-kostikov", "Valeriy Kostikov", r"\bKOSTIKOV\b", "Soviet consular officer in Mexico City, identified by the CIA as KGB."),
        ("yuri-nosenko", "Yuri Nosenko", r"\bNOSENKO\b", "KGB officer who defected in 1964 and said the KGB had no tie to Oswald."),
        ("david-atlee-phillips", "David Atlee Phillips", r"\bDAVID ATLEE PHILLIPS\b|\bPHILLIPS, DAVID\b|\bDAVID A\.? PHILLIPS\b", "CIA officer in Mexico City and Miami."),
        ("e-howard-hunt", "E. Howard Hunt", r"\bHOWARD HUNT\b|\bHUNT, E\b|\bHUNT, EVERETTE\b", "CIA officer, later a Watergate burglar."),
        ("lucien-conein", "Lucien Conein", r"\bCONEIN\b", "CIA officer in Vietnam."),
        ("orlando-bosch", "Orlando Bosch", r"\bBOSCH\b", "Anti-Castro militant."),
        ("luis-posada", "Luis Posada Carriles", r"\bPOSADA\b", "Anti-Castro militant and CIA asset."),
        ("frank-sturgis", "Frank Sturgis", r"\bSTURGIS\b|\bFIORINI\b", "Anti-Castro adventurer, later a Watergate burglar."),
        ("gerald-patrick-hemming", "Gerald Patrick Hemming", r"\bHEMMING\b", "Leader of an anti-Castro training group."),
        ("bernard-barker", "Bernard Barker", r"\bBERNARD BARKER\b|\bBARKER, BERNARD\b", "CIA contact in Miami, later a Watergate burglar."),
        ("rolando-masferrer", "Rolando Masferrer", r"\bMASFERRER\b", "Cuban exile leader."),
        ("manuel-artime", "Manuel Artime", r"\bARTIME\b", "Bay of Pigs leader."),
        ("antonio-veciana", "Antonio Veciana", r"\bVECIANA\b", "Founder of the anti-Castro group Alpha 66."),
        ("george-de-mohrenschildt", "George de Mohrenschildt", r"\bMOHRENSCHILDT\b", "Oswald's friend in Dallas."),
        ("sylvia-duran", "Sylvia Duran", r"\bDURAN\b", "Cuban consulate employee who dealt with Oswald in Mexico City."),
        ("winston-scott", "Winston Scott", r"\bWINSTON SCOTT\b|\bSCOTT, WINSTON\b", "CIA station chief in Mexico City."),
        ("james-angleton", "James Angleton", r"\bANGLETON\b", "CIA counterintelligence chief."),
        ("richard-helms", "Richard Helms", r"\bHELMS\b", "CIA Director, 1966 to 1973."),
        ("william-harvey", "William Harvey", r"\bWILLIAM HARVEY\b|\bHARVEY, WILLIAM\b|\bWILLIAM K\.? HARVEY\b", "CIA officer who ran operations against Castro."),
        ("desmond-fitzgerald", "Desmond FitzGerald", r"\bFITZGERALD\b", "CIA officer in charge of Cuban operations."),
        ("allen-dulles", "Allen Dulles", r"\bDULLES\b", "CIA Director, later a Warren Commission member."),
        ("clay-shaw", "Clay Shaw", r"\bCLAY SHAW\b|\bSHAW, CLAY\b", "New Orleans businessman tried by Jim Garrison."),
        ("david-ferrie", "David Ferrie", r"\bFERRIE\b", "New Orleans pilot named by Jim Garrison."),
        ("jim-garrison", "Jim Garrison", r"\bGARRISON\b", "New Orleans district attorney who brought the Clay Shaw case."),
        ("carlos-marcello", "Carlos Marcello", r"\bMARCELLO\b", "New Orleans mob boss."),
        ("santo-trafficante", "Santo Trafficante", r"\bTRAFFICANTE\b", "Tampa mob boss."),
        ("sam-giancana", "Sam Giancana", r"\bGIANCANA\b", "Chicago mob boss."),
        ("johnny-roselli", "Johnny Roselli", r"\bROSELLI\b|\bROSSELLI\b", "Mobster recruited in CIA plots against Castro."),
        ("robert-maheu", "Robert Maheu", r"\bMAHEU\b", "Go-between in the CIA and mob plots against Castro."),
        ("rolando-cubela", "Rolando Cubela", r"\bCUBELA\b|\bAMLASH\b", "Cuban official the CIA recruited to kill Castro (code name AMLASH)."),
        ("george-joannides", "George Joannides", r"\bJOANNIDES\b", "CIA officer who ran a Cuban student group Oswald clashed with."),
        ("anne-goodpasture", "Anne Goodpasture", r"\bGOODPASTURE\b", "CIA officer in Mexico City."),
        ("ruth-paine", "Ruth Paine", r"\bRUTH PAINE\b|\bPAINE, RUTH\b", "Marina Oswald's friend, in whose house Oswald kept the rifle."),
        ("mitchell-werbell", "Mitchell WerBell", r"\bWERBELL\b", "Arms dealer and anti-Castro adviser."),
        ("nikolai-leonov", "Nikolai Leonov", r"\bLEONOV\b", "KGB officer in Mexico City."),
        ("oleg-nechiporenko", "Oleg Nechiporenko", r"\bNECHIPORENKO\b", "KGB officer who met Oswald in Mexico City."),
        ("june-cobb", "June Cobb", r"\bJUNE COBB\b|\bCOBB, (?:VIOLA|JUNE)\b", "CIA informant in Mexico City and Cuba."),
        ("elena-garro", "Elena Garro", r"\bGARRO\b", "Mexican writer who said she saw Oswald at a party."),
    ]
    name_urls = []
    names_idx = []
    for slug, nm, pat, who in PEOPLE:
        rx = re.compile(pat)
        hits = [(f, r, c) for f, r, c in finds if f.get("t") and f["b"] >= 1 and rx.search(f["t"].upper())]
        trecs = [r for r in recs if rx.search((r["meta"].get("title") or "").upper())]
        if len(hits) + len(trecs) < 3:
            continue
        hits.sort(key=lambda x: (-x[0]["b"], -x[0]["s"]))
        nrv = sum(1 for f, _, _ in hits if f["k"] == "r")
        nhd = sum(1 for f, _, _ in hits if f["k"] in ("h", "hi"))
        rset = {r["rif"] for _, r, _ in hits} | {r["rif"] for r in trecs}
        rows = []
        for n, (f, r, c) in enumerate(hits[:250], 1):
            rows.append(f'<tr class="go" data-href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 100))}</a>'
                        f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))} · {c["old"]} → {c["new"]}</div></td>'
                        f'<td><span class="chip {kc(f["k"])}">{KIND[f["k"]]}</span></td><td class="hide-xs" style="width:46%"><span class="q {kc(f["k"])}">{E(short(f["t"], 220))}</span></td></tr>')
        trows = "".join(f'<tr class="go" data-href="/r/{r["rif"]}/"><td><a class="t-title" href="/r/{r["rif"]}/">{E(short(title_of(r), 120))}</a><div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))}</div></td>'
                        f'<td class="mono">{r["n"]["r"]:,}</td><td class="mono">{r["n"]["h"]:,}</td></tr>' for r in trecs[:100])
        body = (f'<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <a href="/names/">Names</a> / <span>{E(nm)}</span></p>'
                f'<h1>{E(nm)}</h1><p class="lede">{E(who)} Every passage that names {E(nm)} and changed between two releases of the JFK files.</p></section>'
                f'<div class="band">{nums_html([(len(rset), "records"), (nrv, "passages revealed"), (nhd, "passages hidden again"), (len(trecs), "records with the name in the title")])}</div>'
                + (f'<section class="sect"><div class="sect-h"><h2>Passages that name {E(nm)}</h2><span class="lbl hide-xs">Most important first</span></div>'
                   f'<table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Change</th><th class="hide-xs">Passage</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>' if rows else "")
                + (f'<section class="sect"><div class="sect-h"><h2>Records about {E(nm)}</h2><span class="lbl hide-xs">Name in the record title</span></div>'
                   f'<table class="tbl"><thead><tr><th>Record</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{trows}</tbody></table></section>' if trows else "")
                + '<p class="muted" style="padding-top:24px;max-width:46em">Passages are matched on the name as the text recognition read it, so misspelled scans can be missed and a common surname can match someone else. Check each record.</p>')
        page(f"/name/{slug}/", f"{nm} in the JFK files · {NAME}", body, desc=f"{nm}: {nrv:,} passages revealed and {nhd:,} hidden again across the JFK releases.", active="/collections/")
        name_urls.append(f"/name/{slug}/")
        names_idx.append((slug, nm, who, len(rset), nrv, nhd))
    names_idx.sort(key=lambda x: -(x[4] + x[5]))
    nrows = "".join(f'<tr class="go" data-href="/name/{sl}/"><td><a class="t-title" href="/name/{sl}/">{E(nm)}</a><div class="muted" style="font-size:14px;margin-top:4px">{E(who)}</div></td>'
                    f'<td class="mono">{nr_:,}</td><td class="mono">{rv_:,}</td><td class="mono">{hd_:,}</td></tr>' for sl, nm, who, nr_, rv_, hd_ in names_idx)
    page("/names/", f"Names in the JFK files · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>Names</span></p>
<h1>Names</h1><p class="lede">People who come up again and again in the JFK files, and how often their names came out from under the black bars, or went back under.</p></section>
<table class="tbl"><thead><tr><th>Person</th><th>Records</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{nrows}</tbody></table>""",
         desc="People named in passages that changed between releases of the JFK files.", active="/collections/")
    rel_urls += ["/names/"] + name_urls

    # ---------- topic pages ----------
    TOPICS = [
        ("mexico-city", "Mexico City", r"MEXICO CITY|\bMEXI\b|LIENVOY|LIEMPTY", "Oswald's trip to the Soviet and Cuban embassies in Mexico City, and the CIA station that watched them."),
        ("castro-plots", "Plots against Castro", r"ASSASSINAT\w* (?:OF )?CASTRO|KILL CASTRO|\bAMLASH\b|ZRRIFLE|EXECUTIVE ACTION", "CIA plans to kill Fidel Castro."),
        ("operation-mongoose", "Operation Mongoose", r"MONGOOSE|\bJMWAVE\b|\bWAVE STATION\b", "The covert war against Cuba run from Miami, 1961 to 1963."),
        ("bay-of-pigs", "Bay of Pigs", r"BAY OF PIGS|BRIGADE 2506|\bZAPATA\b", "The failed 1961 invasion of Cuba."),
        ("mafia", "The Mafia", r"\bMAFIA\b|COSA NOSTRA|\bLA COSA\b|ORGANIZED CRIME|\bHOODLUM", "Organized crime figures and their dealings with the CIA."),
        ("kgb", "KGB and Soviet intelligence", r"\bKGB\b|\bGRU\b|DEPARTMENT 13", "Soviet intelligence officers and defectors."),
        ("cuban-exiles", "Cuban exile groups", r"\bDRE\b|ALPHA 66|\bJURE\b|\bMRR\b|\bAMSPELL\b|CUBAN EXILE|\bAMBUD\b", "Anti-Castro groups the CIA funded or watched."),
        ("new-orleans", "New Orleans and the Garrison case", r"NEW ORLEANS|GARRISON", "Oswald's summer of 1963 and Jim Garrison's investigation."),
        ("mail-opening", "Mail opening and surveillance", r"MAIL OPEN|HTLINGUAL|MAIL COVER|WIRETAP|\bTAP\b|SURVEILLANCE", "Programs that read Americans' mail and tapped phones."),
        ("cryptonyms", "CIA code names", r"\b(?:KUBARK|ODENVY|ODYOKE|ODACID|ODOATH|PBRUMEN|PBPRIME|LNERGO|ZRRIFLE|JMWAVE|LIENVOY|LIEMPTY|LIRING|LITAMIL|LIOOZE|LIONION|LICOOKY|LITEMPO|LIERODE|LIFEAT|AMLASH|AMSPELL|AMBUD|AMWORLD|AMTRUNK|AMOT|AMCARBON|AMMUG|AMBIDDY|AMCLEVE|AMHALF|QKENCHANT|QJWIN|KUDESK|KUJUMP|DYVOUR|HTLINGUAL|GPFLOOR|SMOTH|WUBRINY|ZRCLIP|JMZIP|JMATE|KMSTONE)\b", "Passages that show CIA cryptonyms, the code words for people, programs and places."),
        ("informants", "Informants and sources", r"INFORMANT|\bSOURCE\b|\bASSET\b|\bPOA\b|\bOA\b", "Passages naming or describing confidential sources."),
        ("vietnam", "Vietnam", r"VIETNAM|SAIGON|\bDIEM\b", "The Vietnam war and the 1963 coup against Diem."),
    ]
    topic_urls = []
    topics_idx = []
    for slug, nm, pat, who in TOPICS:
        rx = re.compile(pat)
        hits = [(f, r, c) for f, r, c in finds if f.get("t") and f["b"] >= 1 and rx.search(f["t"].upper())]
        trecs = [r for r in recs if rx.search((r["meta"].get("title") or "").upper())]
        if len(hits) + len(trecs) < 3:
            continue
        hits.sort(key=lambda x: (-x[0]["b"], -x[0]["s"]))
        nrv = sum(1 for f, _, _ in hits if f["k"] == "r")
        nhd = sum(1 for f, _, _ in hits if f["k"] in ("h", "hi"))
        rset = {r["rif"] for _, r, _ in hits} | {r["rif"] for r in trecs}
        rows = []
        for n, (f, r, c) in enumerate(hits[:250], 1):
            rows.append(f'<tr class="go" data-href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 100))}</a>'
                        f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))} · {c["old"]} → {c["new"]}</div></td>'
                        f'<td><span class="chip {kc(f["k"])}">{KIND[f["k"]]}</span></td><td class="hide-xs" style="width:46%"><span class="q {kc(f["k"])}">{E(short(f["t"], 220))}</span></td></tr>')
        trows = "".join(f'<tr class="go" data-href="/r/{r["rif"]}/"><td><a class="t-title" href="/r/{r["rif"]}/">{E(short(title_of(r), 120))}</a><div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))}</div></td>'
                        f'<td class="mono">{r["n"]["r"]:,}</td><td class="mono">{r["n"]["h"]:,}</td></tr>' for r in trecs[:100])
        body = (f'<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <a href="/topics/">Topics</a> / <span>{E(nm)}</span></p>'
                f'<h1>{E(nm)}</h1><p class="lede">{E(who)} Every passage on this topic that changed between two releases of the JFK files.</p></section>'
                f'<div class="band">{nums_html([(len(rset), "records"), (nrv, "passages revealed"), (nhd, "passages hidden again"), (len(trecs), "records with it in the title")])}</div>'
                + (f'<section class="sect"><div class="sect-h"><h2>Passages</h2><span class="lbl hide-xs">Most important first</span></div>'
                   f'<table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Change</th><th class="hide-xs">Passage</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>' if rows else "")
                + (f'<section class="sect"><div class="sect-h"><h2>Records about this</h2><span class="lbl hide-xs">Topic in the record title</span></div>'
                   f'<table class="tbl"><thead><tr><th>Record</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{trows}</tbody></table></section>' if trows else "")
                + '<p class="muted" style="padding-top:24px;max-width:46em">Passages are matched on key words as the text recognition read them, so some are missed and a few match by accident. Check each record.</p>')
        page(f"/topic/{slug}/", f"{nm} in the JFK files · {NAME}", body, desc=f"{nm}: {nrv:,} passages revealed and {nhd:,} hidden again across the JFK releases.", active="/collections/")
        topic_urls.append(f"/topic/{slug}/")
        topics_idx.append((slug, nm, who, len(rset), nrv, nhd))
    topics_idx.sort(key=lambda x: -(x[4] + x[5]))
    nrows = "".join(f'<tr class="go" data-href="/topic/{sl}/"><td><a class="t-title" href="/topic/{sl}/">{E(nm)}</a><div class="muted" style="font-size:14px;margin-top:4px">{E(who)}</div></td>'
                    f'<td class="mono">{nr_:,}</td><td class="mono">{rv_:,}</td><td class="mono">{hd_:,}</td></tr>' for sl, nm, who, nr_, rv_, hd_ in topics_idx)
    page("/topics/", f"Topics in the JFK files · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>Topics</span></p>
<h1>Topics</h1><p class="lede">Subjects that run through the JFK files, and how many passages about each came out from under the black bars, or went back under.</p></section>
<table class="tbl"><thead><tr><th>Topic</th><th>Records</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{nrows}</tbody></table>""",
         desc="Subjects of passages that changed between releases of the JFK files.", active="/collections/")
    rel_urls += ["/topics/"] + topic_urls

    # ---------- round trips: shown, covered again, then shown again ----------
    def _nz(t):
        return re.sub(r"[^A-Z0-9]", "", (t or "").upper())
    trips = {}
    for r in recs:
        for c in r["comps"]:
            for f in c["findings"]:
                k = _nz(f.get("t"))
                if f["k"] != "h" or len(k) < 12:
                    continue
                back = None
                for c2 in sorted(r["comps"], key=lambda x: x["new"]):
                    if c2["old"] >= c["new"] and any(g["k"] == "r" and k[:30] in _nz(g.get("t")) for g in c2["findings"]):
                        back = c2
                        break
                if back:
                    trips.setdefault(r["rif"], (r, []))[1].append((f, c, back))
    trip_list = sorted(trips.values(), key=lambda x: (-max(f["b"] for f, _, _ in x[1]), -len(x[1])))
    n_trip = sum(len(v) for _, v in trip_list)
    trows = []
    for n, (r, items) in enumerate(trip_list, 1):
        items.sort(key=lambda x: (-x[0]["b"], -len(x[0]["t"])))
        f, c, back = items[0]
        trows.append(f'<tr class="go" data-href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 100))}</a>'
                     f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))}</div></td>'
                     f'<td class="mono" style="font-size:13px"><a href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{c["old"]}</a> shown<br><a href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{c["new"]}</a> covered<br><a href="/r/{r["rif"]}/#{back["old"]}-{back["new"]}">{back["new"]}</a> shown</td>'
                     f'<td class="mono hide-xs">{len(items)}</td><td class="hide-xs" style="width:42%"><span class="q h">{E(short(f["t"], 200))}</span></td></tr>')
    page("/round-trips/", f"Shown, covered, shown again · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>Round trips</span></p>
<h1>Shown, covered, shown again</h1><p class="lede">Passages that could be read in one release, were blacked out in the next, and came back in a later one. The same words went under the bar and out again.</p></section>
<div class="band">{nums_html([(len(trip_list), "records"), (n_trip, "passages that made the round trip")])}</div>
<table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Releases</th><th class="hide-xs">Passages</th><th class="hide-xs">The passage</th></tr></thead><tbody>{"".join(trows)}</tbody></table>
<p class="muted" style="padding-top:24px;max-width:46em">Matched on the first words of each passage as the text recognition read them. A few may be scan differences rather than a real cover and uncover. Open the record to compare the pages.</p>""",
         desc=f"{n_trip:,} passages in the JFK files were shown, covered again, then shown again.", active="/hidden/")
    rel_urls.append("/round-trips/")

    # ---------- file-number pages: CIA 201 files and FBI case files ----------
    FBI_CLASS = {"92": "Organized crime (anti-racketeering)", "62": "Miscellaneous and administrative", "105": "Foreign counterintelligence",
                 "100": "Domestic security", "97": "Foreign agents registration", "44": "Civil rights", "29": "Bank fraud", "87": "Interstate stolen property",
                 "52": "Theft of government property", "166": "Interstate travel in aid of racketeering", "201": "CIA personality file"}
    FILE_KNOWN = {"201-289248": "Lee Harvey Oswald (CIA personality file)", "105-82555": "Lee Harvey Oswald (FBI headquarters file)",
                  "62-109060": "The JFK assassination (FBI headquarters file)", "44-24016": "Jack Ruby (FBI headquarters file)",
                  "62-116395": "Senate Church Committee (FBI file)", "62-117290": "House Select Committee on Assassinations (FBI file)"}
    fgrp = {}
    for r in recs:
        m = re.match(r"\s*(\d{2,3}-\d{3,7})\b", r["meta"].get("file") or "")
        if m:
            fgrp.setdefault(m.group(1), []).append(r)
    file_urls, fidx = [], []
    for fn, frs in sorted(fgrp.items(), key=lambda x: -len(x[1])):
        if len(frs) < 5:
            continue
        cls = FBI_CLASS.get(fn.split("-")[0], "")
        who = FILE_KNOWN.get(fn, "")
        ff = [(f, r, c) for r in frs for c in r["comps"] for f in c["findings"] if f["b"] >= 1 and f.get("t")]
        ff.sort(key=lambda x: (-x[0]["b"], -x[0]["s"]))
        nrv = sum(1 for f, _, _ in ff if f["k"] == "r")
        nhd = sum(1 for f, _, _ in ff if f["k"] in ("h", "hi"))
        rows = "".join(f'<tr class="go" data-href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}"><td><a class="t-title" href="/r/{r["rif"]}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 100))}</a>'
                       f'<div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {c["old"]} → {c["new"]}</div></td>'
                       f'<td><span class="chip {kc(f["k"])}">{KIND[f["k"]]}</span></td><td class="hide-xs" style="width:46%"><span class="q {kc(f["k"])}">{E(short(f["t"], 220))}</span></td></tr>' for f, r, c in ff[:200])
        rrows = "".join(f'<tr class="go" data-href="/r/{r["rif"]}/"><td><a class="t-title" href="/r/{r["rif"]}/">{E(short(title_of(r), 110))}</a><div class="mono muted" translate="no" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(r["meta"].get("date") or "")}</div></td>'
                        f'<td class="mono">{r["n"]["r"]:,}</td><td class="mono">{r["n"]["h"]:,}</td></tr>' for r in sorted(frs, key=lambda r: -(r["n"]["r"] + r["n"]["h"]))[:300])
        head = who or (cls + " file" if cls else "Case file")
        ag = agency(frs[0]["meta"])
        body = (f'<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <a href="/files/">File numbers</a> / <span>{fn}</span></p>'
                f'<h1 class="mono">{fn}</h1><p class="lede">{E(head)}. {E(ag)} file{f", class {fn.split(chr(45))[0]}: {E(cls.lower())}" if cls and fn[:3] != "201" else ""}. Every record filed under this number, and what changed in it.</p></section>'
                f'<div class="band">{nums_html([(len(frs), "records in the file"), (sum(1 for r in frs if r["n"]["r"] + r["n"]["h"]), "records that changed"), (nrv, "passages revealed"), (nhd, "passages hidden again")])}</div>'
                + (f'<section class="sect"><div class="sect-h"><h2>Changes in this file</h2><span class="lbl hide-xs">Most important first</span></div><table class="tbl"><thead><tr><th>Record</th><th>Change</th><th class="hide-xs">Passage</th></tr></thead><tbody>{rows}</tbody></table></section>' if rows else "")
                + f'<section class="sect"><div class="sect-h"><h2>Records in this file</h2></div><table class="tbl"><thead><tr><th>Record</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{rrows}</tbody></table></section>')
        page(f"/file/{fn}/", f"File {fn} in the JFK files · {NAME}", body, desc=f"{head}: {len(frs)} records, {nrv:,} passages revealed.", active="/collections/")
        file_urls.append(f"/file/{fn}/")
        fidx.append((fn, head, ag, len(frs), nrv, nhd))
    frow = "".join(f'<tr class="go" data-href="/file/{fn}/"><td><a class="t-title mono" href="/file/{fn}/">{fn}</a><div class="muted" style="font-size:14px;margin-top:4px">{E(hd_)} · {E(ag_)}</div></td>'
                   f'<td class="mono">{n_:,}</td><td class="mono">{rv_:,}</td><td class="mono">{hh_:,}</td></tr>' for fn, hd_, ag_, n_, rv_, hh_ in fidx)
    page("/files/", f"File numbers in the JFK files · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>File numbers</span></p>
<h1>File numbers</h1><p class="lede">Agencies file records under case numbers: a CIA 201 file for a person, an FBI file for a case. These are the files with five or more records in the collection.</p></section>
<table class="tbl"><thead><tr><th>File</th><th>Records</th><th>Revealed</th><th>Hidden again</th></tr></thead><tbody>{frow}</tbody></table>""",
         desc="CIA and FBI case files in the JFK collection, and what changed in each.", active="/collections/")
    rel_urls += ["/files/"] + file_urls

    # ---------- timeline: when the records were written ----------
    def _yr(r):
        m = re.search(r"(19[3-9]\d|20[0-2]\d)", r["meta"].get("date") or "")
        return int(m.group(1)) if m else None
    yrev, yrec = {}, {}
    for r in recs:
        y = _yr(r)
        if y:
            yrec[y] = yrec.get(y, 0) + 1
    for f, r, c in reveals:
        y = _yr(r)
        if y:
            yrev[y] = yrev.get(y, 0) + 1
    tl = []
    for d in range(1940, 2020, 10):
        ys = [y for y in range(d, d + 10)]
        nrec = sum(yrec.get(y, 0) for y in ys)
        if nrec < 20:
            continue
        ymax = max([yrev.get(y, 0) for y in ys] + [1])
        bars = '<div class="bars">' + "".join(
            f'<div class="r"><div><b>{y}</b> <span class="mu">{yrec.get(y, 0):,} record{"" if yrec.get(y, 0) == 1 else "s"}</span></div><div class="t"><i style="width:{100 * yrev.get(y, 0) / ymax:.2f}%"></i></div><div class="n">{yrev.get(y, 0):,}</div></div>'
            for y in ys if yrec.get(y)) + "</div>"
        seen_, top = set(), []
        for f, r, c in reveals:
            if _yr(r) in ys and r["rif"] not in seen_:
                seen_.add(r["rif"])
                top.append((f, r, c))
            if len(top) == 8:
                break
        tl.append(f'<section class="sect" id="d{d}"><div class="sect-h"><h2>The {d}s</h2><span class="lbl hide-xs">{nrec:,} records written</span></div>'
                  f'<p class="muted" style="margin-bottom:16px">Notable and major passages revealed, by the year the record was written.</p>{bars}'
                  + (f'<table class="tbl" style="margin-top:28px">{head_row}<tbody>{reveal_rows(top)}</tbody></table>' if top else "") + "</section>")
    jump = " ".join(f'<a class="btn" href="#d{d}">{d}s</a>' for d in range(1940, 2020, 10) if f'id="d{d}"' in "".join(tl))
    page("/timeline/", f"Timeline · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>Timeline</span></p>
<h1>Timeline</h1><p class="lede">The JFK files sorted by when each record was written, from the Second World War to the 1990s review board, with the biggest reveals from each decade.</p><div class="acts">{jump}</div></section>
{"".join(tl)}""", desc="What the JFK releases revealed, decade by decade, by the year each record was written.", active="/collections/")
    rel_urls.append("/timeline/")

    # ---------- browse ----------
    bw = f"""<section class="sect"><div class="sect-h" style="border-bottom:0"><div><div class="lbl" style="margin-bottom:14px">Every record with a change</div><div class="h1">Browse</div></div><span class="lbl plain" id="bcount" aria-live="polite"></span></div>
<div class="filters" id="browse"><input id="bq" placeholder="Filter by words in the title, agency or passage" aria-label="Filter">
<select id="bag" aria-label="Agency"><option value="">All agencies</option></select>
<select id="brel" aria-label="Releases"><option value="">All releases</option></select>
<select id="bband" aria-label="Importance"><option value="">Any importance</option><option value="2">Notable or major</option><option value="3">Major only</option></select></div>
<table class="tbl"><thead><tr><th>Record</th><th class="hide-s">Agency</th><th class="hide-xs">Date</th><th class="hide-s">Releases compared</th><th>Top change</th><th class="hide-xs">Strongest passage</th></tr></thead><tbody id="btbody"></tbody></table>
<div class="pager"><button class="btn ghost" id="bmore" hidden>Show more</button></div></section>"""
    page("/browse/", f"Browse · {NAME}", bw, active="/browse/")

    # ---------- search ----------
    sr = f"""<section class="cta" style="padding-bottom:var(--pad)"><div class="lbl" style="margin-bottom:18px">Names, places, agencies, record numbers</div><div class="display up" style="font-size:clamp(44px,8vw,128px)">Search</div>
<div class="searchbar" id="search"><input id="sq" placeholder="e.g. Oswald, Mexico City, 104-10012-10024" aria-label="Search" autofocus><span class="btn" aria-hidden="true">Search</span></div></section>
<section class="sect" id="sres" aria-live="polite"></section><section class="sect" id="sft" aria-live="polite"></section>"""
    page("/search/", f"Search · {NAME}", sr)

    # ---------- how it works ----------
    def step(n, title, body, art, flip=False):
        txt = f'<div class="hstep-t"><span class="num">{n}</span><h2>{title}</h2>{body}</div>'
        ill = f'<div class="hstep-i">{art}</div>'
        return f'<section class="hstep{" flip" if flip else ""}">{txt}{ill}</section>'
    hw = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Method and limits</div><div class="h1">How it works</div>
<p class="lead" style="margin-top:18px">Governments often release the same record more than once, with different parts blacked out each time. {E(NAME)} lines up the versions and shows exactly what changed.</p></div>
<div class="stat dark"><span class="lbl">Pages lined up so far</span><b data-count="{totals['pages']}">{totals['pages']:,}</b></div></section>
""" + step("01", "Collect every release", "<p>We download each version of each record from the official release lists. In the JFK collection, a record can appear in up to six releases between 2017 and 2025, with fewer black boxes each time.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true">
<g font-family="Geist Mono,monospace" font-size="12">
<g transform="translate(20,40)"><rect width="90" height="120" fill="#fff" stroke="#0F172A"/><rect x="12" y="18" width="66" height="8" fill="#0F172A"/><rect x="12" y="34" width="50" height="8" fill="#0F172A"/><rect x="12" y="50" width="66" height="8" fill="#0F172A"/><rect x="12" y="66" width="40" height="8" fill="#0F172A"/><rect x="12" y="82" width="60" height="8" fill="#0F172A"/><text x="0" y="145">2017</text></g>
<g transform="translate(120,40)"><rect width="90" height="120" fill="#fff" stroke="#0F172A"/><rect x="12" y="18" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="34" width="50" height="8" fill="#0F172A"/><rect x="12" y="50" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="66" width="40" height="8" fill="#0F172A"/><rect x="12" y="82" width="60" height="8" fill="#0F172A"/><text x="0" y="145">2018</text></g>
<g transform="translate(220,40)"><rect width="90" height="120" fill="#fff" stroke="#0F172A"/><rect x="12" y="18" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="34" width="50" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="50" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="66" width="40" height="8" fill="#FDBA74" stroke="#0F172A"/><rect x="12" y="82" width="60" height="8" fill="#0F172A"/><text x="0" y="145">2022</text></g>
<g transform="translate(320,40)"><rect width="90" height="120" fill="#fff" stroke="#0F172A"/><rect x="12" y="18" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="34" width="50" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="50" width="66" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="66" width="40" height="8" fill="#A7F3D0" stroke="#0F172A"/><rect x="12" y="82" width="60" height="8" fill="#A7F3D0" stroke="#0F172A"/><text x="0" y="145">2025</text></g>
<path d="M20 225H410" stroke="#0F172A"/><g fill="#0F172A"><rect x="16" y="221" width="8" height="8"/><rect x="116" y="221" width="8" height="8"/><rect x="216" y="221" width="8" height="8"/><rect x="316" y="221" width="8" height="8"/><rect x="402" y="221" width="8" height="8"/></g>
<text x="20" y="250">ONE RECORD, FOUR RELEASES</text></g></svg>""") + step("02", "Line up the pages", "<p>Old scans are shifted, tilted or scaled differently. We match each old page to its new page and line it up using hundreds of landmarks on the page. Then we check how much of the ink lands in the same place.</p><p>Pages that line up badly are left out rather than guessed. So far 90% of page pairs line up at 98% or better.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<g transform="translate(40,30) rotate(-4)"><rect width="140" height="180" fill="#fff" stroke="#55606E" stroke-dasharray="4 3"/><rect x="16" y="24" width="100" height="8" fill="#55606E"/><rect x="16" y="44" width="80" height="8" fill="#55606E"/><rect x="16" y="64" width="108" height="8" fill="#55606E"/><rect x="16" y="84" width="60" height="8" fill="#55606E"/></g>
<text x="40" y="240">OLD SCAN: SHIFTED, TILTED</text>
<path d="M200 120h40" stroke="#0F172A" stroke-width="1.5"/><path d="M234 114l8 6-8 6" fill="none" stroke="#0F172A" stroke-width="1.5"/>
<g transform="translate(260,30)"><rect width="140" height="180" fill="#fff" stroke="#0F172A"/><rect x="16" y="24" width="100" height="8" fill="#0F172A"/><rect x="16" y="44" width="80" height="8" fill="#0F172A"/><rect x="16" y="64" width="108" height="8" fill="#0F172A"/><rect x="16" y="84" width="60" height="8" fill="#0F172A"/>
<g stroke="#047857" stroke-width="1.5"><circle cx="16" cy="24" r="4" fill="#A7F3D0"/><circle cx="116" cy="28" r="4" fill="#A7F3D0"/><circle cx="124" cy="68" r="4" fill="#A7F3D0"/><circle cx="76" cy="88" r="4" fill="#A7F3D0"/></g></g>
<text x="260" y="240">LINED UP</text></g></svg>""", True) + step("03", "Find what changed", "<p>With the pages on top of each other, we look for places where a black or white box came off and text appeared (green), or where readable text was covered (orange). Then we read just those areas with text recognition.</p><p>On every record page you can click a box to read its text, or drag across the page to wipe between the two releases.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<g transform="translate(20,30)"><rect width="180" height="180" fill="#fff" stroke="#0F172A"/><rect x="16" y="24" width="148" height="8" fill="#0F172A"/><rect x="16" y="44" width="148" height="22" fill="#0F172A"/><rect x="16" y="76" width="120" height="8" fill="#0F172A"/><rect x="16" y="96" width="148" height="8" fill="#0F172A"/><rect x="16" y="116" width="90" height="8" fill="#0F172A"/></g>
<text x="20" y="240">OLDER RELEASE</text>
<g transform="translate(220,30)"><rect width="180" height="180" fill="#fff" stroke="#0F172A"/><rect x="16" y="24" width="148" height="8" fill="#0F172A"/>
<rect x="12" y="40" width="156" height="30" fill="#A7F3D0" stroke="#047857"/><text x="20" y="53" font-size="10">KOSTIKOV, BORN 17 MARCH</text><text x="20" y="65" font-size="10">SERVED IN MEXICO CITY</text>
<rect x="16" y="76" width="120" height="8" fill="#0F172A"/><rect x="12" y="92" width="156" height="16" fill="#FDBA74" stroke="#9A3412"/><rect x="16" y="116" width="90" height="8" fill="#0F172A"/></g>
<text x="220" y="240">NEWER RELEASE: WHAT CHANGED</text></g></svg>""") + step("04", "Rate what matters", "<p>Every change gets an importance score. Names, file numbers, agencies and long passages score higher. Release stamps, page numbers and other markings are filtered out.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<rect x="20" y="30" width="380" height="54" fill="#0F172A"/><text x="34" y="52" fill="#fff">MAJOR</text><text x="34" y="72" fill="#A7F3D0" font-family="Geist,sans-serif" font-size="14">Names, file numbers, agencies, long passages</text>
<rect x="20" y="96" width="290" height="54" fill="#A7F3D0" stroke="#0F172A"/><text x="34" y="118">NOTABLE</text><text x="34" y="138" font-family="Geist,sans-serif" font-size="14">Real text, shorter or less certain</text>
<rect x="20" y="162" width="180" height="54" fill="#fff" stroke="#0F172A"/><text x="34" y="184">MINOR</text><text x="34" y="204" font-family="Geist,sans-serif" font-size="14">Fragments, single words</text>
<rect x="220" y="162" width="180" height="54" fill="#fff" stroke="#55606E" stroke-dasharray="4 3"/><text x="234" y="184" fill="#55606E">FILTERED OUT</text><text x="234" y="204" fill="#55606E" font-family="Geist,sans-serif" font-size="14">Stamps, page numbers</text>
<text x="20" y="246">EVERY CHANGE GETS A SCORE</text></g></svg>""", True) + f"""
{rel_section}
<section class="prose">
<h2>Plain-word notes</h2>
<p>For the most important records, Claude (an AI model made by Anthropic) writes a short note from the changed passages only. These notes can be wrong when the scan is hard to read, so check them against the page.</p>
<h2>Limits</h2>
<ul><li>Text recognition on old typewritten scans misreads letters. Quotes on this site are machine-read; the page image is the source of truth.</li>
<li>"Hidden again" sometimes catches scan differences rather than a real new redaction. Drag across the page to check.</li>
<li>Handwriting, signatures and pictures are shown as areas, without text.</li>
<li>A few records were posted under the same number but are different documents. Those are flagged on the record page.</li></ul>
<h2>Updates and new collections</h2><p>The comparison runs every night and picks up any new release. The JFK files are the first collection; more are being added.</p>
</section>"""
    page("/how/", f"Method · {NAME}", hw, active="/how/")

    # ---------- record pages ----------
    for r in recs:
        m = r["meta"]
        rel_set = sorted({c["old"] for c in r["comps"]} | {c["new"] for c in r["comps"]}, key=lambda x: records._rel_rank(x))
        wh = m.get("withheld", {})
        rel_chips = "".join(f'<span class="chip">{x}{(" · " + E(wh[x])) if wh.get(x) else ""}</span>' for x in rel_set)
        cells = [("Record number", r["rif"]), ("Agency", agency(m)), ("Document date", nice_date(m.get("date", ""))), ("Type", (m.get("type") or "").title()),
                 ("From", m.get("from", "")), ("To", m.get("to", "")), ("File number", m.get("file", "")), ("Released in", None)]
        meta_html = "".join(f'<div><div class="lbl">{l}</div><div class="v">{E(v) if v is not None else "<div class=chips>" + rel_chips + "</div>"}</div></div>'
                            for l, v in cells if v is None or v)
        tabs = "".join(f'<button data-key="{c["key"]}" aria-selected="false"><span class="lbl">{c["old"]} → {c["new"]}</span>'
                       f'<small>{c["n"]["r"]} revealed{(", " + str(c["n"]["h"]) + " hidden again") if c["n"]["h"] else ""}</small></button>' for c in r["comps"])
        topc = next(c for c in r["comps"] if c["key"] == r["topcomp"])
        s = topc.get("summary")
        static_list = "".join(f'<li><b>{KIND[f["k"]]}</b>, page {f["p"] + 1}, {BAND[f["b"]].lower()}: {E(short(find_text(f), 200))}</li>' for f in topc["findings"][:25])
        data = {"rif": r["rif"], "topcomp": r["topcomp"], "comps": [
            {k: c[k] for k in ("key", "old", "new", "old_url", "new_url", "different", "findings", "img", "summary", "labels")} for c in r["comps"]]}
        desc = (s or {}).get("headline") or f'{topc["n"]["r"]} passages revealed between the {topc["old"]} and {topc["new"]} releases. {short(find_text(r["top"]), 120)}'
        ncomp = len(r["comps"])
        rline = f'{r["n"]["r"]:,} passage{"s" if r["n"]["r"] != 1 else ""} revealed' + (f', {r["n"]["h"]:,} hidden again' if r["n"]["h"] else "") + f' across {ncomp} comparison{"s" if ncomp != 1 else ""} of {len(rel_set)} releases.'
        ag = agency(m)
        body = f"""<div class="w"><section class="rhead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a>{f' / <a href="/agency/{aslug(agname(m))}/">{E(ag)}</a>' if ag and agname(m) in ag_set else (f' / <span>{E(ag)}</span>' if ag else '')} / <span>{r["rif"]}</span></p>
<div class="rhg"><h1>{E(title_of(r))}</h1><div><p class="rsum">{rline}</p><div class="rh-chips"><span class="chip b{r['band']}">{BAND[r['band']]}</span>{''.join(f'<a class="tag" href="/search/?q={urllib.parse.quote_plus(t)}">{E(t)}</a>' for t in tags_of(r))}</div></div></div></section>
<nav class="tabs" aria-label="Comparisons">{tabs}</nav><section class="note" id="note" hidden></section></div>
<section class="work" id="work"><noscript><div class="prose"><p>Changes between {topc["old"]} and {topc["new"]}:</p><ul>{static_list}</ul></div></noscript></section>
<div class="w recfoot"><details class="more"><summary>Record details</summary><section class="meta">{meta_html}</section></details><section class="links" id="links"></section></div>
<script type="application/json" id="rec-data">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>"""
        page(f"/r/{r['rif']}/", f"{short(title_of(r), 70)} · {r['rif']} · {NAME}", body, desc=short(desc, 200), full=True)

    # ---------- other collections: /c/<slug>/ and /c/<slug>/r/<doc>/ ----------
    extra_urls = []
    for slug, X in EXTRA.items():
        c, cfg = X["coll"], X["cfg"]
        vers = sorted(cfg["versions"], key=lambda v: v.get("date", ""))
        vname = {v["id"]: v.get("short") or v.get("label") or v["id"] for v in vers}
        tot = X["totals"]
        have = {(d["doc"], cm["key"]): cm for d in X["docs"] for cm in d["comps"]}
        dtitle = {d["id"]: d.get("title", d["id"]) for d in cfg.get("documents", [])}
        base = f"/c/{slug}/"
        subnav = f'<nav class="sub" aria-label="Collection"><a href="/collections/">← All collections</a><a class="on" href="{base}" aria-current="page">Overview</a></nav>'
        if X["docs"]:
            st = [("Versions compared", len({x for d in X["docs"] for cm in d["comps"] for x in (cm["old"], cm["new"])}), ""),
                  ("Comparisons", tot["pairs"], ""), ("Passages revealed", tot["revealed"], "mint"), ("Hidden again", tot["hidden"], "coral")]
            if X["docinfo"] is not None:       # many documents: lead with what was covered again
                st = [("Hidden again", tot["hidden"], "coral"), ("Passages revealed", tot["revealed"], "mint"),
                      ("Documents compared", len(X["docs"]), ""), ("Comparisons", tot["pairs"], "")]
            stats_html = '<div class="band">' + nums_html([(v, l[0] + l[1:].lower()) for l, v, cls in st]) + "</div>"
        else:
            stats_html = '<section class="prose"><p><b>Data is coming.</b> This collection is set up, but its comparisons have not finished running yet. Check back after the first run.</p></section>'
        vrows = "".join(
            f'<tr><td class="mono">{E(v["date"])}</td><td><b>{E(v.get("label", v["id"]))}</b><div class="muted" style="font-size:13px;margin-top:4px">{E(v.get("description", ""))}</div></td>'
            f'<td class="hide-xs">{E(v.get("released_by", ""))}</td><td class="mono hide-xs">{E(X["vinfo"].get(v["id"], {}).get("pages", ""))}</td></tr>' for v in vers)
        vtl = ('<div class="track">' + "<b></b>".join('<i class="f"></i>' for _ in vers) + '</div><div class="yrs">' +
               "".join(f"<span>{E(v['date'])}</span>" for v in vers) + "</div>") if vers else ""
        crow = []
        for cm in cfg.get("comparisons", []):
            key = f"{cm['doc']}__{cm['old']}__{cm['new']}"
            h = have.get((cm["doc"], key))
            lab = f'{E(vname.get(cm["old"], cm["old"]))} → {E(vname.get(cm["new"], cm["new"]))}'
            if h and h["findings"]:
                href = f'{base}r/{cm["doc"]}/#{cm["old"]}-{cm["new"]}'
                crow.append(f'<tr class="go" data-href="{href}"><td><a class="t-title" href="{href}">{lab}</a><div class="muted" style="font-size:13px;margin-top:4px">{E(short(dtitle.get(cm["doc"], cm["doc"]), 90))}</div></td>'
                            f'<td class="mono">{h["n"]["r"]:,}</td><td class="mono">{h["n"]["h"]:,}</td><td class="mono hide-xs">{h.get("pages_old") or ""} → {h.get("pages_new") or ""}</td></tr>')
            else:
                why = "No differences found" if h else "Not run yet"
                crow.append(f'<tr><td>{lab}<div class="muted" style="font-size:13px;margin-top:4px">{why}</div></td><td class="mono">{"0" if h else "—"}</td><td class="mono">{"0" if h else "—"}</td><td class="mono hide-xs">{(str(h.get("pages_old") or "") + " → " + str(h.get("pages_new") or "")) if h else ""}</td></tr>')
        errs = records.load_json(os.path.join(ROOT, "results", slug, "versions.json"), {}).get("errors", {})
        errnote = (f'<p class="muted" style="margin-top:14px">Could not download: {E(", ".join(sorted(errs)))}. Comparisons that need them were skipped.</p>' if errs else "")
        if X["docinfo"] is not None:
            drows = []
            for efta, info in sorted(X["docinfo"].items()):
                dd = next((d for d in X["docs"] if d["doc"] == efta), None)
                comps_d = [cm for cm in dd["comps"] if cm["findings"]] if dd else []
                nr, nh = sum(cm["n"]["r"] for cm in comps_d), sum(cm["n"]["h"] for cm in comps_d)
                kept = info.get("kept") or []
                ds = (cfg.get("folder_label", "Data Set {}").format(info["dataset"])) if info.get("dataset") else "unknown"
                span = f'{kept[0]} → {kept[-1]}' if len(kept) > 1 else ""
                if comps_d:
                    href = f"{base}r/{efta}/"
                    drows.append((nh, nr, f'<tr class="go" data-href="{href}"><td><a class="t-title" href="{href}">{E(efta)}</a><div class="muted" style="font-size:13px;margin-top:4px">{E(span)}</div></td>'
                                  f'<td class="mono hide-xs">{E(ds)}</td><td class="mono">{nh:,}</td><td class="mono">{nr:,}</td><td class="mono hide-xs">{len(kept)}</td></tr>'))
                else:
                    why = info.get("skipped") or ("No visible differences" if dd else "Not run yet")
                    drows.append((-1, 0, f'<tr><td>{E(efta)}<div class="muted" style="font-size:13px;margin-top:4px">{E(short(why, 110))}</div></td>'
                                  f'<td class="mono hide-xs">{E(ds)}</td><td class="mono">0</td><td class="mono">0</td><td class="mono hide-xs">{len(kept)}</td></tr>'))
            drows.sort(key=lambda t: (-t[0], -t[1]))
            main_html = ('''<section class="sect"><div class="sect-h"><h2>Documents</h2><span class="lbl hide-xs">Most hidden again first</span></div>
''' + (f'<p class="muted" style="max-width:46em;margin-bottom:18px">{E(cfg["doc_note"])}</p>' if cfg.get("doc_note") else '''<p class="muted" style="max-width:46em;margin-bottom:18px">The Department of Justice re-posted these files with new redactions and published no change log. Each file's earliest archived copy is compared with its latest copy. Older copies come from Internet Archive captures of the same justice.gov address, so the date shown is when the archive saw the file, not when the DOJ posted it.</p>''') + '''
<table class="tbl"><thead><tr><th>Document</th><th class="hide-xs">Folder</th><th>Hidden again</th><th>Revealed</th><th class="hide-xs">Versions</th></tr></thead><tbody>''' + "".join(t[2] for t in drows) + "</tbody></table></section>")
        else:
            main_html = f'''<section class="sect"><div class="sect-h"><h2>Versions</h2><span class="lbl hide-xs">Oldest first</span></div>{vtl}
<table class="tbl"><thead><tr><th>Date</th><th>Version</th><th class="hide-xs">Released by</th><th class="hide-xs">Pages</th></tr></thead><tbody>{vrows}</tbody></table></section>
<section class="sect"><div class="sect-h"><h2>Comparisons</h2><span class="lbl hide-xs">Older version → newer version</span></div>
<table class="tbl"><thead><tr><th>Compared</th><th>Revealed</th><th>Hidden again</th><th class="hide-xs">Pages</th></tr></thead><tbody>{"".join(crow)}</tbody></table>{errnote}</section>'''
        page(base, f"{c['name']} · {NAME}", f"""<section class="phead"><p class="crumbs"><a href="/collections/">Collections</a> / <span>{E(c['publisher'])}</span></p>
<h1>{E(c['name'])}</h1><p class="lede">{E(c['description'])}</p></section>
{stats_html}
{main_html}""",
             desc=short(c["description"], 200), active="/collections/")
        extra_urls.append(base)
        for d in X["docs"]:
            comps = [cm for cm in d["comps"] if cm["findings"]]
            if not comps:
                continue
            dvers = vers
            if X["docinfo"] is not None:       # per-document versions: Internet Archive captures and the live DOJ file
                inf = X["docinfo"].get(d["doc"], {})
                dvers = [{"id": v["id"], "date": v["date"],
                          "short": v["label"] if v.get("url") else ("Internet Archive" if v["kind"] == "wayback" else "DOJ live file"),
                          "sources": [{"urls": [v.get("url") or (f'https://web.archive.org/web/{v["timestamp"]}id_/{inf["url"]}' if v["kind"] == "wayback" else inf["url"])]}]}
                         for v in inf.get("versions", [])]
                dtitle[d["doc"]] = (f'{d["doc"]}: {short(meta[d["doc"]].get("title", ""), 90)}' if d["doc"] in meta else d["doc"]) if cfg.get("folder_label") else (f'{d["doc"]} (Data Set {inf["dataset"]})' if inf.get("dataset") else d["doc"])
            for cm in comps:
                for side, vid in (("old_url", cm["old"]), ("new_url", cm["new"])):
                    v = next((x for x in dvers if x["id"] == vid), None)
                    srcs = (v or {}).get("sources", [])
                    cm[side] = srcs[0]["urls"][0] if len(srcs) == 1 and srcs[0]["urls"] and srcs[0]["urls"][0].startswith("http") else ""
            title = dtitle.get(d["doc"], d["doc"])
            nr = sum(cm["n"]["r"] for cm in comps)
            nh = sum(cm["n"]["h"] for cm in comps)
            top = max(comps, key=lambda cm: max(f["s"] for f in cm["findings"]))
            topf = max(top["findings"], key=lambda f: f["s"])
            rel_chips = "".join(f'<span class="chip">{E(v["date"])} · {E(v.get("short") or v["id"])}</span>' for v in dvers
                                if v["id"] in {x for cm in comps for x in (cm["old"], cm["new"])})
            cells = [("Collection", c["name"]), ("Published by", c["publisher"]), ("Document", title), ("Versions", None)]
            meta_html = "".join(f'<div><div class="lbl">{l}</div><div class="v">{E(v) if v is not None else "<div class=chips>" + rel_chips + "</div>"}</div></div>' for l, v in cells)
            tabs = "".join(f'<button data-key="{cm["key"]}" aria-selected="false"><span class="lbl">{E(cm["ol"])} → {E(cm["nl"])}</span>'
                           f'<small>{cm["n"]["r"]} revealed{(", " + str(cm["n"]["h"]) + " hidden again") if cm["n"]["h"] else ""}</small></button>' for cm in comps)
            static_list = "".join(f'<li><b>{KIND[f["k"]]}</b>, page {f["p"] + 1}, {BAND[f["b"]].lower()}: {E(short(find_text(f), 200))}</li>' for f in top["findings"][:25])
            data = {"rif": d["doc"], "topcomp": top["key"], "img_base": f"/img/{X['cfg'].get('image_prefix', slug)}/", "comps": [
                {k: cm[k] for k in ("key", "old", "new", "ol", "nl", "old_url", "new_url", "different", "findings", "img", "summary", "labels")} for cm in comps]}
            chip_h = f'<span class="chip h">{nh} hidden again</span>' if nh else ''
            chip_r = f'<span class="chip r">{nr} revealed</span>'
            chips_html = (chip_h + chip_r) if X["docinfo"] is not None else (chip_r + chip_h)
            vnote = (f'<p class="muted" style="max-width:46em;margin:0 0 18px">{E(cfg["version_note"])}</p>' if cfg.get("version_note") and X["docinfo"] is not None else
'<p class="muted" style="max-width:46em;margin:0 0 18px">Version labels are capture dates. Older versions come from Internet Archive captures of the same justice.gov address; the date is when the archive saw the file, not when the DOJ posted it. "Hidden again" means a passage readable in the older version is covered in the newer one.</p>'
                     if X["docinfo"] is not None else "")
            body = f"""<div class="w"><section class="rhead"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="{base}">{E(c['name'])}</a> / <span>{E(d['doc'])}</span></p>
<div class="rhg"><h1>{E(title)}</h1><div><p class="rsum">Published by {E(c['publisher'])}. Compared across {len(comps)} pair{"s" if len(comps) != 1 else ""} of versions.</p><div class="rh-chips">{chips_html}</div></div></div></section>
{vnote}<nav class="tabs" aria-label="Comparisons">{tabs}</nav><section class="note" id="note" hidden></section></div>
<section class="work" id="work"><noscript><div class="prose"><p>Changes between {E(top["ol"])} and {E(top["nl"])}:</p><ul>{static_list}</ul></div></noscript></section>
<div class="w recfoot"><details class="more"><summary>Document details</summary><section class="meta">{meta_html}</section></details><section class="links" id="links"></section></div>
<script type="application/json" id="rec-data">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>"""
            page(f"{base}r/{d['doc']}/", f"{short(title, 70)} · {c['name']} · {NAME}", body,
                 desc=short(f"{nr} passages revealed across {len(comps)} comparisons. {find_text(topf)}", 200), full=True)
            extra_urls.append(f"{base}r/{d['doc']}/")

    # ---------- search: pages about people, topics, agencies, files, releases ----------
    pidx = [[nm, f"/name/{sl}/", "Person", who] for sl, nm, who, *_ in names_idx]
    pidx += [[nm, f"/topic/{sl}/", "Topic", who] for sl, nm, who, *_ in topics_idx]
    pidx += [[a, f"/agency/{aslug(a)}/", "Agency", ""] for a in ag_pages]
    pidx += [[f"File {fn}", f"/file/{fn}/", "File", hd_] for fn, hd_, *_ in fidx]
    pidx += [[f"{y} release", f"/release/{y}/", "Release", REL_NOTE.get(y, "")] for y in REL_ORDER]
    pidx += [[c["name"], c["url"], "Collection", c.get("publisher", "")] for c in COLLS if c["status"] == "live" and c.get("url")]
    json.dump(pidx, open(os.path.join(DIST, "data/pages.json"), "w"), separators=(",", ":"))

    # ---------- misc ----------
    urls = ["/", "/collections/", "/c/jfk/", "/reveals/", "/hidden/", "/browse/", "/how/", "/search/"] + rel_urls + [f"/r/{r['rif']}/" for r in recs] + extra_urls
    open(os.path.join(DIST, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
                                                        "".join(f"<url><loc>{BRAND['site_url']}{u}</loc></url>" for u in urls) + "</urlset>")
    open(os.path.join(DIST, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\nDisallow: /lab/\nSitemap: {BRAND['site_url']}/sitemap.xml\n")
    page("/404/", f"Not found · {NAME}", '<section class="cta"><div class="display up">Not found</div><p class="lead" style="margin-top:20px">That page does not exist. Try the search.</p><form class="searchbar" action="/search/"><input name="q" aria-label="Search"><button class="btn">Search</button></form></section>')
    shutil.move(os.path.join(DIST, "404/index.html"), os.path.join(DIST, "404.html")); os.rmdir(os.path.join(DIST, "404"))
    lists.run({**globals(), **locals()})
    nfiles = sum(len(f) for _, _, f in os.walk(DIST))
    print(f"{len(recs)} record pages, {len(shards)} search shards, {nfiles} files")
    if nfiles > 19500:
        raise SystemExit("Too many files for Cloudflare Pages (20,000 limit)")


if __name__ == "__main__":
    build()
