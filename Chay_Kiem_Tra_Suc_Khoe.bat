@echo off
chcp 65001 >nul
cd /d "%~dp0"

where pyw >nul 2>&1
if %errorlevel%==0 (
    start "" pyw -3 phone_health_gui.py
    exit /b 0
)

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 phone_health_gui.py
    if errorlevel 1 pause
    exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
    python phone_health_gui.py
    if errorlevel 1 pause
    exit /b 0
)

echo Khong tim thay Python. Vui long cai Python 3 truoc khi chay chuong trinh.
pause
exit /b 1
