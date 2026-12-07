"""Process one shard of pairs: download both PDFs, run the delta, keep only
the JSON (PDFs are discarded; the site links back to archives.gov).
Usage: python run_batch.py index/pairs.json SHARD NSHARDS out_dir
"""
import json, os, sys, tempfile, traceback, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from driver import run
from manifests import UA

pairs_path, shard, nshards, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
pairs = json.load(open(pairs_path))[shard::nshards]
os.makedirs(out, exist_ok=True)
# Pairs to re-run with the current page matching even though they were done before.
REDO = set()
if os.path.exists("runs/redo.txt"):
    REDO = {l.strip() for l in open("runs/redo.txt") if l.strip() and not l.startswith("#")}
for p in pairs:
    key = f"{p['rif']}__{p['old']['release']}__{p['new']['release']}"
    if p['old']['release'] == p['new']['release']:   # several postings in one release: keep keys apart
        import hashlib
        key += "__" + hashlib.sha1((p['old']['url'] + p['new']['url']).encode()).hexdigest()[:6]
    dest = os.path.join(out, key)
    if os.path.exists(os.path.join(dest, "delta.json")):
        continue
    done = os.environ.get("DONE_DIR")
    if done and os.path.exists(os.path.join(done, key, "delta.json")):
        if key not in REDO:
            continue
        try:
            if json.load(open(os.path.join(done, key, "delta.json"))).get("pairing", 0) >= 3:
                continue
        except ValueError:
            pass
    try:
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for side in ("old", "new"):
                fp = os.path.join(td, side + ".pdf")
                req = urllib.request.Request(p[side]["url"], headers=UA)
                with urllib.request.urlopen(req, timeout=180) as r, open(fp, "wb") as f:
                    f.write(r.read())
                paths.append(fp)
            yrs = None
            try:
                yrs = int(p['new']['release'][:4]) - int(p['old']['release'][:4])
            except ValueError:
                pass
            rep = run(paths[0], paths[1], dest, overlays=os.environ.get('OVERLAYS') == '1', years=yrs)
            print(key, rep["summary"], flush=True)
    except Exception:
        os.makedirs(dest, exist_ok=True)
        open(os.path.join(dest, "error.txt"), "w").write(traceback.format_exc())
        print(key, "ERROR", flush=True)
