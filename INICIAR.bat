@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (echo Python 3 no encontrado. Instala Python 3.10 o superior. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 (pause & exit /b 1)
)
set "PYTHON=.venv\Scripts\python.exe"
rem Instalar solo si faltan las dependencias: el uso normal es sin red.
"%PYTHON%" -c "import PIL,numpy,cv2; assert hasattr(cv2,'dnn_superres')" >nul 2>nul
if errorlevel 1 (
  "%PYTHON%" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo No se pudo instalar la IA neuronal; intentando abrir con las dependencias existentes.
    "%PYTHON%" -c "import PIL,numpy,cv2" >nul 2>nul
    if errorlevel 1 (
      python -c "import PIL,numpy,cv2" >nul 2>nul
      if errorlevel 1 (pause & exit /b 1)
      set "PYTHON=python"
    )
  )
)
"%PYTHON%" src\gui.py
if errorlevel 1 pause
