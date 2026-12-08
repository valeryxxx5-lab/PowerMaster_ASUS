# PowerMaster ASUS TUF v0.2.66 — Release Notes / Описание релиза

> **[🇷🇺 Русский](#-на-русском-языке) | [🇬🇧 English](#-in-english)**

---

## 🇷🇺 На русском языке

**PowerMaster ASUS TUF v0.2.66** — крупный релиз по усилению безопасности, архитектурной оптимизации и стабильности для ноутбуков **ASUS TUF Gaming** (FA506 / FX505) и **ROG** под управлением Windows 10/11 (x64). Версия включает полный аудит безопасности, переработку оконной подсистемы и переход инсталлятора на быстрый формат `--onedir`.

### ⚡ Что нового в v0.2.66

#### 1. Усиление безопасности и защита прав (Hardening & LPE Fixes)
* **Защищённое хранение лимита заряда (`HKLM64\SOFTWARE\PowerMaster_ASUS\Battery`):** `PowerMaster_BootLimit.exe` в первую очередь считывает целевой лимит заряда из защищённой 64-битной ветки реестра `PowerMaster_ASUS\Battery`, а при обновлении инсталлятор автоматически мигрирует прежнее значение и сбрасывает права (ACL) на ключи ASUS с учётом 64-bit и 32-bit (`WoW64`) представлений реестра (`Users: ReadOnly`).
* **Регистрация задач Планировщика в памяти (COM `Schedule.Service`):** убрано создание временных XML-файлов в `%TEMP%` — задачи `PowerMaster` и `PowerMaster_BootLimit` регистрируются напрямую в памяти через COM API под `S-1-5-18` (`SYSTEM`).
* **Изолированные нативные вызовы (`win32_native.py`):** все Win32 API-вызовы переведены на изолированные экземпляры `ctypes.WinDLL(..., use_last_error=True)` со строгими `argtypes`/`restype`, полными путями к `System32` и флагом `LOAD_LIBRARY_SEARCH_SYSTEM32` для защиты от DLL-hijacking.
* **Безопасное логирование `boot_limit.log` и SDDL:** нативный хелпер выполняет Win32-ротацию лога при 64 КБ (`SetFilePointerEx` / `SetEndOfFile`) без права `FILE_APPEND_DATA` для обычных пользователей и без небезопасного фолбэка в `C:\Windows\Temp`; событие `ShowDashboard_Event` защищено SDDL `S:(ML;;NW;;;ME)`.

#### 2. Архитектурные улучшения и стабильность
* **Единый GUI-поток (`GuiHostThread`):** создан выделенный модуль `gui_host.py` с единственным скрытым `tk.Tk()` хостом и адаптивной очередью сообщений, что исключает конфликты Tcl/Tk между треем, диалогом настроек, обновлением и дашбордом.
* **Быстрая установка (`--onedir`) + автономный Portable (`--onefile`):** инсталлятор теперь разворачивает компактную сборку `--onedir` (без долгой распаковки во временную папку при каждом запуске) с кооперативным завершением старого экземпляра через `Shutdown_Event` в `PrepareToInstall`; автономный `PowerMaster_ASUS_Portable_v0.2.66.exe` по-прежнему собирается в одном файле (`--onefile`).
* **Исправление x64 `SendMessageTimeoutW`:** в модуле `windows_energy_saver.py` исправлен тип выходного указателя на `ctypes.c_size_t`, исключающий переполнение стека на 64-битной Windows.
* **Чистота дистрибутива:** из пакета сборки полностью исключён пользовательский `config.json` — при обновлении сохраняются ваши текущие настройки в `%APPDATA%\PowerMaster_ASUS\`.

### 🚀 Установка и обновление

1. Скачайте **`PowerMaster_ASUS_Setup_v0.2.66.exe`** (рекомендуется) или портативную версию **`PowerMaster_ASUS_Portable_v0.2.66.exe`**.
2. Запустите инсталлятор и подтвердите запрос UAC (**«Да»**).
3. Установщик аккуратно завершит запущенный экземпляр, мигрирует настройки реестра, обновит файлы в `C:\Program Files\PowerMaster_ASUS\`, зарегистрирует `PowerMaster_BootLimit.exe` и запустит PowerMaster в трее.

### 📦 Контрольные суммы (SHA-256)

* **PowerMaster_ASUS_Setup_v0.2.66.exe**: `1090321c98a242d343681dec85d4a91d8f5193d1d3ee878d105dd38f5b9e87dc`
* **PowerMaster_ASUS_Setup.exe**: `1090321c98a242d343681dec85d4a91d8f5193d1d3ee878d105dd38f5b9e87dc`
* **PowerMaster_ASUS_Portable_v0.2.66.exe**: `cf6ebf96e514440c300ad7213801298e8fb090b44955d67b1d11a1455e511a43`
* **PowerMaster_ASUS_Portable.exe**: `cf6ebf96e514440c300ad7213801298e8fb090b44955d67b1d11a1455e511a43`
* **PowerMaster_BootLimit.exe**: `86349f5971081e6a673669862678dcb22eeeca48e08bcc33e04a976457160afb`

---

## 🇬🇧 In English

**PowerMaster ASUS TUF v0.2.66** is a major security-hardening and architectural stability release for **ASUS TUF Gaming** (FA506 / FX505) and **ROG** laptops on Windows 10/11 (64-bit). This release delivers comprehensive privilege-boundary hardening, a unified Tkinter UI host, and a faster `--onedir` installer layout.

### ⚡ What's New in v0.2.66

#### 1. Security Hardening & Privilege-Boundary Fixes
* **Protected Charge-Limit Storage (`HKLM64\SOFTWARE\PowerMaster_ASUS\Battery`):** `PowerMaster_BootLimit.exe` now reads the target charge limit from the hardened 64-bit `PowerMaster_ASUS\Battery` registry key first; during upgrade, the installer migrates legacy values and resets ASUS registry ACLs across both 64-bit and 32-bit (`WoW64`) views (`Users: ReadOnly`).
* **In-Memory COM Task Registration (`Schedule.Service`):** Eliminated temporary XML files in `%TEMP%` — both `PowerMaster` and `PowerMaster_BootLimit` scheduled tasks are registered directly in memory under `S-1-5-18` (`SYSTEM`).
* **Isolated Win32 Native Layer (`win32_native.py`):** All Win32 API calls use isolated `ctypes.WinDLL(..., use_last_error=True)` instances with explicit `argtypes`/`restype`, full `System32` paths, and `LOAD_LIBRARY_SEARCH_SYSTEM32` to prevent DLL hijacking.
* **Hardened `boot_limit.log` & SDDL:** The native helper performs Win32 64 KB log rotation (`SetFilePointerEx` / `SetEndOfFile`) without granting `FILE_APPEND_DATA` to standard users and without falling back to `C:\Windows\Temp`; `ShowDashboard_Event` is protected with Medium-IL SDDL `S:(ML;;NW;;;ME)`.

#### 2. Architectural Improvements & Reliability
* **Unified `GuiHostThread` (`gui_host.py`):** Introduced a single hidden `tk.Tk()` host thread with an adaptive message queue, eliminating cross-thread Tcl/Tk conflicts across the tray, dashboard, settings, and updater dialogs.
* **Fast `--onedir` Installer + `--onefile` Portable:** The installed build now uses `--onedir` for instant startup without temporary extraction overhead, paired with cooperative `Shutdown_Event` signaling in `PrepareToInstall`. `PowerMaster_ASUS_Portable_v0.2.66.exe` remains a single-file `--onefile` executable.
* **x64 `SendMessageTimeoutW` Stack Fix:** Fixed the output pointer type in `windows_energy_saver.py` to `ctypes.c_size_t`, preventing potential x64 stack corruption.
* **Clean Packaging:** Removed `config.json` from the PyInstaller bundle so upgrades never overwrite user configuration in `%APPDATA%\PowerMaster_ASUS\`.

### 🚀 Installation & Upgrade

1. Download **`PowerMaster_ASUS_Setup_v0.2.66.exe`** (recommended) or the standalone **`PowerMaster_ASUS_Portable_v0.2.66.exe`**.
2. Run the installer and confirm the Windows UAC prompt (**Yes**).
3. Setup will cleanly shut down any running instance, migrate registry settings, install to `C:\Program Files\PowerMaster_ASUS\`, register `PowerMaster_BootLimit.exe`, and launch PowerMaster in the system tray.

### 📦 Checksums (SHA-256)

* **PowerMaster_ASUS_Setup_v0.2.66.exe**: `1090321c98a242d343681dec85d4a91d8f5193d1d3ee878d105dd38f5b9e87dc`
* **PowerMaster_ASUS_Setup.exe**: `1090321c98a242d343681dec85d4a91d8f5193d1d3ee878d105dd38f5b9e87dc`
* **PowerMaster_ASUS_Portable_v0.2.66.exe**: `cf6ebf96e514440c300ad7213801298e8fb090b44955d67b1d11a1455e511a43`
* **PowerMaster_ASUS_Portable.exe**: `cf6ebf96e514440c300ad7213801298e8fb090b44955d67b1d11a1455e511a43`
* **PowerMaster_BootLimit.exe**: `86349f5971081e6a673669862678dcb22eeeca48e08bcc33e04a976457160afb`
