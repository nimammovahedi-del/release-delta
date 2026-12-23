import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
from privacy import MASK, mask, mask_all, pages_with_numbers


def test_masks_numbers_but_not_record_ids():
    assert mask("SSN 123-45-6789.") == f"SSN {MASK}."
    assert mask("123 - 45-6789") == MASK
    assert mask("\u00a223-45-6789") == MASK
    assert mask("123\u201345\u20136789") == MASK
    for keep in ("180-10125-10012", "104-10170-10109", "1975-12-1234", "555-1234", "123-45-67890"):
        assert mask(keep) == keep


def test_mask_all_and_pages():
    d = {"spans": [{"page_new": 4, "text": "a 123-45-6789"}, {"page_new": 5, "text": "b"}, {"page_new": 6, "text": MASK}]}
    assert pages_with_numbers(d) == {4, 6}
    assert mask_all(d)["spans"][0]["text"] == f"a {MASK}"
