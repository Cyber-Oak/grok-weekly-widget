#!/usr/bin/env python3
"""Unit tests for neon-usage-widget (stdlib unittest only).

Run with:  python3 -m unittest -v test_neon_usage_widget
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent


def _load_widget():
    path = str(HERE / "neon-usage-widget")
    loader = importlib.machinery.SourceFileLoader("neon_usage_widget", path)
    spec = importlib.util.spec_from_loader("neon_usage_widget", loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["neon_usage_widget"] = module
    loader.exec_module(module)
    return module


nw = _load_widget()

FAR_RESET = "2030-01-07T10:00:00Z"
FAR_RESET_DT = datetime(2030, 1, 7, 10, 0, tzinfo=timezone.utc)
EPOCH = "1970-01-01T00:00:00Z"


def bucket(bucket_id: str, fraction: object = 0.5, reset: object = FAR_RESET, window: object = "missing", **extra) -> dict:
    data = {"id": bucket_id, "remaining_fraction": fraction, "reset_time": reset}
    if window != "missing":
        data["window"] = window
    data.update(extra)
    return data


def session_bucket(fraction: object = 0.888, reset: object = FAR_RESET) -> dict:
    return bucket("gemini-5h", fraction, reset, window="5h")


def weekly_bucket(fraction: object = 0.967, reset: object = FAR_RESET, **kw) -> dict:
    kw.setdefault("window", "weekly")
    return bucket("gemini-weekly", fraction, reset, **kw)


def payload(gemini: list | None = None, third_party: list | None = None) -> dict:
    groups = []
    if gemini is not None:
        groups.append({"name": "Gemini Models", "buckets": gemini})
    if third_party is not None:
        groups.append({"name": "Claude and GPT models", "buckets": third_party})
    return {"status": "SUCCESS", "command": {"data": {"groups": groups}}}


THIRD_PARTY = [
    bucket("3p-5h", 1.0, window="5h"),
    bucket("3p-weekly", 1.0, window="weekly"),
]


def read_with(data: dict) -> "nw.Result":
    with mock.patch.object(nw, "run_agy_usage", return_value=data):
        return nw.read_usage()


# --------------------------------------------------------------------------
# Existing logic
# --------------------------------------------------------------------------


class ParsePayloadTests(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(nw.parse_payload('{"status": "SUCCESS"}'), {"status": "SUCCESS"})

    def test_wrapped_in_text(self):
        text = 'Loading session...\n{"status": "SUCCESS", "command": {}}\ndone.\n'
        self.assertEqual(nw.parse_payload(text), {"status": "SUCCESS", "command": {}})

    def test_stray_brace_prefix(self):
        text = 'warn: {not json here\n{"status": "SUCCESS", "command": {"data": {}}}'
        self.assertEqual(nw.parse_payload(text)["status"], "SUCCESS")

    def test_prefers_status_object_over_earlier_object(self):
        text = '{"progress": 1}\n{"status": "SUCCESS"}'
        self.assertEqual(nw.parse_payload(text), {"status": "SUCCESS"})

    def test_falls_back_to_first_object(self):
        self.assertEqual(nw.parse_payload('x {"a": 1} y'), {"a": 1})

    def test_no_json(self):
        self.assertIsNone(nw.parse_payload("you are not logged in"))


class ClassifyFailureTests(unittest.TestCase):
    def check(self, text, message, rate_limited=False, retry_ms=None):
        err = nw.classify_failure(text)
        self.assertEqual(err.message, message)
        self.assertEqual(err.rate_limited, rate_limited)
        self.assertEqual(err.retry_ms, retry_ms)

    def test_signed_out(self):
        self.check("Error: not logged in. Run agy to sign in.", nw.NOT_SIGNED_IN_MSG, retry_ms=nw.SLOW_RETRY_MS)
        self.check("UNAUTHENTICATED", nw.NOT_SIGNED_IN_MSG, retry_ms=nw.SLOW_RETRY_MS)

    def test_login_url_is_transient(self):
        self.check("token refresh failed, see https://example.invalid/login?next=/sign in", nw.UNAVAILABLE_MSG)

    def test_http_429(self):
        self.check("HTTP 429 Too Many", nw.RATE_LIMITED_MSG, rate_limited=True)
        self.check('{"status_code": 429}', nw.RATE_LIMITED_MSG, rate_limited=True)
        self.check("error: 429", nw.RATE_LIMITED_MSG, rate_limited=True)
        self.check("RESOURCE_EXHAUSTED quota", nw.RATE_LIMITED_MSG, rate_limited=True)

    def test_bare_429_numbers_are_not_rate_limits(self):
        self.check("listening on 127.0.0.1:4290, pid 429", nw.UNAVAILABLE_MSG)
        self.check("connection reset at 12:04:29.429", nw.UNAVAILABLE_MSG)
        self.check("port 429 refused", nw.UNAVAILABLE_MSG)

    def test_no_quota_summary(self):
        self.check("No quota summary available", nw.NO_SESSION_MSG, retry_ms=nw.SLOW_RETRY_MS)


class FieldTests(unittest.TestCase):
    def test_as_fraction(self):
        self.assertEqual(nw.as_fraction(0), 0.0)
        self.assertEqual(nw.as_fraction(1), 1.0)
        self.assertEqual(nw.as_fraction(0.25), 0.25)
        for bad in (True, False, None, "0.5", float("nan"), -0.1, 1.1, [0.5]):
            self.assertIsNone(nw.as_fraction(bad), bad)

    def test_parse_time(self):
        self.assertEqual(nw.parse_time("2030-01-07T10:00:00.123456789Z").year, 2030)
        self.assertIsNone(nw.parse_time(EPOCH))
        for bad in (None, "", "soon", 12345):
            self.assertIsNone(nw.parse_time(bad))

    def test_first_present(self):
        self.assertEqual(nw.first_present({"a": None, "b": 0.0}, "a", "b"), 0.0)
        self.assertEqual(nw.first_present({"a": 0, "b": 1}, "a", "b"), 0)
        self.assertIsNone(nw.first_present({}, "a"))


class SessionExtractionTests(unittest.TestCase):
    def test_session(self):
        window = nw.extract_session(payload([session_bucket(0.888)]))
        self.assertAlmostEqual(window.percent, 11.2)
        self.assertEqual(window.resets_at, FAR_RESET_DT)

    def test_null_snake_case_falls_back_to_camel_case(self):
        b = {"id": "gemini-5h", "remaining_fraction": None, "remainingFraction": 0.0,
             "reset_time": None, "resetTime": FAR_RESET}
        window = nw.extract_session(payload([b]))
        self.assertEqual(window.percent, 100.0)
        self.assertEqual(window.resets_at, FAR_RESET_DT)

    def test_camel_case_ids(self):
        b = {"bucketId": "gemini-5h", "remainingFraction": 0.5}
        self.assertEqual(nw.extract_session(payload([b])).percent, 50.0)

    def test_epoch_reset_is_not_started(self):
        self.assertIsNone(nw.extract_session(payload([session_bucket(1.0, EPOCH)])).resets_at)

    def test_gemini_5h_with_non_5h_window_rejected(self):
        for window in ("weekly", "7d", 5, ""):
            with self.subTest(window=window):
                with self.assertRaises(nw.UsageError) as ctx:
                    nw.extract_session(payload([bucket("gemini-5h", 0.5, window=window)]))
                self.assertEqual(ctx.exception.message, nw.NO_SESSION_MSG)

    def test_bad_session_fraction_is_changed(self):
        for bad in (None, "0.5", True, 2, float("nan")):
            with self.subTest(bad=bad):
                with self.assertRaises(nw.UsageError) as ctx:
                    nw.extract_session(payload([session_bucket(bad)]))
                self.assertEqual(ctx.exception.message, nw.CHANGED_MSG)

    def test_missing_groups_is_changed(self):
        with self.assertRaises(nw.UsageError) as ctx:
            nw.extract_session({"status": "SUCCESS", "command": {"data": {}}})
        self.assertEqual(ctx.exception.message, nw.CHANGED_MSG)

    def test_3p_never_used(self):
        with self.assertRaises(nw.UsageError) as ctx:
            nw.extract_session(payload([], THIRD_PARTY))
        self.assertEqual(ctx.exception.message, nw.NO_SESSION_MSG)

    def test_3p_and_excluded_buckets_in_gemini_group_ignored(self):
        bad = [
            bucket("3p-5h", 0.1, window="5h"),
            bucket("gemini-5h-claude", 0.1, window="5h"),
            bucket("gemini-gpt", 0.1, window="5h"),
            bucket("gemini-x", 0.1, window="5h", name="Anthropic"),
        ]
        with self.assertRaises(nw.UsageError) as ctx:
            nw.extract_session(payload(bad))
        self.assertEqual(ctx.exception.message, nw.NO_SESSION_MSG)

    def test_mixed_name_group_excluded(self):
        data = {"status": "SUCCESS", "command": {"data": {"groups": [
            {"name": "Gemini and Claude", "buckets": [session_bucket()]},
        ]}}}
        with self.assertRaises(nw.UsageError):
            nw.extract_session(data)

    def test_gemini_weekly_never_used_as_session(self):
        for window in ("5h", None, "missing"):
            with self.subTest(window=window):
                with self.assertRaises(nw.UsageError) as ctx:
                    nw.extract_session(payload([bucket("gemini-weekly", 0.5, window=window)]))
                self.assertEqual(ctx.exception.message, nw.NO_SESSION_MSG)


class AgyPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_bad_override_no_fallback(self):
        missing = os.path.join(self.tmp.name, "nope")
        with mock.patch.dict(os.environ, {"NEON_AGY_BIN": missing}), \
                mock.patch.object(nw.shutil, "which", return_value="/bin/true"):
            with self.assertRaises(nw.UsageError) as ctx:
                nw.agy_path()
        self.assertEqual(ctx.exception.message, nw.BAD_OVERRIDE_MSG)
        self.assertEqual(ctx.exception.retry_ms, nw.SLOW_RETRY_MS)

    def test_non_executable_override(self):
        path = os.path.join(self.tmp.name, "agy")
        Path(path).write_text("#!/bin/sh\n")
        os.chmod(path, 0o600)
        with mock.patch.dict(os.environ, {"NEON_AGY_BIN": path}):
            with self.assertRaises(nw.UsageError) as ctx:
                nw.agy_path()
        self.assertEqual(ctx.exception.message, nw.BAD_OVERRIDE_MSG)

    def test_good_override_used_as_is(self):
        path = os.path.join(self.tmp.name, "agy")
        Path(path).write_text("#!/bin/sh\n")
        os.chmod(path, 0o700)
        with mock.patch.dict(os.environ, {"NEON_AGY_BIN": path}):
            self.assertEqual(nw.agy_path(), path)

    def test_not_installed(self):
        env = {k: v for k, v in os.environ.items() if k != "NEON_AGY_BIN"}
        env["HOME"] = self.tmp.name
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(nw.shutil, "which", return_value=None):
            with self.assertRaises(nw.UsageError) as ctx:
                nw.agy_path()
        self.assertEqual(ctx.exception.message, nw.NOT_INSTALLED_MSG)


class RunAgyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def fake_agy(self, body: str) -> str:
        path = os.path.join(self.tmp.name, "agy")
        Path(path).write_text("#!/bin/sh\n" + body)
        os.chmod(path, stat.S_IRWXU)
        return path

    def run_fake(self, body: str) -> dict:
        path = self.fake_agy(body)
        with mock.patch.dict(os.environ, {"NEON_AGY_BIN": path}):
            return nw.run_agy_usage()

    def test_wrapped_success(self):
        data = json.dumps(payload([session_bucket(), weekly_bucket()]))
        result = self.run_fake(f"echo 'Starting...'\ncat <<'EOF'\n{data}\nEOF\necho bye\n")
        self.assertEqual(result["status"], "SUCCESS")

    def test_non_success_status_classified(self):
        result_json = json.dumps({"status": "ERROR", "error": "not signed in"})
        with self.assertRaises(nw.UsageError) as ctx:
            self.run_fake(f"cat <<'EOF'\n{result_json}\nEOF\n")
        self.assertEqual(ctx.exception.message, nw.NOT_SIGNED_IN_MSG)

    def test_plain_text_failure_rate_limited(self):
        with self.assertRaises(nw.UsageError) as ctx:
            self.run_fake("echo 'HTTP 429' >&2\nexit 1\n")
        self.assertTrue(ctx.exception.rate_limited)

    def test_antigravity_env_stripped(self):
        out = os.path.join(self.tmp.name, "env.txt")
        data = json.dumps({"status": "SUCCESS"})
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_SESSION": "x"}):
            self.run_fake(f"env > '{out}'\necho '{data}'\n")
        self.assertNotIn("ANTIGRAVITY_SESSION", Path(out).read_text())

    def test_timeout_kills_process_group(self):
        pidfile = os.path.join(self.tmp.name, "child.pid")
        body = f"sleep 60 &\necho $! > '{pidfile}'\nwait\n"
        start = time.monotonic()
        with mock.patch.object(nw, "AGY_TIMEOUT_S", 1):
            with self.assertRaises(nw.UsageError) as ctx:
                self.run_fake(body)
        self.assertEqual(ctx.exception.message, "agy timed out")
        self.assertLess(time.monotonic() - start, 15)
        child = int(Path(pidfile).read_text().strip())
        # The orphaned grandchild must be gone too (allow a moment for reaping).
        for _ in range(50):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            if Path(f"/proc/{child}/stat").exists() and ") Z" in Path(f"/proc/{child}/stat").read_text():
                break
            time.sleep(0.1)
        else:
            self.fail("grandchild process survived the timeout")


# --------------------------------------------------------------------------
# Weekly bucket
# --------------------------------------------------------------------------


class WeeklyTests(unittest.TestCase):
    def test_weekly_present(self):
        session, weekly = nw.extract_usage(payload([session_bucket(0.888), weekly_bucket(0.967)], THIRD_PARTY))
        self.assertAlmostEqual(session.percent, 11.2)
        self.assertAlmostEqual(weekly.percent, 3.3)
        self.assertEqual(weekly.resets_at, FAR_RESET_DT)

    def test_weekly_present_once_format(self):
        result = read_with(payload([session_bucket(0.888), weekly_bucket(0.967)], THIRD_PARTY))
        self.assertTrue(result.ok)
        self.assertIsNotNone(result.weekly)
        reset = nw.format_reset(FAR_RESET_DT)
        self.assertEqual(result.text, f"Neon 11.2% — session {reset} | weekly 3.3% — {reset}")
        with mock.patch.object(nw, "read_usage", return_value=result), \
                mock.patch("sys.stdout") as out:
            self.assertEqual(nw.main(["--once"]), 0)
        printed = "".join(call.args[0] for call in out.write.call_args_list)
        self.assertIn("| weekly 3.3%", printed)

    def test_weekly_not_started(self):
        result = read_with(payload([session_bucket(1.0, EPOCH), weekly_bucket(1.0, EPOCH)]))
        self.assertEqual(result.text, "Neon 0% — session not started | weekly 0% — not started")

    def test_weekly_absent(self):
        data = payload([session_bucket(0.888)], THIRD_PARTY)
        session, weekly = nw.extract_usage(data)
        self.assertIsNone(weekly)
        result = read_with(data)
        self.assertTrue(result.ok)
        self.assertIsNone(result.weekly)
        self.assertEqual(result.text, nw.format_session(session))
        self.assertNotIn("weekly", result.text)
        self.assertTrue(result.text.startswith("Neon 11.2% — session "))

    def test_weekly_only_payload(self):
        data = payload([weekly_bucket(0.5)])
        with self.assertRaises(nw.UsageError) as ctx:
            nw.extract_usage(data)
        self.assertEqual(ctx.exception.message, nw.NO_SESSION_MSG)
        result = read_with(data)
        self.assertFalse(result.ok)
        self.assertEqual(result.text, nw.NO_SESSION_MSG)
        self.assertEqual(result.retry_ms, nw.SLOW_RETRY_MS)
        self.assertIsNone(result.session)
        self.assertIsNone(result.weekly)

    def test_3p_only_payload(self):
        result = read_with(payload(None, THIRD_PARTY))
        self.assertFalse(result.ok)
        self.assertEqual(result.text, nw.NO_SESSION_MSG)
        self.assertIsNone(result.session)
        self.assertIsNone(result.weekly)
        self.assertIsNone(nw.extract_weekly(payload(None, THIRD_PARTY)))

    def test_3p_weekly_with_gemini_session_not_shown(self):
        result = read_with(payload([session_bucket()], THIRD_PARTY))
        self.assertIsNone(result.weekly)

    def test_malformed_weekly_fraction_omits_weekly_only(self):
        for bad in (None, "0.5", True, False, -0.1, 1.5, float("nan"), [0.5], {}):
            with self.subTest(bad=bad):
                result = read_with(payload([session_bucket(0.888), weekly_bucket(bad)]))
                self.assertTrue(result.ok)
                self.assertAlmostEqual(result.session.percent, 11.2)
                self.assertIsNone(result.weekly)
                self.assertNotIn("weekly", result.text)

    def test_missing_weekly_fraction(self):
        b = weekly_bucket()
        del b["remaining_fraction"]
        result = read_with(payload([session_bucket(), b]))
        self.assertTrue(result.ok)
        self.assertIsNone(result.weekly)

    def test_non_weekly_window_rejected(self):
        for window in ("5h", "7d", "", 7, False):
            with self.subTest(window=window):
                b = bucket("gemini-weekly", 0.5, window=window)
                result = read_with(payload([session_bucket(), b]))
                self.assertTrue(result.ok)
                self.assertIsNone(result.weekly)

    def test_null_window_on_canonical_id_matches_session_semantics(self):
        # Like gemini-5h, a null/absent window on the exact id is accepted.
        weekly = nw.extract_weekly(payload([session_bucket(), bucket("gemini-weekly", 0.5, window=None)]))
        self.assertEqual(weekly.percent, 50.0)

    def test_gemini_5h_never_used_as_weekly(self):
        b = bucket("gemini-5h", 0.2, window="weekly")
        self.assertIsNone(nw.extract_weekly(payload([b])))
        # And a session-shaped gemini-5h is still not weekly.
        self.assertIsNone(nw.extract_weekly(payload([session_bucket()])))

    def test_non_dict_weekly_bucket(self):
        for junk in ("gemini-weekly", 3, None, ["gemini-weekly"]):
            with self.subTest(junk=junk):
                result = read_with(payload([session_bucket(), junk]))
                self.assertTrue(result.ok)
                self.assertIsNone(result.weekly)

    def test_bad_weekly_reset_time(self):
        for bad in (EPOCH, "not a date", 12345, None, ""):
            with self.subTest(bad=bad):
                result = read_with(payload([session_bucket(), weekly_bucket(0.75, bad)]))
                self.assertTrue(result.ok)
                self.assertIsNotNone(result.weekly)
                self.assertEqual(result.weekly.percent, 25.0)
                self.assertIsNone(result.weekly.resets_at)
                self.assertTrue(result.text.endswith("| weekly 25% — not started"))

    def test_weekly_null_snake_case_camel_case_fallback(self):
        b = {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": None,
             "remainingFraction": 0.0, "reset_time": None, "resetTime": FAR_RESET}
        weekly = nw.extract_weekly(payload([session_bucket(), b]))
        self.assertEqual(weekly.percent, 100.0)
        self.assertEqual(weekly.resets_at, FAR_RESET_DT)

    def test_excluded_weekly_in_gemini_group_ignored(self):
        bad = [
            bucket("3p-weekly", 0.1, window="weekly"),
            bucket("gemini-weekly-claude", 0.1, window="weekly"),
            bucket("gpt-weekly", 0.1, window="weekly"),
            bucket("gemini-weekly", 0.1, window="weekly", name="OpenAI weekly"),
        ]
        result = read_with(payload([session_bucket()] + bad))
        self.assertTrue(result.ok)
        self.assertIsNone(result.weekly)

    def test_renamed_weekly_needs_explicit_window(self):
        self.assertIsNone(nw.extract_weekly(payload([bucket("gemini-week", 0.5)])))
        weekly = nw.extract_weekly(payload([bucket("gemini-wk", 0.5, window="Weekly")]))
        self.assertEqual(weekly.percent, 50.0)

    def test_weekly_never_masks_session_failure(self):
        result = read_with(payload([session_bucket("bad"), weekly_bucket(0.5)]))
        self.assertFalse(result.ok)
        self.assertEqual(result.text, nw.CHANGED_MSG)
        self.assertIsNone(result.weekly)


# --------------------------------------------------------------------------
# Card state (rows shown) without a real display
# --------------------------------------------------------------------------


class FakeLabel:
    def __init__(self):
        self.text = ""

    def configure(self, text="", **_):
        self.text = text


class FakeRow:
    def __init__(self):
        self.window = None

    def set(self, window):
        self.window = window


class FakeCard:
    """Just the state UsageWidget.apply touches, with _show recording rows."""

    apply = nw.UsageWidget.apply

    def __init__(self):
        self._backoff_ms = 0
        self._has_data = False
        self._has_week = False
        self._updated_at = ""
        self.error = FakeLabel()
        self.updated = FakeLabel()
        self.session = FakeRow()
        self.week = FakeRow()
        self.shown = None

    def _show(self, session, week, error=False):
        self.shown = (session, week, error)

    def _sync_place(self):
        pass

    def _arm_timer(self, delay_ms=0):
        pass


class CardStateTests(unittest.TestCase):
    def test_both_rows(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket(), weekly_bucket()])))
        self.assertEqual(card.shown, (True, True, False))
        self.assertIsNotNone(card.week.window)

    def test_session_only_layout_unchanged(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket()])))
        self.assertEqual(card.shown, (True, False, False))
        self.assertIsNone(card.week.window)

    def test_weekly_only_shows_no_meter(self):
        card = FakeCard()
        card.apply(read_with(payload([weekly_bucket()])))
        self.assertEqual(card.shown, (False, False, True))
        self.assertEqual(card.error.text, nw.NO_SESSION_MSG)

    def test_rate_limit_keeps_both_rows(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket(), weekly_bucket()])))
        card.apply(nw.Result(False, nw.RATE_LIMITED_MSG, None, rate_limited=True))
        self.assertEqual(card.shown, (True, True, True))

    def test_rate_limit_keeps_session_only(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket(), weekly_bucket("bad")])))
        card.apply(nw.Result(False, nw.RATE_LIMITED_MSG, None, rate_limited=True))
        self.assertEqual(card.shown, (True, False, True))

    def test_weekly_dropped_after_it_disappears(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket(), weekly_bucket()])))
        card.apply(read_with(payload([session_bucket()])))
        self.assertEqual(card.shown, (True, False, False))
        card.apply(nw.Result(False, nw.RATE_LIMITED_MSG, None, rate_limited=True))
        self.assertEqual(card.shown, (True, False, True))

    def test_rate_limit_before_data_shows_nothing(self):
        card = FakeCard()
        card.apply(nw.Result(False, nw.RATE_LIMITED_MSG, None, rate_limited=True))
        self.assertEqual(card.shown, (False, False, True))

    def test_other_failure_hides_rows(self):
        card = FakeCard()
        card.apply(read_with(payload([session_bucket(), weekly_bucket()])))
        card.apply(nw.Result(False, nw.UNAVAILABLE_MSG, None))
        self.assertEqual(card.shown, (False, False, True))


class FormatTests(unittest.TestCase):
    def test_format_percent(self):
        self.assertEqual(nw.format_percent(11.2), "11.2")
        self.assertEqual(nw.format_percent(5.0), "5")
        self.assertEqual(nw.format_percent(3.30000001), "3.3")

    def test_format_reset_near_is_time(self):
        soon = datetime.now(timezone.utc) + timedelta(hours=2)
        self.assertRegex(nw.format_reset(soon), r"^\d{1,2}:\d{2}[ap]m$")

    def test_format_reset_far_is_date(self):
        self.assertRegex(nw.format_reset(FAR_RESET_DT), r"^[A-Z][a-z]{2} \d{1,2}$")


if __name__ == "__main__":
    unittest.main()
