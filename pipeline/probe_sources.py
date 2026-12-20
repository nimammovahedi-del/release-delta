"""Source checks for planned collections, run from GitHub Actions (this repo's container cannot reach these hosts).
Writes runs/probe-sources.json. Honest research-bot User-Agent; nothing is evaded.

1. NARA RFK and MLK 2025 release pages: PDF links per tranche, record numbers (RIF) in filenames,
   overlap with the JFK index, and RFK filenames that appear in more than one tranche.
2. CIA CREST: does a reading-room search answer the runner, or redirect to the home page?
3. archive.org CREST mirror (collection cia-collection): advancedsearch rows, and title+date duplicates.
"""
import collections, json, os, re, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Overlain research bot (+https://github.com/nimammovahedi-del/release-delta)"
RIF = re.compile(r"\d{3}-\d{5}-\d{5}")
OUT = {}


def get(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/json,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, url, e.read()[:2000]
    except Exception as e:  # noqa: BLE001
        return -1, url, repr(e).encode()


def pdf_links(html, base):
    links = set()
    for h in re.findall(r'href="([^"]+\.pdf)"', html, re.I):
        links.add(urllib.parse.urljoin(base, h))
    return sorted(links)


jfk = set(json.load(open(os.path.join(ROOT, "index/meta.json"))))
for name, url in (("rfk", "https://www.archives.gov/research/rfk"), ("mlk", "https://www.archives.gov/research/mlk")):
    st, final, body = get(url)
    html = body.decode("utf-8", "replace")
    pages = sorted({urllib.parse.urljoin(url, h) for h in re.findall(r'href="([^"]*/research/%s/[^"#]*)"' % name, html)})
    res = {"status": st, "final": final, "bytes": len(body), "subpages": pages[:60]}
    links = pdf_links(html, url)
    for p in pages[:40]:
        if p.rstrip("/") == url.rstrip("/"):
            continue
        time.sleep(1.5)
        s2, _, b2 = get(p)
        if s2 == 200:
            links += pdf_links(b2.decode("utf-8", "replace"), p)
    links = sorted(set(links))
    by_tranche = collections.defaultdict(list)
    for l in links:
        m = re.search(r"/releases/(\d{4})/(\d{4})/", l)
        by_tranche["/".join(m.groups()) if m else "other"].append(l)
    rifs = {r for l in links for r in RIF.findall(l)}
    fn = collections.defaultdict(set)
    for t, ls in by_tranche.items():
        for l in ls:
            fn[l.rsplit("/", 1)[-1].lower()].add(t)
    res.update({"pdfs": len(links), "tranches": {t: len(v) for t, v in by_tranche.items()},
                "sample": links[:15], "rif_in_filename": len(rifs), "rif_in_jfk_index": len(rifs & jfk),
                "rif_sample": sorted(rifs)[:20], "rif_jfk_sample": sorted(rifs & jfk)[:20],
                "same_filename_in_2plus_tranches": sum(len(v) > 1 for v in fn.values()),
                "same_filename_sample": [k for k, v in fn.items() if len(v) > 1][:20]})
    OUT[name] = res
    with open(os.path.join(ROOT, f"runs/probe-{name}-links.txt"), "w") as f:
        f.write("\n".join(links))

st, final, body = get("https://www.cia.gov/readingroom/search/site/vietnam")
OUT["crest_search"] = {"status": st, "final": final, "bytes": len(body), "has_results": b"/readingroom/document/" in body}
time.sleep(1.5)
st, final, body = get("https://www.cia.gov/readingroom/document/cia-rdp80b01676r001900160013-3")
OUT["crest_document"] = {"status": st, "final": final, "bytes": len(body), "has_pdf": b".pdf" in body}

q = urllib.parse.urlencode([("q", "collection:cia-collection"), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "date"),
                            ("rows", "2000"), ("page", "1"), ("output", "json")])
st, final, body = get("https://archive.org/advancedsearch.php?" + q, 180)
ia = {"status": st, "bytes": len(body)}
try:
    j = json.loads(body)
    docs = j["response"]["docs"]
    ia["numFound"] = j["response"]["numFound"]
    ia["sample"] = docs[:5]
    groups = collections.defaultdict(list)
    for d in docs:
        t = re.sub(r"[^a-z0-9 ]", "", str(d.get("title", "")).lower()).strip()
        if len(t) > 25:
            groups[(t, str(d.get("date", ""))[:10])].append(d["identifier"])
    dups = [(k, v) for k, v in groups.items() if len(v) > 1]
    ia["dup_groups_in_first_2000"] = len(dups)
    ia["dup_sample"] = [{"title": k[0], "date": k[1], "ids": v[:4]} for k, v in dups[:15]]
except Exception as e:  # noqa: BLE001
    ia["error"] = repr(e)[:300]
    ia["body"] = body[:300].decode("utf-8", "replace")
OUT["archive_org_crest"] = ia

with open(os.path.join(ROOT, "runs/probe-sources.json"), "w") as f:
    json.dump(OUT, f, indent=1)
print(json.dumps(OUT, indent=1)[:6000])
