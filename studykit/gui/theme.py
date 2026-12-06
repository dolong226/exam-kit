"""
Hằng số màu sắc (hỗ trợ cả Light & Dark mode), font và kích thước dùng chung cho toàn bộ GUI.
Mỗi token màu là tuple `(light_hex, dark_hex)` để CustomTkinter tự động đổi màu
tức thì khi gọi `ctk.set_appearance_mode("light" | "dark")`.
"""

import json
from pathlib import Path
from typing import Optional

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
ZOOM_MIN = 0.7
ZOOM_MAX = 1.6
ZOOM_STEP = 0.1


def load_sort_mode(settings_path: Optional[Path] = None) -> str:
    """Đọc kiểu sắp xếp thư mục/file đã lưu (mặc định 'name_asc')."""
    path = settings_path or THEME_SETTINGS_PATH
    if not path.is_file():
        return "name_asc"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        mode = str(data.get("sort_by", "name_asc")).strip().lower()
        return mode if mode in VALID_SORT_MODES else "name_asc"
    except Exception:
        return "name_asc"


def save_sort_mode(mode: str, settings_path: Optional[Path] = None) -> str:
    """Lưu kiểu sắp xếp thư mục/file ra file cấu hình."""
    normalized = mode.strip().lower()
    if normalized not in VALID_SORT_MODES:
        normalized = "name_asc"
    path = settings_path or THEME_SETTINGS_PATH
    try:
        existing = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = raw
            except Exception:
                existing = {}
        existing["sort_by"] = normalized
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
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
    path = settings_path or THEME_SETTINGS_PATH
    if not path.is_file():
        return 1.0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return clamp_zoom_scale(data.get("zoom", 1.0))
    except Exception:
        return 1.0


def save_zoom_scale(scale: float, settings_path: Optional[Path] = None) -> float:
    """Lưu mức zoom vào file cấu hình."""
    normalized = clamp_zoom_scale(scale)
    path = settings_path or THEME_SETTINGS_PATH
    try:
        existing = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = raw
            except Exception:
                existing = {}
        existing["zoom"] = normalized
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return normalized


def load_theme_mode(settings_path: Optional[Path] = None) -> str:
    """Đọc chế độ giao diện đã lưu ('dark' hoặc 'light'). Mặc định 'dark'."""
    path = settings_path or THEME_SETTINGS_PATH
    if not path.is_file():
        return "dark"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        mode = str(data.get("theme", "dark")).strip().lower()
        return mode if mode in VALID_THEMES else "dark"
    except Exception:
        return "dark"


def save_theme_mode(mode: str, settings_path: Optional[Path] = None) -> str:
    """Lưu chế độ giao diện ('dark' hoặc 'light') ra file cấu hình."""
    normalized = mode.strip().lower()
    if normalized not in VALID_THEMES:
        normalized = "dark"
    path = settings_path or THEME_SETTINGS_PATH
    try:
        existing = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = raw
            except Exception:
                existing = {}
        existing["theme"] = normalized
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return normalized


# ── Màu nền (Light, Dark) ─────────────────────────────────────────────────────
BG_HEADER = ("#ffffff", "#0d0d0d")          # Thanh header / footer
BG_PRIMARY = ("#f4f6fa", "#111118")         # Nền chính
BG_SECONDARY = ("#ffffff", "#16161e")       # Nền thứ cấp (card, panel)
BG_TOOLBAR = ("#eef1f6", "#1a1a24")         # Thanh công cụ Explorer
BG_BREADCRUMB = ("#e7ebf3", "#12121a")      # Thanh breadcrumb
BG_CARD = ("#f7f8fc", "#1c1c28")            # Nền card câu hỏi / chip
BG_ROW = ("#ffffff", "#1a1a24")             # Dòng file mặc định
BG_FOLDER_ROW = ("#f9fafd", "#181822")      # Dòng thư mục mặc định
BG_ROW_SELECTED = ("#fdecef", "#25233a")    # Dòng đang chọn
BG_HOVER = ("#e8ecf4", "#252535")           # Hover cho nút phụ / icon
BG_INPUT = ("#ffffff", "#111118")           # Nền ô input
BG_SWITCH_TRACK = ("#cfd5e2", "#2a2a3a")    # Track của switch
BG_SCROLLBAR = ("#c5cbd8", "#242434")       # Thanh cuộn

# Banner trạng thái (file ngoài / dán trực tiếp)
BG_BANNER = ("#eef0ff", "#231f38")
BORDER_BANNER = ("#b8bcf0", "#4c3e80")
TEXT_BANNER = ("#39307a", "#d8d0ff")
BTN_BANNER = ("#5246b5", "#352d59")
BTN_BANNER_HOVER = ("#42369e", "#483d78")

# ── Màu chữ (Light, Dark) ─────────────────────────────────────────────────────
TEXT_PRIMARY = ("#1a1d28", "#e0e0e0")
TEXT_SECONDARY = ("#5a6175", "#9090a4")
TEXT_MUTED = ("#767d92", "#686880")
TEXT_ACCENT = ("#d92d4c", "#e94560")
TEXT_SUCCESS = ("#0f8f66", "#4ecca3")
TEXT_ERROR = ("#d92d4c", "#e94560")
TEXT_WARNING = ("#b86b00", "#f5a623")
TEXT_INFO = ("#0c7d8c", "#4ec3ca")
TEXT_PLACEHOLDER = ("#8890a6", "#686880")

# ── Màu nút (Light, Dark) ─────────────────────────────────────────────────────
BTN_PRIMARY = ("#e94560", "#e94560")
BTN_PRIMARY_HOVER = ("#d0314c", "#c73652")
BTN_PRIMARY_TEXT = ("#ffffff", "#ffffff")

BTN_SECONDARY = ("#ffffff", "#1c1c28")
BTN_SECONDARY_HOVER = ("#eef1f6", "#252535")
BTN_SECONDARY_TEXT = ("#1a1d28", "#e0e0e0")

BTN_SUCCESS = ("#18a878", "#4ecca3")
BTN_SUCCESS_TEXT = ("#ffffff", "#0f3460")

BTN_DISABLED = ("#dfe3ec", "#2a2a3a")
BTN_DISABLED_TEXT = ("#8d94a8", "#505060")
BTN_DISABLED_BORDER = ("#cbd2e0", "#3a3a4a")

BTN_CHOICE_DEFAULT = ("#ffffff", "#1c1c28")
BTN_CHOICE_DEFAULT_BORDER = ("#d4d9e6", "#2a2a3a")
BTN_CHOICE_HOVER = ("#eef1f7", "#252535")
BTN_CHOICE_SELECTED = ("#eae6ff", "#2a2050")
BTN_CHOICE_CORRECT = ("#dff7ee", "#1a3a2a")
BTN_CHOICE_CORRECT_BORDER = ("#18a878", "#4ecca3")
BTN_CHOICE_WRONG = ("#fde8ec", "#3a1a2a")
BTN_CHOICE_WRONG_BORDER = ("#e94560", "#e94560")

BTN_NEUTRAL = ("#e8ecf4", "#1e1e2e")
BTN_NEUTRAL_HOVER = ("#dce1ec", "#252535")
BTN_NEUTRAL_TEXT = ("#1a1d28", "#e0e0e0")

# ── Badge loại đề (Light, Dark) ───────────────────────────────────────────────
BADGE_MC_BG = ("#ede8ff", "#3a2a70")
BADGE_MC_FG = ("#4b32a8", "#ffffff")
BADGE_ESSAY_BG = ("#fff1d6", "#3b2c12")
BADGE_ESSAY_FG = ("#9c5800", "#f5a623")
BADGE_MIXED_BG = ("#dbf4f7", "#1a3c40")
BADGE_MIXED_FG = ("#0c6b78", "#4ec3ca")
BADGE_ERROR_BG = ("#fde6ea", "#3a1a24")
BADGE_ERROR_FG = ("#c82342", "#e94560")

# ── Màu viền (Light, Dark) ────────────────────────────────────────────────────
BORDER_DEFAULT = ("#d4d9e6", "#2a2a3a")
BORDER_SUBTLE = ("#e2e6f0", "#222230")
BORDER_ACCENT = ("#e94560", "#e94560")
BORDER_SUCCESS = ("#18a878", "#4ecca3")
BORDER_ERROR = ("#e94560", "#e94560")

# ── Font ─────────────────────────────────────────────────────────────────────
FONT_FAMILY = "Segoe UI"

_BASE_FONT_SPECS = {
    "FONT_TITLE": (FONT_FAMILY, 20, "bold"),
    "FONT_SUBTITLE": (FONT_FAMILY, 13, "normal"),
    "FONT_HEADING": (FONT_FAMILY, 16, "bold"),
    "FONT_BODY": (FONT_FAMILY, 14, "normal"),
    "FONT_BODY_BOLD": (FONT_FAMILY, 14, "bold"),
    "FONT_SMALL": (FONT_FAMILY, 12, "normal"),
    "FONT_SMALL_BOLD": (FONT_FAMILY, 12, "bold"),
    "FONT_CAPTION": (FONT_FAMILY, 11, "normal"),
    "FONT_CAPTION_BOLD": (FONT_FAMILY, 11, "bold"),
    "FONT_TINY": (FONT_FAMILY, 10, "normal"),
    "FONT_TINY_BOLD": (FONT_FAMILY, 10, "bold"),
    "FONT_CHOICE": (FONT_FAMILY, 14, "normal"),
    "FONT_MENU": (FONT_FAMILY, 16, "normal"),
    "FONT_MONO": ("Consolas", 13, "normal"),
    "FONT_SCORE": (FONT_FAMILY, 36, "bold"),
}

FONT_TITLE = (FONT_FAMILY, 20, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 13)
FONT_HEADING = (FONT_FAMILY, 16, "bold")
FONT_BODY = (FONT_FAMILY, 14)
FONT_BODY_BOLD = (FONT_FAMILY, 14, "bold")
FONT_SMALL = (FONT_FAMILY, 12)
FONT_SMALL_BOLD = (FONT_FAMILY, 12, "bold")
FONT_CAPTION = (FONT_FAMILY, 11)
FONT_CAPTION_BOLD = (FONT_FAMILY, 11, "bold")
FONT_TINY = (FONT_FAMILY, 10)
FONT_TINY_BOLD = (FONT_FAMILY, 10, "bold")
FONT_CHOICE = (FONT_FAMILY, 14)
FONT_MENU = (FONT_FAMILY, 16)
FONT_MONO = ("Consolas", 13)
FONT_SCORE = (FONT_FAMILY, 36, "bold")

_ACTIVE_ZOOM_FONTS = {}


def init_zoom_fonts(scale: float = 1.0) -> None:
    """Khởi tạo các đối tượng CTkFont gắn với Tk root hiện tại để hỗ trợ zoom mượt."""
    import customtkinter as ctk

    clamped = clamp_zoom_scale(scale)
    _ACTIVE_ZOOM_FONTS.clear()
    g = globals()
    for name, (family, base_size, weight) in _BASE_FONT_SPECS.items():
        scaled_size = max(8, round(base_size * clamped))
        font_obj = ctk.CTkFont(family=family, size=scaled_size, weight=weight)
        _ACTIVE_ZOOM_FONTS[name] = (font_obj, base_size)
        g[name] = font_obj


def apply_zoom_fonts(scale: float) -> float:
    """Cập nhật kích thước toàn bộ CTkFont theo mức zoom mà không làm vỡ layout."""
    clamped = clamp_zoom_scale(scale)
    if not _ACTIVE_ZOOM_FONTS:
        init_zoom_fonts(clamped)
        return clamped
    for font_obj, base_size in _ACTIVE_ZOOM_FONTS.values():
        try:
            new_size = max(8, round(base_size * clamped))
            if font_obj.cget("size") != new_size:
                font_obj.configure(size=new_size)
        except Exception:
            pass
    return clamped

# ── Kích thước ───────────────────────────────────────────────────────────────
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 680
WINDOW_MIN_WIDTH = 780
WINDOW_MIN_HEIGHT = 560

PADDING_OUTER = 24
PADDING_INNER = 16
CORNER_RADIUS = 12
BTN_CORNER = 8
BTN_HEIGHT = 44
BTN_HEIGHT_SM = 34

CHOICE_BTN_HEIGHT = 52
PROGRESS_HEIGHT = 6
