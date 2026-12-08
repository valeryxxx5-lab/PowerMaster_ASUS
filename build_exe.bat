@echo off
chcp 65001 >nul
echo ========================================================
echo   PowerMaster_ASUS - Автономная сборка Standalone .exe
echo   (PyInstaller Build Script - ТЗ-26, Рекомендация 2.4)
echo ========================================================

where pyinstaller >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] PyInstaller не найден в PATH!
    echo Установите: pip install pyinstaller
    pause
    exit /b 1
)

echo [1/3] Запуск сборки по спецификации PowerMaster.spec...
pyinstaller --clean --noconfirm PowerMaster.spec
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Ошибка сборки PyInstaller!
    exit /b 1
)

echo [2/3] Сборка нативного хелпера PowerMaster_BootLimit.exe...
if exist "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" (
    "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /optimize+ /platform:x64 /target:winexe /out:"dist\PowerMaster_BootLimit.exe" "native\PowerMaster_BootLimit.cs"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Ошибка компиляции PowerMaster_BootLimit.cs!
        exit /b 1
    )
) else (
    echo [ERROR] Компилятор csc.exe не найден!
    exit /b 1
)

echo [3/3] Сборка успешно завершена!
echo Исполняемые файлы находятся в: dist\PowerMaster_ASUS.exe и dist\PowerMaster_BootLimit.exe
