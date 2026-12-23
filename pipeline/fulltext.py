"""Full text of every JFK record's newest version, for site search.

python pipeline/fulltext.py index/pairs.json SHARD NSHARDS OUT.json
  For each record in this shard: download the newest release's PDF, read every page
  (text layer if it has one, otherwise Tesseract at 150 DPI), and upload
  text/<rif>.json (gzip) to R2. OUT.json gets {rif: [search words]} for the index step.

python pipeline/fulltext.py --index words-dir/ OUTDIR
  Merges the shard outputs into ft/<2-letter prefix>.json shards: word -> [record numbers]
  and ft/recs.json (record number -> [rif, release, pages, url]). Uploads them to R2.
"""
import concurrent.futures as cf
import glob
import gzip
import json
import os
import re
import sys
import time
import urllib.request
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from privacy import mask  # noqa: E402

UA = {"User-Agent": "release-delta research crawler (github.com/nimammovahedi-del/release-delta)"}
STOP = set("the and for was that with this from have are not but his her has had were which will been they their there would "
           "who what when into its than then them about also any all may can our out one two per see you she him".split())
WORD = re.compile(r"[a-z][a-z'\-]{2,24}|\d{2,3}-\d{3,7}(?:-\d{1,6})?|\d{4,}")
VOWEL = re.compile(r"[aeiouy]")


def words(text):
    """Search words from OCR text: drop stop words and most OCR noise (no vowel, long consonant runs)."""
    out = set()
    for w in WORD.findall(text.lower()):
        w = w.strip("'-")
        if len(w) < 3 or w in STOP:
            continue
        if w[0].isalpha() and (not VOWEL.search(w) or re.search(r"[^aeiouy\W\d]{5,}", w)):
            continue
        out.add(w)
    return out


def latest(pairs):
    L = {}
    for x in pairs:
        n = x["new"]
        if n["rif"] not in L or n["release"] > L[n["rif"]]["release"]:
            L[n["rif"]] = n
    return L


def ocr_page(args):
    import fitz
    import pytesseract
    from PIL import Image
    path, i = args
    doc = fitz.open(path)
    pg = doc[i]
    t = pg.get_text().strip()
    if len(t) > 40:
        return t
    pix = pg.get_pixmap(dpi=150, colorspace=fitz.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    return pytesseract.image_to_string(img, config="--psm 3")


def fetch(url, dest):
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r, open(dest, "wb") as f:
                f.write(r.read())
            return True
        except Exception as e:  # noqa: BLE001
            print("retry", url, e, flush=True)
            time.sleep(5 * (k + 1))
    return False


def shard_run(pairs_path, shard, nshards, out):
    sys.path.insert(0, os.path.dirname(__file__))
    import fitz
    import r2
    s3 = r2.client()
    L = latest(json.load(open(pairs_path)))
    mine = sorted(r for r in L if zlib.crc32(r.encode()) % nshards == shard)
    lim = int(os.environ.get("LIMIT") or 0)
    if lim:
        mine = mine[:lim]
    res = json.load(open(out)) if os.path.exists(out) else {}
    t0 = time.time()
    budget = float(os.environ.get("BUDGET_MIN") or 320) * 60
    with cf.ProcessPoolExecutor(os.cpu_count() or 4) as pool:
        for n, rif in enumerate(mine):
            if rif in res:
                continue
            if time.time() - t0 > budget:
                print("time budget reached", flush=True)
                break
            key = f"text/{rif}.json"
            v = L[rif]
            try:
                obj = s3.get_object(Bucket=r2.BUCKET, Key=key)
                pages = json.loads(gzip.decompress(obj["Body"].read()))["pages"]
            except Exception:  # noqa: BLE001  not there yet
                pdf = f"/tmp/ft-{shard}.pdf"
                if not fetch(v["url"], pdf):
                    continue
                try:
                    npg = len(fitz.open(pdf))
                except Exception as e:  # noqa: BLE001
                    print("bad pdf", rif, e, flush=True)
                    continue
                pages = [mask(t) for t in pool.map(ocr_page, [(pdf, i) for i in range(npg)])]
                body = gzip.compress(json.dumps({"rif": rif, "release": v["release"], "url": v["url"], "pages": pages}, separators=(",", ":")).encode())
                s3.put_object(Bucket=r2.BUCKET, Key=key, Body=body, ContentType="application/json", ContentEncoding="gzip",
                              CacheControl="public, max-age=86400")
            pages = [mask(t) for t in pages]
            res[rif] = [v["release"], len(pages), v["url"], sorted(words(" ".join(pages)))]
            if n % 25 == 0:
                json.dump(res, open(out, "w"), separators=(",", ":"))
                print(f"{n}/{len(mine)} done, {time.time() - t0:.0f}s", flush=True)
    json.dump(res, open(out, "w"), separators=(",", ":"))
    print(len(res), "records in this shard")


def build_index(src, outdir):
    sys.path.insert(0, os.path.dirname(__file__))
    allr = {}
    for f in sorted(glob.glob(os.path.join(src, "*.json"))):
        allr.update(json.load(open(f)))
    rifs = sorted(allr)
    df = {}
    for i, rif in enumerate(rifs):
        for w in allr[rif][3]:
            df.setdefault(w, []).append(i)
    # drop OCR one-offs: plain words found in only one record are mostly noise
    inv = {w: l for w, l in df.items() if len(l) >= 2 or not w[0].isalpha()}
    os.makedirs(os.path.join(outdir, "ft"), exist_ok=True)
    shards = {}
    for w, l in inv.items():
        shards.setdefault(w[:2], {})[w] = l
    for k, d in shards.items():
        json.dump(d, open(os.path.join(outdir, "ft", f"{k}.json"), "w"), separators=(",", ":"))
    json.dump([[r, allr[r][0], allr[r][1], allr[r][2]] for r in rifs], open(os.path.join(outdir, "ft", "recs.json"), "w"), separators=(",", ":"))
    print(len(rifs), "records,", len(inv), "words,", len(shards), "shards")
    if os.environ.get("CLOUDFLARE_API_TOKEN"):
        import r2
        s3 = r2.client()
        for f in glob.glob(os.path.join(outdir, "ft", "*.json")):
            s3.put_object(Bucket=r2.BUCKET, Key="ft/" + os.path.basename(f), Body=gzip.compress(open(f, "rb").read()),
                          ContentType="application/json", ContentEncoding="gzip", CacheControl="public, max-age=3600")
        print("uploaded index")


if __name__ == "__main__":
    if sys.argv[1] == "--index":
        build_index(sys.argv[2], sys.argv[3])
    else:
        shard_run(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
