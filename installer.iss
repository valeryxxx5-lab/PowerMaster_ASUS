[Setup]
AppId={{5B6A8C2D-A45B-4C0E-921F-9A52B884C0F7}
AppName=PowerMaster ASUS TUF
AppVersion=0.2.66
VersionInfoVersion=0.2.66.0
VersionInfoTextVersion=0.2.66
VersionInfoProductVersion=0.2.66.0
VersionInfoProductTextVersion=0.2.66
AppPublisher=PowerMaster ASUS
ArchitecturesInstallIn64BitMode=x64compatible
; Установка в защищённый C:\Program Files\PowerMaster_ASUS (закрывает LPE-вектор NT AUTHORITY\SYSTEM)
DefaultDirName={autopf}\PowerMaster_ASUS
DisableDirPage=yes
DefaultGroupName=PowerMaster ASUS TUF
OutputDir=installer\Output
OutputBaseFilename=PowerMaster_ASUS_Setup
SetupIconFile=compiler:SetupClassicIcon.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
; Права администратора требуются для BootTrigger (SYSTEM) и системных ключей HKLM
PrivilegesRequired=admin
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Включить автозапуск и раннюю защиту батареи при холодном старте (BootTrigger)"; GroupDescription: "Автозапуск и защита батареи"

[Dirs]
Name: "{app}"; Permissions: system-full admins-full users-readexec
Name: "{commonappdata}\PowerMaster_ASUS"; Permissions: system-full admins-full users-readexec
Name: "{commonappdata}\PowerMaster_ASUS\Updates"; Permissions: system-full admins-full users-readexec

[Files]
Source: "dist\PowerMaster_ASUS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\PowerMaster_BootLimit.exe"; DestDir: "{app}"; Flags: ignoreversion
; Исключено копирование config.json в {app} для предотвращения раздвоения настроек (Split-Brain) в Program Files

[Icons]
Name: "{group}\PowerMaster ASUS TUF"; Filename: "{app}\PowerMaster_ASUS.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\PowerMaster ASUS TUF"; Filename: "{app}\PowerMaster_ASUS.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{group}\{cm:UninstallProgram,PowerMaster ASUS TUF}"; Filename: "{uninstallexe}"

[Registry]
; Канонический ключ хранения лимита батареи с правами Users:Modify для работы из трея без UAC
Root: HKLM64; Subkey: "SOFTWARE\PowerMaster_ASUS\Battery"; ValueType: dword; ValueName: "ChargingRate"; ValueData: 60; Flags: createvalueifdoesntexist uninsdeletekey; Permissions: system-full admins-full users-modify
Root: HKLM64; Subkey: "SOFTWARE\PowerMaster_ASUS\Battery"; ValueType: dword; ValueName: "ChargingMode"; ValueData: 3; Flags: createvalueifdoesntexist uninsdeletekey; Permissions: system-full admins-full users-modify
Root: HKLM64; Subkey: "SOFTWARE\PowerMaster_ASUS\Battery"; ValueType: dword; ValueName: "ASUS_BATTERY_CHARGING_LIMIT"; ValueData: 60; Flags: createvalueifdoesntexist uninsdeletekey; Permissions: system-full admins-full users-modify
; Очистка устаревшего HKCU Run от версий <= 0.2.63 (автозапуск теперь через Task Scheduler)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "PowerMaster_ASUS"; Flags: deletevalue; Tasks: autostart

[InstallDelete]
; Очистка _internal перед обновлением --onedir сборки
Type: filesandordirs; Name: "{app}\_internal"
; Удаление устаревших ярлыков пользователя от версий <= 0.2.61
Type: files; Name: "{userdesktop}\PowerMaster ASUS.lnk"
Type: files; Name: "{userdesktop}\PowerMaster ASUS TUF.lnk"
Type: filesandordirs; Name: "{userprograms}\PowerMaster ASUS"
Type: filesandordirs; Name: "{userprograms}\PowerMaster ASUS TUF"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{userappdata}\PowerMaster_ASUS"
Type: filesandordirs; Name: "{commonappdata}\PowerMaster_ASUS"
Type: files; Name: "{localappdata}\Temp\PowerMaster_ASUS_Setup_*.exe"

[Run]
; 0. Жёсткая фиксация NTFS ACL (без унаследованных прав записи для Users и с защитой от симлинков /L)
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /L /inheritance:r /grant:r ""*S-1-5-18:(OI)(CI)F"" ""*S-1-5-32-544:(OI)(CI)F"" ""*S-1-5-32-545:(OI)(CI)RX"""; Flags: runhidden waituntilterminated
Filename: "{sys}\icacls.exe"; Parameters: """{commonappdata}\PowerMaster_ASUS"" /L /inheritance:r /grant:r ""*S-1-5-18:(OI)(CI)F"" ""*S-1-5-32-544:(OI)(CI)F"" ""*S-1-5-32-545:(OI)(CI)R"""; Flags: runhidden waituntilterminated
; 1. Немедное применение аппаратного лимита батареи после установки (нативный хелпер)
Filename: "{app}\PowerMaster_BootLimit.exe"; Parameters: "--apply-boot-limit"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated
; 2. Регистрация обеих задач планировщика (BootTrigger + LogonTrigger PT0S)
Filename: "{app}\PowerMaster_ASUS.exe"; Parameters: "--install-tasks"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; Tasks: autostart

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM PowerMaster_ASUS.exe"; Flags: runhidden waituntilterminated; RunOnceId: "KillBeforeUninstall"
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM PowerMaster_BootLimit.exe"; Flags: runhidden waituntilterminated; RunOnceId: "KillBootHelperBeforeUninstall"
Filename: "{sys}\schtasks.exe"; Parameters: "/delete /tn ""PowerMaster_BootLimit"" /f"; Flags: runhidden waituntilterminated; RunOnceId: "DeleteBootLimitTask"
Filename: "{sys}\schtasks.exe"; Parameters: "/delete /tn ""PowerMaster_ASUS_Autostart"" /f"; Flags: runhidden waituntilterminated; RunOnceId: "DeleteAutostartTask"

[Code]
const
  EVENT_MODIFY_STATE = $0002;
  SE_REGISTRY_KEY = 4;
  DACL_SECURITY_INFORMATION = $00000004;
  PROTECTED_DACL_SECURITY_INFORMATION = $80000000;
  SDDL_REVISION_1 = 1;
  HKEY_LOCAL_MACHINE_VAL = $80000002;
  WRITE_DAC_ACCESS = $00040000;
  KEY_WOW64_64KEY_FLAG = $0100;
  KEY_WOW64_32KEY_FLAG = $0200;

function OpenEventW(dwDesiredAccess: DWORD; bInheritHandle: BOOL; lpName: String): THandle;
  external 'OpenEventW@kernel32.dll stdcall';
function SetEvent(hEvent: THandle): BOOL;
  external 'SetEvent@kernel32.dll stdcall';
function CloseHandle(hObject: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';
function LocalFree(hMem: THandle): THandle;
  external 'LocalFree@kernel32.dll stdcall';

function ConvertStringSecurityDescriptorToSecurityDescriptorW(
  StringSecurityDescriptor: String;
  StringSDRevision: DWORD;
  var SecurityDescriptor: THandle;
  var SecurityDescriptorSize: DWORD
): BOOL;
  external 'ConvertStringSecurityDescriptorToSecurityDescriptorW@advapi32.dll stdcall';

function GetSecurityDescriptorDacl(
  pSecurityDescriptor: THandle;
  var lpbDaclPresent: BOOL;
  var pDacl: THandle;
  var lpbDaclDefaulted: BOOL
): BOOL;
  external 'GetSecurityDescriptorDacl@advapi32.dll stdcall';

function RegOpenKeyExW(
  hKey: THandle;
  lpSubKey: String;
  ulOptions: DWORD;
  samDesired: DWORD;
  var phkResult: THandle
): Longint;
  external 'RegOpenKeyExW@advapi32.dll stdcall';

function RegCloseKey(hKey: THandle): Longint;
  external 'RegCloseKey@advapi32.dll stdcall';

function SetSecurityInfo(
  handle: THandle;
  ObjectType: Integer;
  SecurityInfo: DWORD;
  psidOwner: THandle;
  psidGroup: THandle;
  pDacl: THandle;
  pSacl: THandle
): DWORD;
  external 'SetSecurityInfo@advapi32.dll stdcall';

procedure KillRunningPowerMaster();
var
  ResultCode: Integer;
  hEvent: THandle;
begin
  // Кооперативный сигнал мягкого завершения перед taskkill /F
  hEvent := OpenEventW(EVENT_MODIFY_STATE, False, 'Local\PowerMaster_ASUS_Shutdown_Event');
  if hEvent <> 0 then
  begin
    SetEvent(hEvent);
    CloseHandle(hEvent);
    Sleep(1500);
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM PowerMaster_ASUS.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM PowerMaster_BootLimit.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(400);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillRunningPowerMaster();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  KillRunningPowerMaster();
  Result := True;
end;

function IsValidBatteryLimit(Val: Cardinal): Boolean;
begin
  Result := (Val = 60) or (Val = 80) or (Val = 100);
end;

procedure MigrateBatteryLimitFromAsusKey();
var
  LimitVal: Cardinal;
  ModeVal: Cardinal;
  Found: Boolean;
  AsusSubkey: String;
  TargetSubkey: String;
begin
  TargetSubkey := 'SOFTWARE\PowerMaster_ASUS\Battery';
  if RegQueryDWordValue(HKEY_LOCAL_MACHINE_64, TargetSubkey, 'ChargingRate', LimitVal) then
  begin
    if IsValidBatteryLimit(LimitVal) then
      Exit;
  end;

  Found := False;
  LimitVal := 60;
  AsusSubkey := 'SOFTWARE\ASUS\ASUS System Control Interface\AsusOptimization';

  if RegQueryDWordValue(HKEY_LOCAL_MACHINE_64, AsusSubkey, 'ChargingRate', LimitVal) and IsValidBatteryLimit(LimitVal) then
    Found := True
  else if RegQueryDWordValue(HKEY_LOCAL_MACHINE_64, AsusSubkey, 'ASUS_BATTERY_CHARGING_LIMIT', LimitVal) and IsValidBatteryLimit(LimitVal) then
    Found := True
  else if RegQueryDWordValue(HKEY_LOCAL_MACHINE_32, AsusSubkey, 'ChargingRate', LimitVal) and IsValidBatteryLimit(LimitVal) then
    Found := True
  else if RegQueryDWordValue(HKEY_LOCAL_MACHINE_32, AsusSubkey, 'ASUS_BATTERY_CHARGING_LIMIT', LimitVal) and IsValidBatteryLimit(LimitVal) then
    Found := True;

  if Found then
  begin
    if LimitVal = 100 then
      ModeVal := 1
    else if LimitVal = 80 then
      ModeVal := 2
    else
      ModeVal := 3;

    RegWriteDWordValue(HKEY_LOCAL_MACHINE_64, TargetSubkey, 'ChargingRate', LimitVal);
    RegWriteDWordValue(HKEY_LOCAL_MACHINE_64, TargetSubkey, 'ChargingMode', ModeVal);
    RegWriteDWordValue(HKEY_LOCAL_MACHINE_64, TargetSubkey, 'ASUS_BATTERY_CHARGING_LIMIT', LimitVal);
  end;
end;

procedure ApplyProtectedReadOnlyDaclToKey(ViewFlag: DWORD; Subkey: String; pDacl: THandle);
var
  hRegKey: THandle;
begin
  hRegKey := 0;
  if RegOpenKeyExW(HKEY_LOCAL_MACHINE_VAL, Subkey, 0, WRITE_DAC_ACCESS or ViewFlag, hRegKey) = 0 then
  begin
    try
      SetSecurityInfo(
        hRegKey,
        SE_REGISTRY_KEY,
        DACL_SECURITY_INFORMATION or PROTECTED_DACL_SECURITY_INFORMATION,
        0, 0, pDacl, 0
      );
    finally
      RegCloseKey(hRegKey);
    end;
  end;
end;

procedure RevokeUsersModifyOnAsusRegistry();
var
  SD: THandle;
  SDSize: DWORD;
  DaclPresent: BOOL;
  DaclDefaulted: BOOL;
  pDacl: THandle;
  AsusSubkey: String;
begin
  SD := 0;
  SDSize := 0;
  pDacl := 0;
  AsusSubkey := 'SOFTWARE\ASUS\ASUS System Control Interface\AsusOptimization';
  // Защищённый DACL: SYSTEM:Full, Administrators:Full, Users:ReadOnly
  if ConvertStringSecurityDescriptorToSecurityDescriptorW(
       'D:P(A;OICI;KA;;;SY)(A;OICI;KA;;;BA)(A;OICI;KR;;;BU)',
       SDDL_REVISION_1,
       SD,
       SDSize
     ) then
  begin
    try
      if GetSecurityDescriptorDacl(SD, DaclPresent, pDacl, DaclDefaulted) and DaclPresent then
      begin
        ApplyProtectedReadOnlyDaclToKey(KEY_WOW64_64KEY_FLAG, AsusSubkey, pDacl);
        ApplyProtectedReadOnlyDaclToKey(KEY_WOW64_32KEY_FLAG, AsusSubkey, pDacl);
      end;
    finally
      if SD <> 0 then
        LocalFree(SD);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  OldLocalDir: String;
  NewUserAppDataDir: String;
  AppConfig: String;
  BootLogPath: String;
  ResultCode: Integer;
begin
  if CurStep = ssInstall then
  begin
    // До записи [Registry] переносим существующий валидный лимит (60/80/100) из ветки ASUS в PowerMaster_ASUS\Battery
    MigrateBatteryLimitFromAsusKey();
  end;

  if CurStep = ssPostInstall then
  begin
    // Отзыв Users:Modify с веток AsusOptimization (HKLM64/HKLM32)
    RevokeUsersModifyOnAsusRegistry();

    // Очистка устаревших бинарников из %LOCALAPPDATA%\PowerMaster_ASUS и Program Files (x86)
    OldLocalDir := ExpandConstant('{localappdata}\PowerMaster_ASUS');
    if DirExists(OldLocalDir) then
      DelTree(OldLocalDir, True, True, True);
    if DirExists(ExpandConstant('{commonpf32}\PowerMaster_ASUS')) then
      DelTree(ExpandConstant('{commonpf32}\PowerMaster_ASUS'), True, True, True);

    // Безопасная миграция config.json из {app} во избежание потери настроек
    NewUserAppDataDir := ExpandConstant('{userappdata}\PowerMaster_ASUS');
    AppConfig := ExpandConstant('{app}\config.json');
    if FileExists(AppConfig) then
    begin
      ForceDirectories(NewUserAppDataDir);
      if not FileExists(NewUserAppDataDir + '\config.json') then
        CopyFile(AppConfig, NewUserAppDataDir + '\config.json', False)
      else
        CopyFile(AppConfig, NewUserAppDataDir + '\config_from_app.json.bak', False);
      DeleteFile(AppConfig);
    end;

    // Очистка устаревших ярлыков из профиля пользователя
    if FileExists(ExpandConstant('{userdesktop}\PowerMaster ASUS.lnk')) then
      DeleteFile(ExpandConstant('{userdesktop}\PowerMaster ASUS.lnk'));
    if FileExists(ExpandConstant('{userdesktop}\PowerMaster ASUS TUF.lnk')) then
      DeleteFile(ExpandConstant('{userdesktop}\PowerMaster ASUS TUF.lnk'));
    if DirExists(ExpandConstant('{userprograms}\PowerMaster ASUS')) then
      DelTree(ExpandConstant('{userprograms}\PowerMaster ASUS'), True, True, True);
    if DirExists(ExpandConstant('{userprograms}\PowerMaster ASUS TUF')) then
      DelTree(ExpandConstant('{userprograms}\PowerMaster ASUS TUF'), True, True, True);
  end;

  if CurStep = ssDone then
  begin
    // Выполняется строго ПОСЛЕ секции [Run] (создания boot_limit.log и задачи PowerMaster_ASUS_Autostart)
    // Сброс ACL на boot_limit.log (после PowerMaster_BootLimit.exe --apply-boot-limit в [Run])
    BootLogPath := ExpandConstant('{commonappdata}\PowerMaster_ASUS\boot_limit.log');
    if FileExists(BootLogPath) then
    begin
      Exec(
        ExpandConstant('{sys}\icacls.exe'),
        '"' + BootLogPath + '" /L /inheritance:r /grant:r "*S-1-5-18:F" "*S-1-5-32-544:F" "*S-1-5-32-545:R"',
        '',
        SW_HIDE,
        ewWaitUntilTerminated,
        ResultCode
      );
    end;

    // Пост-установочный запуск: при включённой задаче autostart запускаем через Планировщик (сохраняя [Admin]),
    // при неудаче (например, over-the-shoulder UAC) откатываемся на запуск --tray от имени исходного пользователя.
    if WizardIsTaskSelected('autostart') then
    begin
      if not Exec(ExpandConstant('{sys}\schtasks.exe'), '/run /tn "PowerMaster_ASUS_Autostart"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
      begin
        ExecAsOriginalUser(ExpandConstant('{app}\PowerMaster_ASUS.exe'), '--tray', ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, ResultCode);
      end;
    end
    else
    begin
      ExecAsOriginalUser(ExpandConstant('{app}\PowerMaster_ASUS.exe'), '--tray', ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, ResultCode);
    end;
  end;
end;
