@echo off
rem Launcher: finds Python 3 and runs dreadmail. Extra flags are passed through.
rem   run.bat            normal start
rem   run.bat --quick    summon a mailbox and open the inbox
cd /d "%~dp0"
where py >nul 2>nul && (py -3 dreadmail.py %* & exit /b)
where python >nul 2>nul && (python dreadmail.py %* & exit /b)
echo Python 3.8+ was not found.
echo Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo or from the Microsoft Store, then run this again.
pause
