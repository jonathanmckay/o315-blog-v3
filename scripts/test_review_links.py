#!/usr/bin/env python3
"""Links between vault reviews become blog URLs at sync time."""
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "sync_vault_reviews", Path(__file__).with_name("sync-vault-reviews.py")
)
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

SLUGS = {"book-one.md": "book-one", "no-slug.md": None}
FM = '---\ntitle: "T"\nseries_prev: "2026/book-one.md"\n---\n'


def rewrite(body, warn=lambda _msg: None):
    out = sync.rewrite_review_links(FM + body, SLUGS, warn=warn)
    assert out.startswith(FM)  # frontmatter is never touched
    return out[len(FM):]


class RewriteReviewLinksTest(unittest.TestCase):
    def test_sibling_link_becomes_slug_url(self):
        self.assertEqual(rewrite("a [b c](book-one.md) d"), "a [b c](/reviews/book-one/) d")

    def test_cross_year_link_and_fragment(self):
        self.assertEqual(rewrite("[x](../2025/book-one.md#part)"), "[x](/reviews/book-one/#part)")

    def test_everything_else_is_left_alone(self):
        for body in (
            "[x](https://example.com/book-one.md)",  # external
            "[x](../../2011/some-journal-entry.md)",  # not a review
            "![x](book-one.md)",  # image syntax
            "[x](book-one.pdf)",
            "plain text book-one.md",
        ):
            self.assertEqual(rewrite(body), body)

    def test_target_without_slug_warns_and_is_left_alone(self):
        warnings = []
        self.assertEqual(rewrite("[x](no-slug.md)", warn=warnings.append), "[x](no-slug.md)")
        self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()
