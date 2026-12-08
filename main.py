"""
PowerMaster_ASUS - Main Application Entry Point
All-in-One Power & Battery Manager for ASUS TUF Gaming A15 (FA506IU)
"""

from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes
import logging
import os
import sys

for _k in list(os.environ.keys()):
    if _k.upper().startswith("_PYI_") or _k.upper().startswith("_MEI"):
        del os.environ[_k]


def _is_system_install_or_session0() -> bool:
    """Returns True if running in Session 0 or from an installed (non-portable) copy."""
    try:
        from win32_native import get_current_session_id
        if get_current_session_id() == 0:
            return True
    except Exception:
        pass
    try:
        if getattr(sys, "frozen", False):
            exe_real = os.path.realpath(sys.executable)
            exe_low = exe_real.lower()
            pf64 = os.path.realpath(os.environ.get("ProgramFiles", r"C:\Program Files")).lower()
            pf86 = os.path.realpath(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")).lower()
            if exe_low.startswith(pf64 + os.sep) or exe_low.startswith(pf86 + os.sep):
                return True
            if "\\program files\\" in exe_low or "\\program files (x86)\\" in exe_low:
                return True
            if "portable" in os.path.basename(exe_real).lower():
                return False
            base_dir = os.path.dirname(exe_real)
            if os.path.exists(os.path.join(base_dir, ".portable")) or os.path.exists(os.path.join(base_dir, "portable.txt")):
                return False
            return True
    except Exception:
        pass
    return False


def _resolve_boot_limit_with_source(cli_limit: int | None = None) -> tuple[int, str]:
    """Returns (limit, source_tag) for --apply-boot-limit with strict Session 0 trust boundary."""
    valid = (60, 80, 100)
    if cli_limit in valid:
        return int(cli_limit), "CLI"

    # 1. Canonical PowerMaster_ASUS key (HKLM64\SOFTWARE\PowerMaster_ASUS\Battery)
    try:
        import winreg
        canonical_subkey = r"SOFTWARE\PowerMaster_ASUS\Battery"
        view64 = getattr(winreg, "KEY_WOW64_64KEY", 0x0100)
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, canonical_subkey, 0, winreg.KEY_READ | view64) as k:
                for val_name in ("ChargingRate", "ASUS_BATTERY_CHARGING_LIMIT"):
                    try:
                        val, _ = winreg.QueryValueEx(k, val_name)
                        if int(val) in valid:
                            return int(val), f"HKLM64_PM:{val_name}"
                    except (ValueError, TypeError, OSError):
                        continue
        except OSError:
            pass

        # 2. Fallback: legacy ASUS Optimization keys (HKLM64 and HKLM32)
        subkey = r"SOFTWARE\ASUS\ASUS System Control Interface\AsusOptimization"
        candidates = []  # list of (timestamp_ms, limit, source_tag)
        for view_name, view_flag in (
            ("HKLM64", view64),
            ("HKLM32", getattr(winreg, "KEY_WOW64_32KEY", 0x0200)),
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey, 0, winreg.KEY_READ | view_flag) as k:
                    view_limit = None
                    view_source = None
                    for val_name in ("ChargingRate", "ASUS_BATTERY_CHARGING_LIMIT"):
                        try:
                            val, _ = winreg.QueryValueEx(k, val_name)
                            if int(val) in valid:
                                view_limit = int(val)
                                view_source = f"{view_name}:{val_name}"
                                break
                        except (ValueError, TypeError, OSError):
                            continue
                    if view_limit is not None:
                        ts = 0
                        try:
                            ts_val, _ = winreg.QueryValueEx(k, "ChargingRate_Timestamp")
                            ts = int(ts_val)
                        except Exception:
                            ts = 0
                        candidates.append((ts, view_limit, view_source))
            except OSError:
                continue

        if candidates:
            # If any candidate has timestamp, sort by timestamp descending
            has_timestamps = any(c[0] > 0 for c in candidates)
            if has_timestamps:
                candidates.sort(key=lambda c: c[0], reverse=True)
                return candidates[0][1], candidates[0][2]
            # Without timestamps, if values differ, prefer non-default (e.g. 80/100 over 60)
            if len(candidates) > 1 and candidates[0][1] != candidates[1][1]:
                non_default = [c for c in candidates if c[1] != 60]
                if non_default:
                    return non_default[0][1], non_default[0][2]
            return candidates[0][1], candidates[0][2]
    except Exception:
        pass

    # 2. Local config.json fallback is allowed ONLY in portable/dev mode (blocked in Session 0 / Program Files)
    if not _is_system_install_or_session0():
        try:
            import json
            from pathlib import Path
            base_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
            cfg_file = base_dir / "config.json"
            if cfg_file.exists():
                with open(cfg_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                raw_val = data.get("battery_charge_limit", 60)
                if str(raw_val).isdigit() and int(raw_val) in valid:
                    return int(raw_val), "PORTABLE_CONFIG"
        except Exception:
            pass

    return 60, "FALLBACK_DEFAULT"


def _read_boot_limit_readonly(cli_limit: int | None = None) -> int:
    """Backward-compatible int wrapper for unit tests and callers."""
    return _resolve_boot_limit_with_source(cli_limit=cli_limit)[0]


def _is_reparse_point_win32(path_str: str) -> bool:
    """Checks FILE_ATTRIBUTE_REPARSE_POINT (0x0400) to prevent symlink/junction attacks in ProgramData."""
    try:
        if not os.path.exists(path_str):
            return False
        if os.path.islink(path_str):
            return True
        if sys.platform == "win32":
            attrs = ctypes.windll.kernel32.GetFileAttributesW(path_str)
            if attrs not in (0xFFFFFFFF, -1) and (attrs & 0x0400):
                return True
    except Exception:
        return True
    return False


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class _BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("dwFileAttributes", ctypes.c_uint32),
        ("ftCreationTime", _FILETIME),
        ("ftLastAccessTime", _FILETIME),
        ("ftLastWriteTime", _FILETIME),
        ("dwVolumeSerialNumber", ctypes.c_uint32),
        ("nFileSizeHigh", ctypes.c_uint32),
        ("nFileSizeLow", ctypes.c_uint32),
        ("nNumberOfLinks", ctypes.c_uint32),
        ("nFileIndexHigh", ctypes.c_uint32),
        ("nFileIndexLow", ctypes.c_uint32),
    ]


_create_log_file_win32 = ctypes.windll.kernel32.CreateFileW
_close_log_file_win32 = ctypes.windll.kernel32.CloseHandle
_get_file_info_win32 = ctypes.windll.kernel32.GetFileInformationByHandle
_write_file_win32 = ctypes.windll.kernel32.WriteFile


def _append_line_secure_win32(log_path: str, payload: bytes, max_bytes: int = 64 * 1024) -> bool:
    """
    Atomic TOCTOU-free append & rotation via CreateFileW(FILE_FLAG_OPEN_REPARSE_POINT) +
    GetFileInformationByHandle + SetFilePointerEx + SetEndOfFile (without FILE_APPEND_DATA).
    """
    if sys.platform != "win32":
        try:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o644)
            try:
                os.write(fd, payload)
                return True
            finally:
                os.close(fd)
        except Exception:
            return False

    # FILE_READ_DATA (0x0001) | FILE_WRITE_DATA (0x0002) | FILE_READ_ATTRIBUTES (0x0080) | SYNCHRONIZE (0x00100000)
    desired_access = 0x0001 | 0x0002 | 0x0080 | 0x00100000
    share_mode = 0x00000001 | 0x00000002  # FILE_SHARE_READ | FILE_SHARE_WRITE
    flags = 0x00000080 | 0x00200000       # FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT

    h = _create_log_file_win32(log_path, desired_access, share_mode, None, 4, flags, None)
    if h in (-1, 0, None, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
        return False
    try:
        info = _BY_HANDLE_FILE_INFORMATION()
        if not _get_file_info_win32(h, ctypes.byref(info)):
            return False
        # Reject symlinks/reparse points (0x0400) and hardlinks (nNumberOfLinks > 1)
        if (info.dwFileAttributes & 0x0400) or info.nNumberOfLinks > 1:
            return False

        k32 = ctypes.windll.kernel32
        file_size = (int(info.nFileSizeHigh) << 32) | int(info.nFileSizeLow)
        new_pos = ctypes.c_int64(0)
        FILE_BEGIN = 0
        FILE_END = 2

        if file_size >= max_bytes:
            keep_bytes = min(file_size, max(256, max_bytes // 2))
            seek_offset = max(0, file_size - keep_bytes)
            tail_buf = ctypes.create_string_buffer(keep_bytes)
            bytes_read = ctypes.c_uint32(0)

            ok_seek = k32.SetFilePointerEx(h, ctypes.c_int64(seek_offset), ctypes.byref(new_pos), FILE_BEGIN)
            ok_read = ok_seek and k32.ReadFile(h, tail_buf, keep_bytes, ctypes.byref(bytes_read), None)
            if ok_read and bytes_read.value > 0:
                raw_tail = tail_buf.raw[:bytes_read.value]
                nl = raw_tail.find(b"\n")
                trimmed = raw_tail[nl + 1:] if nl != -1 else raw_tail
                if k32.SetFilePointerEx(h, ctypes.c_int64(0), ctypes.byref(new_pos), FILE_BEGIN) and k32.SetEndOfFile(h):
                    if trimmed:
                        w_tail = ctypes.c_uint32(0)
                        _write_file_win32(h, trimmed, len(trimmed), ctypes.byref(w_tail), None)
            else:
                if k32.SetFilePointerEx(h, ctypes.c_int64(0), ctypes.byref(new_pos), FILE_BEGIN):
                    k32.SetEndOfFile(h)
        else:
            k32.SetFilePointerEx(h, ctypes.c_int64(0), ctypes.byref(new_pos), FILE_END)

        written = ctypes.c_uint32(0)
        return bool(_write_file_win32(h, payload, len(payload), ctypes.byref(written), None))
    finally:
        _close_log_file_win32(h)


def _write_boot_log(limit: int, source: str, attempts: int, status: str, elapsed_ms: float) -> None:
    """Zero-dependency, symlink-safe, size-bounded (<=64 KB) logger for Session 0 fast-path (no TEMP fallback)."""
    try:
        import time as _t
        prog_data = os.environ.get("ProgramData") or r"C:\ProgramData"
        log_dir = os.path.join(prog_data, "PowerMaster_ASUS")
        if os.path.exists(log_dir) and _is_reparse_point_win32(log_dir):
            return
        os.makedirs(log_dir, exist_ok=True)
        try:
            from win32_native import is_trusted_system_owner
            if not is_trusted_system_owner(log_dir):
                return
        except Exception:
            pass
        log_path = os.path.join(log_dir, "boot_limit.log")
        if os.path.exists(log_path) and _is_reparse_point_win32(log_path):
            return

        ts = _t.strftime("%Y-%m-%d %H:%M:%S")
        line = (
            f"{ts} | limit={limit}% | source={source} | "
            f"attempts={attempts} | status={status} | elapsed={elapsed_ms:.2f}ms\n"
        )
        payload = line.encode("utf-8")
        _append_line_secure_win32(log_path, payload, max_bytes=64 * 1024)
    except Exception:
        pass


def run_early_boot_limit_fast_path(argv: list[str]) -> int:
    """
    Ultra-fast headless runner for `PowerMaster_ASUS.exe --apply-boot-limit [--limit 60|80|100]`.
    Executes BEFORE importing Tkinter, pystray, PIL, psutil, or COM/WMI.
    Does NOT acquire Single-Instance Mutex and does NOT write to config.json.
    """
    import struct
    import time

    t0 = time.perf_counter()

    cli_limit = None
    if "--limit" in argv:
        try:
            idx = argv.index("--limit")
            cli_limit = int(argv[idx + 1])
        except Exception:
            cli_limit = None

    target_limit, source = _resolve_boot_limit_with_source(cli_limit=cli_limit)

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.DeviceIoControl.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    device_path = r"\\.\ATKACPI\ASLDSRV"
    ioctl_devs = 0x0022240C
    in_buf = struct.pack("<IIII", 0x53564544, 8, 0x00120057, target_limit)
    out_buf = ctypes.create_string_buffer(1024)
    bytes_returned = ctypes.c_ulong(0)
    invalid_h = wintypes.HANDLE(-1).value

    # Bounded retry (max 15 * 0.2s = 3.0s) to handle PnP ATKACPI driver load race at BootTrigger
    for attempt in range(15):
        h_device = kernel32.CreateFileW(device_path, 0xC0000000, 0x00000003, None, 3, 0, None)
        if h_device not in (invalid_h, 0, None):
            try:
                ctypes.memset(out_buf, 0, len(out_buf))
                bytes_returned.value = 0
                ok = kernel32.DeviceIoControl(
                    h_device, ioctl_devs, in_buf, len(in_buf),
                    out_buf, len(out_buf), ctypes.byref(bytes_returned), None,
                )
                if ok and bytes_returned.value >= 4 and struct.unpack("<I", out_buf.raw[:4])[0] == 1:
                    _write_boot_log(target_limit, source, attempt + 1, "SUCCESS", (time.perf_counter() - t0) * 1000.0)
                    return 0
            finally:
                kernel32.CloseHandle(h_device)
        if attempt < 14:
            time.sleep(0.2)
    _write_boot_log(target_limit, source, 15, "DRIVER_TIMEOUT_RC1", (time.perf_counter() - t0) * 1000.0)
    return 1


if __name__ == "__main__" and "--apply-boot-limit" in sys.argv[1:]:
    sys.exit(run_early_boot_limit_fast_path(sys.argv[1:]))

from config import (
    APP_TITLE,
    APP_VERSION,
    LOG_PATH,
    config,
)
from asus_battery import AsusBatteryController, is_admin
from autostart import AutostartManager
from power_plan import PowerPlanManager
from power_watcher import PowerWatcher
from tray_app import PowerMasterTrayApp

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5


def setup_logging(verbose: bool = False) -> None:
    """Configures multi-sink logging to file and console."""
    log_level = logging.DEBUG if verbose else logging.INFO
    log_format = "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"

    handlers: list[logging.Handler] = []
    # File handler
    try:
        fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
        fh.setLevel(log_level)
        fh.setFormatter(logging.Formatter(log_format))
        handlers.append(fh)
    except Exception:
        pass

    # Stream handler
    if sys.stdout is not None:
        try:
            sh = logging.StreamHandler(sys.stdout)
            sh.setLevel(log_level)
            sh.setFormatter(logging.Formatter(log_format))
            handlers.append(sh)
        except Exception:
            pass

    logging.basicConfig(level=log_level, handlers=handlers)


def acquire_single_instance_mutex(
    mutex_name: str = "Local\\PowerMaster_ASUS_SingleInstance_Mutex",
    timeout_sec: float = 5.0,
):
    """
    Ensures that only one instance of PowerMaster runs simultaneously using a Windows Mutex.
    Retries up to timeout_sec to allow an exiting or restarting instance to cleanly close.
    Returns the mutex handle if this is the active instance, or None if already running.
    """
    import random
    import time
    kernel32 = ctypes.windll.kernel32
    start = time.time()
    while True:
        handle = kernel32.CreateMutexW(None, wintypes.BOOL(True), mutex_name)
        last_error = kernel32.GetLastError()
        if not handle:
            # Handle is NULL: if ERROR_ACCESS_DENIED (created by elevated process), exit immediately
            if last_error == ERROR_ACCESS_DENIED:
                return None
            if timeout_sec > 0.0 and time.time() - start < timeout_sec:
                time.sleep(random.uniform(0.05, 0.25))
                continue
            return None
        if last_error == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            if timeout_sec > 0.0 and time.time() - start < timeout_sec:
                time.sleep(random.uniform(0.05, 0.25))
                continue
            return None
        return handle


def print_status() -> None:
    active_guid, friendly_name = PowerPlanManager.get_active_plan()
    admin = is_admin()
    limit, limit_details = AsusBatteryController.get_current_limit()
    is_ac, batt_pct = PowerWatcher.get_power_status()
    idle_sec = PowerWatcher.get_user_idle_seconds()
    autostart = AutostartManager.is_enabled()

    print("=" * 60)
    print(f" {APP_TITLE} v{APP_VERSION} - System Status")
    print("=" * 60)
    print(f" * Права Администратора:       {'Да (Elevated)' if admin else 'Нет (Обычный пользователь)'}")
    print(f" * Активный план питания:     {friendly_name} ({active_guid})")
    print(f" * Источник питания:          {'Сеть AC (220V)' if is_ac else 'Батарея'}")
    print(f" * Заряд аккумулятора:        {batt_pct}%")
    print(f" * Лимит заряда ASUS WMI:     {limit}% ({limit_details})")
    print(f" * Время простоя пользователя: {int(idle_sec)} сек")
    print(f" * Автозапуск Windows (Run):  {'Включен' if autostart else 'Отключен'}")
    print(f" * Авто-переключение планов:  {'Включено' if config.auto_switching_enabled else 'Отключено'}")
    print("=" * 60)


SHUTDOWN_EVENT_NAME = r"Local\PowerMaster_ASUS_Shutdown_Event"


def signal_shutdown_existing() -> bool:
    """Signals any running PowerMaster instance to cleanly remove its tray icon and exit."""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.OpenEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.SetEvent.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        EVENT_MODIFY_STATE = 0x0002
        h_event = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, SHUTDOWN_EVENT_NAME)
        if h_event:
            kernel32.SetEvent(h_event)
            kernel32.CloseHandle(h_event)
            return True
    except Exception as e:
        logging.getLogger("PowerMaster").debug(f"Could not signal shutdown event: {e}")
    return False


def terminate_duplicate_instances() -> int:
    r"""
    Обнаруживает и завершает все ранее запущенные экземпляры PowerMaster,
    обеспечивая чистый запуск новой версии (Single-Instance Takeover).
    1. Сначала отправляет сигнал мягкого выхода (Shutdown Event), чтобы старый процесс
       удалил иконку из трея и очистил %TEMP%\_MEIxxxxxx.
    2. Затем принудительно завершает любые оставшиеся процессы (сначала дочерние Worker,
       затем зависшие Bootloader), игнорируя текущий процесс и всех его предков.
    """
    import time
    import psutil

    log = logging.getLogger("PowerMaster")
    my_pid = os.getpid()
    protected_pids = {my_pid}
    try:
        curr_proc = psutil.Process(my_pid)
        for parent in curr_proc.parents():
            protected_pids.add(parent.pid)
    except Exception:
        try:
            ppid = os.getppid()
            if ppid:
                protected_pids.add(ppid)
        except Exception:
            pass

    target_names = {"powermaster_asus.exe", "powermaster_asus_portable.exe", "powermaster.exe"}

    def _find_foreign_procs() -> list:
        found = []
        for proc in psutil.process_iter(["pid", "ppid", "name", "cmdline"]):
            try:
                p_pid = proc.info["pid"]
                p_name = (proc.info["name"] or "").lower()
                if p_pid in protected_pids:
                    continue
                if p_name in target_names:
                    cmdline = proc.info.get("cmdline") or []
                    if any("--apply-boot-limit" in str(arg) for arg in cmdline):
                        continue
                    found.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return found

    foreign = _find_foreign_procs()
    if not foreign:
        return 0

    # Шаг 1: Кооперативный сигнал завершения (убирает фантомную иконку из трея и обходит AccessDenied)
    if signal_shutdown_existing():
        log.info("Отправлен сигнал мягкого завершения старому экземпляру PowerMaster...")
        for _ in range(8):
            time.sleep(0.1)
            foreign = _find_foreign_procs()
            if not foreign:
                log.info("Старый экземпляр корректно завершился самостоятельно.")
                return 1

    # Шаг 2: Принудительное завершение (сначала дочерние процессы Worker, чтобы Bootloader очистил _MEI)
    foreign_pids = {p.pid for p in foreign}
    workers = [p for p in foreign if p.info.get("ppid") in foreign_pids]
    bootloaders = [p for p in foreign if p.info.get("ppid") not in foreign_pids]

    terminated_count = 0
    for group in (workers, bootloaders):
        for proc in group:
            try:
                if not proc.is_running():
                    continue
                log.info(f"Обнаружен работающий дубликат PowerMaster (PID={proc.pid}). Завершение старого процесса...")
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except psutil.TimeoutExpired:
                    proc.kill()
                terminated_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                log.debug(f"Could not terminate PID={getattr(proc, 'pid', '?')}: {e}")
                continue
        if group is workers and workers:
            time.sleep(0.25)  # Даём родительскому Bootloader штатно удалить %TEMP%\_MEIxxxxxx

    if terminated_count > 0:
        time.sleep(0.2)
    return terminated_count


def signal_show_dashboard() -> bool:
    """Signals the running PowerMaster instance via Win32 event to open/lift Dashboard."""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.OpenEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.SetEvent.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        EVENT_MODIFY_STATE = 0x0002
        h_event = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, "Local\\PowerMaster_ASUS_ShowDashboard_Event")
        if h_event:
            kernel32.SetEvent(h_event)
            kernel32.CloseHandle(h_event)
            return True
    except Exception as e:
        logging.getLogger("PowerMaster").debug(f"Could not signal show dashboard event: {e}")
    return False


def main():
    # 1. DPI Awareness initialization (Per-Monitor V2) strictly before GUI subsystems
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description=f"{APP_TITLE} v{APP_VERSION} - Power & Battery Manager for ASUS TUF",
    )
    parser.add_argument("--status", action="store_true", help="Print current power and battery status and exit")
    parser.add_argument(
        "--set-limit",
        type=int,
        choices=[60, 80, 100],
        help="Set ASUS battery charge limit percentage (60, 80, 100)",
    )
    parser.add_argument(
        "--set-plan",
        choices=["high", "balanced", "saver"],
        help="Switch active power plan (high, balanced, saver)",
    )
    parser.add_argument(
        "--autostart",
        choices=["enable", "disable", "toggle"],
        help="Configure Windows startup registration",
    )
    parser.add_argument(
        "--notifications",
        choices=["enable", "disable", "toggle"],
        help="Configure popup notifications (enable, disable, toggle)",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable verbose debug logging")
    parser.add_argument("--tray", action="store_true", help="Explicitly launch in system tray mode (default)")
    parser.add_argument("--dashboard", action="store_true", help="Launch standalone Dashboard GUI and exit when closed")
    parser.add_argument("--disable-asus-services", action="store_true", help="Disable and stop conflicting ASUS background services")
    parser.add_argument("--enable-asus-services", action="store_true", help="Re-enable and start ASUS background services")
    parser.add_argument("--status-asus-services", action="store_true", help="Print ASUS background services status and exit")
    parser.add_argument(
        "--apply-boot-limit",
        action="store_true",
        help="Apply hardware battery charge limit headless at boot without GUI",
    )
    parser.add_argument(
        "--limit",
        type=int,
        choices=[60, 80, 100],
        help="Target limit for --apply-boot-limit (optional, defaults to config/registry)",
    )
    parser.add_argument(
        "--install-tasks",
        action="store_true",
        help="Register both Task Scheduler tasks (BootTrigger + LogonTrigger) and exit",
    )
    parser.add_argument(
        "--set-autostart",
        choices=["admin", "user", "none"],
        help="Set autostart mode (admin, user, none) and exit",
    )

    args = parser.parse_args()
    setup_logging(args.verbose)
    logger = logging.getLogger("PowerMaster")

    # Handle standalone dashboard mode
    if args.dashboard:
        try:
            hwnd_console = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd_console:
                ctypes.windll.user32.ShowWindow(hwnd_console, 0)  # 0 = SW_HIDE
        except Exception:
            pass
        from dashboard import run_standalone_dashboard
        run_standalone_dashboard()
        sys.exit(0)

    # Handle single-shot CLI commands first
    if args.apply_boot_limit:
        sys.exit(run_early_boot_limit_fast_path(sys.argv[1:]))

    if args.install_tasks:
        ok, msg = AutostartManager.set_mode("admin")
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.set_autostart:
        ok, msg = AutostartManager.set_mode(args.set_autostart)
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.status:
        print_status()
        sys.exit(0)

    if args.set_limit is not None:
        if is_admin():
            ok, msg = AsusBatteryController.set_charge_limit_direct(args.set_limit)
        else:
            ok, msg = AsusBatteryController.set_charge_limit_elevated(args.set_limit)
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.set_plan:
        ok, msg = PowerPlanManager.set_active_plan(args.set_plan)
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.autostart:
        if args.autostart == "enable":
            ok, msg = AutostartManager.set_enabled(True)
        elif args.autostart == "disable":
            ok, msg = AutostartManager.set_enabled(False)
        else:
            ok, msg = AutostartManager.toggle()
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.notifications:
        if args.notifications == "enable":
            config.notify_on_plan_change = True
            msg = "Всплывающие уведомления включены."
        elif args.notifications == "disable":
            config.notify_on_plan_change = False
            msg = "Всплывающие уведомления отключены."
        else:
            config.notify_on_plan_change = not config.notify_on_plan_change
            status = "включены" if config.notify_on_plan_change else "отключены"
            msg = f"Всплывающие уведомления {status}."
        print(f"[OK] {msg}")
        sys.exit(0)

    if args.disable_asus_services:
        from asus_services import AsusServiceManager
        ok, msg = AsusServiceManager.disable_conflicting_services()
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.enable_asus_services:
        from asus_services import AsusServiceManager
        ok, msg = AsusServiceManager.enable_conflicting_services()
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)

    if args.status_asus_services:
        from asus_services import AsusServiceManager
        statuses = AsusServiceManager.get_asus_services_status()
        print("ASUS Conflicting Services:")
        for name, st in statuses.items():
            print(f"  {name}: {st}")
        sys.exit(0)

    # Launch GUI System Tray application
    # Automatically hide the console window if started via python.exe or cmd
    try:
        hwnd_console = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd_console:
            ctypes.windll.user32.ShowWindow(hwnd_console, 0)  # 0 = SW_HIDE
    except Exception:
        pass

    # 1. Terminate any foreign duplicate instances (skip when launched with --tray)
    if not args.tray:
        terminate_duplicate_instances()

    # 2. Check single instance mutex
    # Retries up to 5s to allow an exiting old instance to cleanly release the mutex
    mutex = acquire_single_instance_mutex(timeout_sec=5.0)
    if not mutex:
        if args.tray:
            logger.info("PowerMaster is already running in background. Exiting duplicate --tray instance.")
            sys.exit(0)
        logger.info("PowerMaster is already running. Signaling existing instance to open Dashboard.")
        if signal_show_dashboard():
            sys.exit(0)
        try:
            from dashboard import run_standalone_dashboard
            run_standalone_dashboard()
        except Exception as e:
            logger.error(f"Failed to open dashboard: {e}")
        sys.exit(0)

    logger.info(f"Initializing {APP_TITLE} v{APP_VERSION}...")
    if is_admin():
        try:
            AutostartManager.auto_heal_autostart_task()
        except Exception as e:
            logger.debug(f"Autostart auto-heal exception: {e}")
    mutex_holder = [mutex]

    def release_mutex():
        if mutex_holder[0]:
            try:
                ctypes.windll.kernel32.CloseHandle(mutex_holder[0])
            except Exception:
                pass
            mutex_holder[0] = None

    try:
        # When autostarted with --tray, stay in tray. When launched manually by user without --tray or with --dashboard, open dashboard.
        auto_open = bool(args.dashboard or (not args.tray) or getattr(config, "open_dashboard_on_startup", False))
        app = PowerMasterTrayApp(on_restart_release_mutex=release_mutex, auto_open_dashboard=auto_open)
        app.run()
    except Exception as e:
        logger.critical(f"Fatal unhandled exception in tray application: {e}", exc_info=True)
    finally:
        release_mutex()


if __name__ == "__main__":
    main()
