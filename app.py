import os
import sys
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from dataclasses import dataclass
from typing import List, Optional
from io import BytesIO

from PIL import Image, ImageTk

# Drag & drop opcional
DND_AVAILABLE = False
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore

    DND_AVAILABLE = True
except Exception:
    DND_FILES = None
    TkinterDnD = None

# PDF
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader

try:
    from pypdf import PdfReader, PdfWriter
except Exception:  # pragma: no cover
    PdfReader = None
    PdfWriter = None

try:
    import pymupdf as fitz  # PyMuPDF (modern import)
except Exception:  # pragma: no cover
    try:
        import fitz  # type: ignore
    except Exception:
        fitz = None


SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
SUPPORTED_PDF_EXTS = {".pdf"}
SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTS | SUPPORTED_PDF_EXTS
APP_NAME = "KlanPDF Editor"


def get_icon_path() -> Optional[str]:
    """Return the .ico path for dev and PyInstaller onefile builds."""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "assets", "klanpdf_icon.ico")
    return path if os.path.isfile(path) else None


def ensure_desktop_shortcut():
    """Create a Desktop shortcut silently on the first run of the frozen .exe."""
    # Only for the packaged app; in development sys.executable is python.exe.
    if not getattr(sys, "frozen", False):
        return

    try:
        appdata = os.environ.get("APPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Roaming"
        )
        marker_dir = os.path.join(appdata, "KlanPDF Editor")
        marker = os.path.join(marker_dir, "desktop_shortcut_created")
        if os.path.isfile(marker):
            return

        exe = os.path.abspath(sys.executable)
        env = os.environ.copy()
        env["KLANPDF_EXE"] = exe
        ps = r"""
$s = (New-Object -ComObject WScript.Shell).CreateShortcut(
    [Environment]::GetFolderPath('Desktop') + '\KlanPDF Editor.lnk')
$s.TargetPath = $env:KLANPDF_EXE
$s.WorkingDirectory = Split-Path $env:KLANPDF_EXE
$s.IconLocation = $env:KLANPDF_EXE
$s.Description = 'KlanPDF Editor - une imágenes y PDFs'
$s.Save()
"""
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        os.makedirs(marker_dir, exist_ok=True)
        with open(marker, "w", encoding="utf-8") as f:
            f.write(exe)
    except Exception:
        # Never block the app if the shortcut cannot be created.
        pass


# GitHub-inspired palette (Primer)
COLOR_BG = "#0d1117"
COLOR_SURFACE = "#161b22"
COLOR_SURFACE_ALT = "#21262d"
COLOR_BORDER = "#30363d"
COLOR_BORDER_MUTED = "#21262d"
COLOR_TEXT = "#e6edf3"
COLOR_TEXT_MUTED = "#8d96a0"
COLOR_HEADER_BG = "#010409"
COLOR_HEADER_TEXT = "#e6edf3"
COLOR_HEADER_SUBTEXT = "#8d96a0"
COLOR_PRIMARY = "#238636"
COLOR_PRIMARY_HOVER = "#2ea043"
COLOR_PRIMARY_ACTIVE = "#1f7a31"
COLOR_PRIMARY_TEXT = "#ffffff"
COLOR_DANGER = "#f85149"
COLOR_ACCENT = "#58a6ff"
COLOR_LISTBOX_SELECT = "#1f3a5f"
COLOR_LISTBOX_SELECT_TEXT = "#e6edf3"


@dataclass
class PageSettings:
    page_size_name: str = "A4"  # A4, Carta, Original
    orientation: str = "Automática"  # Automática, Vertical, Horizontal
    fit_mode: str = "Ajustar"  # Ajustar, Rellenar, Original
    margin_mm: float = 10.0


@dataclass
class InputItem:
    path: str
    kind: str  # "image" | "pdf"
    # For PDFs, selected page entries (0-based index + rotation degrees). None means all pages.
    selected_pages: Optional[List[dict]] = None


def get_page_size(name: str):
    if name == "A4":
        return A4
    if name == "Carta":
        return letter
    return None  # Original por imagen


def parse_dnd_file_list(data: str) -> List[str]:
    """
    Parsea la cadena de archivos de tkinterdnd2.
    En Windows puede venir como: {C:/path with spaces/img 1.png} C:/other.png
    """
    if not data:
        return []
    result = []
    token = ""
    in_brace = False
    for ch in data:
        if ch == "{":
            in_brace = True
            token = ""
        elif ch == "}":
            in_brace = False
            if token:
                result.append(token)
                token = ""
        elif ch in (" ", "\n", "\r", "\t") and not in_brace:
            if token:
                result.append(token)
                token = ""
        else:
            token += ch
    if token:
        result.append(token)
    # Normalizar rutas
    cleaned = []
    for p in result:
        p = p.strip()
        if not p:
            continue
        # tkinterdnd2 a veces usa / en Windows
        cleaned.append(os.path.normpath(p))
    return cleaned


def is_supported_image(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_IMAGE_EXTS


def is_supported_pdf(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_PDF_EXTS


def is_supported_file(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTS


def file_kind(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in SUPPORTED_PDF_EXTS:
        return "pdf"
    if ext in SUPPORTED_IMAGE_EXTS:
        return "image"
    return "other"


class ImageToPDFApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1180x760")
        self.root.minsize(1020, 680)
        self.root.configure(bg=COLOR_BG)

        icon_path = get_icon_path()
        if icon_path:
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        self.items: List[InputItem] = []
        self.preview_photo: Optional[ImageTk.PhotoImage] = None
        self.last_output_path: Optional[str] = None
        self.output_dir: Optional[str] = None

        self._setup_styles()
        self._build_ui()
        self._setup_dnd()

    def _setup_styles(self):
        style = ttk.Style(self.root)
        # Use a theme that respects custom colors reasonably well on Windows
        if "clam" in style.theme_names():
            style.theme_use("clam")
        elif "vista" in style.theme_names():
            style.theme_use("vista")

        self.style = style
        style.configure(".", font=("Segoe UI", 9))
        style.configure("App.TFrame", background=COLOR_BG)
        style.configure("Card.TFrame", background=COLOR_SURFACE)
        style.configure("Header.TFrame", background=COLOR_HEADER_BG)

        style.configure("HeaderTitle.TLabel", background=COLOR_HEADER_BG, foreground=COLOR_HEADER_TEXT, font=("Segoe UI Semibold", 16))
        style.configure("HeaderSub.TLabel", background=COLOR_HEADER_BG, foreground=COLOR_HEADER_SUBTEXT, font=("Segoe UI", 9))

        style.configure("CardTitle.TLabel", background=COLOR_SURFACE, foreground=COLOR_TEXT, font=("Segoe UI Semibold", 11))
        style.configure("CardText.TLabel", background=COLOR_SURFACE, foreground=COLOR_TEXT_MUTED, font=("Segoe UI", 9))
        style.configure("Body.TLabel", background=COLOR_BG, foreground=COLOR_TEXT, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=COLOR_BG, foreground=COLOR_TEXT_MUTED, font=("Segoe UI", 9))
        style.configure("Surface.TLabel", background=COLOR_SURFACE, foreground=COLOR_TEXT, font=("Segoe UI", 9))
        style.configure("SurfaceMuted.TLabel", background=COLOR_SURFACE, foreground=COLOR_TEXT_MUTED, font=("Segoe UI", 9))

        style.configure("TSeparator", background=COLOR_BORDER)

        # Buttons
        style.configure(
            "Secondary.TButton",
            font=("Segoe UI", 9),
            padding=(10, 6),
            background=COLOR_SURFACE,
            foreground=COLOR_TEXT,
            bordercolor=COLOR_BORDER,
            lightcolor=COLOR_BORDER,
            darkcolor=COLOR_BORDER,
        )
        style.map(
            "Secondary.TButton",
            background=[("active", "#30363d"), ("pressed", "#282e36")],
            foreground=[("active", COLOR_TEXT), ("pressed", COLOR_TEXT)],
            bordercolor=[("active", "#8b949e"), ("pressed", "#8b949e")],
        )

        style.configure(
            "Primary.TButton",
            font=("Segoe UI Semibold", 10),
            padding=(12, 8),
            background=COLOR_PRIMARY,
            foreground=COLOR_PRIMARY_TEXT,
            bordercolor=COLOR_PRIMARY,
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLOR_PRIMARY_HOVER), ("pressed", COLOR_PRIMARY_ACTIVE), ("disabled", "#1a4a2e")],
            foreground=[("disabled", "#c9d1d9")],
            bordercolor=[("active", COLOR_PRIMARY_HOVER), ("pressed", COLOR_PRIMARY_ACTIVE), ("disabled", "#1a4a2e")],
        )

        style.configure(
            "Ghost.TButton",
            font=("Segoe UI", 9),
            padding=(8, 5),
            background=COLOR_SURFACE,
            foreground=COLOR_TEXT,
        )
        style.map("Ghost.TButton", background=[("active", "#30363d"), ("pressed", "#282e36")], foreground=[("active", COLOR_TEXT)])

        # Inputs
        style.configure("TCombobox", padding=4, fieldbackground=COLOR_SURFACE_ALT, background=COLOR_SURFACE_ALT, foreground=COLOR_TEXT, arrowcolor=COLOR_TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", COLOR_SURFACE_ALT)], foreground=[("readonly", COLOR_TEXT)], selectbackground=[("readonly", COLOR_LISTBOX_SELECT)], selectforeground=[("readonly", COLOR_LISTBOX_SELECT_TEXT)])
        style.configure("TSpinbox", padding=4, fieldbackground=COLOR_SURFACE_ALT, foreground=COLOR_TEXT, arrowcolor=COLOR_TEXT, background=COLOR_SURFACE_ALT)
        style.map("TSpinbox", fieldbackground=[("readonly", COLOR_SURFACE_ALT)], foreground=[("readonly", COLOR_TEXT)])
        # Make combobox popup list dark on Windows/tk
        self.root.option_add("*TCombobox*Listbox.background", COLOR_SURFACE_ALT)
        self.root.option_add("*TCombobox*Listbox.foreground", COLOR_TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", COLOR_LISTBOX_SELECT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", COLOR_LISTBOX_SELECT_TEXT)

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=COLOR_HEADER_BG, height=72)
        header.pack(fill=tk.X, side=tk.TOP)
        header.pack_propagate(False)

        header_inner = tk.Frame(header, bg=COLOR_HEADER_BG)
        header_inner.pack(fill=tk.BOTH, expand=True, padx=20, pady=12)

        title_row = tk.Frame(header_inner, bg=COLOR_HEADER_BG)
        title_row.pack(fill=tk.X)
        tk.Label(
            title_row,
            text=APP_NAME,
            bg=COLOR_HEADER_BG,
            fg=COLOR_HEADER_TEXT,
            font=("Segoe UI Semibold", 18),
        ).pack(side=tk.LEFT)
        tk.Label(
            title_row,
            text="  ·  une imágenes y PDFs",
            bg=COLOR_HEADER_BG,
            fg=COLOR_HEADER_SUBTEXT,
            font=("Segoe UI", 10),
        ).pack(side=tk.LEFT, pady=(6, 0))

        tk.Label(
            header_inner,
            text="Combina imágenes y archivos PDF en un solo documento, con un flujo claro y ordenado.",
            bg=COLOR_HEADER_BG,
            fg=COLOR_HEADER_SUBTEXT,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(2, 0))

        # Main content
        main = tk.Frame(self.root, bg=COLOR_BG)
        main.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        left = tk.Frame(main, bg=COLOR_BG)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        right = tk.Frame(main, bg=COLOR_BG, width=400)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False, padx=(14, 0))
        right.pack_propagate(False)
        self._right_panel = right

        # --- Left card: file list ---
        list_card = self._card(left)
        list_card.pack(fill=tk.BOTH, expand=True)

        list_header = tk.Frame(list_card, bg=COLOR_SURFACE)
        list_header.pack(fill=tk.X, padx=16, pady=(14, 8))
        tk.Label(list_header, text="Archivos", bg=COLOR_SURFACE, fg=COLOR_TEXT, font=("Segoe UI Semibold", 12)).pack(side=tk.LEFT)
        self.count_badge = tk.Label(
            list_header,
            text="0",
            bg="#1f3a5f",
            fg="#58a6ff",
            font=("Segoe UI Semibold", 9),
            padx=8,
            pady=2,
        )
        self.count_badge.pack(side=tk.LEFT, padx=(8, 0))

        tk.Label(
            list_card,
            text="Agrega imágenes o PDFs, ordénalos y crea un solo PDF. El orden de la lista define el orden final.",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 9),
            justify="left",
            wraplength=520,
        ).pack(anchor="w", padx=16, pady=(0, 10))

        # Toolbar
        toolbar = tk.Frame(list_card, bg=COLOR_SURFACE)
        toolbar.pack(fill=tk.X, padx=16, pady=(0, 10))

        self._make_secondary_button(toolbar, "＋ Agregar archivos", self.add_files).pack(side=tk.LEFT)
        self._make_secondary_button(toolbar, "Editar páginas PDF…", self.edit_selected_pdf).pack(side=tk.LEFT, padx=8)
        self._make_secondary_button(toolbar, "Quitar seleccionados", self.remove_selected).pack(side=tk.LEFT)
        self._make_secondary_button(toolbar, "Limpiar lista", self.clear_list).pack(side=tk.LEFT, padx=(8, 0))

        order_frame = tk.Frame(toolbar, bg=COLOR_SURFACE)
        order_frame.pack(side=tk.RIGHT)
        tk.Label(order_frame, text="Orden:", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9)).pack(side=tk.LEFT, padx=(0, 6))
        self._make_secondary_button(order_frame, "↑ Subir", self.move_up).pack(side=tk.LEFT)
        self._make_secondary_button(order_frame, "↓ Bajar", self.move_down).pack(side=tk.LEFT, padx=(6, 0))

        # List area
        list_wrap = tk.Frame(list_card, bg=COLOR_SURFACE)
        list_wrap.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        list_border = tk.Frame(list_wrap, bg=COLOR_BORDER, bd=0, highlightthickness=0)
        list_border.pack(fill=tk.BOTH, expand=True)

        list_inner = tk.Frame(list_border, bg=COLOR_SURFACE)
        list_inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        self.listbox = tk.Listbox(
            list_inner,
            selectmode=tk.EXTENDED,
            activestyle="none",
            borderwidth=0,
            highlightthickness=0,
            relief="flat",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT,
            selectbackground=COLOR_LISTBOX_SELECT,
            selectforeground=COLOR_LISTBOX_SELECT_TEXT,
            font=("Segoe UI", 10),
        )
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_selection_change)

        scrollbar = ttk.Scrollbar(list_inner, orient=tk.VERTICAL, command=self.listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.config(yscrollcommand=scrollbar.set)

        # Empty hint shown via placeholder in listbox when empty
        self._refresh_empty_hint()

        # --- Right: fixed action area (always visible) ---
        action_card = self._card(right)
        action_card.pack(side=tk.BOTTOM, fill=tk.X, pady=(12, 0))

        action_inner = tk.Frame(action_card, bg=COLOR_SURFACE)
        action_inner.pack(fill=tk.X, padx=16, pady=14)

        self.create_btn = tk.Button(
            action_inner,
            text="Crear PDF",
            command=self.create_pdf,
            bg=COLOR_PRIMARY,
            fg=COLOR_PRIMARY_TEXT,
            activebackground=COLOR_PRIMARY_HOVER,
            activeforeground=COLOR_PRIMARY_TEXT,
            font=("Segoe UI Semibold", 10),
            relief="flat",
            bd=0,
            padx=14,
            pady=10,
            cursor="hand2",
        )
        self.create_btn.pack(fill=tk.X)
        self.create_btn.bind("<Enter>", lambda _e: self.create_btn.config(bg=COLOR_PRIMARY_HOVER) if self.create_btn["state"] != "disabled" else None)
        self.create_btn.bind("<Leave>", lambda _e: self.create_btn.config(bg=COLOR_PRIMARY) if self.create_btn["state"] != "disabled" else None)

        # Output folder config
        out_wrap = tk.Frame(action_inner, bg=COLOR_SURFACE)
        out_wrap.pack(fill=tk.X, pady=(12, 0))
        tk.Label(
            out_wrap,
            text="Carpeta de salida",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT,
            font=("Segoe UI Semibold", 9),
        ).pack(anchor="w")
        self.output_dir_var = tk.StringVar(value="Preguntar al guardar (predeterminado)")
        self.output_dir_label = tk.Label(
            out_wrap,
            textvariable=self.output_dir_var,
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.output_dir_label.pack(fill=tk.X, pady=(4, 6))

        out_btns = tk.Frame(out_wrap, bg=COLOR_SURFACE)
        out_btns.pack(fill=tk.X)
        self._make_secondary_button(out_btns, "Cambiar carpeta…", self.choose_output_folder).pack(side=tk.LEFT)
        self._make_secondary_button(out_btns, "Usar predeterminada", self.clear_output_folder).pack(side=tk.LEFT, padx=(8, 0))

        self.open_folder_btn = tk.Button(
            action_inner,
            text="Abrir carpeta del último PDF",
            command=self.open_last_output_folder,
            bg=COLOR_SURFACE,
            fg=COLOR_ACCENT,
            activebackground="#21262d",
            activeforeground=COLOR_ACCENT,
            font=("Segoe UI", 9),
            relief="flat",
            bd=0,
            padx=10,
            pady=6,
            cursor="hand2",
            state=tk.DISABLED,
        )
        self.open_folder_btn.pack(fill=tk.X, pady=(10, 0))

        # --- Right: scrollable options/preview area ---
        right_scroll_wrap = tk.Frame(right, bg=COLOR_BG)
        right_scroll_wrap.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self._right_canvas = tk.Canvas(right_scroll_wrap, bg=COLOR_BG, highlightthickness=0, bd=0)
        right_scrollbar = ttk.Scrollbar(right_scroll_wrap, orient=tk.VERTICAL, command=self._right_canvas.yview)
        self._right_canvas.configure(yscrollcommand=right_scrollbar.set)
        right_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._right_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._right_scroll_content = tk.Frame(self._right_canvas, bg=COLOR_BG)
        self._right_scroll_window = self._right_canvas.create_window((0, 0), window=self._right_scroll_content, anchor="nw")

        def _on_right_content_configure(_event=None):
            self._right_canvas.configure(scrollregion=self._right_canvas.bbox("all"))
            # show/hide scrollbar hint by keeping it simple; always visible is fine on Windows

        def _on_right_canvas_configure(event):
            self._right_canvas.itemconfigure(self._right_scroll_window, width=event.width)

        self._right_scroll_content.bind("<Configure>", _on_right_content_configure)
        self._right_canvas.bind("<Configure>", _on_right_canvas_configure)

        def _on_mousewheel(event):
            # Only scroll when pointer is over right panel
            if self._right_canvas.winfo_height() < self._right_scroll_content.winfo_reqheight():
                delta = int(-1 * (event.delta / 120)) if event.delta else 0
                if delta:
                    self._right_canvas.yview_scroll(delta, "units")

        # Bind mousewheel globally but guard by pointer position
        def _bind_mousewheel(_event=None):
            self.root.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_mousewheel(_event=None):
            self.root.unbind_all("<MouseWheel>")

        right_scroll_wrap.bind("<Enter>", _bind_mousewheel)
        right_scroll_wrap.bind("<Leave>", _unbind_mousewheel)
        self._right_canvas.bind("<Enter>", _bind_mousewheel)
        self._right_canvas.bind("<Leave>", _unbind_mousewheel)

        # --- Right: preview card ---
        preview_card = self._card(self._right_scroll_content)
        preview_card.pack(fill=tk.X)

        tk.Label(preview_card, text="Vista previa", bg=COLOR_SURFACE, fg=COLOR_TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=16, pady=(14, 4))
        tk.Label(preview_card, text="Selecciona un archivo para ver su vista previa o detalles.", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 10))

        preview_border = tk.Frame(preview_card, bg=COLOR_BORDER)
        preview_border.pack(fill=tk.X, padx=16, pady=(0, 10))
        preview_inner = tk.Frame(preview_border, bg="#0d1117", height=220)
        preview_inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        preview_inner.pack_propagate(False)

        self.preview_label = tk.Label(
            preview_inner,
            text="Sin archivo seleccionado",
            bg="#0d1117",
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 10),
            justify="center",
            anchor="center",
        )
        self.preview_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.file_info_label = tk.Label(
            preview_card,
            text="Ningún archivo seleccionado",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=300,
        )
        self.file_info_label.pack(fill=tk.X, padx=16, pady=(0, 14))

        # --- Right: settings card ---
        settings_card = self._card(self._right_scroll_content)
        settings_card.pack(fill=tk.X, pady=(12, 0))

        tk.Label(settings_card, text="Configuración del PDF", bg=COLOR_SURFACE, fg=COLOR_TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=16, pady=(14, 4))
        tk.Label(settings_card, text="Estos ajustes se aplican a las imágenes. Los PDFs se anexan tal como están.", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9), wraplength=300, justify="left").pack(anchor="w", padx=16, pady=(0, 10))

        form = tk.Frame(settings_card, bg=COLOR_SURFACE)
        form.pack(fill=tk.X, padx=16, pady=(0, 14))

        self.page_size_var = tk.StringVar(value="A4")
        self.orientation_var = tk.StringVar(value="Automática")
        self.fit_var = tk.StringVar(value="Ajustar")
        self.margin_var = tk.StringVar(value="10")
        self.compress_var = tk.StringVar(value="0% - Sin reducir")
        self.estimate_var = tk.StringVar(value="Tamaño estimado: —")
        self.reduce_percent_var = tk.StringVar(value="50")

        self._form_row(form, "Tamaño de página", 0)
        ttk.Combobox(form, textvariable=self.page_size_var, values=["A4", "Carta", "Original"], state="readonly", width=16).grid(row=0, column=1, sticky="ew", pady=4)

        self._form_row(form, "Orientación", 1)
        ttk.Combobox(form, textvariable=self.orientation_var, values=["Automática", "Vertical", "Horizontal"], state="readonly", width=16).grid(row=1, column=1, sticky="ew", pady=4)

        self._form_row(form, "Ajuste de imagen", 2)
        ttk.Combobox(form, textvariable=self.fit_var, values=["Ajustar", "Rellenar", "Original"], state="readonly", width=16).grid(row=2, column=1, sticky="ew", pady=4)

        self._form_row(form, "Márgenes (mm)", 3)
        ttk.Spinbox(form, from_=0, to=50, increment=1, textvariable=self.margin_var, width=14).grid(row=3, column=1, sticky="ew", pady=4)

        self._form_row(form, "Reducir peso", 4)
        self.compress_combo = ttk.Combobox(
            form,
            textvariable=self.compress_var,
            values=[
                "0% - Sin reducir",
                "10% - Reducción ligera",
                "20% - Reducción ligera",
                "30% - Reducción media",
                "40% - Reducción media",
                "50% - Reducción media",
                "60% - Reducción fuerte",
                "70% - Reducción fuerte",
                "80% - Reducción muy fuerte",
                "90% - Reducción extrema",
                "100% - Máximo",
            ],
            state="readonly",
            width=22,
        )
        self.compress_combo.grid(row=4, column=1, sticky="ew", pady=4)
        self.compress_combo.bind("<<ComboboxSelected>>", self._on_compress_mode_change)

        self.estimate_label = tk.Label(
            form,
            textvariable=self.estimate_var,
            bg=COLOR_SURFACE,
            fg=COLOR_ACCENT,
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=250,
        )
        self.estimate_label.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        self._on_compress_mode_change()

        form.grid_columnconfigure(1, weight=1)

        # Footer/status bar
        footer = tk.Frame(self.root, bg=COLOR_SURFACE, highlightthickness=1, highlightbackground=COLOR_BORDER)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self.status_dot = tk.Label(footer, text="●", bg=COLOR_SURFACE, fg="#3fb950", font=("Segoe UI", 9))
        self.status_dot.pack(side=tk.LEFT, padx=(14, 6), pady=8)

        self.status_var = tk.StringVar(value="Listo.")
        self.status_label = tk.Label(footer, textvariable=self.status_var, bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9), anchor="w")
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=8)

        self.hint_label = tk.Label(
            footer,
            text="Formatos: PNG, JPG, JPEG, BMP, TIFF, WEBP, PDF  ·  Salida configurable",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 9),
        )
        self.hint_label.pack(side=tk.RIGHT, padx=14, pady=8)

        self._update_count()

    def _card(self, parent):
        outer = tk.Frame(parent, bg=COLOR_BORDER)
        inner = tk.Frame(outer, bg=COLOR_SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        outer.inner = inner  # convenience, but we return outer; use outer.inner for content
        # Return a proxy-like: actually return inner but keep border by packing inner inside outer
        # Simpler: return inner and caller packs outer; so restructure.
        # We'll instead return the inner frame and also expose a method. Easier to just use a helper that returns inner.
        outer.pack_forget()
        inner.pack_forget()
        # Build properly
        wrapper = tk.Frame(parent, bg=COLOR_BORDER)
        card = tk.Frame(wrapper, bg=COLOR_SURFACE, highlightthickness=0)
        card.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        # store wrapper on card for packing helpers
        card._wrapper = wrapper  # type: ignore[attr-defined]
        # Monkey-patch pack/grid/place to operate on wrapper for layout convenience
        original_pack = card.pack

        def pack_proxy(**kwargs):
            wrapper.pack(**kwargs)

        def grid_proxy(**kwargs):
            wrapper.grid(**kwargs)

        card.pack = pack_proxy  # type: ignore[assignment]
        card.grid = grid_proxy  # type: ignore[assignment]
        return card

    def _make_secondary_button(self, parent, text, command):
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT,
            activebackground="#f3f4f6",
            activeforeground=COLOR_TEXT,
            font=("Segoe UI", 9),
            relief="solid",
            bd=1,
            highlightthickness=0,
            padx=10,
            pady=5,
            cursor="hand2",
        )
        btn.configure(highlightbackground=COLOR_BORDER, highlightcolor=COLOR_BORDER)
        # On Windows, relief solid border color is system-dependent; still looks clean enough.
        btn.bind("<Enter>", lambda _e: btn.config(bg="#30363d"))
        btn.bind("<Leave>", lambda _e: btn.config(bg=COLOR_SURFACE))
        return btn

    def _compression_percent(self) -> int:
        text = self.compress_var.get()
        digits = ""
        for ch in text:
            if ch.isdigit():
                digits += ch
            else:
                break
        try:
            pct = int(digits) if digits else 0
        except ValueError:
            pct = 0
        return max(0, min(100, pct))

    def _approx_source_size(self) -> int:
        """Approximate source bytes from selected files (PDFs use full size; images use file size)."""
        total = 0
        for item in self.items:
            try:
                if item.kind == "pdf" and item.selected_pages is not None:
                    total_pages = self._get_pdf_page_count(item.path)
                    if total_pages:
                        total += int(os.path.getsize(item.path) * (len(item.selected_pages) / total_pages))
                    else:
                        total += os.path.getsize(item.path)
                else:
                    total += os.path.getsize(item.path)
            except Exception:
                continue
        return total

    def _format_size(self, nbytes: int) -> str:
        if nbytes < 0:
            nbytes = 0
        kb = nbytes / 1024
        if kb < 1024:
            return f"{kb:.0f} KB"
        return f"{kb/1024:.1f} MB"

    def _update_size_estimate(self):
        if not hasattr(self, "estimate_var"):
            return
        if not self.items:
            self.estimate_var.set("Tamaño estimado: — (agrega archivos)")
            return
        pct = self._compression_percent()
        source = self._approx_source_size()
        if pct == 0:
            self.estimate_var.set(f"Tamaño estimado: ~{self._format_size(source)} (sin reducir)")
            return
        # Empirical mapping: higher percent -> smaller file. Used only for display.
        # 10% ~ 0.92x, 50% ~ 0.55x, 100% ~ 0.10x of source (very rough).
        t = pct / 100.0
        factor = 1.0 - (0.90 * (t ** 0.72))
        estimate = int(source * factor)
        self.estimate_var.set(f"Tamaño estimado: ~{self._format_size(estimate)} ({pct}% menos, aproximado)")

    def _on_compress_mode_change(self, _event=None):
        self._update_size_estimate()

    def _form_row(self, parent, label, row):
        tk.Label(
            parent,
            text=label,
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT,
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))

    def _setup_dnd(self):
        if not DND_AVAILABLE:
            self.set_status("Listo. Consejo: instala 'tkinterdnd2' para habilitar arrastrar y soltar.")
            return
        # Registrar la lista como destino de drop
        try:
            self.listbox.drop_target_register(DND_FILES)
            self.listbox.dnd_bind("<<Drop>>", self.on_drop_files)
            self.set_status("Listo. Puedes arrastrar y soltar imágenes o PDFs en la lista.")
        except Exception:
            self.set_status("Listo. (No se pudo activar arrastrar y soltar en este equipo.)")

        # Responsive layout adjustments
        self.root.bind("<Configure>", self._on_window_resize)

    def _on_window_resize(self, event=None):
        # Only respond to root resize events
        if event is not None and getattr(event, "widget", None) is not self.root:
            return
        try:
            w = self.root.winfo_width()
            h = self.root.winfo_height()
        except Exception:
            return
        # Adjust right panel width for small windows
        if hasattr(self, "_right_panel"):
            target = 400
            if w < 1100:
                target = 340
            if w < 980:
                target = 300
            try:
                self._right_panel.configure(width=target)
            except Exception:
                pass
        # Make preview a bit more compact on short windows
        if hasattr(self, "preview_label"):
            try:
                # Keep it reasonable; height is controlled by parent frame pack
                pass
            except Exception:
                pass

    # --- Utilidades UI ---
    def set_status(self, msg: str, kind: str = "info"):
        self.status_var.set(msg)
        colors = {
            "info": "#3fb950",
            "working": "#d29922",
            "error": "#f85149",
        }
        self.status_dot.config(fg=colors.get(kind, "#1a7f37"))
        self.root.update_idletasks()

    def _update_count(self):
        count = len(self.items)
        self.count_badge.config(text=str(count))
        if hasattr(self, "file_info_label") and not self.listbox.curselection():
            if count == 0:
                self.file_info_label.config(text="Ningún archivo seleccionado")
            else:
                images = sum(1 for it in self.items if it.kind == "image")
                pdfs = sum(1 for it in self.items if it.kind == "pdf")
                parts = []
                if images:
                    parts.append(f"{images} imagen(es)")
                if pdfs:
                    parts.append(f"{pdfs} PDF(s)")
                detail = " · ".join(parts) if parts else f"{count} archivo(s)"
                self.file_info_label.config(text=f"{count} archivo(s) en la lista ({detail}). Selecciona uno para ver detalles.")

    def _refresh_empty_hint(self):
        # Listbox doesn't support placeholder natively; show a subtle message when empty.
        if not self.items:
            self.listbox.delete(0, tk.END)
            self.listbox.insert(tk.END, "  Suelta imágenes o PDFs aquí o usa “Agregar archivos”…")
            self.listbox.itemconfig(0, fg=COLOR_TEXT_MUTED, selectbackground=COLOR_SURFACE, selectforeground=COLOR_TEXT_MUTED)
            self._empty_hint_active = True
        else:
            self._empty_hint_active = False

    def _item_label(self, item: InputItem) -> str:
        prefix = "[PDF] " if item.kind == "pdf" else "[IMG] "
        name = os.path.basename(item.path)
        if item.kind == "pdf" and item.selected_pages is not None:
            total = self._get_pdf_page_count(item.path)
            if total is not None:
                return f"  {prefix}{name} ({len(item.selected_pages)}/{total} pág.)"
            return f"  {prefix}{name} ({len(item.selected_pages)} pág.)"
        if item.kind == "pdf":
            total = self._get_pdf_page_count(item.path)
            if total is not None:
                return f"  {prefix}{name} ({total} pág.)"
        return f"  {prefix}{name}"

    def refresh_listbox(self, select_indices: Optional[List[int]] = None):
        self._empty_hint_active = False
        self.listbox.delete(0, tk.END)
        for item in self.items:
            self.listbox.insert(tk.END, self._item_label(item))
        self._update_count()
        if not self.items:
            self._refresh_empty_hint()
            self.preview_label.config(image="", text="Sin archivo seleccionado")
            self.preview_photo = None
            return
        if select_indices:
            for i in select_indices:
                if 0 <= i < self.listbox.size():
                    self.listbox.selection_set(i)
            if select_indices:
                self.listbox.see(select_indices[-1])
        self.update_preview_from_selection()

    def _normalize_pdf_pages(self, spec, total_pages: int) -> List[dict]:
        """Normalize page selection to [{'index': int, 'rotation': int}, ...]. Accepts legacy int lists."""
        result = []
        if spec is None:
            spec = list(range(total_pages))
        seen = set()
        for entry in spec:
            if isinstance(entry, int):
                idx = entry
                rot = 0
            elif isinstance(entry, dict):
                idx = entry.get("index")
                rot = entry.get("rotation", 0)
            else:
                continue
            if not isinstance(idx, int) or not (0 <= idx < total_pages):
                continue
            if not isinstance(rot, int):
                rot = 0
            rot = rot % 360
            if rot not in (0, 90, 180, 270):
                rot = (round(rot / 90) * 90) % 360
            # keep unique by index to preserve previous behavior
            if idx in seen:
                continue
            seen.add(idx)
            result.append({"index": idx, "rotation": rot})
        return result

    def _add_path_if_supported(self, path: str) -> bool:
        if not path or not os.path.isfile(path) or not is_supported_file(path):
            return False
        norm = os.path.normpath(path)
        if any(it.path == norm for it in self.items):
            return False
        kind = file_kind(norm)
        if kind not in ("image", "pdf"):
            return False
        selected_pages = None
        if kind == "pdf":
            total = self._get_pdf_page_count(norm)
            if total is not None:
                selected_pages = [{"index": i, "rotation": 0} for i in range(total)]
        self.items.append(InputItem(path=norm, kind=kind, selected_pages=selected_pages))
        return True

    def add_paths(self, paths: List[str]):
        added = 0
        skipped = 0
        for p in paths:
            if not p:
                continue
            if os.path.isdir(p):
                # Si sueltan una carpeta, agregar archivos soportados dentro (no recursivo)
                try:
                    for name in sorted(os.listdir(p)):
                        fp = os.path.join(p, name)
                        if os.path.isfile(fp) and is_supported_file(fp):
                            if self._add_path_if_supported(fp):
                                added += 1
                except Exception:
                    skipped += 1
                continue
            if not os.path.isfile(p) or not is_supported_file(p):
                skipped += 1
                continue
            if self._add_path_if_supported(p):
                added += 1
            else:
                # duplicate or unsupported
                if os.path.normpath(p) not in [it.path for it in self.items]:
                    skipped += 1
        if added or skipped or self.items:
            self.refresh_listbox(select_indices=[len(self.items) - 1] if self.items else None)
        self._update_size_estimate()
        if added and skipped:
            self.set_status(f"Se agregaron {added} archivo(s). Se omitieron {skipped} elemento(s).")
        elif added:
            self.set_status(f"Se agregaron {added} archivo(s).")
        elif skipped:
            self.set_status(f"No se agregaron archivos. Se omitieron {skipped} elemento(s).", "error")
        else:
            self.set_status("No se seleccionaron archivos nuevos.")

    # --- Acciones ---
    def add_files(self):
        filetypes = [
            ("Archivos soportados", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.pdf"),
            ("Imágenes", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"),
            ("PDF", "*.pdf"),
            ("Todos los archivos", "*.*"),
        ]
        paths = filedialog.askopenfilenames(title="Seleccionar archivos (imágenes o PDFs)", filetypes=filetypes)
        if not paths:
            return
        self.add_paths(list(paths))

    # Compatibilidad interna
    def add_images(self):
        self.add_files()

    def on_drop_files(self, event):
        try:
            paths = parse_dnd_file_list(event.data)
            self.add_paths(paths)
        except Exception as e:
            messagebox.showerror("Error al soltar archivos", f"No se pudieron procesar los archivos:\n{e}")

    def _has_real_selection(self):
        if getattr(self, "_empty_hint_active", False):
            return False
        return bool(self.listbox.curselection())

    def remove_selected(self):
        if not self._has_real_selection():
            return
        sel = list(self.listbox.curselection())
        if not sel:
            return
        for index in reversed(sel):
            if 0 <= index < len(self.items):
                del self.items[index]
        # seleccionar un elemento cercano
        next_sel = []
        if self.items:
            next_index = min(sel[0], len(self.items) - 1)
            next_sel = [next_index]
        self.refresh_listbox(select_indices=next_sel)
        self._update_size_estimate()
        self.set_status("Archivos eliminados de la lista.")

    def clear_list(self):
        if not self.items:
            return
        if not messagebox.askyesno("Confirmar", "¿Quieres limpiar toda la lista de archivos?"):
            return
        self.items.clear()
        self.refresh_listbox()
        self._update_size_estimate()
        self.set_status("Lista vacía.")

    def move_up(self):
        if not self._has_real_selection():
            return
        sel = list(self.listbox.curselection())
        if not sel or sel[0] == 0:
            return
        for i in sel:
            if i == 0:
                continue
            self.items[i - 1], self.items[i] = self.items[i], self.items[i - 1]
        new_sel = [i - 1 for i in sel if i > 0]
        self.refresh_listbox(select_indices=new_sel)
        self.set_status("Orden actualizado.")

    def move_down(self):
        if not self._has_real_selection():
            return
        sel = list(self.listbox.curselection())
        if not sel:
            return
        if sel[-1] >= len(self.items) - 1:
            return
        for i in reversed(sel):
            if i >= len(self.items) - 1:
                continue
            self.items[i + 1], self.items[i] = self.items[i], self.items[i + 1]
        new_sel = [i + 1 for i in sel if i < len(self.items) - 1]
        self.refresh_listbox(select_indices=new_sel)
        self.set_status("Orden actualizado.")

    def on_selection_change(self, _event=None):
        self.update_preview_from_selection()

    def update_preview_from_selection(self):
        if getattr(self, "_empty_hint_active", False):
            return
        sel = self.listbox.curselection()
        if not sel:
            self._update_count()
            if not self.items:
                self.preview_label.config(image="", text="Sin archivo seleccionado")
                self.preview_photo = None
                self.file_info_label.config(text="Ningún archivo seleccionado")
            return
        index = sel[0]
        if index < 0 or index >= len(self.items):
            return
        item = self.items[index]
        self.show_preview(item)

    def show_preview(self, item: InputItem):
        path = item.path
        kind = item.kind
        try:
            size_kb = os.path.getsize(path) / 1024
            size_text = f"{size_kb:.0f} KB" if size_kb < 1024 else f"{size_kb/1024:.2f} MB"
        except Exception:
            size_text = "Tamaño desconocido"

        if kind == "pdf":
            self.preview_photo = None
            page_count = "?"
            if PdfReader is not None:
                try:
                    reader = PdfReader(path)
                    page_count = str(len(reader.pages))
                except Exception:
                    page_count = "?"
            self.preview_label.config(
                image="",
                text=f"PDF\n\n{os.path.basename(path)}\n{page_count} página(s)",
            )
            selected = len(item.selected_pages) if item.selected_pages is not None else page_count
            extra = f" · {selected} seleccionada(s)" if item.selected_pages is not None else ""
            self.file_info_label.config(text=f"{os.path.basename(path)}\nPDF · {page_count} página(s){extra} · {size_text}")
            return

        try:
            with Image.open(path) as img:
                img = img.copy()
                original_size = img.size
            # convertir para mostrar
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            # tamaño máximo del preview
            max_w, max_h = 320, 220
            img.thumbnail((max_w, max_h), Image.LANCZOS)
            self.preview_photo = ImageTk.PhotoImage(img)
            self.preview_label.config(image=self.preview_photo, text="")
            self.file_info_label.config(
                text=f"{os.path.basename(path)}\nImagen · {original_size[0]} × {original_size[1]} px · {size_text}"
            )
        except Exception as e:
            self.preview_label.config(image="", text="No se pudo mostrar\nla vista previa")
            self.preview_photo = None
            self.file_info_label.config(text=os.path.basename(path))
            self.set_status(f"Error al previsualizar: {e}", "error")

    def _get_settings(self) -> Optional[PageSettings]:
        try:
            margin = float(self.margin_var.get().strip().replace(",", "."))
        except ValueError:
            messagebox.showerror("Valor inválido", "El margen debe ser un número (en milímetros).")
            return None
        if margin < 0 or margin > 50:
            messagebox.showerror("Valor inválido", "El margen debe estar entre 0 y 50 mm.")
            return None
        return PageSettings(
            page_size_name=self.page_size_var.get(),
            orientation=self.orientation_var.get(),
            fit_mode=self.fit_var.get(),
            margin_mm=margin,
        )

    def _get_compress_settings(self) -> Optional[tuple]:
        """Return (mode, percent) where mode is 'none'|'max'|'custom'."""
        pct = self._compression_percent()
        if pct <= 0:
            return ("none", 0)
        if pct >= 100:
            return ("max", 100)
        return ("custom", pct)

    def _validate_pdf_candidate(self, tmp_path: str, expected_pages: int) -> bool:
        """Check a generated PDF has the same pages and renders before accepting it."""
        check = None
        try:
            check = fitz.open(tmp_path)
            if expected_pages and len(check) != expected_pages:
                return False
            for i in range(len(check)):
                pix = check.load_page(i).get_pixmap(matrix=fitz.Matrix(0.08, 0.08), alpha=False)
                if not pix.samples:
                    return False
            return True
        except Exception:
            return False
        finally:
            if check is not None:
                try:
                    check.close()
                except Exception:
                    pass

    def _compress_pdf(self, path: str, mode: str, percent: int = 0):
        """Reduce PDF size. Generates several candidates and keeps only the smallest.

        Returns (before, after). If no candidate is smaller, the original is left
        untouched and (before, before) is returned.
        """
        if fitz is None:
            raise RuntimeError("Para reducir el peso del PDF necesitas instalar 'pymupdf'.")

        before = os.path.getsize(path)
        try:
            original_pages = len(fitz.open(path))
        except Exception:
            original_pages = 0

        save_options = [
            # Structural cleanup without object streams (often best for small/vector PDFs)
            dict(garbage=4, clean=True, deflate=True, deflate_images=True,
                 deflate_fonts=True, compression_effort=9, use_objstms=0),
            # Same but with object streams (sometimes smaller for image-heavy PDFs)
            dict(garbage=4, clean=True, deflate=True, deflate_images=True,
                 deflate_fonts=True, compression_effort=9, use_objstms=1),
            # Conservative pass: do not recompress image/font streams
            dict(garbage=3, clean=False, deflate=True, deflate_images=False,
                 deflate_fonts=False, compression_effort=0, use_objstms=0),
        ]

        candidates = []  # (size, tmp_path, label)
        made_tmps = []

        def try_save(label, doc_factory, opts):
            tmp = path + ".klanpdf_" + label + ".tmp"
            made_tmps.append(tmp)
            doc = None
            try:
                doc = doc_factory()
                doc.save(tmp, **opts)
                if self._validate_pdf_candidate(tmp, original_pages):
                    candidates.append((os.path.getsize(tmp), tmp, label))
                else:
                    os.remove(tmp)
            except Exception:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass

        # 1) Structural-only candidates (no quality loss at all)
        for i, opts in enumerate(save_options):
            try_save("clean%d" % i, lambda: fitz.open(path), opts)

        # 2) Image-recompressed candidate, only when a reduction was requested
        if mode == "max" or (mode == "custom" and percent > 0):
            if mode == "max" or percent >= 100:
                scale, quality = 0.55, 55
            else:
                t = max(0.0, min(1.0, (percent - 10) / 90.0))
                scale = 1.0 - (0.45 * (0.35 + 0.65 * t))
                quality = int(round(85 - 30 * t))

            def downsampled_doc():
                doc = fitz.open(path)
                self._downsample_images(doc, scale=scale, jpeg_quality=quality)
                return doc

            for i, opts in enumerate(save_options[:2]):
                try_save("img%d" % i, downsampled_doc, opts)

        # Delete every temporary except the chosen one
        def cleanup(keep=None):
            for tmp in made_tmps:
                if tmp != keep and os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass

        if not candidates:
            cleanup()
            raise RuntimeError("No se pudo generar una versión reducida válida del PDF.")

        best_size, best_tmp, _best_label = min(candidates, key=lambda c: c[0])

        # This is the key fix: never make the file bigger.
        if best_size >= before:
            cleanup()
            return (before, before)

        try:
            os.replace(best_tmp, path)
        except Exception:
            cleanup()
            raise
        cleanup()
        return (before, best_size)

    def _downsample_images(self, doc, scale: float, jpeg_quality: int):
        """Downsample and recompress embedded raster images in a PyMuPDF document.

        Uses Page.replace_image() so the image dictionary/filters stay consistent.
        Replacing only the raw stream with JPEG bytes corrupts the image (black pages).
        """
        try:
            xref_pages: dict[int, set[int]] = {}
            for page_index in range(len(doc)):
                page = doc.load_page(page_index)
                try:
                    for img in page.get_images(full=True):
                        xref = img[0]
                        if xref:
                            xref_pages.setdefault(xref, set()).add(page_index)
                except Exception:
                    continue

            for xref, page_indexes in xref_pages.items():
                try:
                    info = doc.extract_image(xref)
                    if not info:
                        continue
                    img_bytes = info.get("image")
                    if not img_bytes:
                        continue
                    # Skip very small images (icons, tiny masks)
                    if len(img_bytes) < 8000:
                        continue
                    pil = Image.open(BytesIO(img_bytes))
                    pil.load()
                    if pil.mode not in ("RGB", "L"):
                        pil = pil.convert("RGB")
                    w, h = pil.size
                    new_w = max(1, int(w * scale))
                    new_h = max(1, int(h * scale))
                    if new_w >= w and new_h >= h:
                        continue
                    pil = pil.resize((new_w, new_h), Image.LANCZOS)
                    buf = BytesIO()
                    pil.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
                    jpeg_bytes = buf.getvalue()

                    # Important: use replace_image, not update_stream.
                    for page_index in sorted(page_indexes):
                        try:
                            page = doc.load_page(page_index)
                            page.replace_image(xref, stream=jpeg_bytes)
                        except Exception:
                            # If a page cannot be updated, leave that page untouched.
                            continue
                except Exception:
                    continue
        except Exception:
            pass

    def choose_output_folder(self):
        initial = self.output_dir if self.output_dir and os.path.isdir(self.output_dir) else os.path.expanduser("~")
        selected = filedialog.askdirectory(title="Seleccionar carpeta de salida para PDFs", initialdir=initial)
        if not selected:
            return
        self.output_dir = os.path.normpath(selected)
        self.output_dir_var.set(self.output_dir)
        self.set_status(f"Carpeta de salida configurada: {self.output_dir}")

    def clear_output_folder(self):
        self.output_dir = None
        self.output_dir_var.set("Preguntar al guardar (predeterminado)")
        self.set_status("Se usará la ubicación predeterminada al guardar.")

    def _resolve_output_path(self) -> Optional[str]:
        default_name = "klanpdf_unidos.pdf"
        if self.output_dir:
            os.makedirs(self.output_dir, exist_ok=True)
            base = os.path.join(self.output_dir, default_name)
            out_path = base
            if os.path.exists(out_path):
                stem, ext = os.path.splitext(default_name)
                n = 1
                while os.path.exists(out_path):
                    out_path = os.path.join(self.output_dir, f"{stem} ({n}){ext}")
                    n += 1
            return out_path

        out_path = filedialog.asksaveasfilename(
            title="Guardar PDF como",
            defaultextension=".pdf",
            filetypes=[("Archivo PDF", "*.pdf")],
            initialfile=default_name,
        )
        if not out_path:
            return None
        return out_path

    def edit_selected_pdf(self):
        if not self._has_real_selection():
            messagebox.showinfo("Selecciona un PDF", "Selecciona un archivo PDF de la lista para editar sus páginas.")
            return
        sel = list(self.listbox.curselection())
        if not sel:
            return
        index = sel[0]
        if index < 0 or index >= len(self.items):
            return
        item = self.items[index]
        if item.kind != "pdf":
            messagebox.showinfo("Solo PDFs", "La edición de páginas está disponible solo para archivos PDF.")
            return
        if fitz is None and PdfReader is None:
            messagebox.showerror("Falta dependencia", "No se pudo cargar el lector de PDF. Instala 'pypdf' y reinicia la app.")
            return
        PdfPagesEditor(self.root, self, item, index)

    def create_pdf(self):
        if not self.items:
            messagebox.showwarning("Sin archivos", "Agrega al menos una imagen o un PDF antes de continuar.")
            return

        settings = self._get_settings()
        if not settings:
            return
        compress = self._get_compress_settings()
        if not compress:
            return

        out_path = self._resolve_output_path()
        if not out_path:
            return

        self.create_btn.config(state=tk.DISABLED, bg="#1a4a2e", fg="#c9d1d9", cursor="arrow")
        self.set_status("Generando PDF...", "working")

        try:
            self._build_pdf(self.items, out_path, settings)
            size_info = ""
            if compress and compress[0] != "none":
                self.set_status("Reduciendo peso del PDF...", "working")
                before, after = self._compress_pdf(out_path, compress[0], compress[1])
                saved = max(0, before - after)
                pct = (saved / before * 100) if before else 0
                if saved > 0:
                    size_info = f"\n\nReducción de peso: {before/1024:.0f} KB → {after/1024:.0f} KB ({pct:.0f}% menos)."
                else:
                    size_info = ("\n\nNo se pudo reducir este PDF sin aumentar su tamaño; "
                                 "se conservó el archivo original.")
        except Exception as e:
            messagebox.showerror("Error al crear PDF", f"Ocurrió un error al generar el PDF:\n{e}")
            self.set_status("Error al generar el PDF.", "error")
        else:
            self.last_output_path = out_path
            self.open_folder_btn.config(state=tk.NORMAL)
            self.set_status(f"PDF creado correctamente: {out_path}", "info")
            if messagebox.askyesno("PDF creado", f"El PDF se guardó en:\n{out_path}{size_info}\n\n¿Quieres abrir la carpeta donde se guardó?"):
                self.open_last_output_folder()
        finally:
            self.create_btn.config(state=tk.NORMAL, bg=COLOR_PRIMARY, fg=COLOR_PRIMARY_TEXT, cursor="hand2")

    def open_last_output_folder(self):
        if not self.last_output_path:
            return
        folder = os.path.dirname(os.path.abspath(self.last_output_path))
        if not os.path.isdir(folder):
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            messagebox.showerror("No se pudo abrir la carpeta", str(e))

    def _get_pdf_page_count(self, path: str) -> Optional[int]:
        if PdfReader is None:
            return None
        try:
            reader = PdfReader(path)
            if getattr(reader, "is_encrypted", False):
                try:
                    reader.decrypt("")
                except Exception:
                    return None
            return len(reader.pages)
        except Exception:
            return None

    def _build_pdf(self, items: List[InputItem], out_path: str, settings: PageSettings):
        # If only images are present we can still use the same merge pipeline.
        # For PDFs we need pypdf.
        has_pdf = any(it.kind == "pdf" for it in items)
        if has_pdf and (PdfReader is None or PdfWriter is None):
            raise RuntimeError(
                "Para unir archivos PDF necesitas instalar la dependencia 'pypdf'.\n"
                "Ejecuta: pip install pypdf"
            )

        writer = PdfWriter() if PdfWriter is not None else None
        # Fallback: if no PDFs and pypdf missing (unlikely), use direct canvas output.
        direct_canvas = None
        if writer is None:
            direct_canvas = canvas.Canvas(out_path)

        margin = settings.margin_mm * mm
        page_size = get_page_size(settings.page_size_name)
        total = len(items)

        for idx, item in enumerate(items, start=1):
            path = item.path
            if not os.path.exists(path):
                raise FileNotFoundError(f"No se encontró el archivo: {path}")

            kind = item.kind
            if kind == "pdf":
                self.set_status(f"Procesando PDF {idx}/{total}: {os.path.basename(path)}...", "working")
                reader = PdfReader(path)
                if getattr(reader, "is_encrypted", False):
                    try:
                        reader.decrypt("")
                    except Exception:
                        raise RuntimeError(f"El PDF está protegido y no se pudo abrir: {os.path.basename(path)}")
                total_pages = len(reader.pages)
                if total_pages == 0:
                    # skip empty PDFs but warn via status
                    self.set_status(f"PDF vacío omitido: {os.path.basename(path)}", "working")
                    continue
                clean = self._normalize_pdf_pages(item.selected_pages, total_pages)
                if not clean:
                    self.set_status(f"PDF sin páginas seleccionadas, se omitió: {os.path.basename(path)}", "working")
                    continue
                for entry in clean:
                    page = reader.pages[entry["index"]]
                    rot = entry.get("rotation", 0)
                    if rot:
                        # pypdf page.rotate(degrees) adds clockwise rotation to the page
                        try:
                            page.rotate(rot)
                        except Exception:
                            pass
                    writer.add_page(page)
                continue

            if kind != "image":
                raise ValueError(f"Tipo de archivo no soportado: {path}")

            self.set_status(f"Procesando imagen {idx}/{total}: {os.path.basename(path)}...", "working")
            with Image.open(path) as img:
                img = img.copy()

            # Normalizar modo para reportlab
            if img.mode in ("P", "LA"):
                img = img.convert("RGBA")
            elif img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGB")

            img_w_px, img_h_px = img.size
            if img_w_px <= 0 or img_h_px <= 0:
                raise ValueError(f"La imagen tiene dimensiones inválidas: {path}")

            # Determinar tamaño de página
            if page_size is None:
                # Original: página del tamaño de la imagen en puntos (72 dpi como aproximación simple)
                # Usamos 1 px = 1 pt para mantener simplicidad; el usuario puede usar Ajuste/A4 para imprimir.
                page_w, page_h = float(img_w_px), float(img_h_px)
            else:
                page_w, page_h = page_size
                # Orientación
                if settings.orientation == "Vertical":
                    if page_w > page_h:
                        page_w, page_h = page_h, page_w
                elif settings.orientation == "Horizontal":
                    if page_h > page_w:
                        page_w, page_h = page_h, page_w
                elif settings.orientation == "Automática":
                    # Elegir orientación según imagen
                    img_landscape = img_w_px >= img_h_px
                    page_landscape = page_w >= page_h
                    if img_landscape != page_landscape:
                        page_w, page_h = page_h, page_w

            # Área disponible
            avail_w = max(1.0, page_w - 2 * margin)
            avail_h = max(1.0, page_h - 2 * margin)

            # Calcular tamaño de dibujo
            if settings.fit_mode == "Original" and page_size is not None:
                # Usar tamaño de imagen en puntos (1 px = 1 pt), limitado al área
                draw_w = float(img_w_px)
                draw_h = float(img_h_px)
                scale = min(avail_w / draw_w, avail_h / draw_h, 1.0)
                draw_w *= scale
                draw_h *= scale
            elif settings.fit_mode == "Rellenar" and page_size is not None:
                # Cubrir área (puede recortar)
                scale = max(avail_w / img_w_px, avail_h / img_h_px)
                draw_w = img_w_px * scale
                draw_h = img_h_px * scale
            else:
                # Ajustar (contain) o modo por defecto para página Original
                if page_size is None:
                    # Página original: la imagen ocupa toda la página
                    draw_w, draw_h = page_w, page_h
                else:
                    scale = min(avail_w / img_w_px, avail_h / img_h_px)
                    draw_w = img_w_px * scale
                    draw_h = img_h_px * scale

            # Posición centrada
            x = (page_w - draw_w) / 2.0
            y = (page_h - draw_h) / 2.0

            # Render image page to buffer/canvas
            if direct_canvas is not None:
                target_canvas = direct_canvas
                target_canvas.setPageSize((page_w, page_h))
            else:
                buf = BytesIO()
                target_canvas = canvas.Canvas(buf, pagesize=(page_w, page_h))

            # Si es "Rellenar", recortamos dibujando con recorte (clip)
            if settings.fit_mode == "Rellenar" and page_size is not None:
                target_canvas.saveState()
                path_clip = target_canvas.beginPath()
                path_clip.rect(margin, margin, avail_w, avail_h)
                target_canvas.clipPath(path_clip, stroke=0, fill=0)
                # Al rellenar, centramos la imagen escalada sobre el área disponible
                x = margin + (avail_w - draw_w) / 2.0
                y = margin + (avail_h - draw_h) / 2.0
                target_canvas.drawImage(ImageReader(img), x, y, width=draw_w, height=draw_h, preserveAspectRatio=False, anchor='c')
                target_canvas.restoreState()
            else:
                # Ajustar / Original
                target_canvas.drawImage(ImageReader(img), x, y, width=draw_w, height=draw_h, preserveAspectRatio=False, anchor='c')

            target_canvas.showPage()

            if direct_canvas is None:
                target_canvas.save()
                buf.seek(0)
                img_reader = PdfReader(buf)
                writer.add_page(img_reader.pages[0])

        if direct_canvas is not None:
            direct_canvas.save()
        else:
            if writer is None or len(writer.pages) == 0:
                raise ValueError("No se generó ninguna página. Verifica los archivos seleccionados.")
            with open(out_path, "wb") as f:
                writer.write(f)


class PdfPagesEditor:
    def __init__(self, parent: tk.Tk, app: "ImageToPDFApp", item: InputItem, item_index: int):
        self.app = app
        self.item = item
        self.item_index = item_index
        self.path = item.path
        self.total_pages = self._get_page_count()
        if self.total_pages is None or self.total_pages <= 0:
            messagebox.showerror("PDF no disponible", "No se pudo leer el PDF o no tiene páginas.")
            return

        # working copy [{'index': int, 'rotation': 0|90|180|270}, ...]
        if item.selected_pages is None:
            self.pages = [{"index": i, "rotation": 0} for i in range(self.total_pages)]
        else:
            self.pages = self.app._normalize_pdf_pages(item.selected_pages, self.total_pages)
            if not self.pages:
                self.pages = [{"index": i, "rotation": 0} for i in range(self.total_pages)]

        self.preview_photo = None
        self._doc = None
        if fitz is not None:
            try:
                self._doc = fitz.open(self.path)
            except Exception:
                self._doc = None

        self.win = tk.Toplevel(parent)
        self.win.title(f"Editar páginas PDF - {os.path.basename(self.path)}")
        self.win.geometry("980x680")
        self.win.minsize(860, 560)
        self.win.configure(bg=COLOR_BG)
        icon_path = get_icon_path()
        if icon_path:
            try:
                self.win.iconbitmap(icon_path)
            except Exception:
                pass
        self.win.transient(parent)
        self.win.grab_set()

        self._build_ui()
        self._refresh_list(select_index=0)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

    def _get_page_count(self) -> Optional[int]:
        # prefer fitz if openable, else pypdf
        if fitz is not None:
            try:
                doc = fitz.open(self.path)
                n = len(doc)
                doc.close()
                return n
            except Exception:
                pass
        if PdfReader is not None:
            try:
                reader = PdfReader(self.path)
                if getattr(reader, "is_encrypted", False):
                    try:
                        reader.decrypt("")
                    except Exception:
                        return None
                return len(reader.pages)
            except Exception:
                return None
        return None

    def _build_ui(self):
        header = tk.Frame(self.win, bg=COLOR_HEADER_BG, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(
            header,
            text="Editar páginas del PDF",
            bg=COLOR_HEADER_BG,
            fg=COLOR_HEADER_TEXT,
            font=("Segoe UI Semibold", 14),
        ).pack(side=tk.LEFT, padx=16, pady=12)
        tk.Label(
            header,
            text=f"{os.path.basename(self.path)}  ·  {self.total_pages} página(s) en el archivo",
            bg=COLOR_HEADER_BG,
            fg=COLOR_HEADER_SUBTEXT,
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, pady=(16, 10))

        body = tk.Frame(self.win, bg=COLOR_BG)
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        left = tk.Frame(body, bg=COLOR_BG)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        right = tk.Frame(body, bg=COLOR_BG, width=420)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False, padx=(12, 0))
        right.pack_propagate(False)

        # Left card: pages list
        left_card = self._card(left)
        left_card.pack(fill=tk.BOTH, expand=True)
        tk.Label(left_card, text="Páginas (orden final)", bg=COLOR_SURFACE, fg=COLOR_TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(left_card, text="Selecciona una página para verla. Puedes reordenar o quitar páginas en blanco.", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=(0, 8))

        toolbar = tk.Frame(left_card, bg=COLOR_SURFACE)
        toolbar.pack(fill=tk.X, padx=14, pady=(0, 8))
        self._btn(toolbar, "↑ Subir", self.move_up).pack(side=tk.LEFT)
        self._btn(toolbar, "↓ Bajar", self.move_down).pack(side=tk.LEFT, padx=6)
        self._btn(toolbar, "Quitar página", self.remove_selected).pack(side=tk.LEFT, padx=(6, 0))
        self._btn(toolbar, "↺ Girar 90°", self.rotate_left).pack(side=tk.LEFT, padx=6)
        self._btn(toolbar, "↻ Girar 90°", self.rotate_right).pack(side=tk.LEFT)
        self._btn(toolbar, "Restaurar todas", self.restore_all).pack(side=tk.LEFT, padx=6)
        self._btn(toolbar, "Detectar posibles en blanco", self.detect_blank_pages).pack(side=tk.LEFT)

        list_wrap = tk.Frame(left_card, bg=COLOR_SURFACE)
        list_wrap.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))
        border = tk.Frame(list_wrap, bg=COLOR_BORDER)
        border.pack(fill=tk.BOTH, expand=True)
        inner = tk.Frame(border, bg=COLOR_SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        self.pages_list = tk.Listbox(
            inner,
            selectmode=tk.EXTENDED,
            activestyle="none",
            borderwidth=0,
            highlightthickness=0,
            relief="flat",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT,
            selectbackground=COLOR_LISTBOX_SELECT,
            selectforeground=COLOR_LISTBOX_SELECT_TEXT,
            font=("Segoe UI", 10),
            exportselection=False,
        )
        self.pages_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.pages_list.bind("<<ListboxSelect>>", self.on_page_select)
        sb = ttk.Scrollbar(inner, orient=tk.VERTICAL, command=self.pages_list.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.pages_list.config(yscrollcommand=sb.set)

        # Right card: preview
        right_card = self._card(right)
        right_card.pack(fill=tk.BOTH, expand=True)
        tk.Label(right_card, text="Vista previa de página", bg=COLOR_SURFACE, fg=COLOR_TEXT, font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=14, pady=(12, 2))
        self.page_info_var = tk.StringVar(value="Selecciona una página")
        tk.Label(right_card, textvariable=self.page_info_var, bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=(0, 8))

        preview_border = tk.Frame(right_card, bg=COLOR_BORDER)
        preview_border.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))
        preview_inner = tk.Frame(preview_border, bg="#0d1117")
        preview_inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        self.preview_label = tk.Label(preview_inner, text="Sin vista previa", bg="#0d1117", fg=COLOR_TEXT_MUTED, font=("Segoe UI", 10), justify="center")
        self.preview_label.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.preview_note = tk.Label(
            right_card,
            text="Consejo: revisa las páginas marcadas como posibles en blanco antes de quitarlas.",
            bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED,
            font=("Segoe UI", 8),
            wraplength=360,
            justify="left",
        )
        self.preview_note.pack(anchor="w", padx=14, pady=(0, 12))

        # Footer actions
        footer = tk.Frame(self.win, bg=COLOR_BG)
        footer.pack(fill=tk.X, padx=14, pady=(0, 14))
        self.status_var = tk.StringVar(value=f"{len(self.pages)} página(s) seleccionadas para incluir.")
        tk.Label(footer, textvariable=self.status_var, bg=COLOR_BG, fg=COLOR_TEXT_MUTED, font=("Segoe UI", 9)).pack(side=tk.LEFT)

        actions = tk.Frame(footer, bg=COLOR_BG)
        actions.pack(side=tk.RIGHT)
        self._btn(actions, "Cancelar", self.close).pack(side=tk.LEFT)
        save_btn = tk.Button(
            actions,
            text="Guardar cambios",
            command=self.save,
            bg=COLOR_PRIMARY,
            fg=COLOR_PRIMARY_TEXT,
            activebackground=COLOR_PRIMARY_HOVER,
            activeforeground=COLOR_PRIMARY_TEXT,
            font=("Segoe UI Semibold", 9),
            relief="flat",
            bd=0,
            padx=12,
            pady=7,
            cursor="hand2",
        )
        save_btn.pack(side=tk.LEFT, padx=(8, 0))

    def _card(self, parent):
        wrapper = tk.Frame(parent, bg=COLOR_BORDER)
        card = tk.Frame(wrapper, bg=COLOR_SURFACE)
        card.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        def pack_proxy(**kwargs):
            wrapper.pack(**kwargs)
        def grid_proxy(**kwargs):
            wrapper.grid(**kwargs)
        card.pack = pack_proxy  # type: ignore[assignment]
        card.grid = grid_proxy  # type: ignore[assignment]
        return card

    def _btn(self, parent, text, cmd):
        b = tk.Button(
            parent, text=text, command=cmd,
            bg=COLOR_SURFACE, fg=COLOR_TEXT,
            activebackground="#30363d", activeforeground=COLOR_TEXT,
            font=("Segoe UI", 9), relief="solid", bd=1, padx=8, pady=4, cursor="hand2"
        )
        b.bind("<Enter>", lambda _e: b.config(bg="#30363d"))
        b.bind("<Leave>", lambda _e: b.config(bg=COLOR_SURFACE))
        return b

    def _refresh_list(self, select_index: Optional[int] = None):
        self.pages_list.delete(0, tk.END)
        for pos, entry in enumerate(self.pages, start=1):
            rot = entry.get("rotation", 0)
            rot_txt = "" if rot == 0 else f"  [↻ {rot}°]"
            self.pages_list.insert(tk.END, f"  {pos}. Página {entry['index'] + 1}{rot_txt}")
        self.status_var.set(f"{len(self.pages)} de {self.total_pages} página(s) se incluirán en el PDF final.")
        if self.pages:
            if select_index is None:
                select_index = 0
            select_index = max(0, min(select_index, len(self.pages) - 1))
            self.pages_list.selection_clear(0, tk.END)
            self.pages_list.selection_set(select_index)
            self.pages_list.see(select_index)
            self.show_preview_for_index(select_index)
        else:
            self.preview_photo = None
            self.preview_label.config(image="", text="No hay páginas seleccionadas")
            self.page_info_var.set("Sin páginas")

    def on_page_select(self, _event=None):
        sel = self.pages_list.curselection()
        if not sel:
            return
        self.show_preview_for_index(sel[0])

    def show_preview_for_index(self, list_index: int):
        if list_index < 0 or list_index >= len(self.pages):
            return
        entry = self.pages[list_index]
        page_idx = entry["index"]
        rotation = entry.get("rotation", 0)
        rot_txt = f" · girada {rotation}°" if rotation else ""
        self.page_info_var.set(f"Página {page_idx + 1} del original · Posición {list_index + 1}{rot_txt}")
        if self._doc is None:
            # Fallback: no preview rendering available
            self.preview_photo = None
            self.preview_label.config(
                image="",
                text=f"Vista previa no disponible\n\nPágina {page_idx + 1}\n\n(Instala PyMuPDF para ver miniaturas)",
            )
            return
        try:
            page = self._doc.load_page(page_idx)
            # render scaled, applying the page rotation chosen in the editor
            mat = fitz.Matrix(1.2, 1.2)
            if rotation:
                mat = fitz.Matrix(rotation) * mat
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            # fit to preview area
            max_w, max_h = 380, 500
            # use actual label size if available
            try:
                lw = max(200, self.preview_label.winfo_width() - 20)
                lh = max(200, self.preview_label.winfo_height() - 20)
                max_w, max_h = lw, lh
            except Exception:
                pass
            img.thumbnail((max_w, max_h), Image.LANCZOS)
            self.preview_photo = ImageTk.PhotoImage(img)
            self.preview_label.config(image=self.preview_photo, text="")
        except Exception as e:
            self.preview_photo = None
            self.preview_label.config(image="", text=f"No se pudo mostrar la vista previa\n\n{e}")

    def move_up(self):
        sel = list(self.pages_list.curselection())
        if not sel or sel[0] == 0:
            return
        for i in sel:
            if i == 0:
                continue
            self.pages[i - 1], self.pages[i] = self.pages[i], self.pages[i - 1]
        new_sel = [max(0, i - 1) for i in sel]
        self._refresh_list(select_index=new_sel[0])

    def move_down(self):
        sel = list(self.pages_list.curselection())
        if not sel or sel[-1] >= len(self.pages) - 1:
            return
        for i in reversed(sel):
            if i >= len(self.pages) - 1:
                continue
            self.pages[i + 1], self.pages[i] = self.pages[i], self.pages[i + 1]
        new_sel = [min(len(self.pages) - 1, i + 1) for i in sel]
        self._refresh_list(select_index=new_sel[0])

    def remove_selected(self):
        sel = list(self.pages_list.curselection())
        if not sel:
            return
        for i in reversed(sel):
            if 0 <= i < len(self.pages):
                del self.pages[i]
        next_index = min(sel[0], len(self.pages) - 1) if self.pages else None
        self._refresh_list(select_index=next_index)

    def rotate_left(self):
        self._rotate_selected(-90)

    def rotate_right(self):
        self._rotate_selected(90)

    def _rotate_selected(self, delta: int):
        sel = list(self.pages_list.curselection())
        if not sel:
            messagebox.showinfo("Selecciona páginas", "Selecciona una o más páginas para girar.")
            return
        for i in sel:
            if 0 <= i < len(self.pages):
                rot = int(self.pages[i].get("rotation", 0))
                self.pages[i]["rotation"] = (rot + delta) % 360
        self._refresh_list(select_index=sel[0])

    def restore_all(self):
        self.pages = [{"index": i, "rotation": 0} for i in range(self.total_pages)]
        self._refresh_list(select_index=0)

    def detect_blank_pages(self):
        if self._doc is None:
            messagebox.showinfo("No disponible", "La detección automática requiere PyMuPDF (pymupdf).")
            return
        blanks = []
        # Heuristic: render small and check if almost all pixels are very light
        for pos, entry in enumerate(self.pages):
            try:
                page = self._doc.load_page(entry["index"])
                pix = page.get_pixmap(matrix=fitz.Matrix(0.2, 0.2), alpha=False)
                samples = pix.samples  # bytes RGB
                if not samples:
                    blanks.append(pos)
                    continue
                # sample every 30th byte triplet to keep fast
                total = 0
                light = 0
                step = 3 * 30
                for i in range(0, len(samples) - 2, step):
                    r = samples[i]
                    g = samples[i + 1]
                    b = samples[i + 2]
                    total += 1
                    # very light pixel
                    if r > 245 and g > 245 and b > 245:
                        light += 1
                if total > 0 and (light / total) >= 0.995:
                    blanks.append(pos)
            except Exception:
                continue

        if not blanks:
            messagebox.showinfo("Detección de páginas en blanco", "No se detectaron páginas en blanco (según una revisión rápida).")
            return

        # Select them for the user to review/remove
        self.pages_list.selection_clear(0, tk.END)
        for pos in blanks:
            if 0 <= pos < self.pages_list.size():
                self.pages_list.selection_set(pos)
        if blanks:
            self.pages_list.see(blanks[0])
            self.show_preview_for_index(blanks[0])
        messagebox.showinfo(
            "Posibles páginas en blanco",
            f"Se detectaron {len(blanks)} posible(s) página(s) en blanco.\n\nSe seleccionaron en la lista para que las revises. Si confirmas que están en blanco, pulsa 'Quitar página'."
        )

    def save(self):
        if not self.pages:
            if not messagebox.askyesno("Sin páginas", "No quedó ninguna página seleccionada. Esto omitirá este PDF al crear el archivo final. ¿Quieres guardar así?"):
                return
        self.item.selected_pages = [
            {"index": int(e["index"]), "rotation": int(e.get("rotation", 0)) % 360}
            for e in self.pages
        ]
        # refresh main list label
        try:
            self.app.refresh_listbox(select_indices=[self.item_index])
            self.app._update_size_estimate()
            self.app.set_status(f"Páginas del PDF actualizadas: {os.path.basename(self.path)} ({len(self.pages)} pág. seleccionadas).")
        except Exception:
            pass
        self.close()

    def close(self):
        try:
            if self._doc is not None:
                self._doc.close()
        except Exception:
            pass
        try:
            self.win.grab_release()
        except Exception:
            pass
        self.win.destroy()


def create_root():
    # Usar TkinterDnD si está disponible para soportar drag & drop
    if DND_AVAILABLE:
        try:
            return TkinterDnD.Tk()
        except Exception:
            pass
    return tk.Tk()


def main():
    ensure_desktop_shortcut()
    root = create_root()
    # Estilo básico se configura dentro de la app
    app = ImageToPDFApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
