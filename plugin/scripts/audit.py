#!/usr/bin/env python3
"""cc-research Stop-hook audit.

Runs when Claude finishes responding. If the most recent research run was
supposed to produce a report (meta.json `expect_report: true`), this verifies:

  1. report.md exists, and
  2. every [S<n>] citation in report.md has a backing entry in sources.jsonl,
     and the report actually cites something.

On failure it returns {"decision": "block", "reason": ...} on stdout with exit 0
(the reliable channel for Stop hooks; `systemMessage` is added as a nice-to-have).
On success — or for any non-research / plan-only / already-complete session — it
exits 0 silently (allow). It is deliberately fail-open: any unexpected error
allows the stop, so the hook can never wedge a session.

Stdlib only.
"""

import json
import os
import re
import sys
from pathlib import Path

CITATION_TOKEN = re.compile(r"\bS\d+\b")
BRACKET_GROUP = re.compile(r"\[([^\]\n]+)\]")


def _allow() -> None:
    """Permit the stop. No output needed."""
    sys.exit(0)


def _block(reason: str) -> None:
    """Block the stop via the reliable decision channel, plus a systemMessage."""
    print(json.dumps({
        "decision": "block",
        "reason": reason,
        "systemMessage": "cc-research audit: " + reason,
    }))
    sys.exit(0)


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _source_ids(sources_path: Path) -> set:
    ids = set()
    if not sources_path.exists():
        return ids
    for line in sources_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        sid = obj.get("id")
        if isinstance(sid, str):
            ids.add(sid)
    return ids


def _cited_ids(report_text: str) -> set:
    cited = set()
    for group in BRACKET_GROUP.findall(report_text):
        for token in CITATION_TOKEN.findall(group):
            cited.add(token)
    return cited


def _latest_run_with_meta(runs_dir: Path):
    if not runs_dir.is_dir():
        return None
    candidates = [d for d in runs_dir.iterdir() if d.is_dir() and (d / "meta.json").exists()]
    if not candidates:
        return None
    # Run ids are sortable UTC timestamps; fall back to mtime if not.
    candidates.sort(key=lambda d: (d.name, d.stat().st_mtime))
    return candidates[-1]


def main() -> None:
    raw = sys.stdin.read() if not sys.stdin.isatty() else ""
    payload = {}
    if raw.strip():
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {}

    # Avoid loops: if we already blocked once this stop cycle, let it stop.
    if payload.get("stop_hook_active"):
        _allow()

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    runs_dir = Path(project_dir) / "runs"

    run = _latest_run_with_meta(runs_dir)
    if run is None:
        _allow()  # no cc-research run here -> not our concern

    meta = _read_json(run / "meta.json") or {}
    mode = meta.get("mode", "full")
    expect_report = meta.get("expect_report", mode == "full")
    status = meta.get("status")

    # Plan-only runs, or runs the operator marked done/abandoned, are not enforced.
    if not expect_report or status in ("complete", "abandoned"):
        _allow()

    report_path = run / "report.md"
    if not report_path.exists():
        _block(
            f"run '{run.name}' expected a report but {report_path} is missing. "
            "Finish the loop: run the synthesizer to write report.md, or mark the run "
            "complete/abandoned in meta.json."
        )

    report_text = report_path.read_text(encoding="utf-8", errors="replace")
    cited = _cited_ids(report_text)
    source_ids = _source_ids(run / "sources.jsonl")

    if not cited:
        _block(
            f"report.md for run '{run.name}' contains no [S<n>] citations. A research "
            "report must cite its sources from sources.jsonl."
        )

    unbacked = sorted(cited - source_ids, key=lambda s: int(s[1:]))
    if unbacked:
        preview = ", ".join(unbacked[:10])
        _block(
            f"report.md cites {len(unbacked)} source id(s) with no backing entry in "
            f"sources.jsonl: {preview}. Add the missing sources (with matching \"id\") or "
            "fix the citations so every [S<n>] resolves."
        )

    _allow()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        # Fail open: never wedge the session because of an audit error.
        sys.exit(0)
