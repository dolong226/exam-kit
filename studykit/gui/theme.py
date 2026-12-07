"""
Hệ thống Theme, Design Tokens (LIGHT / DARK), QSS stylesheet, SVG icon vector & Font loader.
Tất cả màu sắc được tập trung tại LIGHT và DARK; không hard-code màu rải rác trong widget.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

from PySide6.QtCore import QByteArray, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QIconEngine,
    QPainter,
    QPalette,
    QPixmap,
    QStyleHints,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

THEME_SETTINGS_PATH = Path.home() / ".exam-kit" / "settings.json"
VALID_THEMES = ("dark", "light")
VALID_SORT_MODES = (
    "name_asc",
    "name_desc",
    "mtime_desc",
    "mtime_asc",
    "count_desc",
    "count_asc",
)
DEFAULT_SORT_MODE = "mtime_asc"

ZOOM_MIN = 0.7
ZOOM_MAX = 1.6
ZOOM_STEP = 0.1

WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 720
WINDOW_MIN_WIDTH = 900
WINDOW_MIN_HEIGHT = 600

# ── Design Tokens (WCAG AA compliant) ─────────────────────────────────────────

LIGHT: Dict[str, object] = {
    "name": "light",
    "bg": "#F3F4F8",
    "surface": "#FFFFFF",
    "header": "#FFFFFF",
    "line": "#E4E7F0",
    "ink": "#1E2235",
    "muted": "#636B84",
    "primary": "#4F46E5",
    "primary_hover": "#4338CA",
    "primary_pressed": "#3730A3",
    "primary_ink": "#FFFFFF",
    "soft": "#EEF0FF",
    "soft_ink": "#3730A3",
    "chip": "#F3F4F8",
    "ok": "#0F766E",
    "ok_bg": "#E6F7F1",
    "bad": "#E11D48",
    "bad_bg": "#FFF0F3",
    "submit": "#E11D48",
    "submit_hover": "#BE123C",
    "submit_pressed": "#9F1239",
    "warn": "#B45309",
    "warn_bg": "#FEF3C7",
    "folder": "#D97706",
    "folder_bg": "#FEF3C7",
    "hover": "#ECEEF5",
    "row_hover": "#F8F9FC",
    "row_selected": "#EEF0FF",
    "switch_track": "#CBD2E1",
    "scrollbar": "#CBD2E1",
    "scrollbar_hover": "#9AA3B8",
    "shadow": (15, 23, 42, 18),
    "focus_ring": "#4F46E5",
}

DARK: Dict[str, object] = {
    "name": "dark",
    "bg": "#0E1020",
    "surface": "#1A1D33",
    "header": "#151830",
    "line": "#2B2F4D",
    "ink": "#ECEEFB",
    "muted": "#9AA1C3",
    "primary": "#6C63F5",
    "primary_hover": "#5B52E5",
    "primary_pressed": "#4C44D4",
    "primary_ink": "#FFFFFF",
    "soft": "#2A2F5C",
    "soft_ink": "#CFD0FF",
    "chip": "#23274A",
    "ok": "#34D399",
    "ok_bg": "#12342C",
    "bad": "#FB7185",
    "bad_bg": "#3B1A26",
    "submit": "#E11D48",
    "submit_hover": "#BE123C",
    "submit_pressed": "#9F1239",
    "warn": "#FBBF24",
    "warn_bg": "#3B2E12",
    "folder": "#FBBF24",
    "folder_bg": "#3B2E12",
    "hover": "#25294C",
    "row_hover": "#202440",
    "row_selected": "#252950",
    "switch_track": "#373D66",
    "scrollbar": "#34395C",
    "scrollbar_hover": "#4B5282",
    "shadow": (0, 0, 0, 75),
    "focus_ring": "#818CF8",
}

THEMES: Dict[str, Dict[str, object]] = {
    "light": LIGHT,
    "dark": DARK,
}

_CURRENT_THEME_NAME: str = "light"
_CURRENT_UI_FONT: str = "Inter"
_CURRENT_MONO_FONT: str = "JetBrains Mono"
_CURRENT_ZOOM: float = 1.0
_LOADED_FONT_FAMILIES: Optional[Tuple[str, str]] = None
_SVG_TEMPLATE_CACHE: Dict[str, str] = {}


# ── Resource Path Helper (Source & PyInstaller) ───────────────────────────────

def resource_path(rel_path: str) -> Path:
    """Trả về đường dẫn tuyệt đối tới tài nguyên trong `assets/`, tương thích PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent.parent
    return base / rel_path


# ── Settings Persistence & OS Theme Detection ─────────────────────────────────

def _read_settings(settings_path: Optional[Path] = None) -> dict:
    path = settings_path or THEME_SETTINGS_PATH
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_settings(updates: dict, settings_path: Optional[Path] = None) -> None:
    path = settings_path or THEME_SETTINGS_PATH
    try:
        existing = _read_settings(path)
        existing.update(updates)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def detect_system_theme() -> str:
    """Phát hiện chế độ sáng/tối hiện tại của hệ điều hành."""
    app = QApplication.instance()
    if app is not None:
        try:
            hints: QStyleHints = app.styleHints()
            scheme = hints.colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
        except Exception:
            pass
    try:
        import darkdetect
        detected = darkdetect.theme()
        if isinstance(detected, str) and detected.lower() in VALID_THEMES:
            return detected.lower()
    except Exception:
        pass
    return "light"


def load_theme_mode(settings_path: Optional[Path] = None) -> str:
    """Đọc chế độ giao diện đã lưu; nếu chưa có thì lấy theo theme hệ điều hành."""
    data = _read_settings(settings_path)
    raw = data.get("theme")
    if isinstance(raw, str) and raw.strip().lower() in VALID_THEMES:
        return raw.strip().lower()
    return detect_system_theme()


def save_theme_mode(mode: str, settings_path: Optional[Path] = None) -> str:
    """Lưu chế độ giao diện ('dark' hoặc 'light') ra file cấu hình."""
    normalized = str(mode).strip().lower()
    if normalized not in VALID_THEMES:
        normalized = detect_system_theme()
    _write_settings({"theme": normalized}, settings_path)
    return normalized


def load_sort_mode(settings_path: Optional[Path] = None) -> str:
    """Đọc kiểu sắp xếp thư mục/file đã lưu (mặc định 'mtime_asc' — Cũ nhất)."""
    data = _read_settings(settings_path)
    mode = str(data.get("sort_by", DEFAULT_SORT_MODE)).strip().lower()
    return mode if mode in VALID_SORT_MODES else DEFAULT_SORT_MODE


def save_sort_mode(mode: str, settings_path: Optional[Path] = None) -> str:
    """Lưu kiểu sắp xếp thư mục/file ra file cấu hình."""
    normalized = str(mode).strip().lower()
    if normalized not in VALID_SORT_MODES:
        normalized = DEFAULT_SORT_MODE
    _write_settings({"sort_by": normalized}, settings_path)
    return normalized


def clamp_zoom_scale(scale: float) -> float:
    """Giới hạn mức zoom trong [ZOOM_MIN, ZOOM_MAX] và làm tròn 2 chữ số."""
    try:
        val = float(scale)
    except (TypeError, ValueError):
        return 1.0
    return round(max(ZOOM_MIN, min(ZOOM_MAX, val)), 2)


def load_zoom_scale(settings_path: Optional[Path] = None) -> float:
    """Đọc mức zoom đã lưu (mặc định 1.0)."""
    data = _read_settings(settings_path)
    return clamp_zoom_scale(data.get("zoom", 1.0))


def save_zoom_scale(scale: float, settings_path: Optional[Path] = None) -> float:
    """Lưu mức zoom vào file cấu hình."""
    normalized = clamp_zoom_scale(scale)
    _write_settings({"zoom": normalized}, settings_path)
    return normalized


# ── Bundled Fonts ─────────────────────────────────────────────────────────────

def load_bundled_fonts() -> Tuple[str, str]:
    """
    Nạp font Inter và JetBrains Mono từ `assets/fonts/` lúc khởi động.
    Trả về (ui_font_family, mono_font_family) kèm font dự phòng hệ thống.
    """
    global _LOADED_FONT_FAMILIES, _CURRENT_UI_FONT, _CURRENT_MONO_FONT
    if _LOADED_FONT_FAMILIES is not None:
        return _LOADED_FONT_FAMILIES

    fonts_dir = resource_path("assets/fonts")
    loaded_families: set[str] = set()
    if fonts_dir.is_dir():
        for ttf in sorted(fonts_dir.glob("*.ttf")):
            try:
                fid = QFontDatabase.addApplicationFont(str(ttf))
                if fid >= 0:
                    loaded_families.update(QFontDatabase.applicationFontFamilies(fid))
            except Exception:
                pass

    ui_font = "Inter" if "Inter" in loaded_families else "Segoe UI"
    mono_font = "JetBrains Mono" if "JetBrains Mono" in loaded_families else "Consolas"
    _CURRENT_UI_FONT = ui_font
    _CURRENT_MONO_FONT = mono_font
    _LOADED_FONT_FAMILIES = (ui_font, mono_font)
    return _LOADED_FONT_FAMILIES


def get_ui_font_family() -> str:
    return _CURRENT_UI_FONT


def get_mono_font_family() -> str:
    return _CURRENT_MONO_FONT


def get_tokens(name: Optional[str] = None) -> Dict[str, object]:
    key = (name or _CURRENT_THEME_NAME).strip().lower()
    return DARK if key == "dark" else LIGHT


def get_current_theme_name() -> str:
    return _CURRENT_THEME_NAME


def get_current_zoom() -> float:
    return _CURRENT_ZOOM


# ── SVG Vector Icons (2px Lucide, Dynamic Theme Coloring) ──────────────────────

def _load_svg_template(name: str) -> str:
    if name in _SVG_TEMPLATE_CACHE:
        return _SVG_TEMPLATE_CACHE[name]
    svg_path = resource_path(f"assets/icons/{name}.svg")
    if svg_path.is_file():
        content = svg_path.read_text(encoding="utf-8")
    else:
        content = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
            'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">'
            '<circle cx="12" cy="12" r="9"/></svg>'
        )
    _SVG_TEMPLATE_CACHE[name] = content
    return content


class _SvgIconEngine(QIconEngine):
    """QIconEngine vẽ SVG vector trực tiếp tại thời điểm paint để sắc nét mọi DPI."""

    def __init__(self, svg_bytes: bytes):
        super().__init__()
        self._svg_bytes = QByteArray(svg_bytes)

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        if rect.isEmpty():
            return
        renderer = QSvgRenderer(self._svg_bytes)
        if not renderer.isValid():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if mode == QIcon.Mode.Disabled:
            painter.setOpacity(0.42)
        renderer.render(painter, QRectF(rect))
        painter.restore()

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pm = QPixmap(size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm

    def clone(self) -> QIconEngine:
        return _SvgIconEngine(bytes(self._svg_bytes))


def svg_icon(name: str, color: str) -> QIcon:
    """Tạo QIcon vector từ file `assets/icons/<name>.svg` tô màu `color`."""
    raw = _load_svg_template(name).replace("currentColor", color)
    return QIcon(_SvgIconEngine(raw.encode("utf-8")))


def svg_pixmap(name: str, color: str, size: int = 20, dpr: float = 2.0) -> QPixmap:
    """Render SVG thành QPixmap chuẩn HiDPI cho QLabel icon."""
    raw = _load_svg_template(name).replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(raw.encode("utf-8")))
    px = max(1, round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


# ── QSS Builder & Theme Application ───────────────────────────────────────────

def _px(base_px: int, zoom: float) -> int:
    return max(8, round(base_px * zoom))


def build_stylesheet(
    tokens: Dict[str, object],
    zoom_scale: float = 1.0,
    ui_font: str = "Inter",
    mono_font: str = "JetBrains Mono",
) -> str:
    """Sinh QSS stylesheet đầy đủ từ dict token LIGHT hoặc DARK."""
    t = tokens
    z = clamp_zoom_scale(zoom_scale)
    font_css = f'"{ui_font}", "Segoe UI", system-ui, sans-serif'
    mono_css = f'"{mono_font}", "Consolas", monospace'

    fs_xs = _px(11, z)
    fs_sm = _px(12, z)
    fs_md = _px(13, z)
    fs_base = _px(14, z)
    fs_lg = _px(16, z)
    fs_xl = _px(19, z)
    fs_q = _px(21, z)
    fs_score = _px(34, z)
    check_white_uri = str(resource_path("assets/icons/check-white.svg")).replace("\\", "/")

    return f"""
/* ── Global ──────────────────────────────────────────────────────────────── */
* {{
    font-family: {font_css};
    outline: none;
}}

QMainWindow, QWidget#RootWindow, QWidget#MainPage {{
    background-color: {t['bg']};
    color: {t['ink']};
    font-size: {fs_base}px;
}}

QDialog {{
    background-color: {t['surface']};
    color: {t['ink']};
    font-size: {fs_base}px;
}}

QToolTip {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 8px;
    padding: 6px 10px;
    font-size: {fs_sm}px;
}}

/* ── Header & Footer ─────────────────────────────────────────────────────── */
QFrame#HeaderBar {{
    background-color: {t['header']};
    border-bottom: 1px solid {t['line']};
}}

QFrame#FooterBar {{
    background-color: {t['header']};
    border-top: 1px solid {t['line']};
}}

QLabel#BrandTitle {{
    color: {t['ink']};
    font-size: {fs_xl}px;
    font-weight: 700;
}}

QFrame#LogoTile {{
    background-color: {t['primary']};
    border-radius: 10px;
}}

QLabel#HeaderModeTag {{
    color: {t['muted']};
    font-size: {fs_xs}px;
    font-weight: 700;
    letter-spacing: 0.8px;
}}

QLabel#HeaderProgress {{
    color: {t['ink']};
    font-size: {fs_lg}px;
    font-weight: 700;
}}

QLabel#FooterText {{
    color: {t['muted']};
    font-size: {fs_sm}px;
}}

/* ── Progress Bar (4px thin under header) ────────────────────────────────── */
QProgressBar#QuizTopProgress {{
    background-color: {t['line']};
    border: none;
    border-radius: 0px;
    max-height: 4px;
    min-height: 4px;
}}
QProgressBar#QuizTopProgress::chunk {{
    background-color: {t['primary']};
    border-radius: 0px;
}}

/* ── Cards ───────────────────────────────────────────────────────────────── */
QFrame#Card {{
    background-color: {t['surface']};
    border: 1px solid {t['line']};
    border-radius: 18px;
}}

QFrame#Card[variant="soft"] {{
    background-color: {t['soft']};
    border: 1px solid transparent;
    border-radius: 16px;
}}

QFrame#Card[variant="chip"] {{
    background-color: {t['chip']};
    border: 1px solid {t['line']};
    border-radius: 14px;
}}

QFrame#Card[variant="banner"] {{
    background-color: {t['soft']};
    border: 1px solid {t['primary']};
    border-radius: 14px;
}}

QFrame#Card[variant="mono"] {{
    background-color: {t['surface']};
    border: 1px solid {t['line']};
    border-radius: 14px;
}}

/* ── Typography ──────────────────────────────────────────────────────────── */
QLabel#SectionHeading {{
    color: {t['ink']};
    font-size: {fs_xl}px;
    font-weight: 700;
}}

QLabel#MicroLabel {{
    color: {t['muted']};
    font-size: {fs_xs}px;
    font-weight: 700;
    letter-spacing: 0.6px;
}}

QLabel#MutedLabel {{
    color: {t['muted']};
    font-size: {fs_sm}px;
}}

QLabel#BodyLabel {{
    color: {t['ink']};
    font-size: {fs_base}px;
}}

QLabel#SelectedTitle {{
    color: {t['ink']};
    font-size: {fs_lg}px;
    font-weight: 700;
    padding: 2px 0;
}}

QLabel#QuestionText {{
    color: {t['ink']};
    font-size: {fs_q}px;
    font-weight: 600;
}}

QLabel#FeedbackCorrect {{
    color: {t['ok']};
    font-size: {fs_lg}px;
    font-weight: 700;
}}

QLabel#FeedbackWrong {{
    color: {t['bad']};
    font-size: {fs_lg}px;
    font-weight: 700;
}}

QLabel#ErrorLabel {{
    color: {t['bad']};
    font-size: {fs_sm}px;
    font-weight: 500;
}}

QLabel#ScoreBig {{
    font-size: {fs_score}px;
    font-weight: 700;
}}

QLabel#ExplanationText, QPlainTextEdit#MonoBox, QTextEdit#MonoBox {{
    font-family: {mono_css};
    font-size: {fs_md}px;
    color: {t['ink']};
    background-color: transparent;
    border: none;
}}

/* ── Buttons ─────────────────────────────────────────────────────────────── */
QPushButton#PrimaryButton {{
    background-color: {t['primary']};
    color: {t['primary_ink']};
    border: 2px solid transparent;
    border-radius: 12px;
    padding: 0 18px;
    min-height: 44px;
    font-size: {fs_base}px;
    font-weight: 600;
}}
QPushButton#PrimaryButton:hover {{
    background-color: {t['primary_hover']};
}}
QPushButton#PrimaryButton:pressed {{
    background-color: {t['primary_pressed']};
}}
QPushButton#PrimaryButton:focus {{
    border: 2px solid {t['focus_ring']};
}}
QPushButton#PrimaryButton:disabled {{
    background-color: {t['chip']};
    color: {t['muted']};
    border: 1px solid {t['line']};
}}
QPushButton#PrimaryButton[danger="true"] {{
    background-color: {t['submit']};
    color: #FFFFFF;
}}
QPushButton#PrimaryButton[danger="true"]:hover {{
    background-color: {t['submit_hover']};
}}
QPushButton#PrimaryButton[danger="true"]:pressed {{
    background-color: {t['submit_pressed']};
}}

QPushButton#SecondaryButton {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 12px;
    padding: 0 16px;
    min-height: 44px;
    font-size: {fs_base}px;
    font-weight: 600;
}}
QPushButton#SecondaryButton[compact="true"] {{
    min-height: 36px;
    padding: 0 12px;
    font-size: {fs_md}px;
}}
QPushButton#SecondaryButton[iconOnly="true"] {{
    min-height: 40px;
    max-height: 40px;
    min-width: 40px;
    max-width: 40px;
    padding: 0px;
}}
QPushButton#SecondaryButton:hover {{
    background-color: {t['hover']};
    border-color: {t['muted']};
}}
QPushButton#SecondaryButton:pressed {{
    background-color: {t['chip']};
}}
QPushButton#SecondaryButton:focus {{
    border: 2px solid {t['focus_ring']};
}}
QPushButton#SecondaryButton:disabled {{
    color: {t['muted']};
    background-color: {t['chip']};
    border-color: {t['line']};
}}

QPushButton#LinkButton {{
    background-color: transparent;
    color: {t['bad']};
    border: none;
    border-radius: 8px;
    padding: 4px 8px;
    font-size: {fs_sm}px;
    font-weight: 600;
}}
QPushButton#LinkButton:hover {{
    background-color: {t['bad_bg']};
}}

QPushButton#BreadcrumbBtn {{
    background-color: transparent;
    color: {t['muted']};
    border: none;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: {fs_md}px;
    font-weight: 500;
}}
QPushButton#BreadcrumbBtn:hover {{
    background-color: {t['hover']};
    color: {t['ink']};
}}
QPushButton#BreadcrumbBtn[active="true"] {{
    background-color: {t['surface']};
    color: {t['ink']};
    font-weight: 700;
    border: 1px solid {t['line']};
}}

QPushButton#IconMiniBtn {{
    background-color: {t['chip']};
    color: {t['muted']};
    border: 1px solid transparent;
    border-radius: 8px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}}
QPushButton#IconMiniBtn:hover {{
    background-color: {t['hover']};
    color: {t['ink']};
}}
QPushButton#IconMiniBtn:focus {{
    border: 2px solid {t['focus_ring']};
}}

/* ── Badges & Pills ──────────────────────────────────────────────────────── */
QLabel#Badge {{
    border-radius: 8px;
    padding: 3px 9px;
    font-size: {fs_xs}px;
    font-weight: 700;
}}
QLabel#Badge[variant="primary"], QLabel#Badge[variant="soft"] {{
    background-color: {t['soft']};
    color: {t['soft_ink']};
}}
QLabel#Badge[variant="ok"] {{
    background-color: {t['ok_bg']};
    color: {t['ok']};
}}
QLabel#Badge[variant="bad"] {{
    background-color: {t['bad_bg']};
    color: {t['bad']};
}}
QLabel#Badge[variant="warn"] {{
    background-color: {t['warn_bg']};
    color: {t['warn']};
}}
QLabel#Badge[variant="neutral"] {{
    background-color: {t['chip']};
    color: {t['muted']};
}}

QFrame#HeaderPill {{
    background-color: {t['chip']};
    border: 1px solid {t['line']};
    border-radius: 18px;
}}
QFrame#HeaderPill[variant="ok"] {{
    background-color: {t['ok_bg']};
    border: 1px solid {t['ok']};
}}
QFrame#HeaderPill[variant="warn"] {{
    background-color: {t['warn_bg']};
    border: 1px solid {t['warn']};
}}
QFrame#HeaderPill[variant="bad"] {{
    background-color: {t['bad_bg']};
    border: 1px solid {t['bad']};
}}

/* ── Inputs & Search ─────────────────────────────────────────────────────── */
QFrame#SearchBox {{
    background-color: {t['chip']};
    border: 1px solid {t['line']};
    border-radius: 12px;
}}
QFrame#SearchBox[focused="true"] {{
    border: 2px solid {t['primary']};
    background-color: {t['surface']};
}}
QLineEdit#SearchInput {{
    background-color: transparent;
    border: none;
    color: {t['ink']};
    font-size: {fs_base}px;
    selection-background-color: {t['primary']};
    selection-color: #FFFFFF;
}}

QLineEdit#TextInput {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 9px;
    padding: 2px 8px;
    min-height: 20px;
    font-size: {fs_md}px;
}}
QLineEdit#TextInput:focus {{
    border: 2px solid {t['primary']};
}}

QPlainTextEdit#CodeEditor, QTextEdit#CodeEditor {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 12px;
    padding: 10px;
    font-family: {mono_css};
    font-size: {fs_md}px;
}}
QPlainTextEdit#CodeEditor:focus, QTextEdit#CodeEditor:focus {{
    border: 2px solid {t['primary']};
}}

/* ── ComboBox ────────────────────────────────────────────────────────────── */
QComboBox {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 9px;
    padding: 3px 26px 3px 10px;
    min-height: 20px;
    font-size: {fs_md}px;
    font-weight: 500;
}}
QComboBox:hover {{
    border-color: {t['muted']};
}}
QComboBox:focus {{
    border: 2px solid {t['primary']};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 10px;
    padding: 4px;
    selection-background-color: {t['soft']};
    selection-color: {t['soft_ink']};
    outline: none;
}}

/* ── Segmented Control ───────────────────────────────────────────────────── */
QFrame#SegmentedContainer {{
    background-color: {t['chip']};
    border: 1px solid {t['line']};
    border-radius: 10px;
    padding: 3px;
}}
QPushButton#SegmentBtn {{
    background-color: transparent;
    color: {t['muted']};
    border: none;
    border-radius: 7px;
    min-height: 22px;
    padding: 2px 8px;
    font-size: {fs_md}px;
    font-weight: 600;
}}
QPushButton#SegmentBtn:hover {{
    color: {t['ink']};
}}
QPushButton#SegmentBtn[active="true"] {{
    background-color: {t['surface']};
    color: {t['ink']};
    font-weight: 700;
    border: 1px solid {t['line']};
}}
QPushButton#SegmentBtn:focus {{
    border: 2px solid {t['focus_ring']};
}}

/* ── Explorer Rows ───────────────────────────────────────────────────────── */
QFrame#ExplorerRow {{
    background-color: transparent;
    border: none;
    border-bottom: 1px solid {t['line']};
}}
QFrame#ExplorerRow[last="true"] {{
    border-bottom: none;
}}
QFrame#ExplorerRow:hover {{
    background-color: {t['row_hover']};
}}
QFrame#ExplorerRow[selected="true"] {{
    background-color: {t['row_selected']};
}}
QFrame#FolderIconBox {{
    background-color: {t['folder_bg']};
    border-radius: 8px;
}}
QFrame#FileIconBox {{
    background-color: {t['soft']};
    border-radius: 8px;
}}
QFrame#ExplorerRow[selected="true"] QFrame#FileIconBox {{
    background-color: {t['surface']};
}}

/* ── CheckBox ────────────────────────────────────────────────────────────── */
QCheckBox {{
    color: {t['ink']};
    spacing: 8px;
    font-size: {fs_md}px;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1.5px solid {t['muted']};
    background-color: {t['surface']};
}}
QCheckBox::indicator:hover {{
    border-color: {t['primary']};
}}
QCheckBox::indicator:checked {{
    background-color: {t['primary']};
    border-color: {t['primary']};
    image: url("{check_white_uri}");
}}
QCheckBox::indicator:disabled {{
    background-color: {t['chip']};
    border-color: {t['line']};
}}

/* ── OptionCard (4 choices A-D) ──────────────────────────────────────────── */
QFrame#OptionCard {{
    background-color: {t['surface']};
    border: 1px solid {t['line']};
    border-radius: 16px;
}}
QFrame#OptionCard[hovered="true"][state="default"] {{
    background-color: {t['row_hover']};
    border-color: {t['muted']};
}}
QFrame#OptionCard[state="selected"] {{
    background-color: {t['soft']};
    border: 2px solid {t['primary']};
}}
QFrame#OptionCard[state="correct"] {{
    background-color: {t['ok_bg']};
    border: 2px solid {t['ok']};
}}
QFrame#OptionCard[state="wrong"] {{
    background-color: {t['bad_bg']};
    border: 2px solid {t['bad']};
}}
QFrame#OptionCard[focused="true"][state="default"] {{
    border: 2px solid {t['focus_ring']};
}}

QLabel#OptionLetter {{
    background-color: {t['soft']};
    color: {t['soft_ink']};
    border-radius: 10px;
    font-size: {fs_base}px;
    font-weight: 700;
}}
QLabel#OptionLetter[state="selected"] {{
    background-color: {t['primary']};
    color: #FFFFFF;
}}
QLabel#OptionLetter[state="correct"] {{
    background-color: {t['ok']};
    color: #FFFFFF;
}}
QLabel#OptionLetter[state="wrong"] {{
    background-color: {t['bad']};
    color: #FFFFFF;
}}

QLabel#OptionText {{
    color: {t['ink']};
    font-size: {fs_base}px;
    font-weight: 400;
}}
QLabel#OptionText[state="selected"] {{
    color: {t['ink']};
    font-weight: 600;
}}
QLabel#OptionText[state="correct"] {{
    color: {t['ok']};
    font-weight: 600;
}}
QLabel#OptionText[state="wrong"] {{
    color: {t['bad']};
    font-weight: 600;
}}

/* ── QuestionButton (5-col grid 44x44, radius 12px, zoom-invariant) ───────── */
QFrame#QuestionMiniMap {{
    background-color: {t['surface']};
    border: 1px solid {t['line']};
    border-radius: 18px;
}}
QFrame#QuestionMiniMap QLabel#MiniMapTitle {{
    color: {t['ink']};
    font-size: 14px;
    font-weight: 700;
}}
QFrame#QuestionMiniMap QLabel#MiniMapMeta {{
    color: {t['muted']};
    font-size: 12px;
    font-weight: 500;
}}
QScrollArea#MiniMapScroll,
QScrollArea#MiniMapScroll > QWidget#qt_scrollarea_viewport {{
    background-color: transparent;
    border: none;
}}

QPushButton#QuestionButton {{
    background-color: {t['chip']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 12px;
    min-width: 44px;
    max-width: 44px;
    min-height: 44px;
    max-height: 44px;
    font-size: 13px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#QuestionButton:hover {{
    background-color: {t['hover']};
}}
QPushButton#QuestionButton[state="answered"] {{
    background-color: {t['ok_bg']};
    color: {t['ok']};
    border: 1px solid {t['ok']};
}}
QPushButton#QuestionButton[state="correct"] {{
    background-color: {t['ok_bg']};
    color: {t['ok']};
}}
QPushButton#QuestionButton[state="wrong"] {{
    background-color: {t['bad_bg']};
    color: {t['bad']};
}}
QPushButton#QuestionButton[current="true"] {{
    background-color: {t['primary']};
    color: #FFFFFF;
    border: 2px solid {t['primary']};
    font-weight: 700;
}}
QPushButton#QuestionButton[current="true"][state="correct"] {{
    background-color: {t['ok_bg']};
    color: {t['ok']};
    border: 2px solid {t['primary']};
}}
QPushButton#QuestionButton[current="true"][state="wrong"] {{
    background-color: {t['bad_bg']};
    color: {t['bad']};
    border: 2px solid {t['primary']};
}}
QPushButton#QuestionButton:focus {{
    border: 2px solid {t['focus_ring']};
}}

/* ── ScrollArea & ScrollBar ──────────────────────────────────────────────── */
QScrollArea,
QScrollArea > QWidget#qt_scrollarea_viewport {{
    background-color: transparent;
    border: none;
}}
QWidget#ScrollContent {{
    background-color: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: {t['scrollbar']};
    border-radius: 4px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t['scrollbar_hover']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}

/* ── Context Menu ────────────────────────────────────────────────────────── */
QMenu {{
    background-color: {t['surface']};
    color: {t['ink']};
    border: 1px solid {t['line']};
    border-radius: 12px;
    padding: 6px;
    font-size: {fs_base}px;
}}
QMenu::item {{
    padding: 8px 16px;
    border-radius: 8px;
}}
QMenu::item:selected {{
    background-color: {t['soft']};
    color: {t['soft_ink']};
}}
QMenu::separator {{
    height: 1px;
    background: {t['line']};
    margin: 4px 8px;
}}
"""


def apply_theme(app: QApplication, name: str, zoom_scale: Optional[float] = None) -> Dict[str, object]:
    """Áp dụng theme ('light' | 'dark') và stylesheet cho toàn bộ QApplication."""
    global _CURRENT_THEME_NAME, _CURRENT_ZOOM

    normalized = str(name).strip().lower()
    if normalized not in VALID_THEMES:
        normalized = detect_system_theme()

    _CURRENT_THEME_NAME = normalized
    if zoom_scale is not None:
        _CURRENT_ZOOM = clamp_zoom_scale(zoom_scale)

    ui_font, mono_font = load_bundled_fonts()
    tokens = THEMES[normalized]

    # Sync QPalette so native widgets / dialogs follow theme
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(str(tokens["bg"])))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(str(tokens["ink"])))
    pal.setColor(QPalette.ColorRole.Base, QColor(str(tokens["surface"])))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(str(tokens["chip"])))
    pal.setColor(QPalette.ColorRole.Text, QColor(str(tokens["ink"])))
    pal.setColor(QPalette.ColorRole.Button, QColor(str(tokens["surface"])))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(str(tokens["ink"])))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(str(tokens["primary"])))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(pal)

    base_font = QFont(ui_font, max(9, round(10.5 * _CURRENT_ZOOM)))
    app.setFont(base_font)

    qss = build_stylesheet(tokens, zoom_scale=_CURRENT_ZOOM, ui_font=ui_font, mono_font=mono_font)
    app.setStyleSheet(qss)

    for win in app.topLevelWidgets():
        if hasattr(win, "on_theme_changed"):
            try:
                win.on_theme_changed(normalized)
            except Exception:
                pass
    return tokens
