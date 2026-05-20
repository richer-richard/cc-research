# cc-research (SDK front-end)

Headless multi-agent deep research on Claude models, built on the
[`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/). It runs the
**same loop** as the cc-research Claude Code plugin by loading the **same**
agent definitions and `research-method` skill from the `plugin/` directory — no
logic is duplicated.

## Install

```bash
pip install -e sdk        # from the repo root (editable)
# or, once published:  pip install cc-research
```

Requires Python ≥ 3.10. The `claude` CLI (Claude Code) must be installed for the
OAuth login flow and is what the SDK wraps.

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
```

Flags: `--budget` (default 5.0), `--warn` (3.0), `--max-turns` (60),
`--max-waves` (2), `--model` (orchestrator, default `sonnet`), `--api-key`,
`--out` (where `runs/` is created). The `--budget`/`--max-turns` caps are
enforced natively by the SDK (`max_budget_usd` / `max_turns`).

Dispatch mirrors the `/research` slash command: the first token selects the
mode; `plan` and `resume` are reserved only as the exact first token, so
`cc-research "how teams plan sprints"` is a normal query.

## Output

Each run writes to `runs/<timestamp>/`:

| file | written by | contents |
|------|-----------|----------|
| `meta.json` | runner | run metadata (mode, budget, status) |
| `plan.md` | orchestrator | scope, strands, per-strand budgets |
| `strands/<s>.{sources,claims}.jsonl` | researchers | per-strand evidence shards |
| `sources.jsonl` | synthesizer | canonical numbered sources (`S1…`) |
| `claims.jsonl` | synthesizer | canonical merged claims (`C1…`) |
| `report.md` | synthesizer | final report with `[S<n>]` citations |

## Three billing meters
- **Interactive plugin** → your Claude **chat subscription**.
- **SDK via OAuth** → the monthly **Agent SDK credit** (this tool's default).
- **SDK via API key** → **Console** per-token billing.

See the repo root `README.md` and `CLAUDE.md` for the full architecture.
