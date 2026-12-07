"""Build the static site into dist/ from results/v2, index/, images/ and summaries/.
Usage: python site/build.py   (run from the repo root)"""
import collections, datetime, html, json, os, re, shutil, sys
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
    nav = [("/reveals/", "Reveals"), ("/hidden/", "Hidden again"), ("/browse/", "Browse")]
    navh = "".join(f'<a href="{u}"{" aria-current=page" if u == active else ""}>{t}</a>' for u, t in nav)
    full = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><meta name="description" content="{E(desc)}">
<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:type" content="website">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/site.css?v={VERSION}"></head><body>
<header class="top"><div class="wrap"><a class="brand" href="/"><i></i>{E(NAME)}</a><nav class="nav">{navh}</nav>
<form class="hsearch" action="/search/" role="search"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="7" cy="7" r="5"/><path d="M11 11l4 4"/></svg><input name="q" placeholder="Search names, agencies, record numbers" aria-label="Search"></form></div></header>
<main class="wrap">{body}</main>
<footer class="wrap" style="border-top:var(--line)"><div class="foot">
<div class="mintblock"><div class="display">{E(NAME)}</div><p style="margin-top:18px;max-width:34em">{E(BRAND['tagline'])} Built from the National Archives' public releases of the JFK Assassination Records Collection, 2017 to 2025.</p></div>
<div><div class="lbl" style="margin-bottom:10px">Explore</div><a href="/reveals/">Biggest reveals</a><a href="/hidden/">Hidden again</a><a href="/browse/">Browse every record</a><a href="/search/">Search</a></div>
<div><div class="lbl" style="margin-bottom:10px">About</div><a href="/how/">How it works</a><a href="https://www.archives.gov/research/jfk" rel="noopener">National Archives JFK collection</a><a href="https://github.com/nimammovahedi-del/release-delta" rel="noopener">Source code</a></div>
</div></footer><script src="/static/app.js?v={VERSION}" defer></script></body></html>"""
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
                " ".join(sorted({rel_pair(x) for x in r["comps"]})), r["band"], r["n"]["r"], r["n"]["h"], short(snip, 140), r["top"]["k"]]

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
        for t in set(re.findall(r"[a-z0-9]+", text.lower())):
            if len(t) >= 3 and t not in STOP and len(t) <= 30:
                lst = inv[t]
                if len(lst) < 400:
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
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="20" width="80" height="14" fill="#A1FFCB" stroke="none"/><rect x="8" y="44" width="56" height="14"/><rect x="8" y="68" width="68" height="14"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="20" width="80" height="14"/><rect x="8" y="44" width="56" height="14" fill="#FFA08C" stroke="none"/><rect x="8" y="68" width="68" height="14"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="60" width="18" height="28"/><rect x="38" y="36" width="18" height="52"/><rect x="68" y="8" width="18" height="80" fill="#A1FFCB" stroke="none"/></svg>',
        '<svg viewBox="0 0 96 96" fill="none" stroke="currentColor"><rect x="8" y="8" width="52" height="68"/><rect x="36" y="20" width="52" height="68" fill="#232323" stroke="#fff"/><path d="M48 54h28M48 64h20" stroke="#A1FFCB"/></svg>']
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
        ("104-10123-10169", "2022-2023", "cia-new", "CIA · 2022 → 2023 · Major", "Four names restored to a CIA security clearance list",
         "Pett, Robinson, Scotti and Young were blank in 2022. The 2023 release shows them.", ""),
        ("124-10287-10403", "2017-2018", "fbi-new", "FBI · 2017 → 2018 · Major", "A weapons list behind an anti-Castro raid",
         "Recoilless rifle, 2½ pounds of C-4, time delay devices: the passage the FBI held back in 2017.", ""),
        ("104-10012-10024", "2018-2022", None, "CIA · 2018 → 2022 · Major", "“He is identified KGB and served in Mexico City from 1961–71”",
         "A counterintelligence memo names a Soviet officer the 2018 release still covered.", ""),
    ]
    fcards = "".join(
        f'<a class="story" href="/r/{rif}/#{h}"><div class="thumb"' + (f'><img src="/static/feature/{img}.webp" alt="">' if img else ' style="background:var(--mint)"><img src="/static/halftone-ink.png" alt="" style="image-rendering:pixelated">') +
        f'</div><span class="kicker">{k}</span><h3>{E(t)}</h3><p class="muted">{E(d)}</p></a>' for rif, h, img, k, t, d, _ in feats)
    home = f"""
<section class="hero hero-a"><div class="dark hero-copy"><div class="lbl">The JFK files, release by release</div>
<div class="display">See what<br>they<br>covered.</div>
<p class="lead">Every time the National Archives re-released a JFK record, some black boxes came off. {E(NAME)} lines up each version page by page. Drag across the page to watch it change.</p>
<form class="searchbar inv" action="/search/"><input name="q" placeholder="A name, place, agency or record number" aria-label="Search"><button class="btn">Search</button></form></div>
<div class="hero-doc"><div class="stagewrap">{wipe("fbi-old", "fbi-new", "2017", "2018", 48, "FBI memo, Miami, April 1966")}</div>
<a class="cap" href="/r/124-10287-10403/#2017-2018"><span>FBI memo, Miami, April 1966 · Record 124-10287-10403</span><span>{n_fbi} passages revealed in 2018 →</span></a></div></section>
<section class="row c4 stats4" style="padding:0">{stat_html}</section>
<section class="sect"><div class="sect-h"><h2>Finds worth a look</h2><a class="btn ghost" href="/reveals/">All reveals</a></div>
<div class="row c3 finds" style="border-bottom:0">{fcards}</div></section>
<section class="row"><div style="display:flex;flex-direction:column;gap:18px"><div class="lbl">Hidden again</div>
<div class="bigq">In 2017 the subject line read <span class="hl-c">Charles William Wiley</span>. In 2018 it was blank again.</div>
<p class="muted">{n_hidden_text:,} passages could be read in an earlier release and are covered in a later one. Some are real re-redactions; some are scan differences, so every one links to the page.</p>
<div class="hero-actions" style="margin-top:6px"><a class="btn" href="/hidden/">See all hidden again</a><a class="btn ghost" href="/r/157-10011-10121/#2017-2018">Open the Wiley memo</a></div></div>
<div style="padding:0;background:var(--soft)"><div class="stagewrap">{wipe("wiley-old", "wiley-new", "2017", "2018", 55, "Security memo on Charles William Wiley, 1974")}</div></div></section>
<section class="sect dark"><div class="sect-h"><h2>How to read a difference</h2><span class="lbl hide-xs">Four things to know</span></div><div class="cards">{cards}</div></section>
<section class="cta"><div class="lbl" style="margin-bottom:20px">Search {len(recs):,} records with changes</div><div class="display up">Search the files</div>
<form class="searchbar" action="/search/"><input name="q" placeholder="A name, place, agency or record number" aria-label="Search"><button class="btn">Search</button></form></section>"""
    page("/", f"{NAME}: what each JFK release revealed", home)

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
    hw = f"""<section class="row c31"><div><div class="lbl" style="margin-bottom:18px">Method and limits</div><div class="h1">How it works</div></div><div class="stat dark"><span class="lbl">Releases compared</span><b>2017–2025</b></div></section>
<section class="prose">
<h2>Where the documents come from</h2>
<p>The National Archives published the JFK Assassination Records in several rounds: 2017, 2018, 2021, 2022, 2023 and 2025. Many records appear in more than one round, each time with fewer passages withheld. The files are scanned pages with no text layer.</p>
<h2>What we do</h2>
<ul><li>Download every version of every record from the Archives' own release lists.</li>
<li>Pair each version with the next one, then line up each page with its match, even when the scan is shifted or rotated.</li>
<li>Compare the two pages pixel by pixel to find where ink appeared or disappeared, and where black boxes came or went.</li>
<li>Read only the changed areas with text recognition (OCR), and keep the words that sit inside them.</li>
<li>Score each change for importance and filter out stamps, page numbers and release markings.</li></ul>
<h2>What the importance labels mean</h2>
<div class="bandkey"><span class="chip b3">Major</span><span>Long passages, or passages with people's names, file numbers or agencies, read with good confidence.</span>
<span class="chip b2">Notable</span><span>Substantive text that is shorter or less certain.</span>
<span class="chip b1">Minor</span><span>Short fragments, single words or unclear text. Shown on record pages, left out of rankings.</span></div>
<h2>Plain-word notes</h2>
<p>For the most important records, Claude (an AI model made by Anthropic) writes a short note from the changed passages only. These notes can be wrong when the scan is hard to read, so check them against the page.</p>
<h2>Limits</h2>
<ul><li>OCR on old typewritten scans misreads letters. Quotes on this site are machine-read; the page image is the source of truth.</li>
<li>"Hidden again" sometimes catches scan or stamp differences rather than a real new redaction. Drag across the page to see for yourself.</li>
<li>Handwriting, signatures and pictures are shown as areas, without text.</li>
<li>A few records were posted under the same number but are different documents. Those are flagged on the record page.</li></ul>
<h2>Updates</h2><p>The comparison runs every night and picks up any new release the Archives posts. More collections will be added over time.</p>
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
<div class="rh-chips"><span class="chip b{r['band']}">{BAND[r['band']]}</span><span class="chip r">{r['n']['r']} revealed</span>{f'<span class="chip h">{r["n"]["h"]} hidden again</span>' if r['n']['h'] else ''}</div></section>
<section class="meta">{meta_html}</section>
<nav class="tabs" aria-label="Comparisons">{tabs}</nav>
<section class="note" id="note" hidden></section>
<section class="work" id="work"><noscript><div class="prose"><p>Changes between {topc["old"]} and {topc["new"]}:</p><ul>{static_list}</ul></div></noscript></section>
<section class="links" id="links"></section>
<script type="application/json" id="rec-data">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>"""
        page(f"/r/{r['rif']}/", f"{short(title_of(r), 70)} · {r['rif']} · {NAME}", body, desc=short(desc, 200))

    # ---------- misc ----------
    urls = ["/", "/reveals/", "/hidden/", "/browse/", "/how/", "/search/"] + [f"/r/{r['rif']}/" for r in recs]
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
