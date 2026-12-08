r"""
PowerMaster_ASUS - ASUS Thermal Policy Controller
Controls Embedded Controller Thermal Profile via ACPI WMI:
  Namespace : root\wmi
  Class     : AsusAtkWmi_WMNB
  DeviceID  : 0x00120075
  Mode 0    : Balanced
  Mode 1    : Turbo (High Performance)
  Mode 2    : Silent (Fan Stop below ~55°C + reduced SPL/sPPT)
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import subprocess
import threading
from typing import Optional, Tuple

try:
    import pythoncom
    import win32com.client
    HAS_WIN32COM = True
except ImportError:
    HAS_WIN32COM = False

from config import (
    ASUS_WMI_NAMESPACE,
    ASUS_WMI_CLASS,
    ASUS_WMI_METHOD_SET,
    ASUS_WMI_METHOD_GET,
    ASUS_DEVICE_ID_THERMAL_POLICY,
)
from win32_native import get_system32_exe, invoke_atkacpi_devs, is_admin

logger = logging.getLogger("PowerMaster.Thermal")


class AsusThermalController:
    """
    Thread-safe controller for ASUS EC Thermal Policy via WMI.
    All public methods are serialized with a class-level RLock.
    Each WMI call is wrapped with CoInitialize/CoUninitialize (COM STA lifecycle).
    Falls back to PowerShell Invoke-CimMethod if direct WMI fails or no admin rights.
    """

    _lock = threading.RLock()
    _breaker_until: float = 0.0

    # ------------------------------------------------------------------
    # get_thermal_policy
    # ------------------------------------------------------------------
    @classmethod
    def get_thermal_policy(cls) -> Tuple[Optional[int], str]:
        """
        Reads the current ASUS Thermal Policy from EC.
        Returns: (mode, message) where mode is 0/1/2 or None on failure.
        """
        import time
        with cls._lock:
            if time.monotonic() < cls._breaker_until:
                return None, "Circuit breaker active (skipping heavy WMI/CIM calls)"
            
            if not is_admin():
                from config import config
                saved = int(getattr(config, "asus_thermal_policy", 0))
                return saved, f"Configured policy: {saved} (Read-only status: Non-Admin)"
            if not HAS_WIN32COM:
                logger.warning("pywin32 not installed — WMI get skipped.")
                return None, "pywin32 not installed"
            try:
                pythoncom.CoInitialize()
                try:
                    wmi_svc = win32com.client.GetObject(f"winmgmts:{ASUS_WMI_NAMESPACE}")
                    instances = wmi_svc.ExecQuery(f"SELECT * FROM {ASUS_WMI_CLASS}")
                    if instances.Count == 0:
                        logger.warning(f"WMI class {ASUS_WMI_CLASS} not found in {ASUS_WMI_NAMESPACE}")
                        return None, "WMI class not found"
                    for inst in instances:
                        in_p = inst.Methods_(ASUS_WMI_METHOD_GET).InParameters.SpawnInstance_()
                        in_p.Properties_.Item("Device_ID").Value = ASUS_DEVICE_ID_THERMAL_POLICY
                        result = inst.ExecMethod_(ASUS_WMI_METHOD_GET, in_p)
                        try:
                            val = result.Properties_.Item("status").Value
                        except Exception:
                            val = result.Properties_.Item("ReturnValue").Value
                        cls._breaker_until = 0.0
                        return int(val), "Success"
                    return None, "No instance found"
                except Exception as e:
                    logger.warning(f"WMI get_thermal_policy error: {e} — falling back to CIM")
                    return cls._cim_get()
            finally:
                pythoncom.CoUninitialize()

    @classmethod
    def _cim_get(cls) -> Tuple[Optional[int], str]:
        """PowerShell CIM fallback for get_thermal_policy."""
        import time
        try:
            ps_exe = get_system32_exe("powershell.exe")
            cmd = [
                ps_exe, "-NoProfile", "-NonInteractive", "-Command",
                (
                    f"$ErrorActionPreference = 'Stop'; "
                    f"$obj = Get-CimInstance -Namespace '{ASUS_WMI_NAMESPACE}' -ClassName '{ASUS_WMI_CLASS}'; "
                    f"$r = Invoke-CimMethod -InputObject $obj -MethodName '{ASUS_WMI_METHOD_GET}' "
                    f"-Arguments @{{Device_ID=[uint32]{ASUS_DEVICE_ID_THERMAL_POLICY}}}; "
                    f"$r.status"
                ),
            ]
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=flags,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode == 0 and proc.stdout.strip():
                cls._breaker_until = 0.0
                return int(proc.stdout.strip()), "Success (CIM)"
            logger.warning(f"CIM get failed (rc={proc.returncode}): {proc.stderr.strip()}")
            cls._breaker_until = time.monotonic() + 60.0
            return None, f"CIM get failed: {proc.stderr.strip()}"
        except Exception as pe:
            logger.warning(f"CIM get exception: {pe}")
            cls._breaker_until = time.monotonic() + 60.0
            return None, f"CIM get exception: {pe}"

    # ------------------------------------------------------------------
    # set_thermal_policy
    # ------------------------------------------------------------------
    @classmethod
    def _ioctl_set(cls, mode: int) -> Tuple[bool, str]:
        r"""Sets ASUS EC Thermal Policy via direct kernel IOCTL (\\.\ATKACPI\ASLDSRV)."""
        ok, msg = invoke_atkacpi_devs(ASUS_DEVICE_ID_THERMAL_POLICY, int(mode))
        if ok:
            cls._breaker_until = 0.0
            return True, f"EC Thermal Policy -> {mode} (ACPI IOCTL)"
        return False, msg

    @classmethod
    def set_thermal_policy(cls, mode: int) -> Tuple[bool, str]:
        """
        Sets ASUS EC Thermal Policy.
        mode: 0=Balanced, 1=Turbo, 2=Silent (Fan Stop + reduced TDP)
        Returns: (success, message)
        """
        import time
        with cls._lock:
            if time.monotonic() < cls._breaker_until:
                return False, "Circuit breaker active"

            # 1. Primary path: Direct ASUS ACPI IOCTL (lightning fast, no COM/CIM timeouts)
            ok_ioctl, msg_ioctl = cls._ioctl_set(mode)
            if ok_ioctl:
                cls._breaker_until = 0.0
                logger.info(f"EC Thermal Policy set to {mode} via ACPI IOCTL")
                return True, msg_ioctl

            # 2. Secondary path: WMI DEVS
            if not HAS_WIN32COM:
                logger.warning("pywin32 not installed — WMI set skipped.")
                return False, "pywin32 not installed"
            try:
                pythoncom.CoInitialize()
                try:
                    wmi_svc = win32com.client.GetObject(f"winmgmts:{ASUS_WMI_NAMESPACE}")
                    instances = wmi_svc.ExecQuery(f"SELECT * FROM {ASUS_WMI_CLASS}")
                    if instances.Count == 0:
                        logger.warning(f"WMI class {ASUS_WMI_CLASS} not found")
                        return False, "WMI class not found"
                    for inst in instances:
                        in_p = inst.Methods_(ASUS_WMI_METHOD_SET).InParameters.SpawnInstance_()
                        in_p.Properties_.Item("Device_ID").Value = ASUS_DEVICE_ID_THERMAL_POLICY
                        in_p.Properties_.Item("Control_status").Value = mode
                        out_p = inst.ExecMethod_(ASUS_WMI_METHOD_SET, in_p)
                        res_val = None
                        try:
                            res_val = out_p.Properties_.Item("result").Value
                        except Exception:
                            res_val = 1
                        if res_val == 1:
                            cls._breaker_until = 0.0
                            logger.info(f"EC Thermal Policy set to {mode} via WMI DEVS")
                            return True, f"EC Thermal Policy -> {mode}"
                        return False, f"WMI DEVS returned {res_val}"
                    return False, "No WMI instance found"
                except Exception as e:
                    logger.warning(f"WMI set_thermal_policy error: {e} — falling back to CIM")
                    return cls._cim_set(mode)
            finally:
                pythoncom.CoUninitialize()

    @classmethod
    def _cim_set(cls, mode: int) -> Tuple[bool, str]:
        """PowerShell CIM fallback for set_thermal_policy."""
        import time
        try:
            ps_exe = get_system32_exe("powershell.exe")
            cmd = [
                ps_exe, "-NoProfile", "-NonInteractive", "-Command",
                (
                    f"$ErrorActionPreference = 'Stop'; "
                    f"$obj = Get-CimInstance -Namespace '{ASUS_WMI_NAMESPACE}' -ClassName '{ASUS_WMI_CLASS}'; "
                    f"if ($null -eq $obj) {{ throw 'WMI instance not found' }}; "
                    f"$r = Invoke-CimMethod -InputObject $obj -MethodName '{ASUS_WMI_METHOD_SET}' "
                    f"-Arguments @{{Device_ID=[uint32]{ASUS_DEVICE_ID_THERMAL_POLICY}; Control_status=[uint32]{mode}}}; "
                    f"if ([int]$r.result -ne 1) {{ throw \"DEVS returned $($r.result)\" }}; "
                    f"Write-Output 'SUCCESS:1'"
                ),
            ]
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=flags,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode == 0 and "SUCCESS:1" in proc.stdout:
                cls._breaker_until = 0.0
                logger.info(f"EC Thermal Policy set to {mode} via CIM")
                try:
                    from config import config
                    config.asus_thermal_policy = mode
                except Exception:
                    pass
                return True, f"EC Thermal Policy -> {mode} (CIM)"
            logger.warning(f"CIM set failed (rc={proc.returncode}): {proc.stderr.strip()}")
            cls._breaker_until = time.monotonic() + 60.0
            return False, f"CIM set failed: {proc.stderr.strip()}"
        except Exception as pe:
            logger.warning(f"CIM set exception: {pe}")
            cls._breaker_until = time.monotonic() + 60.0
            return False, f"CIM set exception: {pe}"
