r"""
PowerMaster_ASUS - Windows Autostart Manager
Configures Windows startup via HKCU\Software\Microsoft\Windows\CurrentVersion\Run
and Windows Task Scheduler with elevated privileges (HighestAvailable).
"""

from __future__ import annotations
import logging
import os
import subprocess
import sys
try:
    import winreg
except ImportError:
    winreg = None
from pathlib import Path
from typing import Optional, Tuple

from win32_native import get_system32_exe, is_admin, is_trusted_system_owner, shell_execute_wait

logger = logging.getLogger("PowerMaster.Autostart")

REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_APP_VALUE = "PowerMaster_ASUS"

CREATE_NO_WINDOW = 0x08000000
TASK_CREATE_OR_UPDATE = 6
TASK_LOGON_INTERACTIVE_TOKEN = 3
TASK_LOGON_SERVICE_ACCOUNT = 5


def run_command_silent(cmd_list: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess:
    """Executes a command with complete suppression of conhost.exe console window."""
    startupinfo = None
    creationflags = 0
    if sys.platform == "win32":
        creationflags = CREATE_NO_WINDOW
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


class AutostartManager:
    """Manages Windows startup via Registry (HKCU Run) and Task Scheduler (Elevated)."""

    TASK_NAME = "PowerMaster_ASUS_Autostart"
    BOOT_TASK_NAME = "PowerMaster_BootLimit"
    _ts_cache: Optional[bool] = None
    _ts_cache_time: float = 0.0
    _ts_cache_ttl: float = 20.0

    @classmethod
    def invalidate_cache(cls) -> None:
        cls._ts_cache = None
        cls._ts_cache_time = 0.0

    @classmethod
    def get_launch_command(cls) -> str:
        """Returns the command line to launch PowerMaster in the background."""
        if getattr(sys, "frozen", False):
            exe_path = Path(sys.executable).resolve()
            if "_MEI" in str(exe_path).upper():
                logger.error(f"Refusing temporary _MEI path for autostart: {exe_path}")
                local_app = os.environ.get("LOCALAPPDATA", "")
                if local_app:
                    for cand in [
                        Path(local_app) / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                        Path(local_app) / "Programs" / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                    ]:
                        if cand.exists():
                            exe_path = cand
                            break
            return f'"{exe_path}" --tray'

        base_dir = Path(__file__).resolve().parent
        launcher_pyw = base_dir / "launcher.pyw"

        # Locate pythonw.exe to run without a console window
        python_exe = sys.executable
        py_dir = os.path.dirname(python_exe)
        pythonw_exe = os.path.join(py_dir, "pythonw.exe")
        if not os.path.exists(pythonw_exe):
            pythonw_exe = python_exe

        return f'"{pythonw_exe}" "{launcher_pyw}" --tray'

    @classmethod
    def is_enabled(cls) -> bool:
        """Checks whether the autostart registry key exists."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, REG_APP_VALUE)
                return bool(val)
        except FileNotFoundError:
            return False
        except Exception as e:
            logger.debug(f"Error checking autostart registry key: {e}")
            return False

    @classmethod
    def set_enabled(cls, enable: bool) -> Tuple[bool, str]:
        """Enables or disables automatic startup with Windows."""
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REG_RUN_KEY,
                0,
                winreg.KEY_SET_VALUE | winreg.KEY_READ,
            ) as key:
                if enable:
                    cmd = cls.get_launch_command()
                    winreg.SetValueEx(key, REG_APP_VALUE, 0, winreg.REG_SZ, cmd)
                    logger.info(f"Autostart enabled with command: {cmd}")
                    return True, "Автозапуск с Windows успешно включен."
                else:
                    try:
                        winreg.DeleteValue(key, REG_APP_VALUE)
                        logger.info("Autostart registry value deleted.")
                        return True, "Автозапуск с Windows отключен."
                    except FileNotFoundError:
                        return True, "Автозапуск уже был отключен."
        except Exception as e:
            msg = f"Ошибка изменения реестра автозапуска: {e}"
            logger.error(msg)
            return False, msg

    # Alias for explicit registry-level autostart control
    set_registry_enabled = set_enabled

    @classmethod
    def toggle(cls) -> Tuple[bool, str]:
        """Toggles current autostart state."""
        current = cls.is_enabled()
        return cls.set_enabled(not current)

    @classmethod
    def get_mode(cls) -> str:
        """
        Returns active autostart mode:
        'admin' -> Task Scheduler (elevated, no UAC)
        'user'  -> HKCU Registry Run (standard user)
        'none'  -> Disabled
        """
        if cls.is_task_scheduler_enabled():
            return "admin"
        if cls.is_enabled():
            return "user"
        return "none"

    @classmethod
    def _is_trusted_program_files_target(cls, target_path: str) -> bool:
        """
        Verifies that frozen executable path is inside 64-bit %ProgramFiles%
        with trusted owner (SYSTEM/Admins/TrustedInstaller) and no reparse points.
        """
        if not getattr(sys, "frozen", False):
            return True
        try:
            real_exe = os.path.realpath(target_path)
            pf64 = os.path.realpath(os.environ.get("ProgramFiles", r"C:\Program Files"))
            if not real_exe.lower().startswith(pf64.lower() + os.sep):
                return False
            return is_trusted_system_owner(real_exe) and is_trusted_system_owner(os.path.dirname(real_exe))
        except Exception:
            return False

    @classmethod
    def _register_task_com(cls, task_name: str, xml_content: str, logon_type: int) -> Tuple[bool, str]:
        """Registers or updates a Task Scheduler task directly in memory via COM Schedule.Service (no %TEMP% XML)."""
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                service = win32com.client.Dispatch("Schedule.Service")
                service.Connect()
                root_folder = service.GetFolder("\\")
                root_folder.RegisterTask(task_name, xml_content, TASK_CREATE_OR_UPDATE, None, None, logon_type)
                return True, f"Задача {task_name} зарегистрирована через COM Schedule.Service."
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            return False, f"Ошибка COM Schedule.Service ({task_name}): {e}"

    @classmethod
    def _delete_task_com(cls, task_name: str) -> Tuple[bool, str]:
        """Deletes a Task Scheduler task via COM Schedule.Service (or schtasks fallback)."""
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                service = win32com.client.Dispatch("Schedule.Service")
                service.Connect()
                root_folder = service.GetFolder("\\")
                root_folder.DeleteTask(task_name, 0)
                return True, f"Задача {task_name} удалена."
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            schtasks = get_system32_exe("schtasks.exe")
            res = run_command_silent([schtasks, "/delete", "/tn", task_name, "/f"], timeout=5.0)
            if res.returncode == 0:
                return True, f"Задача {task_name} удалена."
            return False, f"Ошибка удаления задачи {task_name}: {res.stderr or e}"

    @classmethod
    def _run_elevated_set_autostart(cls, mode: str) -> Tuple[bool, str]:
        """Requests UAC elevation via ShellExecuteExW --set-autostart <mode> and waits for completion."""
        if getattr(sys, "frozen", False):
            exe = sys.executable
            params = f"--set-autostart {mode}"
            work_dir = os.path.dirname(exe)
        else:
            exe = sys.executable
            main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
            params = f'"{main_py}" --set-autostart {mode}'
            work_dir = os.path.dirname(main_py)

        ok, code, msg = shell_execute_wait("runas", exe, params, working_dir=work_dir, show=0, timeout_ms=30000)
        cls.invalidate_cache()
        if ok:
            return True, f"Режим автозапуска '{mode}' применён с правами Администратора."
        return False, f"UAC запрос отклонён или завершился с ошибкой ({code}): {msg}"

    @classmethod
    def set_mode(cls, mode: str) -> Tuple[bool, str]:
        """
        Atomically switches between autostart modes ensuring mutual exclusion:
        'admin': Enables Task Scheduler, deletes Registry Run
        'user':  Enables Registry Run, deletes Task Scheduler
        'none':  Deletes both
        """
        cls.invalidate_cache()
        if mode == "admin":
            ok, msg = cls.set_task_scheduler_enabled(True)
            if ok:
                cls.set_enabled(False)
                if is_admin():
                    ok_boot, msg_boot = cls.set_boot_limit_task_enabled(True)
                    if not ok_boot:
                        logger.error(f"BootLimit task registration failed during admin autostart setup: {msg_boot}")
                return True, "Автозапуск от имени Администратора (без UAC) успешно включен."
            return False, msg
        elif mode == "user":
            if cls.is_task_scheduler_enabled() or (not is_admin() and cls.is_boot_limit_task_enabled()):
                ok_ts, msg_ts = cls.set_task_scheduler_enabled(False)
                if not ok_ts:
                    return False, msg_ts
            if is_admin() and cls.is_boot_limit_task_enabled():
                cls.set_boot_limit_task_enabled(False)
            ok, msg = cls.set_enabled(True)
            if ok:
                return True, "Обычный автозапуск (без прав Администратора) включен."
            return False, msg
        elif mode == "none":
            if cls.is_task_scheduler_enabled() or (not is_admin() and cls.is_boot_limit_task_enabled()):
                ok_ts, msg_ts = cls.set_task_scheduler_enabled(False)
                if not ok_ts:
                    return False, msg_ts
            if is_admin() and cls.is_boot_limit_task_enabled():
                cls.set_boot_limit_task_enabled(False)
            cls.set_enabled(False)
            return True, "Автозапуск отключен."
        return False, f"Неизвестный режим: {mode}"

    @classmethod
    def generate_task_scheduler_xml(cls) -> str:
        """
        Generates Windows Task Scheduler XML manifest configured for:
        - HighestAvailable execution level (Run as Admin without UAC prompt at logon)
        - 5 second logon delay for desktop initialization
        - Don't stop when on battery
        """
        from xml.sax.saxutils import escape

        if getattr(sys, "frozen", False):
            exe_path = Path(sys.executable).resolve()
            if "_MEI" in str(exe_path).upper():
                logger.error(f"Refusing temporary _MEI path for Task Scheduler: {exe_path}")
                local_app = os.environ.get("LOCALAPPDATA", "")
                if local_app:
                    for cand in [
                        Path(local_app) / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                        Path(local_app) / "Programs" / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                    ]:
                        if cand.exists():
                            exe_path = cand
                            break
            cmd_escaped = escape(str(exe_path))
            args_escaped = "--tray"
            work_dir_escaped = escape(str(exe_path.parent))
        else:
            base_dir = Path(__file__).resolve().parent
            launcher_pyw = str(base_dir / "launcher.pyw")
            python_exe = sys.executable
            py_dir = os.path.dirname(python_exe)
            pythonw_exe = os.path.join(py_dir, "pythonw.exe")
            if not os.path.exists(pythonw_exe):
                pythonw_exe = python_exe

            cmd_escaped = escape(str(pythonw_exe))
            args_escaped = escape(f'"{launcher_pyw}" --tray')
            work_dir_escaped = escape(str(base_dir))

        xml_content = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>PowerMaster ASUS - All-in-One Power &amp; Battery Manager with Highest Privileges</Description>
    <Author>Valery &amp; DeepSeek Swarm &amp; Spark</Author>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <Delay>PT0S</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>4</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{cmd_escaped}</Command>
      <Arguments>{args_escaped}</Arguments>
      <WorkingDirectory>{work_dir_escaped}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""
        return xml_content

    @classmethod
    def generate_boot_limit_task_xml(cls) -> str:
        """
        Generates Windows Task Scheduler XML manifest for Early Boot Battery Limit:
        - BootTrigger: runs at system startup (Session 0, before user logon)
        - Principal: NT AUTHORITY\\SYSTEM (S-1-5-18) with HighestAvailable runlevel
        - ExecutionTimeLimit: 30 seconds
        - Zero-GUI headless runner: PowerMaster_ASUS.exe --apply-boot-limit
        """
        from xml.sax.saxutils import escape

        if getattr(sys, "frozen", False):
            exe_path = Path(sys.executable).resolve()
            if "_MEI" in str(exe_path).upper():
                local_app = os.environ.get("LOCALAPPDATA", "")
                if local_app:
                    for cand in [
                        Path(local_app) / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                        Path(local_app) / "Programs" / "PowerMaster_ASUS" / "PowerMaster_ASUS.exe",
                    ]:
                        if cand.exists():
                            exe_path = cand
                            break
            helper_exe = exe_path.parent / "PowerMaster_BootLimit.exe"
            boot_cmd = helper_exe if helper_exe.exists() else exe_path
            cmd_escaped = escape(str(boot_cmd))
            args_escaped = "--apply-boot-limit"
            work_dir_escaped = escape(str(boot_cmd.parent))
        else:
            base_dir = Path(__file__).resolve().parent
            launcher_pyw = str(base_dir / "launcher.pyw")
            python_exe = sys.executable
            py_dir = os.path.dirname(python_exe)
            pythonw_exe = os.path.join(py_dir, "pythonw.exe")
            if not os.path.exists(pythonw_exe):
                pythonw_exe = python_exe

            cmd_escaped = escape(str(pythonw_exe))
            args_escaped = escape(f'"{launcher_pyw}" --apply-boot-limit')
            work_dir_escaped = escape(str(base_dir))

        xml_content = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>PowerMaster ASUS - Early Boot Battery Limit Keeper (Runs at System Startup)</Description>
    <Author>Valery &amp; DeepSeek Swarm &amp; Spark</Author>
  </RegistrationInfo>
  <Triggers>
    <BootTrigger>
      <Enabled>true</Enabled>
    </BootTrigger>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>&lt;QueryList&gt;&lt;Query Id="0" Path="System"&gt;&lt;Select Path="System"&gt;*[System[Provider[@Name='Microsoft-Windows-Kernel-Power'] and (EventID=107 or EventID=507)]]&lt;/Select&gt;&lt;Select Path="System"&gt;*[System[Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] and (EventID=1)]]&lt;/Select&gt;&lt;/Query&gt;&lt;/QueryList&gt;</Subscription>
    </EventTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>S-1-5-18</UserId>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT30S</ExecutionTimeLimit>
    <Priority>4</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{cmd_escaped}</Command>
      <Arguments>{args_escaped}</Arguments>
      <WorkingDirectory>{work_dir_escaped}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""
        return xml_content

    @classmethod
    def is_boot_limit_task_enabled(cls) -> bool:
        """Checks if the PowerMaster_BootLimit task exists in Task Scheduler."""
        try:
            schtasks = get_system32_exe("schtasks.exe")
            res = run_command_silent([schtasks, "/query", "/tn", cls.BOOT_TASK_NAME], timeout=3.0)
            return res.returncode == 0
        except Exception as e:
            logger.debug(f"Error querying boot limit task: {e}")
            return False

    @classmethod
    def set_boot_limit_task_enabled(cls, enable: bool) -> Tuple[bool, str]:
        """Creates or removes the Early Boot Limit task in Windows Task Scheduler via COM Schedule.Service."""
        if not is_admin():
            return False, "Требуются права Администратора для управления системной задачей BootLimit."

        if not enable:
            ok, msg = cls._delete_task_com(cls.BOOT_TASK_NAME)
            if ok:
                logger.info("Removed PowerMaster_BootLimit from Task Scheduler.")
                return True, "Системная задача ранней фиксации лимита удалена."
            return False, msg

        if getattr(sys, "frozen", False):
            exe_path = Path(sys.executable).resolve()
            helper_exe = exe_path.parent / "PowerMaster_BootLimit.exe"
            boot_target = str(helper_exe if helper_exe.exists() else exe_path)
            if not cls._is_trusted_program_files_target(boot_target):
                err = f"Отказ регистрации BootLimit (SYSTEM): недоверенный путь {boot_target}"
                logger.error(err)
                return False, err

        xml_content = cls.generate_boot_limit_task_xml()
        ok, msg = cls._register_task_com(cls.BOOT_TASK_NAME, xml_content, TASK_LOGON_SERVICE_ACCOUNT)
        if ok:
            logger.info("Registered PowerMaster_BootLimit task in Task Scheduler via COM.")
            return True, "Системная задача ранней фиксации лимита (BootTrigger) успешно настроена."
        logger.error(f"Failed to register PowerMaster_BootLimit task: {msg}")
        return False, msg

    @classmethod
    def is_task_scheduler_enabled(cls) -> bool:
        """Checks if the PowerMaster elevated task exists in Task Scheduler (with TTL cache)."""
        import time
        now = time.monotonic()
        if cls._ts_cache is not None and (now - cls._ts_cache_time < cls._ts_cache_ttl):
            return cls._ts_cache

        try:
            schtasks = get_system32_exe("schtasks.exe")
            res = run_command_silent([schtasks, "/query", "/tn", cls.TASK_NAME], timeout=3.0)
            status = (res.returncode == 0)
        except Exception as e:
            logger.debug(f"Error querying schtasks: {e}")
            status = False

        cls._ts_cache = status
        cls._ts_cache_time = now
        return status

    @classmethod
    def set_task_scheduler_enabled(cls, enable: bool) -> Tuple[bool, str]:
        """
        Creates or removes the elevated task in Windows Task Scheduler via COM Schedule.Service.
        If current process is non-admin, delegates via ShellExecuteExW --set-autostart.
        """
        cls.invalidate_cache()

        if not enable:
            if not is_admin():
                return cls._run_elevated_set_autostart("none")

            ok, msg = cls._delete_task_com(cls.TASK_NAME)
            cls.invalidate_cache()
            if ok:
                logger.info("Removed PowerMaster from Task Scheduler.")
                cls.set_boot_limit_task_enabled(False)
                return True, "Автозапуск через Планировщик задач отключен."
            return False, msg

        if not is_admin():
            return cls._run_elevated_set_autostart("admin")

        if getattr(sys, "frozen", False) and not cls._is_trusted_program_files_target(sys.executable):
            err = f"Отказ регистрации HighestAvailable: недоверенный путь {sys.executable}"
            logger.error(err)
            return False, err

        xml_content = cls.generate_task_scheduler_xml()
        ok, msg = cls._register_task_com(cls.TASK_NAME, xml_content, TASK_LOGON_INTERACTIVE_TOKEN)
        cls.invalidate_cache()
        if ok:
            logger.info("Registered PowerMaster elevated task in Task Scheduler via COM.")
            cls.set_enabled(False)
            ok_boot, msg_boot = cls.set_boot_limit_task_enabled(True)
            if not ok_boot:
                logger.error(f"BootLimit task registration failed during admin autostart setup: {msg_boot}")
            return True, "Автозапуск с повышенными правами (без окон UAC) успешно настроен в Планировщике задач."
        return False, msg

    @classmethod
    def auto_heal_autostart_task(cls) -> Tuple[bool, str]:
        r"""
        Self-healing routine when running with Administrator privileges:
        1. Checks 'PowerMaster_ASUS_Autostart' and 'PowerMaster_BootLimit'.
        2. Updates tasks if they point to obsolete Program Files (x86), temporary _MEI,
           or a different executable path (e.g. after migration from %LOCALAPPDATA% to Program Files).
        3. Removes redundant HKCU Run entry and legacy Program Files (x86) directory.
        """
        if not is_admin():
            return False, "Требуются права Администратора."

        try:
            schtasks = get_system32_exe("schtasks.exe")
            res = run_command_silent([schtasks, "/query", "/tn", cls.TASK_NAME, "/xml"], timeout=4.0)
            if res.returncode == 0 and res.stdout:
                current_exe = sys.executable
                stdout_lower = res.stdout.lower()
                if (
                    "program files (x86)" in stdout_lower
                    or "_mei" in stdout_lower
                    or (
                        getattr(sys, "frozen", False)
                        and (current_exe.lower() not in stdout_lower or "--tray" not in stdout_lower)
                    )
                ):
                    logger.info(
                        f"Task Scheduler points to outdated/temporary executable or missing --tray. "
                        f"Auto-healing to: {current_exe} --tray"
                    )
                    cls.set_task_scheduler_enabled(True)
                # Ensure Early Boot Limit task exists and points to the expected boot executable (native helper if present)
                boot_res = run_command_silent([schtasks, "/query", "/tn", cls.BOOT_TASK_NAME, "/xml"], timeout=4.0)
                boot_xml_lower = (boot_res.stdout or "").lower()
                expected_boot_exe = current_exe
                if getattr(sys, "frozen", False):
                    helper_path = Path(current_exe).resolve().parent / "PowerMaster_BootLimit.exe"
                    if helper_path.exists():
                        expected_boot_exe = str(helper_path)
                if (
                    boot_res.returncode != 0
                    or "program files (x86)" in boot_xml_lower
                    or "_mei" in boot_xml_lower
                    or not any(u in boot_xml_lower for u in ("s-1-5-18", "system", "система"))
                    or "logontype" in boot_xml_lower
                    or "eventtrigger" not in boot_xml_lower
                    or "kernel-power" not in boot_xml_lower
                    or (getattr(sys, "frozen", False) and expected_boot_exe.lower() not in boot_xml_lower)
                ):
                    cls.set_boot_limit_task_enabled(True)
                if cls.is_enabled():
                    cls.set_enabled(False)
                    logger.info("Cleaned up redundant registry autostart (Task Scheduler is active).")
        except Exception as e:
            logger.debug(f"Error checking/healing task scheduler: {e}")

        # Clean up legacy 32-bit Program Files (x86) folder only (never touch 64-bit Program Files!)
        try:
            legacy_dir = Path(r"C:\Program Files (x86)\PowerMaster_ASUS")
            if legacy_dir.exists():
                import shutil
                shutil.rmtree(legacy_dir, ignore_errors=True)
                logger.info(f"Cleaned up legacy installation directory: {legacy_dir}")
        except Exception as e:
            logger.debug(f"Error cleaning legacy directory: {e}")

        return True, "Автозапуск синхронизирован."

