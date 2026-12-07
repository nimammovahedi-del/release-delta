"""One-off checks run in Actions: R2 access with the deploy token, NARA sheet columns, page image sizes."""
import hashlib, io, json, os, re, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
out = []
def log(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)

ACCT = "605419df56f382e24ff5b0e9f69da85f"
tok = os.environ.get("CLOUDFLARE_API_TOKEN", "")
def cf(path, method="GET", data=None):
    req = urllib.request.Request("https://api.cloudflare.com/client/v4" + path, method=method, data=data,
                                 headers={"Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")

tid = None
for p in ("/user/tokens/verify", f"/accounts/{ACCT}/tokens/verify"):
    st, j = cf(p); log("verify", p, st, j.get("success"), (j.get("result") or {}).get("status"))
    if j.get("success"): tid = j["result"]["id"]; break
st, j = cf(f"/accounts/{ACCT}/r2/buckets"); log("r2 list", st, j.get("success"), [e.get("code") for e in j.get("errors", [])])
st, j = cf(f"/accounts/{ACCT}/r2/buckets/release-delta-pages/objects/probe/rest.txt", "PUT", b"hello"); log("r2 rest put", st, j.get("success"), [e.get("code") for e in j.get("errors", [])])
try:
    import boto3
    s3 = boto3.client("s3", endpoint_url=f"https://{ACCT}.r2.cloudflarestorage.com", region_name="auto",
                      aws_access_key_id=tid, aws_secret_access_key=hashlib.sha256(tok.encode()).hexdigest())
    s3.put_object(Bucket="release-delta-pages", Key="probe/s3.txt", Body=b"hello", ContentType="text/plain")
    log("s3 put ok", s3.get_object(Bucket="release-delta-pages", Key="probe/s3.txt")["Body"].read())
except Exception as e:
    log("s3 failed", type(e).__name__, str(e)[:200])

# NARA metadata columns
import pandas as pd
from manifests import SHEETS, PAGES, get, SHEET, absolute
for rel, url in SHEETS.items():
    df = pd.read_excel(io.BytesIO(get(url)))
    log("SHEET", rel, len(df), list(df.columns)); log(df.head(2).to_dict("records"))
for rel, url in PAGES.items():
    html = get(url).decode("utf8", "replace")
    sh = [absolute(u) for u in SHEET.findall(html)]
    log("PAGE", rel, "sheets", sh)
    for u in sh[:1]:
        try:
            df = pd.read_excel(io.BytesIO(get(u))); log("  cols", len(df), list(df.columns)); log("  ", df.head(1).to_dict("records"))
        except Exception as e: log("  sheet err", e)
    m = re.search(r"<thead>(.*?)</thead>", html, re.S)
    if m: log("  thead", re.sub(r"<[^>]+>", "|", m.group(1)).replace("\n", "")[:400])
    m = re.search(r"<tbody>\s*(<tr.*?</tr>)", html, re.S)
    if m: log("  row1", re.sub(r"\s+", " ", m.group(1))[:600])

# image sizes for one changed pair
import numpy as np, cv2, tempfile
from delta import render, register
P = {"old": "https://www.archives.gov/files/research/jfk/releases/157-10011-10121.pdf",
     "new": "https://www.archives.gov/files/research/jfk/releases/2018/157-10011-10121.pdf"}
d = json.load(open("results/v2/157-10011-10121__2017__2018/delta.json"))
pp = [p for p in d["page_pairs"] if p.get("revealed") or p.get("hidden")][:2]
with tempfile.TemporaryDirectory() as td:
    for s, u in P.items():
        open(f"{td}/{s}.pdf", "wb").write(get(u))
    for dpi in (100, 120):
        t = time.time(); old = render(f"{td}/old.pdf", dpi); new = render(f"{td}/new.pdf", dpi)
        for p in pp:
            a, b = old[p["old"]], new[p["new"]]
            H, n = register(a, b)
            w = cv2.warpPerspective(a, H, (b.shape[1], b.shape[0]), borderValue=255) if H is not None else a
            for q in (40, 55):
                wb = cv2.imencode(".webp", b, [cv2.IMWRITE_WEBP_QUALITY, q])[1]
                jb = cv2.imencode(".jpg", b, [cv2.IMWRITE_JPEG_QUALITY, q + 10])[1]
                log("img", dpi, b.shape, "webp q", q, len(wb) // 1024, "KB jpg q", q + 10, len(jb) // 1024, "KB")
            cv2.imwrite(f"runs/probe-{dpi}-{p['new']}.webp", b, [cv2.IMWRITE_WEBP_QUALITY, 50])
            cv2.imwrite(f"runs/probe-{dpi}-{p['new']}-old.webp", w, [cv2.IMWRITE_WEBP_QUALITY, 50])
        log("dpi", dpi, "secs", round(time.time() - t, 1))
open("runs/probe-out.txt", "w").write("\n".join(out) + "\n")
