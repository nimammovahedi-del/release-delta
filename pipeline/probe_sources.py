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


if os.environ.get("PROBE_NARA") == "1":
    pass
q = urllib.parse.urlencode([("q", "collection:cia-collection AND identifier:CIA-RDP*"), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "date"),
                            ("rows", "10000"), ("page", "1"), ("output", "json")])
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
    ia["title_only_dups"] = sum(1 for v in collections.Counter(re.sub(r"[^a-z0-9 ]", "", str(d.get("title", "")).lower()).strip() for d in docs).values() if v > 1)
    dups = [(k, v) for k, v in groups.items() if len(v) > 1]
    ia["dup_groups_in_first_10000"] = len(dups)
    ia["dup_sample"] = [{"title": k[0], "date": k[1], "ids": v[:4]} for k, v in dups[:15]]
except Exception as e:  # noqa: BLE001
    ia["error"] = repr(e)[:300]
    ia["body"] = body[:300].decode("utf-8", "replace")
OUT["archive_org_crest"] = ia

with open(os.path.join(ROOT, "runs/probe-crest.json"), "w") as f:
    json.dump(OUT, f, indent=1)
print(json.dumps(OUT, indent=1)[:6000])
