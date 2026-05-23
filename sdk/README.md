# cc-research (SDK front-end)

Headless multi-agent deep research on Claude models, built on the
[`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/). It runs the
**same loop** as the cc-research Claude Code plugin by loading the **same**
agent definitions and `research-method` skill from the `plugin/` directory — no
logic is duplicated.

## Install

This puts the `cc-research` command on your PATH (Python ≥ 3.10):

```bash
pipx install ./sdk        # recommended: isolated install, `cc-research` on your PATH
# or  pipx install "git+https://github.com/richer-richard/cc-research.git#subdirectory=sdk"   # straight from GitHub
# or  pip install ./sdk   # into the active environment
# or  pip install -e sdk  # editable, for development
# or  pip install <wheel-url-from-the-GitHub-release>
```

`pipx` is the cleanest way to get a global `cc-research` command without polluting a
project's environment. The wheel bundles the shared `plugin/` core (agents + the
`research-method` skill) at `cc_research/_core/plugin/`, so an installed `cc-research`
is self-contained and resolves its core from any directory; an editable install
(`pip install -e`) instead reads those files in place from the repo. The `claude` CLI
(Claude Code) must also be installed — it is what the SDK wraps and what powers the
OAuth login flow.

## Authenticate

```bash
cc-research login         # default: Sign in with Claude (OAuth subscription)
cc-research whoami        # show the active credential + billing meter
cc-research logout        # clear stored cc-research credentials
```

`login` offers two methods:

1. **Sign in with Claude (recommended).** Runs `claude setup-token` (browser
   OAuth) and stores the resulting subscription token. Usage draws on your
   plan's **monthly Agent SDK credit**, which is separate from interactive chat
   limits. If you already have a Claude Code login, `cc-research login` detects
   and reuses it — no re-auth needed.
2. **Paste an Anthropic API key (fallback).** Validated with one free
   `GET /v1/models` call before saving. Billed per token via the **Console**.

Credentials are stored in the OS keyring when available, else a `0600` file at
`~/.config/cc-research/credentials.json`. Secrets are never logged.

### Credential resolution order
`--api-key` flag → stored OAuth token → stored API key → `CLAUDE_CODE_OAUTH_TOKEN`
env → `ANTHROPIC_API_KEY` env → an existing Claude Code login → else: run
`cc-research login`. On any OAuth/subscription path, `ANTHROPIC_API_KEY` is
scrubbed from the subprocess environment (otherwise the CLI would silently bill
the API key, since it outranks the OAuth token in Claude Code's own precedence).

## Use

```bash
cc-research "What are the tradeoffs of RAG vs long-context for enterprise search?"
cc-research plan "Compare vector databases for on-prem deployments"
cc-research resume 2026-05-20T14-03-10Z
cc-research --citation-style apa "Survey of agentic eval benchmarks"   # APA reference section
```

Flags: `--budget` (optional hard cost cap in USD; **default: none — runs are
uncapped**), `--max-turns` (60), `--max-waves` (2), `--citation-style`
(`inline`|`mla`|`apa`|`chicago`, default `inline`), `--model` (orchestrator,
default `sonnet`), `--api-key`, `--out` (where `runs/` is created). When set,
`--budget`/`--max-turns` are enforced natively by the SDK (`max_budget_usd` /
`max_turns`).

Dispatch mirrors the `/research` slash command: the first token selects the
mode; `plan` and `resume` are reserved only as the exact first token, so
`cc-research "how teams plan sprints"` is a normal query.

## Output

Each run writes to `runs/<timestamp>/`:

| file | written by | contents |
|------|-----------|----------|
| `meta.json` | runner | run metadata (mode, budget, status, citation_style) |
| `plan.md` | orchestrator | scope, independent strands, per-strand budgets |
| `sources-<strand>.jsonl` | researcher (one per strand) | that strand's scored sources (`id`: `<strand>-s1`…); a row may carry an optional `verified` value — the exact live-fetched figure (version / download count) plus its date |
| `claims-<strand>.jsonl` | researcher (one per strand) | that strand's atomic claims |
| `report.md` | synthesizer | final report with `[#<id>]` citations + a reference section (heading per `citation_style`) |

There are no canonical merged files — per-strand files are the evidence (one pair per researcher, never shared → no write races), and the synthesizer reads all of them.

## Three billing meters
- **Interactive plugin** → your Claude **chat subscription**.
- **SDK via OAuth** → the monthly **Agent SDK credit** (this tool's default).
- **SDK via API key** → **Console** per-token billing.

See the repo root `README.md` for the full architecture and the marketplace publish/install flow. An independent Codex CLI edition of cc-research lives in `plugin-codex/` (see the root README and `AGENTS.md`); it is a separate port and does not use this SDK.
