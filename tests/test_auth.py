"""Credential resolution + application precedence (cc_research.auth).

A regression here silently bills the wrong meter (API key vs subscription), so
this is the highest-value test in the suite. We monkeypatch the storage getters
and os.environ to exercise resolve()'s 6-tier precedence and apply()'s env
mutation/scrubbing without touching the keyring or real credentials.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk"))
from cc_research import auth  # noqa: E402


def _resolve(api_key_flag=None, oauth=None, api_key=None, env=None, cc_login=False):
    with mock.patch.object(auth, "get_oauth", return_value=oauth), \
         mock.patch.object(auth, "get_api_key", return_value=api_key), \
         mock.patch.object(auth, "detect_claude_code_login", return_value=cc_login), \
         mock.patch.dict(os.environ, env or {}, clear=True):
        return auth.resolve(api_key_flag)


class ResolvePrecedence(unittest.TestCase):
    def test_flag_beats_everything(self):
        kind, value, _s, billing = _resolve(
            api_key_flag="K", oauth="TOK", api_key="AK",
            env={"CLAUDE_CODE_OAUTH_TOKEN": "E", "ANTHROPIC_API_KEY": "EA"}, cc_login=True)
        self.assertEqual((kind, value, billing), ("flag_api_key", "K", auth.BILLING_API))

    def test_stored_oauth_beats_stored_key_and_env(self):
        kind, value, _s, billing = _resolve(oauth="TOK", api_key="AK",
                                            env={"ANTHROPIC_API_KEY": "EA"})
        self.assertEqual((kind, value, billing), ("stored_oauth", "TOK", auth.BILLING_SUB))

    def test_stored_key_beats_env(self):
        kind, value, _s, _b = _resolve(api_key="AK", env={"CLAUDE_CODE_OAUTH_TOKEN": "E"})
        self.assertEqual((kind, value), ("stored_api_key", "AK"))

    def test_env_oauth_beats_env_api_key(self):
        kind, _v, _s, billing = _resolve(env={"CLAUDE_CODE_OAUTH_TOKEN": "E",
                                              "ANTHROPIC_API_KEY": "EA"})
        self.assertEqual((kind, billing), ("env_oauth", auth.BILLING_SUB))

    def test_env_api_key(self):
        kind, value, _s, billing = _resolve(env={"ANTHROPIC_API_KEY": "EA"})
        self.assertEqual((kind, value, billing), ("env_api_key", "EA", auth.BILLING_API))

    def test_cc_login_last(self):
        kind, value, _s, billing = _resolve(cc_login=True)
        self.assertEqual((kind, value, billing), ("cc_login", None, auth.BILLING_SUB))

    def test_no_credential_raises(self):
        with self.assertRaises(auth.NoCredential):
            _resolve()


class ApplyScrubbing(unittest.TestCase):
    def test_oauth_scrubs_api_env(self):
        with mock.patch.dict(os.environ,
                             {"ANTHROPIC_API_KEY": "EA", "ANTHROPIC_AUTH_TOKEN": "T"},
                             clear=True):
            auth.apply("stored_oauth", "TOK")
            self.assertEqual(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), "TOK")
            self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
            self.assertNotIn("ANTHROPIC_AUTH_TOKEN", os.environ)

    def test_api_key_sets_and_pops_oauth(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "E"}, clear=True):
            auth.apply("stored_api_key", "AK")
            self.assertEqual(os.environ.get("ANTHROPIC_API_KEY"), "AK")
            self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", os.environ)

    def test_env_oauth_scrubs_api_key(self):
        with mock.patch.dict(os.environ,
                             {"CLAUDE_CODE_OAUTH_TOKEN": "E", "ANTHROPIC_API_KEY": "EA"},
                             clear=True):
            auth.apply("env_oauth", None)
            self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
            self.assertEqual(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), "E")

    def test_cc_login_scrubs_api_key(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "EA"}, clear=True):
            auth.apply("cc_login", None)
            self.assertNotIn("ANTHROPIC_API_KEY", os.environ)

    def test_env_api_key_is_noop(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "EA"}, clear=True):
            auth.apply("env_api_key", None)
            self.assertEqual(os.environ.get("ANTHROPIC_API_KEY"), "EA")


if __name__ == "__main__":
    unittest.main()
