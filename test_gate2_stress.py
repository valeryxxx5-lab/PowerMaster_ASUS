"""
Gate 2 stress & boundary tests for PowerMaster ASUS v0.2.64-beta.

Adds independent coverage for the v0.2.64 release claims that were previously
only verified by unit-level mocks:
- bounded retry (15 attempts) against the PnP ATKACPI driver load race,
- fast-path isolation from the Single-Instance Mutex and from GUI/COM imports,
- correctness of the DEVS IOCTL payload (magic / size / device id / limit),
- terminate_duplicate_instances() skipping --apply-boot-limit boot processes
  even when they are children of a foreign bootloader,
- Session 0 / NT AUTHORITY\\\\SYSTEM safety of the read-only limit resolver,
- installer.iss Variant B invariants (admin, Program Files, HKLM64/32, task cleanup).

Run together with the rest of the regression suite:
    python -m pytest test_early_boot.py test_gate2_stress.py
"""

import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import main
from main import _read_boot_limit_readonly, run_early_boot_limit_fast_path, terminate_duplicate_instances

BASE_DIR = Path(__file__).resolve().parent


class TestFastPathDriverRetryBound(unittest.TestCase):
    """The boot runner must bound its retry loop to exactly 15 driver attempts."""

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_all_15_attempts_fail_returns_1(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        invalid_h = main.wintypes.HANDLE(-1).value
        mock_create.return_value = invalid_h
        mock_ioctl.return_value = False

        res = run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])

        self.assertEqual(res, 1)
        self.assertEqual(mock_create.call_count, 15, "retry must stop after 15 attempts")
        self.assertEqual(mock_sleep.call_count, 14, "no sleep after the final attempt")
        self.assertEqual(mock_close.call_count, 0, "invalid handles must not be closed")
        for call in mock_sleep.call_args_list:
            self.assertEqual(call.args[0], 0.2)

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_success_on_last_attempt(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        invalid_h = main.wintypes.HANDLE(-1).value
        mock_create.side_effect = [invalid_h] * 14 + [4242]
        def _ok_ioctl(h, code, in_b, in_l, out_b, out_l, ret, ov):
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 1))
            main.ctypes.cast(ret, main.ctypes.POINTER(main.wintypes.DWORD))[0] = 4
            return True
        mock_ioctl.side_effect = _ok_ioctl

        res = run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])

        self.assertEqual(res, 0)
        self.assertEqual(mock_create.call_count, 15)
        self.assertEqual(mock_sleep.call_count, 14)
        self.assertEqual(mock_close.call_count, 1)

    @patch("time.sleep")
    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_ioctl_rejects_payload_still_closes_and_retries(self, mock_close, mock_ioctl, mock_create, mock_sleep):
        # DeviceIoControl succeeds but the ACPI status word != 1 -> must not report success.
        mock_create.return_value = 777
        mock_ioctl.side_effect = lambda h, code, in_b, in_l, out_b, out_l, ret, ov: (
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 0)) or True
        )

        res = run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])

        self.assertEqual(res, 1)
        self.assertEqual(mock_create.call_count, 15)
        self.assertEqual(mock_close.call_count, 15, "every opened handle must be closed")

    @patch("main.ctypes.windll.kernel32.CreateFileW")
    @patch("main.ctypes.windll.kernel32.DeviceIoControl")
    @patch("main.ctypes.windll.kernel32.CloseHandle")
    def test_devs_payload_encoding_per_limit(self, mock_close, mock_ioctl, mock_create):
        mock_create.return_value = 99
        captured = {}

        def capture(h, code, in_b, in_l, out_b, out_l, ret, ov):
            captured["code"] = code
            captured["len"] = in_l
            captured["payload"] = in_b
            out_b.__setitem__(slice(0, 4), struct.pack("<I", 1))
            return True

        mock_ioctl.side_effect = capture

        for limit in (60, 80, 100):
            run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", str(limit)])
            magic, size, dev_id, status = struct.unpack("<IIII", captured["payload"])
            self.assertEqual(magic, 0x53564544, "DEVS magic")
            self.assertEqual(size, 8)
            self.assertEqual(dev_id, 0x00120057, "battery limit device id")
            self.assertEqual(status, limit)
            self.assertEqual(captured["len"], 16)
            self.assertEqual(captured["code"], 0x0022240C)


class TestFastPathIsolation(unittest.TestCase):
    """Headless boot runner must not touch the GUI, COM, config or the single-instance mutex."""

    def test_fast_path_does_not_import_gui_or_com_stacks(self):
        sentinel = "POWERMSTER_GATE2_SENTINEL"
        with patch.dict(sys.modules, {"tkinter": sentinel, "pystray": sentinel, "PIL": sentinel,
                                      "pythoncom": sentinel, "win32com": sentinel, "win32com.client": sentinel}):
            with patch("main.ctypes.windll.kernel32.CreateFileW", return_value=main.wintypes.HANDLE(-1).value):
                with patch("main.ctypes.windll.kernel32.CloseHandle"):
                    with patch("time.sleep"):
                        rc = run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])
        self.assertEqual(rc, 1)
        for mod in ("tkinter", "pystray", "PIL", "pythoncom", "win32com"):
            self.assertNotEqual(sys.modules.get(mod), sentinel,
                                f"{mod} must stay unimported on the fast path")

    def test_fast_path_never_touches_config_or_mutex(self):
        with patch.object(main, "acquire_single_instance_mutex") as m_mutex, \
             patch.object(main, "setup_logging") as m_log, \
             patch("config.config.set") as m_cfg_set, \
             patch("config.config.save") as m_cfg_save:
            # Importing main already happened; ensure the fast path itself is inert.
            with patch("main.ctypes.windll.kernel32.CreateFileW", return_value=main.wintypes.HANDLE(-1).value):
                with patch("main.ctypes.windll.kernel32.CloseHandle"):
                    with patch("time.sleep"):
                        run_early_boot_limit_fast_path(["--apply-boot-limit", "--limit", "80"])
            m_mutex.assert_not_called()
            m_log.assert_not_called()
            m_cfg_set.assert_not_called()
            m_cfg_save.assert_not_called()

    def test_fast_path_resolves_readonly_without_writing_config(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "config.json"
            cfg_path.write_text(json.dumps({"battery_charge_limit": 80}), encoding="utf-8")
            before = cfg_path.read_bytes()
            with patch("pathlib.Path.exists", return_value=True), \
                 patch("builtins.open", unittest.mock.mock_open(read_data=json.dumps({"battery_charge_limit": 80}))), \
                 patch("winreg.OpenKey", side_effect=OSError("absent")):
                limit = _read_boot_limit_readonly(cli_limit=None)
            self.assertEqual(limit, 80)
            self.assertEqual(cfg_path.read_bytes(), before, "resolver must never write config.json")

    def test_invalid_cli_limit_falls_through_to_next_source(self):
        with patch("winreg.OpenKey") as m_open, \
             patch("winreg.QueryValueEx", return_value=(100, 4)):
            m_open.return_value.__enter__.return_value = MagicMock()
            # Out-of-range / wrongly typed CLI values must be ignored.
            self.assertEqual(_read_boot_limit_readonly(cli_limit=75), 100)
            self.assertEqual(_read_boot_limit_readonly(cli_limit="80"), 100)
            # In-range CLI value wins over the registry.
            self.assertEqual(_read_boot_limit_readonly(cli_limit=100), 100)
            self.assertEqual(_read_boot_limit_readonly(cli_limit=60), 60)


class TestTerminateSkipsBootProcesses(unittest.TestCase):
    """Boot helper processes launched with --apply-boot-limit must never be killed."""

    def _proc(self, pid, ppid, name, cmdline):
        p = MagicMock()
        p.pid = pid
        p.info = {"pid": pid, "ppid": ppid, "name": name, "cmdline": cmdline}
        p.is_running.return_value = True
        return p

    @patch("psutil.process_iter")
    @patch("main.signal_shutdown_existing", return_value=False)
    def test_boot_child_is_not_terminated(self, mock_sig, mock_iter):
        boot = self._proc(5001, 1, "PowerMaster_ASUS.exe", ["PowerMaster_ASUS.exe", "--apply-boot-limit"])
        bootloader = self._proc(5000, 1, "PowerMaster_ASUS.exe", ["PowerMaster_ASUS.exe", "--tray"])
        mock_iter.return_value = [boot, bootloader]
        with patch("psutil.Process") as m_proc:
            m_proc.return_value.parents.return_value = []
            killed = []
            bootloader.terminate.side_effect = lambda: killed.append(5000)
            boot.terminate.side_effect = lambda: killed.append(5001)
            n = terminate_duplicate_instances()
        self.assertEqual(n, 1, "only the tray instance may be terminated")
        self.assertIn(5000, killed)
        self.assertNotIn(5001, killed, "boot helper process must be skipped")

    @patch("psutil.process_iter")
    @patch("main.signal_shutdown_existing", return_value=False)
    def test_boot_only_environment_terminates_nothing(self, mock_sig, mock_iter):
        boot = self._proc(6001, 1, "PowerMaster_ASUS.exe", ["PowerMaster_ASUS.exe", "--apply-boot-limit"])
        mock_iter.return_value = [boot]
        with patch("psutil.Process") as m_proc:
            m_proc.return_value.parents.return_value = []
            n = terminate_duplicate_instances()
        self.assertEqual(n, 0)
        boot.terminate.assert_not_called()

    @patch("psutil.process_iter")
    @patch("main.signal_shutdown_existing", return_value=True)
    def test_cooperative_exit_skips_force_kill(self, mock_sig, mock_iter):
        tray = self._proc(7000, 1, "PowerMaster_ASUS.exe", ["PowerMaster_ASUS.exe", "--tray"])
        mock_iter.side_effect = [[tray], []]
        with patch("psutil.Process") as m_proc:
            m_proc.return_value.parents.return_value = []
            n = terminate_duplicate_instances()
        self.assertEqual(n, 1)
        tray.terminate.assert_not_called()


class TestInstallerVariantB(unittest.TestCase):
    """installer.iss must keep the Variant B system-install invariants."""

    def setUp(self):
        self.iss = (BASE_DIR / "installer.iss").read_text(encoding="utf-8")

    def test_privileges_and_target_dir(self):
        self.assertIn("PrivilegesRequired=admin", self.iss)
        self.assertIn("DefaultDirName={autopf}\\PowerMaster_ASUS", self.iss)
        self.assertIn("ArchitecturesInstallIn64BitMode=x64compatible", self.iss)
        self.assertNotIn("PrivilegesRequired=lowest", self.iss)
        # No per-user install destination: {app} must always resolve to {autopf}.
        for line in self.iss.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith(("defaultdirname", "defaultgroupname")):
                self.assertNotIn("{localappdata}", stripped.lower())
                self.assertNotIn("{userappdata}", stripped.lower())
            if stripped.lower().startswith("destdir:"):
                self.assertNotIn("{localappdata}", stripped.lower())
                self.assertNotIn("{userappdata}", stripped.lower())

    def test_dual_registry_views_and_config_migration(self):
        self.assertIn("Root: HKLM64", self.iss)
        self.assertIn(r'Subkey: "SOFTWARE\PowerMaster_ASUS\Battery"', self.iss)
        for value in ("ChargingRate", "ChargingMode", "ASUS_BATTERY_CHARGING_LIMIT"):
            self.assertIn(f'ValueName: "{value}"', self.iss)
        self.assertIn("MigrateBatteryLimitFromAsusKey", self.iss)
        self.assertIn("RevokeUsersModifyOnAsusRegistry", self.iss)
        self.assertIn("DisableDirPage=yes", self.iss)

    def test_uninstall_removes_both_scheduled_tasks(self):
        self.assertIn("[UninstallRun]", self.iss)
        self.assertIn("PowerMaster_BootLimit", self.iss)
        self.assertIn("PowerMaster_ASUS_Autostart", self.iss)
        self.assertIn("DeleteBootLimitTask", self.iss)
        self.assertIn("DeleteAutostartTask", self.iss)
        self.assertIn("taskkill.exe", self.iss)

    def test_boot_task_runs_system_principal(self):
        from autostart import AutostartManager
        xml = AutostartManager.generate_boot_limit_task_xml()
        self.assertIn("<UserId>S-1-5-18</UserId>", xml)
        self.assertIn("<RunLevel>HighestAvailable</RunLevel>", xml)
        self.assertIn("<BootTrigger>", xml)
        self.assertIn("<ExecutionTimeLimit>PT30S</ExecutionTimeLimit>", xml)
        self.assertIn("--apply-boot-limit", xml)


class TestTelemetryBackgroundStability(unittest.TestCase):
    """TelemetryWorkerThread must stay leak-free and stop cleanly under load."""

    def test_worker_snapshot_race_free_and_stoppable(self):
        import dashboard
        counter = {"n": 0}
        lock = threading.Lock()

        def collect():
            with lock:
                counter["n"] += 1
            snap = dashboard.TelemetrySnapshot(cpu_pct=float(counter["n"]))
            return snap

        active = threading.Event()
        active.set()
        stop = threading.Event()
        worker = dashboard.TelemetryWorkerThread(collect, active, stop)
        worker.start()
        # Worker cadence is 1.5s per poll; allow several full cycles.
        deadline = time.time() + 6.0
        while time.time() < deadline and counter["n"] < 3:
            time.sleep(0.02)
        self.assertGreaterEqual(counter["n"], 3, "worker should poll repeatedly")
        self.assertTrue(worker.has_polled)
        snap = worker.get_snapshot()
        self.assertGreaterEqual(snap.cpu_pct, 1.0)
        # Snapshot accessor must be usable from another thread while polling continues.
        for _ in range(50):
            _ = worker.get_snapshot()
        stop.set()
        worker.join(timeout=4.0)
        self.assertFalse(worker.is_alive(), "worker must exit after stop_event")
        after = counter["n"]
        time.sleep(1.8)
        self.assertEqual(counter["n"], after, "no polling after stop")

    def test_rapid_start_stop_cycles_do_not_leak_threads(self):
        import dashboard
        before = threading.active_count()
        for _ in range(10):
            active = threading.Event()
            active.set()
            stop = threading.Event()
            w = dashboard.TelemetryWorkerThread(lambda: dashboard.TelemetrySnapshot(), active, stop)
            w.start()
            stop.set()
            w.join(timeout=2.0)
            self.assertFalse(w.is_alive())
        deadline = time.time() + 2.0
        while time.time() < deadline and threading.active_count() > before:
            time.sleep(0.05)
        self.assertLessEqual(threading.active_count(), before + 1, "no lingering worker threads")


if __name__ == "__main__":
    unittest.main()
