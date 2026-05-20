"""Authentication for the cc-research SDK front-end.

Default path is **Sign in with Claude** (OAuth), which draws on the plan's
monthly Agent SDK credit — separate from interactive chat limits. An Anthropic
API key is the metered fallback (Console billing).

Credentials are stored in the OS keyring when available, else a 0600 file under
``$XDG_CONFIG_HOME/cc-research`` (default ``~/.config/cc-research``). Secrets are
never written to logs or the repo.

Runtime resolution order (highest first):
  1. explicit ``--api-key`` flag
  2. stored OAuth subscription token
  3. stored API key
  4. ``CLAUDE_CODE_OAUTH_TOKEN`` env var
  5. ``ANTHROPIC_API_KEY`` env var (Console billing)
  6. an existing Claude Code subscription login (keychain / ~/.claude/.credentials.json)
  7. otherwise: error, prompt to run ``cc-research login``

Gotcha handled here: in Claude Code's own precedence, ``ANTHROPIC_API_KEY``
outranks ``CLAUDE_CODE_OAUTH_TOKEN``. So whenever we select a subscription/OAuth
path we scrub ``ANTHROPIC_API_KEY``/``ANTHROPIC_AUTH_TOKEN`` from the subprocess
environment, otherwise the CLI would silently bill the API key.
"""

from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

SERVICE = "cc-research"
MODELS_URL = "https://api.anthropic.com/v1/models"

BILLING_SUB = "Agent SDK credit (subscription) — separate from interactive chat limits"
BILLING_API = "Console (per-token API billing)"


class NoCredential(RuntimeError):
    """No usable Claude credential could be found."""


# --------------------------------------------------------------------------- #
# Storage (keyring with 0600-file fallback)
# --------------------------------------------------------------------------- #
def _config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "cc-research"


def _cred_file() -> Path:
    return _config_dir() / "credentials.json"


def _read_file() -> dict:
    try:
        return json.loads(_cred_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_file(data: dict) -> None:
    cfg = _config_dir()
    cfg.mkdir(parents=True, exist_ok=True)
    path = _cred_file()
    path.write_text(json.dumps(data), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass


def _keyring():
    try:
        import keyring  # type: ignore
        return keyring
    except Exception:
        return None


def _store(kind: str, value: str) -> str:
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(SERVICE, kind, value)
            return "system keyring"
        except Exception:
            pass
    data = _read_file()
    data[kind] = value
    _write_file(data)
    return f"file {_cred_file()}"


def _get(kind: str):
    kr = _keyring()
    if kr is not None:
        try:
            val = kr.get_password(SERVICE, kind)
            if val:
                return val
        except Exception:
            pass
    return _read_file().get(kind)


def _delete(kind: str) -> list[str]:
    removed: list[str] = []
    kr = _keyring()
    if kr is not None:
        try:
            if kr.get_password(SERVICE, kind) is not None:
                kr.delete_password(SERVICE, kind)
                removed.append("keyring")
        except Exception:
            pass
    data = _read_file()
    if kind in data:
        del data[kind]
        _write_file(data)
        removed.append("file")
    return removed


def get_oauth():
    return _get("oauth_token")


def get_api_key():
    return _get("api_key")


def set_oauth(value: str) -> str:
    return _store("oauth_token", value)


def set_api_key(value: str) -> str:
    return _store("api_key", value)


# --------------------------------------------------------------------------- #
# Detection / validation
# --------------------------------------------------------------------------- #
def detect_claude_code_login() -> bool:
    """True if an interactive Claude Code login is present (keychain or file)."""
    try:
        cfg = os.environ.get("CLAUDE_CONFIG_DIR")
        bases = [Path(cfg)] if cfg else [Path.home() / ".claude"]
        for base in bases:
            if (base / ".credentials.json").is_file():
                return True
        if sys.platform == "darwin":
            result = subprocess.run(
                ["security", "find-generic-password", "-s", "Claude Code-credentials"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return True
    except Exception:
        pass
    return False


def validate_api_key(key: str) -> tuple[bool, str]:
    """Validate an API key with one cheap, zero-token call (GET /v1/models)."""
    try:
        import httpx
    except Exception as exc:  # pragma: no cover
        return False, f"httpx unavailable for validation: {exc}"
    try:
        resp = httpx.get(
            MODELS_URL,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            timeout=15.0,
        )
    except Exception as exc:
        return False, f"could not reach the Anthropic API: {exc}"
    if resp.status_code == 200:
        return True, "valid"
    if resp.status_code in (401, 403):
        return False, f"rejected (HTTP {resp.status_code}): invalid key or no access"
    return False, f"unexpected HTTP {resp.status_code}: {resp.text[:120]}"


# --------------------------------------------------------------------------- #
# Resolution + application
# --------------------------------------------------------------------------- #
def resolve(api_key_flag: str | None = None) -> tuple[str, str | None, str, str]:
    """Return (kind, value, source_label, billing_label). Read-only (no env mutation)."""
    if api_key_flag:
        return "flag_api_key", api_key_flag, "--api-key flag", BILLING_API
    token = get_oauth()
    if token:
        return "stored_oauth", token, "stored OAuth subscription token", BILLING_SUB
    key = get_api_key()
    if key:
        return "stored_api_key", key, "stored API key", BILLING_API
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return "env_oauth", os.environ["CLAUDE_CODE_OAUTH_TOKEN"], "CLAUDE_CODE_OAUTH_TOKEN env var", BILLING_SUB
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "env_api_key", os.environ["ANTHROPIC_API_KEY"], "ANTHROPIC_API_KEY env var", BILLING_API
    if detect_claude_code_login():
        return "cc_login", None, "existing Claude Code subscription login", BILLING_SUB
    raise NoCredential()


def _scrub_api_env() -> None:
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)


def apply(kind: str, value: str | None) -> None:
    """Mutate os.environ so the subprocess uses exactly the chosen credential."""
    if kind in ("flag_api_key", "stored_api_key"):
        os.environ["ANTHROPIC_API_KEY"] = value  # type: ignore[assignment]
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    elif kind == "stored_oauth":
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = value  # type: ignore[assignment]
        _scrub_api_env()
    elif kind in ("env_oauth", "cc_login"):
        _scrub_api_env()
    elif kind == "env_api_key":
        pass  # already in env; API key wins by precedence


def prepare(api_key_flag: str | None = None) -> tuple[str, str]:
    """Resolve + apply credentials for a run. Returns (source_label, billing_label)."""
    kind, value, source, billing = resolve(api_key_flag)
    apply(kind, value)
    return source, billing


# --------------------------------------------------------------------------- #
# Commands: login / whoami / logout
# --------------------------------------------------------------------------- #
def _existing_label() -> str | None:
    if get_oauth():
        return "stored OAuth subscription token"
    if get_api_key():
        return "stored API key"
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return "CLAUDE_CODE_OAUTH_TOKEN env var"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "ANTHROPIC_API_KEY env var"
    if detect_claude_code_login():
        return "existing Claude Code subscription login"
    return None


def _login_signin() -> int:
    print("\nSign in with Claude (OAuth) — recommended.")
    print("This runs `claude setup-token`: authorize in the browser, then copy the")
    print("token it prints. Usage draws on your plan's monthly Agent SDK credit.\n")
    try:
        subprocess.run(["claude", "setup-token"])
    except FileNotFoundError:
        print("`claude` CLI not found. Install Claude Code, or choose the API-key option.")
        return 1
    except Exception as exc:
        print(f"Could not run `claude setup-token`: {exc}")
        return 1
    try:
        token = getpass.getpass("Paste the token shown above (hidden input): ").strip()
    except Exception:
        token = ""
    if not token:
        token = input("Paste token (visible): ").strip()
    if not token:
        print("\nNo token provided; nothing stored.")
        print("If you already have an active Claude Code login, cc-research can use it directly "
              "(run `cc-research whoami`).")
        return 1
    where = set_oauth(token)
    print(f"\nStored subscription OAuth token in {where}.")
    print(f"Billing: {BILLING_SUB}.")
    return 0


def _login_apikey() -> int:
    try:
        key = getpass.getpass("Paste your Anthropic API key (hidden input): ").strip()
    except Exception:
        key = input("Paste your Anthropic API key: ").strip()
    if not key:
        print("No key entered; nothing stored.")
        return 1
    print("Validating key (one free GET /v1/models call)…")
    ok, msg = validate_api_key(key)
    if not ok:
        print(f"Validation failed: {msg}\nNothing stored.")
        return 1
    where = set_api_key(key)
    print(f"Validated and stored API key in {where}.")
    print(f"Billing: {BILLING_API}.")
    return 0


def login(api_key: str | None = None, force: bool = False) -> int:
    # Non-interactive path for scripting / CI.
    if api_key is not None:
        print("Validating key (one free GET /v1/models call)…")
        ok, msg = validate_api_key(api_key)
        if not ok:
            print(f"Validation failed: {msg}\nNothing stored.")
            return 1
        where = set_api_key(api_key)
        print(f"Validated and stored API key in {where}.")
        print(f"Billing: {BILLING_API}.")
        return 0

    if not force:
        label = _existing_label()
        if label:
            print(f"Detected existing authentication: {label}.")
            print("cc-research will use it — run `cc-research whoami` to confirm.")
            print("Re-run `cc-research login --force` to choose a different method.")
            return 0

    print("How would you like to authenticate cc-research?")
    print("  [1] Sign in with Claude (OAuth subscription) — recommended, uses Agent SDK credit")
    print("  [2] Paste an Anthropic API key — metered Console billing")
    try:
        choice = input("Choose [1/2] (default 1): ").strip().lower()
    except EOFError:
        choice = ""
    if choice in ("", "1", "claude", "signin", "s", "oauth"):
        return _login_signin()
    if choice in ("2", "api", "key", "k", "apikey"):
        return _login_apikey()
    print(f"Unrecognized choice: {choice!r}")
    return 2


def whoami() -> int:
    try:
        kind, value, source, billing = resolve(None)
    except NoCredential:
        print("No Claude credential configured.")
        print("Run `cc-research login` (Sign in with Claude is recommended).")
        return 1
    detail = ""
    if kind in ("flag_api_key", "stored_api_key", "env_api_key") and value:
        detail = f"  ({value[:7]}…{value[-4:]})" if len(value) > 14 else "  (set)"
    print(f"Active credential : {source}{detail}")
    print(f"Billing meter     : {billing}")
    print()
    print(f"Stored            : oauth={'yes' if get_oauth() else 'no'}, "
          f"api_key={'yes' if get_api_key() else 'no'}")
    print(f"Env               : CLAUDE_CODE_OAUTH_TOKEN={'set' if os.environ.get('CLAUDE_CODE_OAUTH_TOKEN') else 'unset'}, "
          f"ANTHROPIC_API_KEY={'set' if os.environ.get('ANTHROPIC_API_KEY') else 'unset'}")
    print(f"Claude Code login : {'detected' if detect_claude_code_login() else 'none'}")
    return 0


def logout() -> int:
    removed = _delete("oauth_token") + _delete("api_key")
    if removed:
        print(f"Cleared stored cc-research credentials ({', '.join(sorted(set(removed)))}).")
    else:
        print("No stored cc-research credentials to clear.")
    print("Note: this does not affect your Claude Code login (`claude` / `/logout`) "
          "or the ANTHROPIC_API_KEY / CLAUDE_CODE_OAUTH_TOKEN environment variables.")
    return 0
