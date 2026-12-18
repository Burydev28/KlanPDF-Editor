@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PYEXE="
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -c "import sys" >nul 2>nul
  if %errorlevel%==0 set "PYEXE=py -3"
)

if not defined PYEXE (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python -c "import sys" >nul 2>nul
    if %errorlevel%==0 set "PYEXE=python"
  )
)

if not defined PYEXE (
  echo.
  echo [ERROR] No se encontro una instalacion real de Python.
  echo Instala Python 3.10+ desde https://www.python.org/downloads/windows/
  echo Marca "Add Python to PATH" durante la instalacion.
  echo Si Windows abre Microsoft Store, desactiva los alias de python/python3.
  echo.
  pause
  exit /b 1
)

if not exist .venv (
  %PYEXE% -m venv .venv
  if errorlevel 1 (
    echo [ERROR] No se pudo crear el entorno virtual.
    pause
    exit /b 1
  )
)

call .venv\Scripts\activate.bat
if errorlevel 1 (
  echo [ERROR] No se pudo activar el entorno virtual.
  pause
  exit /b 1
)

python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo [ERROR] Fallo la instalacion de dependencias.
  pause
  exit /b 1
)

pyinstaller --noconsole --onefile --collect-all tkinterdnd2 --icon "assets\klanpdf_icon.ico" --add-data "assets\klanpdf_icon.ico;assets" --name "KlanPDFEditor" app.py
if errorlevel 1 (
  echo [ERROR] Fallo la creacion del ejecutable.
  pause
  exit /b 1
)

echo.
echo Listo. Revisa dist\KlanPDFEditor.exe
pause
