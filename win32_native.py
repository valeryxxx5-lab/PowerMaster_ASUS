"""
PowerMaster_ASUS - Safe Win32 Native Layer
Provides isolated ctypes.WinDLL instances with strict argtypes/restype,
use_last_error=True, System32 path resolution, and common Win32 helpers.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import struct
import subprocess
import sys
from typing import Optional, Tuple

LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
IOCTL_ASUS_DEVS = 0x0022240C
ASUS_ACPI_DEVICE_PATH = r"\\.\ATKACPI\ASLDSRV"

SEE_MASK_NOCLOSEPROCESS = 0x00000040
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0x00000000
SE_FILE_OBJECT = 1
OWNER_SECURITY_INFORMATION = 0x00000001


def _load_dll(name: str):
    if sys.platform != "win32":
        return None
    try:
        return ctypes.WinDLL(name, use_last_error=True)
    except Exception:
        return None


kernel32 = _load_dll("kernel32")
user32 = _load_dll("user32")
shell32 = _load_dll("shell32")
powrprof = _load_dll("powrprof")
advapi32 = _load_dll("advapi32")
ntdll = _load_dll("ntdll")


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", ctypes.c_void_p),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", ctypes.c_void_p),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", ctypes.c_void_p),
        ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", ctypes.c_void_p),
        ("hProcess", ctypes.c_void_p),
    ]


def _configure_prototypes() -> None:
    if kernel32 is not None:
        try:
            kernel32.CreateFileW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.c_void_p,
            ]
            kernel32.CreateFileW.restype = ctypes.c_void_p

            kernel32.DeviceIoControl.argtypes = [
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            kernel32.DeviceIoControl.restype = wintypes.BOOL

            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = wintypes.BOOL

            kernel32.LocalFree.argtypes = [ctypes.c_void_p]
            kernel32.LocalFree.restype = ctypes.c_void_p

            kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetFileAttributesW.restype = wintypes.DWORD

            kernel32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD]
            kernel32.LoadLibraryExW.restype = ctypes.c_void_p

            kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
            kernel32.WaitForSingleObject.restype = wintypes.DWORD

            kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL

            kernel32.GetCurrentProcessId.argtypes = []
            kernel32.GetCurrentProcessId.restype = wintypes.DWORD

            kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
            kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
        except Exception:
            pass

    if shell32 is not None:
        try:
            shell32.IsUserAnAdmin.argtypes = []
            shell32.IsUserAnAdmin.restype = wintypes.BOOL

            shell32.ShellExecuteW.argtypes = [
                ctypes.c_void_p,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                ctypes.c_int,
            ]
            shell32.ShellExecuteW.restype = ctypes.c_void_p

            shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
            shell32.ShellExecuteExW.restype = wintypes.BOOL
        except Exception:
            pass

    if user32 is not None:
        try:
            user32.SendMessageTimeoutW.argtypes = [
                ctypes.c_void_p,
                wintypes.UINT,
                ctypes.c_size_t,
                ctypes.c_wchar_p,
                wintypes.UINT,
                wintypes.UINT,
                ctypes.POINTER(ctypes.c_size_t),
            ]
            user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        except Exception:
            pass

    if advapi32 is not None:
        try:
            advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.DWORD,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(wintypes.ULONG),
            ]
            advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL

            advapi32.GetNamedSecurityInfoW.argtypes = [
                wintypes.LPCWSTR,
                ctypes.c_int,
                wintypes.DWORD,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(ctypes.c_void_p),
            ]
            advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD

            advapi32.ConvertSidToStringSidW.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(wintypes.LPWSTR),
            ]
            advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
        except Exception:
            pass


_configure_prototypes()


def get_system32_exe(exe_name: str) -> str:
    """Returns canonical full path inside System32 (or WindowsPowerShell\\v1.0 for powershell.exe)."""
    sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
    clean = exe_name.strip()
    if clean.lower() in ("powershell", "powershell.exe"):
        return os.path.join(sys_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return os.path.join(sys_root, "System32", clean)


def load_system_dll(name: str):
    """Loads a DLL strictly from System32 using LOAD_LIBRARY_SEARCH_SYSTEM32."""
    if sys.platform != "win32" or kernel32 is None:
        return None
    handle = kernel32.LoadLibraryExW(name, None, LOAD_LIBRARY_SEARCH_SYSTEM32)
    if not handle:
        return None
    try:
        return ctypes.WinDLL(name, handle=handle, use_last_error=True)
    except Exception:
        return None


def is_admin() -> bool:
    """Returns True if the current process is elevated with Administrator privileges."""
    try:
        if shell32 is not None:
            return bool(shell32.IsUserAnAdmin() != 0)
        return bool(ctypes.windll.shell32.IsUserAnAdmin() != 0)
    except Exception:
        return False


def get_current_session_id() -> Optional[int]:
    """Returns the Windows Session ID of the current process (0 = Session 0 / Services)."""
    if sys.platform != "win32" or kernel32 is None:
        return None
    try:
        pid = kernel32.GetCurrentProcessId()
        sid = wintypes.DWORD(0)
        if kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)):
            return int(sid.value)
    except Exception:
        pass
    return None


def is_reparse_point(path_str: str) -> bool:
    """Checks FILE_ATTRIBUTE_REPARSE_POINT (0x0400) to prevent symlink/junction attacks."""
    try:
        if not os.path.exists(path_str):
            return False
        if os.path.islink(path_str):
            return True
        if sys.platform == "win32" and kernel32 is not None:
            attrs = kernel32.GetFileAttributesW(path_str)
            if attrs != INVALID_FILE_ATTRIBUTES and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                return True
    except Exception:
        return True
    return False


def get_path_owner_sid(path_str: str) -> Optional[str]:
    """Returns the owner SID string (e.g. 'S-1-5-18' or 'S-1-5-32-544') for a file/directory."""
    if sys.platform != "win32" or advapi32 is None or kernel32 is None:
        return None
    p_sid = ctypes.c_void_p()
    p_sd = ctypes.c_void_p()
    p_str_sid = wintypes.LPWSTR()
    try:
        rc = advapi32.GetNamedSecurityInfoW(
            path_str,
            SE_FILE_OBJECT,
            OWNER_SECURITY_INFORMATION,
            ctypes.byref(p_sid),
            None,
            None,
            None,
            ctypes.byref(p_sd),
        )
        if rc != 0 or not p_sid.value:
            return None
        if advapi32.ConvertSidToStringSidW(p_sid, ctypes.byref(p_str_sid)) and p_str_sid.value:
            return str(p_str_sid.value)
        return None
    except Exception:
        return None
    finally:
        if p_str_sid.value:
            try:
                kernel32.LocalFree(ctypes.cast(p_str_sid, ctypes.c_void_p))
            except Exception:
                pass
        if p_sd.value:
            try:
                kernel32.LocalFree(p_sd)
            except Exception:
                pass


def is_trusted_system_owner(path_str: str) -> bool:
    """Verifies that path exists, is not a reparse point, and is owned by SYSTEM, Administrators, or TrustedInstaller."""
    if is_reparse_point(path_str):
        return False
    sid = get_path_owner_sid(path_str)
    if sid is None:
        return False
    trusted_sids = {
        "S-1-5-18",     # NT AUTHORITY\SYSTEM
        "S-1-5-32-544", # BUILTIN\Administrators
        "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",  # NT SERVICE\TrustedInstaller
    }
    return sid.upper() in trusted_sids


def invoke_atkacpi_devs(
    device_id: int,
    value: int,
    device_path: str = ASUS_ACPI_DEVICE_PATH,
) -> Tuple[bool, str]:
    """
    Executes DEVS method via ASUS ACPI kernel driver (\\\\.\\ATKACPI\\ASLDSRV)
    using a 1024-byte output buffer and checking bytes_returned >= 4 and resCode == 1.
    """
    if kernel32 is None:
        return False, "kernel32 unavailable"

    invalid_h = ctypes.c_void_p(-1).value
    try:
        h_device = kernel32.CreateFileW(
            device_path,
            0xC0000000,  # GENERIC_READ | GENERIC_WRITE
            0x00000003,  # FILE_SHARE_READ | FILE_SHARE_WRITE
            None,
            3,           # OPEN_EXISTING
            0,
            None,
        )
        if not h_device or h_device == invalid_h:
            err = ctypes.get_last_error()
            return False, f"ASUS ACPI device {device_path} open failed (WinError {err})"

        try:
            in_buf = struct.pack("<IIII", 0x53564544, 8, int(device_id), int(value))
            out_buf = ctypes.create_string_buffer(1024)
            bytes_returned = wintypes.DWORD(0)

            ok = kernel32.DeviceIoControl(
                h_device,
                IOCTL_ASUS_DEVS,
                in_buf,
                len(in_buf),
                out_buf,
                len(out_buf),
                ctypes.byref(bytes_returned),
                None,
            )
            if ok:
                if bytes_returned.value < 4:
                    return False, f"ASUS ACPI IOCTL short response ({bytes_returned.value} bytes)"
                res_val = struct.unpack("<I", out_buf.raw[:4])[0]
                if res_val == 1:
                    return True, f"Device 0x{int(device_id):08X} set to {int(value)} successfully via ASUS ACPI IOCTL."
                return False, f"ASUS ACPI IOCTL returned status {res_val}"
            err = ctypes.get_last_error()
            return False, f"DeviceIoControl failed with WinError {err}"
        finally:
            kernel32.CloseHandle(h_device)
    except Exception as e:
        return False, f"IOCTL call error: {e}"


def query_atkacpi_dsts(
    device_id: int,
    device_path: str = ASUS_ACPI_DEVICE_PATH,
) -> Tuple[Optional[int], str]:
    """Queries DSTS status via ASUS ACPI kernel driver."""
    if kernel32 is None:
        return None, "kernel32 unavailable"

    invalid_h = ctypes.c_void_p(-1).value
    try:
        h_device = kernel32.CreateFileW(
            device_path,
            0xC0000000,
            0x00000003,
            None,
            3,
            0,
            None,
        )
        if not h_device or h_device == invalid_h:
            return None, "Device not accessible"
        try:
            in_buf = struct.pack("<III", 0x53545344, 4, int(device_id))
            out_buf = ctypes.create_string_buffer(1024)
            bytes_returned = wintypes.DWORD(0)
            ok = kernel32.DeviceIoControl(
                h_device,
                IOCTL_ASUS_DEVS,
                in_buf,
                len(in_buf),
                out_buf,
                len(out_buf),
                ctypes.byref(bytes_returned),
                None,
            )
            if ok and bytes_returned.value >= 4:
                val = struct.unpack("<I", out_buf.raw[:4])[0]
                return val, f"DSTS query success (0x{val:08X})"
            if ok:
                return None, f"DeviceIoControl DSTS short response ({bytes_returned.value} bytes)"
            return None, f"DeviceIoControl DSTS failed (WinError {ctypes.get_last_error()})"
        finally:
            kernel32.CloseHandle(h_device)
    except Exception as e:
        return None, f"IOCTL DSTS exception: {e}"


def shell_execute_wait(
    verb: str,
    file_path: str,
    parameters: str = "",
    working_dir: Optional[str] = None,
    show: int = 0,
    timeout_ms: int = 30000,
) -> Tuple[bool, int, str]:
    """Executes a process via ShellExecuteExW and waits for completion to return real exit code."""
    if shell32 is None or kernel32 is None:
        return False, -1, "Shell32/Kernel32 unavailable"

    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_NOCLOSEPROCESS
    sei.hwnd = None
    sei.lpVerb = verb
    sei.lpFile = file_path
    sei.lpParameters = parameters
    sei.lpDirectory = working_dir
    sei.nShow = show

    if not shell32.ShellExecuteExW(ctypes.byref(sei)):
        err = ctypes.get_last_error()
        return False, err, f"ShellExecuteExW failed (WinError {err})"

    if not sei.hProcess:
        return True, 0, "Launched without process handle"

    try:
        wait_res = kernel32.WaitForSingleObject(sei.hProcess, timeout_ms)
        if wait_res != WAIT_OBJECT_0:
            return False, -1, f"Process wait timed out or failed (wait_res={wait_res})"
        exit_code = wintypes.DWORD(0)
        if kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code)):
            return (exit_code.value == 0), int(exit_code.value), f"Exit code {exit_code.value}"
        return False, -1, "GetExitCodeProcess failed"
    finally:
        kernel32.CloseHandle(sei.hProcess)


def run_command_silent(cmd_list: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess:
    """Executes a command with complete suppression of conhost.exe console window."""
    startupinfo = None
    creationflags = 0
    if sys.platform == "win32":
        creationflags = 0x08000000  # CREATE_NO_WINDOW
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE

    return subprocess.run(
        cmd_list,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=creationflags,
        startupinfo=startupinfo,
    )
