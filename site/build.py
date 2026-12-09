"""Build the static site into dist/ from results/v2, index/, images/ and summaries/.
Usage: python site/build.py   (run from the repo root)"""
import collections, datetime, html, json, os, re, shutil, sys, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
import records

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


def page(path, title, body, desc=None, active=None):
    desc = desc or BRAND["tagline"]
    nav = [("/collections/", "Collections"), ("/reveals/", "Reveals"), ("/hidden/", "Hidden again"), ("/browse/", "Browse")]
    navh = "".join(f'<a href="{u}"{" aria-current=page" if u == active else ""}>{t}</a>' for u, t in nav)
    full = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><meta name="description" content="{E(desc)}">
<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:type" content="website">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/site.css?v={VERSION}"></head><body>
<header class="top"><div class="wrap"><a class="brand" href="/"><svg class="mark" viewBox="0 0 64 64" width="22" height="22" aria-hidden="true"><rect x="6" y="10" width="52" height="44" fill="#7CF5B0" stroke="currentColor" stroke-width="4"/><rect x="6" y="10" width="26" height="44" fill="#fff" stroke="currentColor" stroke-width="4"/><rect x="29" y="3" width="6" height="58" fill="currentColor"/></svg>{E(NAME)}</a><nav class="nav">{navh}</nav>
<form class="hsearch" action="/search/" role="search"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="7" cy="7" r="5"/><path d="M11 11l4 4"/></svg><input name="q" placeholder="Search names, agencies, record numbers" aria-label="Search"></form></div></header>
<main class="wrap">{body}</main>
<footer class="wrap" style="border-top:var(--line)"><div class="foot">
<div class="mintblock"><p style="max-width:34em;font-size:18px">{E(BRAND['tagline'])} Collections so far: the JFK Assassination Records, the Epstein files, the Mueller report and the Pentagon Papers. More are on the way.</p></div>
<div><div class="lbl" style="margin-bottom:10px">Explore</div><a href="/reveals/">Biggest reveals</a><a href="/hidden/">Hidden again</a><a href="/browse/">Browse every record</a><a href="/search/">Search</a></div>
<div><div class="lbl" style="margin-bottom:10px">About</div><a href="/how/">How it works</a><a href="https://www.archives.gov/research/jfk" rel="noopener">National Archives JFK collection</a><a href="https://github.com/nimammovahedi-del/release-delta" rel="noopener">Source code</a><a href="mailto:contactunvault@gmail.com">Corrections: contactunvault@gmail.com</a></div>
</div><div class="bigmark" aria-hidden="true">{E(NAME)}</div></footer><script src="/static/app.js?v={VERSION}" defer></script></body></html>"""
    out = os.path.join(DIST, path.strip("/"), "index.html") if path != "/" else os.path.join(DIST, "index.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(full)


def rel_pair(c):
    return f"{c['old']}>{c['new']}"


def build():
    recs, totals, meta = records.load(ROOT)
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)
    shutil.copytree(os.path.join(ROOT, "site/static"), os.path.join(DIST, "static"))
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
                if len(lst) < 400 or t in tagtoks:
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
                       f'<div class="mono muted" style="font-size:12px;margin-top:4px">{r["rif"]} · {E(agency(r["meta"]))} · {c["old"]} → {c["new"]}</div>'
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

    # ---------- home ----------
    stats = [("Records compared", totals["records_compared"], ""), ("Pages lined up", totals["pages"], "mint"),
             ("Passages revealed", totals["revealed"], "dark"), ("Passages hidden again", n_hidden_text, "coral")]
    stat_html = "".join(f'<div class="stat {cls}"><span class="lbl">{E(l)}</span><b data-count="{v}">{v:,}</b></div>' for l, v, cls in stats)
    hid_cards = []
    for rif, (r, c, fs) in list(hid_recs.items())[:12]:
        f = next((x for x in fs if x["k"] == "h" and len(x["t"]) >= 6), None)
        if not f:
            continue
        hid_cards.append(f'<a class="hcard" href="/r/{rif}/#{c["old"]}-{c["new"]}"><span class="lbl">{c["old"]} → {c["new"]} · {E(agency(r["meta"]))}</span>'
                         f'<blockquote><span>“{E(short(f["t"], 140))}”</span></blockquote><span class="muted" style="margin-top:auto">Shown in {c["old"]}, covered in {c["new"]}. {E(short(title_of(r), 80))}</span></a>')
        if len(hid_cards) == 3:
            break
    icons = [
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="20" width="80" height="14" fill="#7CF5B0" stroke="none"/><rect x="8" y="44" width="56" height="14"/><rect x="8" y="68" width="68" height="14"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="20" width="80" height="14"/><rect x="8" y="44" width="56" height="14" fill="#FF6B4A" stroke="none"/><rect x="8" y="68" width="68" height="14"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="60" width="18" height="28"/><rect x="38" y="36" width="18" height="52"/><rect x="68" y="8" width="18" height="80" fill="#7CF5B0" stroke="none"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="8" width="52" height="68"/><rect x="36" y="20" width="52" height="68" fill="#111111" stroke="#fff"/><path d="M48 54h28M48 64h20" stroke="#7CF5B0"/></svg>']
    how_cards = [("01", "Revealed", "Text that was blacked out or whited out in the older release and can be read in the newer one. Shown in green."),
                 ("02", "Hidden again", "Text you could read in the older release that the newer release covers up. Rare, and worth a look. Shown in coral."),
                 ("03", "Importance", "Every change gets a score. Names, file numbers, agencies and long passages score higher. Major, Notable and Minor sort the rest from noise."),
                 ("04", "Check the page", "Each change links to the page itself. Drag across it to wipe between the two releases, and open the originals at the National Archives.")]
    cards = "".join(f'<div class="card"><span class="num">{n}</span><h3>{t}</h3><p>{d}</p>{icons[i]}</div>' for i, (n, t, d) in enumerate(how_cards))
    pairs_html = "".join(f'<tr class="go" data-href="/browse/?rel={k}"><td class="mono">{k.replace(">", " → ")}</td><td style="text-align:right" class="mono">{v:,} records</td></tr>'
                         for k, v in sorted(pair_counts.items(), key=lambda x: -x[1]) if v >= 5)
    def wipe(old, new, a, b, pos=48, alt=""):
        return (f'<div class="stage wipe" style="aspect-ratio:auto"><img class="new" src="/static/feature/{new}.webp" alt="{E(alt)} ({b} release)">'
                f'<img class="old" src="/static/feature/{old}.webp" alt="{E(alt)} ({a} release)" style="clip-path:inset(0 {100 - pos}% 0 0)">'
                f'<div class="handle" style="left:{pos}%"></div><span class="side l lbl plain">◀ {a} release</span><span class="side rr lbl plain">{b} release ▶</span>'
                f'<input class="slider" type="range" min="0" max="100" value="{pos}" aria-label="Wipe between the {a} and {b} release"></div>')
    n_fbi = next((c["n"]["r"] for r in recs if r["rif"] == "124-10287-10403" for c in r["comps"] if c["old"] == "2017" and c["new"] == "2018"), 7)
    feats = [
        ("157-10011-10121", "2017-2018", "wiley-old", "CIA · 2017 → 2018 · Hidden again", "A name readable in 2017, blank in 2018",
         "The subject line of a 1974 security memo read Charles William Wiley. A year later it was covered again.", ""),
        ("124-10287-10403", "2017-2018", "fbi-new", "FBI · 2017 → 2018 · Major", "A weapons list behind an anti-Castro raid",
         "Recoilless rifle, 2½ pounds of C-4, time delay devices: the passage the FBI held back in 2017.", ""),
        ("104-10012-10024", "2018-2022", None, "CIA · 2018 → 2022 · Major", "“He is identified KGB and served in Mexico City from 1961–71”",
         "A counterintelligence memo names a Soviet officer the 2018 release still covered.", ""),
    ]
    fcards = "".join(
        f'<a class="story" href="/r/{rif}/#{h}"><div class="thumb"' + (f'><img src="/static/feature/{img}.webp" alt="">' if img else ' style="background:var(--mint)"><img src="/static/halftone-ink.png" alt="" style="image-rendering:pixelated">') +
        f'</div><span class="kicker">{k}</span><h3>{E(t)}</h3><p class="muted">{E(d)}</p></a>' for rif, h, img, k, t, d, _ in feats)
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
    AG_NAME = {"HSCA": "House Select Committee", "SSCIA": "Senate Church Committee", "SSCSGO": "Senate Church Committee", "ARMY": "Army", "USA": "Army", "ROCKCOM": "Rockefeller Commission", "ROCK": "Rockefeller Commission", "JCS": "Joint Chiefs of Staff", "OSD": "Secretary of Defense", "NARA": "National Archives", "ARRB": "Review Board", "DOS": "State Department"}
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
        nums = (f'<div class="nums"><div><big>{cr:,}</big>Revealed</div><div><big>{ch:,}</big>Hidden again</div></div>' if live
                else '<div class="nums muted"><div><big>—</big>Revealed</div><div><big>—</big>Hidden again</div></div>')
        inner = (f'<span class="st {c["status"]}">{STATUS[c["status"]]}</span><div class="lbl plain muted">{E(c["publisher"])}</div><h3>{E(c["name"])}</h3>'
                 f'<p style="font-size:15px">{E(c["description"])}</p>{nums}{track(c["releases"], live)}')
        ccards.append(f'<a href="{c["url"]}" class="cc">{inner}</a>' if live and c["url"] else f'<div class="cc off">{inner}</div>')
    n_live = sum(1 for c in COLLS if c["status"] == "live")
    cstats = "".join(f'<div class="stat {cls}"><span class="lbl">{E(l)}</span><b data-count="{v}">{v:,}</b></div>' for l, v, cls in [
        ("Collections live", n_live, ""), ("Records tracked", n_all, ""), ("Passages revealed", totals["revealed"] + sum(x["totals"]["revealed"] for x in EXTRA.values()), "mint"), ("Collections in the queue", len(COLLS) - n_live, "")])
    page("/collections/", f"Collections · {NAME}", f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:20px">Collections</div><div class="display" style="font-size:clamp(56px,9vw,160px)">Every release,<br>overlaid.</div></div>
<div style="display:flex;flex-direction:column;justify-content:flex-end;gap:16px"><p class="lead">Governments release the same documents more than once. Each collection lines up every version and shows what was revealed, and what was covered again.</p></div></section>
<section class="row c4 stats4" style="padding:0">{cstats}</section>
<section class="cgrid">{''.join(ccards)}</section>""", desc="Collections of government records that were released more than once, compared version by version.", active="/collections/")

    jfk = next(c for c in COLLS if c["slug"] == "jfk")
    sub = f'<nav class="sub" aria-label="Collection"><a href="/collections/">← All collections</a><a class="on" href="/c/jfk/" aria-current="page">Overview</a><a href="/reveals/">Biggest reveals</a><a href="/hidden/">Hidden again</a><a href="/browse/">Browse {n_all:,} records</a></nav>'
    jstats = "".join(f'<div class="stat {cls}"><span class="lbl">{E(l)}</span><b data-count="{v}">{v:,}</b></div>' for l, v, cls in [
        ("Records", n_all, ""), ("Records that changed", n_changed, ""), ("Passages revealed", totals["revealed"], "mint"), ("Hidden again", n_hidden_text, "coral")])
    start_cards = "".join(
        f'<a class="story sh" href="/r/{rif}/#{h}">' + (f'<img src="/static/feature/{img}.webp" alt="">' if img else '<div class="ph m"></div>') +
        f'<div class="lbl">{k}</div><div class="sh-t">{E(t)}</div></a>' for rif, h, img, k, t, d, _ in feats)
    page("/c/jfk/", f"{jfk['name']} · {NAME}", f"""{sub}
<section class="row c31"><div><span class="st live" style="display:inline-block;margin-bottom:18px">Live</span><div class="display" style="font-size:clamp(48px,7.6vw,132px)">{E(jfk['name'])}</div></div>
<div style="display:flex;flex-direction:column;justify-content:flex-end;gap:14px"><p class="lead">The National Archives has released this collection {len(jfk['releases'])} times since {jfk['releases'][0]}. Each version is compared with the one before.</p><a class="btn" href="/reveals/">Biggest reveals</a></div></section>
<section class="row c4 stats4" style="padding:0">{jstats}</section>
{rel_section}
<section class="row split"><div style="padding:0"><div class="sect-h"><h2>By agency</h2><span class="lbl hide-xs">Revealed passages</span></div>
<table class="tbl agt"><thead><tr><th>Agency</th><th>Revealed</th><th>Records changed</th></tr></thead><tbody>{ag_rows}</tbody></table></div>
<div style="padding:0"><div class="sect-h"><h2>Start here</h2></div>{start_cards}</div></section>""",
         desc=f"{jfk['name']}: {totals['revealed']:,} passages revealed across {len(jfk['releases'])} releases.", active="/collections/")

    n_live = sum(1 for c in COLLS if c["status"] == "live")
    all_docs = totals["records_compared"] + sum(len(x["docs"]) for x in EXTRA.values())
    all_rev = totals["revealed"] + sum(x["totals"]["revealed"] for x in EXTRA.values())
    all_hid = n_hidden_text + sum(x["totals"]["hidden"] for x in EXTRA.values())
    hstats = [("Collections live", n_live, ""), ("Documents compared", all_docs, ""),
              ("Passages revealed", all_rev, "mint"), ("Hidden again", all_hid, "coral")]
    home_stats = "".join(f'<div class="stat {cls}"><span class="lbl">{E(l)}</span><b data-count="{v}">{v:,}</b></div>' for l, v, cls in hstats)
    legend = ('<section class="sect legend"><span><i class="k r"></i><b>Revealed</b> <span class="muted">blacked out before, readable now</span></span>'
              '<span><i class="k h"></i><b>Hidden again</b> <span class="muted">readable before, blacked out now</span></span>'
              '<span class="muted">Every change links to the page, with a slider to wipe between versions.</span>'
              '<a class="lbl" href="/how/">How it works →</a></section>')
    home = f"""
<section class="hero hero-a"><div class="dark hero-copy"><div class="lbl">Government records, release by release</div>
<div class="display">See what the<br>government<br>covered.</div>
<p class="lead">Governments release the same records more than once, and each time the black boxes change. {E(NAME)} lines up every version page by page and shows what came out, and what went back in.</p>
<form class="searchbar inv" action="/search/"><input name="q" placeholder="Search a name, place, agency or record number" aria-label="Search"><button class="btn">Search</button></form>
<div class="colls">{colls_html}<a href="/collections/" class="all">All collections →</a></div></div>
<div class="hero-doc"><div class="stagewrap">{wipe("fbi-hero-old", "fbi-hero-new", "2017", "2018", 48, "FBI memo, Miami, April 1966")}</div>
<a class="cap" href="/r/124-10287-10403/#2017-2018"><span>JFK files · FBI memo, Miami, April 1966</span><span>{n_fbi} passages revealed in 2018 →</span></a></div></section>
<section class="row c4 stats4" style="padding:0">{home_stats}</section>
<section class="sect"><div class="sect-h"><h2>Finds worth a look</h2><a class="btn ghost" href="/reveals/">All reveals</a></div>
<div class="row c3 finds" style="border-bottom:0">{fcards}</div></section>
{legend}"""
    page("/", f"{NAME}: what each new release of government records revealed", home)

    # ---------- reveals ----------
    rv = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Ranked by importance</div><div class="h1">Biggest reveals</div>
<p class="lead" style="margin-top:18px">The passage that scores highest in each record: text that an earlier release covered and a later one shows. Names, file numbers and long passages rank higher.</p></div>
<div class="stat mint"><span class="lbl">Records with a notable reveal</span><b data-count="{len(top_reveals)}">{len(top_reveals):,}</b></div></section>
<section class="sect"><table class="tbl">{head_row}<tbody>{reveal_rows(top_reveals[:500])}</tbody></table>
<div class="pager"><span class="muted">Showing the top 500.</span><a class="btn ghost" href="/browse/?band=2">Browse all of them</a></div></section>"""
    page("/reveals/", f"Biggest reveals · {NAME}", rv, active="/reveals/")

    # ---------- hidden ----------
    hrows = []
    for n, (rif, (r, c, fs)) in enumerate(hid_recs.items(), 1):
        f = fs[0]
        hrows.append(f'<tr class="go" data-href="/r/{rif}/#{c["old"]}-{c["new"]}"><td class="rank">{n:02d}</td><td><a class="t-title" href="/r/{rif}/#{c["old"]}-{c["new"]}">{E(short(title_of(r), 110))}</a>'
                     f'<div class="mono muted" style="font-size:12px;margin-top:4px">{rif} · {E(agency(r["meta"]))} · shown in {c["old"]}, covered in {c["new"]}</div></td>'
                     f'<td><span class="chip b{f["b"]}">{BAND[f["b"]]}</span></td><td class="mono" style="font-size:13px">{len(fs)}</td>'
                     f'<td class="hide-xs" style="width:42%"><span class="q h">{E(short(find_text(f), 200))}</span></td></tr>')
    hd = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Covered up in a later release</div><div class="h1">Hidden again</div>
<p class="lead" style="margin-top:18px">Text that could be read in an earlier release but is covered in a later one. Some of these are real re-redactions; some are scan or stamp differences. Open the page and drag across it to check.</p></div>
<div class="stat coral"><span class="lbl">Records with something hidden again</span><b data-count="{len(hid_recs)}">{len(hid_recs):,}</b></div></section>
<section class="sect"><table class="tbl"><thead><tr><th>#</th><th>Record</th><th>Importance</th><th>Passages</th><th class="hide-xs">What was covered</th></tr></thead><tbody>{''.join(hrows)}</tbody></table></section>"""
    page("/hidden/", f"Hidden again · {NAME}", hd, active="/hidden/")

    # ---------- browse ----------
    bw = f"""<section class="sect"><div class="sect-h" style="border-bottom:0"><div><div class="lbl" style="margin-bottom:14px">Every record with a change</div><div class="h1">Browse</div></div><span class="lbl plain" id="bcount"></span></div>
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
<section class="sect" id="sres"></section>"""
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
<g transform="translate(20,40)"><rect width="90" height="120" fill="#fff" stroke="#111111"/><rect x="12" y="18" width="66" height="8" fill="#111111"/><rect x="12" y="34" width="50" height="8" fill="#111111"/><rect x="12" y="50" width="66" height="8" fill="#111111"/><rect x="12" y="66" width="40" height="8" fill="#111111"/><rect x="12" y="82" width="60" height="8" fill="#111111"/><text x="0" y="145">2017</text></g>
<g transform="translate(120,40)"><rect width="90" height="120" fill="#fff" stroke="#111111"/><rect x="12" y="18" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="34" width="50" height="8" fill="#111111"/><rect x="12" y="50" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="66" width="40" height="8" fill="#111111"/><rect x="12" y="82" width="60" height="8" fill="#111111"/><text x="0" y="145">2018</text></g>
<g transform="translate(220,40)"><rect width="90" height="120" fill="#fff" stroke="#111111"/><rect x="12" y="18" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="34" width="50" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="50" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="66" width="40" height="8" fill="#FF6B4A" stroke="#111111"/><rect x="12" y="82" width="60" height="8" fill="#111111"/><text x="0" y="145">2022</text></g>
<g transform="translate(320,40)"><rect width="90" height="120" fill="#fff" stroke="#111111"/><rect x="12" y="18" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="34" width="50" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="50" width="66" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="66" width="40" height="8" fill="#7CF5B0" stroke="#111111"/><rect x="12" y="82" width="60" height="8" fill="#7CF5B0" stroke="#111111"/><text x="0" y="145">2025</text></g>
<path d="M20 225H410" stroke="#111111"/><g fill="#111111"><rect x="16" y="221" width="8" height="8"/><rect x="116" y="221" width="8" height="8"/><rect x="216" y="221" width="8" height="8"/><rect x="316" y="221" width="8" height="8"/><rect x="402" y="221" width="8" height="8"/></g>
<text x="20" y="250">ONE RECORD, FOUR RELEASES</text></g></svg>""") + step("02", "Line up the pages", "<p>Old scans are shifted, tilted or scaled differently. We match each old page to its new page and line it up using hundreds of landmarks on the page. Then we check how much of the ink lands in the same place.</p><p>Pages that line up badly are left out rather than guessed. So far 90% of page pairs line up at 98% or better.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<g transform="translate(40,30) rotate(-4)"><rect width="140" height="180" fill="#fff" stroke="#8A8A8A" stroke-dasharray="4 3"/><rect x="16" y="24" width="100" height="8" fill="#8A8A8A"/><rect x="16" y="44" width="80" height="8" fill="#8A8A8A"/><rect x="16" y="64" width="108" height="8" fill="#8A8A8A"/><rect x="16" y="84" width="60" height="8" fill="#8A8A8A"/></g>
<text x="40" y="240">OLD SCAN: SHIFTED, TILTED</text>
<path d="M200 120h40" stroke="#111111" stroke-width="1.5"/><path d="M234 114l8 6-8 6" fill="none" stroke="#111111" stroke-width="1.5"/>
<g transform="translate(260,30)"><rect width="140" height="180" fill="#fff" stroke="#111111"/><rect x="16" y="24" width="100" height="8" fill="#111111"/><rect x="16" y="44" width="80" height="8" fill="#111111"/><rect x="16" y="64" width="108" height="8" fill="#111111"/><rect x="16" y="84" width="60" height="8" fill="#111111"/>
<g stroke="#0B8A47" stroke-width="1.5"><circle cx="16" cy="24" r="4" fill="#7CF5B0"/><circle cx="116" cy="28" r="4" fill="#7CF5B0"/><circle cx="124" cy="68" r="4" fill="#7CF5B0"/><circle cx="76" cy="88" r="4" fill="#7CF5B0"/></g></g>
<text x="260" y="240">LINED UP</text></g></svg>""", True) + step("03", "Find what changed", "<p>With the pages on top of each other, we look for places where a black or white box came off and text appeared (green), or where readable text was covered (coral). Then we read just those areas with text recognition.</p><p>On every record page you can click a box to read its text, or drag across the page to wipe between the two releases.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<g transform="translate(20,30)"><rect width="180" height="180" fill="#fff" stroke="#111111"/><rect x="16" y="24" width="148" height="8" fill="#111111"/><rect x="16" y="44" width="148" height="22" fill="#111111"/><rect x="16" y="76" width="120" height="8" fill="#111111"/><rect x="16" y="96" width="148" height="8" fill="#111111"/><rect x="16" y="116" width="90" height="8" fill="#111111"/></g>
<text x="20" y="240">OLDER RELEASE</text>
<g transform="translate(220,30)"><rect width="180" height="180" fill="#fff" stroke="#111111"/><rect x="16" y="24" width="148" height="8" fill="#111111"/>
<rect x="12" y="40" width="156" height="30" fill="#7CF5B0" stroke="#0B8A47"/><text x="20" y="53" font-size="10">KOSTIKOV, BORN 17 MARCH</text><text x="20" y="65" font-size="10">SERVED IN MEXICO CITY</text>
<rect x="16" y="76" width="120" height="8" fill="#111111"/><rect x="12" y="92" width="156" height="16" fill="#FF6B4A" stroke="#B42B10"/><rect x="16" y="116" width="90" height="8" fill="#111111"/></g>
<text x="220" y="240">NEWER RELEASE: WHAT CHANGED</text></g></svg>""") + step("04", "Rate what matters", "<p>Every change gets an importance score. Names, file numbers, agencies and long passages score higher. Release stamps, page numbers and other markings are filtered out.</p>", """<svg viewBox="0 0 420 260" class="ill" aria-hidden="true"><g font-family="Geist Mono,monospace" font-size="12">
<rect x="20" y="30" width="380" height="54" fill="#111111"/><text x="34" y="52" fill="#fff">MAJOR</text><text x="34" y="72" fill="#7CF5B0" font-family="Geist,sans-serif" font-size="14">Names, file numbers, agencies, long passages</text>
<rect x="20" y="96" width="290" height="54" fill="#7CF5B0" stroke="#111111"/><text x="34" y="118">NOTABLE</text><text x="34" y="138" font-family="Geist,sans-serif" font-size="14">Real text, shorter or less certain</text>
<rect x="20" y="162" width="180" height="54" fill="#fff" stroke="#111111"/><text x="34" y="184">MINOR</text><text x="34" y="204" font-family="Geist,sans-serif" font-size="14">Fragments, single words</text>
<rect x="220" y="162" width="180" height="54" fill="#fff" stroke="#8A8A8A" stroke-dasharray="4 3"/><text x="234" y="184" fill="#8A8A8A">FILTERED OUT</text><text x="234" y="204" fill="#8A8A8A" font-family="Geist,sans-serif" font-size="14">Stamps, page numbers</text>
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
    page("/how/", f"How it works · {NAME}", hw, active="/how/")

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
        body = f"""<section class="rec-head2"><div class="lbl muted">Record {r["rif"]}</div><h1>{E(title_of(r))}</h1>
<div class="rh-chips">{''.join(f'<a class="tag" href="/search/?q={urllib.parse.quote_plus(t)}">{E(t)}</a>' for t in tags_of(r))}<span class="chip b{r['band']}">{BAND[r['band']]}</span><span class="chip r">{r['n']['r']} revealed</span>{f'<span class="chip h">{r["n"]["h"]} hidden again</span>' if r['n']['h'] else ''}</div></section>
<section class="meta">{meta_html}</section>
<nav class="tabs" aria-label="Comparisons">{tabs}</nav>
<section class="note" id="note" hidden></section>
<section class="work" id="work"><noscript><div class="prose"><p>Changes between {topc["old"]} and {topc["new"]}:</p><ul>{static_list}</ul></div></noscript></section>
<section class="links" id="links"></section>
<script type="application/json" id="rec-data">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>"""
        page(f"/r/{r['rif']}/", f"{short(title_of(r), 70)} · {r['rif']} · {NAME}", body, desc=short(desc, 200))

    # ---------- other collections: /c/<slug>/ and /c/<slug>/r/<doc>/ ----------
    extra_urls = []
    for slug, X in EXTRA.items():
        c, cfg = X["coll"], X["cfg"]
        vers = cfg["versions"]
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
            stats_html = '<section class="row c4 stats4" style="padding:0">' + "".join(
                f'<div class="stat {cls}"><span class="lbl">{E(l)}</span><b data-count="{v}">{v:,}</b></div>' for l, v, cls in st) + "</section>"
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
                ds = f'Data Set {info["dataset"]}' if info.get("dataset") else "unknown"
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
<p class="muted" style="max-width:46em;margin-bottom:18px">The Department of Justice re-posted these files with new redactions and published no change log. Each file's earliest archived copy is compared with its latest copy. Older copies come from Internet Archive captures of the same justice.gov address, so the date shown is when the archive saw the file, not when the DOJ posted it.</p>
<table class="tbl"><thead><tr><th>Document</th><th class="hide-xs">Folder</th><th>Hidden again</th><th>Revealed</th><th class="hide-xs">Versions</th></tr></thead><tbody>''' + "".join(t[2] for t in drows) + "</tbody></table></section>")
        else:
            main_html = f'''<section class="sect"><div class="sect-h"><h2>Versions</h2><span class="lbl hide-xs">Oldest first</span></div>{vtl}
<table class="tbl"><thead><tr><th>Date</th><th>Version</th><th class="hide-xs">Released by</th><th class="hide-xs">Pages</th></tr></thead><tbody>{vrows}</tbody></table></section>
<section class="sect"><div class="sect-h"><h2>Comparisons</h2><span class="lbl hide-xs">Older version → newer version</span></div>
<table class="tbl"><thead><tr><th>Compared</th><th>Revealed</th><th>Hidden again</th><th class="hide-xs">Pages</th></tr></thead><tbody>{"".join(crow)}</tbody></table>{errnote}</section>'''
        page(base, f"{c['name']} · {NAME}", f"""{subnav}
<section class="row c31"><div><span class="st live" style="display:inline-block;margin-bottom:18px">Live</span><div class="display" style="font-size:clamp(48px,7.6vw,132px)">{E(c['name'])}</div></div>
<div style="display:flex;flex-direction:column;justify-content:flex-end;gap:14px"><p class="lead">{E(c['description'])}</p><p class="muted">Published by {E(c['publisher'])}.</p></div></section>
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
                dvers = [{"id": v["id"], "date": v["date"], "short": "Internet Archive" if v["kind"] == "wayback" else "DOJ live file",
                          "sources": [{"urls": [f'https://web.archive.org/web/{v["timestamp"]}id_/{inf["url"]}' if v["kind"] == "wayback" else inf["url"]]}]}
                         for v in inf.get("versions", [])]
                dtitle[d["doc"]] = f'{d["doc"]} (Data Set {inf["dataset"]})' if inf.get("dataset") else d["doc"]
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
            vnote = ('<p class="muted" style="max-width:46em;margin:0 0 18px">Version labels are capture dates. Older versions come from Internet Archive captures of the same justice.gov address; the date is when the archive saw the file, not when the DOJ posted it. "Hidden again" means a passage readable in the older version is covered in the newer one.</p>'
                     if X["docinfo"] is not None else "")
            body = f"""<section class="rec-head2"><div class="lbl muted">{E(c['name'])}</div><h1>{E(title)}</h1>
<div class="rh-chips">{chips_html}</div></section>
<section class="meta">{meta_html}</section>
{vnote}
<nav class="tabs" aria-label="Comparisons">{tabs}</nav>
<section class="note" id="note" hidden></section>
<section class="work" id="work"><noscript><div class="prose"><p>Changes between {E(top["ol"])} and {E(top["nl"])}:</p><ul>{static_list}</ul></div></noscript></section>
<section class="links" id="links"></section>
<script type="application/json" id="rec-data">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>"""
            page(f"{base}r/{d['doc']}/", f"{short(title, 70)} · {c['name']} · {NAME}", body,
                 desc=short(f"{nr} passages revealed across {len(comps)} comparisons. {find_text(topf)}", 200))
            extra_urls.append(f"{base}r/{d['doc']}/")

    # ---------- misc ----------
    urls = ["/", "/collections/", "/c/jfk/", "/reveals/", "/hidden/", "/browse/", "/how/", "/search/"] + [f"/r/{r['rif']}/" for r in recs] + extra_urls
    open(os.path.join(DIST, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
                                                        "".join(f"<url><loc>{BRAND['site_url']}{u}</loc></url>" for u in urls) + "</urlset>")
    open(os.path.join(DIST, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\nSitemap: {BRAND['site_url']}/sitemap.xml\n")
    page("/404/", f"Not found · {NAME}", '<section class="cta"><div class="display up">Not found</div><p class="lead" style="margin-top:20px">That page does not exist. Try the search.</p><form class="searchbar" action="/search/"><input name="q" aria-label="Search"><button class="btn">Search</button></form></section>')
    shutil.move(os.path.join(DIST, "404/index.html"), os.path.join(DIST, "404.html")); os.rmdir(os.path.join(DIST, "404"))
    nfiles = sum(len(f) for _, _, f in os.walk(DIST))
    print(f"{len(recs)} record pages, {len(shards)} search shards, {nfiles} files")
    if nfiles > 19500:
        raise SystemExit("Too many files for Cloudflare Pages (20,000 limit)")


if __name__ == "__main__":
    build()
