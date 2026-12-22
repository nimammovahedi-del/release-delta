"""Collection-wide pass over every delta.json: no OCR, minutes not hours.

1. Re-applies the current stamp/footer filter and reason-label rules to the
   stored spans, so filter fixes don't need a full re-run.
2. Text that shows up as "newly hidden" in 5+ different records is a stamp or
   header that changed between releases, not a re-redaction: band 0.
3. Rarity: a revealed span whose words appear in very few records ranks
   higher; one made only of words seen everywhere ranks lower.
4. Writes each delta.json back (summary refreshed) and results/<dir>/top.json,
   the highest-salience findings for the test page.

Usage: python rescore.py results/v2
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from delta import REASON, is_boilerplate  # noqa: E402
from salience import COMMON, score_span, _band  # noqa: E402

TOK = re.compile(r"[A-Za-z]{3,}")
# OCR variants of the JFK Act withholding code, e.g. "44USC2107(5)(g)(2)(D)", "JEK (2) (D)"
REASON_OCR = re.compile(r"2107\s*\(\s*5|\(\s*[g9]\s*\)\s*\(\s*2\s*\)|\bJ[FPE][EKP]\s*(?:\d|\()", re.I)


def norm(t):
    return " ".join(TOK.findall(t.lower()))


def tokens(t):
    return {w for w in TOK.findall(t.lower()) if w not in COMMON}


def load(root):
    for key in sorted(os.listdir(root)):
        f = os.path.join(root, key, "delta.json")
        if not os.path.exists(f):
            continue
        try:
            yield key, f, json.load(open(f))
        except ValueError:
            print("unreadable", f, file=sys.stderr)


def years_of(key):
    try:
        _, a, b = key.split("__")[:3]
        return int(b[:4]) - int(a[:4])
    except ValueError:
        return None


def min_match(root):
    """A collection can set "min_page_match" in collections/<slug>.json. Spans on pages whose
    alignment score is below it are dropped: for Wayback captures and re-scans of the same file
    a badly aligned page floods with false "hidden again" text (FBI Vault trial review, 2026-12-19).
    Collections compared by layout (re-typeset reports) keep low scores by design, so it is opt-in."""
    cfg = os.path.join(os.path.dirname(__file__), "..", "collections", os.path.basename(os.path.normpath(root)) + ".json")
    try:
        return float(json.load(open(cfg)).get("min_page_match", 0))
    except (OSError, ValueError):
        return 0.0


def extra_stamps(root):
    """A collection can list "stamp_patterns" (regexes) in collections/<slug>.json: release
    stamps and routing boilerplate that differ between versions but are not redactions."""
    cfg = os.path.join(os.path.dirname(__file__), "..", "collections", os.path.basename(os.path.normpath(root)) + ".json")
    try:
        pats = json.load(open(cfg)).get("stamp_patterns", [])
    except (OSError, ValueError):
        pats = []
    return re.compile("|".join(f"(?:{p})" for p in pats), re.I) if pats else None


def _cfg(root):
    cfg = os.path.join(os.path.dirname(__file__), "..", "collections", os.path.basename(os.path.normpath(root)) + ".json")
    try:
        return json.load(open(cfg))
    except (OSError, ValueError):
        return {}


def withhold(root, r):
    """A collection can set "withhold": {"patterns": [...], "pages_new": [...]}: every span on a new
    page that is listed, or that has a span matching a pattern, is removed, so the site shows no
    text and renders no image for it (used to keep victims' names off pages, Nima 2026-12-22)."""
    w = _cfg(root).get("withhold") or {}
    pats = w.get("patterns") or []
    rx = re.compile("|".join(f"(?:{p})" for p in pats), re.I) if pats else None
    pages = {str(p) for p in w.get("pages_new", [])}
    if rx:
        pages |= {str(s["page_new"]) for s in r["spans"] if s.get("text") and rx.search(s["text"])}
    if pages:
        r["spans"] = [s for s in r["spans"] if str(s["page_new"]) not in pages]
        r["withheld_pages_new"] = sorted(pages, key=lambda x: int(x) if x.isdigit() else 0)


def boost(root):
    """"boost_patterns" in collections/<slug>.json: revealed text matching one (e.g. a name list)
    scores at least 70, for collections where short names are the whole finding."""
    pats = _cfg(root).get("boost_patterns") or []
    return re.compile("|".join(f"(?:{p})" for p in pats), re.I) if pats else None


def main(root):
    floor = min_match(root)
    bst = boost(root)
    xst = extra_stamps(root)
    hidden_df = collections.Counter()
    token_df = collections.Counter()
    for key, _, r in load(root):
        rif = key.split("__")[0]
        hid, toks = set(), set()
        for s in r["spans"]:
            if s["kind"] == "hidden" and s["text"]:
                hid.add(norm(s["text"]))
            if s["kind"] == "revealed":
                toks |= tokens(s["text"])
        for h in hid:
            hidden_df[(h, rif)] += 1
        token_df.update(toks)
    hidden_records = collections.Counter(h for h, _ in hidden_df)
    top = []
    for key, f, r in load(root):
        yrs = years_of(key)
        reason_pages = set()
        withhold(root, r)
        for s in r["spans"]:
            if s["text"] and s["kind"] in ("revealed", "hidden") and (REASON.search(s["text"]) or REASON_OCR.search(s["text"])):
                s["kind"], s["method"] = "reason-label", "label"
            if s["kind"] == "reason-label":
                reason_pages.add(s["page_new"])
        weak = set()
        if floor:
            weak = {pp["new"] for pp in r.get("page_pairs", []) if pp.get("match", 1) < floor}
        for s in r["spans"]:
            sc, band = score_span(s, yrs, s["page_new"] in reason_pages, r.get("contents", "same"))
            flag = None
            if s["page_new"] in weak and s["kind"] in ("revealed", "hidden"):
                sc, band, flag = 0, 0, "poor-alignment"
            elif s["text"] and s["kind"] != "reason-label" and (is_boilerplate(s["text"]) or (xst and xst.search(s["text"]))):
                sc, band, flag = 0, 0, "stamp"
            elif s["kind"] == "hidden" and s["text"] and hidden_records[norm(s["text"])] >= 5:
                sc, band, flag = 0, 0, "repeated-stamp"
            elif s["kind"] == "hidden" and key.split("__")[2] == "2025":
                # The 2025 release lifted every classification withholding, so text that looks
                # "hidden again" there is almost always a scan or alignment difference.
                sc, band, flag = min(sc, 30), min(band, 1), "hidden-in-2025"
            elif s["kind"] == "hidden" and s["method"] == "image":
                sc = min(sc, 30)                        # stamps and marks dropped between releases
                band = _band(sc)
            elif s["kind"] == "revealed" and s["text"] and band > 0:
                tk = tokens(s["text"])
                if tk:
                    rare = min(token_df[t] for t in tk)
                    if rare <= 3:
                        sc += 10
                    elif all(token_df[t] > 300 for t in tk):
                        sc -= 10
                    sc = max(0, min(100, sc))
                    band = _band(sc)
            if bst and not flag and s["kind"] == "revealed" and s["text"] and bst.search(s["text"]):
                sc = max(sc, 70)
                band = _band(sc)
            s["salience"], s["band"] = sc, band
            if flag:
                s["flag"] = flag
            if band >= 2 and s["text"]:
                top.append({"key": key, "page": s["page_new"], "kind": s["kind"], "text": s["text"],
                            "salience": sc, "band": band})
        sp = r["spans"]
        real = [s for s in sp if s["band"] > 0]
        r["summary"].update({
            "revealed_spans": sum(s["kind"] == "revealed" for s in real),
            "revealed_chars": sum(s["chars"] for s in real if s["kind"] == "revealed"),
            "hidden_spans": sum(s["kind"] == "hidden" for s in real),
            "hidden_chars": sum(s["chars"] for s in real if s["kind"] == "hidden"),
            "image_spans": sum(s["method"] == "image" for s in real),
            "bands": {b: sum(s["band"] == b for s in sp) for b in range(4)},
            "top_salience": max((s["salience"] for s in sp), default=0),
            "reason_labels": sorted({s["text"] for s in sp if s["kind"] == "reason-label"}),
        })
        r["rescored"] = True
        with open(f, "w") as fh:
            json.dump(r, fh, indent=1)
    top.sort(key=lambda t: -t["salience"])
    with open(os.path.join(root, "top.json"), "w") as fh:
        json.dump(top[:5000], fh, indent=0)
    print(f"rescored; {len(top)} findings in bands 2-3", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
