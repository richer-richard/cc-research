#!/usr/bin/env python3
"""cc-research (Codex) Stop-hook audit.

Runs when a Codex turn ends. If the most recent research run was supposed to
produce a report (meta.json `expect_report: true`, OR per-strand sources exist),
this verifies:

  1. report.md exists, and
  2. the report cites at least one source, and every `[#<id>]` citation has a
     backing entry (matching `id`) in one of the per-strand `sources-*.jsonl`
     files.

On failure it writes a reason to stderr and exits 2. For a Codex Stop hook that
makes Codex CONTINUE, turning the reason into a new prompt — i.e. it re-prompts
the orchestrator to finish/fix the report rather than hard-rejecting the turn.
On success — or for any non-research / plan-only / already-complete / stale
session — it exits 0 silently (allow). It is deliberately fail-open: any
unexpected error exits 0, so the hook can never wedge a session. The in-skill
self-audit in SKILL.md is the backstop for when this hook is unavailable
(`plugin_hooks` off, or an untrusted directory).

The project directory comes from the hook payload `cwd` (Codex provides `cwd`
in the Stop payload; there is no CLAUDE_PROJECT_DIR). Stdlib only.
"""

import json
import os
import re
import sys
import time
from pathlib import Path

# Inline citation sigil, e.g. [#protocol-differences-s1]
CITATION = re.compile(r"\[#([^\]\s]+)\]")

# A run whose evidence files are ALL older than this is treated as abandoned, so an
# earlier unfinished run can never block an unrelated later turn in the same project.
STALE_AFTER_SECONDS = 6 * 60 * 60  # 6 hours


def _allow() -> None:
    sys.exit(0)


def _block(reason: str) -> None:
    # Codex Stop hook: exit code 2 with the reason on stderr tells Codex to
    # continue and feed `reason` back as a new prompt (re-prompting the
    # orchestrator to finish/fix the report). This is the documented
    # continuation signal; it is NOT a hard rejection.
    print("cc-research audit: " + reason, file=sys.stderr)
    sys.exit(2)


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _ids(run_dir: Path, glob_pat: str) -> set:
    """Collect every `id` from matching per-strand JSONL files."""
    ids = set()
    for path in run_dir.glob(glob_pat):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        for line in text.splitlines():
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
    return set(CITATION.findall(report_text))


def _latest_run_with_meta(runs_dir: Path):
    if not runs_dir.is_dir():
        return None
    candidates = [d for d in runs_dir.iterdir() if d.is_dir() and (d / "meta.json").exists()]
    if not candidates:
        return None
    candidates.sort(key=lambda d: (d.name, d.stat().st_mtime))
    return candidates[-1]


def _newest_mtime(run_dir: Path) -> float:
    """Newest mtime among a run's evidence files (0.0 if none can be stat'd)."""
    paths = [run_dir / "meta.json", run_dir / "plan.md", run_dir / "report.md"]
    paths += list(run_dir.glob("sources-*.jsonl")) + list(run_dir.glob("claims-*.jsonl"))
    newest = 0.0
    for p in paths:
        try:
            newest = max(newest, p.stat().st_mtime)
        except Exception:
            continue
    return newest


def _has_sources(run_dir: Path) -> bool:
    """True if any per-strand sources file exists (i.e. retrieval happened)."""
    return any(run_dir.glob("sources-*.jsonl"))


def main() -> None:
    raw = sys.stdin.read() if not sys.stdin.isatty() else ""
    payload = {}
    if raw.strip():
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {}

    if payload.get("stop_hook_active"):
        _allow()  # avoid loops: we already requested a continuation this stop cycle

    # Codex delivers the working directory in the Stop payload as `cwd`.
    project_dir = payload.get("cwd") or os.environ.get("CODEX_PROJECT_DIR") or os.getcwd()
    runs_dir = Path(project_dir) / "runs"

    run = _latest_run_with_meta(runs_dir)
    if run is None:
        _allow()  # no cc-research run here -> not our concern

    meta = _read_json(run / "meta.json") or {}
    mode = meta.get("mode", "full")
    status = meta.get("status")

    if status in ("complete", "abandoned"):
        _allow()  # finished, or operator marked it done

    # Scope to a run plausibly worked on this session: if every evidence file is
    # older than the staleness window, treat the run as abandoned so it cannot block
    # an unrelated later turn in the same project.
    newest = _newest_mtime(run)
    if newest and (time.time() - newest) > STALE_AFTER_SECONDS:
        _allow()

    # Enforce a report when the run intended one: meta says so, OR retrieval clearly
    # happened (per-strand sources exist — e.g. a plan-only run resumed past planning).
    # A plan-only run that never retrieved has no sources and stays exempt.
    expect_report = meta.get("expect_report", mode == "full") or _has_sources(run)
    if not expect_report:
        _allow()  # plan-only / nothing retrieved

    report_path = run / "report.md"
    if not report_path.exists():
        _block(
            f"run '{run.name}' expected a report but {report_path} is missing. "
            "Finish the loop: run the synthesizer to write report.md, or mark the run "
            "complete/abandoned in meta.json."
        )

    report_text = report_path.read_text(encoding="utf-8", errors="replace")
    cited = _cited_ids(report_text)
    source_ids = _ids(run, "sources-*.jsonl")
    claim_ids = _ids(run, "claims-*.jsonl")

    if not cited:
        _block(
            f"report.md for run '{run.name}' has no [#<id>] citations. A research report "
            "must cite sources from the per-strand sources-*.jsonl files."
        )

    unbacked = sorted(cited - source_ids)
    if unbacked:
        preview = ", ".join(unbacked[:10])
        hint = ""
        if any(u in claim_ids for u in unbacked):
            hint = (" Some are CLAIM ids (…-c<n>), not source ids — cite the source ids from "
                    "each claim's source_ids array instead.")
        _block(
            f"report.md cites {len(unbacked)} id(s) with no backing entry in any "
            f"sources-*.jsonl: {preview}.{hint} Add the missing sources or fix the citations "
            "so every [#<id>] resolves to a source id."
        )

    _allow()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)  # fail open
