"""Run-directory bookkeeping for the on-disk evidence schema.

    runs/<run_id>/
      meta.json                      run metadata (drives resume + the plugin's Stop-hook audit)
      plan.md                        scope + strands + per-strand budgets (written by the orchestrator)
      strands/<strand>.sources.jsonl per-researcher source shards
      strands/<strand>.claims.jsonl  per-researcher claim shards
      sources.jsonl                  canonical numbered sources (written by the synthesizer)
      claims.jsonl                   canonical merged claims (written by the synthesizer)
      report.md                      final cited report (full mode only)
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


def create_run(out_dir, query: str, mode: str, budget: float, max_turns: int, max_waves: int) -> Path:
    run_id = new_run_id()
    run_dir = runs_root(out_dir) / run_id
    (run_dir / "strands").mkdir(parents=True, exist_ok=True)
    write_meta(run_dir, {
        "run_id": run_id,
        "query": query,
        "mode": mode,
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
    existing_strands = sorted(p.name for p in (run_dir / "strands").glob("*.claims.jsonl")) \
        if (run_dir / "strands").is_dir() else []
    return {
        "run_dir": str(run_dir),
        "report_exists": report.is_file(),
        "report_path": str(report),
        "n_sources": _count_lines(run_dir / "sources.jsonl"),
        "n_claims": _count_lines(run_dir / "claims.jsonl"),
        "n_strand_shards": len(existing_strands),
    }
