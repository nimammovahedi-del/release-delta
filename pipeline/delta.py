"""Release Delta core pipeline.

Given two releases of the same scanned document (older, newer), find what the
newer release reveals (text that was blacked out or blanked before) and what it
newly hides. Works on image-only scans, which is what NARA publishes.

Steps
  1. Render each PDF page to grayscale at a fixed DPI.
  2. OCR every page with Tesseract, keeping word boxes.
  3. Match pages across releases (releases add cover sheets, drop or reorder pages).
  4. Register each matched page pair (ORB features + RANSAC homography).
  5. For every word in one release, look at the same spot in the other release:
       dark solid block  -> was a black-box redaction
       blank paper       -> was a white-out redaction
       ink present       -> unchanged
  6. Merge flagged words into spans per line and write a JSON report and
     optional overlay images.

Usage: python delta.py OLD.pdf NEW.pdf --out out_dir [--overlays]
"""
from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass, asdict, field

import cv2
import numpy as np
import pymupdf
import pytesseract

DPI = 150
MIN_CONF = 55          # tesseract word confidence to trust a word
DARK = 90              # gray level below which a pixel counts as dark
INK = 140              # gray level below which a pixel counts as ink
MIN_FIT_INK = 2000     # ink pixels needed outside black boxes to score a fit


# ---------------------------------------------------------------- rendering
def render(pdf_path: str, dpi: int = DPI) -> list[np.ndarray]:
    doc = pymupdf.open(pdf_path)
    pages = []
    for p in doc:
        pix = p.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        pages.append(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy())
    return pages


def pdf_metadata(pdf_path: str) -> dict:
    doc = pymupdf.open(pdf_path)
    meta = {k: v for k, v in (doc.metadata or {}).items() if v and v.strip()}
    meta["page_count"] = doc.page_count
    meta["has_text_layer"] = any(p.get_text().strip() for p in doc)
    meta["vector_boxes"] = sum(len(p.get_drawings()) for p in doc)
    meta["annotations"] = sum(len(list(p.annots() or [])) for p in doc)
    return meta


# ---------------------------------------------------------------- OCR
@dataclass
class Word:
    text: str
    x: int
    y: int
    w: int
    h: int
    conf: float
    line: tuple


def ocr(img: np.ndarray) -> list[Word]:
    d = pytesseract.image_to_data(img, config="--psm 3", output_type=pytesseract.Output.DICT)
    out = []
    for i, t in enumerate(d["text"]):
        t = t.strip()
        c = float(d["conf"][i])
        if not t or c < MIN_CONF or not re.search(r"[A-Za-z0-9]", t):
            continue
        out.append(Word(t, d["left"][i], d["top"][i], d["width"][i], d["height"][i], c,
                        (d["block_num"][i], d["par_num"][i], d["line_num"][i])))
    return out


def shingles(words: list[Word], k: int = 2) -> set:
    toks = [re.sub(r"[^a-z0-9]", "", w.text.lower()) for w in words]
    toks = [t for t in toks if len(t) > 1]
    return {" ".join(toks[i:i + k]) for i in range(max(0, len(toks) - k + 1))}


# ---------------------------------------------------------------- page matching
def match_pages(old_words, new_words, old_imgs, new_imgs):
    """Monotone alignment of pages (like a sequence alignment) scored by OCR
    text overlap plus a small image-similarity term. Returns [(i, j, score)]."""
    n, m = len(old_words), len(new_words)
    so = [shingles(w) for w in old_words]
    sn = [shingles(w) for w in new_words]
    thumbs_o = [cv2.resize(i, (64, 84)).astype(np.float32) for i in old_imgs]
    thumbs_n = [cv2.resize(i, (64, 84)).astype(np.float32) for i in new_imgs]

    def sim(i, j):
        a, b = so[i], sn[j]
        txt = len(a & b) / max(1, min(len(a), len(b))) if a and b else 0.0
        ta, tb = thumbs_o[i] - thumbs_o[i].mean(), thumbs_n[j] - thumbs_n[j].mean()
        img = float((ta * tb).sum() / (np.linalg.norm(ta) * np.linalg.norm(tb) + 1e-6))
        return 0.8 * txt + 0.2 * max(0.0, img)

    S = np.array([[sim(i, j) for j in range(m)] for i in range(n)]) if n and m else np.zeros((n, m))
    gap = 0.15
    D = np.zeros((n + 1, m + 1))
    P = np.zeros((n + 1, m + 1), dtype=np.int8)
    for i in range(1, n + 1):
        D[i, 0], P[i, 0] = D[i - 1, 0] - gap, 1
    for j in range(1, m + 1):
        D[0, j], P[0, j] = D[0, j - 1] - gap, 2
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            opts = (D[i - 1, j - 1] + S[i - 1, j - 1], D[i - 1, j] - gap, D[i, j - 1] - gap)
            k = int(np.argmax(opts))
            D[i, j], P[i, j] = opts[k], k
    pairs, i, j = [], n, m
    while i > 0 and j > 0:
        if P[i, j] == 0:
            if S[i - 1, j - 1] > 0.2:
                pairs.append((i - 1, j - 1, round(float(S[i - 1, j - 1]), 3)))
            i, j = i - 1, j - 1
        elif P[i, j] == 1:
            i -= 1
        else:
            j -= 1
    pairs = pairs[::-1]
    # Second pass for re-ordered files: pair the leftover pages by best mutual
    # match, in any order, when the text clearly agrees.
    used_o, used_n = {i for i, _, _ in pairs}, {j for _, j, _ in pairs}
    left_o = [i for i in range(n) if i not in used_o]
    left_n = [j for j in range(m) if j not in used_n]
    if left_o and left_n:
        sub = S[np.ix_(left_o, left_n)]
        extra = []
        for a, i in enumerate(left_o):
            b = int(np.argmax(sub[a]))
            if sub[a, b] >= 0.35 and int(np.argmax(sub[:, b])) == a:
                extra.append((i, left_n[b], round(float(sub[a, b]), 3)))
        pairs = sorted(pairs + extra, key=lambda t: t[1])
    return sorted(pairs + fill_gaps(pairs, n, m, S), key=lambda t: t[1])


def fill_gaps(pairs, n, m, S):
    """Pages with little text score too low to pair, so a run of them is left
    out even when it sits between two matched pages. When the runs of leftover
    old and new pages between two matched neighbours (or before the first and
    after the last match) are the same length, pair them in order. Page
    registration still decides whether each pair is compared."""
    if not pairs:
        return []
    used_o, used_n = {i for i, _, _ in pairs}, {j for _, j, _ in pairs}
    anchors = sorted((i, j) for i, j, _ in pairs)
    bounds = [(-1, -1)] + anchors + [(n, m)]
    out = []
    for (i0, j0), (i1, j1) in zip(bounds, bounds[1:]):
        if i1 <= i0 or j1 <= j0:
            continue
        lo = [i for i in range(i0 + 1, i1) if i not in used_o]
        ln = [j for j in range(j0 + 1, j1) if j not in used_n]
        if lo and len(lo) == len(ln):
            out += [(i, j, round(float(S[i, j]), 3)) for i, j in zip(lo, ln)]
    return out


# ---------------------------------------------------------------- registration
def register(src: np.ndarray, dst: np.ndarray):
    """Homography mapping src pixel coords into dst pixel coords."""
    orb = cv2.ORB_create(5000)
    k1, d1 = orb.detectAndCompute(src, None)
    k2, d2 = orb.detectAndCompute(dst, None)
    if d1 is None or d2 is None or len(k1) < 20 or len(k2) < 20:
        return None, 0
    bf = cv2.BFMatcher(cv2.NORM_HAMMING)
    good = []
    for pair in bf.knnMatch(d1, d2, k=2):
        if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance:
            good.append(pair[0])
    if len(good) < 20:
        return None, len(good)
    a = np.float32([k1[g.queryIdx].pt for g in good]).reshape(-1, 1, 2)
    b = np.float32([k2[g.trainIdx].pt for g in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(a, b, cv2.RANSAC, 4.0)
    return H, int(mask.sum()) if mask is not None else 0


def map_box(H, x, y, w, h):
    pts = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]).reshape(-1, 1, 2)
    q = cv2.perspectiveTransform(pts, H).reshape(-1, 2)
    x0, y0 = q.min(0)
    x1, y1 = q.max(0)
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)


# ---------------------------------------------------------------- classification
def region_state(img: np.ndarray, x, y, w, h) -> str:
    """Look at the inner part of the word box only, so the outline that
    some reviewers drew around a white-out box doesn't count as ink."""
    H, W = img.shape
    ix, iy = max(1, int(w * 0.12)), max(1, int(h * 0.2))
    x0, y0 = max(0, x + ix), max(0, y + iy)
    x1, y1 = min(W, x + w - ix), min(H, y + h - iy)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return "outside"
    r = img[y0:y1, x0:x1]
    dark = float((r < DARK).mean())
    ink = float((r < INK).mean())
    if dark > 0.85:
        return "black"
    if ink < 0.004:
        return "blank"
    return "ink"


# Release stamps, Bates-style footers and page numbers differ between releases
# by design; they are not redactions.
BOILERPLATE = re.compile(
    r"^\W*\d{6}\W*$|nnd project number|^\W*declassified\W+authority\W+nnd|epic\.org|epic-\d{2}-\d{2}-\d{2}|doj-foia-\d{8}|mueller-report-processed|u\.s\. department of justice\s*$|"
    r"attorney work product|may contain material protected under fed|release under|assassination records|records collection|collection act|usc 2107|"
    r"released under|\b[nh]w \d|docid|doc ?ld|case ?#|case ss|^page\b|\bpage \d|^\d{2}- ?0{4,5}$|kennedy assassinati|"
    r"^kennedy$|^ollection|\bdate:|^b?\d{1,2}-\d{2}-\d{4}$|"
    # agency release and classification stamps
    r"approved for rel|\brel \d\b|^approved$|herein is unclassified|authority derived|declassif|classified by|"
    r"background use only|do not reproduce|^(top )?secret\b.{0,12}$|^confidential$|^unclassified$|act of 1992|\b44 usc|"
    # record numbers printed in page headers
    r"^\d{3}-\d{5}-\d{5}$",
    re.I)


# Labels the reviewers wrote inside a redaction to give its legal reason, e.g.
# "JFK Act 6 (4)", "OTHER 4", "6 (1)(B)". When a later release drops one, the
# redaction was lifted: record it as the reason, not as newly hidden text.
REASON = re.compile(r"j[fe]k act|\bact \d ?\(|^(pcl )?other( \d)?$|^\d \(\d\)(\([a-z]\))?$|^\(?b\)? ?\(\d\)|"
                    r"\(b\)\s*\(\d\)|harm to ongoing matter|\bhom\b|personal privacy|investigative technique|grand jury|"
                    r"^\W*(ip|pp|it|gj)\W*$|^\W*((harm|to|ongoing|matter|investigative|technique|personal|privacy|grand|jury)\W*)+$", re.I)


# Release and declassification stamps that change between releases: the NARA
# "Released under the John F. Kennedy Assassination Records Collection Act"
# line, FBI "DATE 06-13-2023 BY ... ADC" and CIA "approved for release" marks.
RELEASE_DATE = re.compile(r"\b\d{1,2}\s?[-/]\s?\d{1,2}\s?[-/]\s?(20)?(17|18|21|22|23|25)\b")
STAMP_WORDS = set("""released release releases leased rel on under the john ohn f kennedy kennedys assassination assassinati
records record collection ollection act of note date pate bate by adc cia for approved nw docid page 1992 usc 2107 sub50
declassified classified derived from exempt info only information herein unclassified authority""".split())


STAMP_EXTRA = re.compile(r"fbi information|ssassinat|^\W*form\W*no\W*$|^\W*\w{2,4} act \d\W*$", re.I)


def stamp_share(text: str) -> float:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    if not toks:
        return 1.0
    return sum(t in STAMP_WORDS for t in toks) / len(toks)


def is_boilerplate(text: str) -> bool:
    if len(re.sub(r"[^A-Za-z0-9]", "", text)) < 3:
        return True
    if BOILERPLATE.search(text) or RELEASE_DATE.search(text) or STAMP_EXTRA.search(text):
        return True
    return len(text.split()) <= 14 and stamp_share(text) >= 0.6


@dataclass
class Span:
    page_new: int
    page_old: int
    kind: str            # revealed | hidden
    method: str          # black-box | white-out
    text: str
    chars: int
    words: int
    bbox_new: list = field(default_factory=list)
    bbox_old: list = field(default_factory=list)
    conf: float = 0.0        # mean OCR confidence of the span's words (0-100)
    salience: int = 0        # 0-100, see salience.py
    band: int = 0            # 0 noise, 1 minor, 2 substantive, 3 major


def compare_words(words, img_other, H, page_self, page_other, kind):
    """For words on one page, check the mapped region on the other page."""
    flagged = []
    for w in words:
        mx, my, mw, mh = map_box(H, w.x, w.y, w.w, w.h)
        st = region_state(img_other, mx, my, mw, mh)
        if st in ("black", "blank"):
            flagged.append((w, st, (mx, my, mw, mh)))
    spans = []
    for key in sorted({f[0].line for f in flagged}):
        group = [f for f in flagged if f[0].line == key]
        # split a line into runs of the same method
        for method in ("black", "blank"):
            g = [f for f in group if f[1] == method]
            if not g:
                continue
            g.sort(key=lambda f: f[0].x)
            text = " ".join(f[0].text for f in g)
            conf = round(sum(f[0].conf for f in g) / len(g), 1)
            xs = [f[0].x for f in g] + [f[0].x + f[0].w for f in g]
            ys = [f[0].y for f in g] + [f[0].y + f[0].h for f in g]
            oxs = [f[2][0] for f in g] + [f[2][0] + f[2][2] for f in g]
            oys = [f[2][1] for f in g] + [f[2][1] + f[2][3] for f in g]
            self_box = [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]
            other_box = [min(oxs), min(oys), max(oxs) - min(oxs), max(oys) - min(oys)]
            if REASON.search(text):
                spans.append(Span(page_self if kind == "revealed" else page_other,
                                  page_other if kind == "revealed" else page_self,
                                  "reason-label", "label", text, len(text), len(g),
                                  self_box if kind == "revealed" else other_box,
                                  other_box if kind == "revealed" else self_box, conf))
                continue
            if is_boilerplate(text):
                continue
            if kind == "hidden" and len(re.sub(r"[^A-Za-z0-9]", "", text)) < 5:
                continue
            if kind == "revealed":
                spans.append(Span(page_self, page_other, kind,
                                  "black-box" if method == "black" else "white-out",
                                  text, len(text), len(g), self_box, other_box, conf))
            else:
                spans.append(Span(page_other, page_self, kind,
                                  "black-box" if method == "black" else "white-out",
                                  text, len(text), len(g), other_box, self_box, conf))
    return spans


def residual_ok(img_a, img_b, H) -> float:
    """Share of ink pixels that line up after warping; a sanity score for H.
    img_a is the older page. Its solid black blocks are left out: they are
    text in the newer page, so they would count as mismatch."""
    warped = cv2.warpPerspective(img_a, H, (img_b.shape[1], img_b.shape[0]), borderValue=255)
    a, b = warped < INK, img_b < INK
    boxes = cv2.morphologyEx((warped < DARK).astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 15), np.uint8))
    if boxes.any():
        a &= ~cv2.dilate(boxes, np.ones((7, 7), np.uint8)).astype(bool)   # and their soft edges
        if a.sum() < MIN_FIT_INK:       # too little left to judge the fit
            return 0.0
    b_d = cv2.dilate(b.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    return float((a & b_d).sum() / max(1, a.sum()))


def draw_overlay(img, revealed, hidden, path, old_img=None, Hinv=None):
    """Side by side: old page warped onto the new page's frame (left), new page (right)."""
    c = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    o = None
    if old_img is not None and Hinv is not None:
        warped = cv2.warpPerspective(old_img, np.linalg.inv(Hinv), (img.shape[1], img.shape[0]), borderValue=255)
        o = cv2.cvtColor(warped, cv2.COLOR_GRAY2BGR)
    revealed = [s for s in revealed if s.kind != "reason-label"]
    hidden = [s for s in hidden if s.kind != "reason-label"]
    for s in revealed:
        x, y, w, h = s.bbox_new
        cv2.rectangle(c, (x - 3, y - 3), (x + w + 3, y + h + 3), (40, 170, 40), 2)
    for s in hidden:
        x, y, w, h = s.bbox_new
        cv2.rectangle(c, (x - 3, y - 3), (x + w + 3, y + h + 3), (30, 30, 220), 2)
    if o is not None:
        for s, col in [(s, (40, 170, 40)) for s in revealed] + [(s, (30, 30, 220)) for s in hidden]:
            x, y, w, h = s.bbox_new
            cv2.rectangle(o, (x - 3, y - 3), (x + w + 3, y + h + 3), col, 2)
        c = np.hstack([o, c])
    c = cv2.resize(c, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    cv2.imwrite(path, c, [cv2.IMWRITE_JPEG_QUALITY, 60])


if __name__ == "__main__":
    # kept for old commands; the driver lives in driver.py
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "driver.py"), run_name="__main__")
