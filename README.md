# Release Delta (working name)

Lines up two releases of the same government document and maps what the newer
one reveals and what it newly hides. First collection: the JFK Assassination
Records (NARA releases 2017-2018, 2021, 2022, 2023, 2025).

## Layout
- `pipeline/delta.py` – core: render, OCR, page matching, registration, reveal/hide classification. `python pipeline/delta.py OLD.pdf NEW.pdf --out out --overlays`
- `pipeline/manifests.py` – builds the cross-release index from NARA's release spreadsheets and pages.
- `pipeline/run_batch.py` – processes one shard of pairs (used by the workflow).
- `pipeline/make_synthetic.py`, `pipeline/score.py` – synthetic test with planted redactions.
- `.github/workflows/delta.yml` – index + 20 parallel shards on GitHub Actions.

Site (static, Cloudflare free tier) comes after the design gate.
