"""
Unit tests for PowerMaster ASUS v0.2.64-beta Early Boot Battery Limit and Cold Boot Protection.
Covers:
- Fast-path read-only resolver under NT AUTHORITY\\SYSTEM
- Bounded retry for PnP ATKACPI driver load race
- Task Scheduler dual XML manifests (BootTrigger & LogonTrigger PT0S)
- Sync registry dual-view with ASUS_BATTERY_CHARGING_LIMIT
- Safe persist_config=False in set_charge_limit_direct
- CLI arguments --apply-boot-limit, --limit, --install-tasks
- Auto-heal routine for both tasks
"""

import ctypes
from ctypes import wintypes
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch, mock_open

from asus_battery import AsusBatteryController
from autostart import AutostartManager
from config import APP_VERSION
import main


class TestEarlyBootResolver(unittest.TestCase):
    """Tests read-only resolution of battery limit for early boot runner."""

    def test_cli_limit_takes_highest_precedence(self):
        self.assertEqual(main._read_boot_limit_readonly(cli_limit=80), 80)
        self.assertEqual(main._read_boot_limit_readonly(cli_limit=60), 60)
        self.assertEqual(main._read_boot_limit_readonly(cli_limit=100), 100)
        # Invalid CLI limit falls through
        with patch.object(main, "_read_boot_limit_readonly", wraps=main._read_boot_limit_readonly):
            val = main._read_boot_limit_readonly(cli_limit=75)
            self.assertIn(val, (60, 80, 100))

    @patch("winreg.OpenKey")
    @patch("winreg.QueryValueEx")
    def test_hklm_registry_resolution(self, mock_query, mock_open_key):
        mock_open_key.return_value.__enter__.return_value = MagicMock()
        mock_query.return_value = (80, 4)

        limit = main._read_boot_limit_readonly(cli_limit=None)
        self.assertEqual(limit, 80)

    @patch("winreg.OpenKey", side_effect=OSError("Not found"))
    def test_config_json_fallback(self, _):
        mock_cfg = json.dumps({"battery_charge_limit": 80})
        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=mock_cfg)):
                limit = main._read_boot_limit_readonly(cli_limit=None)
                self.assertEqual(limit, 80)

    @patch("winreg.OpenKey", side_effect=OSError("Not found"))
    @patch("pathlib.Path.exists", return_value=False)
    def test_default_fallback_is_60(self, mock_exists, mock_open_key):
        limit = main._read_boot_limit_readonly(cli_limit=None)
        self.assertEqual(limit, 60)


class TestEarlyBootFastPathRunner(unittest.TestCase):
    """Tests the ultra-fast headless fast path executor."""

    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_fast_path_success_on_first_attempt(self, mock_close, mock_ioctl, mock_create):
        mock_create.return_value = 12345
        def _ok_ioctl(h, code, in_b, in_l, out_b, out_l, ret, ov):
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 1))
            ctypes.cast(ret, ctypes.POINTER(wintypes.DWORD))[0] = 4
            return True
        mock_ioctl.side_effect = _ok_ioctl

        res = main.run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])
        self.assertEqual(res, 0)
        self.assertEqual(mock_create.call_count, 1)
        self.assertEqual(mock_ioctl.call_count, 1)
        self.assertEqual(mock_close.call_count, 1)

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_fast_path_retry_then_success(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        invalid_h = wintypes.HANDLE(-1).value
        # Fail twice with invalid handle, succeed on 3rd attempt
        mock_create.side_effect = [invalid_h, invalid_h, 12345]
        def _ok_ioctl(h, code, in_b, in_l, out_b, out_l, ret, ov):
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 1))
            ctypes.cast(ret, ctypes.POINTER(wintypes.DWORD))[0] = 4
            return True
        mock_ioctl.side_effect = _ok_ioctl

        res = main.run_early_boot_limit_fast_path(["--apply-boot-limit"])
        self.assertEqual(res, 0)
        self.assertEqual(mock_create.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        mock_sleep.assert_called_with(0.2)

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_fast_path_fails_when_devs_returns_non_one(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        mock_create.return_value = 12345
        mock_ioctl.side_effect = lambda h, code, in_b, in_l, out_b, out_l, ret, ov: (
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 0)) or True
        )

        res = main.run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "60"])
        self.assertNotEqual(res, 0)
        self.assertEqual(mock_create.call_count, 15)


class TestTaskSchedulerDualManifests(unittest.TestCase):
    """Tests Task Scheduler XML manifests for BootTrigger and zero-delay LogonTrigger."""

    def test_boot_limit_task_xml_structure(self):
        xml = AutostartManager.generate_boot_limit_task_xml()
        self.assertIn("<BootTrigger>", xml)
        self.assertIn("<UserId>S-1-5-18</UserId>", xml)
        self.assertIn("<RunLevel>HighestAvailable</RunLevel>", xml)
        self.assertIn("<ExecutionTimeLimit>PT30S</ExecutionTimeLimit>", xml)
        self.assertIn("--apply-boot-limit", xml)
        self.assertIn("<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>", xml)

    def test_logon_autostart_xml_zero_delay(self):
        xml = AutostartManager.generate_task_scheduler_xml()
        self.assertIn("<LogonTrigger>", xml)
        self.assertIn("<Delay>PT0S</Delay>", xml)
        self.assertNotIn("<Delay>PT5S</Delay>", xml)
        self.assertIn("--tray", xml)


class TestBatteryControllerEarlyBootIntegrations(unittest.TestCase):
    """Tests asus_battery.py enhancements for early boot protection."""

    @patch("winreg.CreateKeyEx")
    @patch("winreg.SetValueEx")
    def test_sync_registry_writes_all_three_keys(self, mock_set_val, mock_create_key):
        mock_create_key.return_value.__enter__.return_value = MagicMock()

        AsusBatteryController._sync_registry(80)

        written_keys = [call.args[1] for call in mock_set_val.call_args_list]
        self.assertIn("ChargingRate", written_keys)
        self.assertIn("ChargingMode", written_keys)
        self.assertIn("ASUS_BATTERY_CHARGING_LIMIT", written_keys)

    @patch("asus_battery.AsusBatteryController._execute_ioctl_devs", return_value=(True, "OK"))
    @patch("asus_battery.AsusBatteryController._sync_registry")
    def test_set_charge_limit_persist_config_false(self, mock_sync, mock_ioctl):
        from config import config
        orig_limit = config.battery_charge_limit

        ok, msg = AsusBatteryController.set_charge_limit_direct(80, persist_config=False)
        self.assertTrue(ok)
        # Config should NOT be mutated
        self.assertEqual(config.battery_charge_limit, orig_limit)
        mock_sync.assert_called_with(80)


class TestAutoHealAndCLIFlags(unittest.TestCase):
    """Tests CLI flags and auto-heal integration for both tasks."""

    def test_version_bump(self):
        self.assertEqual(APP_VERSION, "0.2.66")

    def test_register_task_com_uses_none_credentials_for_system(self):
        mock_folder = MagicMock()
        mock_service = MagicMock()
        mock_service.GetFolder.return_value = mock_folder
        with patch("pythoncom.CoInitialize"), patch("pythoncom.CoUninitialize"), patch("win32com.client.Dispatch", return_value=mock_service):
            ok, _ = AutostartManager._register_task_com("PowerMaster_BootLimit", "<Task/>", 5)
        self.assertTrue(ok)
        mock_folder.RegisterTask.assert_called_once_with("PowerMaster_BootLimit", "<Task/>", 6, None, None, 5)

    def test_boot_limit_xml_prefers_native_helper_when_frozen(self):
        with patch.object(sys, "frozen", True, create=True):
            with patch.object(sys, "executable", r"C:\Program Files\PowerMaster_ASUS\PowerMaster_ASUS.exe"):
                with patch("pathlib.Path.exists", autospec=True, side_effect=lambda p: p.name == "PowerMaster_BootLimit.exe"):
                    xml_native = AutostartManager.generate_boot_limit_task_xml()
                with patch("pathlib.Path.exists", autospec=True, side_effect=lambda p: False):
                    xml_fallback = AutostartManager.generate_boot_limit_task_xml()
        self.assertIn("PowerMaster_BootLimit.exe", xml_native)
        self.assertIn("--apply-boot-limit", xml_native)
        self.assertIn("PowerMaster_ASUS.exe", xml_fallback)
        self.assertNotIn("PowerMaster_BootLimit.exe", xml_fallback)

    def test_boot_limit_xml_contains_service_account_and_event_trigger(self):
        xml = AutostartManager.generate_boot_limit_task_xml()
        self.assertIn("<UserId>S-1-5-18</UserId>", xml)
        self.assertNotIn("<LogonType>ServiceAccount</LogonType>", xml)
        self.assertIn("<EventTrigger>", xml)
        self.assertIn("Microsoft-Windows-Kernel-Power", xml)

    def test_boot_limit_xml_validates_in_windows_task_scheduler_com(self):
        try:
            import win32com.client
        except ImportError:
            self.skipTest("pywin32 not available")
        xml = AutostartManager.generate_boot_limit_task_xml()
        svc = win32com.client.Dispatch("Schedule.Service")
        svc.Connect()
        td = svc.NewTask(0)
        td.XmlText = xml
        self.assertIn(td.Principal.UserId.upper(), ("S-1-5-18", "SYSTEM", "NT AUTHORITY\\SYSTEM", "СИСТЕМА"))
        self.assertIn("Microsoft-Windows-Power-Troubleshooter", xml)

    @patch("autostart.is_admin", return_value=True)
    @patch("autostart.run_command_silent")
    @patch("autostart.AutostartManager.set_task_scheduler_enabled")
    @patch("autostart.AutostartManager.set_boot_limit_task_enabled")
    def test_auto_heal_heals_both_tasks(self, mock_heal_boot, mock_heal_tray, mock_run, mock_admin):
        # Tray task query returns outdated Program Files (x86)
        mock_run.side_effect = [
            MagicMock(returncode=0, stdout="<Command>C:\\Program Files (x86)\\PowerMaster_ASUS\\PowerMaster_ASUS.exe</Command>"),
            MagicMock(returncode=1, stdout=""),  # Boot task query fails (missing)
        ]

        ok, msg = AutostartManager.auto_heal_autostart_task()
        self.assertTrue(ok)
        mock_heal_tray.assert_called_with(True)
        mock_heal_boot.assert_called_with(True)

    @patch("autostart.is_admin", return_value=True)
    @patch("autostart.run_command_silent")
    @patch("autostart.AutostartManager.set_task_scheduler_enabled")
    @patch("autostart.AutostartManager.set_boot_limit_task_enabled")
    def test_auto_heal_upgrades_boot_task_to_native_helper(self, mock_heal_boot, mock_heal_tray, mock_run, mock_admin):
        tray_xml = "<Command>C:\\Program Files\\PowerMaster_ASUS\\PowerMaster_ASUS.exe</Command><Arguments>--tray</Arguments>"
        old_boot_xml = "<UserId>S-1-5-18</UserId><EventTrigger>Microsoft-Windows-Kernel-Power</EventTrigger><Command>C:\\Program Files\\PowerMaster_ASUS\\PowerMaster_ASUS.exe</Command>"
        mock_run.side_effect = [
            MagicMock(returncode=0, stdout=tray_xml),
            MagicMock(returncode=0, stdout=old_boot_xml),
        ]
        with patch.object(sys, "frozen", True, create=True):
            with patch.object(sys, "executable", r"C:\Program Files\PowerMaster_ASUS\PowerMaster_ASUS.exe"):
                with patch("pathlib.Path.exists", autospec=True, side_effect=lambda p: p.name == "PowerMaster_BootLimit.exe"):
                    ok, _ = AutostartManager.auto_heal_autostart_task()
        self.assertTrue(ok)
        mock_heal_tray.assert_not_called()
        mock_heal_boot.assert_called_once_with(True)


class TestGate2BoundaryAndStress(unittest.TestCase):
    """Gate 2 additions: retry bound, invalid CLI precedence, read-only safety, concurrency."""

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl", return_value=0)
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_retry_exhaustion_is_bounded_to_15_attempts(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        # Driver never becomes available -> the loop must stop after exactly 15 probes.
        mock_create.return_value = None
        with patch.object(main, "_read_boot_limit_readonly", return_value=60):
            rc = main.run_early_boot_limit_fast_path(["--apply-boot-limit"])
        self.assertEqual(rc, 1)
        self.assertEqual(mock_create.call_count, 15)
        self.assertEqual(mock_ioctl.call_count, 0)
        self.assertEqual(mock_sleep.call_count, 14)  # no sleep after the final attempt

    @patch("pathlib.Path.exists", return_value=False)
    @patch("winreg.OpenKey", side_effect=OSError("Not found"))
    def test_non_numeric_and_out_of_range_cli_fall_through(self, _open_key, _exists):
        self.assertEqual(main._read_boot_limit_readonly(cli_limit="abc"), 60)
        self.assertEqual(main._read_boot_limit_readonly(cli_limit=999), 60)

    @patch("pathlib.Path.exists", return_value=False)
    @patch("winreg.OpenKey", side_effect=OSError("Not found"))
    def test_fast_path_performs_no_write_access(self, _open_key, _exists):
        import builtins
        opened = []
        real_open = builtins.open

        def spy(file, mode="r", *args, **kwargs):
            opened.append((str(file), mode))
            return real_open(file, mode, *args, **kwargs)

        with patch("builtins.open", side_effect=spy), \
             patch.object(main, "_read_boot_limit_readonly", return_value=60), \
             patch("main.ctypes.windll.kernel32.CreateFileW", return_value=None), \
             patch("main.ctypes.windll.kernel32.DeviceIoControl", return_value=0), \
             patch("main.ctypes.windll.kernel32.CloseHandle"), \
             patch("time.sleep"):
            rc = main.run_early_boot_limit_fast_path(["--apply-boot-limit"])

        self.assertEqual(rc, 1)
        # Any write to config.json or executable app folder is strictly prohibited
        config_writes = [
            (f, m) for f, m in opened
            if any(ch in m for ch in ("w", "a", "x", "+")) and "config.json" in str(f)
        ]
        self.assertEqual(config_writes, [], f"fast path performed write access to config: {opened}")
        # Only boot_limit.log in ProgramData (or powermaster_boot_user.log fallback) is allowed for append/rotation
        allowed_logs = ("boot_limit.log", "powermaster_boot_user.log")
        unauthorized_writes = [
            (f, m) for f, m in opened
            if any(ch in m for ch in ("w", "a", "x", "+")) and not any(log in str(f) for log in allowed_logs)
        ]
        self.assertEqual(unauthorized_writes, [], f"fast path performed unauthorized write access: {opened}")

    @patch("main.ctypes.windll.kernel32.CloseHandle")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    def test_concurrent_fast_path_calls_are_safe(self, mock_create, mock_ioctl, mock_close):
        import threading
        mock_create.return_value = 12345
        def _ok_ioctl(h, code, in_b, in_l, out_b, out_l, ret, ov):
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 1))
            ctypes.cast(ret, ctypes.POINTER(wintypes.DWORD))[0] = 4
            return True
        mock_ioctl.side_effect = _ok_ioctl
        errors = []

        def worker():
            try:
                for _ in range(5):
                    rc = main.run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])
                    if rc != 0:
                        errors.append(f"unexpected rc={rc}")
            except Exception as e:  # pragma: no cover - diagnostics only
                errors.append(repr(e))

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15.0)

        self.assertEqual(errors, [])
        self.assertEqual(mock_create.call_count, 40)
        self.assertTrue(all(not t.is_alive() for t in threads))

    def test_w1_hklm_asymmetry_newer_hklm32_timestamp_wins(self):
        """W-1: При расхождении HKLM64 (старый 60) и HKLM32 (новый 80 по ts) побеждает HKLM32."""
        import winreg
        mock_k64 = MagicMock()
        mock_k32 = MagicMock()
        mock_k64.__enter__.return_value = mock_k64
        mock_k32.__enter__.return_value = mock_k32

        def query_val(k, name):
            if k == mock_k64:
                if name == "ChargingRate": return (60, winreg.REG_DWORD)
                if name == "ChargingRate_Timestamp": return (1000, winreg.REG_QWORD)
            elif k == mock_k32:
                if name == "ChargingRate": return (80, winreg.REG_DWORD)
                if name == "ChargingRate_Timestamp": return (2000, winreg.REG_QWORD)
            raise OSError("Not found")

        with patch("winreg.OpenKey", side_effect=[OSError("Not found"), mock_k64, mock_k32]), \
             patch("winreg.QueryValueEx", side_effect=query_val):
            limit, src = main._resolve_boot_limit_with_source()
            self.assertEqual(limit, 80)
            self.assertEqual(src, "HKLM32:ChargingRate")

    def test_w1_hklm_without_timestamp_prefers_non_default(self):
        """W-1: При отсутствии timestamps и разных значениях (60 vs 100) выбирается non-default (100)."""
        import winreg
        mock_k64 = MagicMock()
        mock_k32 = MagicMock()
        mock_k64.__enter__.return_value = mock_k64
        mock_k32.__enter__.return_value = mock_k32

        def query_val(k, name):
            if k == mock_k64 and name == "ChargingRate": return (60, winreg.REG_DWORD)
            if k == mock_k32 and name == "ChargingRate": return (100, winreg.REG_DWORD)
            raise OSError("Not found")

        with patch("winreg.OpenKey", side_effect=[OSError("Not found"), mock_k64, mock_k32]), \
             patch("winreg.QueryValueEx", side_effect=query_val):
            limit, src = main._resolve_boot_limit_with_source()
            self.assertEqual(limit, 100)
            self.assertEqual(src, "HKLM32:ChargingRate")


class TestV02651Regressions(unittest.TestCase):
    """Regression tests for v0.2.65.1 security & reliability fixes."""

    def test_canonical_powermaster_battery_key_priority(self):
        """HKLM64\\SOFTWARE\\PowerMaster_ASUS\\Battery takes priority over AsusOptimization."""
        import winreg
        mock_pm = MagicMock()
        mock_pm.__enter__.return_value = mock_pm

        def open_key(hkey, subkey, *args, **kwargs):
            if subkey == r"SOFTWARE\PowerMaster_ASUS\Battery":
                return mock_pm
            raise OSError("Should not fall back")

        with patch("winreg.OpenKey", side_effect=open_key), \
             patch("winreg.QueryValueEx", return_value=(80, winreg.REG_DWORD)):
            limit, src = main._resolve_boot_limit_with_source()
            self.assertEqual(limit, 80)
            self.assertTrue(src.startswith("HKLM64_PM:"))

    def test_send_message_timeout_uses_c_size_t(self):
        """windows_energy_saver.SendMessageTimeoutW must pass POINTER(c_size_t) (8 bytes on x64)."""
        import windows_energy_saver as wes
        if wes.user32 is None:
            self.skipTest("user32 unavailable")
        self.assertIsNotNone(wes.user32.SendMessageTimeoutW.argtypes)
        self.assertEqual(wes.user32.SendMessageTimeoutW.argtypes[-1], ctypes.POINTER(ctypes.c_size_t))

    def test_extract_sha256_prefers_digest_and_specific_asset(self):
        from updater import extract_sha256
        digest_hex = "a" * 64
        body_hex = "b" * 64
        other_hex = "c" * 64
        body = f"- Other_File.exe: {other_hex}\n- PowerMaster_ASUS_Setup.exe: {body_hex}\n"
        # 1. digest takes priority over body
        self.assertEqual(
            extract_sha256(body, asset_digest=f"sha256:{digest_hex}", asset_name="PowerMaster_ASUS_Setup.exe"),
            digest_hex,
        )
        # 2. Without digest, specific_pat matches exact asset_name line
        self.assertEqual(
            extract_sha256(body, asset_digest=None, asset_name="PowerMaster_ASUS_Setup.exe"),
            body_hex,
        )

    def test_check_for_updates_filters_drafts_and_picks_max_semver(self):
        from updater import GitHubPrivateUpdater
        releases = [
            {
                "tag_name": "v9.9.9",
                "draft": True,
                "assets": [{"id": 1, "name": "PowerMaster_ASUS_Setup_v9.9.9.exe", "size": 1000, "url": "https://x"}],
            },
            {
                "tag_name": "v0.2.66",
                "draft": False,
                "body": f"SHA256: {'d' * 64}",
                "assets": [{"id": 2, "name": "PowerMaster_ASUS_Setup_v0.2.66.exe", "size": 1000, "url": "https://x"}],
            },
            {
                "tag_name": "v0.2.67",
                "draft": False,
                "body": f"SHA256: {'e' * 64}",
                "assets": [{"id": 3, "name": "PowerMaster_ASUS_Setup_v0.2.67.exe", "size": 1000, "url": "https://x"}],
            },
        ]
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = json.dumps(releases).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp

        upd = GitHubPrivateUpdater(current_version="0.2.65.1", token="tok")
        with patch("urllib.request.urlopen", return_value=mock_resp):
            has_upd, info, _ = upd.check_for_updates()
        self.assertTrue(has_upd)
        self.assertIsNotNone(info)
        self.assertEqual(info.version, "0.2.67")

    def test_redirect_handler_blocks_untrusted_domains_and_http(self):
        import urllib.request
        import urllib.error
        from updater import NoAuthRedirectHandler
        handler = NoAuthRedirectHandler()
        req = urllib.request.Request("https://api.github.com/test", headers={"Authorization": "Bearer secret"})
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(req, None, 302, "Found", {}, "http://objects.githubusercontent.com/file.exe")
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example.com/file.exe")

    def test_battery_guard_runs_when_auto_switching_disabled(self):
        """Battery Guard (reassert & drift guard) must run even if auto_switching_enabled=False."""
        from power_watcher import PowerWatcher, SystemSnapshot
        from config import config, GUID_BALANCED
        watcher = PowerWatcher()
        watcher._reassert_battery_limit_at = 1.0  # in the past -> triggers immediately
        snap = SystemSnapshot(
            is_on_ac=True, battery_percent=50, idle_seconds=0.0, is_idle=False,
            in_startup_boost=False, active_game_process=None,
            current_plan_guid=GUID_BALANCED, current_plan_name="Balanced",
        )
        orig_auto = config.auto_switching_enabled
        try:
            config._data["auto_switching_enabled"] = False
            with patch.object(watcher, "take_snapshot", return_value=snap), \
                 patch("asus_battery.AsusBatteryController.set_charge_limit_direct", return_value=(True, "OK")) as mock_bat:
                watcher.check_and_apply()
                mock_bat.assert_called_once()
                self.assertEqual(mock_bat.call_args.kwargs.get("persist_config"), False)
        finally:
            config._data["auto_switching_enabled"] = orig_auto

    def test_power_write_ac_value_index_error_checked(self):
        from power_plan import PowerPlanManager, GUID_BALANCED
        import power_plan
        mock_pp = MagicMock()
        mock_pp.PowerWriteACValueIndex.return_value = 5  # ERROR_ACCESS_DENIED
        mock_pp.PowerWriteDCValueIndex.return_value = 0
        with patch.object(power_plan, "powrprof", mock_pp):
            ok, msg = PowerPlanManager.set_perf_boost_mode(2, GUID_BALANCED)
            self.assertFalse(ok)
            self.assertIn("failed", msg)

    def test_spec_excludes_config_json(self):
        from pathlib import Path
        spec_text = (Path(__file__).resolve().parent / "PowerMaster.spec").read_text(encoding="utf-8")
        self.assertNotIn("('config.json'", spec_text)
        self.assertNotIn("tray_enhancements", spec_text)
        self.assertIn("COLLECT(", spec_text)
        self.assertIn("PowerMaster_ASUS_Portable", spec_text)


if __name__ == "__main__":
    unittest.main()
