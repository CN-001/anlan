@echo off
cd /d "%~dp0"
if not exist build\dynamic1d.exe (
 echo Run build.ps1 first.
 pause
 exit /b 1
)
if exist runtime\pythonw.exe (
 start "" "%~dp0runtime\pythonw.exe" "%~dp0desktop\studio.py"
) else (
 start "" pythonw.exe "%~dp0desktop\studio.py"
)
