@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "APP=%~dp0app.py"

where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 "%APP%"
    exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%APP%"
    exit /b
)
py -3 "%APP%"
