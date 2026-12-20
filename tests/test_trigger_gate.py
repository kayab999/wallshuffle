"""Tests for trigger cooldown, single-flight lock, timer unit and wrapper debounce."""

import fcntl
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from wallshuffle import trigger_gate
from wallshuffle.constants import MIN_CHANGE_SPACING_SEC
from wallshuffle.core import WallpaperUpdateResult, change_wallpaper
from wallshuffle.system_integration import setup_systemd_timer


class TestTriggerGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.state = os.path.join(self.tmp, "last_trigger.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_state_allows_and_records(self):
        allowed, remaining = trigger_gate.evaluate_and_record(self.state, 1000.0, MIN_CHANGE_SPACING_SEC)
        self.assertTrue(allowed)
        self.assertEqual(remaining, 0.0)
        self.assertEqual(trigger_gate.load_last_attempt(self.state), 1000.0)

    def test_repeat_within_cooldown_skipped_with_remaining(self):
        trigger_gate.evaluate_and_record(self.state, 1000.0, MIN_CHANGE_SPACING_SEC)
        allowed, remaining = trigger_gate.evaluate_and_record(self.state, 1001.0, MIN_CHANGE_SPACING_SEC)
        self.assertFalse(allowed)
        self.assertAlmostEqual(remaining, MIN_CHANGE_SPACING_SEC - 1.0)
        self.assertEqual(trigger_gate.load_last_attempt(self.state), 1000.0)

    def test_allowed_after_cooldown(self):
        trigger_gate.evaluate_and_record(self.state, 1000.0, MIN_CHANGE_SPACING_SEC)
        allowed, remaining = trigger_gate.evaluate_and_record(self.state, 1000.0 + MIN_CHANGE_SPACING_SEC, MIN_CHANGE_SPACING_SEC)
        self.assertTrue(allowed)
        self.assertEqual(remaining, 0.0)
        self.assertEqual(trigger_gate.load_last_attempt(self.state), 1000.0 + MIN_CHANGE_SPACING_SEC)

    def test_clock_moved_backwards_allows(self):
        trigger_gate.evaluate_and_record(self.state, 1000.0, MIN_CHANGE_SPACING_SEC)
        allowed, _ = trigger_gate.evaluate_and_record(self.state, 900.0, MIN_CHANGE_SPACING_SEC)
        self.assertTrue(allowed)
        self.assertEqual(trigger_gate.load_last_attempt(self.state), 900.0)

    def test_corrupt_state_treated_as_missing(self):
        with open(self.state, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        self.assertIsNone(trigger_gate.load_last_attempt(self.state))
        allowed, _ = trigger_gate.evaluate_and_record(self.state, 500.0, MIN_CHANGE_SPACING_SEC)
        self.assertTrue(allowed)

    def test_invalid_payloads_rejected(self):
        for payload in ('{"last_attempt_epoch": true}', '{"last_attempt_epoch": "5"}', "[1]"):
            with open(self.state, "w", encoding="utf-8") as handle:
                handle.write(payload)
            self.assertIsNone(trigger_gate.load_last_attempt(self.state))

    def test_zero_cooldown_always_allows(self):
        trigger_gate.evaluate_and_record(self.state, 1000.0, 0)
        allowed, _ = trigger_gate.evaluate_and_record(self.state, 1000.0, 0)
        self.assertTrue(allowed)


class TestCoreCooldownAndLock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.config_dir = os.path.join(self.tmp, "config")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_external_trigger_cooldown_records_failures(self):
        failure = (WallpaperUpdateResult.FILE_SYSTEM_ERROR, "boom")
        with patch("wallshuffle.core.CONFIG_DIR", self.config_dir), \
                patch("wallshuffle.core.time.time", side_effect=[1000.0, 1000.5, 1004.0]), \
                patch("wallshuffle.core._change_wallpaper_impl", return_value=failure) as mock_impl:
            first = change_wallpaper(enforce_cooldown=True)
            second = change_wallpaper(enforce_cooldown=True)
            third = change_wallpaper(enforce_cooldown=True)

        self.assertEqual(first[0], WallpaperUpdateResult.FILE_SYSTEM_ERROR)
        self.assertEqual(second[0], WallpaperUpdateResult.SKIPPED)
        self.assertIn("Cooldown active", second[1])
        self.assertEqual(third[0], WallpaperUpdateResult.FILE_SYSTEM_ERROR)
        self.assertEqual(mock_impl.call_count, 2)

    def test_gui_default_is_not_throttled(self):
        ok = (WallpaperUpdateResult.SUCCESS, "")
        with patch("wallshuffle.core.CONFIG_DIR", self.config_dir), \
                patch("wallshuffle.core._change_wallpaper_impl", return_value=ok) as mock_impl:
            self.assertEqual(change_wallpaper()[0], WallpaperUpdateResult.SUCCESS)
            self.assertEqual(change_wallpaper()[0], WallpaperUpdateResult.SUCCESS)
        self.assertEqual(mock_impl.call_count, 2)
        self.assertFalse(os.path.exists(os.path.join(self.config_dir, trigger_gate.STATE_FILENAME)))

    def test_lock_busy_skips_immediately(self):
        os.makedirs(self.config_dir, exist_ok=True)
        lock_path = os.path.join(self.config_dir, "change_wallpaper.lock")
        holder = open(lock_path, "w")
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with patch("wallshuffle.core.CONFIG_DIR", self.config_dir), \
                    patch("wallshuffle.core._change_wallpaper_impl") as mock_impl:
                started = time.monotonic()
                result, message = change_wallpaper(enforce_cooldown=True)
                elapsed = time.monotonic() - started
        finally:
            fcntl.flock(holder, fcntl.LOCK_UN)
            holder.close()

        self.assertEqual(result, WallpaperUpdateResult.SKIPPED)
        self.assertIn("in progress", message)
        self.assertLess(elapsed, 0.2)
        mock_impl.assert_not_called()


class TestSystemdTimerUnit(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def _write_units(self, interval, startup):
        calls = []

        def fake_run(cmd, label, timeout=5):
            calls.append(label)
            return True

        with patch("wallshuffle.system_integration.os.path.expanduser", return_value=self.home), \
                patch("wallshuffle.system_integration.shutil.which", return_value="/usr/bin/wallshuffle"), \
                patch.dict(os.environ, {"APPIMAGE": ""}):
            setup_systemd_timer(interval, startup, True, fake_run)
        unit_dir = os.path.join(self.home, ".config", "systemd", "user")
        with open(os.path.join(unit_dir, "wallpaper-changer.timer"), encoding="utf-8") as handle:
            timer = handle.read()
        with open(os.path.join(unit_dir, "wallpaper-changer.service"), encoding="utf-8") as handle:
            service = handle.read()
        return timer, service, calls

    def test_timer_uses_on_unit_inactive_sec(self):
        timer, service, calls = self._write_units(5, False)
        self.assertIn("Type=oneshot", service)
        self.assertIn("Unit=wallpaper-changer.service", timer)
        self.assertIn("OnUnitInactiveSec=5min", timer)
        self.assertIn("OnActiveSec=1s", timer)
        self.assertIn("AccuracySec=5s", timer)
        self.assertNotIn("OnUnitActiveSec", timer)
        self.assertNotIn("Persistent=", timer)
        self.assertNotIn("OnBootSec", timer)
        self.assertIn("enable timer", calls)
        self.assertIn("start timer", calls)

    def test_startup_adds_on_boot_and_interval_zero_disables(self):
        timer, _, calls = self._write_units(0, True)
        self.assertIn("OnUnitInactiveSec=1min", timer)
        self.assertIn("OnBootSec=2min", timer)
        self.assertIn("disable timer", calls)
        self.assertIn("stop timer", calls)


class TestWrapperDebounce(unittest.TestCase):
    def test_wrapper_debounces_change_only(self):
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(repo_root, "scripts", "install.sh"), encoding="utf-8") as handle:
            install_text = handle.read()
        match = re.search(r"cat > \"\$INSTALL_DIR/\$APP_NAME\" <<'EOF'\n(.*?)\nEOF\n", install_text, re.S)
        self.assertIsNotNone(match, "wrapper heredoc not found in install.sh")
        wrapper_text = match.group(1)

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home = os.path.join(tmp, "home")
        wrapper_dir = os.path.join(home, ".local", "bin")
        fake_bin = os.path.join(tmp, "fakebin")
        os.makedirs(wrapper_dir)
        os.makedirs(fake_bin)

        wrapper_path = os.path.join(wrapper_dir, "wallshuffle")
        with open(wrapper_path, "w", encoding="utf-8") as handle:
            handle.write(wrapper_text)
        os.chmod(wrapper_path, 0o755)

        log_path = os.path.join(tmp, "calls.log")
        fake_target = os.path.join(fake_bin, "wallshuffle")
        with open(fake_target, "w", encoding="utf-8") as handle:
            handle.write("#!/usr/bin/env bash\n")
            handle.write(f"echo \"$@\" >> {shlex.quote(log_path)}\n")
        os.chmod(fake_target, 0o755)

        env = dict(os.environ)
        env["HOME"] = home
        env["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
        env["PATH"] = fake_bin + os.pathsep + env.get("PATH", "")

        for _ in range(3):
            result = subprocess.run([wrapper_path, "--change"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
        with open(log_path, encoding="utf-8") as handle:
            self.assertEqual(handle.read().splitlines(), ["--change"])

        stamp = os.path.join(home, ".config", "wallshuffle", ".cli_trigger_stamp")
        with open(stamp, "w", encoding="utf-8") as handle:
            handle.write(str(int(time.time()) - 10))
        result = subprocess.run([wrapper_path, "--change"], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)

        # Non --change invocations are never debounced.
        subprocess.run([wrapper_path, "--version"], env=env, capture_output=True, text=True)
        subprocess.run([wrapper_path, "--version"], env=env, capture_output=True, text=True)
        with open(log_path, encoding="utf-8") as handle:
            self.assertEqual(handle.read().splitlines(), ["--change", "--change", "--version", "--version"])


if __name__ == "__main__":
    unittest.main()
