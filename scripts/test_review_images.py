#!/usr/bin/env python3
"""Vault images under z_asts/ become /reviews-assets/ URLs at sync time."""
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "sync_vault_reviews", Path(__file__).with_name("sync-vault-reviews.py")
)
sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync)

FM = '---\ntitle: "T"\ncover: "../../../z_asts/cover.png"\n---\n'


def rewrite(body):
    out, names = sync.rewrite_asset_images(FM + body)
    assert out.startswith(FM)  # frontmatter is never touched
    return out[len(FM):], names


class RewriteAssetImagesTest(unittest.TestCase):
    def test_vault_asset_becomes_static_url(self):
        body, names = rewrite("a ![Sony's share](../../../z_asts/hcmc--big--chart.png) b")
        self.assertEqual(body, "a ![Sony's share](/reviews-assets/hcmc--big--chart.png) b")
        self.assertEqual(names, {"hcmc--big--chart.png"})

    def test_title_is_kept(self):
        body, _ = rewrite('![x](../z_asts/a.png "A title")')
        self.assertEqual(body, '![x](/reviews-assets/a.png "A title")')

    def test_spaces_encoded_or_bracketed(self):
        for src in ("![x](../z_asts/my%20chart.png)", "![x](<../z_asts/my chart.png>)"):
            body, names = rewrite(src)
            self.assertEqual(body, "![x](/reviews-assets/my%20chart.png)")
            self.assertEqual(names, {"my chart.png"})

    def test_everything_else_is_left_alone(self):
        for body in (
            "![x](https://example.com/z_asts/a.png)",  # external
            "![x](a.png)",  # not under z_asts
            "![x](../not_z_asts/a.png)",
            "[x](../z_asts/a.png)",  # a link, not an image
            "![x](/reviews-assets/a.png)",  # already rewritten
        ):
            out, names = rewrite(body)
            self.assertEqual(out, body)
            self.assertEqual(names, set())

    def test_idempotent(self):
        once, _ = rewrite("![x](../../../z_asts/a.png)")
        twice, names = sync.rewrite_asset_images(FM + once)
        self.assertEqual(twice, FM + once)
        self.assertEqual(names, set())

    def test_no_frontmatter_is_untouched(self):
        self.assertEqual(sync.rewrite_asset_images("![x](../z_asts/a.png)"), ("![x](../z_asts/a.png)", set()))


if __name__ == "__main__":
    unittest.main()
