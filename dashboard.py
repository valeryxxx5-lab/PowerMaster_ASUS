"""
PowerMaster_ASUS - Main Dashboard GUI
Отображает текущий статус, телеметрию, активный план питания и позволяет быстро переключать режимы.
"""

from __future__ import annotations
import ctypes
from ctypes import wintypes
import logging
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Optional, Callable, Any, Tuple
from dataclasses import dataclass

from config import (
    APP_TITLE,
    APP_VERSION,
    config,
    GUID_HIGH_PERFORMANCE,
    GUID_BALANCED,
    GUID_POWER_SAVER,
)
from windows_energy_saver import WindowsEnergySaver
from i18n import tr, get_lang, get_plan_name

logger = logging.getLogger("PowerMaster.Dashboard")

ERROR_ALREADY_EXISTS = 183
DASHBOARD_MUTEX_NAME = "Local\\PowerMaster_ASUS_Dashboard_Mutex"
_GLOBAL_TELEMETRY_LOCK = threading.RLock()


class DynamicCpuTelemetry:
    """Queries live dynamic CPU frequency using Windows Performance Counters with psutil fallback."""

    def __init__(self):
        self._pdh_query = None
        self._counter_actual = None   # Actual Frequency (MHz) — точный как в Task Manager
        self._counter_perf = None     # % Processor Performance — fallback
        self._base_mhz = 3000.0
        self._init_pdh()

    def _init_pdh(self) -> None:
        try:
            import win32pdh
            if hasattr(win32pdh, 'AddEnglishCounter'):
                self._pdh_query = win32pdh.OpenQuery()
                # Первичный счётчик: Actual Frequency — реальная мгновенная частота (МГц) с Turbo
                try:
                    self._counter_actual = win32pdh.AddEnglishCounter(
                        self._pdh_query, r"\Processor Information(_Total)\Actual Frequency"
                    )
                except Exception:
                    self._counter_actual = None
                # Резервный счётчик: % Processor Performance × base_clock
                try:
                    self._counter_perf = win32pdh.AddEnglishCounter(
                        self._pdh_query, r"\Processor Information(_Total)\% Processor Performance"
                    )
                    c_base = win32pdh.AddEnglishCounter(
                        self._pdh_query, r"\Processor Information(_Total)\Processor Frequency"
                    )
                    win32pdh.CollectQueryData(self._pdh_query)
                    import time
                    time.sleep(0.05)
                    win32pdh.CollectQueryData(self._pdh_query)
                    _, base_val = win32pdh.GetFormattedCounterValue(c_base, win32pdh.PDH_FMT_DOUBLE)
                    if base_val > 0:
                        self._base_mhz = float(base_val)
                    win32pdh.RemoveCounter(c_base)
                except Exception:
                    pass
                win32pdh.CollectQueryData(self._pdh_query)
        except Exception as e:
            logger.debug(f"PDH counter init exception: {e}")
            self.close()

    def get_frequency_ghz(self) -> Optional[float]:
        if self._pdh_query:
            try:
                import win32pdh
                win32pdh.CollectQueryData(self._pdh_query)
                # Первичный: Actual Frequency (МГц) — прямая реальная частота как в Task Manager
                if self._counter_actual:
                    _, actual_mhz = win32pdh.GetFormattedCounterValue(self._counter_actual, win32pdh.PDH_FMT_DOUBLE)
                    if actual_mhz > 0:
                        return actual_mhz / 1000.0
                # Резервный: % Processor Performance × base_clock
                if self._counter_perf:
                    _, perf_val = win32pdh.GetFormattedCounterValue(self._counter_perf, win32pdh.PDH_FMT_DOUBLE)
                    if perf_val > 0:
                        return self._base_mhz * (perf_val / 100.0) / 1000.0
            except Exception as e:
                logger.debug(f"Error reading PDH counter value: {e}")

        # Fallback to psutil
        try:
            import psutil
            cpu_freq = psutil.cpu_freq()
            if cpu_freq and cpu_freq.current:
                return cpu_freq.current / 1000.0
        except Exception:
            pass
        return None

    _temp_cache: Optional[float] = None
    _temp_cache_time: float = 0.0
    _temp_cb_failures: int = 0
    _temp_cb_open_until: float = 0.0

    def get_temperature_c(self) -> Optional[float]:
        now = time.monotonic()
        if now < self._temp_cb_open_until:
            return self._temp_cache
        if self._temp_cache is not None and (now - self._temp_cache_time) < 5.0:
            return self._temp_cache

        found_c = None
        loc = None
        cim = None
        wmi_svc = None
        tz_items = None
        cur_item = None
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                loc = win32com.client.Dispatch("WbemScripting.SWbemLocator")

                # Primary: root\cimv2 Win32_PerfFormattedData_Counters_ThermalZoneInformation (works without admin)
                try:
                    cim = loc.ConnectServer(".", r"root\cimv2")
                    tz_items = cim.ExecQuery(
                        "SELECT Temperature, HighPrecisionTemperature FROM Win32_PerfFormattedData_Counters_ThermalZoneInformation"
                    )
                    for cur_item in tz_items:
                        hp = getattr(cur_item, "HighPrecisionTemperature", None)
                        if hp is not None and hp > 2732:
                            c = (float(hp) - 2732.0) / 10.0
                            if 20.0 <= c <= 115.0:
                                found_c = c
                                break
                        temp = getattr(cur_item, "Temperature", None)
                        if temp is not None and temp > 273:
                            c = float(temp) - 273.15
                            if 20.0 <= c <= 115.0:
                                found_c = c
                                break
                except Exception as e:
                    logger.debug(f"ThermalZoneInformation query exception: {e}")

                # Fallback: root\wmi MSAcpi_ThermalZoneTemperature (requires admin)
                if found_c is None:
                    try:
                        wmi_svc = loc.ConnectServer(".", r"root\wmi")
                        tz_items = wmi_svc.ExecQuery(
                            "SELECT CurrentTemperature FROM MSAcpi_ThermalZoneTemperature"
                        )
                        for cur_item in tz_items:
                            ct = getattr(cur_item, "CurrentTemperature", None)
                            if ct is not None and ct > 2732:
                                c = (float(ct) - 2732.0) / 10.0
                                if 20.0 <= c <= 115.0:
                                    found_c = c
                                    break
                    except Exception as e:
                        logger.debug(f"MSAcpi_ThermalZoneTemperature query exception: {e}")
            finally:
                cur_item = None
                tz_items = None
                wmi_svc = None
                cim = None
                loc = None
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"get_temperature_c exception: {e}")

        if found_c is not None:
            self._temp_cache = found_c
            self._temp_cache_time = now
            self._temp_cb_failures = 0
            return found_c

        self._temp_cb_failures += 1
        if self._temp_cb_failures >= 3:
            self._temp_cb_open_until = now + 60.0
            logger.debug("CPU temperature WMI unsupported; Circuit Breaker opened for 60s")
        return None

    @staticmethod
    def _parse_fan_result(res) -> Optional[int]:
        if res is None or isinstance(res, bool):
            return None
        try:
            raw = None
            if isinstance(res, (int, float)):
                raw = res
            elif hasattr(res, "device_status"):
                raw = res.device_status
            elif hasattr(res, "ReturnValue"):
                raw = res.ReturnValue
            elif hasattr(res, "Properties_"):
                try:
                    raw = res.Properties_("device_status").Value
                except Exception:
                    try:
                        raw = res.Properties_("ReturnValue").Value
                    except Exception:
                        pass
            elif isinstance(res, (tuple, list)) and len(res) > 0:
                raw = res[0]
            else:
                raw = res

            if raw is None or isinstance(raw, bool):
                return None

            val = int(raw)
            if val == 0x00010019:
                return None
            if val < 0 or val == 65535:
                return None

            rpm = val & 0xFFFF
            if rpm == 65535:
                return None
            if 0 < rpm < 100:
                rpm = rpm * 100
            return rpm
        except Exception:
            return None

    def get_fan_rpm(self) -> Optional[int]:
        # Fallback to ACPI WMI
        found_rpm = None
        loc = None
        wmi_svc = None
        asus_items = None
        item = None
        in_params = None
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                loc = win32com.client.Dispatch("WbemScripting.SWbemLocator")
                wmi_svc = loc.ConnectServer(".", r"root\wmi")
                asus_items = wmi_svc.ExecQuery("SELECT * FROM AsusAtkWmi_WMNB")
                for item in asus_items:
                    # 0x00110013 is typically CPU Fan RPM on ASUS
                    res = None
                    try:
                        res = item.DSTS(0x00110013)
                    except Exception:
                        pass
                    if res is None:
                        try:
                            in_params = item.Methods_("DSTS").InParameters.SpawnInstance_()
                            in_params.Device_ID = 0x00110013
                            res = item.ExecMethod_("DSTS", in_params)
                        except Exception:
                            pass
                    rpm = self._parse_fan_result(res)
                    if rpm is not None:
                        found_rpm = rpm
                        break
            finally:
                res = None
                in_params = None
                item = None
                asus_items = None
                wmi_svc = None
                loc = None
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"ACPI WMI CPU fan RPM error: {e}")
        return found_rpm
        return None

    def close(self) -> None:
        if self._pdh_query:
            try:
                import win32pdh
                win32pdh.CloseQuery(self._pdh_query)
            except Exception:
                pass
            self._pdh_query = None
            self._counter_perf = None


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class _NvmlMemoryV2(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint),
        ("total", ctypes.c_ulonglong),
        ("reserved", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class GpuTelemetry:
    """Queries NVIDIA GPU telemetry via NVML and WMI fallback."""

    NVML_TEMPERATURE_GPU = 0
    NVML_CLOCK_GRAPHICS = 0

    _nvml = None
    _handle = None
    _initialized = False

    def __init__(self):
        self._init_nvml()

    def _init_nvml(self):
        with _GLOBAL_TELEMETRY_LOCK:
            if GpuTelemetry._initialized and GpuTelemetry._nvml is not None:
                self._nvml = GpuTelemetry._nvml
                self._handle = GpuTelemetry._handle
                self._initialized = True
                return
            try:
                lib = ctypes.WinDLL("nvml.dll")
                lib.nvmlInit_v2.argtypes = []
                lib.nvmlInit_v2.restype = ctypes.c_int
                res = lib.nvmlInit_v2()
                if res == 0: # NVML_SUCCESS
                    lib.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
                    lib.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
                    handle = ctypes.c_void_p()
                    res_handle = lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle))
                    if res_handle == 0:
                        lib.nvmlDeviceGetUtilizationRates.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NvmlUtilization)]
                        lib.nvmlDeviceGetUtilizationRates.restype = ctypes.c_int

                        lib.nvmlDeviceGetClockInfo.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
                        lib.nvmlDeviceGetClockInfo.restype = ctypes.c_int

                        lib.nvmlDeviceGetTemperature.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
                        lib.nvmlDeviceGetTemperature.restype = ctypes.c_int

                        if hasattr(lib, "nvmlDeviceGetMemoryInfo"):
                            lib.nvmlDeviceGetMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NvmlMemory)]
                            lib.nvmlDeviceGetMemoryInfo.restype = ctypes.c_int

                        if hasattr(lib, "nvmlDeviceGetMemoryInfo_v2"):
                            lib.nvmlDeviceGetMemoryInfo_v2.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NvmlMemoryV2)]
                            lib.nvmlDeviceGetMemoryInfo_v2.restype = ctypes.c_int

                        GpuTelemetry._nvml = lib
                        GpuTelemetry._handle = handle
                        GpuTelemetry._initialized = True
                        self._nvml = lib
                        self._handle = handle
                        self._initialized = True
                    else:
                        try:
                            if hasattr(lib, "nvmlShutdown"):
                                lib.nvmlShutdown()
                        except Exception:
                            pass
            except Exception as e:
                logger.debug(f"NVML init failed: {e}")

    def get_utilization_pct(self) -> Optional[int]:
        with _GLOBAL_TELEMETRY_LOCK:
            if not self._initialized:
                return None
            try:
                util = _NvmlUtilization()
                res = self._nvml.nvmlDeviceGetUtilizationRates(self._handle, ctypes.byref(util))
                if res == 0:
                    return int(util.gpu)
            except Exception:
                pass
            return None

    def get_clock_mhz(self) -> Optional[int]:
        with _GLOBAL_TELEMETRY_LOCK:
            if not self._initialized:
                return None
            try:
                clock = ctypes.c_uint()
                res = self._nvml.nvmlDeviceGetClockInfo(self._handle, self.NVML_CLOCK_GRAPHICS, ctypes.byref(clock))
                if res == 0:
                    return int(clock.value)
            except Exception:
                pass
            return None

    def get_temperature_c(self) -> Optional[int]:
        with _GLOBAL_TELEMETRY_LOCK:
            if not self._initialized:
                return None
            try:
                temp = ctypes.c_uint()
                res = self._nvml.nvmlDeviceGetTemperature(self._handle, self.NVML_TEMPERATURE_GPU, ctypes.byref(temp))
                if res == 0:
                    return int(temp.value)
            except Exception:
                pass
            return None

    def get_memory_info(self) -> Optional[Tuple[float, float, float]]:
        with _GLOBAL_TELEMETRY_LOCK:
            if not self._initialized or self._nvml is None or self._handle is None:
                return None
            # Prefer NVML v2: excludes hardware/driver reserved VRAM to match Windows Task Manager.
            if hasattr(self._nvml, "nvmlDeviceGetMemoryInfo_v2"):
                try:
                    mem2 = _NvmlMemoryV2()
                    mem2.version = ctypes.sizeof(_NvmlMemoryV2) | (2 << 24)
                    res2 = self._nvml.nvmlDeviceGetMemoryInfo_v2(self._handle, ctypes.byref(mem2))
                    if res2 == 0 and mem2.total > 0:
                        used_gb = mem2.used / (1024 ** 3)
                        total_gb = mem2.total / (1024 ** 3)
                        pct = (mem2.used / mem2.total) * 100.0
                        return (used_gb, total_gb, pct)
                except Exception:
                    pass
            # Fallback to NVML v1 for older drivers.
            try:
                if not hasattr(self._nvml, "nvmlDeviceGetMemoryInfo"):
                    return None
                mem = _NvmlMemory()
                res = self._nvml.nvmlDeviceGetMemoryInfo(self._handle, ctypes.byref(mem))
                if res == 0 and mem.total > 0:
                    used_gb = mem.used / (1024 ** 3)
                    total_gb = mem.total / (1024 ** 3)
                    pct = (mem.used / mem.total) * 100.0
                    return (used_gb, total_gb, pct)
            except Exception:
                pass
            return None

    def get_fan_rpm(self) -> Optional[int]:
        # Try ASUS WMI for GPU Fan (0x00110014)
        found_gpu_rpm = None
        loc = None
        wmi_svc = None
        asus_items = None
        item = None
        in_params = None
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                loc = win32com.client.Dispatch("WbemScripting.SWbemLocator")
                wmi_svc = loc.ConnectServer(".", r"root\wmi")
                asus_items = wmi_svc.ExecQuery("SELECT * FROM AsusAtkWmi_WMNB")
                for item in asus_items:
                    # 0x00110014 is typically GPU Fan RPM on ASUS
                    res = None
                    try:
                        res = item.DSTS(0x00110014)
                    except Exception:
                        pass
                    if res is None:
                        try:
                            in_params = item.Methods_("DSTS").InParameters.SpawnInstance_()
                            in_params.Device_ID = 0x00110014
                            res = item.ExecMethod_("DSTS", in_params)
                        except Exception:
                            pass
                    rpm = DynamicCpuTelemetry._parse_fan_result(res)
                    if rpm is not None:
                        found_gpu_rpm = rpm
                        break
            finally:
                res = None
                in_params = None
                item = None
                asus_items = None
                wmi_svc = None
                loc = None
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"ACPI WMI GPU fan RPM error: {e}")

        if found_gpu_rpm is not None:
            return found_gpu_rpm

        # Fallback to NVML
        if not self._initialized:
            return None
        try:
            fan_speed = ctypes.c_uint()
            res = self._nvml.nvmlDeviceGetFanSpeed(self._handle, ctypes.byref(fan_speed))
            if res == 0:
                return int(fan_speed.value)
        except Exception:
            pass
        return None

    def close(self) -> None:
        with _GLOBAL_TELEMETRY_LOCK:
            if GpuTelemetry._initialized and GpuTelemetry._nvml is not None:
                try:
                    if hasattr(GpuTelemetry._nvml, "nvmlShutdown"):
                        GpuTelemetry._nvml.nvmlShutdown()
                except Exception as e:
                    logger.debug(f"nvmlShutdown error: {e}")
            GpuTelemetry._initialized = False
            GpuTelemetry._handle = None
            GpuTelemetry._nvml = None
            self._initialized = False
            self._handle = None
            self._nvml = None


# UI Themes and Scales Configuration for Dashboard (Accessibility & Visual Enhancement)
THEMES = {
    "cyber_dark": {
        "name": "TUF Cyber Dark",
        "bg_main": "#1e1e2e",
        "bg_card": "#2b2b3b",
        "bg_card_inner": "#252535",
        "fg_main": "#cdd6f4",
        "fg_muted": "#a6adc8",
        "telemetry_val_fg": "#FDF6E2",
        "border": "#45475a",
        "accent": "#ff9f1c",
        "btn_bg": "#313244",
        "btn_active": "#45475a",
        "btn_fg": "#cdd6f4",
        "btn_accent_bg": "#89b4fa",
        "btn_accent_fg": "#1e1e2e",
        "turbo_fg": "#f38ba8",
        "balance_fg": "#89b4fa",
        "eco_fg": "#a6e3a1",
        "warn_fg": "#f9e2af",
        "admin_ok": "#a6e3a1",
        "admin_bad": "#f38ba8",
    },
    "clean_minimalist": {
        "name": "Clean Minimalist",
        "bg_main": "#1e2022",
        "bg_card": "#2a2c31",
        "bg_card_inner": "#32353c",
        "fg_main": "#f8fafc",
        "fg_muted": "#94a3b8",
        "telemetry_val_fg": "#F4EFEA",
        "border": "#3f444e",
        "accent": "#388bfd",
        "btn_bg": "#373a40",
        "btn_active": "#4a4e56",
        "btn_fg": "#f8fafc",
        "btn_accent_bg": "#388bfd",
        "btn_accent_fg": "#ffffff",
        "turbo_fg": "#f87171",
        "balance_fg": "#60a5fa",
        "eco_fg": "#34d399",
        "warn_fg": "#fbbf24",
        "admin_ok": "#34d399",
        "admin_bad": "#f87171",
    },
    "oled_contrast": {
        "name": "High-Contrast OLED",
        "bg_main": "#000000",
        "bg_card": "#0c0c0c",
        "bg_card_inner": "#161616",
        "fg_main": "#ffffff",
        "fg_muted": "#00ffff",
        "telemetry_val_fg": "#FFF8E7",
        "border": "#00ffff",
        "accent": "#00ffff",
        "btn_bg": "#1c1c1c",
        "btn_active": "#333333",
        "btn_fg": "#ffffff",
        "btn_accent_bg": "#00ffff",
        "btn_accent_fg": "#000000",
        "turbo_fg": "#ff3344",
        "balance_fg": "#00bfff",
        "eco_fg": "#00ff66",
        "warn_fg": "#ffff00",
        "admin_ok": "#00ff66",
        "admin_bad": "#ff3344",
    },
    "light": {
        "name": "Light Modern",
        "bg_main": "#f4f5f7",
        "bg_card": "#ffffff",
        "bg_card_inner": "#e9ebf0",
        "fg_main": "#1e293b",
        "fg_muted": "#475569",
        "telemetry_val_fg": "#0f172a",
        "border": "#cbd5e1",
        "accent": "#0284c7",
        "btn_bg": "#e2e8f0",
        "btn_active": "#cbd5e1",
        "btn_fg": "#0f172a",
        "btn_accent_bg": "#0284c7",
        "btn_accent_fg": "#ffffff",
        "turbo_fg": "#dc2626",
        "balance_fg": "#2563eb",
        "eco_fg": "#16a34a",
        "warn_fg": "#d97706",
        "admin_ok": "#16a34a",
        "admin_bad": "#dc2626",
    },
}

SCALES = {
    1.0: {
        "name": "100%",
        "font_base": ("Segoe UI", 10),
        "font_base_bold": ("Segoe UI", 10, "bold"),
        "font_card_header": ("Segoe UI", 11, "bold"),
        "font_header": ("Segoe UI", 12, "bold"),
        "font_mode": ("Segoe UI", 14, "bold"),
        "font_telemetry_val": ("Segoe UI", 11, "bold"),
        "font_btn": ("Segoe UI", 10),
        "font_btn_bold": ("Segoe UI", 10, "bold"),
        "win_w": 620,
        "win_h": 700,
    },
    1.25: {
        "name": "125%",
        "font_base": ("Segoe UI", 12),
        "font_base_bold": ("Segoe UI", 12, "bold"),
        "font_card_header": ("Segoe UI", 13, "bold"),
        "font_header": ("Segoe UI", 14, "bold"),
        "font_mode": ("Segoe UI", 17, "bold"),
        "font_telemetry_val": ("Segoe UI", 13, "bold"),
        "font_btn": ("Segoe UI", 11),
        "font_btn_bold": ("Segoe UI", 11, "bold"),
        "win_w": 730,
        "win_h": 770,
    },
    1.5: {
        "name": "150%",
        "font_base": ("Segoe UI", 14),
        "font_base_bold": ("Segoe UI", 14, "bold"),
        "font_card_header": ("Segoe UI", 15, "bold"),
        "font_header": ("Segoe UI", 17, "bold"),
        "font_mode": ("Segoe UI", 21, "bold"),
        "font_telemetry_val": ("Segoe UI", 15, "bold"),
        "font_btn": ("Segoe UI", 12),
        "font_btn_bold": ("Segoe UI", 12, "bold"),
        "win_w": 840,
        "win_h": 850,
    },
}


_init_ready_event = threading.Event()
_prewarm_thread = None


@dataclass
class TelemetrySnapshot:
    cpu_pct: float = 0.0
    cpu_freq_ghz: Optional[float] = None
    cpu_temp_c: Optional[float] = None
    gpu_pct: Optional[int] = None
    gpu_clock_mhz: Optional[int] = None
    gpu_temp_c: Optional[int] = None
    vram_used_gb: Optional[float] = None
    vram_total_gb: Optional[float] = None
    vram_pct: Optional[float] = None
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    ram_pct: float = 0.0
    battery_plugged: bool = False
    battery_pct: int = 0
    battery_limit: Any = None
    timestamp: float = 0.0


class TelemetryWorkerThread(threading.Thread):
    """
    Dedicated asynchronous hardware telemetry worker.
    Decouples all blocking WMI/NVML/WinIO/psutil calls from the Tkinter GUI thread.
    Controlled by an active_event: when the dashboard is hidden in tray, active_event is cleared
    and the worker pauses, preventing NVML from polling and waking discrete GPU from D3Cold.
    """

    def __init__(self, collect_callback: Callable[[], TelemetrySnapshot], active_event: threading.Event, stop_event: threading.Event):
        super().__init__(name="TelemetryWorkerThread", daemon=True)
        self.collect_callback = collect_callback
        self.active_event = active_event
        self.stop_event = stop_event
        self._lock = threading.Lock()
        self._snapshot = TelemetrySnapshot()
        self.has_polled = False

    def get_snapshot(self) -> TelemetrySnapshot:
        with self._lock:
            return self._snapshot

    def set_snapshot(self, snap: TelemetrySnapshot) -> None:
        with self._lock:
            self._snapshot = snap

    def run(self):
        logger.info("TelemetryWorkerThread started.")
        while not self.stop_event.is_set():
            # Wait while dashboard is hidden (paused)
            if not self.active_event.wait(timeout=0.5):
                continue
            if self.stop_event.is_set():
                break

            try:
                new_snapshot = self.collect_callback()
                with self._lock:
                    self._snapshot = new_snapshot
                self.has_polled = True
            except Exception as e:
                logger.debug(f"TelemetryWorkerThread poll error: {e}")

            self.stop_event.wait(timeout=1.5)

        logger.info("TelemetryWorkerThread stopped.")


class DashboardWindow:
    _instance: Optional["DashboardWindow"] = None

    def __init__(
        self,
        tray_app=None,
        config_obj=None,
        watcher=None,
        on_close: Optional[Callable[[], None]] = None,
        is_standalone: bool = False,
        cpu_telemetry: Optional[DynamicCpuTelemetry] = None,
        gpu_telemetry: Optional[GpuTelemetry] = None,
        initially_hidden: bool = False,
    ):
        if DashboardWindow._instance is not None and DashboardWindow._instance != self:
            prev = DashboardWindow._instance
            DashboardWindow._instance = None
            try:
                if getattr(prev, "root", None) is not None:
                    try:
                        prev.root.after(0, prev._on_close)
                    except Exception:
                        try:
                            prev.root.quit()
                        except Exception:
                            pass
                else:
                    prev._on_close()
            except Exception:
                pass

        self.tray_app = tray_app
        if config_obj is None:
            from config import config as default_config
            self.config = default_config
        else:
            self.config = config_obj
        self.watcher = watcher
        self.on_close_callback = on_close
        self.is_standalone = is_standalone
        self.initially_hidden = initially_hidden
        self.telemetry_timer = None
        self.cpu_telemetry = cpu_telemetry if cpu_telemetry is not None else DynamicCpuTelemetry()
        if gpu_telemetry is not None:
            self.gpu_telemetry = gpu_telemetry
        elif initially_hidden:
            # Откладываем nvmlInit_v2 до первого показа Dashboard (сохраняет Deep Idle / D3Cold)
            self.gpu_telemetry = None
        else:
            self.gpu_telemetry = GpuTelemetry()
        self._telemetry_lock = threading.Lock()
        self._telemetry_active_event = threading.Event()
        self._telemetry_stop_event = threading.Event()
        if not initially_hidden:
            self._telemetry_active_event.set()
        self._telemetry_worker = TelemetryWorkerThread(
            self._collect_inline_snapshot,
            self._telemetry_active_event,
            self._telemetry_stop_event,
        )

        self.current_theme = str(getattr(self.config, "ui_theme", "cyber_dark"))
        if self.current_theme not in THEMES:
            self.current_theme = "cyber_dark"

        try:
            self.current_scale = float(getattr(self.config, "ui_scale", 1.0))
        except (ValueError, TypeError):
            self.current_scale = 1.0
        if self.current_scale not in SCALES:
            self.current_scale = 1.0

        s = SCALES[self.current_scale]
        t = THEMES[self.current_theme]

        root_win = getattr(tk, "_default_root", None)
        if not is_standalone and root_win is not None:
            try:
                if root_win.winfo_exists():
                    self.root = tk.Toplevel(master=root_win)
                else:
                    self.root = tk.Tk()
            except Exception:
                self.root = tk.Tk()
        else:
            self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(f"{APP_TITLE} v{APP_VERSION} - {tr('dashboard_title', cfg_obj=self.config)}")
        self.root.geometry(f"{s['win_w']}x{s['win_h']}")
        self.root.resizable(False, False)
        self.root.configure(bg=t["bg_main"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_delete)

        # Style
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")

        self._build_ui()
        self._apply_theme_and_styles()
        self._center_window(s["win_w"], s["win_h"])

        if initially_hidden:
            try:
                self.root.withdraw()
            except Exception:
                pass
        else:
            try:
                self.root.deiconify()
            except Exception:
                pass
            self._start_telemetry_loop()

        # Mark thread id on root for safe cross-thread apartment dispatch
        try:
            self.root._gui_thread_id = threading.get_ident()
        except Exception:
            pass
        DashboardWindow._instance = self
        _init_ready_event.set()

    def _center_window(self, width: int, height: int):
        self.root.update_idletasks()
        try:
            req_w = self.root.winfo_reqwidth()
            req_h = self.root.winfo_reqheight()
        except Exception:
            req_w = 0
            req_h = 0
        actual_w = max(width, req_w)
        actual_h = max(height, req_h)
        try:
            scr_w = self.root.winfo_screenwidth()
            scr_h = self.root.winfo_screenheight()
        except tk.TclError:
            return
        x = max(0, (scr_w // 2) - (actual_w // 2))
        y = max(0, (scr_h // 2) - (actual_h // 2))
        self.root.geometry(f"{actual_w}x{actual_h}+{x}+{y}")

    def _ensure_gpu_telemetry(self):
        if getattr(self, "gpu_telemetry", None) is None:
            try:
                self.gpu_telemetry = GpuTelemetry()
            except Exception as e:
                logger.debug(f"Deferred GpuTelemetry init failed: {e}")

    def lift_to_front(self):
        self._ensure_gpu_telemetry()
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(100, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        except Exception:
            pass
        if hasattr(self, "_telemetry_active_event"):
            self._telemetry_active_event.set()
        self._update_ui_state()
        self._start_telemetry_loop()

    def _is_hidden(self) -> bool:
        try:
            if hasattr(self, "root") and self.root is not None and hasattr(self.root, "state"):
                st = self.root.state()
                if isinstance(st, str) and st == "withdrawn":
                    return True
        except Exception:
            pass
        return False

    def hide_window(self):
        logger.info("Withdrawing dashboard window to tray (fast cache kept)")
        if hasattr(self, "_telemetry_active_event"):
            self._telemetry_active_event.clear()
        if getattr(self, "telemetry_timer", None):
            try:
                self.root.after_cancel(self.telemetry_timer)
            except Exception:
                pass
            self.telemetry_timer = None
        try:
            self.root.withdraw()
        except Exception:
            pass
        if self.on_close_callback:
            try:
                self.on_close_callback()
            except Exception as e:
                logger.debug(f"Error in dashboard on_close_callback: {e}")

    def _on_window_delete(self):
        if not self.is_standalone:
            self.hide_window()
        else:
            self._on_close()

    def _on_close(self):
        logger.info("Closing Dashboard window")
        if hasattr(self, "_telemetry_stop_event"):
            self._telemetry_stop_event.set()
        if hasattr(self, "_telemetry_active_event"):
            self._telemetry_active_event.set()
        if hasattr(self, "_telemetry_worker") and self._telemetry_worker.is_alive():
            try:
                self._telemetry_worker.join(timeout=0.2)
            except Exception:
                pass
        if getattr(self, "telemetry_timer", None):
            try:
                self.root.after_cancel(self.telemetry_timer)
            except Exception:
                pass
            self.telemetry_timer = None
        if getattr(self, "cpu_telemetry", None):
            try:
                self.cpu_telemetry.close()
            except Exception:
                pass
        if getattr(self, "gpu_telemetry", None):
            try:
                self.gpu_telemetry.close()
            except Exception:
                pass
        if self.on_close_callback:
            try:
                self.on_close_callback()
            except Exception as e:
                logger.error(f"Error in dashboard on_close_callback: {e}")
        try:
            if hasattr(self, "root") and self.root:
                if isinstance(self.root, tk.Tk):
                    try:
                        self.root.quit()
                    except Exception:
                        pass
                try:
                    self.root.destroy()
                except Exception:
                    pass
        except Exception:
            pass
        if DashboardWindow._instance is self:
            DashboardWindow._instance = None
        if self.is_standalone:
            sys.exit(0)

    def set_theme(self, theme_key: str):
        if theme_key not in THEMES:
            return
        self.current_theme = theme_key
        try:
            self.config.ui_theme = theme_key
        except Exception:
            pass
        self._apply_theme_and_styles()
        self._update_ui_state()

    def set_scale(self, scale_val: float):
        if scale_val not in SCALES:
            return
        self.current_scale = scale_val
        try:
            self.config.ui_scale = scale_val
        except Exception:
            pass
        self._apply_theme_and_styles()
        s = SCALES[self.current_scale]
        self._center_window(s["win_w"], s["win_h"])
        self._update_ui_state()

    def reload_language(self) -> None:
        """Dynamically updates all Dashboard static and dynamic labels to the current language."""
        try:
            lang = get_lang(self.config)
            self.root.title(f"{APP_TITLE} v{APP_VERSION} - {tr('dashboard_title', lang=lang)}")

            if hasattr(self, "btn_settings") and self.btn_settings:
                self.btn_settings.configure(text=tr("btn_settings", lang=lang))
            if hasattr(self, "btn_resume_auto") and self.btn_resume_auto:
                self.btn_resume_auto.configure(text=tr("btn_resume_auto_footer", lang=lang))
            if hasattr(self, "btn_resume_auto_inline") and self.btn_resume_auto_inline:
                self.btn_resume_auto_inline.configure(text=tr("btn_resume_auto_inline", lang=lang))
            if hasattr(self, "btn_hide") and self.btn_hide:
                key = "btn_close" if getattr(self, "is_standalone", False) else "btn_minimize"
                self.btn_hide.configure(text=tr(key, lang=lang))

            if hasattr(self, "theme_label_widget") and self.theme_label_widget:
                self.theme_label_widget.configure(text=tr("theme_label", lang=lang))
            if hasattr(self, "scale_label_widget") and self.scale_label_widget:
                self.scale_label_widget.configure(text=tr("scale_label", lang=lang))
            if hasattr(self, "mode_card_title_lbl") and self.mode_card_title_lbl:
                self.mode_card_title_lbl.configure(text=tr("current_mode", lang=lang))
            if hasattr(self, "quick_switch_title_lbl") and self.quick_switch_title_lbl:
                self.quick_switch_title_lbl.configure(text=tr("quick_switch", lang=lang))

            if hasattr(self, "btn_turbo") and self.btn_turbo:
                self.btn_turbo.configure(text=tr("btn_turbo", lang=lang))
            if hasattr(self, "btn_balance") and self.btn_balance:
                self.btn_balance.configure(text=tr("btn_balanced", lang=lang))
            if hasattr(self, "btn_eco") and self.btn_eco:
                self.btn_eco.configure(text=tr("btn_eco", lang=lang))

            if hasattr(self, "telemetry_title_lbl") and self.telemetry_title_lbl:
                self.telemetry_title_lbl.configure(text=tr("telemetry_title", lang=lang))
            if hasattr(self, "cpu_card_title_lbl") and self.cpu_card_title_lbl:
                self.cpu_card_title_lbl.configure(text=tr("cpu_title", lang=lang))
            if hasattr(self, "gpu_card_title_lbl") and self.gpu_card_title_lbl:
                self.gpu_card_title_lbl.configure(text=tr("gpu_title", lang=lang))

            for w in (getattr(self, "cpu_util_lbl_title", None), getattr(self, "gpu_util_lbl_title", None)):
                if w:
                    w.configure(text=tr("utilization", lang=lang))
            for w in (getattr(self, "cpu_freq_lbl_title", None), getattr(self, "gpu_freq_lbl_title", None)):
                if w:
                    w.configure(text=tr("frequency", lang=lang))
            for w in (getattr(self, "cpu_temp_lbl_title", None), getattr(self, "gpu_temp_lbl_title", None)):
                if w:
                    w.configure(text=tr("temperature", lang=lang))

            if hasattr(self, "fan_lbl") and self.fan_lbl:
                self.fan_lbl.configure(text=f"{tr('lbl_profile_prefix', lang=lang)} --")

            self._update_ui_state()
            self._update_battery_label()
            if not self._is_hidden():
                self._poll_telemetry()
        except Exception as e:
            logger.error(f"Error reloading dashboard language: {e}")

    def _apply_theme_and_styles(self):
        t = THEMES[self.current_theme]
        s = SCALES[self.current_scale]

        try:
            self.root.configure(bg=t["bg_main"])
        except Exception:
            pass

        self.style.configure("TFrame", background=t["bg_main"])
        self.style.configure("Card.TFrame", background=t["bg_card"], relief="flat")
        self.style.configure("SubCard.TFrame", background=t.get("bg_card_inner", t["bg_card"]), relief="flat")
        self.style.configure("TLabel", background=t["bg_main"], foreground=t["fg_main"], font=s["font_base"])
        self.style.configure("Card.TLabel", background=t["bg_card"], foreground=t["fg_main"], font=s["font_base"])
        self.style.configure("SubCard.TLabel", background=t.get("bg_card_inner", t["bg_card"]), foreground=t["fg_main"], font=s["font_base"])
        self.style.configure("SubCardHeader.TLabel", background=t.get("bg_card_inner", t["bg_card"]), foreground=t["fg_main"], font=s["font_card_header"])
        self.style.configure("CardHeader.TLabel", background=t["bg_card"], foreground=t["fg_main"], font=s["font_card_header"])
        self.style.configure("CardStatic.TLabel", background=t.get("bg_card_inner", t["bg_card"]), foreground=t.get("fg_muted", "#888888"), font=s["font_base"])
        val_fg = t.get("telemetry_val_fg", "#FFF8E7")
        self.style.configure("CardVal.TLabel", background=t.get("bg_card_inner", t["bg_card"]), foreground=val_fg, font=s["font_telemetry_val"])
        self.style.configure("TButton", background=t["btn_bg"], foreground=t["btn_fg"], font=s["font_btn"], borderwidth=0, padding=4)
        self.style.map("TButton", background=[("active", t["btn_active"])])
        self.style.configure("Accent.TButton", background=t["btn_accent_bg"], foreground=t["btn_accent_fg"], font=s["font_btn_bold"], borderwidth=0, padding=4)
        self.style.map("Accent.TButton", background=[("active", t["btn_active"])])
        self.style.configure("Danger.TButton", background=t["turbo_fg"], foreground="#1e1e2e", font=s["font_btn_bold"], borderwidth=0, padding=4)
        self.style.map("Danger.TButton", background=[("active", "#fca311")])

        if hasattr(self, 'theme_btns'):
            for k, btn in self.theme_btns.items():
                try:
                    btn.configure(style="Accent.TButton" if self.current_theme == k else "TButton")
                except Exception:
                    pass

        if hasattr(self, 'scale_btns'):
            for v, btn in self.scale_btns.items():
                try:
                    btn.configure(style="Accent.TButton" if self.current_scale == v else "TButton")
                except Exception:
                    pass

        if hasattr(self, 'admin_lbl'):
            try:
                import ctypes
                is_adm = ctypes.windll.shell32.IsUserAnAdmin() != 0
            except Exception:
                is_adm = False
            try:
                self.admin_lbl.config(bg=t["bg_main"], fg=(t["admin_ok"] if is_adm else t["admin_bad"]), font=s["font_base_bold"])
            except Exception:
                pass

        if hasattr(self, 'header_status_lbl'):
            try:
                self.header_status_lbl.config(bg=t["bg_main"], fg=t["fg_main"], font=s["font_base"])
            except Exception:
                pass

        if hasattr(self, 'active_mode_lbl'):
            try:
                self.active_mode_lbl.config(font=s["font_mode"])
            except Exception:
                pass

        for lbl_name in ('cpu_pct_lbl', 'cpu_freq_lbl', 'cpu_temp_lbl', 'cpu_fan_lbl', 'gpu_pct_lbl', 'gpu_freq_lbl', 'gpu_temp_lbl', 'gpu_fan_lbl', 'ram_lbl', 'vram_lbl', 'battery_lbl', 'fan_lbl'):
            lbl = getattr(self, lbl_name, None)
            if lbl:
                try:
                    lbl.config(font=s["font_telemetry_val"])
                except Exception:
                    pass

        try:
            self._update_toggles_ui()
        except Exception:
            pass

    def _build_ui(self):
        s = SCALES[self.current_scale]
        t = THEMES[self.current_theme]

        main_frame = ttk.Frame(self.root, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Footer Actions (Packed FIRST to guarantee permanent visibility at bottom across all DPI scales) ---
        footer_frame = ttk.Frame(main_frame)
        footer_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=(8, 0))

        self.btn_settings = ttk.Button(footer_frame, text=tr("btn_settings", cfg_obj=self.config), command=self._open_settings)
        self.btn_settings.pack(side=tk.LEFT)

        self.btn_resume_auto = ttk.Button(footer_frame, text=tr("btn_resume_auto_footer", cfg_obj=self.config), command=self._resume_auto)
        self.btn_resume_auto.pack(side=tk.LEFT, padx=10)

        close_btn_text = tr("btn_close" if self.is_standalone else "btn_minimize", cfg_obj=self.config)
        self.btn_hide = ttk.Button(footer_frame, text=close_btn_text, command=self._on_window_delete)
        self.btn_hide.pack(side=tk.RIGHT)

        # --- Header ---
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        title_lbl = ttk.Label(header_frame, text=f"{APP_TITLE} v{APP_VERSION}", style="Header.TLabel")
        title_lbl.pack(side=tk.LEFT)

        try:
            import ctypes
            is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            is_admin = False

        admin_text = "[Admin]" if is_admin else "[User]"
        admin_color = t["admin_ok"] if is_admin else t["admin_bad"]
        self.admin_lbl = tk.Label(header_frame, text=admin_text, bg=t["bg_main"], fg=admin_color, font=s["font_base_bold"])
        self.admin_lbl.pack(side=tk.LEFT, padx=10)

        self.header_status_lbl = tk.Label(header_frame, text="", bg=t["bg_main"], fg=t["fg_main"], font=s["font_base"])
        self.header_status_lbl.pack(side=tk.LEFT, padx=5)

        # --- Accessibility & Visual Customization Toolbar ---
        toolbar = ttk.Frame(main_frame, style="Card.TFrame", padding=6)
        toolbar.pack(fill=tk.X, pady=(0, 10))

        # Row 1: Themes
        theme_frame = ttk.Frame(toolbar, style="Card.TFrame")
        theme_frame.pack(fill=tk.X, pady=(0, 4))
        self.theme_label_widget = ttk.Label(theme_frame, text=tr("theme_label", cfg_obj=self.config), style="Card.TLabel")
        self.theme_label_widget.pack(side=tk.LEFT, padx=(2, 4))
        self.theme_btns = {}
        for t_key, t_name in [("cyber_dark", "TUF Cyber"), ("clean_minimalist", "Minimalist"), ("oled_contrast", "OLED Contrast")]:
            btn = ttk.Button(
                theme_frame,
                text=t_name,
                style="Accent.TButton" if self.current_theme == t_key else "TButton",
                command=lambda k=t_key: self.set_theme(k),
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.theme_btns[t_key] = btn

        # Row 2: Scales
        scale_frame = ttk.Frame(toolbar, style="Card.TFrame")
        scale_frame.pack(fill=tk.X, pady=(2, 0))
        self.scale_label_widget = ttk.Label(scale_frame, text=tr("scale_label", cfg_obj=self.config), style="Card.TLabel")
        self.scale_label_widget.pack(side=tk.LEFT, padx=(2, 4))
        self.scale_btns = {}
        for s_val, s_name in [(1.0, "100%"), (1.25, "125%"), (1.5, "150%")]:
            btn = ttk.Button(
                scale_frame,
                text=s_name,
                style="Accent.TButton" if self.current_scale == s_val else "TButton",
                command=lambda v=s_val: self.set_scale(v),
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.scale_btns[s_val] = btn

        # --- Active Power Mode Card ---
        mode_card = ttk.Frame(main_frame, style="Card.TFrame", padding=10)
        mode_card.pack(fill=tk.X, pady=(0, 10))

        self.mode_card_title_lbl = ttk.Label(mode_card, text=tr("current_mode", cfg_obj=self.config), style="CardHeader.TLabel")
        self.mode_card_title_lbl.pack(anchor=tk.W, pady=(0, 4))

        mode_content = ttk.Frame(mode_card, style="Card.TFrame")
        mode_content.pack(fill=tk.X)

        # Left column: Mode Label + Status Row (with inline resume button)
        mode_left = ttk.Frame(mode_content, style="Card.TFrame")
        mode_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.active_mode_lbl = ttk.Label(mode_left, text="...", style="Card.TLabel", font=s["font_mode"])
        self.active_mode_lbl.pack(anchor=tk.W, pady=(0, 4))

        status_row = ttk.Frame(mode_left, style="Card.TFrame")
        status_row.pack(anchor=tk.W, fill=tk.X)

        self.auto_status_lbl = ttk.Label(status_row, text=tr("fsm_auto_managed", cfg_obj=self.config), style="Card.TLabel", foreground=t["eco_fg"])
        self.auto_status_lbl.pack(side=tk.LEFT)

        self.btn_resume_auto_inline = ttk.Button(
            status_row,
            text=tr("btn_resume_auto_inline", cfg_obj=self.config),
            style="Accent.TButton",
            command=self._resume_auto,
        )

        # Right column: Vertical toggle badges stack
        self.toggles_frame = ttk.Frame(mode_content, style="Card.TFrame")
        self.toggles_frame.pack(side=tk.RIGHT, anchor=tk.E, padx=(10, 0))

        # Windows Energy Saver Toggle
        self.btn_energy_saver_toggle = tk.Button(
            self.toggles_frame,
            text=tr("energy_saver_off", cfg_obj=self.config),
            command=self._on_windows_energy_saver_toggled,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=10,
            pady=5,
        )
        self.btn_energy_saver_toggle.pack(side=tk.TOP, anchor=tk.E)

        # --- Quick Mode Switcher ---
        switcher_frame = ttk.Frame(main_frame)
        switcher_frame.pack(fill=tk.X, pady=(0, 10))

        self.quick_switch_title_lbl = ttk.Label(switcher_frame, text=tr("quick_switch", cfg_obj=self.config), style="TLabel")
        self.quick_switch_title_lbl.pack(anchor=tk.W, pady=(0, 4))

        btn_frame = ttk.Frame(switcher_frame)
        btn_frame.pack(fill=tk.X)

        self.btn_turbo = tk.Button(
            btn_frame,
            text=tr("btn_turbo", cfg_obj=self.config),
            command=lambda: self._set_plan(GUID_HIGH_PERFORMANCE),
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=5,
        )
        self.btn_turbo.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))

        self.btn_balance = tk.Button(
            btn_frame,
            text=tr("btn_balanced", cfg_obj=self.config),
            command=lambda: self._set_plan(GUID_BALANCED),
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=5,
        )
        self.btn_balance.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))

        self.btn_eco = tk.Button(
            btn_frame,
            text=tr("btn_eco", cfg_obj=self.config),
            command=lambda: self._set_plan(GUID_POWER_SAVER),
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=5,
        )
        self.btn_eco.pack(side=tk.LEFT, expand=True, fill=tk.X)

        # --- Live Telemetry Card ---
        telemetry_card = ttk.Frame(main_frame, style="Card.TFrame")
        telemetry_card.pack(fill=tk.X, anchor=tk.N, pady=(0, 10))

        self.telemetry_title_lbl = ttk.Label(telemetry_card, text=tr("telemetry_title", cfg_obj=self.config), style="CardHeader.TLabel")
        self.telemetry_title_lbl.pack(anchor=tk.W, padx=10, pady=(8, 4))

        tel_inner = ttk.Frame(telemetry_card, style="Card.TFrame")
        tel_inner.pack(fill=tk.X, padx=10, pady=(0, 8))
        tel_inner.columnconfigure(0, weight=1, uniform="subcards")
        tel_inner.columnconfigure(1, weight=1, uniform="subcards")

        # 2-column grid layout for Telemetry (Symmetric Hardware Sub-Cards)
        col_left = ttk.Frame(tel_inner, style="SubCard.TFrame", padding=8)
        col_left.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=(0, 6))
        col_left.columnconfigure(0, weight=1)
        col_left.columnconfigure(1, weight=0)

        col_right = ttk.Frame(tel_inner, style="SubCard.TFrame", padding=8)
        col_right.grid(row=0, column=1, sticky="nsew", padx=(5, 0), pady=(0, 6))
        col_right.columnconfigure(0, weight=1)
        col_right.columnconfigure(1, weight=0)

        # Left Column: CPU
        self.cpu_card_title_lbl = ttk.Label(col_left, text=tr("cpu_title", cfg_obj=self.config), style="SubCardHeader.TLabel")
        self.cpu_card_title_lbl.grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 4))

        self.cpu_util_lbl_title = ttk.Label(col_left, text=tr("utilization", cfg_obj=self.config), style="CardStatic.TLabel")
        self.cpu_util_lbl_title.grid(row=1, column=0, sticky=tk.W, pady=3)
        self.cpu_pct_lbl = ttk.Label(col_left, text="-- %", style="CardVal.TLabel")
        self.cpu_pct_lbl.grid(row=1, column=1, sticky=tk.E, pady=3, padx=4)

        self.cpu_freq_lbl_title = ttk.Label(col_left, text=tr("frequency", cfg_obj=self.config), style="CardStatic.TLabel")
        self.cpu_freq_lbl_title.grid(row=2, column=0, sticky=tk.W, pady=3)
        self.cpu_freq_lbl = ttk.Label(col_left, text="-- GHz", style="CardVal.TLabel")
        self.cpu_freq_lbl.grid(row=2, column=1, sticky=tk.E, pady=3, padx=4)

        self.cpu_temp_lbl_title = ttk.Label(col_left, text=tr("temperature", cfg_obj=self.config), style="CardStatic.TLabel")
        self.cpu_temp_lbl_title.grid(row=3, column=0, sticky=tk.W, pady=3)
        self.cpu_temp_lbl = ttk.Label(col_left, text="-- °C", style="CardVal.TLabel")
        self.cpu_temp_lbl.grid(row=3, column=1, sticky=tk.E, pady=3, padx=4)

        # Right Column: GPU
        self.gpu_card_title_lbl = ttk.Label(col_right, text=tr("gpu_title", cfg_obj=self.config), style="SubCardHeader.TLabel")
        self.gpu_card_title_lbl.grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 4))

        self.gpu_util_lbl_title = ttk.Label(col_right, text=tr("utilization", cfg_obj=self.config), style="CardStatic.TLabel")
        self.gpu_util_lbl_title.grid(row=1, column=0, sticky=tk.W, pady=3)
        self.gpu_pct_lbl = ttk.Label(col_right, text="-- %", style="CardVal.TLabel")
        self.gpu_pct_lbl.grid(row=1, column=1, sticky=tk.E, pady=3, padx=4)

        self.gpu_freq_lbl_title = ttk.Label(col_right, text=tr("frequency", cfg_obj=self.config), style="CardStatic.TLabel")
        self.gpu_freq_lbl_title.grid(row=2, column=0, sticky=tk.W, pady=3)
        self.gpu_freq_lbl = ttk.Label(col_right, text="-- MHz", style="CardVal.TLabel")
        self.gpu_freq_lbl.grid(row=2, column=1, sticky=tk.E, pady=3, padx=4)

        self.gpu_temp_lbl_title = ttk.Label(col_right, text=tr("temperature", cfg_obj=self.config), style="CardStatic.TLabel")
        self.gpu_temp_lbl_title.grid(row=3, column=0, sticky=tk.W, pady=3)
        self.gpu_temp_lbl = ttk.Label(col_right, text="-- °C", style="CardVal.TLabel")
        self.gpu_temp_lbl.grid(row=3, column=1, sticky=tk.E, pady=3, padx=4)

        # Bottom Resource Row 1: RAM (left) & VRAM (right)
        bottom_row = ttk.Frame(tel_inner, style="SubCard.TFrame", padding=6)
        bottom_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        bottom_row.columnconfigure(0, weight=1)
        bottom_row.columnconfigure(1, weight=1)

        self.ram_lbl = ttk.Label(bottom_row, text=f"{tr('ram_label', cfg_obj=self.config)} -- / -- GB (--%)", style="CardVal.TLabel")
        self.ram_lbl.grid(row=0, column=0, sticky=tk.W, padx=6, pady=2)

        self.vram_lbl = ttk.Label(bottom_row, text=f"{tr('vram_label', cfg_obj=self.config)} -- / -- GB (--%)", style="CardVal.TLabel")
        self.vram_lbl.grid(row=0, column=1, sticky=tk.E, padx=6, pady=2)

        # Bottom Resource Row 2: Battery & Charge Limit (full-width row below RAM/VRAM)
        battery_row = ttk.Frame(tel_inner, style="SubCard.TFrame", padding=6)
        battery_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        battery_row.columnconfigure(0, weight=1)

        self.battery_lbl = ttk.Label(battery_row, text=f"🔋 --% ({tr('limit_label', cfg_obj=self.config)} --)", style="CardVal.TLabel", cursor="hand2")
        self.battery_lbl.grid(row=0, column=0, sticky=tk.W, padx=6, pady=2)
        if hasattr(self.battery_lbl, "bind"):
            try:
                self.battery_lbl.bind("<Button-1>", self._on_battery_lbl_click)
            except Exception:
                pass

        self.fan_lbl = ttk.Label(battery_row, text=f"{tr('lbl_profile_prefix', cfg_obj=self.config)} --", style="CardStatic.TLabel")

    def _on_battery_lbl_click(self, event):
        prev_menu = getattr(self, "_battery_popup_menu", None)
        if prev_menu is not None:
            try:
                prev_menu.destroy()
            except Exception:
                pass
        t = THEMES.get(self.current_theme, THEMES["cyber_dark"])
        s = SCALES.get(self.current_scale, SCALES[1.0])
        menu = tk.Menu(
            self.root,
            tearoff=0,
            font=s.get("font_btn_bold", ("Segoe UI", 10, "bold")),
            bg=t.get("bg_card", "#1e1e2e"),
            fg=t.get("fg_main", "#ffffff"),
            disabledforeground=t.get("fg_muted", "#888888"),
            activebackground=t.get("btn_accent_bg", "#00BFA5"),
            activeforeground=t.get("btn_accent_fg", "#000000"),
            relief="flat",
            bd=1,
        )
        self._battery_popup_menu = menu
        curr_limit = getattr(self.config, 'battery_charge_limit', 60)
        curr_lang = get_lang(self.config)
        menu_items = [
            (60, "60% (Maximum longevity protection)" if curr_lang == "en" else "60% (Максимальная защита от износа)"),
            (80, "80% (Recommended: balanced)" if curr_lang == "en" else "80% (Рекомендуемый: баланс долговечности)"),
            (100, "100% (Full capacity)" if curr_lang == "en" else "100% (Полная емкость)")
        ]
        for limit, desc in menu_items:
            prefix = "✓ " if curr_limit == limit else "   "
            menu.add_command(
                label=f"{prefix}{desc}",
                command=lambda l=limit: self._set_battery_limit(l)
            )
        menu.add_separator()
        note_msg = "ℹ️ Will not discharge on AC. Unplug to drain to limit" if curr_lang == "en" else "ℹ️ От сети заряд не снижается. Отключите ЗУ для разряда до лимита"
        menu.add_command(
            label=note_msg,
            state=tk.DISABLED,
        )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def _set_battery_limit(self, limit: int):
        try:
            from asus_battery import AsusBatteryController, is_admin
            if is_admin():
                ok, msg = AsusBatteryController.set_charge_limit_direct(limit)
            else:
                ok, msg = AsusBatteryController.set_charge_limit_elevated(limit)

            if ok:
                self.config.battery_charge_limit = limit
                self.config.save()
                if self.tray_app and hasattr(self.tray_app, 'update_icon'):
                    try:
                        self.tray_app.update_icon()
                    except Exception:
                        pass
            else:
                logger.warning(f"Failed to set battery charge limit to {limit}%: {msg}")
            self._update_battery_label()
        except Exception as e:
            logger.error(f"Error setting battery charge limit: {e}")

    def _update_battery_label(self):
        try:
            import psutil
            lang = get_lang(self.config)
            battery = psutil.sensors_battery()
            limit = self.config.battery_charge_limit if hasattr(self.config, 'battery_charge_limit') and self.config.battery_charge_limit is not None else 60
            limit_word = tr("limit_label", lang=lang)
            not_chg = tr("not_charging", lang=lang)
            if battery:
                plugged = "🔌" if battery.power_plugged else "🔋"
                status = tr("power_source_ac", lang=lang) if battery.power_plugged else tr("power_source_dc", lang=lang)
                if battery.power_plugged and battery.percent >= limit:
                    self.battery_lbl.config(text=f"{plugged} {battery.percent}% ({limit_word} {limit}% • {not_chg})")
                    if hasattr(self, 'header_status_lbl'):
                        self.header_status_lbl.config(text=f"|  {status}, {battery.percent}% ({not_chg})")
                else:
                    self.battery_lbl.config(text=f"{plugged} {battery.percent}% ({limit_word} {limit}%)")
                    if hasattr(self, 'header_status_lbl'):
                        self.header_status_lbl.config(text=f"|  {status}, {battery.percent}%")
            else:
                bat_status = tr("power_source_dc", lang=lang)
                self.battery_lbl.config(text=f"🔋 {bat_status} ({limit_word} {limit}%)")
        except Exception as e:
            logger.debug(f"Error updating battery label: {e}")

    def _set_plan(self, guid: str):
        try:
            self.config.manual_override_guid = guid
            from power_plan import PowerPlanManager
            manager = PowerPlanManager()
            manager.set_active_plan(guid)
            watcher = self.watcher or (getattr(self.tray_app, '_watcher', None) if self.tray_app else None)
            if watcher:
                if hasattr(watcher, 'set_manual_override'):
                    try:
                        watcher.set_manual_override(guid)
                    except Exception:
                        pass
                try:
                    watcher.has_manual_override = True
                except Exception:
                    pass
            if self.tray_app and hasattr(self.tray_app, 'update_icon'):
                self.tray_app.update_icon()
        except Exception as e:
            logger.error(f"Error setting power plan: {e}")
        self._update_ui_state()

    def _open_settings(self):
        try:
            from settings_dialog import open_settings_window
            def _on_save(data):
                if self.tray_app and hasattr(self.tray_app, '_on_settings_saved'):
                    try:
                        self.tray_app._on_settings_saved(data)
                    except Exception:
                        pass
                if "ui_theme" in data:
                    self.set_theme(data["ui_theme"])
                if "ui_scale" in data:
                    self.set_scale(float(data["ui_scale"]))
                if "language" in data:
                    self.reload_language()
                self._update_ui_state()
            open_settings_window(self.config, on_save_callback=_on_save)
        except Exception as e:
            logger.error(f"Error opening settings: {e}")

    def _resume_auto(self):
        watcher = self.watcher or (getattr(self.tray_app, '_watcher', None) if self.tray_app else None)
        if watcher:
            if hasattr(watcher, 'clear_manual_override'):
                try:
                    watcher.clear_manual_override()
                except Exception:
                    pass
            try:
                watcher.has_manual_override = False
            except Exception:
                pass
        self.config.manual_override_guid = None
        self.config.auto_switching_enabled = True

        # When running in standalone mode without an in-process watcher, immediately
        # determine and apply the desired automatic plan so OS switches right away.
        if not watcher:
            try:
                from power_watcher import PowerWatcher
                temp_watcher = PowerWatcher()
                snapshot = temp_watcher.take_snapshot()
                desired_plan, _ = temp_watcher.evaluate_desired_plan(snapshot)
                from power_plan import PowerPlanManager
                PowerPlanManager.set_active_plan(desired_plan)
            except Exception as e:
                logger.debug(f"Error setting automatic plan on resume: {e}")

        if self.tray_app and hasattr(self.tray_app, 'update_icon'):
            self.tray_app.update_icon()
        self._update_ui_state()

    def _update_ui_state(self):
        # Determine current active plan
        try:
            from power_plan import PowerPlanManager
            manager = PowerPlanManager()
            plan_res = manager.get_active_plan()
            if isinstance(plan_res, (tuple, list)) and len(plan_res) >= 2:
                active_guid, _ = plan_res[0], plan_res[1]
            elif isinstance(plan_res, (tuple, list)) and len(plan_res) == 1:
                active_guid, _ = plan_res[0], ""
            else:
                active_guid, _ = None, ""

            t = THEMES.get(self.current_theme, THEMES["cyber_dark"])
            s = SCALES.get(self.current_scale, SCALES[1.0])
            curr_lang = get_lang(self.config)
            if active_guid == GUID_HIGH_PERFORMANCE:
                self.active_mode_lbl.config(text=f"⚡ {get_plan_name(GUID_HIGH_PERFORMANCE, lang=curr_lang)}", foreground=t["turbo_fg"])
                self.fan_lbl.config(text=tr("fan_turbo", lang=curr_lang))
            elif active_guid == GUID_BALANCED:
                self.active_mode_lbl.config(text=f"⚖️ {get_plan_name(GUID_BALANCED, lang=curr_lang)}", foreground=t["balance_fg"])
                self.fan_lbl.config(text=tr("fan_balanced", lang=curr_lang))
            elif active_guid == GUID_POWER_SAVER:
                self.active_mode_lbl.config(text=f"🍃 {get_plan_name(GUID_POWER_SAVER, lang=curr_lang)}", foreground=t["eco_fg"])
                self.fan_lbl.config(text=tr("fan_eco", lang=curr_lang))
            else:
                self.active_mode_lbl.config(text=tr("fsm_unknown_mode", lang=curr_lang), foreground=t["fg_main"])
                self.fan_lbl.config(text="--")

            watcher = self.watcher or (getattr(self.tray_app, '_watcher', None) if self.tray_app else None)
            if watcher is not None:
                is_manual = bool(getattr(watcher, 'has_manual_override', False)) or bool(self.config.manual_override_guid) or (not self.config.auto_switching_enabled)
            else:
                is_manual = bool(self.config.manual_override_guid) or (not self.config.auto_switching_enabled)

            if not self.config.auto_switching_enabled:
                self.auto_status_lbl.config(text=tr("fsm_manual_disabled", lang=curr_lang), foreground=t["warn_fg"])
                self.btn_resume_auto.pack(side=tk.LEFT, padx=10)
                if hasattr(self, 'btn_resume_auto_inline'):
                    self.btn_resume_auto_inline.pack(side=tk.LEFT, padx=(10, 0))
            elif is_manual:
                self.auto_status_lbl.config(text=tr("fsm_manual_override", lang=curr_lang), foreground=t["warn_fg"])
                self.btn_resume_auto.pack(side=tk.LEFT, padx=10)
                if hasattr(self, 'btn_resume_auto_inline'):
                    self.btn_resume_auto_inline.pack(side=tk.LEFT, padx=(10, 0))
            else:
                self.auto_status_lbl.config(text=tr("fsm_auto_managed", lang=curr_lang), foreground=t["eco_fg"])
                self.btn_resume_auto.pack_forget()
                if hasattr(self, 'btn_resume_auto_inline'):
                    self.btn_resume_auto_inline.pack_forget()

            # --- Reactive Quick-Switch Highlighting ---
            if hasattr(self, 'btn_turbo') and hasattr(self, 'btn_balance') and hasattr(self, 'btn_eco'):
                neutral_bg = t.get("btn_bg", "#313244")
                neutral_fg = t.get("btn_fg", "#cdd6f4")
                neutral_font = s.get("font_btn", ("Segoe UI", 10))
                bold_font = s.get("font_btn_bold", ("Segoe UI", 10, "bold"))

                # Reset all to neutral dark
                for btn in (self.btn_turbo, self.btn_balance, self.btn_eco):
                    try:
                        btn.configure(
                            bg=neutral_bg,
                            fg=neutral_fg,
                            font=neutral_font,
                            activebackground=t.get("btn_active", "#45475a"),
                            activeforeground=t.get("fg_main", "#ffffff"),
                        )
                    except Exception:
                        pass

                # If manual override is active, highlight the selected plan
                if is_manual:
                    if active_guid == GUID_HIGH_PERFORMANCE:
                        self.btn_turbo.configure(
                            bg=t["turbo_fg"],
                            fg="#1e1e2e",
                            font=bold_font,
                            activebackground=t["turbo_fg"],
                            activeforeground="#1e1e2e",
                        )
                    elif active_guid == GUID_BALANCED:
                        self.btn_balance.configure(
                            bg=t.get("bal_fg", t.get("balance_fg", "#89b4fa")),
                            fg="#1e1e2e",
                            font=bold_font,
                            activebackground=t.get("bal_fg", t.get("balance_fg", "#89b4fa")),
                            activeforeground="#1e1e2e",
                        )
                    elif active_guid == GUID_POWER_SAVER:
                        self.btn_eco.configure(
                            bg=t.get("eco_fg", "#a6e3a1"),
                            fg="#1e1e2e",
                            font=bold_font,
                            activebackground=t.get("eco_fg", "#a6e3a1"),
                            activeforeground="#1e1e2e",
                        )

            self._update_toggles_ui()

        except Exception as e:
            logger.error(f"Error updating UI state: {e}")

    def _update_toggles_ui(self):
        try:
            t = THEMES[self.current_theme]
            s = SCALES[self.current_scale]

            # Update Windows Energy Saver button badge (strictly matches live Windows state)
            es_val = WindowsEnergySaver.get_state()
            es_is_on = (es_val == 1)
            if hasattr(self, 'btn_energy_saver_toggle'):
                es_text = tr("energy_saver_on" if es_is_on else "energy_saver_off", cfg_obj=self.config)
                self.btn_energy_saver_toggle.configure(
                    font=s.get("font_btn", ("Segoe UI", 10)),
                    text=es_text,
                    bg=t.get("bal_fg", "#00d2d3") if es_is_on else t.get("btn_bg", "#333333"),
                    fg="#000000" if es_is_on else t.get("fg_muted", "#aaaaaa"),
                    activebackground=t.get("btn_active", "#444444"),
                    activeforeground=t.get("fg_main", "#ffffff"),
                )
        except Exception as e:
            logger.debug(f"Error updating toggles UI: {e}")

    def _on_windows_energy_saver_toggled(self):
        try:
            curr = WindowsEnergySaver.get_state()
            new_val = (curr != 1)
            ok, msg = WindowsEnergySaver.set_state(new_val)
            if ok:
                self.config.windows_energy_saver_manual = new_val
                logger.info(f"Windows Energy Saver toggled via dashboard to: {new_val}")
                self._update_toggles_ui()
            else:
                logger.warning(f"Could not toggle Windows Energy Saver ({msg}), opening settings...")
                try:
                    os.startfile("ms-settings:batterysaver")
                except Exception as se:
                    logger.debug(f"Could not open ms-settings:batterysaver: {se}")
                self._update_toggles_ui()
        except Exception as e:
            logger.error(f"Error toggling Windows energy saver in dashboard: {e}")

    def _collect_inline_snapshot(self) -> TelemetrySnapshot:
        with _GLOBAL_TELEMETRY_LOCK:
            import psutil
            cpu_pct = 0.0
            try:
                cpu_pct = psutil.cpu_percent(interval=None)
            except Exception:
                pass

            freq_ghz = None
            if getattr(self, "cpu_telemetry", None):
                try:
                    freq_ghz = self.cpu_telemetry.get_frequency_ghz()
                except Exception:
                    pass

            temp_c = None
            if getattr(self, "cpu_telemetry", None):
                try:
                    temp_c = self.cpu_telemetry.get_temperature_c()
                except Exception:
                    pass

            gpu_pct = None
            gpu_mhz = None
            gpu_temp = None
            vram_used_gb = None
            vram_total_gb = None
            vram_pct = None
            if getattr(self, "gpu_telemetry", None):
                try:
                    gpu_pct = self.gpu_telemetry.get_utilization_pct()
                except Exception:
                    pass
                try:
                    gpu_mhz = self.gpu_telemetry.get_clock_mhz()
                except Exception:
                    pass
                try:
                    gpu_temp = self.gpu_telemetry.get_temperature_c()
                except Exception:
                    pass
                try:
                    mem_info = self.gpu_telemetry.get_memory_info()
                    if (
                        isinstance(mem_info, (tuple, list))
                        and len(mem_info) >= 3
                        and all(isinstance(v, (int, float)) for v in mem_info[:3])
                    ):
                        vram_used_gb = float(mem_info[0])
                        vram_total_gb = float(mem_info[1])
                        vram_pct = float(mem_info[2])
                except Exception:
                    pass

            ram_used_gb = 0.0
            ram_total_gb = 0.0
            ram_pct = 0.0
            try:
                vm = psutil.virtual_memory()
                ram_used_gb = vm.used / (1024 ** 3)
                ram_total_gb = vm.total / (1024 ** 3)
                ram_pct = vm.percent
            except Exception:
                pass

            battery_plugged = False
            battery_pct = 0
            limit = None
            if hasattr(self.config, 'battery_charge_limit') and self.config.battery_charge_limit is not None:
                limit = self.config.battery_charge_limit
            elif hasattr(self.config, 'charge_limit') and self.config.charge_limit is not None:
                limit = self.config.charge_limit
            else:
                try:
                    from asus_battery import AsusBatteryController
                    hw_limit, _ = AsusBatteryController.get_current_limit()
                    if hw_limit is not None:
                        limit = hw_limit
                except Exception:
                    pass

            try:
                battery = psutil.sensors_battery()
                if battery:
                    battery_plugged = battery.power_plugged
                    battery_pct = battery.percent
            except Exception:
                pass

            return TelemetrySnapshot(
                cpu_pct=cpu_pct,
                cpu_freq_ghz=freq_ghz,
                cpu_temp_c=temp_c,
                gpu_pct=gpu_pct,
                gpu_clock_mhz=gpu_mhz,
                gpu_temp_c=gpu_temp,
                vram_used_gb=vram_used_gb,
                vram_total_gb=vram_total_gb,
                vram_pct=vram_pct,
                ram_used_gb=ram_used_gb,
                ram_total_gb=ram_total_gb,
                ram_pct=ram_pct,
                battery_plugged=battery_plugged,
                battery_pct=battery_pct,
                battery_limit=limit,
                timestamp=time.monotonic(),
            )

    def _start_telemetry_loop(self):
        self._ensure_gpu_telemetry()
        if type(self.root).__name__ == "MockTk":
            self._update_ui_state()
            self._poll_telemetry(from_timer=False)
            return

        if hasattr(self, "_telemetry_worker") and self._telemetry_worker is not None:
            if not self._telemetry_worker.is_alive():
                try:
                    self._telemetry_worker.start()
                except RuntimeError:
                    pass
            self._telemetry_active_event.set()
        self._update_ui_state()
        self._poll_telemetry()

    def _poll_telemetry(self, from_timer: bool = False):
        if self._is_hidden():
            if getattr(self, "telemetry_timer", None):
                try:
                    self.root.after_cancel(self.telemetry_timer)
                except Exception:
                    pass
                self.telemetry_timer = None
            return
        self._update_ui_state()
        try:
            worker = getattr(self, "_telemetry_worker", None)
            if from_timer and worker is not None and worker.is_alive() and getattr(worker, "has_polled", False):
                snapshot = worker.get_snapshot()
            else:
                snapshot = self._collect_inline_snapshot()
                if worker is not None:
                    worker.set_snapshot(snapshot)

            self.cpu_pct_lbl.config(text=f"{snapshot.cpu_pct:.1f} %")

            if snapshot.cpu_freq_ghz is not None:
                self.cpu_freq_lbl.config(text=f"{snapshot.cpu_freq_ghz:.2f} GHz")

            if snapshot.cpu_temp_c is not None:
                self.cpu_temp_lbl.config(text=f"{snapshot.cpu_temp_c:.0f} °C")

            # GPU metrics
            if hasattr(self, 'gpu_pct_lbl') and snapshot.gpu_pct is not None:
                self.gpu_pct_lbl.config(text=f"{snapshot.gpu_pct} %")

            if hasattr(self, 'gpu_freq_lbl') and snapshot.gpu_clock_mhz is not None:
                self.gpu_freq_lbl.config(text=f"{snapshot.gpu_clock_mhz} MHz")

            if hasattr(self, 'gpu_temp_lbl') and snapshot.gpu_temp_c is not None:
                self.gpu_temp_lbl.config(text=f"{snapshot.gpu_temp_c} °C")

            # RAM metrics
            if hasattr(self, 'ram_lbl') and self.ram_lbl:
                ram_prefix = tr("ram_label", cfg_obj=self.config)
                if snapshot.ram_total_gb > 0:
                    self.ram_lbl.config(text=f"{ram_prefix} {snapshot.ram_used_gb:.1f} / {snapshot.ram_total_gb:.1f} GB ({snapshot.ram_pct:.0f}%)")
                else:
                    self.ram_lbl.config(text=f"{ram_prefix} -- / -- GB (--%)")

            # VRAM metrics
            if hasattr(self, 'vram_lbl') and self.vram_lbl:
                vram_prefix = tr("vram_label", cfg_obj=self.config)
                if snapshot.vram_total_gb is not None and snapshot.vram_total_gb > 0 and snapshot.vram_used_gb is not None:
                    vram_pct = snapshot.vram_pct if snapshot.vram_pct is not None else (snapshot.vram_used_gb / snapshot.vram_total_gb * 100.0)
                    self.vram_lbl.config(text=f"{vram_prefix} {snapshot.vram_used_gb:.1f} / {snapshot.vram_total_gb:.1f} GB ({vram_pct:.0f}%)")
                else:
                    self.vram_lbl.config(text=f"{vram_prefix} -- / -- GB (--%)")

            # Battery info from snapshot
            limit = snapshot.battery_limit
            if limit is None:
                limit = "--"
            plugged = "🔌" if snapshot.battery_plugged else "🔋"
            status = tr("power_source_ac", cfg_obj=self.config) if snapshot.battery_plugged else tr("power_source_dc", cfg_obj=self.config)
            limit_word = tr("limit_label", cfg_obj=self.config)
            not_chg = tr("not_charging", cfg_obj=self.config)
            if snapshot.battery_plugged and isinstance(limit, int) and snapshot.battery_pct >= limit:
                self.battery_lbl.config(text=f"{plugged} {snapshot.battery_pct}% ({limit_word} {limit}% • {not_chg})")
                self.header_status_lbl.config(text=f"|  {status}, {snapshot.battery_pct}% ({not_chg})")
            else:
                self.battery_lbl.config(text=f"{plugged} {snapshot.battery_pct}% ({limit_word} {limit}%)")
                self.header_status_lbl.config(text=f"|  {status}, {snapshot.battery_pct}%")

        except Exception as e:
            logger.error(f"Error polling telemetry: {e}")

        # Protect against duplicate/accumulating timers (Hermes recommendation)
        if getattr(self, "telemetry_timer", None):
            try:
                self.root.after_cancel(self.telemetry_timer)
            except Exception:
                pass
            self.telemetry_timer = None
        self.telemetry_timer = self.root.after(1500, lambda: self._poll_telemetry(from_timer=True))


def prewarm_dashboard(tray_app=None, config_obj=None, watcher=None):
    """Pre-initializes the Dashboard window hidden in GuiHostThread for instant <0.1s tray open."""
    global _prewarm_thread
    if DashboardWindow._instance is not None and getattr(DashboardWindow._instance, "root", None) is not None:
        return DashboardWindow._instance

    _init_ready_event.clear()

    def _create_hidden():
        try:
            if DashboardWindow._instance is None:
                DashboardWindow(tray_app, config_obj, watcher, is_standalone=False, initially_hidden=True)
        except Exception as e:
            logger.error(f"Error in prewarmed Dashboard creation: {e}")
        finally:
            _init_ready_event.set()

    try:
        from gui_host import GuiHostThread
        GuiHostThread.dispatch(_create_hidden)
        _prewarm_thread = GuiHostThread._thread
        return _prewarm_thread
    except Exception as e:
        logger.debug(f"GuiHostThread prewarm fallback: {e}")
        return None


def show_dashboard_window(tray_app=None, config_obj=None, watcher=None, on_close=None):
    """Brings prewarmed or existing dashboard to front instantly, or creates if absent in GuiHostThread."""
    global _prewarm_thread
    if DashboardWindow._instance is None and _prewarm_thread is not None and _prewarm_thread.is_alive():
        _init_ready_event.wait(timeout=2.0)

    if DashboardWindow._instance is not None and getattr(DashboardWindow._instance, "root", None) is not None:
        try:
            from gui_host import GuiHostThread
            if GuiHostThread.dispatch(DashboardWindow._instance.lift_to_front):
                return DashboardWindow._instance
            logger.error("GuiHostThread.dispatch failed for lift_to_front")
            DashboardWindow._instance = None
        except Exception as e:
            logger.error(f"Failed to lift existing dashboard: {e}")
            DashboardWindow._instance = None

    _init_ready_event.clear()

    def _create_and_show():
        try:
            if DashboardWindow._instance is not None and getattr(DashboardWindow._instance, "root", None) is not None:
                DashboardWindow._instance.lift_to_front()
            else:
                DashboardWindow(tray_app, config_obj, watcher, on_close, is_standalone=False, initially_hidden=False)
        except Exception as e:
            logger.error(f"Error creating Dashboard in GuiHostThread: {e}")
        finally:
            _init_ready_event.set()

    try:
        from gui_host import GuiHostThread
        GuiHostThread.dispatch(_create_and_show)
        _prewarm_thread = GuiHostThread._thread
        return _prewarm_thread
    except Exception as e:
        logger.error(f"GuiHostThread show_dashboard_window fallback error: {e}")
        return None


def close_dashboard_permanently():
    """Forces complete shutdown and destruction of any running Dashboard instance."""
    global _prewarm_thread
    _prewarm_thread = None
    inst = DashboardWindow._instance
    if inst is not None:
        try:
            from gui_host import GuiHostThread
            GuiHostThread.dispatch(inst._on_close)
        except Exception:
            pass


def _bring_existing_dashboard_to_front() -> bool:
    """Finds existing Dashboard window (RU or EN) and brings it to the foreground."""
    try:
        user32 = ctypes.windll.user32
        titles_to_try = [
            f"{APP_TITLE} v{APP_VERSION} - {tr('dashboard_title', lang='ru')}",
            f"{APP_TITLE} v{APP_VERSION} - {tr('dashboard_title', lang='en')}",
        ]
        hwnd = None
        for t_str in titles_to_try:
            hwnd = user32.FindWindowW(None, t_str)
            if hwnd:
                break
        if not hwnd:
            found_hwnd = None

            def _enum_cb(hwnd_item, lparam):
                nonlocal found_hwnd
                length = user32.GetWindowTextLengthW(hwnd_item)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd_item, buff, length + 1)
                    if APP_TITLE in buff.value and (
                        "Панель управления" in buff.value or "Control Panel" in buff.value or "Dashboard" in buff.value
                    ):
                        found_hwnd = hwnd_item
                        return False
                return True

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
            user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
            hwnd = found_hwnd

        if hwnd:
            user32.ShowWindow(hwnd, 9)  # 9 = SW_RESTORE
            try:
                user32.BringWindowToTop(hwnd)
            except Exception:
                pass
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception as e:
        logger.debug(f"Error bringing existing dashboard to front: {e}")
    return False


def run_standalone_dashboard() -> None:
    """
    Runs the Dashboard GUI as an isolated standalone subprocess.
    Includes single-instance protection via Win32 mutex.
    If already open, brings existing window to front and exits.
    Exits cleanly with sys.exit(0) when closed.
    """
    kernel32 = ctypes.windll.kernel32
    try:
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
    except Exception:
        pass
    handle = kernel32.CreateMutexW(None, wintypes.BOOL(True), DASHBOARD_MUTEX_NAME)
    last_error = kernel32.GetLastError()

    if not handle or last_error == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        _bring_existing_dashboard_to_front()
        sys.exit(0)

    try:
        from config import config as app_config
        win = DashboardWindow(
            tray_app=None,
            config_obj=app_config,
            watcher=None,
            is_standalone=True,
        )
        win.root.mainloop()
    except Exception as e:
        logger.critical(f"Fatal error in standalone dashboard: {e}", exc_info=True)
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass
    sys.exit(0)

