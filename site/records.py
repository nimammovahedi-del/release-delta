"""Data layer shared by the site build and the summaries job: turn the
per-pair delta.json files into one record per RIF with its comparisons."""
import json, os, re

ORDER = ["2017", "2018", "2021", "2022", "2023", "2025"]
BAND_NAME = {3: "Major", 2: "Notable", 1: "Minor"}
KIND = {"revealed": "r", "hidden": "h"}


def _rel_rank(rel):
    return ORDER.index(rel) if rel in ORDER else 99


def load_json(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def load(root=".", results="results/v2"):
    meta = load_json(os.path.join(root, "index/meta.json"), {})
    pairs = {}
    for p in load_json(os.path.join(root, "index/pairs.json"), []):
        import hashlib
        key = f"{p['rif']}__{p['old']['release']}__{p['new']['release']}"
        if p['old']['release'] == p['new']['release']:
            key += "__" + hashlib.sha1((p['old']['url'] + p['new']['url']).encode()).hexdigest()[:6]
        pairs[key] = p
    images = load_json(os.path.join(root, "images/manifest.json"), {})
    summaries = load_json(os.path.join(root, "summaries/summaries.json"), {})
    rdir = os.path.join(root, results)
    recs, totals = {}, {"pairs": 0, "pages": 0, "revealed": 0, "hidden": 0, "records_compared": set()}
    for key in sorted(os.listdir(rdir)):
        f = os.path.join(rdir, key, "delta.json")
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        rif, old, new = key.split("__")[:3]
        totals["pairs"] += 1
        totals["pages"] += d["summary"].get("pages_new", 0)
        totals["records_compared"].add(rif)
        labels = {}
        finds = []
        for s in d["spans"]:
            if s["kind"] == "reason-label":
                labels.setdefault(s.get("page_new"), set()).add(re.sub(r"\s+", " ", s["text"]).strip().upper())
                continue
            if s.get("band", 0) < 1 or s.get("page_new") is None:
                continue
            k = "i" if s.get("method") == "image" else KIND.get(s["kind"])
            if not k and s["kind"] == "hidden":
                k = "h"
            if not k:
                continue
            if s.get("method") == "image" and s["kind"] == "hidden":
                k = "hi"
            finds.append({"k": k, "b": s["band"], "s": s["salience"], "t": (s.get("text") or "").strip(),
                          "p": s["page_new"], "bb": s.get("bbox_new"), "c": round(s.get("conf") or 0)})
        nrev = sum(1 for x in finds if x["k"] == "r")
        nhid = sum(1 for x in finds if x["k"] in ("h", "hi"))
        totals["revealed"] += nrev
        totals["hidden"] += nhid
        if not finds:
            continue
        finds.sort(key=lambda x: (-x["s"], x["p"]))
        p = pairs.get(key, {})
        comp = {
            "key": key, "old": old, "new": new,
            "old_url": p.get("old", {}).get("url", ""), "new_url": p.get("new", {}).get("url", ""),
            "pages_old": d["summary"].get("pages_old"), "pages_new": d["summary"].get("pages_new"),
            "different": d.get("contents") == "different",
            "findings": finds,
            "labels": {str(k): sorted(v) for k, v in labels.items() if k is not None},
            "n": {"r": nrev, "h": nhid, "b3": sum(x["b"] == 3 for x in finds), "b2": sum(x["b"] == 2 for x in finds),
                  "b1": sum(x["b"] == 1 for x in finds)},
            "img": images.get(key),
            "summary": summaries.get(key),
        }
        recs.setdefault(rif, []).append(comp)
    out = []
    for rif, comps in recs.items():
        comps.sort(key=lambda c: (_rel_rank(c["old"]), _rel_rank(c["new"])))
        allf = [f for c in comps for f in c["findings"]]
        top = max(allf, key=lambda x: x["s"])
        strong = sum(1 for f in allf if f["b"] >= 2)
        m = meta.get(rif, {})
        out.append({
            "rif": rif, "meta": m, "comps": comps,
            "score": top["s"] + 2 * min(15, strong),
            "band": max(f["b"] for f in allf),
            "n": {k: sum(c["n"][k] for c in comps) for k in ("r", "h", "b3", "b2", "b1")},
            "top": top, "topcomp": next(c["key"] for c in comps if top in c["findings"]),
        })
    out.sort(key=lambda r: -r["score"])
    totals["records_compared"] = len(totals["records_compared"])
    return out, totals, meta
