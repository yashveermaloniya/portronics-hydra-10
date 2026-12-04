@echo off
set "ROOT=%~dp0.."
cd /d "%ROOT%"
set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if exist "%PYW%" (
  start "" "%PYW%" "%ROOT%\gui_qt.py"
) else (
  start "" pyw -3.12 "%ROOT%\gui_qt.py"
)
