"""Offline check of the CREST archive.org grouping: python tests/test_crest_ia.py"""
import os, sys
os.environ["NO_UPLOAD"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import collection as c

T = "Soviet Military Capabilities in the Caribbean Area"
rows = [
    # kept: two different job prefixes, same title and date
    {"identifier": "CIA-RDP87M01152R000100340002-6", "title": T, "date": "1962-10-05T00:00:00Z"},
    {"identifier": "CIA-RDP87B00858R000400010001-3", "title": T.upper() + ".", "date": "1962-10-05"},
    # same job prefix: copies filed together, dropped
    {"identifier": "CIA-RDP80B01676R000100010001-1", "title": "Estimate of the situation in southeast Asia", "date": "1965-01-02"},
    {"identifier": "CIA-RDP80B01676R000200020002-2", "title": "Estimate of the situation in southeast Asia", "date": "1965-01-02"},
    # generic title
    {"identifier": "CIA-RDP79T00975A000100010001-1", "title": "Central Intelligence Bulletin of the day", "date": "1970-03-03"},
    {"identifier": "CIA-RDP79T01049A000100010001-1", "title": "Central Intelligence Bulletin of the day", "date": "1970-03-03"},
    # missing date
    {"identifier": "CIA-RDP78-03061A000100010001-1", "title": "Report on the Berlin tunnel operation", "date": None},
    {"identifier": "CIA-RDP81-00280R000100010001-1", "title": "Report on the Berlin tunnel operation"},
    # too short
    {"identifier": "CIA-RDP70-00001R000100010001-1", "title": "Short title", "date": "1960-01-01"},
    {"identifier": "CIA-RDP71-00002R000100010001-1", "title": "Short title", "date": "1960-01-01"},
    # not CIA-RDP
    {"identifier": "OTHER-1", "title": T, "date": "1962-10-05"},
]
# a title in more than 6 items is dropped even with a shared date
rows += [{"identifier": f"CIA-RDP{80 + i}-00001R000100010001-1", "title": "Very common title used many times over", "date": "1980-01-01"} for i in range(7)]

assert c.crest_job_prefix("CIA-RDP87M01152R000100340002-6") == "CIA-RDP87M01152R"
assert c.crest_job_prefix("CIA-RDP78-03061A000100010001-1") == "CIA-RDP78-03061A"
g = c.crest_ia_groups(rows)
assert len(g) == 1, g
assert g[0]["date"] == "1962-10-05" and len(g[0]["ids"]) == 2, g
assert c.crest_ia_groups(rows, max_docs=0) == []
print("ok: job-prefix rule, generic-title filter, date requirement, frequency cap")
