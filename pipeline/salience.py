"""Salience: how much a single difference matters, 0-100, in four bands.

  0 noise        stamps, fragments, low confidence, bad alignment (hidden by default)
  1 minor        common words, partial words, lone dates or numbers
  2 substantive  names of people, places, organisations; cryptonyms; file numbers
  3 major        whole sentences or passages; names with roles; anything newly hidden

Signals (all local to one pair; collection-wide rarity is added later by
collect.py when all pairs are in):
  size, kind of content, years secret, reason label lifted on the page,
  direction (newly hidden is rare and newsworthy), OCR confidence.
"""
from __future__ import annotations

import re

BANDS = [(65, 3), (35, 2), (15, 1), (0, 0)]

COMMON = set("""a an and are as at be but by for from had has have he her his i if in is it its
of on or our she that the their them they this to was were which who will with you your not no
yes all any can may per re mr mrs ms dr chief office officer report reported memo memorandum
date subject ref reference copy file files page attached advised information period also""".split())

RE_PERSON = re.compile(r"\b[A-Z][A-Za-z'\-]+,\s+[A-Z][A-Za-z]+|\b[A-Z][a-z]+\s+[A-Z]\.(?:\s|$)|\b(?:Mr|Mrs|Miss|Dr|Gen|Col|Capt)\.?\s+[A-Z]"
                       r"|\b[A-Z][a-z]+\s+[A-Z]\.\s+[A-Z][a-z]+")
RE_CAPS = re.compile(r"\b[A-Z]{3,}(?:[-/][A-Z0-9]+)*\b")               # surnames, cryptonyms, stations
RE_FILENO = re.compile(r"\b[A-Z]{1,4}-?\d{2,}[-/]\d+|\b\d{2,}-\d{2,}(?:-\d+)?\b|\b201-\d+")
RE_AGENCY = re.compile(r"\b(CIA|FBI|KGB|NSA|DIA|INS|State Department|Station|Embassy|Bureau)\b")
RE_ROLE = re.compile(r"\b(source|informant|agent|asset|officer|chief|case officer|cover|contact)\b", re.I)


def _band(score):
    for lo, b in BANDS:
        if score >= lo:
            return b
    return 0


def score_span(s, years=None, page_has_reason=False, contents="same"):
    text = s.get("text") or ""
    kind, method = s.get("kind"), s.get("method")
    if kind == "reason-label":
        return 0, 0                                   # shown as the reason, not as a finding
    if method == "image":
        sc = 40 if kind == "revealed" else 70        # photos, signatures, handwriting
    else:
        letters = re.sub(r"[^A-Za-z0-9]", "", text)
        toks = [t.lower().strip(".,;:()[]{}'\"") for t in text.split()]
        content = [t for t in toks if t and t not in COMMON]
        if len(letters) < 3 or not content:
            return 0, 0
        sc = min(30, 4 * len(content) + len(letters) // 8)            # size
        if RE_PERSON.search(text):
            sc += 30
        elif RE_CAPS.search(text):
            sc += 22
        if RE_FILENO.search(text):
            sc += 15
        if RE_AGENCY.search(text):
            sc += 8
        if RE_ROLE.search(text) and (RE_PERSON.search(text) or RE_CAPS.search(text)):
            sc += 15
        if s.get("words", 0) >= 6:
            sc += 20                                                  # a sentence or more
        if kind == "hidden":
            sc = max(sc, 65) if len(letters) >= 5 else sc             # newly hidden: rare and newsworthy
    if years:
        sc += min(10, 2 * years)                                      # stayed secret longer
    if page_has_reason:
        sc += 5
    conf = s.get("conf") or 0
    if method != "image" and conf:
        sc *= 0.5 + 0.5 * min(1.0, max(0.0, (conf - 50) / 40))       # shaky OCR counts for less
    if contents != "same":
        sc *= 0.3                                                     # probably a different document
    sc = int(max(0, min(100, round(sc))))
    return sc, _band(sc)


def score_spans(spans, years=None, contents="same"):
    reason_pages = {s["page_new"] for s in spans if s["kind"] == "reason-label"}
    for s in spans:
        s["salience"], s["band"] = score_span(s, years, s["page_new"] in reason_pages, contents)
    return spans
