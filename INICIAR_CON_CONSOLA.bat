@echo off
rem Igual que INICIAR.bat pero deja ver los mensajes por si algo falla.
cd /d "%~dp0"
".venv\Scripts\python.exe" pilotopc.py %*
pause
