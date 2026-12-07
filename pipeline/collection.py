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

Version ids must not be bare four-digit years: rescore.py applies a JFK-only rule to keys
whose third part is "2025". Use "2019-04" style ids.
"""
import datetime, hashlib, json, os, re, shutil, sys, time, urllib.request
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


def fetch(url, dest):
    """Download url (or copy a local path / file:// URL) to dest."""
    local = url[7:] if url.startswith("file://") else (url if os.path.exists(url) else None)
    if local:
        shutil.copyfile(local, dest)
        return
    last = None
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers=BROWSER_UA)
            with urllib.request.urlopen(req, timeout=180) as r, open(dest + ".part", "wb") as fh:
                shutil.copyfileobj(r, fh)
            os.replace(dest + ".part", dest)
            return
        except ValueError:                 # not a usable URL at all: do not retry
            raise
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise last


def download_part(urls, dest):
    """Try each URL (primary first, then fallbacks) until one gives a readable PDF."""
    if os.path.exists(dest) and looks_like_pdf(dest):
        return {"url": "(cached)", "tried": []}
    tried = []
    for url in urls:
        try:
            fetch(url, dest)
            if looks_like_pdf(dest):
                return {"url": url, "tried": tried}
            tried.append(f"{url}: not a readable PDF")
        except Exception as e:
            tried.append(f"{url}: {type(e).__name__} {str(e)[:100]}")
        log("  failed", tried[-1])
    raise RuntimeError("no source worked: " + " | ".join(tried))


def build_version(v, work):
    """Download all parts of a version and join them, in order, into work/<id>.pdf."""
    import pymupdf
    parts, info = [], []
    for i, src in enumerate(v["sources"]):
        dest = os.path.join(work, f"{v['id']}-part{i + 1}.pdf")
        got = download_part(src["urls"], dest)
        n = pymupdf.open(dest).page_count
        log(f"  {v['id']} part {i + 1} ({src.get('name', '')}): {n} pages from {got['url']}")
        parts.append(dest)
        info.append({"name": src.get("name", ""), "url": got["url"], "pages": n, "sha256": sha256(dest),
                     "bytes": os.path.getsize(dest)})
    out = os.path.join(work, v["id"] + ".pdf")
    if len(parts) == 1:
        shutil.copyfile(parts[0], out)
    else:
        doc = pymupdf.open()
        for p in parts:
            with pymupdf.open(p) as src:
                doc.insert_pdf(src)
        doc.save(out, garbage=3, deflate=True)
        doc.close()
    return out, {"id": v["id"], "date": v["date"], "pages": pymupdf.open(out).page_count,
                 "sha256": sha256(out), "bytes": os.path.getsize(out), "parts": info}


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
    versions = {v["id"]: v for v in cfg["versions"]}

    # 1. download and join every version a comparison needs
    need = sorted({x for c in cfg["comparisons"] for x in (c["old"], c["new"])},
                  key=lambda i: [v["id"] for v in cfg["versions"]].index(i))
    pdfs, vinfo, errors = {}, {}, {}
    for vid in need:
        log("version", vid)
        try:
            pdfs[vid], vinfo[vid] = build_version(versions[vid], work)
            log(f"  {vid}: {vinfo[vid]['pages']} pages, sha256 {vinfo[vid]['sha256'][:16]}")
        except Exception as e:
            errors[vid] = str(e)[:600]
            log("  ERROR", vid, errors[vid])
    json.dump({"slug": slug, "versions": vinfo, "errors": errors,
               "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")},
              open(os.path.join(results, "versions.json"), "w"), indent=1)

    # 2. compare
    made = []
    for c in cfg["comparisons"]:
        key = f"{c['doc']}__{c['old']}__{c['new']}"
        dest = os.path.join(results, key)
        if c["old"] not in pdfs or c["new"] not in pdfs:
            log(key, "skipped: a version could not be downloaded")
            continue
        if os.path.exists(os.path.join(dest, "delta.json")) and not force:
            log(key, "already done")
            made.append(key)
            continue
        try:
            yrs = years_between(versions[c["old"]]["date"], versions[c["new"]]["date"])
            rep = run(pdfs[c["old"]], pdfs[c["new"]], dest, years=yrs)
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
        _, old, new = key.split("__")[:3]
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
