"""cc-research — headless Agent SDK front-end.

Runs the same multi-agent deep-research loop as the cc-research Claude Code
plugin, sharing one source of truth: the agent definitions and the
``research-method`` skill that live in the plugin directory. This package only
adds headless plumbing (CLI, auth, run-dir bookkeeping, phase narration).
"""

__version__ = "1.1.0"
