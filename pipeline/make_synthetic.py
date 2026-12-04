"""Build a test pair from one real released PDF, with known ground truth.

OLD = real pages with some words blacked out and some whited out, plus a fake
      cover sheet, re-scanned (small rotation, scale, shift, noise).
NEW = real pages, with one span newly blacked out (to test 'hidden').
Writes old.pdf, new.pdf and truth.json.
"""
import json
import sys
import random

import cv2
import numpy as np
import pymupdf

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from delta import render, ocr  # noqa: E402

random.seed(7)


def to_pdf(imgs, path):
    doc = pymupdf.open()
    for im in imgs:
        ok, buf = cv2.imencode(".png", im)
        h, w = im.shape
        page = doc.new_page(width=w * 72 / 150, height=h * 72 / 150)
        page.insert_image(page.rect, stream=buf.tobytes())
    doc.save(path)


def rescan(im, angle=0.6, scale=0.985, dx=9, dy=-6):
    h, w = im.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    M[:, 2] += (dx, dy)
    out = cv2.warpAffine(im, M, (w, h), borderValue=255)
    noise = np.random.default_rng(1).normal(0, 6, out.shape)
    return np.clip(out + noise, 0, 255).astype(np.uint8)


def main(src, out_dir):
    pages = render(src)
    words = [ocr(p) for p in pages]
    truth = {"revealed": [], "hidden": []}
    old_pages, new_pages = [], []
    for pi, (img, ws) in enumerate(zip(pages, words)):
        old, new = img.copy(), img.copy()
        lines = {}
        for w in ws:
            lines.setdefault(w.line, []).append(w)
        long_lines = [l for l in lines.values() if len(l) >= 4]
        random.shuffle(long_lines)
        for k, line in enumerate(long_lines[:3]):
            run = line[1:3]
            x0 = min(w.x for w in run) - 2
            y0 = min(w.y for w in run) - 2
            x1 = max(w.x + w.w for w in run) + 2
            y1 = max(w.y + w.h for w in run) + 2
            colour = 0 if k % 2 == 0 else 255
            cv2.rectangle(old, (x0, y0), (x1, y1), colour, -1)
            truth["revealed"].append({"page_new": pi, "method": "black-box" if colour == 0 else "white-out",
                                      "text": " ".join(w.text for w in run)})
        if len(long_lines) > 3:
            run = long_lines[3][:2]
            x0 = min(w.x for w in run) - 2
            y0 = min(w.y for w in run) - 2
            x1 = max(w.x + w.w for w in run) + 2
            y1 = max(w.y + w.h for w in run) + 2
            cv2.rectangle(new, (x0, y0), (x1, y1), 0, -1)
            truth["hidden"].append({"page_new": pi, "text": " ".join(w.text for w in run)})
        old_pages.append(rescan(old))
        new_pages.append(new)
    cover = np.full_like(pages[0], 255)
    cv2.putText(cover, "WITHDRAWAL NOTICE - PAGE INSERTED", (120, 400), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 4)
    to_pdf([cover] + old_pages, f"{out_dir}/old.pdf")
    to_pdf(new_pages, f"{out_dir}/new.pdf")
    json.dump(truth, open(f"{out_dir}/truth.json", "w"), indent=1)
    print(len(truth["revealed"]), "revealed,", len(truth["hidden"]), "hidden planted")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
