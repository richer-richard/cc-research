"""Stop-hook citation audit (plugin/scripts/audit.py).

Driven as a subprocess (its real interface: stdin JSON + CLAUDE_PROJECT_DIR,
output a {"decision":"block"} JSON on failure, else silent) against fabricated
run directories. Both _allow and _block exit 0, so the discriminator is whether
a block JSON was printed — never the exit code.
"""

import json
import os
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AUDIT = REPO / "plugin" / "scripts" / "audit.py"

FULL_META = {"run_id": "r", "mode": "full", "expect_report": True, "status": "planning"}
PLAN_META = {"run_id": "r", "mode": "plan", "expect_report": False, "status": "planning"}


def run_audit(project_dir, payload="{}"):
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(project_dir)
    proc = subprocess.run([sys.executable, str(AUDIT)], input=payload,
                          capture_output=True, text=True, env=env, timeout=30)
    return proc.returncode, proc.stdout


def blocked(stdout):
    try:
        return json.loads(stdout).get("decision") == "block"
    except Exception:
        return False


def make_run(project_dir, run_id="2026-05-22T00-00-00Z", meta=None, report=None, sources=None):
    run = Path(project_dir) / "runs" / run_id
    run.mkdir(parents=True, exist_ok=True)
    if meta is not None:
        (run / "meta.json").write_text(meta if isinstance(meta, str) else json.dumps(meta))
    if sources is not None:
        (run / "sources-x.jsonl").write_text(sources)
    if report is not None:
        (run / "report.md").write_text(report)
    return run


class FailOpen(unittest.TestCase):
    def test_no_runs_dir_allows(self):
        with tempfile.TemporaryDirectory() as d:
            rc, out = run_audit(d)
            self.assertEqual(rc, 0)
            self.assertFalse(blocked(out))

    def test_stop_hook_active_allows(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=FULL_META)  # would otherwise block (no report)
            rc, out = run_audit(d, json.dumps({"stop_hook_active": True}))
            self.assertEqual(rc, 0)
            self.assertFalse(blocked(out))

    def test_garbage_stdin_allows_when_no_runs(self):
        with tempfile.TemporaryDirectory() as d:
            rc, out = run_audit(d, "not json {{{")
            self.assertEqual(rc, 0)
            self.assertFalse(blocked(out))

    def test_status_complete_allows(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=dict(FULL_META, status="complete"))  # no report, but done
            _rc, out = run_audit(d)
            self.assertFalse(blocked(out))


class Enforcement(unittest.TestCase):
    def test_unbacked_citation_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=FULL_META, sources='{"id":"x-s1","url":"u"}\n',
                     report="Body [#x-s9].\n")  # x-s9 not in sources
            _rc, out = run_audit(d)
            self.assertTrue(blocked(out))

    def test_backed_citation_allows(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=FULL_META, sources='{"id":"x-s1","url":"u"}\n',
                     report="Body [#x-s1].\n")
            _rc, out = run_audit(d)
            self.assertFalse(blocked(out))

    def test_verified_field_row_still_allows(self):
        # Change 3 (v1.1.2): a sources row carrying the optional `verified` field still
        # validates — the audit reads only each row's `id`, so extra fields are ignored.
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=FULL_META,
                     sources='{"id":"x-s1","url":"u","verified":"npm dist-tags latest=19.2.6 @2026-05-22"}\n',
                     report="Body [#x-s1].\n")
            _rc, out = run_audit(d)
            self.assertFalse(blocked(out))

    def test_missing_report_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=FULL_META, sources='{"id":"x-s1","url":"u"}\n')
            _rc, out = run_audit(d)
            self.assertTrue(blocked(out))

    def test_plan_resumed_with_sources_blocks(self):
        # B7: a plan-only run (expect_report False) where retrieval happened must be audited.
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=PLAN_META, sources='{"id":"x-s1","url":"u"}\n')  # no report
            _rc, out = run_audit(d)
            self.assertTrue(blocked(out))

    def test_plan_only_no_sources_allows(self):
        with tempfile.TemporaryDirectory() as d:
            make_run(d, meta=PLAN_META)  # planned, no retrieval, no report
            _rc, out = run_audit(d)
            self.assertFalse(blocked(out))

    def test_stale_run_allows(self):
        with tempfile.TemporaryDirectory() as d:
            run = make_run(d, meta=FULL_META, sources='{"id":"x-s1","url":"u"}\n')  # no report
            old = time.time() - 7 * 3600  # older than the 6h staleness window
            for p in list(run.glob("*")):
                os.utime(p, (old, old))
            _rc, out = run_audit(d)
            self.assertFalse(blocked(out))


if __name__ == "__main__":
    unittest.main()
