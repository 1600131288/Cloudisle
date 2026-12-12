@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -Command "Start-Process -FilePath 'pyw' -ArgumentList '-3','\"%~dp0app.py\"' -Verb RunAs"
