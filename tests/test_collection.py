"""End-to-end check of pipeline/collection.py with no network and no uploads:
python tests/test_collection.py   (needs tesseract, like the real run)

Builds two tiny PDFs: the old one has a black box over a line of text, the new one
shows the text. The new version is delivered in two parts to exercise concatenation, and its
first URL is bogus to exercise the fallback. Expects a revealed span on the covered line."""
import json, os, sys, tempfile
os.environ["NO_UPLOAD"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import pymupdf
import collection

FILLER = ["The committee reviewed the schedule of hearings and the written statements received.",
          "Several documents were produced in response to the subpoena issued in the spring.",
          "The office kept a log of calls, visits and correspondence for the whole period.",
          "Staff prepared a summary of the findings for the members and the public record."]
PAGE1 = ["Report of the Special Counsel", "Section one covers the background of the inquiry.",
         "Alexander Hamilton met the courier at the harbor office."] + FILLER * 5
PAGE2 = ["Appendix A lists every witness interviewed.", "Witnesses were interviewed between March and June."] + FILLER * 5
COVER = 2          # index of the line that is covered in the old version


def write_page(doc, lines, cover=None):
    page = doc.new_page(width=612, height=792)
    for i, line in enumerate(lines):
        y = 60 + i * 30
        page.insert_text((72, y), line, fontsize=16, fontname="helv")
        if i == cover:
            page.draw_rect(pymupdf.Rect(70, y - 16, 540, y + 6), color=(0, 0, 0), fill=(0, 0, 0))
    return page


def make(path, pages, cover_first=False):
    doc = pymupdf.open()
    for n, lines in enumerate(pages):
        write_page(doc, lines, COVER if (cover_first and n == 0) else None)
    doc.save(path)


def test_collection_end_to_end():
    collection.RETRIES = 1
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        os.makedirs(src)
        make(os.path.join(src, "old.pdf"), [PAGE1, PAGE2], cover_first=True)
        make(os.path.join(src, "new-a.pdf"), [PAGE1])
        make(os.path.join(src, "new-b.pdf"), [PAGE2])
        cfg = {"slug": "tiny", "name": "Tiny", "documents": [{"id": "report", "title": "Tiny report"}],
               "versions": [
                   {"id": "2019-04", "date": "2019-04-18", "label": "Old", "sources": [
                       {"name": "all", "urls": [os.path.join(src, "old.pdf")]}]},
                   {"id": "2020-11", "date": "2020-11-02", "label": "New", "sources": [
                       {"name": "part A", "urls": [os.path.join(src, "missing.pdf"), os.path.join(src, "new-a.pdf")]},
                       {"name": "part B", "urls": [os.path.join(src, "new-b.pdf")]}]}],
               "comparisons": [{"doc": "report", "old": "2019-04", "new": "2020-11"}]}
        os.makedirs(os.path.join(td, "root", "collections"))
        cpath = os.path.join(td, "root", "collections", "tiny.json")
        json.dump(cfg, open(cpath, "w"))
        made = collection.main("tiny", root=os.path.join(td, "root"), work=os.path.join(td, "work"))
        assert made == ["report__2019-04__2020-11"], made
        res = os.path.join(td, "root", "results", "tiny")
        d = json.load(open(os.path.join(res, made[0], "delta.json")))
        assert d["summary"]["pages_old"] == 2 and d["summary"]["pages_new"] == 2, d["summary"]
        rev = [s for s in d["spans"] if s["kind"] == "revealed" and s["band"] > 0 and s["page_new"] == 0]
        assert rev, d["spans"]
        text = " ".join(s["text"] for s in rev).lower()
        assert "hamilton" in text or "courier" in text or "harbor" in text, text
        v = json.load(open(os.path.join(res, "versions.json")))
        assert not v["errors"] and v["versions"]["2020-11"]["pages"] == 2
        assert len(v["versions"]["2020-11"]["sha256"]) == 64 and len(v["versions"]["2020-11"]["parts"]) == 2
        man = json.load(open(os.path.join(td, "root", "images", "tiny-manifest.json")))
        assert man[made[0]]["p"].get("0"), man
    print("ok")


def test_discover_two_documents_mocked():
    """Per-document discovery with the Wayback CDX, capture and live fetches mocked (no network)."""
    collection.RETRIES = 1
    collection.SLEEP = 0
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        os.makedirs(src)
        covered, shown = os.path.join(src, "covered.pdf"), os.path.join(src, "shown.pdf")
        make(covered, [PAGE1, PAGE2], cover_first=True)
        make(shown, [PAGE1, PAGE2])
        import shutil
        shutil.copyfile(shown, os.path.join(src, "shown2.pdf"))
        sha1 = collection.sha1_b32
        d_cov, d_shown = sha1(covered), sha1(shown)
        captures = {"20251219214135": covered, "20251228043838": shown, "20251219214301": covered}
        cdx = {
            "EFTA00000160": [{"timestamp": "20251219214135", "statuscode": "200", "digest": d_cov, "length": "1"},
                             {"timestamp": "20251228043838", "statuscode": "200", "digest": d_shown, "length": "1"}],
            "EFTA00000470": [{"timestamp": "20251219214301", "statuscode": "200", "digest": d_cov, "length": "1"}],
        }
        live = {"EFTA00000160": os.path.join(src, "shown2.pdf"),          # same bytes as the latest capture: dropped
                "EFTA00000470": shown,                                     # differs from its only capture: kept
                "EFTA00000999": os.path.join(src, "missing.pdf")}
        calls = []

        def fake_cdx(url):
            calls.append(url)
            if "DataSet%201/" not in url:
                return []
            efta = url.rsplit("/", 1)[1][:-4]
            return cdx.get(efta, [])

        collection.cdx_rows = lambda url: fake_cdx(url)
        collection.capture_url = lambda disc, ts, url: captures[ts]
        collection.live_url = lambda url: live[url.rsplit("/", 1)[1][:-4]]
        root = os.path.join(td, "root")
        os.makedirs(os.path.join(root, "collections"))
        json.dump({"ids": [{"efta": "EFTA00000160", "dataset": 1}, {"efta": "EFTA00000470"}, {"efta": "EFTA00000999"}]},
                  open(os.path.join(root, "collections", "seed.json"), "w"))
        cfg = {"slug": "tinyd", "name": "Tiny discover", "documents": [], "versions": [], "comparisons": [],
               "discover": {"seed": "collections/seed.json", "datasets": [1, 2],
                            "url_pattern": "https://www.justice.gov/epstein/files/DataSet%20{dataset}/{efta}.pdf",
                            "cdx": "cdx://{url}", "capture_url": "x"}}
        cpath = os.path.join(root, "collections", "tinyd.json")
        json.dump(cfg, open(cpath, "w"))
        made = collection.main("tinyd", root=root, work=os.path.join(td, "work"))
        today = collection.datetime.datetime.now(collection.datetime.timezone.utc).date().isoformat()
        assert sorted(made) == sorted(["EFTA00000160__2025-12-19__2025-12-28", f"EFTA00000470__2025-12-19__{today}"]), made
        res = os.path.join(root, "results", "tinyd")
        v = json.load(open(os.path.join(res, "versions.json")))
        docs = v["documents"]
        assert docs["EFTA00000160"]["kept"] == ["2025-12-19", "2025-12-28"] and docs["EFTA00000160"]["dataset"] == 1
        assert docs["EFTA00000470"]["dataset"] == 1 and len(docs["EFTA00000470"]["kept"]) == 2
        assert "no status-200" in docs["EFTA00000999"]["skipped"], docs["EFTA00000999"]
        for key in made:
            d = json.load(open(os.path.join(res, key, "delta.json")))
            rev = [x for x in d["spans"] if x["kind"] == "revealed" and x["band"] > 0]
            assert rev, key
        assert os.path.exists(os.path.join(root, "images", "tinyd-manifest.json"))
    print("ok discover")


def test_bare_year_ids_rejected():
    try:
        collection.validate({"versions": [{"id": "2025"}], "comparisons": []})
    except SystemExit:
        return
    raise AssertionError("bare-year id accepted")


if __name__ == "__main__":
    test_bare_year_ids_rejected()
    test_collection_end_to_end()
    test_discover_two_documents_mocked()
