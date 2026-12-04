@echo off
cd /d "%~dp0"
set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if exist "%PYW%" (
  start "" "%PYW%" "%~dp0gui.py"
) else (
  start "" pyw -3.12 "%~dp0gui.py"
)
