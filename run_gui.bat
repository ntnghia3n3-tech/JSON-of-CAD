@echo off
rem JSON of CAD - Windows launcher. Uses the Python and packages already installed.
cd /d "%~dp0"
python -m app.gui_app %*
if errorlevel 1 pause
