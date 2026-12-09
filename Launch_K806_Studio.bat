@echo off
cd /d "%~dp0"
where pythonw.exe >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw.exe "%~dp0K806_Macro_Studio.pyw"
    exit /b 0
)
where pyw.exe >nul 2>&1
if %errorlevel%==0 (
    start "" pyw.exe "%~dp0K806_Macro_Studio.pyw"
    exit /b 0
)
echo Python 3 is required to run K806 Macro Studio.
echo Please install Python 3 from https://www.python.org/downloads/ (check "Add python.exe to PATH").
pause
exit /b 1
