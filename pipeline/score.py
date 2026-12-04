"""Score a delta.json against truth.json (synthetic test)."""
import json, sys, re
r = json.load(open(sys.argv[1])); t = json.load(open(sys.argv[2]))
norm = lambda s: set(re.sub(r"[^a-z0-9 ]", "", s.lower()).split())
def score(kind):
    found = [s for s in r["spans"] if s["kind"] == kind]
    truth = t[kind]
    hit = 0
    for g in truth:
        if any(s["page_new"] == g["page_new"] and norm(g["text"]) & norm(s["text"]) for s in found): hit += 1
        else: print("  MISSED", kind, g)
    fp = [s for s in found if not any(s["page_new"] == g["page_new"] and norm(g["text"]) & norm(s["text"]) for g in truth)]
    for s in fp: print("  EXTRA", kind, s["page_new"], s["method"], repr(s["text"]))
    print(f"{kind}: recall {hit}/{len(truth)}, false spans {len(fp)}/{len(found)}")
score("revealed"); score("hidden")
print("pairs", [(p["old"], p["new"], p.get("fit")) for p in r["page_pairs"]])
