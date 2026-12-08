"""
PowerMaster_ASUS - Unified Tkinter GUI Host Thread
Provides a single hidden tk.Tk() root and queue.Queue dispatcher for all GUI windows
(Dashboard, Settings, UpdateDialog, Tk tray menu) as tk.Toplevel children.
Uses adaptive queue polling (75 ms active / 600 ms idle in tray) to preserve Deep Idle.
"""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from typing import Callable, Optional

logger = logging.getLogger("PowerMaster.GuiHost")


class GuiHostThread:
    """Singleton host thread owning the single hidden tk.Tk() root."""

    _lock = threading.Lock()
    _thread: Optional[threading.Thread] = None
    _root: Optional[tk.Tk] = None
    _queue: queue.Queue = queue.Queue()
    _ready_event = threading.Event()
    _stop_requested = False
    _active_windows_check: Optional[Callable[[], bool]] = None

    @classmethod
    def ensure_started(cls) -> Optional[tk.Tk]:
        with cls._lock:
            if cls._thread is not None and cls._thread.is_alive() and cls._root is not None:
                return cls._root
            cls._stop_requested = False
            cls._ready_event.clear()
            t = threading.Thread(target=cls._run_loop, daemon=True, name="PowerMasterGuiHost")
            cls._thread = t
            t.start()
        cls._ready_event.wait(timeout=3.0)
        return cls._root

    @classmethod
    def is_gui_thread(cls) -> bool:
        return cls._thread is not None and threading.get_ident() == cls._thread.ident

    @classmethod
    def dispatch(cls, fn: Callable[[], None]) -> bool:
        """Schedules fn on the unified GuiHostThread."""
        root = cls.ensure_started()
        if root is None:
            return False
        if cls.is_gui_thread():
            try:
                fn()
                return True
            except Exception as e:
                logger.error(f"Error executing GUI callback inline: {e}")
                return False
        cls._queue.put(fn)
        return True

    @classmethod
    def get_root(cls) -> Optional[tk.Tk]:
        return cls._root

    @classmethod
    def _has_open_ui(cls) -> bool:
        try:
            if cls._root is not None:
                for child in cls._root.winfo_children():
                    try:
                        if child.winfo_viewable():
                            return True
                    except Exception:
                        pass
        except Exception:
            pass
        return False

    @classmethod
    def _run_loop(cls) -> None:
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            root._gui_thread_id = threading.get_ident()
            cls._root = root
            cls._ready_event.set()

            def _drain_queue() -> None:
                if cls._stop_requested:
                    try:
                        root.quit()
                    except Exception:
                        pass
                    return
                processed = 0
                while processed < 32:
                    try:
                        fn = cls._queue.get_nowait()
                    except queue.Empty:
                        break
                    processed += 1
                    try:
                        fn()
                    except Exception as e:
                        logger.error(f"GuiHostThread task error: {e}")

                interval = 75 if cls._has_open_ui() else 600
                try:
                    root.after(interval, _drain_queue)
                except Exception:
                    pass

            root.after(75, _drain_queue)
            root.mainloop()
        except Exception as e:
            logger.error(f"GuiHostThread fatal error: {e}")
        finally:
            cls._ready_event.set()
            try:
                if root is not None:
                    if getattr(tk, "_default_root", None) is root:
                        tk._default_root = None
                    root.destroy()
            except Exception:
                pass
            cls._root = None
            cls._thread = None

    @classmethod
    def shutdown(cls) -> None:
        cls._stop_requested = True
        root = cls._root
        if root is not None:
            try:
                cls._queue.put(lambda: root.quit())
            except Exception:
                pass
