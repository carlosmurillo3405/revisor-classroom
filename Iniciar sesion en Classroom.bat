@echo off
rem Abre el navegador del revisor para iniciar sesion otra vez si Google la cerro.
cd /d "%~dp0"
set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
start "" "%EDGE%" --user-data-dir="%~dp0perfil_navegador" --no-first-run https://classroom.google.com
