#!/usr/bin/env python3
"""Sync review files from the vault to the blog content directory.

Copies reviews from ~/vault/hcmc/reviews/ (year-nested) to
content/reviews/ (flat), skipping non-review files. The blog's
_index.md cascade handles layout assignment.

Usage:
  cd ~/vault/hcmp/o315/blog
  python3 scripts/sync-vault-reviews.py --dry-run
  python3 scripts/sync-vault-reviews.py            # add/update only
  python3 scripts/sync-vault-reviews.py --prune    # also remove blog files with no matching vault review
"""

import argparse
import os
import re
import shutil
import yaml
from urllib.parse import unquote

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BLOG_ROOT = os.path.dirname(SCRIPT_DIR)
CONTENT_REVIEWS = os.path.join(BLOG_ROOT, "content", "reviews")
VAULT_REVIEWS = os.path.normpath(os.path.join(BLOG_ROOT, "..", "..", "..", "hcmc", "reviews"))

# Files and directories to skip entirely
SKIP_FILES = {"batch_move.py", "low-score-audit.md", "reviews.md"}


def parse_frontmatter(filepath):
    """Parse YAML frontmatter. Returns (dict, raw_content) or (None, raw_content)."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except (OSError, IOError):
        return None, ""

    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return None, content
    try:
        fm = yaml.safe_load(match.group(1))
        return fm, content
    except yaml.YAMLError:
        return None, content


def strip_layout_field(content):
    """Remove layout: review from frontmatter if present (cascade handles it)."""
    return re.sub(r"^layout:\s*review\s*\n", "", content, count=1, flags=re.MULTILINE)


def has_body_content(filepath):
    """Check if a review has actual content after the frontmatter."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except (OSError, IOError):
        return False
    match = re.match(r"^---\s*\n.*?\n---\s*\n?", content, re.DOTALL)
    if not match:
        return False
    body = content[match.end():].strip()
    # A bare URL alone doesn't count as content
    if not body or (body.startswith("http") and "\n" not in body.strip()):
        return False
    return True


# [text](other-review.md) or [text](../2025/other-review.md#frag), not images
_MD_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+?\.md)(#[^)\s]*)?\)")


def rewrite_review_links(content, slug_by_filename, warn=print):
    """Point links between vault reviews at their blog URLs.

    In the vault a review links to another review by relative path
    (`[text](other-review.md)`), which Obsidian follows. The blog is flat
    and keyed by slug, so the same link becomes `/reviews/<slug>/`. Only
    the body is touched, and only links whose target is a synced review
    with a frontmatter `slug`; anything else is left exactly as written.
    """
    match = re.match(r"^---\s*\n.*?\n---\s*\n?", content, re.DOTALL)
    if not match:
        return content
    head, body = content[:match.end()], content[match.end():]

    def repl(m):
        text, dest, frag = m.group(1), m.group(2), m.group(3) or ""
        if "://" in dest:
            return m.group(0)
        target = os.path.basename(unquote(dest))
        if target not in slug_by_filename:
            return m.group(0)
        slug = slug_by_filename[target]
        if not slug:
            warn(f"  Warning: link to {target} left as-is (target review has no slug)")
            return m.group(0)
        return f"[{text}](/reviews/{slug}/{frag})"

    return head + _MD_LINK.sub(repl, body)


def is_review_file(filepath, filename):
    """Check if a file should be synced as a review."""
    if filename in SKIP_FILES:
        return False
    if not filename.endswith(".md"):
        return False

    fm, _ = parse_frontmatter(filepath)
    if not isinstance(fm, dict):
        return False

    # Skip index files (year indexes like 2024.md)
    if fm.get("type") == "index":
        return False

    # Skip no-publish reviews
    tags = fm.get("tags", []) or []
    if "no-publish" in tags:
        return False

    # Must be a review
    if fm.get("type") != "review":
        return False

    # Skip empty reviews (no body content)
    if not has_body_content(filepath):
        return False

    return True


def main():
    parser = argparse.ArgumentParser(description="Sync vault reviews to blog content")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    parser.add_argument("--verbose", action="store_true", help="Show unchanged files too")
    parser.add_argument("--prune", action="store_true", help="Remove blog files with no matching vault review (required for deletions to actually happen)")
    args = parser.parse_args()

    if not os.path.isdir(VAULT_REVIEWS):
        print(f"Error: vault reviews not found at {VAULT_REVIEWS}")
        return 1

    # Collect vault reviews: slug -> source path
    vault_reviews = {}
    for dirpath, _dirnames, filenames in os.walk(VAULT_REVIEWS):
        for fn in filenames:
            filepath = os.path.join(dirpath, fn)
            if is_review_file(filepath, fn):
                if fn in vault_reviews:
                    print(f"  Warning: slug collision: {fn} (keeping {vault_reviews[fn]})")
                else:
                    vault_reviews[fn] = filepath

    print(f"Found {len(vault_reviews)} reviews in vault")

    # filename -> frontmatter slug (None when the review has none), for
    # rewriting links between reviews
    slug_by_filename = {}
    for fn, path in vault_reviews.items():
        fm, _ = parse_frontmatter(path)
        slug_by_filename[fn] = (fm or {}).get("slug")

    # Sync to blog
    added = 0
    updated = 0
    unchanged = 0

    for slug, src_path in sorted(vault_reviews.items()):
        dst_path = os.path.join(CONTENT_REVIEWS, slug)
        _, src_content = parse_frontmatter(src_path)
        src_content = strip_layout_field(src_content)
        src_content = rewrite_review_links(src_content, slug_by_filename)

        if os.path.isfile(dst_path):
            with open(dst_path, "r", encoding="utf-8", errors="replace") as f:
                existing = f.read()
            if existing == src_content:
                unchanged += 1
                if args.verbose:
                    print(f"  unchanged: {slug}")
                continue
            action = "update"
            updated += 1
        else:
            action = "add"
            added += 1

        prefix = "[dry-run] " if args.dry_run else ""
        print(f"  {prefix}{action}: {slug}")

        if not args.dry_run:
            with open(dst_path, "w", encoding="utf-8") as f:
                f.write(src_content)

    # Remove orphans (blog files not in vault) -- only when --prune is passed
    removed = 0
    skipped_prune = 0
    for fn in sorted(os.listdir(CONTENT_REVIEWS)):
        if fn == "_index.md":
            continue
        if not fn.endswith(".md"):
            continue
        if fn not in vault_reviews:
            if not args.prune:
                skipped_prune += 1
                continue
            removed += 1
            prefix = "[dry-run] " if args.dry_run else ""
            print(f"  {prefix}remove: {fn}")
            if not args.dry_run:
                os.remove(os.path.join(CONTENT_REVIEWS, fn))

    print(f"\n{'[DRY RUN] ' if args.dry_run else ''}Summary:")
    print(f"  Added: {added}")
    print(f"  Updated: {updated}")
    print(f"  Unchanged: {unchanged}")
    print(f"  Removed: {removed}")
    if skipped_prune:
        print(f"  Orphaned in blog but not in vault: {skipped_prune} (pass --prune to remove)")


if __name__ == "__main__":
    main()
