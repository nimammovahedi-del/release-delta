"""Merge shard outputs into one summary table (CSV + Markdown)."""
import csv, json, os, sys
src, index, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
rows, errors = [], 0
for key in sorted(os.listdir(src)) if os.path.isdir(src) else []:
    d = os.path.join(src, key)
    if os.path.exists(os.path.join(d, "error.txt")):
        errors += 1
        continue
    try:
        r = json.load(open(os.path.join(d, "delta.json")))
    except Exception:
        errors += 1
        continue
    rif, old, new = key.split("__")[:3]
    poor = sum(p.get("status") != "ok" for p in r["page_pairs"])
    summ = dict(r["summary"])
    bands = summ.pop("bands", {})
    summ.pop("reason_labels", None)
    rows.append({"rif": rif, "old": old, "new": new, **summ, "poor_pages": poor,
                 **{f"band{b}": bands.get(str(b), bands.get(b, 0)) for b in range(4)}})
with open(os.path.join(out, "summary.csv"), "w", newline="") as f:
    if rows:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
pairs = json.load(open(os.path.join(index, "pairs.json"))) if os.path.exists(os.path.join(index, "pairs.json")) else []
by = {}
for r in rows:
    k = f"{r['old']} -> {r['new']}"
    b = by.setdefault(k, [0, 0, 0, 0, 0, 0, 0])
    b[0] += 1; b[1] += r["revealed_spans"]; b[2] += r["hidden_spans"]; b[3] += r["pages_new"]
    b[4] += r.get("band2", 0); b[5] += r.get("band3", 0); b[6] += r.get("contents") == "different"
md = [f"# Release Delta run", "", f"Pairs in index: {len(pairs)}. Processed: {len(rows)}. Errors: {errors}.", "",
      "| Releases | Records | Pages | Revealed spans | Hidden spans | Substantive | Major | Different docs |",
      "|---|---|---|---|---|---|---|---|"]
md += [f"| {k} | {v[0]} | {v[3]} | {v[1]} | {v[2]} | {v[4]} | {v[5]} | {v[6]} |" for k, v in sorted(by.items())]
open(os.path.join(out, "summary.md"), "w").write("\n".join(md) + "\n")
print("\n".join(md))
