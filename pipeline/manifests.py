"""Build the cross-release index for the JFK collection.

Each NARA release page has a spreadsheet (or, for 2025, an HTML table) listing
record numbers (RIF, e.g. 104-10020-10016) and file names. A record released in
several years gives a chain of versions: 2017 -> 2023 -> 2025 and so on.
Every consecutive pair in a chain is one delta job.

Output: index/versions.json  {rif: [{release, url, pages, date}, ...]}
        index/pairs.json     [{rif, old, new}, ...]
Run in GitHub Actions (archives.gov is reachable there).
"""
import io, json, os, re, sys, urllib.request
import pandas as pd

BASE = "https://www.archives.gov/files/research/jfk/"
UA = {"User-Agent": "release-delta research crawler"}
SHEETS = {
    "2017-2018": BASE + "national-archives-jfk-assassination-records-2017-2018-release.xlsx",
    "2023": BASE + "national-archives-jfk-assassination-records-2023-release.xlsx",
}
PAGES = {  # release pages without a spreadsheet: scrape the table
    "2021": "https://www.archives.gov/research/jfk/release-2021",
    "2022": "https://www.archives.gov/research/jfk/release-2022",
    "2025": "https://www.archives.gov/research/jfk/release-2025",
}
RIF = re.compile(r"\d{3}-\d{5}-\d{5}")


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def from_sheet(release, url):
    df = pd.read_excel(io.BytesIO(get(url)))
    out = []
    for _, r in df.iterrows():
        fn = str(r.get("File Name", "")).strip()
        rif = str(r.get("Record Num", "")).strip()
        if not RIF.fullmatch(rif) or not fn or fn == "nan":
            continue
        out.append({"rif": rif, "release": release, "url": BASE + "releases/" + fn.lstrip("/"),
                    "pages": None if pd.isna(r.get("Num Pages")) else int(r["Num Pages"]),
                    "date": str(r.get("NARA Release Date", ""))})
    return out


def from_page(release, url):
    out, seen, page = [], set(), 0
    while True:
        html = get(url + (f"?page={page}" if page else "")).decode("utf8", "replace")
        links = re.findall(r'href="(https://www\.archives\.gov/files/research/jfk/releases/[^"]+\.pdf)"', html, re.I)
        new = [l for l in links if l not in seen]
        if not new:
            break
        for l in new:
            seen.add(l)
            m = RIF.search(l.rsplit("/", 1)[-1])
            if m:
                out.append({"rif": m.group(0), "release": release, "url": l, "pages": None, "date": ""})
        if f"page={page + 1}" not in html:
            break
        page += 1
    return out


ORDER = ["2017-2018", "2021", "2022", "2023", "2025"]


def main(out_dir="index"):
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for rel, url in SHEETS.items():
        rows += from_sheet(rel, url); print(rel, len(rows), file=sys.stderr)
    for rel, url in PAGES.items():
        try:
            rows += from_page(rel, url); print(rel, len(rows), file=sys.stderr)
        except Exception as e:  # keep going; report the gap
            print("FAILED", rel, e, file=sys.stderr)
    versions = {}
    for r in rows:
        versions.setdefault(r["rif"], []).append(r)
    pairs = []
    for rif, vs in versions.items():
        vs.sort(key=lambda v: ORDER.index(v["release"]))
        for a, b in zip(vs, vs[1:]):
            pairs.append({"rif": rif, "old": a, "new": b})
    json.dump(versions, open(f"{out_dir}/versions.json", "w"))
    json.dump(pairs, open(f"{out_dir}/pairs.json", "w"))
    multi = sum(len(v) > 1 for v in versions.values())
    print(f"{len(versions)} records, {multi} with 2+ versions, {len(pairs)} pairs", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:])
