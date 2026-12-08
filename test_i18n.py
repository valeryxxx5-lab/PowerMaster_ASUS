"""
Unit tests for dynamic internationalization (i18n) module in PowerMaster ASUS v0.2.63-beta.
"""
import unittest
from unittest.mock import MagicMock, patch
from config import GUID_HIGH_PERFORMANCE, GUID_BALANCED, GUID_POWER_SAVER
import i18n
from i18n import tr, t, get_lang, get_plan_name, STRINGS


class TestI18nModule(unittest.TestCase):
    def test_tr_basic_ru_and_en(self):
        self.assertEqual(tr("dashboard_title", lang="ru"), "Панель управления")
        self.assertEqual(tr("dashboard_title", lang="en"), "Dashboard")
        self.assertEqual(t("btn_settings", lang="ru"), "⚙️ Настройки...")
        self.assertEqual(t("btn_settings", lang="en"), "⚙️ Settings...")

    def test_tr_formatting_placeholders(self):
        res_ru = tr("tray_status_label", lang="ru", ver="0.2.63-beta", rights="Админ")
        self.assertIn("v0.2.63-beta", res_ru)
        self.assertIn("Админ", res_ru)

        res_en = tr("tray_status_label", lang="en", ver="0.2.63-beta", rights="Admin")
        self.assertIn("v0.2.63-beta", res_en)
        self.assertIn("Admin", res_en)

    def test_tr_missing_key_fallback(self):
        self.assertEqual(tr("non_existent_key", default="CustomFallback"), "CustomFallback")
        self.assertEqual(tr("non_existent_key_without_default"), "non_existent_key_without_default")

    def test_get_lang_resilience(self):
        # Normal dict
        self.assertEqual(get_lang({"language": "en"}), "en")
        self.assertEqual(get_lang({"language": "RU"}), "ru")
        self.assertEqual(get_lang({"language": "invalid"}), "ru")
        self.assertEqual(get_lang({}), "ru")

        # Mock object (safely handled without returning MagicMock)
        mock_cfg = MagicMock()
        self.assertEqual(get_lang(mock_cfg), "ru")

        # Object with language attribute
        class Cfg:
            language = "en"
        self.assertEqual(get_lang(Cfg()), "en")

    def test_get_plan_name_localized(self):
        self.assertEqual(get_plan_name(GUID_HIGH_PERFORMANCE, lang="ru"), "Высокая производительность")
        self.assertEqual(get_plan_name(GUID_HIGH_PERFORMANCE, lang="en"), "High Performance")
        self.assertEqual(get_plan_name(GUID_BALANCED, lang="ru"), "Сбалансированная")
        self.assertEqual(get_plan_name(GUID_BALANCED, lang="en"), "Balanced")
        self.assertEqual(get_plan_name(GUID_POWER_SAVER, lang="ru"), "Экономия энергии")
        self.assertEqual(get_plan_name(GUID_POWER_SAVER, lang="en"), "Power Saver")

    def test_all_keys_symmetric_ru_en(self):
        ru_keys = set(STRINGS["ru"].keys())
        en_keys = set(STRINGS["en"].keys())
        diff_ru_en = ru_keys - en_keys
        diff_en_ru = en_keys - ru_keys
        self.assertEqual(diff_ru_en, set(), f"Keys in RU but missing in EN: {diff_ru_en}")
        self.assertEqual(diff_en_ru, set(), f"Keys in EN but missing in RU: {diff_en_ru}")

    def test_no_cyrillic_in_en_strings(self):
        """Verifies that no English dictionary entries contain accidental Cyrillic characters."""
        cyrillic_keys = []
        for key, val in STRINGS["en"].items():
            if any(0x0400 <= ord(c) <= 0x04FF for c in val):
                cyrillic_keys.append((key, val))
        self.assertEqual(cyrillic_keys, [], f"Found Cyrillic in English strings: {cyrillic_keys}")

    def test_dynamic_battery_and_fan_labels_english(self):
        """Verifies that dynamic battery and fan profile strings produce pure English text."""
        from dashboard import DashboardWindow
        win = DashboardWindow.__new__(DashboardWindow)
        win.config = MagicMock()
        win.config.language = "en"
        win.config.battery_charge_limit = 60
        win.battery_lbl = MagicMock()
        win.header_status_lbl = MagicMock()

        # Mock psutil battery sensor
        mock_battery = MagicMock()
        mock_battery.percent = 80
        mock_battery.power_plugged = True

        with patch("psutil.sensors_battery", return_value=mock_battery):
            win._update_battery_label()

        # Capture the text passed to battery_lbl.config
        call_kwargs = win.battery_lbl.config.call_args[1]
        text_val = call_kwargs.get("text", "")
        self.assertIn("Limit: 60%", text_val)
        self.assertIn("not charging", text_val)
        self.assertFalse(any(0x0400 <= ord(c) <= 0x04FF for c in text_val), f"Cyrillic in battery label: {text_val}")

    def test_tray_toasts_localized_english(self):
        """Verifies that tray toast notifications produce pure English text."""
        import tray_app
        from tray_app import PowerMasterTrayApp
        with patch("tray_app.PowerPlanManager.get_active_plan", return_value=(GUID_BALANCED, "Balanced")), \
             patch("tray_app.PowerWatcher"), \
             patch("tray_app.IconGenerator.create_icon_image"), \
             patch("tray_app.is_admin", return_value=False), \
             patch.object(type(tray_app.config), "notify_on_plan_change", True):
            app = PowerMasterTrayApp()
            app._icon = MagicMock()
            app.update_icon = MagicMock()

            # Test auto-switch notification in EN
            with patch("tray_app.get_lang", return_value="en"):
                app._toggle_auto_switching()
                toast_msg = app._icon.notify.call_args[0][0]
                self.assertIn("Auto-switch", toast_msg)
                self.assertFalse(any(0x0400 <= ord(c) <= 0x04FF for c in toast_msg), f"Cyrillic in toast: {toast_msg}")


class TestDynamicLanguageSwitching(unittest.TestCase):
    @patch("dashboard.DynamicCpuTelemetry")
    @patch("dashboard.GpuTelemetry")
    def test_dashboard_reload_language(self, mock_gpu, mock_cpu):
        from dashboard import DashboardWindow
        win = DashboardWindow.__new__(DashboardWindow)
        win.config = MagicMock()
        win.config.language = "en"
        win.tray_app = None
        win.root = MagicMock()

        # Mock all dynamic and static widgets
        win.btn_settings = MagicMock()
        win.btn_resume_auto = MagicMock()
        win.btn_hide = MagicMock()
        win.theme_label_widget = MagicMock()
        win.scale_label_widget = MagicMock()
        win.mode_card_title_lbl = MagicMock()
        win.quick_switch_title_lbl = MagicMock()
        win.btn_turbo = MagicMock()
        win.btn_balance = MagicMock()
        win.btn_eco = MagicMock()
        win.telemetry_title_lbl = MagicMock()
        win.cpu_card_title_lbl = MagicMock()
        win.cpu_util_lbl_title = MagicMock()
        win.cpu_freq_lbl_title = MagicMock()
        win.cpu_temp_lbl_title = MagicMock()
        win.gpu_card_title_lbl = MagicMock()
        win.gpu_util_lbl_title = MagicMock()
        win.gpu_freq_lbl_title = MagicMock()
        win.gpu_temp_lbl_title = MagicMock()
        win._update_ui_state = MagicMock()
        win._update_toggles_ui = MagicMock()
        win._poll_telemetry = MagicMock()

        # Call reload_language
        win.reload_language()

        # Assert title updated to English
        from config import APP_TITLE, APP_VERSION
        win.root.title.assert_called_with(f"{APP_TITLE} v{APP_VERSION} - Dashboard")
        # Assert buttons and labels received English strings
        win.btn_settings.configure.assert_called_with(text="⚙️ Settings...")
        win.mode_card_title_lbl.configure.assert_called_with(text="Current Mode")
        win.quick_switch_title_lbl.configure.assert_called_with(text="Quick Switch:")
        win.btn_turbo.configure.assert_called_with(text="⚡ Turbo / High")
        win.btn_balance.configure.assert_called_with(text="⚖️ Balance")
        win.btn_eco.configure.assert_called_with(text="🍃 Eco / Quiet")
        win.telemetry_title_lbl.configure.assert_called_with(text="System Telemetry")
        win.cpu_card_title_lbl.configure.assert_called_with(text="🔹 Processor (CPU)")
        win.gpu_card_title_lbl.configure.assert_called_with(text="🔸 Graphics Card (GPU)")
        win._update_ui_state.assert_called_once()
        win._poll_telemetry.assert_called_once()

    def test_tray_app_on_settings_saved_language(self):
        from tray_app import PowerMasterTrayApp
        with patch("tray_app.PowerPlanManager.get_active_plan", return_value=(GUID_BALANCED, "Balanced")), \
             patch("tray_app.PowerWatcher"), \
             patch("tray_app.IconGenerator.create_icon_image"), \
             patch("tray_app.is_admin", return_value=False):
            app = PowerMasterTrayApp()
            app._icon = MagicMock()
            app.build_menu = MagicMock(return_value="mocked_menu")
            app.update_icon = MagicMock()

            # Mock an active dashboard
            mock_dashboard = MagicMock()
            mock_dashboard.root = MagicMock()
            def mock_after(ms, func):
                func()
            mock_dashboard.root.after = MagicMock(side_effect=mock_after)

            with patch("dashboard.DashboardWindow._instance", mock_dashboard):
                app._on_settings_saved({"language": "en"})

                # Verify menu was rebuilt, icon updated, and dashboard notified
                app.build_menu.assert_called_once()
                self.assertEqual(app._icon.menu, "mocked_menu")
                app.update_icon.assert_called_once()
                mock_dashboard.root.after.assert_called_once()
                mock_dashboard.reload_language.assert_called_once()


if __name__ == "__main__":
    unittest.main()
