import sys
import unittest.mock
import ctypes

if sys.platform != "win32" or not hasattr(ctypes, "windll"):
    ctypes.windll = unittest.mock.MagicMock()

try:
    import pytest
    import tkinter as tk

    @pytest.fixture(autouse=True)
    def clean_tkinter_state():
        yield
        try:
            from tray_app import PowerMasterTrayApp
            if hasattr(PowerMasterTrayApp, "_active_instances"):
                for app in list(PowerMasterTrayApp._active_instances):
                    try:
                        app._is_running = False
                        if hasattr(app, "_watcher") and app._watcher:
                            app._watcher.stop()
                    except Exception:
                        pass
                PowerMasterTrayApp._active_instances.clear()
        except Exception:
            pass
        try:
            from settings_dialog import SettingsWindow
            inst_s = SettingsWindow._instance
            if inst_s is not None:
                SettingsWindow._instance = None
                s_root = getattr(inst_s, "root", None)
                if s_root is not None:
                    try:
                        s_root.quit()
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            from dashboard import DashboardWindow, _prewarm_thread
            inst = DashboardWindow._instance
            if inst is not None:
                DashboardWindow._instance = None
                root = getattr(inst, "root", None)
                if root is not None:
                    try:
                        root.after(0, inst._on_close)
                    except Exception:
                        try:
                            root.quit()
                        except Exception:
                            pass
                else:
                    try:
                        inst._on_close()
                    except Exception:
                        pass
            if _prewarm_thread is not None and _prewarm_thread.is_alive():
                _prewarm_thread.join(timeout=0.5)
        except Exception:
            pass
        try:
            from gui_host import GuiHostThread
            t = getattr(GuiHostThread, "_thread", None)
            if t is not None and t.is_alive():
                GuiHostThread.shutdown()
                t.join(timeout=1.0)
        except Exception:
            pass
except ImportError:
    pass

