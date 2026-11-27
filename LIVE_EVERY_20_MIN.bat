@echo off
rem Harsh_Trading_Intelligence - live mode: refresh all strategies every 20 minutes during market hours
cd /d "%~dp0"
title Harsh_Trading_Intelligence - LIVE every 20 min
if not exist ".venv\Scripts\python.exe" (echo First run Harsh_Trading_Intelligence.bat once to install everything. & pause & exit /b 1)
echo Paste today's Upstox access token and press Enter (or just Enter to keep the saved one):
set "TOK="
set /p TOK=Token: 
if defined TOK (>"secrets\upstox_token.txt" echo %TOK%)
".venv\Scripts\python.exe" system\live_loop.py
pause
