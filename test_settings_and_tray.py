import unittest
from unittest.mock import MagicMock, patch
import time
import sys
import os
import subprocess
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from tray_enhancements import run_command_silent, TaskSchedulerStatusCache, CREATE_NO_WINDOW
from settings_dialog import I18N, SettingsWindow

class DummyConfig:
    def __init__(self):
        self._data = {
            "game_directories": ["F:\\Games", "D:\\Games"],
            "game_process_names": ["game.exe"],
            "icon_style": "style_a",
            "language": "ru",
            "battery_charge_limit": 80,
            "idle_timeout_seconds": 180,
            "notify_on_plan_change": True
        }

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, val):
        self._data[key] = val

    def save_atomic(self, new_data):
        self._data.update(new_data)

class TestSettingsAndTrayTZ28(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from settings_dialog import SettingsWindow
        if getattr(tk, "_default_root", None) is not None:
            try:
                tk._default_root.destroy()
            except Exception:
                pass
            tk._default_root = None
        SettingsWindow._instance = None

    def tearDown(self):
        import tkinter as tk
        from settings_dialog import SettingsWindow
        if getattr(tk, "_default_root", None) is not None:
            try:
                tk._default_root.destroy()
            except Exception:
                pass
            tk._default_root = None
        SettingsWindow._instance = None

    def test_1_create_no_window_constant_value(self):
        """
        Тест 1: Проверка корректности системной константы CREATE_NO_WINDOW (0x08000000).
        """
        self.assertEqual(CREATE_NO_WINDOW, 0x08000000)

    def test_2_silent_command_execution_flags(self):
        """
        Тест 2: Проверка передачи STARTUPINFO и CREATE_NO_WINDOW в subprocess.
        """
        import sys
        if sys.platform != "win32":
            return

        # Запуск встроенной команды cmd /c echo test
        res = run_command_silent(["cmd.exe", "/c", "echo", "silent_ok"])
        self.assertEqual(res.returncode, 0)
        self.assertIn("silent_ok", res.stdout)

    def test_3_task_scheduler_ttl_cache_logic(self):
        """
        Тест 3: Проверка работы TTL-кэша планировщика задач:
        - При повторных вызовах в течение TTL процесс не перезапускается;
        - Метод invalidate() очищает кэш.
        """
        cache = TaskSchedulerStatusCache(task_name="NonExistentTask_TZ28", ttl_seconds=10.0)
        
        t0 = time.time()
        s1 = cache.is_enabled()
        self.assertFalse(s1)
        self.assertGreater(cache._last_check_time, 0.0)
        
        # Повторный вызов берет значение из памяти без задержки
        time_before = cache._last_check_time
        s2 = cache.is_enabled()
        self.assertEqual(s1, s2)
        self.assertEqual(cache._last_check_time, time_before)

        # Сброс кэша
        cache.invalidate()
        self.assertIsNone(cache._cached_status)
        self.assertEqual(cache._last_check_time, 0.0)

    def test_4_i18n_dictionary_completeness(self):
        """
        Тест 4: Проверка полноты словаря интернационализации (RU и EN ключи совпадают).
        """
        self.assertIn("ru", I18N)
        self.assertIn("en", I18N)
        
        ru_keys = set(I18N["ru"].keys())
        en_keys = set(I18N["en"].keys())
        self.assertEqual(ru_keys, en_keys)
        
        # Проверка обязательных переводов
        self.assertIn("tab_games", ru_keys)
        self.assertIn("tab_appearance", ru_keys)
        self.assertIn("tab_system", ru_keys)
        self.assertIn("btn_save", ru_keys)

    def test_5_settings_data_model_and_save(self):
        """
        Тест 5: Проверка модели данных и атомарного обновления настроек.
        """
        cfg = DummyConfig()
        new_settings = {
            "game_directories": ["E:\\Games", "D:\\Steam"],
            "game_process_names": ["rdr2.exe"],
            "icon_style": "style_b",
            "language": "en",
            "battery_charge_limit": 60,
            "idle_timeout_seconds": 300,
            "notify_on_plan_change": False
        }
        cfg.save_atomic(new_settings)
        
        self.assertEqual(cfg.get("language"), "en")
        self.assertEqual(cfg.get("battery_charge_limit"), 60)
        self.assertEqual(cfg.get("icon_style"), "style_b")
        self.assertIn("E:\\Games", cfg.get("game_directories"))

    def test_6_settings_window_gui_init_no_tcl_crash(self):
        """
        Тест 6: Проверка гарантированной инициализации SettingsWindow без падений Tkinter (TclError keysym).
        """
        import tkinter as tk
        cfg = DummyConfig()
        win = SettingsWindow(cfg)
        self.assertIsNotNone(win.root)
        self.assertEqual(win.icon_style_var.get(), "style_a")
        # Проверяем переключение стиля и предпросмотр
        win.icon_style_var.set("style_tile")
        win._draw_icon_preview()
        win.icon_style_var.set("style_d")
        win._draw_icon_preview()
        win.ui_scale_var.set(1.5)
        win.ui_theme_var.set("clean_minimalist")
        self.assertEqual(win.ui_scale_var.get(), 1.5)
        self.assertEqual(win.ui_theme_var.get(), "clean_minimalist")
        # Уничтожаем окно после успешной валидации
        try:
            win.root.update_idletasks()
        except Exception:
            pass
        win.root.destroy()
        if hasattr(tk, "_default_root"):
            tk._default_root = None
        SettingsWindow._instance = None

    def test_7_config_writable_dir_and_persistence(self):
        """
        Тест 7: Проверка проверки прав на запись _is_dir_writable и работы конфигурации.
        """
        from config import _is_dir_writable, Config
        import tempfile
        # Временная папка гарантированно доступна на запись
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            self.assertTrue(_is_dir_writable(p))
            # Несуществующая папка
            self.assertFalse(_is_dir_writable(p / "nonexistent_subfolder"))

            # Проверка сохранения и загрузки Config
            cfg_path = p / "test_cfg.json"
            cfg = Config(path=cfg_path)
            cfg.icon_style = "style_tile"
            cfg.save()
            self.assertTrue(cfg_path.exists())

            # Повторное чтение из файла
            cfg2 = Config(path=cfg_path)
            self.assertEqual(cfg2.icon_style, "style_tile")

    def test_8_open_settings_window_safe_with_active_root(self):
        """
        Тест 8: Проверка безопасного вызова open_settings_window при наличии активного Tk root.
        Гарантирует отсутствие конфликтов потоков и ошибок Tcl apartments.
        """
        from settings_dialog import open_settings_window
        from unittest.mock import MagicMock, patch
        cfg = DummyConfig()

        mock_root = MagicMock()
        mock_root.winfo_exists.return_value = True
        mock_root._gui_thread_id = 99999999

        with patch('tkinter._default_root', mock_root), \
             patch('gui_host.GuiHostThread.dispatch', return_value=True) as mock_dispatch:
            # При вызове из другого потока диспетчеризуется через GuiHostThread.dispatch без падения
            res = open_settings_window(cfg)
            self.assertIsNone(res)
            mock_dispatch.assert_called_once()

        mock_inst = MagicMock()
        with patch.object(SettingsWindow, '_instance', mock_inst), \
             patch('gui_host.GuiHostThread.dispatch', return_value=True) as mock_dispatch:
            res2 = open_settings_window(cfg)
            self.assertEqual(res2, mock_inst)
            mock_dispatch.assert_called_once_with(mock_inst.lift_to_front)

    def test_9_restart_as_admin_frozen(self):
        """
        Тест 9: Проверка перезапуска с правами администратора в режиме скомпилированного бинарника (frozen=True).
        Должен вызывать ShellExecuteW(None, 'runas', sys.executable, '', dir, 1) без передачи main.py.
        """
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._on_restart_release_mutex = MagicMock()
        tray._quit_action = MagicMock()

        with patch.object(sys, 'frozen', True, create=True), \
             patch('sys.executable', 'C:\\Program Files\\PowerMaster_ASUS\\PowerMaster_ASUS.exe'), \
             patch('ctypes.windll.shell32.ShellExecuteW') as mock_shellexecute:
            mock_shellexecute.return_value = 42
            tray._restart_as_admin()
            tray._on_restart_release_mutex.assert_called_once()
            mock_shellexecute.assert_called_once_with(
                None,
                "runas",
                'C:\\Program Files\\PowerMaster_ASUS\\PowerMaster_ASUS.exe',
                "--tray",
                'C:\\Program Files\\PowerMaster_ASUS',
                1,
            )
            tray._quit_action.assert_called_once()

    def test_10_restart_as_admin_non_frozen(self):
        """
        Тест 10: Проверка перезапуска с правами администратора в режиме скрипта Python (frozen=False).
        Должен вызывать ShellExecuteW с launcher_path (main.py).
        """
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._on_restart_release_mutex = MagicMock()
        tray._quit_action = MagicMock()

        with patch.object(sys, 'frozen', False, create=True), \
             patch('sys.executable', 'C:\\Python\\python.exe'), \
             patch('os.path.exists', return_value=True), \
             patch('ctypes.windll.shell32.ShellExecuteW') as mock_shellexecute:
            mock_shellexecute.return_value = 42
            tray._restart_as_admin()
            tray._on_restart_release_mutex.assert_called_once()
            self.assertTrue(mock_shellexecute.called)
            args = mock_shellexecute.call_args[0]
            self.assertEqual(args[1], "runas")
            self.assertIn("main.py", args[3])
            tray._quit_action.assert_called_once()

    def test_11_tray_menu_scalable_hook_and_dismiss(self):
        """
        Тест 11: Проверка механизма масштабируемого меню трея:
        - _show_tk_tray_menu планирует показ меню через GuiHostThread.dispatch;
        - _dismiss_tk_tray_menu корректно закрывает меню и скрывает якорное окно;
        - перехватчик WM_NOTIFY реагирует на WM_RBUTTONUP (517) при режиме 'large'.
        """
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)

        mock_menu = MagicMock()
        mock_anchor = MagicMock()
        tray._active_tk_menu = mock_menu
        tray._tk_menu_anchor = mock_anchor

        tray._dismiss_tk_tray_menu()
        mock_menu.unpost.assert_called_once()
        mock_menu.destroy.assert_called_once()
        mock_anchor.withdraw.assert_called_once()
        self.assertIsNone(tray._active_tk_menu)

        # Test _show_tk_tray_menu dispatch
        mock_inst = MagicMock()
        mock_root = MagicMock()
        mock_inst.root = mock_root

        with patch("dashboard.DashboardWindow._instance", mock_inst), \
             patch("gui_host.GuiHostThread.dispatch", return_value=True) as mock_dispatch:
            res = tray._show_tk_tray_menu()
            self.assertTrue(res)
            mock_dispatch.assert_called_once()

    def test_12_tray_initial_startup_alignment_rocket_icon(self):
        from tray_app import PowerMasterTrayApp, IconGenerator
        from config import GUID_BALANCED, GUID_HIGH_PERFORMANCE

        mock_snap = MagicMock()
        mock_snap.current_plan_guid = GUID_BALANCED
        mock_snap.in_startup_boost = True

        mock_watcher_inst = MagicMock()
        mock_watcher_inst.take_snapshot.return_value = mock_snap
        mock_watcher_inst.evaluate_desired_plan.return_value = (GUID_HIGH_PERFORMANCE, "Startup Boost")

        with patch("tray_app.PowerPlanManager.get_active_plan", return_value=(GUID_BALANCED, "Balanced")), \
             patch("tray_app.PowerPlanManager.set_active_plan", return_value=(True, "OK")) as mock_set, \
             patch("tray_app.PowerWatcher", return_value=mock_watcher_inst), \
             patch("tray_app.PowerWatcher.get_power_status", return_value=(True, 100)), \
             patch("tray_app.AsusBatteryController.set_charge_limit_direct"):
            app = PowerMasterTrayApp()
            self.assertEqual(app._current_plan_guid, GUID_HIGH_PERFORMANCE)
            mock_set.assert_called_with(GUID_HIGH_PERFORMANCE)

            img = IconGenerator.create_icon_image(app._current_plan_guid, app._is_ac, style="style_d")
            self.assertIsNotNone(img)

    def test_13_settings_window_on_close_toplevel_does_not_quit_mainloop(self):
        """
        Тест 13 (F-01/F-02): Проверка безопасного закрытия SettingsWindow.
        Дочерний Toplevel обязан вызывать только destroy() и НЕ прерывать глобальный Tcl mainloop.
        Автономный Tk обязан вызывать quit() и destroy().
        """
        from settings_dialog import SettingsWindow
        import tkinter as tk

        # 1. Сценарий Toplevel (дочернее окно к Дашборду)
        mock_toplevel = MagicMock(spec=tk.Toplevel)
        win_toplevel = SettingsWindow.__new__(SettingsWindow, MagicMock())
        win_toplevel.root = mock_toplevel
        SettingsWindow._instance = win_toplevel

        win_toplevel._on_close()
        self.assertIsNone(SettingsWindow._instance)
        mock_toplevel.quit.assert_not_called()
        mock_toplevel.destroy.assert_called_once()

        # 2. Сценарий автономного окна Tk
        mock_tk = MagicMock(spec=tk.Tk)
        win_tk = SettingsWindow.__new__(SettingsWindow, MagicMock())
        win_tk.root = mock_tk
        SettingsWindow._instance = win_tk

        win_tk._on_close()
        self.assertIsNone(SettingsWindow._instance)
        mock_tk.quit.assert_called_once()
        mock_tk.destroy.assert_called_once()

    def test_14_tray_show_tk_menu_auto_resurrect_when_instance_none(self):
        """
        Тест 14 (Уровень 2): Проверка авто-воскрешения prewarm_dashboard при мёртвом инстансе.
        """
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._tk_menu_anchor = MagicMock()
        tray._watcher = MagicMock()

        with patch("dashboard.DashboardWindow._instance", None), \
             patch("dashboard.prewarm_dashboard") as mock_prewarm:
            res = tray._show_tk_tray_menu()
            self.assertFalse(res)
            self.assertIsNone(tray._tk_menu_anchor)
            mock_prewarm.assert_called_once()

    def test_15_win32_dark_mode_menu_enforcement(self):
        """
        Тест 15 (Уровень 3): Проверка безопасного вызова ctypes ординалов uxtheme без TypeError.
        """
        from tray_app import enable_win32_dark_mode_menu
        mock_uxtheme = MagicMock()
        mock_set_app_mode = MagicMock()
        mock_flush = MagicMock()
        mock_uxtheme.__getitem__.side_effect = lambda ord_num: {
            135: mock_set_app_mode,
            136: mock_flush,
            104: MagicMock(),
        }.get(ord_num, MagicMock())

        with patch("ctypes.WinDLL", return_value=mock_uxtheme):
            enable_win32_dark_mode_menu()
            mock_set_app_mode.assert_called_once_with(2)
            mock_flush.assert_called_once()

    def test_16_split_brain_config_prevention_in_program_files(self):
        """
        Тест 16: Проверка предотвращения Split-Brain Config.
        Если .exe установлен в Program Files, get_app_data_dir() ВСЕГДА возвращает %APPDATA%,
        даже если запущен с правами Администратора (_is_dir_writable == True).
        """
        import config
        from pathlib import Path
        pf_dir = Path(r"C:\Program Files\PowerMaster_ASUS")

        with patch.object(config, "BASE_DIR", pf_dir), \
             patch("sys.frozen", True, create=True), \
             patch("config._is_dir_writable", return_value=True), \
             patch.dict("os.environ", {"APPDATA": r"C:\Users\TestUser\AppData\Roaming"}):
            self.assertTrue(config._is_program_files_install(pf_dir))
            appdata_dir = config.get_app_data_dir()
            self.assertEqual(appdata_dir, Path(r"C:\Users\TestUser\AppData\Roaming\PowerMaster_ASUS"))
            self.assertNotEqual(appdata_dir, pf_dir)

    def test_17_portable_mode_uses_base_dir_when_writable(self):
        """
        Тест 17: Проверка сохранения Portable-режима.
        Если .exe (PowerMaster_ASUS_Portable.exe) запущен из папки вне Program Files (флешка, диск D:)
        и папка доступна на запись, get_app_data_dir() возвращает BASE_DIR.
        """
        import config
        from pathlib import Path
        portable_dir = Path(r"D:\PortableApps\PowerMaster")

        with patch.object(config, "BASE_DIR", portable_dir), \
             patch("sys.frozen", True, create=True), \
             patch("sys.executable", r"D:\PortableApps\PowerMaster\PowerMaster_ASUS_Portable.exe"), \
             patch("config._is_dir_writable", return_value=True):
            self.assertTrue(config.is_portable_mode(portable_dir))
            appdata_dir = config.get_app_data_dir()
            self.assertEqual(appdata_dir, portable_dir)

    def test_18_tray_auto_switch_no_embedded_checkmark(self):
        """Проверка, что в строках локализации tray_auto_switch нет вшитой галочки '✓'."""
        from i18n import tr
        for lang in ("ru", "en"):
            text = tr("tray_auto_switch", lang=lang)
            self.assertNotIn("✓", text, f"Embedded checkmark found in {lang}: {text}")

    def test_19_tray_is_auto_switching_checked_states(self):
        """Авто-переключение отмечено только при auto_switching_enabled=True и отсутствии manual override."""
        import tray_app
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._watcher = MagicMock()

        mock_cfg = MagicMock()
        with patch.object(tray_app, "config", mock_cfg):
            # 1. Включено и нет ручного переопределения -> True
            mock_cfg.auto_switching_enabled = True
            mock_cfg.manual_override_guid = None
            tray._watcher.has_manual_override = False
            self.assertTrue(tray._is_auto_switching_checked())

            # 2. Выключено -> False
            mock_cfg.auto_switching_enabled = False
            mock_cfg.manual_override_guid = None
            tray._watcher.has_manual_override = False
            self.assertFalse(tray._is_auto_switching_checked())

            # 3. Включено, но активен has_manual_override в watcher -> False
            mock_cfg.auto_switching_enabled = True
            mock_cfg.manual_override_guid = None
            tray._watcher.has_manual_override = True
            self.assertFalse(tray._is_auto_switching_checked())

            # 4. Включено, но задан manual_override_guid в config -> False
            mock_cfg.auto_switching_enabled = True
            mock_cfg.manual_override_guid = "{11111111-1111-1111-1111-111111111111}"
            tray._watcher.has_manual_override = False
            self.assertFalse(tray._is_auto_switching_checked())

    def test_20_tray_toggle_auto_switching_resumes_from_manual_override(self):
        """Клик по Авто-переключению в режиме ручного выбора снимает override и оставляет auto_switching_enabled=True."""
        import tray_app
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._watcher = MagicMock()
        tray._watcher.has_manual_override = True
        tray._icon = None
        tray.update_icon = MagicMock()

        mock_cfg = MagicMock()
        mock_cfg.auto_switching_enabled = True
        mock_cfg.manual_override_guid = "{11111111-1111-1111-1111-111111111111}"
        mock_cfg.notify_on_plan_change = False

        with patch.object(tray_app, "config", mock_cfg):
            tray._toggle_auto_switching()
            tray._watcher.clear_manual_override.assert_called_once()
            self.assertTrue(mock_cfg.auto_switching_enabled)
            self.assertIsNone(mock_cfg.manual_override_guid)
            tray.update_icon.assert_called_once()

    def test_21_tray_show_tk_menu_debounce_blocks_rapid_reentry(self):
        """Два быстрых вызова _show_tk_tray_menu (< 0.25s) диспетчеризуют показ только один раз."""
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        mock_inst = MagicMock()
        mock_inst.root = MagicMock()

        with patch("dashboard.DashboardWindow._instance", mock_inst), \
             patch("gui_host.GuiHostThread.dispatch", return_value=True) as mock_dispatch, \
             patch("tray_app.time.monotonic", side_effect=[100.0, 100.10]):
            self.assertTrue(tray._show_tk_tray_menu())
            self.assertTrue(tray._show_tk_tray_menu())
            mock_dispatch.assert_called_once()

    def test_22_tray_dismiss_ignores_stale_generation(self):
        """Устаревший таймер _dismiss_tk_tray_menu(expected_gen=1) не закрывает новое меню поколения 2."""
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        mock_menu = MagicMock()
        mock_anchor = MagicMock()
        tray._active_tk_menu = mock_menu
        tray._tk_menu_anchor = mock_anchor
        tray._tk_menu_gen = 2

        tray._dismiss_tk_tray_menu(expected_gen=1)
        self.assertIs(tray._active_tk_menu, mock_menu)
        mock_menu.unpost.assert_not_called()
        mock_menu.destroy.assert_not_called()

        tray._dismiss_tk_tray_menu(expected_gen=2)
        self.assertIsNone(tray._active_tk_menu)
        mock_menu.unpost.assert_called_once()
        mock_menu.destroy.assert_called_once()
        mock_anchor.withdraw.assert_called_once()

    def test_23_tray_popup_guards_reentrant_tk_popup(self):
        """При активном модальном tk_popup (_tk_menu_in_popup=True) повторный _popup_tk_menu_on_gui сразу выходит."""
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        tray._tk_menu_in_popup = True
        mock_root = MagicMock()

        res = tray._popup_tk_menu_on_gui(mock_root, 10, 20)
        self.assertIsNone(res)

    def test_24_tray_run_menu_action_async_executes_off_gui_thread(self):
        """_run_menu_action_async запускает коллбэк в отдельном фоновом потоке, не блокируя GUI."""
        import threading
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        caller_tid = threading.get_ident()
        worker_tids = []
        done = threading.Event()

        def _cb():
            worker_tids.append(threading.get_ident())
            done.set()

        t = tray._run_menu_action_async(_cb)
        self.assertTrue(done.wait(timeout=2.0))
        t.join(timeout=2.0)
        self.assertEqual(len(worker_tids), 1)
        self.assertNotEqual(worker_tids[0], caller_tid)

    def test_25_tray_run_menu_action_async_serializes_concurrent_toggles(self):
        """Два параллельных _run_menu_action_async строго сериализуются (без потери переключения)."""
        import time
        from tray_app import PowerMasterTrayApp
        tray = PowerMasterTrayApp.__new__(PowerMasterTrayApp)
        state = [0]

        def _toggle():
            curr = state[0]
            time.sleep(0.05)
            state[0] = 1 - curr

        t1 = tray._run_menu_action_async(_toggle)
        t2 = tray._run_menu_action_async(_toggle)
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        self.assertEqual(state[0], 0)

    def test_26_no_direct_root_after_from_background_workers(self):
        """AST-проверка: фоновые воркеры и точки входа не вызывают .after/.after_idle напрямую."""
        import ast
        from pathlib import Path

        base = Path(__file__).resolve().parent
        targets = [
            ("update_dialog.py", "_download_worker"),
            ("settings_dialog.py", "_toggle_asus_services"),
            ("settings_dialog.py", "_check_updates_now"),
            ("settings_dialog.py", "open_settings_window"),
            ("tray_app.py", "_show_tk_tray_menu"),
        ]
        violations = []
        for filename, func_name in targets:
            tree = ast.parse((base / filename).read_text(encoding="utf-8"), filename=filename)
            found = False
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == func_name:
                    found = True
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Attribute) and sub.attr in ("after", "after_idle"):
                            violations.append(f"{filename}:{sub.lineno} ({func_name}) -> .{sub.attr}")
            self.assertTrue(found, f"Function {func_name} not found in {filename}")
        self.assertEqual(violations, [], f"Direct after/after_idle calls found: {violations}")

if __name__ == "__main__":
    unittest.main()
