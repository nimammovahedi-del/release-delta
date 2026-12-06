# Release Delta (working name)

Lines up two releases of the same government document and maps what the newer
one reveals and what it newly hides. First collection: the JFK Assassination
Records (NARA releases 2017-2018, 2021, 2022, 2023, 2025).

## Layout
- `pipeline/driver.py` – runs one pair (version 2): line pages up, compare pixels, OCR only pages that changed, score each difference. `python pipeline/driver.py OLD.pdf NEW.pdf --out out --overlays`
- `pipeline/delta.py` – building blocks: rendering, OCR, page matching, registration, word classification, overlays.
- `pipeline/salience.py` – 0-100 score and band (noise, minor, substantive, major) for each difference.
- `pipeline/manifests.py` – builds the cross-release index from NARA's release spreadsheets and pages.
- `pipeline/run_batch.py` – processes one shard of pairs (used by the workflow).
- `pipeline/make_synthetic.py`, `pipeline/score.py` – synthetic test with planted redactions.
- `.github/workflows/delta.yml` – index + 20 parallel shards on GitHub Actions.

Site (static, Cloudflare free tier) comes after the design gate.
