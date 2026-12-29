# PowerMaster ASUS TUF v0.2.67 — Release Notes / Описание релиза

> **[🇷🇺 Русский](#-на-русском-языке) | [🇬🇧 English](#-in-english)**

---

## 🇷🇺 На русском языке

**PowerMaster ASUS TUF v0.2.67** — релиз стабильности и телеметрии для ноутбуков **ASUS TUF Gaming** (FA506 / FX505) и **ROG** под управлением Windows 10/11 (x64). Включает все исправления и улучшения, проверенные в локальных сборках `v0.2.66.1`–`v0.2.66.4` и двух независимых аудитах Gate 2.

### ⚡ Что нового в v0.2.67

#### 1. Телеметрия видеопамяти (VRAM) и обновлённый макет дашборда
* **Видеопамять NVIDIA (`NVML v2`):** в панели управления напротив строки **ОЗУ** добавлена строка **`🎮 VRAM: X.X / Y.Y GB (Z%)`**. Чтение выполняется через `nvmlDeviceGetMemoryInfo_v2` (без учёта аппаратного резерва драйвера GPU), поэтому значение совпадает с Диспетчером задач Windows 1-в-1; для старых драйверов предусмотрен автоматический откат на `NVML v1`.
* **Исправление загрузки GPU:** вынесены общие ctypes-структуры `_NvmlUtilization`, `_NvmlMemory`, `_NvmlMemoryV2` — устранено несовпадение типов, из-за которого утилизация видеокарты могла отображаться как `-- %`.
* **Выделенная строка батареи:** индикатор заряда и кликабельное меню лимита (60% / 80% / 100%) перенесены в отдельную строку под ОЗУ/VRAM и не обрезаются ни на одном масштабе (100% / 125% / 150%).
* **Защита D3Cold и Deep Idle:** при свёрнутом дашборде (`withdrawn`) `_poll_telemetry()` и `reload_language()` не опрашивают NVML и не перевзводят таймер `after(1500)`, чтобы не будить дискретную видеокарту. Добавлен `nvmlShutdown()` при ошибке получения хэндла GPU после `nvmlInit_v2`.

#### 2. Потокобезопасность Tkinter и стабильность трея (фикс крашей `tk86t.dll`)
* **Единый диспетчер `GuiHostThread.dispatch()`:** устранены нативные падения `tk86t.dll` (`0xc0000005` / `0xc000041d`) — все межпоточные обращения к GUI в `tray_app.py`, `dashboard.py`, `settings_dialog.py` и `update_dialog.py` переведены на потокобезопасную очередь `GuiHostThread`, а проверка `winfo_exists()` выполняется строго в GUI-потоке.
* **Защита ПКМ-меню трея:** добавлены антидребезг `250 мс`, защита `_tk_menu_in_popup` от реентерабельности `tk_popup`, счётчик поколений `_tk_menu_gen` для `<FocusOut>` / `<Unmap>` и авто-восстановление при `TclError`. Интервал фонового опроса очереди `GuiHostThread` сбалансирован на `250 мс`.
* **Сериализованные фоновые действия и блокировка `pystray`:** действия меню трея вынесены из GUI-потока в `_run_menu_action_async()` с блокировкой `_menu_action_lock` (двойные клики не теряют переключения), а обновления `icon`, `title` и `menu` в `pystray` защищены `_icon_lock`.

#### 3. Меню авто-переключения, локализация и тесты
* **Галочка авто-переключения в трее:** удалена дублирующаяся галочка (`✓ ✓`), отображение и клик по пункту теперь корректно учитывают `manual_override` в обеих локализациях (RU / EN).
* **Полнота локализации:** переведены стартовая подпись `battery_lbl` и уведомления об изменении/ошибке лимита батареи (`notify_battery_limit_err`).
* **Регрессионный сьют (246 тестов):** добавлены тесты `NVML v2`/`v1`, D3Cold-паузы, антидребезга и поколений меню, сериализации параллельных кликов и AST-проверка отсутствия прямых `.after`/`.after_idle` из фоновых потоков.

### 🚀 Установка и обновление

1. **Автообновление:** если у вас уже установлен `v0.2.66` / `v0.2.66.4`, нажмите правой кнопкой по иконке в трее -> **«Проверить обновления...»**.
2. **Вручную:** скачайте **`PowerMaster_ASUS_Setup_v0.2.67.exe`** (рекомендуется) или портативную версию **`PowerMaster_ASUS_Portable_v0.2.67.exe`** и запустите инсталлятор с подтверждением UAC (**«Да»**).
3. Пользовательские настройки в `%APPDATA%\PowerMaster_ASUS\config.json` при обновлении сохраняются автоматически.

### 📦 Контрольные суммы (SHA-256)

* **PowerMaster_ASUS_Setup_v0.2.67.exe**: `3cf27d906a7d4c2e2bcb2c735f9848b5c63098eb1ad3b4ab4e91551932264a85`
* **PowerMaster_ASUS_Setup.exe**: `3cf27d906a7d4c2e2bcb2c735f9848b5c63098eb1ad3b4ab4e91551932264a85`
* **PowerMaster_ASUS_Portable_v0.2.67.exe**: `4bab2dd508ddc1c31b6688645f140566bd878af21b1f9f5872a3a3a4209dddba`
* **PowerMaster_ASUS_Portable.exe**: `4bab2dd508ddc1c31b6688645f140566bd878af21b1f9f5872a3a3a4209dddba`
* **PowerMaster_BootLimit.exe**: `7f419f99157c9257e51323ffffc3124891a8b3b1198ec8ad67b2d5e63e32b6a3`

---

## 🇬🇧 In English

**PowerMaster ASUS TUF v0.2.67** is a stability and telemetry release for **ASUS TUF Gaming** (FA506 / FX505) and **ROG** laptops on Windows 10/11 (64-bit). It consolidates all fixes verified across local builds `v0.2.66.1`–`v0.2.66.4` and two independent Gate 2 audits.

### ⚡ What's New in v0.2.67

#### 1. GPU VRAM Telemetry & Dashboard Layout
* **NVIDIA VRAM Usage (`NVML v2`):** Added **`🎮 VRAM: X.X / Y.Y GB (Z%)`** opposite the **RAM** row using `nvmlDeviceGetMemoryInfo_v2` (excluding hardware/driver reserved VRAM to match Windows Task Manager 1-to-1), with automatic fallback to `NVML v1` for older drivers.
* **GPU Utilization Fix:** Consolidated shared ctypes structures (`_NvmlUtilization`, `_NvmlMemory`, `_NvmlMemoryV2`) to resolve the struct mismatch that caused GPU utilization to display `-- %`.
* **Dedicated Battery Row:** Moved the battery percentage and clickable charge-limit menu (60% / 80% / 100%) to its own row beneath RAM/VRAM with clean spacing across all scales (100% / 125% / 150%).
* **D3Cold & Deep Idle Protection:** When minimized to tray (`withdrawn`), `_poll_telemetry()` and `reload_language()` skip NVML polling and do not re-arm the 1.5 s timer, preserving discrete GPU sleep. Added `nvmlShutdown()` when handle retrieval fails after `nvmlInit_v2`.

#### 2. Tkinter Thread Safety & Tray Stability (`tk86t.dll` Crash Fixes)
* **Unified `GuiHostThread.dispatch()`:** Fixed native `tk86t.dll` crashes (`0xc0000005` / `0xc000041d`) by routing all cross-thread GUI updates across `tray_app.py`, `dashboard.py`, `settings_dialog.py`, and `update_dialog.py` through `GuiHostThread.dispatch()` and executing `winfo_exists()` strictly on the GUI thread.
* **Resilient Tray Context Menu:** Added 250 ms right-click debounce, `_tk_menu_in_popup` re-entrancy protection, `_tk_menu_gen` generation tracking for `<FocusOut>` / `<Unmap>` dismissal timers, and `TclError` self-recovery. Tuned `GuiHostThread` idle queue polling to 250 ms.
* **Serialized Async Tray Actions & `pystray` Locking:** Blocking tray actions run off the GUI thread serialized by `_menu_action_lock` (preventing lost toggles on rapid double-clicks), and `pystray` `icon`/`title`/`menu` updates are guarded by `_icon_lock`.

#### 3. Auto-Switch Menu, Localization & Tests
* **Tray Auto-Switch Checkmark Fix:** Removed the duplicate checkmark (`✓ ✓`) and aligned checked/toggle behavior with `manual_override` in both RU and EN locales.
* **Localization Polish:** Localized the initial `battery_lbl` text and battery-limit toast notifications (`notify_battery_limit_err`).
* **Regression Suite (246 tests):** Added unit tests covering `NVML v2`/`v1`, D3Cold pause, menu debounce/generations, serialized async actions, and an AST check preventing direct `.after`/`.after_idle` calls from background workers.

### 🚀 Installation & Upgrade

1. **Auto-Update:** On `v0.2.66` / `v0.2.66.4`, right-click the tray icon -> **Check for Updates...**.
2. **Manual:** Download **`PowerMaster_ASUS_Setup_v0.2.67.exe`** (recommended) or **`PowerMaster_ASUS_Portable_v0.2.67.exe`** and confirm the UAC prompt (**Yes**).
3. Existing user settings in `%APPDATA%\PowerMaster_ASUS\config.json` are preserved automatically across upgrades.

### 📦 Checksums (SHA-256)

* **PowerMaster_ASUS_Setup_v0.2.67.exe**: `3cf27d906a7d4c2e2bcb2c735f9848b5c63098eb1ad3b4ab4e91551932264a85`
* **PowerMaster_ASUS_Setup.exe**: `3cf27d906a7d4c2e2bcb2c735f9848b5c63098eb1ad3b4ab4e91551932264a85`
* **PowerMaster_ASUS_Portable_v0.2.67.exe**: `4bab2dd508ddc1c31b6688645f140566bd878af21b1f9f5872a3a3a4209dddba`
* **PowerMaster_ASUS_Portable.exe**: `4bab2dd508ddc1c31b6688645f140566bd878af21b1f9f5872a3a3a4209dddba`
* **PowerMaster_BootLimit.exe**: `7f419f99157c9257e51323ffffc3124891a8b3b1198ec8ad67b2d5e63e32b6a3`
