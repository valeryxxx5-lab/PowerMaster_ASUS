"""
PowerMaster_ASUS - Centralized Internationalization (i18n) Module (RU / EN).
Provides zero-hardcoded-string translation lookup and dynamic runtime language switching.
"""

from __future__ import annotations
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger("PowerMaster.i18n")

from config import (
    GUID_HIGH_PERFORMANCE,
    GUID_BALANCED,
    GUID_POWER_SAVER,
    config,
)

PLAN_NAMES_I18N: Dict[str, Dict[str, str]] = {
    "ru": {
        GUID_HIGH_PERFORMANCE: "Высокая производительность",
        GUID_BALANCED: "Сбалансированная",
        GUID_POWER_SAVER: "Экономия энергии",
    },
    "en": {
        GUID_HIGH_PERFORMANCE: "High Performance",
        GUID_BALANCED: "Balanced",
        GUID_POWER_SAVER: "Power Saver",
    },
}

STRINGS: Dict[str, Dict[str, str]] = {
    "ru": {       'asus_err_title': 'Ошибка изменения служб',
        'asus_op_cancelled': 'Операция отменена.',
        'asus_op_completed': 'Операция со службами успешно завершена!',
        'asus_op_in_progress': '⏳ Выполнение операции...',
        'asus_services_disabled': '✅ Службы ASUS отключены и нейтрализованы',
        'asus_services_disabled_success': 'Службы ASUS успешно остановлены и отключены!',
        'asus_services_enabled_success': 'Службы ASUS успешно включены и запущены!',
        'asus_services_none': 'ℹ️ Службы ASUS не установлены в системе',
        'asus_services_running': '⚠️ Работают службы ASUS: {count} шт. (могут сбрасывать лимит батареи)',
        'asus_services_title': 'Службы ASUS (конфликтующие с PowerMaster):',
        'asus_status_unavailable': 'Статус недоступен: {err}',
        'auto_switching': 'Включить авто-переключение планов питания (FSM правила)',
        'battery_note': 'ℹ️ Если батарея уже заряжена на 100%, отключите зарядку и дайте разрядиться ниже лимита. '
                        'Ноутбук не разряжает батарею от сети.',
        'battery_popup_msg': 'Выберите аппаратный лимит заряда аккумулятора:',
        'battery_popup_success': 'Лимит заряда батареи установлен на {limit}%.',
        'battery_popup_title': 'Лимит заряда батареи ASUS',
        'btn_add_dir': '+ Добавить папку...',
        'btn_add_proc': '+ Добавить процесс',
        'btn_balanced': '⚖️ Баланс',
        'btn_cancel': 'Отмена',
        'btn_check_updates': '🔍 Проверить обновления сейчас',
        'btn_close': 'Закрыть',
        'btn_disable_asus_services': '🛑 Отключить службы ASUS',
        'btn_eco': '🍃 Эко / Тихий',
        'btn_enable_asus_services': '🔄 Включить службы ASUS',
        'btn_minimize': 'Свернуть в трей',
        'btn_paste': '📋 Вставить',
        'btn_remove_dir': '- Удалить папку',
        'btn_remove_proc': '- Удалить',
        'btn_resume_auto': '⚡ Возобновить авторежим',
        'btn_resume_auto_footer': '⚡ Возобновить авторежим',
        'btn_resume_auto_inline': '⚡ Авто',
        'btn_save': 'Сохранить и применить',
        'btn_settings': '⚙️ Настройки...',
        'btn_turbo': '⚡ Turbo / Высокая',
        'charge_limit': 'Лимит заряда батареи ASUS:',
        'charging': 'заряжается',
        'cpu_title': '🔹 Процессор (ЦП)',
        'current_mode': 'Текущий режим',
        'dashboard_title': 'Панель управления',
        'energy_saver_off': '🍃 Энергосбережение [ВЫКЛ]',
        'energy_saver_on': '🍃 Энергосбережение [ВКЛ]',
        'fan_balanced': 'Сбалансированный',
        'fan_eco': 'Тихий / Эко',
        'fan_turbo': 'Турбо / Максимум',
        'frequency': 'Частота:',
        'fsm_auto_managed': 'Управляется автоматически (FSM)',
        'fsm_manual': 'Ручной режим',
        'fsm_manual_disabled': 'Ручной выбор (авто-режим выключен)',
        'fsm_manual_override': 'Ручной выбор (переопределено)',
        'fsm_unknown_mode': 'Неизвестный режим',
        'game_dirs': 'Отслеживаемые каталоги игр:',
        'game_procs': 'Исполняемые файлы игр (.exe):',
        'github_token': 'GitHub Token (для обновлений из приватного репозитория):',
        'gpu_title': '🔸 Видеокарта (ГП)',
        'icon_style': 'Стиль иконки в системном трее:',
        'icon_style_a': '⚡ Неоновое кольцо с молнией (Адаптивное)',
        'icon_style_b': '🔋 Минималистичный индикатор батареи',
        'icon_style_c': '🛡️ Классический щит ASUS TUF / ROG',
        'icon_style_d': '🚀 Увеличенный силуэт (Скорость: Ракета / Авто / Вело)',
        'icon_style_tile': '🔲 Огромная (Сплошная плитка - стиль Antigravity)',
        'idle_timeout': 'Таймер системного простоя (минуты):',
        'language': 'Язык интерфейса (Language):',
        'latest_version_installed': 'У вас установлена последняя версия!',
        'lbl_profile_prefix': 'Профиль:',
        'limit_label': 'Лимит:',
        'menu_clear': 'Очистить',
        'menu_copy': 'Копировать',
        'menu_paste': 'Вставить',
        'not_charging': 'не заряжается',
        'notify_battery_limit': 'Лимит заряда батареи установлен: {limit}%',
        'notify_battery_limit_err': 'Не удалось установить лимит: {err}',
        'notify_change': 'Всплывающие уведомления при смене плана питания',
        'notify_plan_switched': 'План питания переключен: {plan}',
        'power_source_ac': 'Сеть (AC)',
        'power_source_dc': 'Батарея (DC)',
        'preview': 'Предпросмотр иконки:',
        'quick_switch': 'Быстрое переключение:',
        'ram_label': '📊 ОЗУ:',
        'resumed_auto_msg': 'Автоматический режим успешно возобновлен!\nРучные ограничения сброшены.',
        'saved_success': 'Настройки успешно сохранены и применены!',
        'scale_label': '🔍 Масштаб: ',
        'scale_mode_huge': 'Большой',
        'scale_mode_large': 'Крупный',
        'scale_mode_standard': 'Стандартный',
        'settings_title': 'Настройки',
        'status_disabled': 'ОТКЛЮЧЕНО',
        'status_enabled': 'ВКЛЮЧЕНО',
        'status_paused_manual': 'ПАУЗА (Ручной режим)',
        'tab_appearance': '🎨 Внешний вид',
        'tab_games': '🎮 Игры и процессы',
        'tab_system': '⚙️ Система и Язык',
        'telemetry_title': 'Телеметрия системы',
        'temperature': 'Температура:',
        'theme_label': '🎨 Тема: ',
        'title': 'PowerMaster ASUS - Настройки',
        'toast_auto_resumed': 'Авто-режим возобновлен. Динамические правила активны.',
        'toast_auto_switch': 'Авто-переключение планов: {status}',
        'toast_autostart_mode': 'Режим автозапуска: {mode}',
        'toast_energy_saver': 'Энергосбережение Windows: {status}',
        'toast_menu_scale': 'Размер текста меню: {mode}',
        'toast_notifications_on': 'Всплывающие уведомления включены.',
        'toast_ui_theme': 'Тема оформления: {theme}',
        'tray_auto_switch': '🔄 Авто-переключение планов',
        'tray_autostart': '🚀 Автозагрузка',
        'tray_battery_limit': '🔋 Лимит заряда батареи',
        'tray_check_updates': '🔍 Проверить обновления...',
        'tray_dashboard': '📊 Панель управления',
        'tray_energy_saver': '🍃 Энергосбережение Windows',
        'tray_exit': '🚪 Выход',
        'tray_icon_battery': '🔋 Минималистичный индикатор батареи',
        'tray_icon_ring': '⚡ Неоновое кольцо с молнией (Адаптивное)',
        'tray_icon_shield': '🛡️ Классический щит ASUS TUF / ROG',
        'tray_icon_speed': '🚀 Увеличенный силуэт (Скорость: Ракета / Авто / Вело)',
        'tray_icon_style': '🎨 Стиль и размер иконки',
        'tray_icon_tile': '🔲 Огромная (Сплошная плитка - стиль Antigravity)',
        'tray_notifications': '🔔 Всплывающие уведомления',
        'tray_power_plans': '⚡ Планы питания ({mode})',
        'tray_power_plans_auto': 'Авто',
        'tray_power_plans_manual': 'Ручной',
        'tray_restart': '🔄 Перезапустить программу',
        'tray_restart_admin': '🛡️ Перезапустить с правами Администратора',
        'tray_rights_admin': 'Админ',
        'tray_rights_user': 'Обычные права',
        'tray_running_admin': '🛡️ Запущен с правами Администратора',
        'tray_settings': '⚙️ Настройки...',
        'tray_status_label': 'PowerMaster ASUS TUF v{ver} ({rights})',
        'tray_text_huge': 'Огромный (150%)',
        'tray_text_large': 'Крупный (125%)',
        'tray_text_size': '🔤 Размер текста меню',
        'tray_text_standard': 'Стандартный (100%)',
        'tray_theme': '🎨 Тема оформления',
        'tray_theme_cyber': 'TUF Cyber Dark (Игровая)',
        'tray_theme_minimal': 'Clean Minimalist (Нейтральная)',
        'tray_theme_oled': 'High-Contrast OLED (Контрастная)',
        'tray_tooltip_ac': 'Сеть: AC (220V)',
        'tray_tooltip_charging': 'заряжается',
        'tray_tooltip_dc': 'Питание: Батарея (DC)',
        'tray_tooltip_limit': 'Лимит',
        'tray_tooltip_manual': ' (Ручной)',
        'tray_tooltip_not_charging': 'не заряжается',
        'tray_tooltip_plan': 'План',
        'tray_update_available': '🚀 Доступно обновление {tag}!',
        'ui_scale': 'Масштаб интерфейса и шрифтов:',
        'ui_scale_100': '100% (Стандартный)',
        'ui_scale_125': '125% (Увеличенный)',
        'ui_scale_150': '150% (Огромный / Крупный)',
        'ui_theme': 'Тема оформления интерфейса:',
        'ui_theme_cyber': 'TUF Cyber Dark (Игровая)',
        'ui_theme_light': 'Light Modern (Светлая)',
        'ui_theme_minimal': 'Clean Minimalist (Нейтральная)',
        'ui_theme_oled': 'High-Contrast OLED (Высокий контраст)',
        'update_dialog_btn_cancel': 'Позже',
        'update_dialog_btn_download': 'Скачать и установить',
        'update_dialog_header': 'Доступна новая версия: {tag}',
        'update_dialog_notes': 'Список изменений:',
        'update_dialog_title': 'Доступно обновление',
        'update_err_launch': 'Не удалось запустить установщик:\n{path}\nЗапустите файл вручную.',
        'update_err_title': 'Ошибка обновления',
        'update_status_complete': 'Загрузка завершена! Запуск установщика...',
        'update_status_downloading': 'Подключение к защищенному серверу и скачивание...',
        'update_status_error': 'Ошибка загрузки.',
        'update_status_progress': 'Скачано: {mb_down:.1f} MB из {mb_tot:.1f} MB ({pct:.0f}%)',
        'update_status_running': 'Установщик запущен!\nПриложение закроется и перезапустится автоматически...',
        'utilization': 'Утилизация:',
        'vram_label': '🎮 VRAM:'},
    "en": {       'asus_err_title': 'Service Modification Error',
        'asus_op_cancelled': 'Operation cancelled.',
        'asus_op_completed': 'ASUS services operation completed successfully!',
        'asus_op_in_progress': '⏳ Operation in progress...',
        'asus_services_disabled': '✅ ASUS services disabled and neutralized',
        'asus_services_disabled_success': 'ASUS services successfully stopped and disabled!',
        'asus_services_enabled_success': 'ASUS services successfully enabled and started!',
        'asus_services_none': 'ℹ️ ASUS services not found on system',
        'asus_services_running': '⚠️ ASUS services running: {count} (may override battery limit)',
        'asus_services_title': 'ASUS Services (conflicting with PowerMaster):',
        'asus_status_unavailable': 'Status unavailable: {err}',
        'auto_switching': 'Enable automatic power plan switching (FSM rules)',
        'battery_note': 'ℹ️ If battery is at 100%, unplug charger to discharge below threshold. Laptop does not '
                        'actively drain on AC.',
        'battery_popup_msg': 'Select hardware battery charge limit threshold:',
        'battery_popup_success': 'Battery limit set to {limit}%.',
        'battery_popup_title': 'ASUS Battery Charge Limit',
        'btn_add_dir': '+ Add Folder...',
        'btn_add_proc': '+ Add Process',
        'btn_balanced': '⚖️ Balance',
        'btn_cancel': 'Cancel',
        'btn_check_updates': '🔍 Check for updates now',
        'btn_close': 'Close',
        'btn_disable_asus_services': '🛑 Disable ASUS Services',
        'btn_eco': '🍃 Eco / Quiet',
        'btn_enable_asus_services': '🔄 Enable ASUS Services',
        'btn_minimize': 'Minimize to Tray',
        'btn_paste': '📋 Paste',
        'btn_remove_dir': '- Remove Folder',
        'btn_remove_proc': '- Remove',
        'btn_resume_auto': '⚡ Resume Auto Mode',
        'btn_resume_auto_footer': '⚡ Resume Auto Mode',
        'btn_resume_auto_inline': '⚡ Auto',
        'btn_save': 'Save & Apply',
        'btn_settings': '⚙️ Settings...',
        'btn_turbo': '⚡ Turbo / High',
        'charge_limit': 'ASUS Battery Charge Limit:',
        'charging': 'charging',
        'cpu_title': '🔹 Processor (CPU)',
        'current_mode': 'Current Mode',
        'dashboard_title': 'Dashboard',
        'energy_saver_off': '🍃 Energy Saver [OFF]',
        'energy_saver_on': '🍃 Energy Saver [ON]',
        'fan_balanced': 'Balanced',
        'fan_eco': 'Quiet / Eco',
        'fan_turbo': 'Turbo / Maximum',
        'frequency': 'Frequency:',
        'fsm_auto_managed': 'Auto-managed (FSM)',
        'fsm_manual': 'Manual override',
        'fsm_manual_disabled': 'Manual Selection (Auto Mode Disabled)',
        'fsm_manual_override': 'Manual Selection (Overridden)',
        'fsm_unknown_mode': 'Unknown Mode',
        'game_dirs': 'Monitored Game Directories:',
        'game_procs': 'Monitored Game Executables (.exe):',
        'github_token': 'GitHub Token (for private repository updates):',
        'gpu_title': '🔸 Graphics Card (GPU)',
        'icon_style': 'System Tray Icon Style:',
        'icon_style_a': '⚡ Neon Dynamic Ring with Lightning',
        'icon_style_b': '🔋 Minimal Battery Percentage Gauge',
        'icon_style_c': '🛡️ Classic ASUS TUF / ROG Shield',
        'icon_style_d': '🚀 Large Silhouette (Speed: Rocket / Car / Bike)',
        'icon_style_tile': '🔲 Huge Icon (Solid App Tile - Antigravity Style)',
        'idle_timeout': 'Idle Timeout (minutes):',
        'language': 'Interface Language:',
        'latest_version_installed': 'You have the latest version installed!',
        'lbl_profile_prefix': 'Profile:',
        'limit_label': 'Limit:',
        'menu_clear': 'Clear',
        'menu_copy': 'Copy',
        'menu_paste': 'Paste',
        'not_charging': 'not charging',
        'notify_battery_limit': 'Battery charge limit set: {limit}%',
        'notify_battery_limit_err': 'Failed to set battery limit: {err}',
        'notify_change': 'Show notifications on power plan switch',
        'notify_plan_switched': 'Power plan switched: {plan}',
        'power_source_ac': 'AC (Online)',
        'power_source_dc': 'Battery (DC)',
        'preview': 'Icon Preview:',
        'quick_switch': 'Quick Switch:',
        'ram_label': '📊 RAM:',
        'resumed_auto_msg': 'Automatic mode resumed successfully!\nManual overrides cleared.',
        'saved_success': 'Settings saved and applied successfully!',
        'scale_label': '🔍 Scale: ',
        'scale_mode_huge': 'Huge',
        'scale_mode_large': 'Large',
        'scale_mode_standard': 'Standard',
        'settings_title': 'Settings',
        'status_disabled': 'DISABLED',
        'status_enabled': 'ENABLED',
        'status_paused_manual': 'PAUSED (Manual mode)',
        'tab_appearance': '🎨 Appearance',
        'tab_games': '🎮 Games & Processes',
        'tab_system': '⚙️ System & Language',
        'telemetry_title': 'System Telemetry',
        'temperature': 'Temperature:',
        'theme_label': '🎨 Theme: ',
        'title': 'PowerMaster ASUS - Settings',
        'toast_auto_resumed': 'Auto mode resumed. Dynamic rules active.',
        'toast_auto_switch': 'Auto-switch power plans: {status}',
        'toast_autostart_mode': 'Autostart mode: {mode}',
        'toast_energy_saver': 'Windows Energy Saver: {status}',
        'toast_menu_scale': 'Menu text size: {mode}',
        'toast_notifications_on': 'Popup notifications enabled.',
        'toast_ui_theme': 'UI Theme: {theme}',
        'tray_auto_switch': '🔄 Auto-Switch Plans',
        'tray_autostart': '🚀 Autostart',
        'tray_battery_limit': '🔋 Battery Charge Limit',
        'tray_check_updates': '🔍 Check for Updates...',
        'tray_dashboard': '📊 Dashboard',
        'tray_energy_saver': '🍃 Windows Energy Saver',
        'tray_exit': '🚪 Exit',
        'tray_icon_battery': '🔋 Minimal Battery Percentage Gauge',
        'tray_icon_ring': '⚡ Neon Dynamic Ring with Lightning (Adaptive)',
        'tray_icon_shield': '🛡️ Classic ASUS TUF / ROG Shield',
        'tray_icon_speed': '🚀 Large Silhouette (Speed: Rocket / Car / Bike)',
        'tray_icon_style': '🎨 Icon Style & Size',
        'tray_icon_tile': '🔲 Huge (Solid App Tile - Antigravity Style)',
        'tray_notifications': '🔔 Popup Notifications',
        'tray_power_plans': '⚡ Power Plans ({mode})',
        'tray_power_plans_auto': 'Auto',
        'tray_power_plans_manual': 'Manual',
        'tray_restart': '🔄 Restart Application',
        'tray_restart_admin': '🛡️ Restart as Administrator',
        'tray_rights_admin': 'Admin',
        'tray_rights_user': 'Standard User',
        'tray_running_admin': '🛡️ Running as Administrator',
        'tray_settings': '⚙️ Settings...',
        'tray_status_label': 'PowerMaster ASUS TUF v{ver} ({rights})',
        'tray_text_huge': 'Huge (150%)',
        'tray_text_large': 'Large (125%)',
        'tray_text_size': '🔤 Menu Text Size',
        'tray_text_standard': 'Standard (100%)',
        'tray_theme': '🎨 Theme',
        'tray_theme_cyber': 'TUF Cyber Dark (Gaming)',
        'tray_theme_minimal': 'Clean Minimalist (Neutral)',
        'tray_theme_oled': 'High-Contrast OLED (Contrast)',
        'tray_tooltip_ac': 'Power: AC (Online)',
        'tray_tooltip_charging': 'charging',
        'tray_tooltip_dc': 'Power: Battery (DC)',
        'tray_tooltip_limit': 'Limit',
        'tray_tooltip_manual': ' (Manual)',
        'tray_tooltip_not_charging': 'not charging',
        'tray_tooltip_plan': 'Plan',
        'tray_update_available': '🚀 Update available: {tag}!',
        'ui_scale': 'UI & Font Scaling:',
        'ui_scale_100': '100% (Standard)',
        'ui_scale_125': '125% (Large)',
        'ui_scale_150': '150% (Huge)',
        'ui_theme': 'UI Theme:',
        'ui_theme_cyber': 'TUF Cyber Dark (Gaming)',
        'ui_theme_light': 'Light Modern (Light Theme)',
        'ui_theme_minimal': 'Clean Minimalist (Neutral)',
        'ui_theme_oled': 'High-Contrast OLED (Max Contrast)',
        'update_dialog_btn_cancel': 'Later',
        'update_dialog_btn_download': 'Download & Install',
        'update_dialog_header': 'New version available: {tag}',
        'update_dialog_notes': 'Release Notes:',
        'update_dialog_title': 'Update Available',
        'update_err_launch': 'Failed to launch installer:\n{path}\nPlease run file manually.',
        'update_err_title': 'Update Error',
        'update_status_complete': 'Download complete! Launching installer...',
        'update_status_downloading': 'Connecting to secure server and downloading...',
        'update_status_error': 'Download error.',
        'update_status_progress': 'Downloaded: {mb_down:.1f} MB of {mb_tot:.1f} MB ({pct:.0f}%)',
        'update_status_running': 'Installer launched!\nApp will close and restart automatically...',
        'utilization': 'Utilization:',
        'vram_label': '🎮 VRAM:'}
}


def get_lang(cfg_obj: Any = None) -> str:
    """
    Extracts the normalized language ('ru' or 'en') from config or returns default 'ru'.
    Guaranteed to return either 'ru' or 'en', safe against MagicMock or None.
    """
    target = cfg_obj if cfg_obj is not None else config
    raw_lang = getattr(target, "language", None)
    if not isinstance(raw_lang, str) and hasattr(target, "get"):
        try:
            raw_lang = target.get("language", "ru")
        except Exception:
            raw_lang = "ru"

    if isinstance(raw_lang, str):
        val = raw_lang.strip().lower()
        if val in ("ru", "en"):
            return val
    return "ru"


def tr(key: str, default: Optional[str] = None, lang: Optional[str] = None, cfg_obj: Any = None, **kwargs) -> str:
    """
    Translates key to target language.
    Priority:
    1. lang parameter if valid ('ru' or 'en')
    2. config.language
    3. fallback to 'ru'
    4. fallback to default parameter
    5. fallback to key name
    """
    if lang is None or lang.lower() not in ("ru", "en"):
        lang = get_lang(cfg_obj)
    else:
        lang = lang.lower()

    lang_dict = STRINGS.get(lang, STRINGS["ru"])
    tmpl = lang_dict.get(key)
    if tmpl is None:
        tmpl = STRINGS["ru"].get(key, default if default is not None else key)

    if kwargs:
        try:
            return tmpl.format(**kwargs)
        except Exception as e:
            logger.debug(f"Error formatting i18n string for key '{key}': {e}")
            return tmpl
    return tmpl


# Convenient short alias
t = tr


def get_plan_name(guid: Optional[str], lang: Optional[str] = None, cfg_obj: Any = None) -> str:
    """Returns the localized human-readable name of the power plan."""
    if not guid:
        return "--"
    if lang is None or lang.lower() not in ("ru", "en"):
        lang = get_lang(cfg_obj)
    else:
        lang = lang.lower()

    guid_clean = guid.strip().lower()
    for known_guid, name in PLAN_NAMES_I18N.get(lang, PLAN_NAMES_I18N["ru"]).items():
        if known_guid.lower() == guid_clean:
            return name

    # Fallback to config plan_names if custom GUID
    try:
        cfg = cfg_obj if cfg_obj is not None else config
        if hasattr(cfg, "plan_names"):
            return cfg.plan_names.get(guid, "Неизвестный план" if lang == "ru" else "Unknown Plan")
    except Exception:
        pass
    return "Неизвестный план" if lang == "ru" else "Unknown Plan"
