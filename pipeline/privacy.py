"""Keep Social Security numbers off the site and out of the repo.

NARA's 2025 JFK release left some people's numbers readable. mask() replaces
anything shaped like one (123-45-6789, also with stray spaces) in text that is
saved or published. The page images that show one are withheld by functions/img,
which reads the list this script writes.

python pipeline/privacy.py      mask every saved file, and add their pages to functions/ssn-pages.json
"""
import json
import os
import re
import subprocess

# OCR sometimes reads the first digit as a sign such as ¢
SSN = re.compile(r"(?<![\d\-])[\d\u00a2\u00a3\u00a7\u20ac]\d{2} ?[-\u2010-\u2014] ?\d{2} ?[-\u2010-\u2014] ?\d{4}(?![\d\-])")
MASK = "XXX-XX-XXXX"
_D = r" ?(-|\\u201[0-4]|‐|‑|‒|–|—) ?"
_GREP = "[0-9]{2}" + _D + "[0-9]{2}" + _D + "[0-9]{4}|" + MASK
LIST = "functions/ssn-pages.json"


def mask(text):
    return SSN.sub(MASK, text) if text else text


def mask_all(obj):
    """mask() on every string in a JSON value."""
    if isinstance(obj, str):
        return mask(obj)
    if isinstance(obj, list):
        return [mask_all(x) for x in obj]
    if isinstance(obj, dict):
        return {k: mask_all(v) for k, v in obj.items()}
    return obj


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, (list, dict)):
        for x in obj.values() if isinstance(obj, dict) else obj:
            yield from _strings(x)


def pages_with_numbers(delta):
    """Page numbers (newer version) of the differences whose text holds a number, masked or not."""
    return {s["page_new"] for s in delta.get("spans", [])
            if s.get("page_new") is not None and (MASK in (s.get("text") or "") or SSN.search(s.get("text") or ""))}


def main():
    listed = json.load(open(LIST)) if os.path.exists(LIST) else {}
    files = subprocess.run(["grep", "-rlE", _GREP,
                            "results", "summaries", "index"], capture_output=True, text=True).stdout.split("\n")
    n = 0
    for f in filter(None, files):
        raw = new = open(f, encoding="utf-8").read()
        data = json.loads(raw)
        # replace whole strings in the raw text, so the rest of the file stays as it is
        for t in {t for t in _strings(data) if SSN.search(t)}:
            for ascii_only in (True, False):
                new = new.replace(json.dumps(t, ensure_ascii=ascii_only), json.dumps(mask(t), ensure_ascii=ascii_only))
        if new != raw:
            n += 1
            assert json.loads(new) == mask_all(data), f
            open(f, "w", encoding="utf-8").write(new)
        if f.endswith("delta.json"):
            rif = f.split("/")[-2].split("__")[0]
            pages = pages_with_numbers(data)
            if pages:
                listed[rif] = sorted(set(listed.get(rif, [])) | pages)
    json.dump(dict(sorted(listed.items())), open(LIST, "w"), separators=(",", ":"))
    print(f"{n} files masked, {sum(map(len, listed.values()))} pages of {len(listed)} records withheld")


if __name__ == "__main__":
    main()
