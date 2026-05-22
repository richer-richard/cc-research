"""Headless orchestrator: builds Agent SDK options from the shared core and
drives the research loop, narrating each phase to stdout.

Single source of truth: the subagents come from ``plugin/agents/*.md`` (via
``coreloader.load_agents`` → the SDK ``agents`` option) and the method comes from
``plugin/skills/research-method/SKILL.md`` (injected into the system prompt).
The same files power the interactive plugin. The dollar/turn caps are enforced
natively by ``max_budget_usd`` / ``max_turns``.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from . import auth, runs

# Built-in tools only — no external research APIs, no MCP.
ALLOWED_TOOLS = ["Task", "WebSearch", "WebFetch", "Read", "Write", "Grep", "Glob",
                 "TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"]


def _system_append(method: str) -> str:
    return (
        "You are the cc-research ORCHESTRATOR running headless via the Claude Agent SDK. "
        "Follow the research method below EXACTLY for the requested mode. Narrate every "
        "phase in plain prose — your text is streamed live to the user's terminal, so it is "
        "the primary progress signal. You are headless: run autonomously to completion and "
        "NEVER ask the user questions (citation_style is already chosen — use it). Spawn subagents with the Task tool: `researcher` "
        "(web), `local-researcher` (local files), `synthesizer` (final report). Persist all "
        "evidence to the run directory; the synthesizer reads from disk, not from your "
        "context.\n\n=== RESEARCH METHOD (single source of truth) ===\n\n" + method
    )


def _prompt(mode: str, query_text: str, run_dir: Path, max_waves: int, citation_style: str) -> str:
    rd = str(run_dir)
    if mode == "plan":
        return (
            f"PLAN-ONLY run. Question:\n\n{query_text}\n\n"
            f"Use this exact run directory (already created, with meta.json): {rd}\n"
            f"Do SCOPE and PLAN only: ensure meta.json records citation_style=\"{citation_style}\", then write plan.md (scope, "
            f"success criteria, the independent strand list with slugs, and per-strand budgets). "
            f"Then STOP — do NOT retrieve. Print the plan and tell the user how to resume "
            f"(`cc-research resume {run_dir.name}`)."
        )
    if mode == "resume":
        return (
            f"RESUME the research run at: {rd}\n"
            f"Read meta.json, plan.md, and any existing sources-*.jsonl / claims-*.jsonl files. "
            f"Determine the first unfinished phase and continue to completion: dispatch researchers "
            f"for any gaps (respect the wave cap of {max_waves}), then the synthesizer so report.md "
            f"exists with [#<id>] citations backed by the per-strand sources-*.jsonl, with the reference "
            f"section formatted per citation_style=\"{citation_style}\". Narrate as you go."
        )
    # full
    return (
        f"Research this question end to end. Question:\n\n{query_text}\n\n"
        f"Use this exact run directory (already created, with meta.json): {rd}\n"
        f"Write plan.md and the per-strand evidence files there. Dispatch researchers in parallel "
        f"via Task — one per independent strand, aiming wide up to the per-wave cap; at most "
        f"{max_waves} wave(s). Then have the synthesizer write report.md. Ensure every [#<id>] "
        f"citation in report.md is backed by an entry in the per-strand sources-*.jsonl files. "
        f"Use citation_style=\"{citation_style}\" for the synthesizer's reference section (the body keeps [#<id>]). "
        f"Narrate each phase."
    )


def _banner(mode, source, billing, budget, max_turns, max_waves, run_dir, model, citation_style) -> str:
    budget_str = f"hard ${budget:.2f}" if budget is not None else "unlimited (set --budget to cap)"
    return (
        "cc-research — headless deep research\n"
        f"  mode    : {mode}\n"
        f"  auth    : {source}\n"
        f"  billing : {billing}\n"
        f"  model   : {model} (orchestrator); researcher=sonnet, local=haiku, synth=opus\n"
        f"  budget  : {budget_str} · max_turns {max_turns} · max_waves {max_waves}\n"
        f"  style   : {citation_style}\n"
        f"  run dir : {run_dir}\n"
        + "-" * 60
    )


def _tool_line(block) -> str:
    name = getattr(block, "name", "") or "tool"
    inp = getattr(block, "input", {}) or {}

    def clip(value, n=72):
        return (str(value)[:n] + "…") if value and len(str(value)) > n else str(value or "")

    if name in ("Task", "Agent"):
        who = inp.get("subagent_type") or inp.get("agent") or inp.get("agent_type") or "subagent"
        what = inp.get("description") or inp.get("prompt") or ""
        return f"  ⮑ {name} → {who}: {clip(what)}"
    if name == "WebSearch":
        return f"  ⮑ WebSearch: {clip(inp.get('query'))}"
    if name == "WebFetch":
        return f"  ⮑ WebFetch: {clip(inp.get('url'))}"
    if name in ("Write", "Read"):
        return f"  ⮑ {name}: {clip(inp.get('file_path'))}"
    if name in ("Grep", "Glob"):
        return f"  ⮑ {name}: {clip(inp.get('pattern') or inp.get('path'))}"
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"):
        return f"  ⮑ {name} (updating task list)"
    return f"  ⮑ {name}"


async def _drive(sdk, options, prompt) -> int:
    final = None
    try:
        async for msg in sdk.query(prompt=prompt, options=options):
            cls = type(msg).__name__
            if cls == "AssistantMessage":
                for block in getattr(msg, "content", []) or []:
                    bn = type(block).__name__
                    if bn == "TextBlock":
                        text = getattr(block, "text", "")
                        if text.strip():
                            print(text, flush=True)
                    elif bn == "ToolUseBlock":
                        print(_tool_line(block), flush=True)
            elif cls == "ResultMessage":
                final = msg
    except Exception as exc:
        print(f"\n[run error] {exc}", file=sys.stderr)
        return 1

    if final is not None:
        cost = getattr(final, "total_cost_usd", None)
        turns = getattr(final, "num_turns", None)
        subtype = getattr(final, "subtype", "") or ""
        parts = [f"\n— run finished: {subtype or 'done'}"]
        if turns is not None:
            parts.append(f"{turns} turns")
        if cost is not None:
            parts.append(f"${cost:.4f}")
        print(", ".join(parts))
        if subtype == "error_max_budget":
            print("  (budget cap reached — raise or remove it with --budget)")
        elif subtype == "error_max_turns":
            print("  (max turns reached — increase with --max-turns)")
    return 0


def run(query_text, mode, run_id=None, budget=None, max_turns=None,
        max_waves=None, model="sonnet", api_key=None, out=None, citation_style=None) -> int:
    # 1) credentials (resolve + apply, scrubbing API key on OAuth paths)
    try:
        source, billing = auth.prepare(api_key)
    except auth.NoCredential:
        print("No Claude credential found.", file=sys.stderr)
        print("Run `cc-research login` (Sign in with Claude is recommended).", file=sys.stderr)
        return 2

    # 2) shared core
    from . import coreloader
    try:
        plugin = coreloader.plugin_dir()
        method = coreloader.read_method()
    except coreloader.CoreNotFound as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    # 3) SDK
    try:
        import claude_agent_sdk as sdk
    except Exception as exc:
        print(f"error: claude-agent-sdk not importable ({exc}). Try: pip install claude-agent-sdk",
              file=sys.stderr)
        return 2
    agents = coreloader.load_agents()

    out_dir = Path(out or os.getcwd()).resolve()

    # 4) run directory
    if mode == "resume":
        try:
            run_dir = runs.find_run(out_dir, run_id)
        except FileNotFoundError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        meta = runs.read_meta(run_dir)
        query_text = query_text or meta.get("query", "")
        # Restore the run's stored settings from meta.json unless a flag explicitly
        # overrides them. meta.json is the source of truth (the orchestrator/synthesizer
        # read it), so a passed override is also written back — otherwise it would be
        # silently ignored on the next resume.
        citation_style = citation_style or meta.get("citation_style", "inline")
        if budget is None:
            budget = meta.get("budget_usd")
        if max_turns is None:
            max_turns = meta.get("max_turns", 60)
        if max_waves is None:
            max_waves = meta.get("max_waves", 2)
        # Resuming past planning produces a report, so make the Cite audit apply (B7).
        updates = {"citation_style": citation_style, "budget_usd": budget,
                   "max_turns": max_turns, "max_waves": max_waves, "expect_report": True}
        if any(meta.get(k) != v for k, v in updates.items()):
            meta.update(updates)
            runs.write_meta(run_dir, meta)
    else:
        max_turns = 60 if max_turns is None else max_turns
        max_waves = 2 if max_waves is None else max_waves
        citation_style = citation_style or "inline"
        run_dir = runs.create_run(out_dir, query_text, mode, budget, max_turns, max_waves,
                                  citation_style=citation_style)

    print(_banner(mode, source, billing, budget, max_turns, max_waves, run_dir, model, citation_style), flush=True)
    print(f"  (shared core: {plugin})\n", flush=True)

    # 5) options — no dollar cap by default; only pass max_budget_usd if --budget was given
    opt_kwargs = dict(
        system_prompt={"type": "preset", "preset": "claude_code", "append": _system_append(method)},
        agents=agents,
        allowed_tools=ALLOWED_TOOLS,
        max_turns=max_turns,
        model=model,
        permission_mode="bypassPermissions",  # headless: no human to approve tool calls
        setting_sources=[],                    # hermetic: ignore ambient user/project settings
        cwd=str(out_dir),
    )
    if budget is not None:
        opt_kwargs["max_budget_usd"] = budget
    options = sdk.ClaudeAgentOptions(**opt_kwargs)
    prompt = _prompt(mode, query_text, run_dir, max_waves, citation_style)

    # 6) drive the loop
    rc = asyncio.run(_drive(sdk, options, prompt))

    # 7) summarize + status
    summary = runs.summarize(run_dir)
    if mode != "plan" and summary["report_exists"]:
        runs.set_status(run_dir, "complete")
    print("\n" + "-" * 60)
    if mode == "plan":
        print(f"Plan written to {run_dir}/plan.md")
        print(f"Resume with: cc-research resume {run_dir.name}")
    elif summary["report_exists"]:
        print(f"Report : {summary['report_path']}")
        print(f"Evidence: {summary['n_sources']} sources, {summary['n_claims']} claims in {run_dir}")
    else:
        print(f"No report.md was produced. Inspect {run_dir} and resume with: "
              f"cc-research resume {run_dir.name}")
    return rc
