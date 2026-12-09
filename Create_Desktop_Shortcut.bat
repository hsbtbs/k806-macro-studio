@echo off
setlocal
set "APPDIR=%~dp0"
if "%APPDIR:~-1%"=="\" set "APPDIR=%APPDIR:~0,-1%"
if exist "%APPDIR%\K806_Macro_Studio.exe" (
    set "TARGET=%APPDIR%\K806_Macro_Studio.exe"
    set "ICON=%APPDIR%\K806_Macro_Studio.exe,0"
    set "WSTYLE=1"
) else (
    set "TARGET=%APPDIR%\Launch_K806_Studio.bat"
    set "ICON=%APPDIR%\k806_studio.ico,0"
    set "WSTYLE=7"
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\K806 Macro Studio.lnk'); $s.TargetPath = '%TARGET%'; $s.WorkingDirectory = '%APPDIR%'; $s.IconLocation = '%ICON%'; $s.WindowStyle = %WSTYLE%; $s.Description = 'K806 Macro Studio — Hardware Macro Programmer'; $s.Save()"
echo Desktop shortcut "K806 Macro Studio" created!
timeout /t 2 >nul
