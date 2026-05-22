"""Hatchling build hook: bundle the shared cc-research core into the wheel.

The agent definitions and the ``research-method`` skill are the single source of
truth and live in ``<repo>/plugin`` — OUTSIDE this package's project root
(``sdk/``). A plain ``pip``/``pipx`` install copies only the ``cc_research``
package, so without this hook the installed CLI cannot find the core and exits
``CoreNotFound`` from any directory that is not a repo clone.

This hook copies the whole ``../plugin`` tree into the wheel under
``cc_research/_core/plugin/`` via ``force_include`` so the installed CLI is
self-contained. ``coreloader.plugin_dir()`` prefers that packaged copy.

Notes:
- Scoped to the **wheel** target only (see pyproject ``[tool.hatch.build.targets.wheel.hooks.custom]``).
- Editable installs (``pip install -e``) do not materialize ``_core`` — the
  source stays in place and ``coreloader`` falls back to the repo-relative path.
- Fail-soft: if ``../plugin`` is missing or anything goes wrong, the hook does
  nothing and the build still succeeds (``coreloader`` has fallbacks).
"""

from __future__ import annotations

import os

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version, build_data):
        try:
            plugin_dir = os.path.normpath(os.path.join(self.root, "..", "plugin"))
            manifest = os.path.join(plugin_dir, ".claude-plugin", "plugin.json")
            if not os.path.isfile(manifest):
                return  # core not reachable (e.g. building a wheel from a bare sdist)
            force_include = build_data.setdefault("force_include", {})
            for root, _dirs, files in os.walk(plugin_dir):
                # skip caches/compiled artifacts; the core is plain text + small scripts
                if "__pycache__" in root.split(os.sep):
                    continue
                for fn in files:
                    if fn.endswith((".pyc", ".pyo")):
                        continue
                    src = os.path.join(root, fn)
                    rel = os.path.relpath(src, plugin_dir)
                    force_include[src] = os.path.join("cc_research", "_core", "plugin", rel)
        except Exception:
            # Never fail the build over bundling; coreloader resolves the core another way.
            return
