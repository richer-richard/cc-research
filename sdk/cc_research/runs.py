"""Run-directory bookkeeping for the on-disk evidence schema.

    runs/<run_id>/
      meta.json               run metadata (drives resume + the plugin's Stop-hook audit)
      plan.md                 scope + strands + per-strand budgets (written by the orchestrator)
      sources-<strand>.jsonl  per-researcher sources (one file per strand; never shared)
      claims-<strand>.jsonl   per-researcher claims (one file per strand; never shared)
      report.md               final cited report, [#<id>] citations (written by the synthesizer)

There are no canonical merged files: the synthesizer reads every per-strand file
and cites source ids verbatim, and the Stop-hook audit checks citations against
the union of all sources-*.jsonl. meta.json is run metadata, not evidence.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def new_run_id() -> str:
    """UTC timestamp slug, filesystem-safe (no colons), e.g. 2026-05-20T14-03-10Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def runs_root(out_dir) -> Path:
    return Path(out_dir) / "runs"


def create_run(out_dir, query: str, mode: str, budget: float, max_turns: int, max_waves: int,
               citation_style: str = "inline") -> Path:
    run_id = new_run_id()
    run_dir = runs_root(out_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    write_meta(run_dir, {
        "run_id": run_id,
        "query": query,
        "mode": mode,
        "citation_style": citation_style,
        "expect_report": mode == "full",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "budget_usd": budget,
        "max_turns": max_turns,
        "max_waves": max_waves,
        "status": "planning",
    })
    return run_dir


def find_run(out_dir, run_id: str) -> Path:
    run_dir = runs_root(out_dir) / run_id
    if not (run_dir / "meta.json").is_file():
        raise FileNotFoundError(f"No run '{run_id}' found under {runs_root(out_dir)}")
    return run_dir


def read_meta(run_dir) -> dict:
    try:
        return json.loads((Path(run_dir) / "meta.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_meta(run_dir, meta: dict) -> None:
    (Path(run_dir) / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def set_status(run_dir, status: str) -> None:
    meta = read_meta(run_dir)
    meta["status"] = status
    write_meta(run_dir, meta)


def _count_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def summarize(run_dir) -> dict:
    run_dir = Path(run_dir)
    report = run_dir / "report.md"
    source_files = sorted(run_dir.glob("sources-*.jsonl"))
    claim_files = sorted(run_dir.glob("claims-*.jsonl"))
    return {
        "run_dir": str(run_dir),
        "report_exists": report.is_file(),
        "report_path": str(report),
        "n_sources": sum(_count_lines(p) for p in source_files),
        "n_claims": sum(_count_lines(p) for p in claim_files),
        "n_strands": len(claim_files),
    }
