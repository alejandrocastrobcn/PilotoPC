@echo off
rem Instalador de un clic de PilotoPC: instala lo que falte y abre la app.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalador\instalar.ps1"
