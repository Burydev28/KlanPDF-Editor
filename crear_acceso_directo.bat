@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "EXE=%~dp0KlanPDFEditor.exe"
if not exist "%EXE%" (
  echo.
  echo [ERROR] No se encontro KlanPDFEditor.exe en esta carpeta.
  echo Coloca este archivo junto al ejecutable y vuelve a intentarlo.
  echo.
  pause
  exit /b 1
)

powershell -NoProfile -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\KlanPDF Editor.lnk');" ^
  "$s.TargetPath='%EXE%';" ^
  "$s.WorkingDirectory='%~dp0';" ^
  "$s.IconLocation='%EXE%';" ^
  "$s.Description='KlanPDF Editor - une imagenes y PDFs';" ^
  "$s.Save()"

if errorlevel 1 (
  echo [ERROR] No se pudo crear el acceso directo en el Escritorio.
  pause
  exit /b 1
)

echo.
echo Listo: acceso directo "KlanPDF Editor" creado en el Escritorio.
echo.
pause
