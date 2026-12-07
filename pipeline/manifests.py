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
    cols = {c.lower().strip(): c for c in df.columns}
    fcol = next((cols[c] for c in cols if "file" in c and "name" in c), None) or next((cols[c] for c in cols if "file" in c and "num" not in c), None)
    rcol = next((cols[c] for c in cols if c.startswith("record n")), None)
    if not fcol or not rcol:
        print(release, "sheet columns not understood:", list(df.columns), file=sys.stderr)
        return []
    df = df.rename(columns={fcol: "File Name", rcol: "Record Num"})
    out = []
    for _, r in df.iterrows():
        fn = str(r.get("File Name", "")).strip()
        rif = str(r.get("Record Num", "")).strip()
        if fn.lower().startswith("http"):
            fn = fn.split("/files/research/jfk/releases/", 1)[-1]
        if not RIF.fullmatch(rif) or not fn or fn == "nan":
            continue
        date = str(r.get("NARA Release Date", ""))
        rel = release
        if release == "2017-2018":
            m = re.search(r"(2017|2018)", date)
            rel = m.group(1) if m else "2017"
        out.append({"rif": rif, "release": rel, "url": BASE + "releases/" + fn.lstrip("/"),
                    "pages": None if pd.isna(r.get("Num Pages")) else int(r["Num Pages"]),
                    "date": date})
    return out


LINK = re.compile(r'href="((?:https?://www\.archives\.gov)?/files/research/jfk/releases/[^"]+\.pdf)"', re.I)
SHEET = re.compile(r'href="((?:https?://www\.archives\.gov)?/files/research/jfk/[^"]+\.xlsx)"', re.I)


def absolute(u):
    return u if u.startswith("http") else "https://www.archives.gov" + u


def from_page(release, url):
    first = get(url).decode("utf8", "replace")
    sheets = [absolute(u) for u in SHEET.findall(first)]
    print(release, "page bytes", len(first), "pdf links", len(LINK.findall(first)), "sheets", sheets, file=sys.stderr)
    by_name = {absolute(u).rsplit("/", 1)[-1].lower(): absolute(u) for u in LINK.findall(first)}
    for sh in sheets:
        try:
            rows = from_sheet(release, sh)
            if rows:
                fixed = 0
                for r in rows:  # trust the page's real link when the file name matches
                    real = by_name.get(r["url"].rsplit("/", 1)[-1].lower())
                    if real and real != r["url"]:
                        r["url"] = real; fixed += 1
                print(release, "sheet rows", len(rows), "urls fixed from page", fixed, "sample", rows[0]["url"], file=sys.stderr)
                return rows
        except Exception as e:
            print("sheet failed", sh, e, file=sys.stderr)
    out, seen, page = [], set(), 0
    while True:
        html = first if page == 0 else get(url + f"?page={page}").decode("utf8", "replace")
        links = [absolute(u) for u in LINK.findall(html)]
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


ORDER = ["2017", "2018", "2021", "2022", "2023", "2025"]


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
    seen = set()
    for r in rows:
        if r["url"].lower() in seen:
            continue
        seen.add(r["url"].lower())
        versions.setdefault(r["rif"], []).append(r)
    pairs = []
    for rif, vs in versions.items():
        vs.sort(key=lambda v: (ORDER.index(v["release"]), v["date"][-4:] + v["date"][:5]))
        for a, b in zip(vs, vs[1:]):
            pairs.append({"rif": rif, "old": a, "new": b})
    json.dump(versions, open(f"{out_dir}/versions.json", "w"))
    json.dump(pairs, open(f"{out_dir}/pairs.json", "w"))
    from collections import Counter
    print("versions per release:", Counter(r["release"] for vs in versions.values() for r in vs), file=sys.stderr)
    print("pairs by release:", Counter(f"{p['old']['release']}->{p['new']['release']}" for p in pairs), file=sys.stderr)
    multi = sum(len(v) > 1 for v in versions.values())
    print(f"{len(versions)} records, {multi} with 2+ versions, {len(pairs)} pairs", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:])


def pair_key(p):
    """Directory name for one pair, the same as run_batch.py uses."""
    import hashlib
    key = f"{p['rif']}__{p['old']['release']}__{p['new']['release']}"
    if p['old']['release'] == p['new']['release']:
        key += "__" + hashlib.sha1((p['old']['url'] + p['new']['url']).encode()).hexdigest()[:6]
    return key
