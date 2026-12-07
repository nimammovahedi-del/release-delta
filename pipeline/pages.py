"""Page images for the site's record viewer.

For every pair with at least one minor-or-higher difference, render each
changed page of the newer version and the matching page of the older version
warped onto it (so a slider can wipe between them), as 120 DPI WebP, and
upload both to R2 under jfk/<pair key>/<page>.webp and <page>-old.webp.

Usage: python pages.py RESULTS_DIR index/pairs.json SHARD NSHARDS out_manifest.json [done_manifest.json]
"""
import json, os, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, pymupdf
sys.path.insert(0, os.path.dirname(__file__))
from manifests import UA, pair_key
from delta import register, residual_ok, DPI as ANALYSIS_DPI
import r2

DPI = 120
SCALE = DPI / ANALYSIS_DPI   # span boxes are stored at the analysis DPI (150)
FIT_OK = 0.6                 # same threshold the analysis uses
S = np.diag([SCALE, SCALE, 1.0])


def align(d, docs, pn, po):
    """One alignment for analysis and pictures.

    Uses the matrix stored by the analysis when there is one; otherwise
    re-derives it exactly as the analysis did (same 150 DPI render, same
    ORB + RANSAC settings), then measures the fit. The 150 DPI matrix is
    scaled to the 120 DPI picture frame, so boxes and pictures agree."""
    new150 = render_page(docs["new"], pn, ANALYSIS_DPI)
    old150 = render_page(docs["old"], po, ANALYSIS_DPI)
    stored = next((pp for pp in d["page_pairs"] if pp.get("new") == pn and pp.get("old") == po), {})
    H = np.array(stored["H"], float).reshape(3, 3) if stored.get("H") else register(old150, new150)[0]
    fit = residual_ok(old150, new150, H) if H is not None else 0.0
    return (S @ H @ np.linalg.inv(S) if H is not None else None), round(fit, 3)


def pages_needed(d):
    want = {}
    old_of = {pp["new"]: pp["old"] for pp in d["page_pairs"] if pp.get("new") is not None}
    for s in d["spans"]:
        if s.get("band", 0) >= 1 and s.get("page_new") is not None and s["page_new"] in old_of:
            want[s["page_new"]] = old_of[s["page_new"]]
    return want


def render_page(doc, i, dpi=DPI):
    pix = doc.load_page(i).get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()


def render_pair(d, docs, key, s3, pool, prefix="jfk"):
    """Render the changed pages of one pair and upload them to <prefix>/<key>/<page>[-old].webp.

    docs = {"old": pymupdf.Document, "new": pymupdf.Document}. With s3=None nothing is
    uploaded (local test runs). Returns (manifest page entries, number of images)."""
    entry, futs = {}, []
    for pn, po in sorted(pages_needed(d).items()):
        new = render_page(docs["new"], pn)
        old = render_page(docs["old"], po)
        H, fit = align(d, docs, pn, po)
        ok = H is not None and fit >= FIT_OK
        if ok:
            warped = cv2.warpPerspective(old, H, (new.shape[1], new.shape[0]), borderValue=255)
        else:
            warped = cv2.resize(old, (new.shape[1], new.shape[0]))
        for suffix, img in (("", new), ("-old", warped)):
            body = cv2.imencode(".webp", img, [cv2.IMWRITE_WEBP_QUALITY, 50])[1].tobytes()
            if s3 is not None:
                futs.append(pool.submit(r2.put, s3, f"{prefix}/{key}/{pn}{suffix}.webp", body))
            else:
                futs.append(None)
        entry[str(pn)] = [new.shape[1], new.shape[0], int(ok), po, fit]
    for f in futs:
        if f is not None:
            f.result()
    return entry, len(futs)


def main(results, pairs_path, shard, nshards, out, done_path=None):
    shard, nshards = int(shard), int(nshards)
    done = json.load(open(done_path)) if done_path and os.path.exists(done_path) else {}
    # redo pairs made before alignment scores were stored
    done = {k: v for k, v in done.items() if all(len(e) >= 5 for e in v.get("p", {}).values())}
    # pairs re-run with better page matching get new pictures once
    if os.path.exists("runs/redo.txt"):
        redo = {l.strip() for l in open("runs/redo.txt") if l.strip() and not l.startswith("#")}
        for k in list(done):
            if k in redo and done[k].get("m") is None:
                f = os.path.join(results, k, "delta.json")
                if os.path.exists(f) and json.load(open(f)).get("pairing", 0) >= 3:
                    del done[k]
    pairs = {pair_key(p): p for p in json.load(open(pairs_path))}
    todo = []
    for key in sorted(os.listdir(results)):
        f = os.path.join(results, key, "delta.json")
        if key in done or key not in pairs or not os.path.exists(f):
            continue
        todo.append(key)
    todo = todo[shard::nshards]
    limit = int(os.environ.get("LIMIT") or 0)
    if limit:
        todo = todo[:limit]
    s3 = r2.client()
    pool = ThreadPoolExecutor(16)
    manifest, t0, n_img = {}, time.time(), 0
    for i, key in enumerate(todo):
        d = json.load(open(os.path.join(results, key, "delta.json")))
        want = pages_needed(d)
        if not want:
            manifest[key] = {"s": SCALE, "p": {}, "m": len(d["page_pairs"])}
            continue
        p = pairs[key]
        try:
            with tempfile.TemporaryDirectory() as td:
                docs = {}
                for side in ("old", "new"):
                    fp = os.path.join(td, side + ".pdf")
                    req = urllib.request.Request(p[side]["url"], headers=UA)
                    with urllib.request.urlopen(req, timeout=180) as r, open(fp, "wb") as fh:
                        fh.write(r.read())
                    docs[side] = pymupdf.open(fp)
                entry, n = render_pair(d, docs, key, s3, pool)
                n_img += n
                manifest[key] = {"s": SCALE, "p": entry, "m": len(d["page_pairs"])}
        except Exception as e:
            print(key, "ERROR", type(e).__name__, str(e)[:200], flush=True)
        if i % 50 == 0:
            print(f"{i}/{len(todo)} pairs, {n_img} images, {time.time() - t0:.0f}s", flush=True)
            json.dump(manifest, open(out, "w"))
    json.dump(manifest, open(out, "w"))
    print(f"done {len(manifest)} pairs, {n_img} images, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
