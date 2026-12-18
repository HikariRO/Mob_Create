@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (echo Python 3 no encontrado. Instala Python 3.10 o superior. & pause & exit /b 1)
python -m pip install -r requirements.txt
python src\gui.py
if errorlevel 1 pause
