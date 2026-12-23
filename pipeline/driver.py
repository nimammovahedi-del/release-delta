"""Release Delta driver, version 2.

Changes from version 1 (see the pipeline review doc):
  * Pixels first. Pages are lined up and compared as images at 150 DPI. OCR
    runs only on the areas where ink appeared or disappeared, so unchanged
    pages cost no OCR at all.
  * OCR runs on whole pages (Tesseract needs the layout) but only on pages
    that changed; only words touching a changed area are kept. Word
    confidence is kept on every span. (300 DPI and image clean-up were tested
    on real pairs and read names no better than 150 DPI, so they are off.)
  * Page matching: same page count -> pair by position and accept a pair when
    the alignment fits. Otherwise a light OCR pass (100 DPI) matches pages by
    their words. Pairs whose versions look like different documents are
    flagged "different-contents".
  * Changed areas with no readable words (photos, signatures, handwriting)
    are reported as "image" spans.
  * Every span gets a salience score and band (salience.py).

Usage: python driver.py OLD.pdf NEW.pdf --out out_dir [--overlays]
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict

import cv2
import numpy as np

from delta import (DPI, INK, DARK, Span, render, pdf_metadata, ocr, match_pages,
                   register, residual_ok, compare_words, draw_overlay)
from privacy import mask_all
from salience import score_spans

FIT_OK = 0.6
MIN_CHANGED_PX = 40        # changed ink pixels (at 150 DPI) for an area to count
IMAGE_SPAN_PX = 1500       # changed pixels with no words -> report as an image change


# ---------------------------------------------------------------- page pairing
def pair_pages(old_pdf, new_pdf, old_imgs, new_imgs):
    """Return (pairs, method, Hs). pairs = [(i, j, score)], Hs = {(i, j): (H, fit, inliers)}."""
    n, m = len(old_imgs), len(new_imgs)
    Hs = {}

    def check(i, j):
        H, inl = register(old_imgs[i], new_imgs[j])
        fit = residual_ok(old_imgs[i], new_imgs[j], H) if H is not None else 0.0
        Hs[(i, j)] = (H, round(fit, 3), inl)
        return fit

    if n == m:
        fits = [check(i, i) for i in range(n)]
        if n and sum(f >= FIT_OK for f in fits) >= max(1, 0.7 * n):
            return [(i, i, round(f, 3)) for i, f in enumerate(fits)], "position", Hs
    # fall back: light OCR at 100 DPI to match pages by their words
    lo_o = render(old_pdf, 100)
    lo_n = render(new_pdf, 100)
    pairs = match_pages([ocr(x) for x in lo_o], [ocr(x) for x in lo_n], old_imgs, new_imgs)
    for i, j, _ in pairs:
        if (i, j) not in Hs:
            check(i, j)
    return pairs, "words", Hs


# ---------------------------------------------------------------- change map
def solid_dark(img):
    """Mask of solid dark blocks (black-box redactions), not ordinary text."""
    dark = (img < DARK).astype(np.uint8)
    return cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((9, 15), np.uint8)).astype(bool)


def change_regions(new, old_w, valid):
    """Areas (x, y, w, h, changed_px) in the new page's frame where ink appears
    (reveal) or disappears (hide). old_w is the old page warped onto the new frame."""
    k3 = np.ones((3, 3), np.uint8)
    ink_n, ink_o = new < INK, old_w < INK
    blk_n, blk_o = solid_dark(new), solid_dark(old_w)
    ink_o_d = cv2.dilate(ink_o.astype(np.uint8), k3, iterations=2).astype(bool)
    ink_n_d = cv2.dilate(ink_n.astype(np.uint8), k3, iterations=2).astype(bool)
    blk_o_d = cv2.dilate(blk_o.astype(np.uint8), k3).astype(bool)
    blk_n_d = cv2.dilate(blk_n.astype(np.uint8), k3).astype(bool)
    reveal = (ink_n & ~ink_o_d) | (ink_n & blk_o_d & ~blk_n)
    hide = (ink_o & ~ink_n_d) | (ink_o & blk_n_d & ~blk_o)
    out = {}
    for name, mask in (("reveal", reveal & valid), ("hide", hide & valid)):
        m = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        # drop long straight lines: the outlines reviewers drew around a
        # redaction appear or vanish with the redaction, they are not content
        lines = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, 41), np.uint8)) | \
            cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((41, 1), np.uint8))
        m = m & ~cv2.dilate(lines, np.ones((3, 3), np.uint8))
        merged = cv2.dilate(m, np.ones((9, 31), np.uint8))       # join letters into words and lines
        cnt, lab, stats, _ = cv2.connectedComponentsWithStats(merged)
        regs = []
        for c in range(1, cnt):
            x, y, w, h, _ = stats[c]
            px = int(m[y:y + h, x:x + w][lab[y:y + h, x:x + w] == c].sum())
            if px >= MIN_CHANGED_PX:
                regs.append((int(x), int(y), int(w), int(h), px))
        out[name] = regs
    return out


# ---------------------------------------------------------------- driver
def run(old_pdf, new_pdf, out_dir, overlays=False, years=None):
    os.makedirs(out_dir, exist_ok=True)
    old_imgs, new_imgs = render(old_pdf), render(new_pdf)
    pairs, method, Hs = pair_pages(old_pdf, new_pdf, old_imgs, new_imgs)

    n, m = len(old_imgs), len(new_imgs)
    good = [Hs[(i, j)][1] for i, j, _ in pairs if (i, j) in Hs]
    ratio = max(n, m) / max(1, min(n, m))
    share = sum(f >= FIT_OK for f in good) / max(1, min(n, m))
    contents = "different" if (ratio > 1.3 and share < 0.5) or (min(n, m) and share < 0.25) else "same"

    report = {
        "version": 2,
        "old": {"file": os.path.basename(old_pdf), **pdf_metadata(old_pdf)},
        "new": {"file": os.path.basename(new_pdf), **pdf_metadata(new_pdf)},
        "dpi": DPI, "matching": method, "pairing": 3, "contents": contents,
        "page_pairs": [],
        "unmatched_old_pages": sorted(set(range(n)) - {p[0] for p in pairs}),
        "unmatched_new_pages": sorted(set(range(m)) - {p[1] for p in pairs}),
        "spans": [],
    }
    ocr_pages = 0
    for i, j, score in pairs:
        H, fit, inl = Hs.get((i, j), (None, 0.0, 0))
        entry = {"old": i, "new": j, "match": score, "inliers": inl, "fit": fit}
        if H is None or fit < FIT_OK:
            entry["status"] = "unregistered" if H is None else "poor-fit"
            report["page_pairs"].append(entry)
            continue
        entry["status"] = "ok"
        entry["H"] = [round(float(v), 6) for v in H.ravel()]
        new, old = new_imgs[j], old_imgs[i]
        size = (new.shape[1], new.shape[0])
        old_w = cv2.warpPerspective(old, H, size, borderValue=255)
        valid = cv2.warpPerspective(np.ones_like(old), H, size, borderValue=0).astype(bool)
        valid = cv2.erode(valid.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
        regs = change_regions(new, old_w, valid)
        entry["changed_areas"] = {k: len(v) for k, v in regs.items()}
        revealed, hidden = [], []
        Hinv = np.linalg.inv(H)
        # OCR the whole page (layout analysis needs context), but only pages
        # that changed, and keep only words that touch a changed area.
        if regs["reveal"]:
            words = _touching(ocr(new), regs["reveal"], np.eye(3))
            ocr_pages += 1
            got = compare_words(words, old_w, np.eye(3), j, i, "revealed")
            for s in got:
                if s.bbox_old:
                    s.bbox_old = _map(Hinv, s.bbox_old)
            revealed += got
            revealed += _image_spans(regs["reveal"], words, np.eye(3), Hinv, j, i, "revealed")
        if regs["hide"]:
            words = _touching(ocr(old), regs["hide"], H)
            ocr_pages += 1
            hidden += compare_words(words, new, H, i, j, "hidden")
            hidden += _image_spans(regs["hide"], words, H, Hinv, j, i, "hidden")
        entry["revealed"] = sum(s.kind == "revealed" for s in revealed)
        entry["hidden"] = sum(s.kind == "hidden" for s in hidden)
        report["page_pairs"].append(entry)
        report["spans"] += [asdict(s) for s in revealed + hidden]
        if overlays and (revealed or hidden):
            draw_overlay(new, revealed, hidden, os.path.join(out_dir, f"new-p{j + 1}.jpg"), old, Hinv)

    score_spans(report["spans"], years=years, contents=contents)
    sp = report["spans"]
    real = [s for s in sp if s["band"] > 0]
    report["summary"] = {
        "pages_old": n, "pages_new": m, "pages_matched": len(pairs),
        "pages_ok": sum(p["status"] == "ok" for p in report["page_pairs"]),
        "ocr_pages": ocr_pages, "contents": contents,
        "revealed_spans": sum(s["kind"] == "revealed" for s in real),
        "revealed_chars": sum(s["chars"] for s in real if s["kind"] == "revealed"),
        "hidden_spans": sum(s["kind"] == "hidden" for s in real),
        "hidden_chars": sum(s["chars"] for s in real if s["kind"] == "hidden"),
        "image_spans": sum(s["method"] == "image" for s in real),
        "bands": {b: sum(s["band"] == b for s in sp) for b in range(4)},
        "top_salience": max((s["salience"] for s in sp), default=0),
        "reason_labels": sorted({s["text"] for s in sp if s["kind"] == "reason-label"}),
    }
    with open(os.path.join(out_dir, "delta.json"), "w") as f:
        json.dump(mask_all(report), f, indent=1)
    return report


def _touching(words, regions, H, pad=6):
    """Words (in their own page frame) whose box, mapped by H into the new
    frame, overlaps a changed region."""
    out = []
    for w in words:
        x, y, ww, hh = _map(H, [w.x, w.y, w.w, w.h])
        for rx, ry, rw, rh, _ in regions:
            if x < rx + rw + pad and rx - pad < x + ww and y < ry + rh + pad and ry - pad < y + hh:
                out.append(w)
                break
    return out


def _image_spans(regions, words, H, Hinv, j, i, kind):
    """Changed areas with lots of ink change but no readable words: photos,
    signatures, handwriting."""
    spans = []
    boxes = [_map(H, [w.x, w.y, w.w, w.h]) for w in words]
    for x, y, w, h, px in regions:
        if px < IMAGE_SPAN_PX:
            continue
        if any(bx < x + w and x < bx + bw and by < y + h and y < by + bh for bx, by, bw, bh in boxes):
            continue
        spans.append(Span(j, i, kind, "image", "", 0, 0, [x, y, w, h], _map(Hinv, [x, y, w, h])))
    return spans


def _map(H, box):
    x, y, w, h = box
    pts = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]]).reshape(-1, 1, 2)
    q = cv2.perspectiveTransform(pts, H).reshape(-1, 2)
    x0, y0 = q.min(0)
    x1, y1 = q.max(0)
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--out", default="out")
    ap.add_argument("--overlays", action="store_true")
    ap.add_argument("--years", type=int, default=None, help="years between the two releases")
    a = ap.parse_args()
    r = run(a.old, a.new, a.out, a.overlays, a.years)
    print(json.dumps(r["summary"], indent=1))
