# KlanPDF Editor (Windows)

KlanPDF Editor es una aplicación de escritorio para Windows que permite unir imágenes y archivos PDF en un solo documento PDF de forma rápida y sencilla.

## Guía rápida para usuarios

1. Descarga **`KlanPDFEditor.exe`** desde la [última Release](https://github.com/Burydev28/KlanPDF-Editor/releases/latest). No necesitas instalar Python ni nada más.
2. Si Windows muestra SmartScreen, pulsa **Más información → Ejecutar de todas formas**.
3. Ábrelo: la primera vez se crea solo el acceso directo **KlanPDF Editor** en tu Escritorio.
4. Pulsa **Agregar archivos** (o arrastra imágenes/PDFs) y ordénalos con **Subir** / **Bajar**.
5. Si quieres editar un PDF, selecciónalo y pulsa **Editar páginas PDF…** (reordenar, quitar, girar o detectar hojas en blanco). Guarda los cambios.
6. Elige opcionalmente el tamaño de página, márgenes y **Reducir peso** (0% = sin reducir, 100% = máximo).
7. Pulsa **Crear PDF**. Si configuraste una carpeta de salida, el PDF se guarda ahí; si no, te pedirá la ubicación.

## Descripción del proyecto

Este proyecto fue creado para facilitar la tarea de combinar varias imágenes y/o PDFs en un único documento PDF sin usar servicios web. La aplicación ofrece una interfaz gráfica en español (modo oscuro estilo GitHub) donde el usuario puede cargar archivos, organizarlos, ajustar cómo se verán las imágenes en la página y generar el PDF final.

Está pensada para usos comunes como:
- Unir fotos o capturas en un solo documento.
- Convertir lotes de imágenes escaneadas a PDF.
- Combinar varios PDFs separados en uno solo.
- Preparar archivos para compartir o imprimir.

## Funcionalidades

- Seleccionar múltiples imágenes (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.tif`, `.tiff`, `.webp`) y/o archivos PDF.
- Arrastrar y soltar archivos en la ventana (si `tkinterdnd2` está disponible).
- Reordenar archivos (Subir/Bajar).
- Quitar archivos seleccionados o limpiar la lista completa.
- Vista previa de imágenes y detalles de PDFs (páginas/tamaño).
- Editor de páginas PDF: reordenar, quitar páginas, detectar posibles páginas en blanco y girar páginas 90°.
- Reducción de peso del PDF: menú de selección en porcentajes de 10% en 10% (**0%** sin reducir hasta **100%** máximo) y etiqueta de **tamaño estimado** del archivo resultante.
- Configuración de salida del PDF (aplica a imágenes):
  - Tamaño de página: `A4`, `Carta` u `Original`.
  - Orientación: `Automática`, `Vertical` u `Horizontal`.
  - Ajuste de imagen: `Ajustar`, `Rellenar` u `Original`.
  - Márgenes en milímetros.
- Exportación a un único archivo PDF (imágenes + PDFs combinados).
- Interfaz oscura estilo GitHub, con panel de configuración desplazable y botón de crear PDF siempre visible.

## Tecnologías usadas

- **Python 3.10+**
- **Tkinter** (interfaz gráfica)
- **Pillow** (manejo de imágenes)
- **ReportLab** (generación de páginas PDF desde imágenes)
- **pypdf** (unión/anexado de PDFs)
- **tkinterdnd2** (arrastrar y soltar, opcional)
- **PyInstaller** (empaquetado a `.exe` en Windows)

## Estructura del proyecto

- `app.py` — Código principal de la aplicación.
- `requirements.txt` — Dependencias de Python.
- `run.bat` — Script para ejecutar la app en Windows (crea/usa `.venv` e instala dependencias).
- `build_exe.bat` — Script para generar el ejecutable `.exe`.
- `README.md` — Documentación del proyecto.
- `assets\klanpdf_icon.ico` — Icono de la aplicación y del ejecutable.

## Requisitos

- Windows
- Python 3.10 o superior instalado

> Nota: si al ejecutar `python` se abre Microsoft Store, hay que desactivar los alias de ejecución de `python`/`python3` en Windows o instalar Python desde python.org y marcar **Add Python to PATH**.

## Instalación y ejecución (Windows)

### Opción rápida (recomendada)

Haz doble clic en:

- `run.bat`

Este script:
1. Detecta Python.
2. Crea un entorno virtual (`.venv`) si no existe.
3. Instala dependencias.
4. Inicia la aplicación.

### Opción manual (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

## Generar ejecutable (.exe)

### Opción rápida

Haz doble clic en:

- `build_exe.bat`

El ejecutable se generará en:

- `dist\KlanPDFEditor.exe`

### Descarga y acceso directo

1. Descarga `KlanPDFEditor.exe` desde la sección **Releases** de GitHub.
2. Ábrelo una vez: automáticamente se crea el acceso directo **KlanPDF Editor** en tu Escritorio (solo la primera vez y sin avisos).
3. Si prefieres crearlo manualmente, usa `crear_acceso_directo.bat` (colócalo junto al `.exe` y haz doble clic).

El `.exe` es portable: no necesita instalar Python. Si Windows muestra una advertencia de SmartScreen, pulsa **Más información → Ejecutar de todas formas** (el archivo está firmado solo por el autor del proyecto, no por Microsoft).

### Opción manual

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pyinstaller --noconsole --onefile --collect-all tkinterdnd2 --icon "assets\klanpdf_icon.ico" --add-data "assets\klanpdf_icon.ico;assets" --name "KlanPDFEditor" app.py
```

## Uso de la aplicación

1. Abre **KlanPDF Editor**.
2. Haz clic en **Agregar archivos** o arrastra imágenes/PDFs a la lista.
3. Ordena los archivos con **Subir** / **Bajar** según el orden deseado en el PDF final.
4. Si seleccionas un PDF y quieres editarlo, pulsa **Editar páginas PDF…**: puedes reordenar páginas, quitarlas, detectar posibles páginas en blanco y girarlas con **↺ / ↻ Girar 90°**. Guarda los cambios para aplicarlos al crear el PDF final.
5. (Opcional) Configura tamaño de página, orientación, ajuste y márgenes (estos ajustes se aplican a las imágenes).
6. (Opcional, importante) En **Reducir peso**, elige un porcentaje de 10% en 10% (0% = sin reducir, 100% = máximo). La app muestra un **tamaño estimado** del PDF resultante; el ahorro real aparece al crear el archivo. Si ninguna versión reducida sale más pequeña, se conserva el PDF original para que nunca aumente de tamaño.
7. (Opcional) Configura la carpeta de salida debajo del botón **Crear PDF**, o deja la opción predeterminada para elegir la ubicación al guardar.
8. Haz clic en **Crear PDF** y elige la ubicación de guardado (si no configuraste carpeta).

## Notas

- El orden de la lista es el orden final del PDF.
- Los PDFs se anexan con sus páginas originales (los ajustes de página se aplican a imágenes).
- Si un archivo no se puede leer, la app mostrará un error al generar el PDF.
- La función de arrastrar y soltar depende de `tkinterdnd2`; si no está disponible, la app sigue funcionando con el botón de selección de archivos.
