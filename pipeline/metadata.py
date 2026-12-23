"""Record details for the site (title, agency, dates, sender, recipient) from
NARA's release spreadsheets. Output: index/meta.json {rif: {...}}.
Later releases fill in what earlier ones left blank. Run in GitHub Actions."""
import io, json, os, re, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from privacy import mask_all
from manifests import SHEETS, PAGES, SHEET, absolute, get, RIF

FIELDS = {  # our name: possible column names (lower case)
    "title": ["title"], "agency": ["agency"], "originator": ["originator"],
    "date": ["doc date", "document date"], "type": ["doc type", "document type"],
    "from": ["from name", "from"], "to": ["to name", "to"], "file": ["file num", "file number"],
    "comments": ["comments"], "series": ["record series"],
}


def clean(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%m/%d/%Y")
    s = re.sub(r"\s+", " ", str(v)).strip()
    return "" if s.lower() in ("nan", "nat", "none") else s


def sheet_rows(release, url):
    df = pd.read_excel(io.BytesIO(get(url)))
    cols = {c.lower().strip(): c for c in df.columns}
    rcol = next(cols[c] for c in cols if c.startswith("record n"))
    wcol = cols.get("formerly withheld")
    dcol = cols.get("nara release date")
    for _, r in df.iterrows():
        rif = clean(r[rcol])
        if not RIF.fullmatch(rif):
            continue
        rel = release
        if release == "2017-2018":
            m = re.search(r"(2017|2018)", clean(r[dcol]) if dcol else "")
            rel = m.group(1) if m else "2017"
        out = {"release": rel, "withheld": clean(r[wcol]) if wcol else ""}
        for k, names in FIELDS.items():
            c = next((cols[n] for n in names if n in cols), None)
            out[k] = clean(r[c]) if c is not None else ""
        yield rif, out


def main(out="index/meta.json"):
    sources = [("2017-2018", SHEETS["2017-2018"])]
    for rel, url in PAGES.items():
        sh = [absolute(u) for u in SHEET.findall(get(url).decode("utf8", "replace"))]
        if sh:
            sources.append((rel, sh[0]))
    sources.append(("2023", SHEETS["2023"]))
    meta = {}
    for rel, url in sources:
        n = 0
        for rif, row in sheet_rows(rel, url):
            m = meta.setdefault(rif, {"withheld": {}})
            if row["withheld"]:
                m["withheld"][row["release"]] = row["withheld"]
            for k in FIELDS:
                if row[k] and row[k] != "01/01/0000":
                    m[k] = row[k]   # later releases win
            n += 1
        print(rel, url, n, "rows", file=sys.stderr)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(mask_all(meta), open(out, "w"), separators=(",", ":"))
    print(len(meta), "records with details", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:])
