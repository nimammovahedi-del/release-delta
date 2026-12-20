"""Biggest reveals and Hidden again: hub pages with tabs and a filterable list of every record (Nima picked A + C, 2026-12-19)."""
import collections
import json
import os
import re

CRYPT = re.compile(r"\b(?:KUBARK|ODENVY|ODYOKE|ODACID|ODOATH|PBRUMEN|PBPRIME|LNERGO|ZRRIFLE|JMWAVE|LIENVOY|LIEMPTY|LIRING|LITAMIL|LIOOZE|LIONION|LICOOKY|LITEMPO|LIERODE|LIFEAT|AMLASH|AMSPELL|AMBUD|AMWORLD|AMTRUNK|AMOT|AMCARBON|AMMUG|AMBIDDY|AMCLEVE|AMHALF|QKENCHANT|QJWIN|KUDESK|KUJUMP|DYVOUR|HTLINGUAL|GPFLOOR|SMOTH|WUBRINY|ZRCLIP|JMZIP|JMATE|KMSTONE)\b")
PLACE = re.compile(r"\b(?:MEXICO|CUBA|HAVANA|MIAMI|NEW ORLEANS|DALLAS|MOSCOW|MINSK|PARIS|LONDON|MADRID|ROME|TOKYO|SAIGON|VIETNAM|CARACAS|VENEZUELA|GUATEMALA|PANAMA|COSTA RICA|NICARAGUA|MANAGUA|SANTO DOMINGO|DOMINICAN|HAITI|BRAZIL|ARGENTINA|CHILE|PERU|BOLIVIA|URUGUAY|SPAIN|FRANCE|ITALY|GERMANY|BONN|BERLIN|VIENNA|GENEVA|STOCKHOLM|HELSINKI|CANADA|MONTREAL|TORONTO|JAPAN|KOREA|LAOS|CAMBODIA|INDIA|ISRAEL|EGYPT|ALGERIA|CONGO|WASHINGTON|NEW YORK|CHICAGO|LOS ANGELES|TAMPA|KEY WEST|JMWAVE)\b")
PERSON = re.compile(r"\b[A-Z][A-Z'\-]{2,},\s+[A-Z][A-Z]{2,}|\b(?:MR|MRS|MISS|DR|GEN|COL|MAJ|CAPT)\.?\s+[A-Z][A-Z]{3,}")
NUMBER = re.compile(r"\b\d{2,3}-\d{3,}|\b\d{5,}\b")
KINDS = [("names", "People named"), ("code", "Code names"), ("places", "Places"), ("numbers", "File and phone numbers"), ("other", "Other text")]


def kind_of(t):
    """Return (kind, where the telling words start) for a passage."""
    u = (t or "").upper()
    for k, rx in (("code", CRYPT), ("names", PERSON), ("numbers", NUMBER), ("places", PLACE)):
        m = rx.search(u)
        if m:
            return k, m.start()
    return "other", 0


def around(f, n=150):
    """The passage, trimmed so the words that set its kind are in view."""
    t, at = f.get("t") or "", f.get("_at", 0)
    if at > max(n - 60, 60):
        t = "…" + t[max(0, at - 40):]
    return t




def footer_html(mark_svg, NAME):
    REL = ["2017", "2018", "2021", "2022", "2023", "2025"]
    live = [("JFK files", "/c/jfk/"), ("Epstein files", "/c/epstein/"), ("Mueller report", "/c/mueller/"), ("Pentagon Papers", "/c/pentagon-papers/")]
    col = lambda h, items, all_=None: f'<div><h4>{h}</h4>' + "".join(f'<a href="{u}">{t}</a>' for t, u in items) + (f'<a class="all" href="{all_[1]}">{all_[0]} →</a>' if all_ else "") + "</div>"
    return (f'<footer class="foot2"><div class="w"><div class="top"><div><a class="logo" href="/" style="color:#fff">{mark_svg(28, "#fff", "#0F172A")}{NAME}</a>'
            f'<p style="font-size:14px;margin:16px 0 0;max-width:22em">Every release of a government record, compared with the one before it. Independent, not a government website.</p>'
            f'<p style="font-size:14px;margin-top:12px"><a href="mailto:contactunvault@gmail.com" style="text-decoration:underline">contactunvault@gmail.com</a></p></div>'
            + col("Changes", [("Biggest reveals", "/reveals/"), ("Hidden again", "/hidden/"), ("Round trips", "/round-trips/"), ("Browse records", "/browse/")], ("Search", "/search/"))
            + col("Explore by", [("People", "/names/"), ("Topics", "/topics/"), ("Agencies", "/agency/cia/"), ("File numbers", "/files/"), ("Timeline", "/timeline/")])
            + col("Collections", live, ("All collections", "/collections/"))
            + col("About", [("Method", "/how/"), ("Corrections", "mailto:contactunvault@gmail.com"), ("Source code", "https://github.com/nimammovahedi-del/release-delta")])
            + '</div><div class="rows"><div><b>Releases</b>' + "".join(f'<a href="/release/{y}/">{y}</a>' for y in REL)
            + '</div><div><b>Agencies</b>' + "".join(f'<a href="/agency/{s}/">{n}</a>' for n, s in [("CIA", "cia"), ("FBI", "fbi"), ("Army", "army"), ("NSA", "nsa"), ("State Department", "state-department"), ("White House", "white-house"), ("Church Committee", "senate-church-committee"), ("House Select Committee", "house-select-committee")])
            + '</div></div><div class="legal"><span>Overlain compares public releases. It shows what changed, not why.</span><span><a href="/how/">Sources and methods</a></span></div>'
            + f'<div class="bigw" aria-hidden="true">{NAME}</div></div></footer>')


def run(L):
    E, short, title_of, agency, KIND, BAND, page, NAME, kc = (L[k] for k in ("E", "short", "title_of", "agency", "KIND", "BAND", "page", "NAME", "kc"))
    DIST, recs, finds = L["DIST"], L["recs"], L["finds"]
    REL = ["2017", "2018", "2021", "2022", "2023", "2025"]



    def write(path, title, body, desc):
        page(path, title, body, desc=desc, active=path, full=True)

    def href(r, c):
        return f'/r/{r["rif"]}/#{c["old"]}-{c["new"]}'

    for mode in ("r", "h"):
        ks = ("r",) if mode == "r" else ("h", "hi")
        items = sorted([x for x in finds if x[0]["k"] in ks and x[0]["b"] >= 2 and len(x[0].get("t") or "") >= (12 if mode == "r" else 4)],
                       key=lambda x: (-x[0]["b"], -x[0]["s"]))
        for x in items:
            x[0]["_kind"], x[0]["_at"] = kind_of(x[0].get("t"))
        # one per record
        seen, per = set(), []
        for x in items:
            if x[1]["rif"] not in seen:
                seen.add(x[1]["rif"]); per.append(x)
        nrec = len(per)
        kcount = collections.Counter(x[0]["_kind"] for x in items)
        ycount = collections.Counter(x[2]["new"] for x in per)
        acount = collections.Counter(agency(x[1]["meta"]) for x in per)
        word = "Biggest reveals" if mode == "r" else "Hidden again"
        verb = "revealed" if mode == "r" else "hidden again"
        slug = "reveals" if mode == "r" else "hidden"
        lede = ("Text that one release covered and a later release shows, sorted so you can start with what matters." if mode == "r"
                else "Text that could be read in one release and is covered in a later one. Some are real re-redactions, some are scan differences.")
        strip = (f'<div class="lab-strip">' + "".join(f'<div><b>{v:,}</b><span>{t}</span></div>' for v, t in
                 [(nrec, "records"), (len(items), f"notable passages {verb}"), (kcount["names"], "with a person's name"), (kcount["code"] + kcount["numbers"], "code names and numbers")]) + "</div>")
        head = (f'<div class="lab-band"><div class="w"><p class="crumbs"><a href="/collections/">Collections</a> / <a href="/c/jfk/">JFK files</a> / <span>{word}</span></p>'
                f'<h1>{word}</h1><p class="lede">{lede}</p></div></div><div class="w">{strip}')

        def irow(x, q=True):
            f, r, c = x
            return (f'<a href="{href(r, c)}"><span class="tt">{E(short(title_of(r), 80))}</span><span class="bd"><span class="chip b{f["b"]}">{BAND[f["b"]]}</span></span>'
                    f'<span class="mm">{r["rif"]} · {E(agency(r["meta"]))} · {c["old"]} → {c["new"]}</span>'
                    + (f'<span class="qq"><span class="q {kc(f["k"])}">{E(short(around(f), 150))}</span></span>' if q else "") + "</a>")

        def bykind(k, n):
            out, s = [], set()
            for x in items:
                if x[0]["_kind"] == k and x[1]["rif"] not in s:
                    s.add(x[1]["rif"]); out.append(x)
                if len(out) >= n:
                    break
            return out

        # ---------- Option A: hub with tabs ----------
        def tabset(gid, tabs, small=False):
            btn = "".join(f'<button class="pill" role="tab" aria-selected="{"true" if i == 0 else "false"}" aria-controls="{gid}-{i}">{E(t)}{f"<small>{n:,}</small>" if n else ""}</button>'
                          for i, (t, n, _) in enumerate(tabs))
            pan = "".join(f'<div class="panel" id="{gid}-{i}" role="tabpanel"{"" if i == 0 else " hidden"}>{html}</div>' for i, (_, _, html) in enumerate(tabs))
            return f'<div class="{"sub" if small else "pills"}" role="tablist" data-tabs>{btn}</div>{pan}'

        top3 = per[:3]
        new25 = [x for x in per if x[2]["new"] == ("2025" if mode == "r" else "2018")][:3]
        cards = []
        for title, xs, links in [
            ("Most important", top3, [("Round trips", "/round-trips/"), ("Timeline", "/timeline/")]),
            (f'From the {"2025" if mode == "r" else "2018"} release', new25, [(y, f"/release/{y}/") for y in REL[1:]]),
            ("People named", bykind("names", 3), [("All people", "/names/"), ("Topics", "/topics/")]),
        ]:
            pv = "".join(f'<p><span class="q {kc(f["k"])}">{E(short(around(f, 70), 70))}</span></p>' for f, _, _ in xs)
            cards.append(f'<div class="lcard"><div class="pv">{pv}</div><h3>{title}<span>→</span></h3><div class="cs">' + "".join(f'<a href="{u}">{t} →</a>' for t, u in links) + "</div></div>")
        overview = (f'<div class="lab-h"><div><div class="eyebrow">Main routes</div><h2>Start here</h2></div></div><div class="cards3">{"".join(cards)}</div>'
                    f'<div class="two"><div><div class="lab-h"><div><div class="eyebrow">People</div><h2>Names {verb}</h2></div></div><div class="ilist">{"".join(irow(x) for x in bykind("names", 6))}</div></div>'
                    f'<div><div class="lab-h"><div><div class="eyebrow">Tradecraft</div><h2>Code names and numbers</h2></div></div><div class="ilist">{"".join(irow(x) for x in (bykind("code", 3) + bykind("numbers", 3)))}</div></div></div>')
        byrel = tabset(f"{slug}rel", [(y, ycount[y], f'<div class="ilist">{"".join(irow(x) for x in [p for p in per if p[2]["new"] == y][:20])}</div>') for y in REL if ycount[y]], True)
        ags = [a for a, _ in acount.most_common(8)]
        byag = tabset(f"{slug}ag", [(a, acount[a], f'<div class="ilist">{"".join(irow(x) for x in [p for p in per if agency(p[1]["meta"]) == a][:20])}</div>') for a in ags], True)
        bykd = tabset(f"{slug}kd", [(t, kcount[k], f'<div class="ilist">{"".join(irow(x) for x in bykind(k, 20))}</div>') for k, t in KINDS], True)
        extra = []
        if mode == "h":
            extra = [("Round trips", 0, '<p class="cnt" style="margin-top:20px">Passages shown, covered, then shown again. <a href="/round-trips/">Open the full list →</a></p>')]
        # ---------- Option C: filter rail + grouped by record ----------
        grp = collections.OrderedDict()
        for x in items:
            g = grp.setdefault(x[1]["rif"], [x[1], []])
            g[1].append(x)
        data = []
        for rif, (r, xs) in list(grp.items())[:2000]:
            data.append({"u": href(r, xs[0][2]), "t": short(title_of(r), 90), "id": rif, "a": agency(r["meta"]), "y": sorted({x[2]["new"] for x in xs}),
                         "b": max(x[0]["b"] for x in xs), "k": sorted({x[0]["_kind"] for x in xs}), "n": len(xs),
                         "q": [short(around(x[0], 140), 140) for x in xs[:3]]})
        cnt = lambda key, vals: collections.Counter(v for d in data for v in (d[key] if isinstance(d[key], list) else [d[key]]))
        cy, ca, cb, ck = cnt("y", 0), cnt("a", 0), cnt("b", 0), cnt("k", 0)
        box = lambda h, name, opts: f'<div><h4>{h}</h4>' + "".join(f'<label><span style="color:var(--ink);font-size:14px"><input type="checkbox" name="{name}" value="{v}">{E(t)}</span><span>{n:,}</span></label>' for v, t, n in opts) + "</div>"
        rail = ('<aside class="rail"><label for="cq" class="rail-l">Filter by word</label><input class="hs-in" id="cq" type="search" placeholder="e.g. Havana…" style="font:inherit;padding:10px 12px;border:var(--line)">'
                + box("Importance", "b", [(3, "Major", cb[3]), (2, "Notable", cb[2])])
                + box("Release", "y", [(y, y, cy[y]) for y in REL if cy[y]])
                + box("Kind", "k", [(k, t, ck[k]) for k, t in KINDS if ck[k]])
                + box("Agency", "a", [(a, a, n) for a, n in ca.most_common(9) if a][:8]) + "</aside>")
        every = (f'<div class="lay">{rail}<div><p class="cnt" id="ccount" aria-live="polite"></p><div id="clist"></div><button class="btn" id="cmore" type="button">Show 20 more</button></div></div>'
                 f'<script type="application/json" id="cdata" data-mode="{mode}">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>')
        body = head + tabset(f"{slug}A", [("Overview", 0, overview), ("Every record" if len(grp) <= 2000 else "Top 2,000 records", len(data), every), ("By release", 0, byrel), ("By agency", 0, byag), ("By kind", 0, bykd)] + extra) + "</div>"
        write(f"/{slug}/", f"{word} · {NAME}", body, f"{len(items):,} notable passages {verb} across the JFK releases, by kind, release and agency.")
