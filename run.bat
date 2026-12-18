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
  echo.
  echo Instala Python 3.10 o superior desde:
  echo   https://www.python.org/downloads/windows/
  echo.
  echo Durante la instalacion marca la opcion "Add Python to PATH".
  echo Si Windows abre Microsoft Store al ejecutar python, desactiva los alias en:
  echo   Configuracion ^> Aplicaciones ^> Configuracion avanzada de aplicaciones ^> Alias de ejecucion de aplicaciones
  echo.
  pause
  exit /b 1
)

echo Iniciando KlanPDF Editor...
echo Usando Python: %PYEXE%
if not exist .venv (
  echo Creando entorno virtual...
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

python app.py
if errorlevel 1 (
  echo.
  echo [ERROR] La aplicacion termino con error.
  pause
  exit /b 1
)
