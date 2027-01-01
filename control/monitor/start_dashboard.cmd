@echo off
cd /d "%~dp0..\.."
netstat -ano | findstr ":8050" | findstr "LISTENING" >nul
if %ERRORLEVEL%==0 exit /b 0
start "IoT-LAB STM32" /min python control\monitor\app.py COM5 --host 127.0.0.1 --port-http 8050
