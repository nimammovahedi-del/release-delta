"""Design lab: alternative layouts for Biggest reveals and Hidden again.

Only runs when LAB=1. Writes /lab/<option>-<list>/ pages into dist for screenshots.
"""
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
    t = (t or "").upper()
    if CRYPT.search(t):
        return "code"
    if PERSON.search(t):
        return "names"
    if NUMBER.search(t):
        return "numbers"
    if PLACE.search(t):
        return "places"
    return "other"


CSS = """
<style>
.lab-band{background:var(--brbg);border-bottom:var(--line)}
.lab-band .w{padding:56px 0 96px}
.lab-band h1{font-size:clamp(44px,6vw,84px);letter-spacing:-.035em;line-height:1;margin:10px 0 16px}
.lab-band .lede{max-width:40em;color:var(--mu);font-size:19px}
.lab-strip{display:grid;grid-template-columns:repeat(4,1fr);background:#fff;border:var(--line);margin-top:-56px;box-shadow:0 10px 30px rgba(15,23,42,.06)}
.lab-strip div{padding:20px 24px;border-left:var(--line)}.lab-strip div:first-child{border-left:0}
.lab-strip b{display:block;font-size:34px;font-weight:500;letter-spacing:-.02em}.lab-strip span{font-size:13px;color:var(--mu)}
.pills{display:flex;flex-wrap:wrap;gap:8px;margin:28px 0 8px}
.pill{font:inherit;font-size:14px;padding:7px 14px;border:1px solid var(--ln);background:#fff;border-radius:999px;cursor:pointer;color:var(--ink);text-decoration:none}
.pill[aria-selected=true],.pill.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.pill small{opacity:.6;margin-left:6px}
.sub{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 18px}.sub .pill{font-size:13px;padding:5px 11px}
.lab-h{display:flex;justify-content:space-between;align-items:baseline;margin:52px 0 16px;gap:20px}
.lab-h h2{font-size:clamp(28px,3vw,40px);letter-spacing:-.025em;font-weight:500;margin:0}
.lab-h a{font-size:14px;color:var(--ink)}
.eyebrow{font-size:13px;color:var(--acc);letter-spacing:.01em}.eyebrow:before{content:"++ ";opacity:.7}
.cards3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.lcard{border:var(--line);background:#fff;padding:20px;display:flex;flex-direction:column;gap:10px}
.lcard h3{margin:0;font-size:19px;font-weight:500;letter-spacing:-.01em;display:flex;justify-content:space-between}
.lcard .pv{background:var(--so);border:var(--line);padding:12px;display:flex;flex-direction:column;gap:8px;min-height:150px}
.lcard .pv p{margin:0;font-size:13px;line-height:1.35}
.lcard .cs{display:flex;flex-wrap:wrap;gap:6px;margin-top:auto}
.lcard .cs a{font-size:12px;padding:3px 9px;border:1px solid var(--ln);border-radius:999px;color:var(--ink);text-decoration:none}
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px}
.ilist{border:var(--line);background:#fff}
.ilist a{display:grid;grid-template-columns:1fr auto;gap:4px 14px;padding:14px 16px;border-top:var(--line);color:var(--ink);text-decoration:none}
.ilist a:first-child{border-top:0}.ilist a:hover{background:var(--so)}
.ilist .tt{font-size:15px;line-height:1.35}.ilist .mm{font-size:12px;color:var(--mu);font-family:var(--mono,monospace);grid-column:1}
.ilist .qq{grid-column:1/-1;font-size:14px}
.ilist .bd{grid-row:1;grid-column:2}
.dgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.dcard{border:var(--line);background:#fff;padding:18px;display:flex;flex-direction:column;gap:10px;color:var(--ink);text-decoration:none}
.dcard:hover{border-color:var(--ink)}
.dcard .q{font-size:17px;line-height:1.4}
.dcard .mm{font-size:12px;color:var(--mu);margin-top:auto}
.dcard .tt{font-size:14px}
.more{margin-top:14px}.more summary{cursor:pointer;font-size:14px;display:inline-block;padding:8px 14px;border:var(--line);background:#fff}
.lay{display:grid;grid-template-columns:260px minmax(0,1fr);gap:40px;margin-top:36px}
.rail{position:sticky;top:90px;align-self:start;display:flex;flex-direction:column;gap:22px}
.rail h4{margin:0 0 8px;font-size:13px;color:var(--mu);font-weight:500}
.rail label{display:flex;justify-content:space-between;gap:10px;font-size:14px;padding:4px 0;cursor:pointer}
.rail label span{color:var(--mu);font-size:12px}
.rail input{margin-right:8px;accent-color:var(--ink)}
.grp{border:var(--line);background:#fff;padding:18px 20px;margin-bottom:12px}
.grp .gh{display:flex;justify-content:space-between;gap:14px;align-items:flex-start}
.grp .gh a{font-size:17px;color:var(--ink);text-decoration:none;font-weight:500}
.grp .gm{font-size:12px;color:var(--mu);margin:4px 0 10px;font-family:var(--mono,monospace)}
.grp ul{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:6px}
.grp li{font-size:14px}
.cnt{font-size:14px;color:var(--mu);margin:0 0 14px}
.panel[hidden]{display:none}
.foot2{background:#0F172A;color:#CBD5E1;margin-top:96px;overflow:hidden}
.foot2 a{color:#CBD5E1;text-decoration:none}.foot2 a:hover{color:#fff}
.foot2 .top{display:grid;grid-template-columns:1.3fr repeat(4,1fr);gap:28px;padding:64px 0 40px}
.foot2 h4{color:#fff;font-size:14px;font-weight:500;margin:0 0 14px}
.foot2 .top a{display:block;font-size:14px;padding:5px 0}
.foot2 .top a.all{color:#fff;margin-top:6px}
.foot2 .rows{border-top:1px solid #1E293B;padding:20px 0;display:flex;flex-direction:column;gap:10px}
.foot2 .rows div{display:flex;flex-wrap:wrap;gap:6px 20px;font-size:14px}
.foot2 .rows b{color:#fff;font-weight:500;min-width:84px}
.foot2 .legal{border-top:1px solid #1E293B;padding:18px 0;font-size:13px;color:#94A3B8;display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}
.foot2 .bigw{font-size:min(19vw,300px);font-weight:600;letter-spacing:-.06em;line-height:.8;color:#1E293B;margin:10px 0 -40px;white-space:nowrap}
@media (max-width:1000px){.cards3,.dgrid{grid-template-columns:1fr 1fr}.lay{grid-template-columns:1fr}.rail{position:static}.foot2 .top{grid-template-columns:1fr 1fr}}
@media (max-width:700px){.cards3,.dgrid,.two{grid-template-columns:1fr}.lab-strip{grid-template-columns:1fr 1fr}.lab-strip div:nth-child(3){border-left:0}.lab-strip div{border-top:var(--line)}}
</style>"""

JS_TABS = """<script>
document.querySelectorAll('[data-tabs]').forEach(function(g){var bs=g.querySelectorAll('[role=tab]');bs.forEach(function(b){b.addEventListener('click',function(){bs.forEach(function(x){x.setAttribute('aria-selected',x===b);var p=document.getElementById(x.getAttribute('aria-controls'));if(p)p.hidden=x!==b;});});});});
document.querySelectorAll('[data-filter]').forEach(function(g){var bs=g.querySelectorAll('.pill');bs.forEach(function(b){b.addEventListener('click',function(){bs.forEach(function(x){x.classList.toggle('on',x===b)});var y=b.dataset.y;document.querySelectorAll('[data-y]').forEach(function(el){if(el.classList.contains('pill'))return;el.hidden=!!y&&el.dataset.y!==y;});});});});
</script>"""


def run(L):
    E, short, title_of, agency, KIND, BAND, page, NAME, kc = (L[k] for k in ("E", "short", "title_of", "agency", "KIND", "BAND", "page", "NAME", "kc"))
    DIST, recs, finds = L["DIST"], L["recs"], L["finds"]
    REL = ["2017", "2018", "2021", "2022", "2023", "2025"]

    def footer2():
        live = [("JFK files", "/c/jfk/"), ("Epstein files", "/c/epstein/"), ("Mueller report", "/c/mueller/"), ("Pentagon Papers", "/c/pentagon-papers/")]
        col = lambda h, items, all_=None: f'<div><h4>{h}</h4>' + "".join(f'<a href="{u}">{t}</a>' for t, u in items) + (f'<a class="all" href="{all_[1]}">{all_[0]} →</a>' if all_ else "") + "</div>"
        return (f'<footer class="foot2"><div class="w"><div class="top"><div><a class="logo" href="/" style="color:#fff">{L["mark_svg"](28, "#fff", "#0F172A")}{NAME}</a>'
                f'<p style="font-size:14px;margin:16px 0 0;max-width:22em">Every release of a government record, compared with the one before it. Independent, not a government website.</p>'
                f'<p style="font-size:14px;margin-top:12px"><a href="mailto:contactunvault@gmail.com" style="text-decoration:underline">contactunvault@gmail.com</a></p></div>'
                + col("Changes", [("Biggest reveals", "/reveals/"), ("Hidden again", "/hidden/"), ("Round trips", "/round-trips/"), ("Browse records", "/browse/")], ("Search", "/search/"))
                + col("Explore by", [("People", "/names/"), ("Topics", "/topics/"), ("Agencies", "/agency/cia/"), ("File numbers", "/files/"), ("Timeline", "/timeline/")])
                + col("Collections", live, ("All collections", "/collections/"))
                + col("About", [("How it works", "/how/"), ("Corrections", "mailto:contactunvault@gmail.com"), ("Source code", "https://github.com/nimammovahedi-del/release-delta")])
                + '</div><div class="rows"><div><b>Releases</b>' + "".join(f'<a href="/release/{y}/">{y}</a>' for y in REL)
                + '</div><div><b>Agencies</b>' + "".join(f'<a href="/agency/{s}/">{n}</a>' for n, s in [("CIA", "cia"), ("FBI", "fbi"), ("Army", "army"), ("NSA", "nsa"), ("State Department", "state-department"), ("White House", "white-house"), ("Church Committee", "senate-church-committee"), ("House Select Committee", "house-select-committee")])
                + '</div></div><div class="legal"><span>Overlain compares public releases. It shows what changed, not why.</span><span><a href="/how/">Sources and methods</a></span></div>'
                + f'<div class="bigw" aria-hidden="true">{NAME}</div></div></footer>')

    def write(path, title, body):
        page(path, title, CSS + body + JS_TABS, full=True)
        fp = os.path.join(DIST, path.strip("/"), "index.html")
        h = open(fp).read()
        h = re.sub(r'<footer class="foot">.*?</footer>', footer2(), h, flags=re.S).replace("<head>", '<head><meta name="robots" content="noindex">', 1)
        open(fp, "w").write(h)

    def href(r, c):
        return f'/r/{r["rif"]}/#{c["old"]}-{c["new"]}'

    for mode in ("r", "h"):
        ks = ("r",) if mode == "r" else ("h", "hi")
        items = sorted([x for x in finds if x[0]["k"] in ks and x[0]["b"] >= 2 and len(x[0].get("t") or "") >= (12 if mode == "r" else 4)],
                       key=lambda x: (-x[0]["b"], -x[0]["s"]))
        for x in items:
            x[0]["_kind"] = kind_of(x[0].get("t"))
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
                    + (f'<span class="qq"><span class="q {kc(f["k"])}">{E(short(f["t"], 150))}</span></span>' if q else "") + "</a>")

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
            ("Most important" if mode == "r" else "Most likely real", top3, [("Top 100", "#"), ("Major only", "#")]),
            (f'From the {"2025" if mode == "r" else "2018"} release', new25, [(y, "#") for y in REL[1:]]),
            ("People named", bykind("names", 3), [("All people", "/names/"), ("Code names", "#")]),
        ]:
            pv = "".join(f'<p><span class="q {kc(f["k"])}">{E(short(f["t"], 70))}</span></p>' for f, _, _ in xs)
            cards.append(f'<div class="lcard"><div class="pv">{pv}</div><h3>{title}<span>→</span></h3><div class="cs">' + "".join(f'<a href="{u}">{t} →</a>' for t, u in links) + "</div></div>")
        overview = (f'<div class="lab-h"><div><div class="eyebrow">Main routes</div><h2>Start here</h2></div></div><div class="cards3">{"".join(cards)}</div>'
                    f'<div class="two"><div><div class="lab-h"><div><div class="eyebrow">People</div><h2>Names {verb}</h2></div><a href="#">All →</a></div><div class="ilist">{"".join(irow(x) for x in bykind("names", 6))}</div></div>'
                    f'<div><div class="lab-h"><div><div class="eyebrow">Tradecraft</div><h2>Code names and numbers</h2></div><a href="#">All →</a></div><div class="ilist">{"".join(irow(x) for x in (bykind("code", 3) + bykind("numbers", 3)))}</div></div></div>')
        top100 = f'<div class="ilist" style="margin-top:20px">{"".join(irow(x) for x in per[:100])}</div>'
        byrel = tabset(f"{slug}rel", [(y, ycount[y], f'<div class="ilist">{"".join(irow(x) for x in [p for p in per if p[2]["new"] == y][:20])}</div>') for y in REL if ycount[y]], True)
        ags = [a for a, _ in acount.most_common(8)]
        byag = tabset(f"{slug}ag", [(a, acount[a], f'<div class="ilist">{"".join(irow(x) for x in [p for p in per if agency(p[1]["meta"]) == a][:20])}</div>') for a in ags], True)
        bykd = tabset(f"{slug}kd", [(t, kcount[k], f'<div class="ilist">{"".join(irow(x) for x in bykind(k, 20))}</div>') for k, t in KINDS], True)
        extra = []
        if mode == "h":
            extra = [("Round trips", 0, '<p class="cnt" style="margin-top:20px">Passages shown, covered, then shown again. <a href="/round-trips/">Open the full list →</a></p>')]
        bodyA = head + tabset(f"{slug}A", [("Overview", 0, overview), ("Top 100", 0, top100), ("By release", 0, byrel), ("By agency", 0, byag), ("By kind", 0, bykd)] + extra) + "</div>"
        write(f"/lab/a-{slug}/", f"A · {word} · {NAME}", bodyA)

        # ---------- Option B: digest by kind ----------
        filt = '<div class="pills" data-filter><button class="pill on" data-y="">All releases</button>' + "".join(f'<button class="pill" data-y="{y}">{y}<small>{ycount[y]:,}</small></button>' for y in REL if ycount[y]) + "</div>"
        secs = []
        for k, t in KINDS:
            xs = bykind(k, 18)
            if not xs:
                continue
            card = lambda x: (f'<a class="dcard" data-y="{x[2]["new"]}" href="{href(x[1], x[2])}"><span class="chip b{x[0]["b"]}" style="align-self:flex-start">{BAND[x[0]["b"]]}</span>'
                              f'<span class="q {kc(x[0]["k"])}">{E(short(x[0]["t"], 110))}</span><span class="tt">{E(short(title_of(x[1]), 70))}</span>'
                              f'<span class="mm">{E(agency(x[1]["meta"]))} · {x[2]["old"]} → {x[2]["new"]}</span></a>')
            secs.append(f'<section><div class="lab-h"><div><div class="eyebrow">{kcount[k]:,} passages</div><h2>{t}</h2></div><a href="#">See all {kcount[k]:,} →</a></div>'
                        f'<div class="dgrid">{"".join(card(x) for x in xs[:6])}</div>'
                        f'<details class="more"><summary>Show 12 more</summary><div class="dgrid" style="margin-top:14px">{"".join(card(x) for x in xs[6:])}</div></details></section>')
        bodyB = head + filt + "".join(secs) + "</div>"
        write(f"/lab/b-{slug}/", f"B · {word} · {NAME}", bodyB)

        # ---------- Option C: filter rail + grouped by record ----------
        grp = collections.OrderedDict()
        for x in items:
            g = grp.setdefault(x[1]["rif"], [x[1], []])
            g[1].append(x)
        data = []
        for rif, (r, xs) in list(grp.items())[:1500]:
            data.append({"u": href(r, xs[0][2]), "t": short(title_of(r), 90), "id": rif, "a": agency(r["meta"]), "y": sorted({x[2]["new"] for x in xs}),
                         "b": max(x[0]["b"] for x in xs), "k": sorted({x[0]["_kind"] for x in xs}), "n": len(xs),
                         "q": [short(x[0]["t"], 140) for x in xs[:3]]})
        cnt = lambda key, vals: collections.Counter(v for d in data for v in (d[key] if isinstance(d[key], list) else [d[key]]))
        cy, ca, cb, ck = cnt("y", 0), cnt("a", 0), cnt("b", 0), cnt("k", 0)
        box = lambda h, name, opts: f'<div><h4>{h}</h4>' + "".join(f'<label><span style="color:var(--ink);font-size:14px"><input type="checkbox" name="{name}" value="{v}">{E(t)}</span><span>{n:,}</span></label>' for v, t, n in opts) + "</div>"
        rail = ('<aside class="rail"><input class="hs-in" id="cq" placeholder="Filter by word" style="font:inherit;padding:10px 12px;border:var(--line)">'
                + box("Importance", "b", [(3, "Major", cb[3]), (2, "Notable", cb[2])])
                + box("Release", "y", [(y, y, cy[y]) for y in REL if cy[y]])
                + box("Kind", "k", [(k, t, ck[k]) for k, t in KINDS if ck[k]])
                + box("Agency", "a", [(a, a, n) for a, n in ca.most_common(9) if a][:8]) + "</aside>")
        jsC = """<script>(function(){var D=JSON.parse(document.getElementById('cdata').textContent),L=document.getElementById('clist'),C=document.getElementById('ccount'),P=document.getElementById('cmore'),n=20;
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
var KN={names:'People',code:'Code names',places:'Places',numbers:'Numbers',other:'Other'},BN={3:'Major',2:'Notable'};
function sel(nm){return [].map.call(document.querySelectorAll('input[name='+nm+']:checked'),function(i){return i.value})}
function draw(){var b=sel('b'),y=sel('y'),k=sel('k'),a=sel('a'),q=document.getElementById('cq').value.toUpperCase();
var R=D.filter(function(d){return(!b.length||b.indexOf(String(d.b))>=0)&&(!y.length||d.y.some(function(v){return y.indexOf(v)>=0}))&&(!k.length||d.k.some(function(v){return k.indexOf(v)>=0}))&&(!a.length||a.indexOf(d.a)>=0)&&(!q||(d.t+' '+d.q.join(' ')).toUpperCase().indexOf(q)>=0)});
C.textContent=R.length.toLocaleString()+' records';
L.innerHTML=R.slice(0,n).map(function(d){return '<div class="grp"><div class="gh"><a href="'+d.u+'">'+esc(d.t)+'</a><span class="chip b'+d.b+'">'+BN[d.b]+'</span></div><div class="gm">'+d.id+' · '+esc(d.a)+' · '+d.y.join(', ')+' · '+d.n+' passage'+(d.n>1?'s':'')+' · '+d.k.map(function(x){return KN[x]}).join(', ')+'</div><ul>'+d.q.map(function(t){return '<li><span class="q MODE">'+esc(t)+'</span></li>'}).join('')+'</ul></div>'}).join('');
P.hidden=R.length<=n;}
document.querySelectorAll('.rail input').forEach(function(i){i.addEventListener('input',function(){n=20;draw()})});P.addEventListener('click',function(){n+=20;draw()});draw();})();</script>""".replace("MODE", mode)
        bodyC = (head + f'<div class="lay">{rail}<div><p class="cnt" id="ccount"></p><div id="clist"></div><button class="btn" id="cmore" type="button">Show 20 more</button></div></div></div>'
                 f'<script type="application/json" id="cdata">{json.dumps(data, separators=(",", ":")).replace("</", "<\\/")}</script>{jsC}')
        write(f"/lab/c-{slug}/", f"C · {word} · {NAME}", bodyC)
