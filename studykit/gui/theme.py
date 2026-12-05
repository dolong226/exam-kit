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

FONT_TITLE = (FONT_FAMILY, 20, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 13)
FONT_HEADING = (FONT_FAMILY, 16, "bold")
FONT_BODY = (FONT_FAMILY, 14)
FONT_BODY_BOLD = (FONT_FAMILY, 14, "bold")
FONT_SMALL = (FONT_FAMILY, 12)
FONT_SMALL_BOLD = (FONT_FAMILY, 12, "bold")
FONT_CHOICE = (FONT_FAMILY, 14)
FONT_MONO = ("Consolas", 13)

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
