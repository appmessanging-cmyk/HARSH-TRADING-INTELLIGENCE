@echo off
REM ===== Trading Intelligence - one-click run (Windows 10/11) =====
cd /d "%~dp0"
title Harsh_Trading_Intelligence
setlocal EnableExtensions

REM ---- 1. find a supported Python (3.12 preferred; 3.13 / 3.11 accepted). Never use 3.14+ (no ready-made packages yet).
set "PY="
for %%V in (3.12 3.13 3.11) do (
  if not defined PY (
    py -V:%%V -c "import sys" >nul 2>nul && set "PY=py -V:%%V"
  )
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY (
  where py >nul 2>nul && (
    echo Python 3.12 not found - installing it with the Python install manager ^(one time^)...
    py install 3.12 >nul 2>nul
    py -V:3.12 -c "import sys" >nul 2>nul && set "PY=py -V:3.12"
    if not defined PY py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
  )
)
if not defined PY (
  echo A supported Python ^(3.12^) was not found - installing it automatically ^(one time^)...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PY (
  echo.
  echo Could not install Python automatically.
  echo Please install Python 3.12 from https://www.python.org/downloads/release/python-3128/
  echo ^(Windows installer 64-bit, tick "Add python.exe to PATH"^), then double-click this file again.
  pause
  exit /b 1
)
echo Using Python: %PY%

REM ---- 2. private environment; rebuild it if it was made with an unsupported Python
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12),(3,13)) else 1)" || (
    echo Old environment uses an unsupported Python - rebuilding it...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating a private Python environment ^(first run only^)...
  %PY% -m venv .venv || (echo Could not create the environment. & pause & exit /b 1)
)
set "VPY=.venv\Scripts\python.exe"

REM ---- 3. packages: ready-made Windows wheels only (never compile from source)
if not exist ".venv\installed.ok" (
  echo Installing required packages ^(first run only, needs internet, about 3-5 minutes^)...
  "%VPY%" -m pip install --disable-pip-version-check -q --upgrade pip
  "%VPY%" -m pip install --disable-pip-version-check -q --only-binary=:all: -r requirements.txt
  if errorlevel 1 (
    echo Exact versions not available - installing the newest ready-made versions instead...
    "%VPY%" -m pip install --disable-pip-version-check -q --only-binary=:all: pandas numpy scipy statsmodels scikit-learn pyarrow pytest tzdata
  )
  "%VPY%" -c "import pandas, numpy, scipy, statsmodels, sklearn, pyarrow" || (echo Package install failed - check internet and run again. & pause & exit /b 1)
  echo ok> ".venv\installed.ok"
)

REM ---- 4. today's Upstox token (optional)
if not exist "secrets" mkdir secrets
echo.
echo Paste today's Upstox access token and press Enter
echo ^(or just press Enter to keep the saved one / run on end-of-day data^):
set "TOK="
set /p TOK=Token: 
if defined TOK (>"secrets\upstox_token.txt" echo %TOK%)
echo.

REM ---- 5. run everything
"%VPY%" system\pipeline.py %*
echo.
start "" "system\output\DASHBOARD.html"
start "" notepad "system\output\COMPLETION_REPORT.md"
echo Done. The dashboard is open in your browser.
pause
