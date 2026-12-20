#!/usr/bin/env python3
"""Unit & safety tests for Emerald Wilderness GitHub Profile automation."""
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fetch_activity  # noqa: E402
import generate_visuals  # noqa: E402


class TestGeneratedAssets(unittest.TestCase):
    def test_all_activity_svgs_are_valid_xml(self):
        act_dir = os.path.join(ROOT, "assets", "activity")
        svgs = [f for f in os.listdir(act_dir) if f.endswith(".svg")]
        self.assertGreaterEqual(len(svgs), 6)
        for fname in svgs:
            path = os.path.join(act_dir, fname)
            tree = ET.parse(path)
            self.assertTrue(tree.getroot().tag.endswith("svg"), f"{fname} root is not <svg>")

    def test_no_scripts_or_external_imports_in_svgs(self):
        act_dir = os.path.join(ROOT, "assets", "activity")
        for fname in os.listdir(act_dir):
            if not fname.endswith(".svg"):
                continue
            with open(os.path.join(act_dir, fname), encoding="utf-8") as fh:
                txt = fh.read().lower()
            self.assertNotIn("<script", txt, f"{fname} contains <script>")
            self.assertNotIn("@import", txt, f"{fname} contains @import")
            self.assertNotIn('href="javascript:', txt, f"{fname} contains javascript: URI")

    def test_no_hardcoded_secrets_in_repo(self):
        secret_patterns = [
            re.compile(r"ghp_[A-Za-z0-9]{20,}"),
            re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
            re.compile(r"AKIA[0-9A-Z]{16}"),
        ]
        for rel in ("README.md", ".github/workflows/update-profile.yml", "scripts/fetch_activity.py", "scripts/generate_visuals.py"):
            content = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            for pat in secret_patterns:
                self.assertIsNone(pat.search(content), f"Potential secret in {rel}")


class TestFetchActivity(unittest.TestCase):
    def test_parse_contributions_html(self):
        sample = (
            '<td data-date="2026-12-01" data-level="0"></td>'
            '<td data-date="2026-12-02" data-level="3"></td>'
            '<td data-level="4" data-date="2026-12-03"></td>'
        )
        res = fetch_activity.parse_contributions_html(sample)
        self.assertEqual(len(res), 2)  # primary regex matched first two
        self.assertEqual(res[0], {"date": "2026-12-01", "level": 0})
        self.assertEqual(res[1], {"date": "2026-12-02", "level": 3})

    def test_parse_contributions_alt_order(self):
        sample = '<td data-level="2" data-date="2026-12-05"></td>'
        res = fetch_activity.parse_contributions_html(sample)
        self.assertEqual(res, [{"date": "2026-12-05", "level": 2}])

    def test_malformed_payload_raises(self):
        with self.assertRaises(ValueError):
            fetch_activity.build_snapshot("Niyasmc47", "not-a-dict", [], [], [], {}, [])

    def test_invalid_username_regex(self):
        self.assertIsNone(fetch_activity.VALID_USERNAME_RE.match("bad/user?x=1"))
        self.assertIsNone(fetch_activity.VALID_USERNAME_RE.match("-leading"))
        self.assertIsNotNone(fetch_activity.VALID_USERNAME_RE.match("Niyasmc47"))

    def test_atomic_write_preserves_existing_on_bad_input(self):
        with tempfile.TemporaryDirectory() as td:
            target = os.path.join(td, "snap.json")
            with open(target, "w", encoding="utf-8") as f:
                f.write('{"preserved": true}')
            # Calling main with invalid username must exit non-zero and leave target untouched
            sys.argv = ["fetch_activity.py", "--user", "../evil", "--out", target]
            rc = fetch_activity.main()
            self.assertEqual(rc, 2)
            self.assertEqual(json.load(open(target)), {"preserved": True})


class TestGenerateVisuals(unittest.TestCase):
    def test_empty_snapshot_produces_valid_svgs(self):
        empty = {"username": "Niyasmc47", "fetched_at": "2026-12-20", "repos": [], "contributions": [], "languages_bytes": {}}
        for mode in ("dark", "light"):
            for fn in (generate_visuals.render_living_terrain, generate_visuals.render_growth_rings, generate_visuals.render_signal_ridge):
                svg = fn(empty, mode)
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))

    def test_escapes_malicious_repo_names(self):
        evil = {
            "username": 'evil"<script>',
            "fetched_at": "2026-12-20",
            "repos": [{"name": '<script>alert(1)</script> & "x"', "language": "<b>Go</b>", "pushed_at": "2026-12-20T00:00:00Z", "fork": False}],
            "contributions": [{"date": "2026-12-20", "level": 4}],
            "languages_bytes": {'<img src=x>': 1234},
            "languages_inspected_repos": ["a"],
        }
        for fn in (generate_visuals.render_living_terrain, generate_visuals.render_growth_rings, generate_visuals.render_signal_ridge):
            svg = fn(evil, "dark")
            self.assertNotIn("<script>", svg)
            self.assertNotIn("<img ", svg)
            ET.fromstring(svg)  # must remain valid XML

    def test_write_if_changed_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "test.svg")
            self.assertTrue(generate_visuals.write_if_changed(p, "<svg/>"))
            self.assertFalse(generate_visuals.write_if_changed(p, "<svg/>"))
            self.assertTrue(generate_visuals.write_if_changed(p, "<svg><g/></svg>"))


if __name__ == "__main__":
    unittest.main()
