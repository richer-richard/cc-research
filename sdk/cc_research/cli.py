"""cc-research console entry point.

First-argument dispatch mirrors the /research slash command:
  cc-research "<query>"        full research loop
  cc-research plan "<query>"   plan only
  cc-research resume <run-id>  resume a run
  cc-research login|whoami|logout

`plan` and `resume` are reserved ONLY as the exact first token; anything else is
treated as a query.
"""

from __future__ import annotations

import argparse
import sys

from . import __version__

USAGE = """cc-research — multi-agent deep research on Claude models (headless Agent SDK front-end)

Usage:
  cc-research "<query>"                 Run the full research loop.
  cc-research plan "<query>"            Plan only (write plan.md), then stop.
  cc-research resume <run-id>           Resume an interrupted run.
  cc-research login [--api-key K] [--force]
  cc-research whoami
  cc-research logout

Run / plan / resume flags:
  --budget FLOAT   optional hard cost cap in USD (default: none — runs are uncapped)
  --max-turns INT  max agent turns (default 60)
  --max-waves INT  max research waves (default 2)
  --citation-style S  reference-section style: inline|mla|apa|chicago (default inline)
  --model NAME     orchestrator model alias/id (default sonnet)
  --api-key KEY    use this API key for this run (overrides stored creds; Console billing)
  --out DIR        directory in which runs/ is created (default: current directory)

Dispatch: the FIRST token selects the mode. `plan` and `resume` are reserved only
as the exact first token; everything else is a query (e.g.
`cc-research "how do teams plan sprints"` is a full-loop query).

Auth: default is Sign in with Claude (OAuth subscription -> monthly Agent SDK
credit). An API key is the metered fallback. See `cc-research login`.
"""


def _add_run_flags(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--budget", type=float, default=None,
                    help="optional hard cost cap in USD (default: none — uncapped)")
    # default None so `resume` can tell "not passed" (restore from meta.json) from an
    # explicit override; the 60/2 defaults are applied in runner.run() for new runs.
    ap.add_argument("--max-turns", type=int, default=None, dest="max_turns")
    ap.add_argument("--max-waves", type=int, default=None, dest="max_waves")
    ap.add_argument("--citation-style", choices=["inline", "mla", "apa", "chicago"],
                    default=None, dest="citation_style",
                    help="reference-section style (default: inline)")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--api-key", default=None, dest="api_key")
    ap.add_argument("--out", default=None)


def _cmd_run(mode: str, args: list[str]) -> int:
    prog = "cc-research" if mode == "full" else f"cc-research {mode}"
    ap = argparse.ArgumentParser(prog=prog)
    _add_run_flags(ap)
    ap.add_argument("query", nargs="+", help="the research question")
    ns = ap.parse_args(args)
    from .runner import run
    return run(
        query_text=" ".join(ns.query), mode=mode, budget=ns.budget,
        max_turns=ns.max_turns, max_waves=ns.max_waves, model=ns.model,
        api_key=ns.api_key, out=ns.out, citation_style=ns.citation_style,
    )


def _cmd_resume(args: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="cc-research resume")
    _add_run_flags(ap)
    ap.add_argument("run_id", help="a run id under runs/")
    ns = ap.parse_args(args)
    from .runner import run
    return run(
        query_text=None, mode="resume", run_id=ns.run_id, budget=ns.budget,
        max_turns=ns.max_turns, max_waves=ns.max_waves, model=ns.model,
        api_key=ns.api_key, out=ns.out, citation_style=ns.citation_style,
    )


def _cmd_login(args: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="cc-research login")
    ap.add_argument("--api-key", default=None, dest="api_key",
                    help="validate and store this API key non-interactively")
    ap.add_argument("--force", action="store_true",
                    help="re-authenticate even if an existing login is detected")
    ns = ap.parse_args(args)
    from . import auth
    return auth.login(api_key=ns.api_key, force=ns.force)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if argv[0] in ("--version", "-V"):
        print(f"cc-research {__version__}")
        return 0

    first = argv[0]
    try:
        if first == "login":
            return _cmd_login(argv[1:])
        if first == "whoami":
            from . import auth
            return auth.whoami()
        if first == "logout":
            from . import auth
            return auth.logout()
        if first == "plan":
            return _cmd_run("plan", argv[1:])
        if first == "resume":
            return _cmd_resume(argv[1:])
        return _cmd_run("full", argv)  # full loop on the entire argument string
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
