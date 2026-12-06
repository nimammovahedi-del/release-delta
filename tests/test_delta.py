"""Fast checks with no downloads: python tests/test_delta.py"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import delta as D


def test_reason_label_and_overlay(tmp="/tmp/rd-test.jpg"):
    img = np.full((400, 600), 255, np.uint8)
    other = img.copy()
    words = [D.Word("OTHER", 10, 10, 60, 20, 90, (1, 1, 1)), D.Word("4", 75, 10, 15, 20, 90, (1, 1, 1)),
             D.Word("SCOTTI,", 10, 60, 80, 20, 90, (1, 1, 2)), D.Word("Elio", 95, 60, 50, 20, 90, (1, 1, 2))]
    img[10:30, 10:90] = 0
    img[60:80, 10:145] = 0
    spans = D.compare_words(words, other, np.eye(3), 0, 0, "hidden")
    assert [(s.kind, s.text) for s in spans] == [("reason-label", "OTHER 4"), ("hidden", "SCOTTI, Elio")]
    D.draw_overlay(img, [], spans, tmp, other, np.eye(3))


def test_boilerplate():
    for t in ["2022 RELEASE UNDER THE PRESIDENT", "NW 65990 Docid:32378992 Page 1", "13-00000", "Page 2"]:
        assert D.is_boilerplate(t), t
    for t in ["SCOTTI, Elio", "Richard Ober", "March 1971"]:
        assert not D.is_boilerplate(t), t


def test_salience_bands():
    import salience as S
    mk = lambda t, kind="revealed", words=None: {"text": t, "kind": kind, "method": "white-out",
                                                 "words": words or len(t.split()), "conf": 92, "page_new": 0}
    assert S.score_span(mk("the"))[1] == 0
    assert S.score_span(mk("SCOTTI, Elio"))[1] >= 2
    assert S.score_span(mk("JUAN FERNANDEZ DE it is noted the only weapons obtained"), years=1)[1] == 3
    assert S.score_span(mk("Security Matter Anarchist", "hidden"))[1] == 3


def test_change_regions_find_new_text():
    import cv2, driver
    old = np.full((300, 400), 255, np.uint8)
    new = old.copy()
    cv2.putText(new, "SECRET NAME", (40, 150), cv2.FONT_HERSHEY_SIMPLEX, 1, 0, 2)
    regs = driver.change_regions(new, old, np.ones_like(old, bool))
    assert len(regs["reveal"]) == 1 and not regs["hide"]
    box = np.full((300, 400), 255, np.uint8)       # an outline alone is not content
    cv2.rectangle(box, (30, 120), (300, 170), 0, 2)
    regs = driver.change_regions(old, box, np.ones_like(old, bool))
    assert not regs["hide"], regs


if __name__ == "__main__":
    test_reason_label_and_overlay(); test_boilerplate(); test_salience_bands(); test_change_regions_find_new_text()
    print("ok")
