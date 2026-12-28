@echo off
rem JSON of CAD - Windows launcher. First run creates .venv and installs packages.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
echo Creating virtual environment in .venv ...
for %%V in (3.13 3.12 3.11 3.10) do if not exist "%PY%" py -%%V -m venv .venv >nul 2>&1
if not exist "%PY%" python -m venv .venv
if not exist "%PY%" goto nopython
:check
"%PY%" -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)"
if errorlevel 1 goto badversion
fc /b requirements.txt .venv\requirements.installed >nul 2>&1
if not errorlevel 1 goto run
echo Installing packages (first run only, may take several minutes) ...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt .venv\requirements.installed >nul
:run
"%PY%" -m app.gui_app %*
if errorlevel 1 goto failed
exit /b 0
:badversion
echo This program needs Python 3.10 to 3.13. Install one, delete the .venv folder, then run again.
pause
exit /b 1
:nopython
echo Python was not found. Install Python 3.10 to 3.13 from python.org and tick "Add python.exe to PATH".
pause
exit /b 1
:failed
echo.
echo Something went wrong. Please copy the messages above.
pause
exit /b 1
