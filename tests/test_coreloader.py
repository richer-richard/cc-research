"""Frontmatter parsing for the shared-core loader (cc_research.coreloader).

_split_frontmatter feeds load_agents() and read_method(); if it mis-parses an
agent's `tools`/`model` or the skill body, both front-ends drift. These are
pure-stdlib helpers (no SDK import needed).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk"))
from cc_research import coreloader  # noqa: E402


class SplitFrontmatter(unittest.TestCase):
    def test_basic_keys_and_body(self):
        text = "---\nname: foo\nmodel: sonnet\ntools: Read, Write\n---\nBody 1\nBody 2"
        meta, body = coreloader._split_frontmatter(text)
        self.assertEqual(meta["name"], "foo")
        self.assertEqual(meta["model"], "sonnet")
        self.assertEqual(meta["tools"], "Read, Write")
        self.assertEqual(body, "Body 1\nBody 2")

    def test_no_frontmatter_returns_whole_body(self):
        text = "no fm here\njust body"
        meta, body = coreloader._split_frontmatter(text)
        self.assertEqual(meta, {})
        self.assertEqual(body, "no fm here\njust body")

    def test_quotes_stripped_and_comments_skipped(self):
        text = "---\nname: \"quoted\"\n# a comment\ndesc: 'single'\n---\nB"
        meta, _body = coreloader._split_frontmatter(text)
        self.assertEqual(meta["name"], "quoted")
        self.assertEqual(meta["desc"], "single")
        self.assertNotIn("#", meta)

    def test_horizontal_rule_stays_in_body(self):
        text = "---\nname: x\n---\nintro\n\n---\n\nafter hr"
        meta, body = coreloader._split_frontmatter(text)
        self.assertEqual(meta["name"], "x")
        self.assertTrue(body.startswith("intro"))
        self.assertIn("after hr", body)


class Csv(unittest.TestCase):
    def test_splits_and_trims(self):
        self.assertEqual(coreloader._csv("Read, Write,  Glob"), ["Read", "Write", "Glob"])

    def test_empty_and_blank(self):
        self.assertEqual(coreloader._csv(""), [])
        self.assertEqual(coreloader._csv("   "), [])


if __name__ == "__main__":
    unittest.main()
