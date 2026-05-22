"""Load the shared core (single source of truth) for the SDK front-end.

The agent definitions (``plugin/agents/*.md``) and the research method
(``plugin/skills/research-method/SKILL.md``) live in the plugin directory and
are used natively by the Claude Code plugin. This module re-reads those exact
files so the SDK runs the identical agents and method — no logic is duplicated,
only re-delivered through the SDK's native ``agents`` option and system prompt.
"""

from __future__ import annotations

import os
from pathlib import Path


class CoreNotFound(RuntimeError):
    """Raised when the shared plugin directory cannot be located."""


def plugin_dir() -> Path:
    """Locate the cc-research plugin directory (contains .claude-plugin/plugin.json)."""
    candidates = []
    env = os.environ.get("CC_RESEARCH_PLUGIN_DIR")
    if env:
        candidates.append(Path(env).expanduser())
    here = Path(__file__).resolve()
    # Self-contained install: the wheel bundles the shared core at
    # cc_research/_core/plugin (see sdk/hatch_build.py). Prefer it so a pip/pipx
    # install resolves the core from any directory.
    candidates.append(here.parent / "_core" / "plugin")
    # Dev / editable layout: .../<repo>/sdk/cc_research/coreloader.py -> parents[2] == <repo>
    candidates.append(here.parents[2] / "plugin")
    candidates.append(Path.cwd() / "plugin")
    # If installed elsewhere, also try a sibling "plugin" of the cwd's parents.
    for c in candidates:
        if (c / ".claude-plugin" / "plugin.json").is_file():
            return c
    raise CoreNotFound(
        "Could not locate the cc-research plugin directory. Set the "
        "CC_RESEARCH_PLUGIN_DIR environment variable to <repo>/plugin."
    )


def _split_frontmatter(text: str) -> tuple[dict, str]:
    """Parse simple ``key: value`` YAML-style frontmatter. Returns (meta, body)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text.strip()
    meta: dict[str, str] = {}
    i = 1
    while i < len(lines) and lines[i].strip() != "---":
        line = lines[i]
        i += 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip()] = val.strip().strip('"').strip("'")
    body = "\n".join(lines[i + 1:]) if i < len(lines) else ""
    return meta, body.strip()


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def load_agents() -> dict:
    """Parse ``plugin/agents/*.md`` into a dict of {name: AgentDefinition}.

    AgentDefinition fields are camelCase (maxTurns, disallowedTools); the agent
    markdown frontmatter uses the same names, so mapping is direct.
    """
    from claude_agent_sdk import AgentDefinition  # lazy: only needed for a run

    agents: dict[str, AgentDefinition] = {}
    agents_dir = plugin_dir() / "agents"
    for path in sorted(agents_dir.glob("*.md")):
        meta, body = _split_frontmatter(path.read_text(encoding="utf-8"))
        name = meta.get("name", path.stem)
        kwargs = {"description": meta.get("description", name), "prompt": body}
        if meta.get("model"):
            kwargs["model"] = meta["model"]
        if meta.get("tools"):
            kwargs["tools"] = _csv(meta["tools"])
        if meta.get("disallowedTools"):
            kwargs["disallowedTools"] = _csv(meta["disallowedTools"])
        if meta.get("maxTurns"):
            try:
                kwargs["maxTurns"] = int(meta["maxTurns"])
            except ValueError:
                pass
        agents[name] = AgentDefinition(**kwargs)
    if not agents:
        raise CoreNotFound(f"No agent definitions found in {agents_dir}")
    return agents


def read_method() -> str:
    """Return the research-method skill body (frontmatter stripped)."""
    skill = plugin_dir() / "skills" / "research-method" / "SKILL.md"
    _meta, body = _split_frontmatter(skill.read_text(encoding="utf-8"))
    return body
