"""Run one non-JFK collection end to end: download every version, compare the
configured pairs, rescore, render page images, upload them to R2.

Usage: python pipeline/collection.py SLUG
Reads collections/SLUG.json. Writes (relative to the repo root):
  results/SLUG/<doc>__<old>__<new>/delta.json   one per comparison
  results/SLUG/versions.json                    SHA-256, page count and source of every version
  results/SLUG/top.json                         strongest findings (from rescore)
  images/SLUG-manifest.json                     page image manifest, same shape as images/manifest.json
Page images go to R2 under SLUG/<key>/<page>.webp (skipped when NO_UPLOAD=1).

Environment: NO_UPLOAD=1 skips R2 (local runs and tests); FORCE=1 redoes comparisons that
already have a delta.json; WORK_DIR keeps downloads between runs (default /tmp/collection-SLUG).

Configs with a "discover" block (collections/epstein.json) list many documents, each with its own
versions: for every seed ID the pipeline finds the DOJ URL, asks the Wayback CDX API for the distinct
captures, and compares consecutive versions (earliest capture, latest capture, live file). Extra
environment: MAX_DOCS limits the number of seed files. results/SLUG/versions.json then also holds
"documents": per-file data set, version list and the reason a file was skipped.

Version ids must not be bare four-digit years: rescore.py applies a JFK-only rule to keys
whose third part is "2025". Use "2019-04" style ids.
"""
import collections, datetime, hashlib, json, os, re, shutil, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

BROWSER_UA = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
RETRIES = 3
CREST_UA = "Overlain research bot (+https://github.com/nimammovahedi-del/release-delta)"
FINAL = []              # [final url, status] of the last crest_get
HONEST_UA = [False]      # vault mode: identify as the research bot on every request, Wayback included
VAULT_BLOCKED = []       # set when vault.fbi.gov answers 401/403/429 or a non-PDF page; no further live requests
DISCOVER_ERRORS = []     # problems met while discovering documents; written to versions.json


def log(*a):
    print(*a, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def looks_like_pdf(path):
    import pymupdf
    with open(path, "rb") as f:
        if b"%PDF" not in f.read(1024):
            return False
    try:
        return pymupdf.open(path).page_count > 0
    except Exception:
        return False


SLEEP = 1.5          # seconds between requests to web.archive.org (tests set 0)
_last = [0.0]


def is_archive(url):
    return "archive.org" in url


def throttle(url):
    if SLEEP and (is_archive(url) or "cia.gov" in url or "vault.fbi.gov" in url):
        wait = _last[0] + SLEEP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()


def http_get(url, headers, timeout, sink=None, final=None):
    """GET with retries. Wayback hosts get a pause between requests and a longer backoff on 429/503."""
    last = None
    tries = RETRIES + (2 if is_archive(url) else 0)
    for attempt in range(tries):
        try:
            throttle(url)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if final is not None:
                    final[:] = [r.geturl(), r.status]
                if sink:
                    shutil.copyfileobj(r, sink)
                    return None
                return r.read()
        except ValueError:                 # not a usable URL at all: do not retry
            raise
        except Exception as e:
            last = e
            code = getattr(e, "code", None)
            if code in (404, 410) or (code in (401, 403) and not is_archive(url)):
                raise
            time.sleep((12 if code in (429, 503) else 3) * (attempt + 1) if tries > 1 else 0)
    raise last


def fetch(url, dest):
    """Download url (or copy a local path / file:// URL) to dest."""
    local = url[7:] if url.startswith("file://") else (url if os.path.exists(url) else None)
    if local:
        shutil.copyfile(local, dest)
        return
    headers = dict(BROWSER_UA)
    if "cia.gov" in url or "vault.fbi.gov" in url or (HONEST_UA[0] and is_archive(url)):
        headers["User-Agent"] = CREST_UA
    if "justice.gov" in url:
        headers["Cookie"] = "justiceGovAgeVerified=true"     # age-gate cookie (UNVERIFIED name)
    with open(dest + ".part", "wb") as fh:
        http_get(url, headers, 180, sink=fh)
    os.replace(dest + ".part", dest)


def download_part(urls, dest):
    """Try each URL (primary first, then fallbacks) until one gives a readable PDF."""
    if os.path.exists(dest) and looks_like_pdf(dest):
        return {"url": "(cached)", "tried": []}
    tried = []
    for url in urls:
        vault = urllib.parse.urlparse(url).hostname == "vault.fbi.gov"
        if vault and VAULT_BLOCKED:
            tried.append(f"{url}: skipped, vault.fbi.gov blocked us earlier")
            continue
        try:
            fetch(url, dest)
            if looks_like_pdf(dest):
                return {"url": url, "tried": tried}
            tried.append(f"{url}: not a readable PDF")
            if vault:
                VAULT_BLOCKED.append(url)
                DISCOVER_ERRORS.append(f"BLOCKED, stopped without trying to evade: vault.fbi.gov returned a non-PDF page for {url}")
        except Exception as e:
            tried.append(f"{url}: {type(e).__name__} {str(e)[:100]}")
            if vault and getattr(e, "code", None) in (401, 403, 429):
                VAULT_BLOCKED.append(url)
                DISCOVER_ERRORS.append(f"BLOCKED, stopped without trying to evade: HTTP {e.code} from {url}")
        log("  failed", tried[-1])
    raise RuntimeError("no source worked: " + " | ".join(tried))


def build_version(v, work):
    """Download all parts of a version and join them, in order, into work/<id>.pdf."""
    import pymupdf
    parts, info = [], []
    for i, src in enumerate(v["sources"]):
        dest = os.path.join(work, f"{v.get('tok', v['id'])}-part{i + 1}.pdf")
        got = download_part(src["urls"], dest)
        n = pymupdf.open(dest).page_count
        log(f"  {v.get('tok', v['id'])} part {i + 1} ({src.get('name', '')}): {n} pages from {got['url']}")
        parts.append(dest)
        info.append({"name": src.get("name", ""), "url": got["url"], "pages": n, "sha256": sha256(dest),
                     "bytes": os.path.getsize(dest)})
    out = os.path.join(work, v.get("tok", v["id"]) + ".pdf")
    if len(parts) == 1:
        shutil.copyfile(parts[0], out)
    else:
        doc = pymupdf.open()
        for p in parts:
            with pymupdf.open(p) as src:
                doc.insert_pdf(src)
        doc.save(out, garbage=3, deflate=True)
        doc.close()
    return out, {"id": v["id"], "date": v["date"], **({"doc": v["doc"]} if v.get("doc") else {}), "pages": pymupdf.open(out).page_count,
                 "sha256": sha256(out), "bytes": os.path.getsize(out), "parts": info}


# ---------------------------------------------------------------- per-document discovery (Epstein)

def sha1_b32(path):
    """Wayback CDX digest of a file: base32 SHA-1."""
    import base64
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return base64.b32encode(h.digest()).decode()


def cdx_rows(cdx_url):
    """Query the Wayback CDX API. Returns [{timestamp, statuscode, digest, length}] oldest first."""
    raw = http_get(cdx_url, {"User-Agent": CREST_UA if HONEST_UA[0] else BROWSER_UA["User-Agent"]}, 120).decode("utf-8", "replace").strip()
    if not raw:
        return []
    rows = json.loads(raw)
    keys = rows[0] if rows else []
    out = [dict(zip(keys, r)) for r in rows[1:]]
    out.sort(key=lambda r: r["timestamp"])
    return out


def capture_url(disc, timestamp, url):
    return disc["capture_url"].format(timestamp=timestamp, url=url)


def live_url(url):
    return url


def iso_date(timestamp):
    return f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}"


def pick_captures(rows):
    """From CDX rows (status 200, collapsed by digest) pick the earliest capture and the latest one
    whose digest differs. A digest seen first is kept at its first timestamp; the date of the latest
    version is therefore the first time the archive saw those bytes (a lower bound)."""
    first = []
    seen = set()
    for r in rows:
        if r["digest"] not in seen:
            seen.add(r["digest"])
            first.append(r)
    if not first:
        return [], 0
    picks = [first[0]]
    last_row = rows[-1] if rows[-1]["digest"] != first[0]["digest"] else next(
        (r for r in reversed(rows) if r["digest"] != first[0]["digest"]), None)
    if last_row:
        picks.append(next(r for r in first if r["digest"] == last_row["digest"]))
    return picks, len(first)


def discover_doc(disc, efta, hint, resolved):
    """Find the DOJ URL and Wayback captures of one file. Returns a dict with
    dataset, url, picks (list of CDX rows), n_distinct, or {"reason": ...}."""
    order = []
    near = sorted(resolved, key=lambda kv: abs(kv[0] - int(efta[4:])))
    for ds in ([hint] if hint else []) + [d for _, d in near] + list(disc.get("datasets", range(1, 13))):
        if ds not in order:
            order.append(ds)
    for ds in order:
        url = disc["url_pattern"].format(dataset=ds, efta=efta)
        rows = cdx_rows(disc["cdx"].format(url=url))
        rows = [r for r in rows if r.get("statuscode") == "200"]
        if rows:
            picks, n = pick_captures(rows)
            return {"dataset": ds, "url": url, "picks": picks, "n_distinct": n}
    return {"reason": "no status-200 Wayback capture under any data set (tried %s)" % ",".join(map(str, order))}


# ---------------------------------------------------------------- CIA CREST discovery

class Blocked(Exception):
    pass


def crest_get(url):
    """GET an HTML page from the CIA reading room (honest UA, throttled). Raises Blocked on 403/captcha."""
    try:
        body = http_get(url, {"User-Agent": CREST_UA, "Accept": "text/html,application/xhtml+xml",
                              "Accept-Language": "en-US,en;q=0.9"}, 60, final=FINAL).decode("utf-8", "replace")
    except Exception as e:
        if getattr(e, "code", None) in (401, 403, 429):
            raise Blocked(f"HTTP {e.code} from {url}")
        raise
    low = body[:6000].lower()
    if "captcha" in low or "just a moment" in low or "access denied" in low:
        raise Blocked(f"bot challenge page from {url}")
    return body


def norm_title(t):
    import html
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()


RESULT_RE = re.compile(r'href="(?:https://www\.cia\.gov)?/readingroom/document/([a-z0-9][a-z0-9-]*)"[^>]*>(.*?)</a>', re.S | re.I)


def parse_results(page):
    """[(doc_id, title_html)] from a search results page, in order, without repeats."""
    out, seen = [], set()
    for m in RESULT_RE.finditer(page):
        if m.group(1) not in seen and m.group(2).strip():
            seen.add(m.group(1))
            out.append((m.group(1).lower(), m.group(2)))
    return out


def parse_doc_page(page, doc_id):
    import html
    text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))
    months = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}

    def date_after(*labels):
        for label in labels:
            m = re.search(label + r"\s*:?\s*(\d{4})[/-](\d{2})[/-](\d{2})", text, re.I)
            if m:
                return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            m = re.search(label + r"\s*:?\s*([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", text, re.I)
            if m and m.group(1).lower() in months:
                return f"{m.group(3)}-{months[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
        return ""
    pdf = re.search(r'href="((?:https://www\.cia\.gov)?/readingroom/docs/[^"]+?\.pdf)"', page, re.I)
    url = pdf.group(1) if pdf else f"/readingroom/docs/{doc_id.upper()}.pdf"
    if url.startswith("/"):
        url = "https://www.cia.gov" + url
    return {"created": date_after("Document Creation Date", "Publication Date", "Creation Date"),
            "released": date_after("Release Decision Date", "Document Release Date"), "pdf": url}


def plan_crest(cfg, root, report):
    """Search the reading room for each seed topic, group hits by normalized title, look up the document
    page of every hit in a group with 2+ distinct CIA-RDP ids, regroup by title + document date, and keep
    groups that still have 2+ ids. Returns (documents, versions) like plan_discover."""
    disc = cfg["discover"]
    cap_pairs = int(os.environ.get("MAX_DOCS") or disc.get("max_groups", 150))
    pages = int(disc.get("pages_per_topic", 3))
    groups = {}
    hits = {}                      # doc_id -> {title, topics}
    stats = {"searches": 0, "hits": 0, "title_groups": 0, "doc_pages": 0}
    try:
        for topic in disc["topics"]:
            for pg in range(pages):
                url = disc["search_url"].format(query=urllib.request.quote(topic.lower())) + (f"?page={pg}" if pg else "")
                log("search", topic, "page", pg)
                try:
                    body = crest_get(url)
                    res = parse_results(body)
                    if not res:
                        links = sorted(set(re.findall(r'href="([^"]*readingroom/[^"]{0,80})"', body)))[:8]
                        DISCOVER_ERRORS.append(f"no results parsed for {topic!r} page {pg} ({url}): {len(body)} bytes, final={FINAL}, "
                                               f"title={re.findall(r'<title>(.*?)</title>', body, re.S)[:1]}, sample links={links}, "
                                               f"head={re.sub(chr(10) + '+', ' ', body[:200])!r}")
                except Blocked:
                    raise
                except Exception as e:
                    DISCOVER_ERRORS.append(f"search {topic!r} page {pg}: {type(e).__name__} {str(e)[:120]}")
                    break
                stats["searches"] += 1
                if not res:
                    break
                for did, title in res:
                    h = hits.setdefault(did, {"title": re.sub(r"<[^>]+>", "", title).strip(), "topics": []})
                    if topic not in h["topics"]:
                        h["topics"].append(topic)
        stats["hits"] = len(hits)
        by_title = {}
        for did, h in hits.items():
            nt = norm_title(h["title"])
            if len(nt.replace(" ", "")) >= 15:
                by_title.setdefault(nt, []).append(did)
        cands = {t: ids for t, ids in by_title.items() if len(ids) >= 2}
        stats["title_groups"] = len(cands)
        log(f"{len(hits)} hits, {len(cands)} title groups with 2+ ids")
        budget = int(disc.get("max_doc_pages", 700))
        for nt, ids in sorted(cands.items(), key=lambda kv: -len(kv[1])):
            for did in ids:
                if stats["doc_pages"] >= budget:
                    break
                try:
                    meta = parse_doc_page(crest_get(f"https://www.cia.gov/readingroom/document/{did}"), did)
                except Blocked:
                    raise
                except Exception as e:
                    DISCOVER_ERRORS.append(f"document page {did}: {type(e).__name__} {str(e)[:120]}")
                    continue
                stats["doc_pages"] += 1
                hits[did].update(meta)
                groups.setdefault((nt, meta["created"]), []).append(did)
    except Blocked as e:
        DISCOVER_ERRORS.append(f"BLOCKED, stopped without trying to evade: {e}")
        log("BLOCKED", e)
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    documents, versions = {}, []
    final = [(k, ids) for k, ids in groups.items() if len(ids) >= 2 and k[1]]
    final.sort(key=lambda kv: (-len(kv[1]), kv[0]))
    for (nt, created), ids in final[:cap_pairs]:
        key = re.sub(r"[^a-z0-9]+", "-", nt)[:40].strip("-") + "-" + hashlib.sha1(f"{nt}|{created}".encode()).hexdigest()[:6]
        ids = sorted(ids, key=lambda d: (hits[d].get("released") or created, d))
        if len(ids) > 2:
            ids = [ids[0], ids[-1]]
        info = {"efta": key, "title": hits[ids[0]]["title"], "document_date": created, "topics": hits[ids[0]]["topics"],
                "ids": ids, "versions": [], "skipped": None}
        documents[key] = info
        used = set()
        for did in ids:
            m = hits[did]
            date = m.get("released") or created or today
            vid = did if did not in used else did + "-b"
            used.add(vid)
            v = {"id": vid, "tok": f"{key}~{vid}", "doc": key, "date": date, "kind": "crest",
                 "label": f"CIA reading room copy {did.upper()}", "timestamp": "", "digest": "",
                 "sources": [{"name": "PDF", "urls": [m["pdf"]]}]}
            info["versions"].append({k: v[k] for k in ("id", "kind", "date", "timestamp", "digest", "label")})
            versions.append(v)
    DISCOVER_STATS.update(stats, groups_found=len(final), groups_kept=len(documents))
    return documents, versions


DISCOVER_STATS = {}


# ---------------------------------------------------------------- FBI Vault discovery (Wayback wildcard)

def vault_key(original):
    """(grouping key, document key) of a vault.fbi.gov URL: scheme, www and the at_download suffix are ignored."""
    u = re.sub(r"^https?://(www\.)?", "", original.strip().lower()).split("?")[0].split("#")[0]
    u = re.sub(r"/at_download/file$", "", u).rstrip("/")
    segs = [x for x in u.split("/")[1:] if x]
    slug = re.sub(r"[^a-z0-9]+", "-", "-".join(segs[-2:] if len(segs) > 1 and segs[-1] != segs[0] else segs[-1:]))[:46].strip("-")
    return u, (slug or "vault") + "-" + hashlib.sha1(u.encode()).hexdigest()[:6]


def cdx_vault_pages(disc):
    """Page through the Wayback wildcard listing of vault.fbi.gov PDFs. Yields rows as dicts."""
    resume = ""
    t0 = time.time()
    for page in range(int(disc.get("max_cdx_pages", 60))):
        if time.time() - t0 > float(disc.get("max_cdx_minutes", 90)) * 60:
            DISCOVER_ERRORS.append(f"CDX listing stopped after {page} pages: time budget used")
            return
        url = disc["cdx_list"] + (("&resumeKey=" + urllib.request.quote(resume)) if resume else "")
        log("cdx list page", page)
        for attempt in range(4):
            try:
                raw = http_get(url, {"User-Agent": CREST_UA}, 100).decode("utf-8", "replace")
                break
            except Exception as e:
                if attempt == 3 or getattr(e, "code", None) in (401, 403):
                    raise
                log("  cdx page failed, waiting", type(e).__name__, str(e)[:60])
                time.sleep(30 * (attempt + 1))
        lines = raw.split("\n")
        resume = ""
        if "" in [l.strip() for l in lines]:
            i = [l.strip() for l in lines].index("")
            resume = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
            lines = lines[:i]
        n = 0
        for line in lines:
            f = line.split()
            if len(f) == 4 and f[1].isdigit():
                n += 1
                yield {"original": f[0], "timestamp": f[1], "digest": f[2], "length": int(f[3]) if f[3].isdigit() else 0}
        DISCOVER_STATS["cdx_pages"] = page + 1
        if not resume or not n:
            return


def plan_vault(cfg, root, report):
    """List archived vault.fbi.gov PDFs, keep URLs with 2+ distinct digests, rank them (latest capture
    after 2015 first, then smaller), cap at max_docs. Versions: earliest capture, latest capture with a
    different digest, and the live file (dropped later if its bytes equal a capture)."""
    disc = cfg["discover"]
    HONEST_UA[0] = True
    cap = int(os.environ.get("MAX_DOCS") or disc.get("max_docs", 150))
    max_bytes = int(disc.get("max_bytes", 40_000_000))
    by = {}
    stats = DISCOVER_STATS
    stats.update(rows=0, urls=0)
    try:
        for r in cdx_vault_pages(disc):
            stats["rows"] += 1
            k, _ = vault_key(r["original"])
            by.setdefault(k, []).append(r)
    except Exception as e:
        code = getattr(e, "code", None)
        DISCOVER_ERRORS.append(("BLOCKED, stopped without trying to evade: " if code in (401, 403) else "") +
                               f"Wayback CDX listing: {type(e).__name__} {str(e)[:160]}")
        log("CDX listing stopped", DISCOVER_ERRORS[-1])
    stats["urls"] = len(by)
    cands = []
    for k, rows in by.items():
        rows.sort(key=lambda r: r["timestamp"])
        if len({r["digest"] for r in rows}) < 2:
            continue
        big = max(r["length"] for r in rows)
        if big > max_bytes:
            continue
        cands.append((0 if rows[-1]["timestamp"][:4] >= "2015" else 1, big, k, rows))
    stats["urls_with_2plus_digests"] = len(cands)
    cands.sort(key=lambda c: (c[0], c[1], c[2]))
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    documents, versions = {}, []
    for _, big, k, rows in cands[:cap]:
        key = vault_key(rows[-1]["original"])[1]
        picks, n = pick_captures(rows)
        orig = rows[-1]["original"]
        live = "https://vault.fbi.gov/" + re.sub(r"^https?://[^/]+/", "", orig).split("?")[0].rstrip("/")
        info = {"efta": key, "url": live, "distinct_captures": n, "max_capture_bytes": big, "versions": [], "skipped": None}
        documents[key] = info
        vs = [{"kind": "wayback", "timestamp": r["timestamp"], "digest": r["digest"], "date": iso_date(r["timestamp"]),
               "urls": [disc["capture_url"].format(timestamp=r["timestamp"], url=r["original"])]} for r in picks]
        vs.append({"kind": "live", "timestamp": "", "digest": "", "date": today, "urls": [live]})
        used = set()
        for v in vs:
            vid = v["date"]
            if vid in used:
                vid += "-live" if v["kind"] == "live" else "-b"
            used.add(vid)
            v.update(id=vid, tok=f"{key}~{vid}", doc=key, sources=[{"name": "PDF", "urls": v.pop("urls")}],
                     label=("Internet Archive capture " if v["kind"] == "wayback" else "Live FBI Vault file ") + v["date"])
            info["versions"].append({x: v[x] for x in ("id", "kind", "date", "timestamp", "digest", "label")})
            versions.append(v)
    stats["documents_kept"] = len(documents)
    return documents, versions


# ---------------------------------------------------------------- CIA CREST via the archive.org mirror

GENERIC_TITLES = ("central intelligence bulletin", "memorandum for the record", "public voucher for purchases",
                  "national intelligence daily", "daily summary", "current intelligence", "weekly summary",
                  "memorandum for", "routing and record sheet", "contact report", "cable", "distribution")
IA_BASE = "https://archive.org"


def crest_norm_title(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower())).strip()


def crest_job_prefix(ident):
    """CIA-RDP87M01152R000100340002-6 -> CIA-RDP87M01152R (the filing job; the rest is box/folder digits)."""
    m = re.match(r"^(CIA-RDP.*?\d[A-Z])\d{6,}", ident, re.I)
    if m:
        return m.group(1).upper()
    return re.sub(r"[\d-]+$", "", ident.upper())


def crest_ia_groups(rows, max_docs=150, min_title=25, max_same_title=6):
    """Pure grouping. rows: dicts with identifier, title, date. Returns a ranked list of
    {"key", "title", "date", "ids"}: same normalized title and same YYYY-MM-DD date, 2-4 ids, and the ids
    come from different job prefixes (same prefix = copies filed together, not re-releases)."""
    by_title, buckets = {}, {}
    for r in rows:
        ident = r.get("identifier") or ""
        if not ident.upper().startswith("CIA-RDP"):
            continue
        nt = crest_norm_title(r.get("title") if isinstance(r.get("title"), str) else "")
        if len(nt) < min_title or any(nt.startswith(g) for g in GENERIC_TITLES):
            continue
        by_title[nt] = by_title.get(nt, 0) + 1
        m = re.match(r"(\d{4}-\d{2}-\d{2})", str(r.get("date") or ""))
        if m:
            buckets.setdefault((nt, m.group(1)), set()).add(ident)
    out = []
    for (nt, date), ids in buckets.items():
        if by_title[nt] > max_same_title or not 2 <= len(ids) <= 4:
            continue
        if len({crest_job_prefix(i) for i in ids}) != len(ids):
            continue
        out.append({"key": f"{nt}|{date}", "title": nt, "date": date, "ids": sorted(ids)})
    out.sort(key=lambda g: (-len(g["title"]), g["date"], g["key"]))
    return out[:max_docs]


def ia_get(url, headers=None, timeout=60):
    h = {"User-Agent": CREST_UA}
    h.update(headers or {})
    return http_get(url, h, timeout)


def crest_ia_list(disc, deadline):
    """Page through the archive.org scrape API; returns rows (identifier, title, date)."""
    q = urllib.parse.quote(disc.get("query", "collection:cia-collection AND identifier:CIA-RDP*"))
    rows, cursor, page = [], None, 0
    while time.time() < deadline:
        url = f"{IA_BASE}/services/search/v1/scrape?q={q}&fields=identifier,title,date&count={int(disc.get('page_size', 10000))}"
        if cursor:
            url += "&cursor=" + urllib.parse.quote(cursor)
        try:
            data = json.loads(ia_get(url, timeout=120).decode("utf-8", "replace"))
        except Exception as e:
            DISCOVER_ERRORS.append(f"archive.org listing page {page}: {type(e).__name__} {str(e)[:120]}")
            log("listing failed", DISCOVER_ERRORS[-1])
            break
        rows += data.get("items", [])
        page += 1
        log(f"listing page {page}: {len(rows)} items")
        cursor = data.get("cursor")
        if not cursor:
            return rows
    else:
        DISCOVER_ERRORS.append(f"archive.org listing stopped after {page} pages: time budget used")
    return rows


def crest_ia_release(ident):
    """'YYYY-MM-DD' from the 'Approved For Release YYYY/MM/DD' stamps in the OCR text, or ''.
    Reads the whole text (the stamp is on every page, the first one is often garbled), tolerates
    OCR errors in the words, and takes the most common date. No guessing from the document date."""
    try:
        txt = ia_get(f"{IA_BASE}/download/{ident}/{ident}_djvu.txt", {"Range": "bytes=0-400000"}, 60).decode("utf-8", "replace")
    except Exception:
        return ""
    pat = r"A\w{0,3}pro\w{0,4}\s*F\w{1,3}\s*Rel\w{0,5}\s*:?\s*((?:19|20)\d\d)\s*[/-]\s*([01]\d)\s*[/-]\s*([0-3]\d)"
    found = collections.Counter(f"{a}-{b}-{c}" for a, b, c in re.findall(pat, txt, re.I))
    return found.most_common(1)[0][0] if found else ""


def crest_ia_pdf(ident):
    """Original PDF file name from the item metadata, or ''."""
    meta = json.loads(ia_get(f"{IA_BASE}/metadata/{ident}", timeout=60).decode("utf-8", "replace"))
    files = meta.get("files") or []
    pdfs = [f for f in files if str(f.get("name", "")).lower().endswith(".pdf") and "pdf" in str(f.get("format", "pdf")).lower()]
    pdfs.sort(key=lambda f: (f.get("source") != "original", f"_text" in f.get("name", "").lower()))
    return pdfs[0]["name"] if pdfs else ""


def plan_crest_ia(cfg, root, report):
    global SLEEP
    disc = cfg["discover"]
    if SLEEP:                      # tests set SLEEP to 0 and keep it
        SLEEP = float(disc.get("sleep_seconds", 1.0))
    cap = int(os.environ.get("MAX_DOCS") or disc.get("max_docs", 150))
    deadline = time.time() + 60 * float(disc.get("max_minutes", 60))
    rows = crest_ia_list(disc, deadline)
    groups = crest_ia_groups(rows, cap)
    DISCOVER_STATS.update(items=len(rows), groups=len(groups))
    documents, versions = {}, []
    for n, g in enumerate(groups):
        if time.time() > deadline:
            DISCOVER_ERRORS.append(f"stopped after {len(documents)} of {len(groups)} groups: time budget used")
            break
        log(f"[{n + 1}/{len(groups)}] {g['title'][:60]}")
        vs = []
        for ident in g["ids"]:
            try:
                name = crest_ia_pdf(ident)
            except Exception as e:
                DISCOVER_ERRORS.append(f"metadata {ident}: {type(e).__name__} {str(e)[:120]}")
                continue
            if not name:
                DISCOVER_ERRORS.append(f"metadata {ident}: no PDF file listed")
                continue
            vs.append({"ident": ident, "url": f"{IA_BASE}/download/{ident}/{urllib.parse.quote(name)}",
                       "release": crest_ia_release(ident)})
        undated = [v["ident"] for v in vs if not v["release"]]
        if undated:                # order unknown: a guessed order turns reveals into re-redactions
            DISCOVER_ERRORS.append(f"release date unreadable, group skipped: {', '.join(undated)}")
            vs = [v for v in vs if v["release"]]
        if len(vs) < 2 or len({v["release"] for v in vs}) < len(vs):
            continue
        vs.sort(key=lambda v: (v["release"], v["ident"]))
        first = g["ids"][0]
        info = {"efta": first, "dataset": "CREST", "url": f"{IA_BASE}/details/{first}", "versions": [], "skipped": None}
        for v in vs:
            vid = v["ident"].lower()
            date = v["release"] or g["date"]
            rel = v["release"].replace("-", "/") if v["release"] else "date unknown"
            label = f"CREST release {rel} ({v['ident']})"
            ver = {"id": vid, "kind": "crest", "date": date, "timestamp": "", "digest": "", "label": label,
                   "tok": f"{first}~{vid}", "doc": first, "sources": [{"name": "PDF", "urls": [v["url"]]}]}
            info["versions"].append({"id": vid, "kind": "crest", "date": date, "timestamp": "", "digest": "", "label": label, "url": v["url"]})
            versions.append(ver)
        documents[first] = info
    DISCOVER_STATS["documents_kept"] = len(documents)
    return documents, versions


def plan_rifpairs(cfg, root, report):
    """MLK and RFK 2025 files whose filename carries a JFK record number (RIF) that is also in the
    JFK collection: compare the latest JFK release of that record with the 2025 MLK/RFK copy.
    The file list (disc["links"]) was read from archives.gov/research/mlk and /rfk by pipeline/probe_sources.py."""
    disc = cfg["discover"]
    rif_re = re.compile(r"\d{3}-\d{5}-\d{5}")
    latest = {}
    for p in json.load(open(os.path.join(root, "index/pairs.json"))):
        for side in ("old", "new"):
            v = p[side]
            if v.get("url") and (p["rif"] not in latest or v["release"] > latest[p["rif"]]["release"]):
                latest[p["rif"]] = v
    links = [l.strip() for l in open(os.path.join(root, disc["links"])) if l.strip()]
    cap = int(os.environ.get("MAX_DOCS") or disc.get("max_docs", 400))
    documents, versions, seen = {}, [], set()
    for url in links:
        m = re.search(r"/research/(mlk|rfk)/releases/(\d{4})/(\d{2})(\d{2})/", url)
        rifs = [r for r in rif_re.findall(url.rsplit("/", 1)[-1]) if r in latest]
        if not m or not rifs or rifs[0] in seen:
            continue
        rif = rifs[0]
        seen.add(rif)
        coll, yr, mo, dd = m.groups()
        j = latest[rif]
        try:
            jdate = datetime.datetime.strptime(j.get("date", ""), "%m/%d/%Y").date().isoformat()
        except ValueError:
            jdate = j["release"] + "-01-01"
        info = {"efta": rif, "dataset": coll.upper(), "url": url, "versions": [], "skipped": None}
        documents[rif] = info
        for vid, kind, date, u, label in ((f"jfk-{j['release']}", "jfk", jdate, j["url"], f"JFK files, {j['release']} release"),
                                          (f"{coll}-{yr}-{mo}", coll, f"{yr}-{mo}-{dd}", url, f"{coll.upper()} records, {yr} release")):
            v = {"id": vid, "kind": kind, "date": date, "timestamp": "", "digest": "", "label": label, "tok": f"{rif}~{vid}", "doc": rif,
                 "sources": [{"name": "PDF", "urls": [u]}]}
            info["versions"].append({"id": vid, "kind": kind, "date": date, "timestamp": "", "digest": "", "label": label, "url": u})
            versions.append(v)
        if len(documents) >= cap:
            break
    DISCOVER_STATS.update(links=len(links), documents_kept=len(documents))
    return documents, versions


def plan_discover(cfg, root, report):
    """Returns (documents, versions): documents[efta] = info dict, versions = flat list of version
    dicts (id, tok, doc, date, sources) in document then date order."""
    disc = cfg["discover"]
    if disc.get("mode") == "crest":
        return plan_crest(cfg, root, report)
    if disc.get("mode") == "vault":
        return plan_vault(cfg, root, report)
    if disc.get("mode") == "crest-ia":
        return plan_crest_ia(cfg, root, report)
    if disc.get("mode") == "rifpairs":
        return plan_rifpairs(cfg, root, report)
    seed = json.load(open(os.path.join(root, disc["seed"])))
    ids = seed["ids"]
    cap = os.environ.get("MAX_DOCS")
    if cap:
        ids = ids[:int(cap)]
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    documents, versions, resolved = {}, [], []
    for n, entry in enumerate(ids):
        efta = entry["efta"]
        log(f"[{n + 1}/{len(ids)}] discover {efta}")
        info = {"efta": efta, "versions": [], "skipped": None}
        documents[efta] = info
        try:
            d = discover_doc(disc, efta, entry.get("dataset"), resolved)
        except Exception as e:
            info["skipped"] = f"Wayback CDX failed: {type(e).__name__} {str(e)[:120]}"
            log("  ", info["skipped"])
            continue
        if "reason" in d:
            info["skipped"] = d["reason"]
            log("  ", info["skipped"])
            continue
        resolved.append((int(efta[4:]), d["dataset"]))
        info.update(dataset=d["dataset"], url=d["url"], distinct_captures=d["n_distinct"])
        vs = [{"kind": "wayback", "timestamp": r["timestamp"], "digest": r["digest"], "date": iso_date(r["timestamp"]),
               "urls": [capture_url(disc, r["timestamp"], d["url"])]} for r in d["picks"]]
        vs.append({"kind": "live", "timestamp": "", "digest": "", "date": today, "urls": [live_url(d["url"])]})
        used = set()
        for v in vs:
            vid = v["date"]
            if vid in used:
                vid += "-live" if v["kind"] == "live" else "-b"
            used.add(vid)
            v.update(id=vid, tok=f"{efta}~{vid}", doc=efta,
                     sources=[{"name": "PDF", "urls": v.pop("urls")}], label=("Internet Archive capture " if v["kind"] == "wayback" else "Live DOJ file ") + v["date"])
            info["versions"].append({k: v[k] for k in ("id", "kind", "date", "timestamp", "digest", "label")})
            versions.append(v)
    return documents, versions


def prune_and_pair(documents, versions, pdfs, errors):
    """After download: drop a version whose bytes equal an earlier one of the same file, record why
    single-version files are skipped, and return the consecutive comparisons."""
    comparisons = []
    for efta, info in documents.items():
        if info["skipped"]:
            continue
        keep = []
        for v in info["versions"]:
            tok = f"{efta}~{v['id']}"
            if tok in errors:
                v["error"] = errors[tok]
                continue
            if tok not in pdfs:
                continue
            v["sha1"] = sha1_b32(pdfs[tok])
            if any(k["sha1"] == v["sha1"] for k in keep):
                v["dropped"] = "same bytes as an earlier version"
                continue
            keep.append(v)
        info["kept"] = [k["id"] for k in keep]
        if len(keep) < 2:
            bad = [v for v in info["versions"] if v.get("error")]
            info["skipped"] = ("only one distinct version found" if not bad else
                               "a version could not be downloaded: " + bad[0]["error"][:160])
            continue
        for a, b in zip(keep, keep[1:]):
            comparisons.append({"doc": efta, "old": a["id"], "new": b["id"],
                                "otok": f"{efta}~{a['id']}", "ntok": f"{efta}~{b['id']}"})
    return comparisons


def years_between(a, b):
    d = lambda s: datetime.date.fromisoformat(s)
    return max(0, round((d(b) - d(a)).days / 365.25))


def validate(cfg):
    ids = [v["id"] for v in cfg["versions"]]
    for i in ids:
        if re.fullmatch(r"\d{4}", i) or "__" in i or "/" in i:
            raise SystemExit(f"bad version id {i!r}: use ids like 2019-04 (no bare years, no '__' or '/')")
    for c in cfg["comparisons"]:
        if c["old"] not in ids or c["new"] not in ids or "__" in c["doc"]:
            raise SystemExit(f"bad comparison {c}")


def main(slug, root=ROOT, config=None, work=None):
    import pymupdf
    from driver import run
    import rescore, pages
    cfg = json.load(open(config or os.path.join(root, "collections", slug + ".json")))
    validate(cfg)
    no_upload = os.environ.get("NO_UPLOAD") == "1"
    force = os.environ.get("FORCE") == "1"
    work = work or os.environ.get("WORK_DIR") or f"/tmp/collection-{slug}"
    os.makedirs(work, exist_ok=True)
    results = os.path.join(root, "results", slug)
    os.makedirs(results, exist_ok=True)
    disc = cfg.get("discover")
    documents = None
    if disc:
        documents, dvers = plan_discover(cfg, root, log)
        cfg["versions"] = dvers
        # comparisons are only known once the files are downloaded (identical bytes are dropped)
    for v in cfg["versions"]:
        v.setdefault("tok", v["id"])
    versions = {v["tok"]: v for v in cfg["versions"]}
    if not disc:
        for c in cfg["comparisons"]:
            c.setdefault("otok", c["old"])
            c.setdefault("ntok", c["new"])

    # 1. download and join every version a comparison needs
    order = [v["tok"] for v in cfg["versions"]]
    need = sorted({x for c in cfg["comparisons"] for x in (c["otok"], c["ntok"])}, key=order.index) if not disc else order
    pdfs, vinfo, errors = {}, {}, {}
    for vid in need:
        log("version", vid)
        try:
            pdfs[vid], vinfo[vid] = build_version(versions[vid], work)
            log(f"  {vid}: {vinfo[vid]['pages']} pages, sha256 {vinfo[vid]['sha256'][:16]}")
        except Exception as e:
            errors[vid] = str(e)[:600]
            log("  ERROR", vid, errors[vid][:200])
    if disc:
        cfg["comparisons"] = prune_and_pair(documents, cfg["versions"], pdfs, errors)
        need_toks = {x for c in cfg["comparisons"] for x in (c["otok"], c["ntok"])}
        for tok in list(pdfs):                       # free disk: versions that no comparison uses
            if tok not in need_toks:
                for f in os.listdir(work):
                    if f.startswith(tok + ".pdf") or f.startswith(tok + "-part"):
                        os.remove(os.path.join(work, f))
                pdfs.pop(tok)
    out = {"slug": slug, "versions": vinfo, "errors": errors,
           "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    if documents is not None:
        out["documents"] = documents
        out["discover"] = {"seed": disc.get("seed", ""), "rule": disc.get("rule", "")}
        if disc.get("mode") in ("crest", "vault"):
            out["discover"]["stats"] = DISCOVER_STATS
        if disc.get("mode") == "crest":
            out["discover"]["topics"] = disc["topics"]
        if DISCOVER_ERRORS:
            out["discover_errors"] = DISCOVER_ERRORS
    json.dump(out, open(os.path.join(results, "versions.json"), "w"), indent=1)

    # 2. compare
    made = []
    for c in cfg["comparisons"]:
        key = f"{c['doc']}__{c['old']}__{c['new']}"
        dest = os.path.join(results, key)
        if c["otok"] not in pdfs or c["ntok"] not in pdfs:
            log(key, "skipped: a version could not be downloaded")
            continue
        if os.path.exists(os.path.join(dest, "delta.json")) and not force:
            log(key, "already done")
            made.append(key)
            continue
        try:
            yrs = years_between(versions[c["otok"]]["date"], versions[c["ntok"]]["date"])
            rep = run(pdfs[c["otok"]], pdfs[c["ntok"]], dest, years=yrs)
            log(key, rep["summary"])
            made.append(key)
        except Exception:
            import traceback
            os.makedirs(dest, exist_ok=True)
            open(os.path.join(dest, "error.txt"), "w").write(traceback.format_exc())
            log(key, "ERROR (see error.txt)")
    if not made:
        raise SystemExit("no comparison finished")

    # 3. collection-wide rescore
    rescore.main(results)

    # 4. page images
    s3 = None
    if not no_upload:
        import r2
        s3 = r2.client()
    pool = ThreadPoolExecutor(16)
    mpath = os.path.join(root, "images", f"{slug}-manifest.json")
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else {}
    prefix = cfg.get("image_prefix", slug)
    for key in made:
        d = json.load(open(os.path.join(results, key, "delta.json")))
        doc_id, old, new = key.split("__")[:3]
        if disc:
            old, new = f"{doc_id}~{old}", f"{doc_id}~{new}"
        if not pages.pages_needed(d):
            manifest[key] = {"s": pages.SCALE, "p": {}, "m": len(d["page_pairs"])}
            continue
        docs = {"old": pymupdf.open(pdfs[old]), "new": pymupdf.open(pdfs[new])}
        entry, n = pages.render_pair(d, docs, key, s3, pool, prefix=prefix)
        manifest[key] = {"s": pages.SCALE, "p": entry, "m": len(d["page_pairs"])}
        log(key, n, "images", "(not uploaded)" if no_upload else "uploaded")
    os.makedirs(os.path.dirname(mpath), exist_ok=True)
    json.dump(manifest, open(mpath, "w"), separators=(",", ":"))
    log("done", len(made), "comparisons;", len(errors), "versions failed")
    return made


if __name__ == "__main__":
    main(sys.argv[1])
