@echo off
setlocal
cd /d "%~dp0"
echo === Building standalone K806_Macro_Studio.exe ===
python -m pip show pyinstaller >nul 2>&1
if not %errorlevel%==0 (
    echo Installing PyInstaller...
    python -m pip install --upgrade pyinstaller
    if not %errorlevel%==0 (
        echo Failed to install PyInstaller. Make sure Python 3 is installed and in PATH.
        pause
        exit /b 1
    )
)
python -m PyInstaller --onefile --windowed --clean --noconfirm ^
    --name K806_Macro_Studio ^
    --icon k806_studio.ico ^
    --add-data "k806_studio.ico;." ^
    --exclude-module unittest --exclude-module pydoc --exclude-module doctest ^
    --exclude-module sqlite3 --exclude-module idlelib --exclude-module PIL ^
    K806_Macro_Studio.pyw
if %errorlevel%==0 (
    echo.
    echo Build complete: dist\K806_Macro_Studio.exe
) else (
    echo Build failed!
)
pause
