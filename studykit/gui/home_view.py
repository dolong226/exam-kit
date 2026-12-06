"""
HomeView — Màn hình chính dạng File Explorer + Cấu hình làm bài.

Tính năng:
  - Quản lý đề theo cấu trúc thư mục dạng File Explorer: hiển thị thư mục và file đề
    bên trong vị trí hiện tại; click đúp (double-click) vào thư mục để mở và xem
    thư mục con cùng các file .md bên trong.
  - Điều hướng bằng thanh Breadcrumb, nút Lên thư mục cha, và tìm kiếm nhanh.
  - Tạo thư mục mới (lồng nhau không giới hạn), đổi tên, di chuyển, xóa file/thư mục.
  - Nhập file Markdown (.md/.markdown/.yaml) trực tiếp vào thư mục đang mở để làm đề ngay.
  - Dán nội dung Markdown trực tiếp (chạy ngay hoặc lưu thành file .md vào thư mục đang mở).
  - Tự động nhận diện Trắc nghiệm / Tự luận / Hỗn hợp từ nội dung file.
"""

from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from studykit.core.models import QuizMode
from studykit.core.parser import (
    MAX_QUESTIONS,
    TestBankInfo,
    inspect_markdown_text,
    inspect_testbank,
)
from studykit.core.workspace import (
    WorkspaceNode,
    create_folder,
    delete_entry,
    get_workspace_root,
    import_files_to_folder,
    list_all_folders,
    move_entry,
    natural_sort_key,
    rename_entry,
    save_markdown_to_folder,
    scan_workspace,
    sort_workspace_nodes,
)
from . import theme as T
from .widgets import AppButton, AppOptionMenu, Divider, bind_auto_wrap

_SORT_OPTIONS = {
    "Tên (A → Z)": "name_asc",
    "Tên (Z → A)": "name_desc",
    "Mới nhất": "mtime_desc",
    "Cũ nhất": "mtime_asc",
    "Nhiều mục nhất": "count_desc",
    "Ít mục nhất": "count_asc",
}
_SORT_KEY_TO_LABEL = {v: k for k, v in _SORT_OPTIONS.items()}

_LIMIT_CHOICES = {
    "Tất cả": None,
    "10 câu": 10,
    "20 câu": 20,
    "30 câu": 30,
    "50 câu": 50,
}
_CUSTOM_LIMIT_LABEL = "Tùy chỉnh"

_TIME_LIMIT_CHOICES = {
    "Không giới hạn": None,
    "5 phút": 5,
    "10 phút": 10,
    "15 phút": 15,
    "30 phút": 30,
    "45 phút": 45,
    "60 phút": 60,
    "90 phút": 90,
}
_CUSTOM_TIME_LABEL = "Tùy chỉnh"


def parse_question_limit(raw_text: str, allow_empty: bool = True) -> Tuple[Optional[int], Optional[str]]:
    """
    Parse số lượng câu hỏi người dùng nhập ở chế độ Tùy chỉnh.
    Trả về (max_questions, error_message).
    """
    raw = raw_text.strip()
    if not raw:
        if allow_empty:
            return None, None
        return None, "Vui lòng nhập số lượng câu (>= 1)."
    if raw.lower() in {"tất cả", "tat ca", "all"}:
        return None, None
    if not raw.isdigit():
        return None, "Vui lòng nhập số nguyên dương (>= 1)."
    val = int(raw)
    if val <= 0:
        return None, "Số lượng câu phải lớn hơn hoặc bằng 1."
    return val, None


def parse_time_limit(raw_text: str, allow_empty: bool = True) -> Tuple[Optional[int], Optional[str]]:
    """
    Parse thời gian làm bài (phút) người dùng nhập ở chế độ Tùy chỉnh.
    Trả về (time_limit_minutes, error_message).
    """
    raw = raw_text.strip()
    if not raw:
        if allow_empty:
            return None, None
        return None, "Vui lòng nhập số phút (>= 1)."
    if raw.lower() in {"không giới hạn", "khong gioi han", "unlimited", "none"}:
        return None, None
    if not raw.isdigit():
        return None, "Vui lòng nhập số nguyên dương (>= 1 phút)."
    val = int(raw)
    if val <= 0:
        return None, "Thời gian phải lớn hơn hoặc bằng 1 phút."
    return val, None

SAMPLE_MC_MARKDOWN = """# <Tên bộ đề trắc nghiệm>

**Câu 1.** <Nội dung câu hỏi 1>

A. <Phương án A>
B. <Phương án B>
C. <Phương án C>
D. <Phương án D>

**Đáp án: A**
*Giải thích: <Giải thích đáp án (tùy chọn)>*

---

**Câu 2.** <Nội dung câu hỏi 2>

A. <Phương án A>
B. <Phương án B>
C. <Phương án C>
D. <Phương án D>

**Đáp án: B**
*Giải thích: <Giải thích đáp án (tùy chọn)>*
"""

SAMPLE_ESSAY_MARKDOWN = """# <Tên bộ đề tự luận>

## Câu 1. <Nội dung câu hỏi tự luận 1>

<Đáp án mẫu / các ý chính cần trình bày>

*Giải thích: <Ghi chú hoặc tiêu chí chấm (tùy chọn)>*

## Câu 2. <Nội dung câu hỏi tự luận 2>

<Đáp án mẫu / các ý chính cần trình bày>
"""


@dataclass
class QuizStartRequest:
    """Thông tin cấu hình để bắt đầu một phiên làm bài."""

    file_path: Optional[Path] = None
    file_paths: Optional[List[Path]] = None
    raw_markdown: Optional[str] = None
    title: str = "Đề Markdown"
    mode: Optional[QuizMode] = None
    shuffle: bool = False
    shuffle_choices: bool = False
    max_questions: Optional[int] = None
    exam_mode: bool = False
    time_limit_minutes: Optional[int] = None


def _path_key(p: Path) -> str:
    return str(p.resolve()).lower()


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _mode_badge_meta(info: TestBankInfo) -> Tuple[str, str, tuple, tuple]:
    """Trả về (short_label, full_label, fg_color, text_color) cho badge loại đề."""
    if info.mc_count > 0 and info.essay_count > 0:
        return "TN+TL", "HỖN HỢP", T.BADGE_MIXED_BG, T.BADGE_MIXED_FG
    if info.essay_count > 0:
        return "TL", "TỰ LUẬN", T.BADGE_ESSAY_BG, T.BADGE_ESSAY_FG
    return "TN", "TRẮC NGHIỆM", T.BADGE_MC_BG, T.BADGE_MC_FG


class HomeView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        on_start: Callable[[QuizStartRequest], None],
        initial_file: Optional[Path] = None,
        workspace_root: Optional[Path] = None,
        theme_mode: str = "dark",
        on_theme_change: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(master, fg_color=T.BG_HEADER, corner_radius=0)
        self._on_start = on_start
        self._theme_mode = theme_mode
        self._on_theme_change = on_theme_change
        self._workspace_root: Path = (workspace_root or get_workspace_root()).resolve()
        self._workspace_root.mkdir(parents=True, exist_ok=True)

        # Trạng thái File Explorer
        self._current_folder: Path = self._workspace_root
        self._selected_folder: Optional[Path] = None
        self._tree_nodes: List[WorkspaceNode] = []
        self._folder_rows: Dict[str, ctk.CTkFrame] = {}
        self._file_rows: Dict[str, ctk.CTkFrame] = {}
        self._highlighted_folder_key: Optional[str] = None
        self._highlighted_file_keys: set[str] = set()
        self._search_var = ctk.StringVar(value="")
        self._sort_mode: str = T.load_sort_mode()

        # Cache metadata file theo (mtime_ns, size) để duyệt thư mục mượt mà
        self._info_cache: Dict[str, Tuple[int, int, Optional[TestBankInfo], Optional[str]]] = {}

        # Trạng thái đề đang chọn
        self._selected_file: Optional[Path] = None
        self._checked_files: Dict[str, Path] = {}
        self._file_check_vars: Dict[str, ctk.BooleanVar] = {}
        self._pasted_markdown: Optional[str] = None
        self._pasted_title: str = "Đề dán trực tiếp"
        self._selected_info: Optional[TestBankInfo] = None
        self._selected_error: Optional[str] = None
        self._context_menu: Optional[ctk.CTkToplevel] = None
        self._context_menu_items: List[str] = []
        self._outside_click_bindings: List[Tuple[str, str]] = []

        self._build_ui()
        self.bind("<Destroy>", lambda e: self._close_context_menu() if e.widget is self else None, add="+")

        # Xử lý file khởi tạo (từ dòng lệnh / quay lại từ QuizView)
        if initial_file is not None and initial_file.is_file():
            resolved = initial_file.resolve()
            if _is_inside(resolved, self._workspace_root):
                self._current_folder = resolved.parent
                self._refresh_tree()
                self._select_file(resolved)
            else:
                self._refresh_tree()
                self._select_external_file(resolved)
        else:
            self._refresh_tree()

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._build_header()
        self._build_body()
        self._build_footer()

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=T.BG_HEADER, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(2, weight=1)

        # Brand
        ctk.CTkLabel(
            header, text="●",
            font=T.FONT_SUBTITLE, text_color=T.BTN_PRIMARY,
        ).grid(row=0, column=0, padx=(20, 8), pady=14)

        ctk.CTkLabel(
            header, text="Exam Kit",
            font=T.FONT_TITLE, text_color=T.TEXT_PRIMARY,
        ).grid(row=0, column=1, padx=(0, 20), pady=14, sticky="w")

        # Search box
        search_wrap = ctk.CTkFrame(
            header, fg_color=T.BG_TOOLBAR, corner_radius=8,
            border_width=1, border_color=T.BORDER_SUBTLE,
        )
        search_wrap.grid(row=0, column=2, pady=11, padx=(0, 12), sticky="ew")
        search_wrap.columnconfigure(0, weight=1)

        self._search_entry = ctk.CTkEntry(
            search_wrap,
            textvariable=self._search_var,
            placeholder_text="🔍  Tìm kiếm file Markdown hoặc thư mục...",
            placeholder_text_color=T.TEXT_PLACEHOLDER,
            font=T.FONT_SMALL,
            fg_color="transparent",
            border_width=0,
            text_color=T.TEXT_PRIMARY,
            height=34,
        )
        self._search_entry.grid(row=0, column=0, padx=(10, 4), sticky="ew")
        self._search_var.trace_add("write", lambda *_: self._render_tree())

        self._clear_search_btn = ctk.CTkButton(
            search_wrap,
            text="✕",
            command=lambda: self._search_var.set(""),
            fg_color="transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_MUTED,
            font=T.FONT_SMALL_BOLD,
            width=26,
            height=26,
            corner_radius=6,
        )
        self._clear_search_btn.grid(row=0, column=1, padx=(0, 4))
        self._clear_search_btn.grid_remove()

        # Theme toggle button (single square icon)
        self._theme_btn = ctk.CTkButton(
            header,
            text=self._theme_icon(),
            command=self._toggle_theme,
            fg_color=T.BG_SECONDARY,
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            border_width=1,
            border_color=T.BORDER_DEFAULT,
            font=T.FONT_BODY,
            corner_radius=8,
            height=34,
            width=34,
        )
        self._theme_btn.grid(row=0, column=3, padx=(0, 8), pady=12, sticky="e")

        # Format guide button
        ctk.CTkButton(
            header,
            text="❓  Định dạng mẫu",
            command=self._open_format_guide,
            font=T.FONT_SMALL,
            fg_color=T.BG_SECONDARY,
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_SECONDARY,
            border_width=1,
            border_color=T.BORDER_DEFAULT,
            corner_radius=8,
            height=34,
            width=132,
        ).grid(row=0, column=4, padx=(0, 16), pady=12, sticky="e")

    def _theme_icon(self, mode: Optional[str] = None) -> str:
        cur = mode or self._theme_mode
        return "☀" if cur == "dark" else "☾"

    def _toggle_theme(self):
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self._theme_mode = next_mode
        self._theme_btn.configure(text=self._theme_icon(next_mode))
        if self._on_theme_change is not None:
            self._on_theme_change(next_mode)
        else:
            T.save_theme_mode(next_mode)
            ctk.set_appearance_mode(next_mode)

    def on_theme_changed(self, mode: str):
        self._theme_mode = mode
        self._theme_btn.configure(text=self._theme_icon(mode))

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color=T.BG_PRIMARY, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=5)
        body.columnconfigure(1, weight=2, minsize=275)
        body.rowconfigure(0, weight=1)

        self._build_explorer_panel(body)
        self._build_config_panel(body)

    # ── Panel trái: File Explorer ─────────────────────────────────────────────

    def _build_explorer_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=T.BG_SECONDARY, corner_radius=0)
        panel.grid(row=0, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(3, weight=1)

        # ── Toolbar hành động ──
        toolbar = ctk.CTkFrame(panel, fg_color=T.BG_TOOLBAR, corner_radius=0, height=54)
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(2, weight=1)

        AppButton(
            toolbar,
            text="📄+  Nhập file .md",
            command=lambda: self._pick_and_import_files(self._current_folder),
            style="primary",
            width=148,
            height=34,
            font=T.FONT_SMALL_BOLD,
        ).grid(row=0, column=0, padx=(16, 8), pady=10)

        AppButton(
            toolbar,
            text="📁+  Thư mục mới",
            command=lambda: self._open_create_folder_dialog(self._current_folder),
            style="secondary",
            width=136,
            height=34,
            font=T.FONT_SMALL_BOLD,
        ).grid(row=0, column=1, padx=(0, 8), pady=10)

        # Sắp xếp & làm mới bên phải toolbar
        right_tools = ctk.CTkFrame(toolbar, fg_color="transparent")
        right_tools.grid(row=0, column=3, padx=(0, 14), pady=10, sticky="e")

        self._sort_var = ctk.StringVar(
            value=_SORT_KEY_TO_LABEL.get(self._sort_mode, "Tên (A → Z)")
        )
        self._sort_menu = AppOptionMenu(
            right_tools,
            variable=self._sort_var,
            values=list(_SORT_OPTIONS.keys()),
            command=self._on_sort_change,
            fg_color=T.BG_CARD,
            button_color=T.BTN_NEUTRAL,
            button_hover_color=T.BG_HOVER,
            dropdown_fg_color=T.BG_SECONDARY,
            dropdown_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            dropdown_text_color=T.TEXT_PRIMARY,
            font=T.FONT_CAPTION,
            width=142,
            height=30,
        )
        self._sort_menu.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            right_tools,
            text="↻",
            command=self._hard_refresh,
            fg_color="transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_SECONDARY,
            font=T.FONT_BODY_BOLD,
            width=30,
            height=28,
            corner_radius=6,
        ).pack(side="left")

        # ── Thanh Breadcrumb vị trí thư mục đang chọn ──
        self._breadcrumb_bar = ctk.CTkFrame(panel, fg_color=T.BG_BREADCRUMB, corner_radius=0)
        self._breadcrumb_bar.grid(row=1, column=0, sticky="ew")

        # ── Banner trạng thái đặc biệt (file ngoài workspace / dán trực tiếp) ──
        self._banner_frame = ctk.CTkFrame(
            panel,
            fg_color=T.BG_BANNER,
            corner_radius=8,
            border_width=1,
            border_color=T.BORDER_BANNER,
        )
        self._banner_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(10, 4))
        self._banner_frame.columnconfigure(0, weight=1)

        self._banner_lbl = ctk.CTkLabel(
            self._banner_frame,
            text="",
            font=T.FONT_SMALL_BOLD,
            text_color=T.TEXT_BANNER,
            anchor="w",
        )
        self._banner_lbl.grid(row=0, column=0, padx=12, pady=8, sticky="w")

        self._banner_action_btn = ctk.CTkButton(
            self._banner_frame,
            text="",
            fg_color=T.BTN_BANNER,
            hover_color=T.BTN_BANNER_HOVER,
            text_color=T.BTN_PRIMARY_TEXT,
            font=T.FONT_SMALL,
            corner_radius=6,
            width=120,
            height=26,
        )
        self._banner_action_btn.grid(row=0, column=1, padx=(0, 8), pady=6)
        self._banner_frame.grid_remove()

        # ── Danh sách dạng File Explorer ──
        self._explorer_list = ctk.CTkScrollableFrame(
            panel,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=T.BG_SCROLLBAR,
            scrollbar_button_hover_color=T.BTN_PRIMARY,
        )
        self._explorer_list.grid(row=3, column=0, sticky="nsew", padx=8, pady=(6, 10))
        self._explorer_list.columnconfigure(0, weight=1)

    # ── Panel phải: CẤU HÌNH ─────────────────────────────────────────────────

    def _build_config_panel(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=T.BG_PRIMARY, corner_radius=0)
        panel.grid(row=0, column=1, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        ctk.CTkLabel(
            panel, text="CẤU HÌNH",
            font=T.FONT_CAPTION_BOLD,
            text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, padx=16, pady=(16, 6), sticky="w")

        config_scroll = ctk.CTkScrollableFrame(
            panel,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=T.BG_SCROLLBAR,
            scrollbar_button_hover_color=T.BTN_PRIMARY,
        )
        config_scroll.grid(row=1, column=0, sticky="nsew")
        config_scroll.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            config_scroll, text="BÀI ĐANG CHỌN",
            font=T.FONT_TINY_BOLD,
            text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, padx=16, pady=(4, 6), sticky="w")

        # Card bài đang chọn
        self._selected_card = ctk.CTkFrame(
            config_scroll, fg_color=T.BG_CARD, corner_radius=10,
            border_width=1, border_color=T.BORDER_SUBTLE,
        )
        self._selected_card.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self._selected_card.columnconfigure(0, weight=1)

        self._selected_title_lbl = ctk.CTkLabel(
            self._selected_card, text="— Chưa chọn đề —",
            font=T.FONT_BODY_BOLD, text_color=T.TEXT_MUTED,
            wraplength=180, justify="left", anchor="w",
        )
        self._selected_title_lbl.grid(row=0, column=0, padx=12, pady=(12, 2), sticky="ew")
        bind_auto_wrap(self._selected_card, self._selected_title_lbl, horizontal_margin=32)

        self._selected_sub_lbl = ctk.CTkLabel(
            self._selected_card, text="Chọn 1 file .md trong Explorer để bắt đầu",
            font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
            wraplength=180, justify="left", anchor="w",
        )
        self._selected_sub_lbl.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")
        bind_auto_wrap(self._selected_card, self._selected_sub_lbl, horizontal_margin=32)

        chip_row = ctk.CTkFrame(self._selected_card, fg_color="transparent")
        chip_row.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="ew")
        chip_row.columnconfigure(0, weight=1)

        self._mode_chip = ctk.CTkLabel(
            chip_row, text="",
            font=T.FONT_TINY_BOLD,
            text_color=T.BTN_PRIMARY_TEXT,
            fg_color="transparent", corner_radius=4,
        )
        self._mode_chip.grid(row=0, column=0, sticky="w")

        self._clear_multi_btn = ctk.CTkButton(
            chip_row,
            text="✕ Bỏ chọn",
            command=self._clear_checked_files,
            fg_color="transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_ERROR,
            font=T.FONT_CAPTION,
            width=72,
            height=22,
            corner_radius=5,
        )
        self._clear_multi_btn.grid(row=0, column=1, sticky="e")
        self._clear_multi_btn.grid_remove()

        self._error_lbl = ctk.CTkLabel(
            self._selected_card, text="",
            font=T.FONT_SMALL, text_color=T.TEXT_ERROR,
            wraplength=180, justify="left", anchor="w",
        )
        self._error_lbl.grid(row=3, column=0, padx=12, pady=(0, 10), sticky="ew")
        bind_auto_wrap(self._selected_card, self._error_lbl, horizontal_margin=32)
        self._error_lbl.grid_remove()

        # Chọn chế độ (khi đề hỗn hợp)
        self._mode_picker_frame = ctk.CTkFrame(config_scroll, fg_color="transparent")
        self._mode_picker_frame.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))
        self._mode_picker_frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self._mode_picker_frame, text="CHẾ ĐỘ LÀM BÀI",
            font=T.FONT_TINY_BOLD,
            text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, pady=(0, 6), sticky="w")

        self._mode_seg = ctk.CTkSegmentedButton(
            self._mode_picker_frame,
            values=["Trắc nghiệm", "Tự luận"],
            command=self._on_mode_override_change,
            fg_color=T.BG_CARD,
            selected_color=T.BTN_PRIMARY,
            selected_hover_color=T.BTN_PRIMARY_HOVER,
            unselected_color=T.BG_CARD,
            unselected_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL_BOLD,
        )
        self._mode_seg.set("Trắc nghiệm")
        self._mode_seg.grid(row=1, column=0, sticky="ew")
        self._mode_picker_frame.grid_remove()

        # ── TÙY CHỌN ──
        ctk.CTkLabel(
            config_scroll, text="TÙY CHỌN",
            font=T.FONT_TINY_BOLD,
            text_color=T.TEXT_MUTED,
        ).grid(row=3, column=0, padx=16, pady=(0, 8), sticky="w")

        self._shuffle_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            config_scroll,
            text="Xáo trộn câu hỏi",
            variable=self._shuffle_var,
            font=T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            fg_color=T.BG_SWITCH_TRACK,
            progress_color=T.BTN_PRIMARY,
            button_color=("#ffffff", "#ffffff"),
            button_hover_color=("#f0f0f0", "#dddddd"),
        ).grid(row=4, column=0, padx=16, pady=(0, 10), sticky="w")

        self._shuffle_choices_var = ctk.BooleanVar(value=False)
        self._shuffle_choices_switch = ctk.CTkSwitch(
            config_scroll,
            text="Xáo trộn đáp án",
            variable=self._shuffle_choices_var,
            font=T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            fg_color=T.BG_SWITCH_TRACK,
            progress_color=T.BTN_PRIMARY,
            button_color=("#ffffff", "#ffffff"),
            button_hover_color=("#f0f0f0", "#dddddd"),
        )
        self._shuffle_choices_switch.grid(row=5, column=0, padx=16, pady=(0, 14), sticky="w")

        limit_row = ctk.CTkFrame(config_scroll, fg_color="transparent")
        limit_row.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 4))
        limit_row.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            limit_row, text="Số lượng câu:",
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY,
        ).grid(row=0, column=0, padx=(0, 10), sticky="w")

        self._limit_var = ctk.StringVar(value="50 câu")
        self._limit_menu = AppOptionMenu(
            limit_row,
            variable=self._limit_var,
            values=[*list(_LIMIT_CHOICES.keys()), _CUSTOM_LIMIT_LABEL],
            command=self._on_limit_menu_change,
            fg_color=T.BG_CARD,
            button_color=T.BTN_NEUTRAL,
            button_hover_color=T.BG_HOVER,
            dropdown_fg_color=T.BG_SECONDARY,
            dropdown_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            dropdown_text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL,
            width=116,
            height=30,
        )
        self._limit_menu.grid(row=0, column=1, sticky="e")

        # Ô nhập tự do khi chọn "Tùy chỉnh"
        self._custom_limit_frame = ctk.CTkFrame(config_scroll, fg_color="transparent")
        self._custom_limit_frame.grid(row=7, column=0, sticky="ew", padx=16, pady=(2, 4))
        self._custom_limit_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self._custom_limit_frame, text="Nhập số câu:",
            font=T.FONT_CAPTION, text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, padx=(0, 8), sticky="w")

        custom_wrap = ctk.CTkFrame(self._custom_limit_frame, fg_color="transparent")
        custom_wrap.grid(row=0, column=1, sticky="e")

        self._custom_limit_var = ctk.StringVar(value="")
        self._custom_limit_entry = ctk.CTkEntry(
            custom_wrap,
            textvariable=self._custom_limit_var,
            placeholder_text="VD: 15",
            placeholder_text_color=T.TEXT_PLACEHOLDER,
            fg_color=T.BG_INPUT,
            border_color=T.BORDER_DEFAULT,
            text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL_BOLD,
            width=74,
            height=30,
            justify="center",
        )
        self._custom_limit_entry.pack(side="left")
        self._custom_limit_var.trace_add("write", lambda *_: self._on_limit_text_change())

        self._limit_total_lbl = ctk.CTkLabel(
            custom_wrap,
            text="",
            font=T.FONT_SMALL,
            text_color=T.TEXT_MUTED,
        )
        self._limit_total_lbl.pack(side="left", padx=(6, 0))
        self._custom_limit_frame.grid_remove()

        self._limit_err_lbl = ctk.CTkLabel(
            config_scroll,
            text="",
            font=T.FONT_CAPTION,
            text_color=T.TEXT_ERROR,
            wraplength=180,
            justify="left",
            anchor="w",
        )
        self._limit_err_lbl.grid(row=8, column=0, padx=16, pady=(0, 6), sticky="ew")
        bind_auto_wrap(config_scroll, self._limit_err_lbl, horizontal_margin=40)
        self._limit_err_lbl.grid_remove()

        # ── HÌNH THỨC LÀM BÀI (Ôn tập / Kiểm tra) ──
        exam_frame = ctk.CTkFrame(config_scroll, fg_color="transparent")
        exam_frame.grid(row=9, column=0, sticky="ew", padx=16, pady=(6, 10))
        exam_frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            exam_frame, text="HÌNH THỨC",
            font=T.FONT_TINY_BOLD,
            text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, pady=(0, 6), sticky="w")

        self._exam_mode_seg = ctk.CTkSegmentedButton(
            exam_frame,
            values=["Ôn tập", "Kiểm tra"],
            command=self._on_exam_mode_change,
            fg_color=T.BG_CARD,
            selected_color=T.BTN_PRIMARY,
            selected_hover_color=T.BTN_PRIMARY_HOVER,
            unselected_color=T.BG_CARD,
            unselected_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL_BOLD,
        )
        self._exam_mode_seg.set("Ôn tập")
        self._exam_mode_seg.grid(row=1, column=0, sticky="ew")

        self._exam_mode_hint = ctk.CTkLabel(
            exam_frame,
            text="Hiện đáp án và giải thích ngay sau mỗi câu.",
            font=T.FONT_CAPTION,
            text_color=T.TEXT_MUTED,
            wraplength=180,
            justify="left",
            anchor="w",
        )
        self._exam_mode_hint.grid(row=2, column=0, pady=(6, 0), sticky="ew")
        bind_auto_wrap(exam_frame, self._exam_mode_hint, horizontal_margin=8)

        # Thời gian làm bài (CHỈ hiển thị khi chọn chế độ Kiểm tra)
        self._exam_time_frame = ctk.CTkFrame(exam_frame, fg_color="transparent")
        self._exam_time_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self._exam_time_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self._exam_time_frame, text="Thời gian:",
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY,
        ).grid(row=0, column=0, padx=(0, 10), sticky="w")

        self._time_var = ctk.StringVar(value="Không giới hạn")
        self._time_menu = AppOptionMenu(
            self._exam_time_frame,
            variable=self._time_var,
            values=[*list(_TIME_LIMIT_CHOICES.keys()), _CUSTOM_TIME_LABEL],
            command=self._on_time_menu_change,
            fg_color=T.BG_CARD,
            button_color=T.BTN_NEUTRAL,
            button_hover_color=T.BG_HOVER,
            dropdown_fg_color=T.BG_SECONDARY,
            dropdown_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            dropdown_text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL,
            width=136,
            height=30,
        )
        self._time_menu.grid(row=0, column=1, sticky="e")

        self._custom_time_frame = ctk.CTkFrame(self._exam_time_frame, fg_color="transparent")
        self._custom_time_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self._custom_time_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self._custom_time_frame, text="Nhập số phút:",
            font=T.FONT_CAPTION, text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, padx=(0, 8), sticky="w")

        custom_time_wrap = ctk.CTkFrame(self._custom_time_frame, fg_color="transparent")
        custom_time_wrap.grid(row=0, column=1, sticky="e")

        self._custom_time_var = ctk.StringVar(value="")
        self._custom_time_entry = ctk.CTkEntry(
            custom_time_wrap,
            textvariable=self._custom_time_var,
            placeholder_text="VD: 20",
            placeholder_text_color=T.TEXT_PLACEHOLDER,
            fg_color=T.BG_INPUT,
            border_color=T.BORDER_DEFAULT,
            text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL_BOLD,
            width=74,
            height=30,
            justify="center",
        )
        self._custom_time_entry.pack(side="left")
        self._custom_time_var.trace_add("write", lambda *_: self._on_time_text_change())

        ctk.CTkLabel(
            custom_time_wrap,
            text="phút",
            font=T.FONT_SMALL,
            text_color=T.TEXT_MUTED,
        ).pack(side="left", padx=(6, 0))
        self._custom_time_frame.grid_remove()

        self._time_err_lbl = ctk.CTkLabel(
            self._exam_time_frame,
            text="",
            font=T.FONT_CAPTION,
            text_color=T.TEXT_ERROR,
            wraplength=180,
            justify="left",
            anchor="w",
        )
        self._time_err_lbl.grid(row=2, column=0, columnspan=2, pady=(4, 0), sticky="ew")
        bind_auto_wrap(self._exam_time_frame, self._time_err_lbl, horizontal_margin=12)
        self._time_err_lbl.grid_remove()
        self._exam_time_frame.grid_remove()

        # Nút Bắt đầu (luôn ghim ở đáy panel phải)
        self._start_btn = ctk.CTkButton(
            panel,
            text="▶  Bắt đầu",
            command=self._on_start_click,
            font=T.FONT_BODY_BOLD,
            fg_color=T.BTN_DISABLED,
            hover_color=T.BTN_DISABLED,
            text_color=T.BTN_DISABLED_TEXT,
            corner_radius=10,
            height=48,
            border_width=1,
            border_color=T.BTN_DISABLED_BORDER,
            state="disabled",
        )
        self._start_btn.grid(row=2, column=0, padx=12, pady=(8, 14), sticky="ew")

    def _build_footer(self):
        footer = ctk.CTkFrame(self, fg_color=T.BG_HEADER, corner_radius=0, height=30)
        footer.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            footer,
            text=f"Thư mục làm việc: {self._workspace_root}",
            font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
        ).pack(side="left", padx=16, pady=6)
        ctk.CTkLabel(
            footer,
            text="Tick nhiều ô (hoặc Ctrl+Click) để gộp bộ đề · Chuột phải để thao tác · Double-click để làm ngay",
            font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
        ).pack(side="right", padx=16, pady=6)

    # ── Metadata Cache ────────────────────────────────────────────────────────

    def _get_cached_info(self, fpath: Path) -> Tuple[Optional[TestBankInfo], Optional[str]]:
        key = _path_key(fpath)
        try:
            stat = fpath.stat()
        except OSError as exc:
            return None, str(exc)

        cached = self._info_cache.get(key)
        if cached is not None and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
            return cached[2], cached[3]

        try:
            info = inspect_testbank(fpath)
            self._info_cache[key] = (stat.st_mtime_ns, stat.st_size, info, None)
            return info, None
        except Exception as exc:
            err = str(exc)
            self._info_cache[key] = (stat.st_mtime_ns, stat.st_size, None, err)
            return None, err

    # ── Explorer Navigation & Rendering ──────────────────────────────────────

    def _hard_refresh(self):
        self._info_cache.clear()
        self._refresh_tree()
        if self._selected_file and self._selected_file.is_file():
            self._inspect_and_apply_file(self._selected_file)

    def _on_sort_change(self, label: str):
        self._sort_mode = _SORT_OPTIONS.get(label, "name_asc")
        T.save_sort_mode(self._sort_mode)
        self._tree_nodes = sort_workspace_nodes(self._tree_nodes, sort_by=self._sort_mode)
        self._render_tree()

    def _sort_display_nodes(self, nodes: List[WorkspaceNode]) -> List[WorkspaceNode]:
        sorted_nodes = sort_workspace_nodes(nodes, sort_by=self._sort_mode)
        if self._sort_mode not in ("count_desc", "count_asc"):
            return sorted_nodes

        dirs = [n for n in sorted_nodes if n.is_dir]
        files = [n for n in sorted_nodes if not n.is_dir]

        def _file_q_count(node: WorkspaceNode) -> int:
            info, _err = self._get_cached_info(node.path)
            return info.total_count if info is not None else -1

        if self._sort_mode == "count_desc":
            files.sort(key=lambda n: (-_file_q_count(n), natural_sort_key(n.name)))
        else:
            files.sort(key=lambda n: (_file_q_count(n), natural_sort_key(n.name)))
        return dirs + files

    def _refresh_tree(self):
        if not self._current_folder.exists() or not _is_inside(self._current_folder, self._workspace_root):
            self._current_folder = self._workspace_root
        self._tree_nodes = scan_workspace(self._workspace_root, sort_by=self._sort_mode)
        self._render_breadcrumb()
        self._render_tree()

    def _render_breadcrumb(self):
        for w in self._breadcrumb_bar.winfo_children():
            w.destroy()

        ctk.CTkLabel(
            self._breadcrumb_bar,
            text="Vị trí:",
            font=T.FONT_CAPTION,
            text_color=T.TEXT_MUTED,
        ).pack(side="left", padx=(14, 6), pady=4)

        root_active = self._current_folder.resolve() == self._workspace_root
        ctk.CTkButton(
            self._breadcrumb_bar,
            text="🏠 Thư mục gốc",
            command=lambda: self._open_folder(self._workspace_root),
            fg_color=T.BG_CARD if root_active else "transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY if root_active else T.TEXT_SECONDARY,
            font=T.FONT_SMALL_BOLD if root_active else T.FONT_SMALL,
            height=24,
            width=10,
            corner_radius=5,
        ).pack(side="left", pady=4)

        if not root_active:
            try:
                rel_parts = self._current_folder.resolve().relative_to(self._workspace_root).parts
            except ValueError:
                rel_parts = ()

            acc = self._workspace_root
            for idx, part in enumerate(rel_parts):
                acc = acc / part
                is_last = idx == len(rel_parts) - 1
                ctk.CTkLabel(
                    self._breadcrumb_bar,
                    text="›",
                    font=T.FONT_SMALL_BOLD,
                    text_color=T.TEXT_MUTED,
                ).pack(side="left", padx=3)

                target = acc
                ctk.CTkButton(
                    self._breadcrumb_bar,
                    text=part,
                    command=lambda p=target: self._open_folder(p),
                    fg_color=T.BG_CARD if is_last else "transparent",
                    hover_color=T.BG_HOVER,
                    text_color=T.TEXT_PRIMARY if is_last else T.TEXT_SECONDARY,
                    font=T.FONT_SMALL_BOLD if is_last else T.FONT_SMALL,
                    height=24,
                    width=10,
                    corner_radius=5,
                ).pack(side="left", pady=4)

        self._select_all_btn = ctk.CTkButton(
            self._breadcrumb_bar,
            text="☑ Chọn tất cả",
            command=self._toggle_select_all_visible,
            fg_color="transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_SECONDARY,
            font=T.FONT_CAPTION,
            height=24,
            width=96,
            corner_radius=5,
        )
        self._select_all_btn.pack(side="right", padx=(6, 12), pady=4)
        self._sync_select_all_button()

    def _open_folder(self, folder: Path):
        target = folder.resolve()
        if not target.is_dir() or not _is_inside(target, self._workspace_root):
            target = self._workspace_root
        self._current_folder = target
        self._selected_folder = None
        if self._search_var.get().strip():
            self._search_var.set("")
            return
        self._render_breadcrumb()
        self._render_tree()

    def _go_up_folder(self):
        if self._current_folder.resolve() == self._workspace_root:
            return
        self._open_folder(self._current_folder.parent)

    def _get_current_folder_nodes(self) -> List[WorkspaceNode]:
        cur_key = _path_key(self._current_folder)
        if cur_key == _path_key(self._workspace_root):
            return self._tree_nodes

        def _find(nodes: List[WorkspaceNode]) -> Optional[List[WorkspaceNode]]:
            for node in nodes:
                if node.is_dir:
                    if _path_key(node.path) == cur_key:
                        return node.children
                    found = _find(node.children)
                    if found is not None:
                        return found
            return None

        return _find(self._tree_nodes) or []

    def _search_flat_nodes(self, nodes: List[WorkspaceNode], query: str) -> List[WorkspaceNode]:
        q = query.strip().lower()
        if not q:
            return []

        matched_dirs: List[WorkspaceNode] = []
        matched_files: List[WorkspaceNode] = []

        def _walk(items: List[WorkspaceNode]):
            for node in items:
                if q in node.name.lower():
                    if node.is_dir:
                        matched_dirs.append(node)
                    else:
                        matched_files.append(node)
                if node.is_dir and node.children:
                    _walk(node.children)

        _walk(nodes)
        return matched_dirs + matched_files

    def _render_tree(self):
        for w in self._explorer_list.winfo_children():
            w.destroy()
        self._folder_rows = {}
        self._file_rows = {}
        self._highlighted_folder_key = None
        self._highlighted_file_keys = set()
        self._file_check_vars = {}

        query = self._search_var.get().strip()
        if query:
            self._clear_search_btn.grid()
            nodes = self._sort_display_nodes(self._search_flat_nodes(self._tree_nodes, query))
        else:
            self._clear_search_btn.grid_remove()
            nodes = self._sort_display_nodes(self._get_current_folder_nodes())

        if not nodes:
            at_root = self._current_folder.resolve() == self._workspace_root
            if query:
                empty_msg = f'Không tìm thấy kết quả nào khớp với "{query}".'
            elif at_root:
                empty_msg = (
                    "Thư mục làm việc đang trống.\n"
                    'Bấm "📁+ Thư mục mới" để tạo thư mục hoặc "📄+ Nhập file .md" để thêm đề ngay.'
                )
            else:
                empty_msg = (
                    f'Thư mục "{self._current_folder.name}" đang trống.\n'
                    'Bấm "📄+ Nhập file .md" để thêm đề vào đây hoặc "📁+ Thư mục mới" để tạo thư mục con.'
                )

            box = ctk.CTkFrame(
                self._explorer_list, fg_color=T.BG_ROW, corner_radius=10,
                border_width=1, border_color=T.BORDER_SUBTLE,
            )
            box.pack(fill="x", padx=8, pady=12)
            ctk.CTkLabel(
                box,
                text=empty_msg,
                font=T.FONT_SMALL,
                text_color=T.TEXT_MUTED,
                justify="left",
                anchor="w",
            ).pack(padx=16, pady=(18, 12 if (not query and not at_root) else 18), anchor="w")

            if not query and not at_root:
                AppButton(
                    box,
                    text="⬅  Quay lại thư mục cha",
                    command=self._go_up_folder,
                    style="secondary",
                    width=185,
                    height=32,
                    font=T.FONT_SMALL_BOLD,
                ).pack(padx=16, pady=(0, 16), anchor="w")
            return

        is_search = bool(query)
        for node in nodes:
            if node.is_dir:
                self._render_folder_row(node, show_location=is_search)
            else:
                self._render_file_row(node, show_location=is_search)
        self._sync_select_all_button()

    def _relative_parent_label(self, path: Path) -> str:
        parent = path.parent.resolve()
        if parent == self._workspace_root:
            return "Thư mục gốc"
        try:
            rel = parent.relative_to(self._workspace_root)
            return " / ".join(rel.parts)
        except ValueError:
            return ""

    def _render_folder_row(self, node: WorkspaceNode, show_location: bool = False):
        key = _path_key(node.path)
        is_selected = self._selected_folder is not None and _path_key(self._selected_folder) == key

        row = ctk.CTkFrame(
            self._explorer_list,
            fg_color=T.BG_ROW_SELECTED if is_selected else T.BG_FOLDER_ROW,
            corner_radius=7,
            border_width=1,
            border_color=T.BTN_PRIMARY if is_selected else T.BORDER_SUBTLE,
            cursor="hand2",
        )
        row.pack(fill="x", padx=4, pady=3)
        row.columnconfigure(2, weight=1)
        self._folder_rows[key] = row
        if is_selected:
            self._highlighted_folder_key = key

        icon = ctk.CTkLabel(
            row,
            text="📁",
            font=T.FONT_BODY,
            width=24,
        )
        icon.grid(row=0, column=0, padx=(12, 8), pady=8)

        display_name = node.name
        if show_location:
            loc = self._relative_parent_label(node.path)
            if loc:
                display_name = f"{node.name}   ({loc})"

        name_lbl = ctk.CTkLabel(
            row,
            text=display_name,
            font=T.FONT_BODY_BOLD,
            text_color=T.TEXT_PRIMARY,
            anchor="w",
        )
        name_lbl.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="w")

        count_lbl = ctk.CTkLabel(
            row,
            text=f" {node.file_count} mục " if node.file_count else " trống ",
            font=T.FONT_TINY,
            text_color=T.TEXT_SECONDARY,
            fg_color=T.BTN_NEUTRAL,
            corner_radius=4,
        )
        count_lbl.grid(row=0, column=2, padx=(0, 12), pady=8, sticky="e")

        def _click(e=None, p=node.path):
            self._highlight_folder_row(p)

        def _double_click(e=None, p=node.path):
            self._open_folder(p)

        def _right_click(e, p=node.path):
            self._highlight_folder_row(p)
            self._show_folder_context_menu(e, p)

        for widget in (row, icon, name_lbl, count_lbl):
            widget.bind("<Button-1>", _click)
            widget.bind("<Double-Button-1>", _double_click)
            widget.bind("<Button-3>", _right_click)

    def _highlight_folder_row(self, folder_path: Path):
        self._selected_folder = folder_path.resolve()
        target_key = _path_key(self._selected_folder)
        prev_key = self._highlighted_folder_key
        if prev_key == target_key:
            return
        for k in (prev_key, target_key):
            if k is None:
                continue
            row = self._folder_rows.get(k)
            if row is not None and row.winfo_exists():
                active = k == target_key
                row.configure(
                    fg_color=T.BG_ROW_SELECTED if active else T.BG_FOLDER_ROW,
                    border_color=T.BTN_PRIMARY if active else T.BORDER_SUBTLE,
                )
        self._highlighted_folder_key = target_key

    def _highlight_file_row(self, file_path: Optional[Path]):
        if self._checked_files:
            active_keys = set(self._checked_files.keys())
        elif file_path is not None:
            active_keys = {_path_key(file_path)}
        else:
            active_keys = set()
        changed_keys = self._highlighted_file_keys ^ active_keys
        for k in changed_keys:
            row = self._file_rows.get(k)
            if row is not None and row.winfo_exists():
                active = k in active_keys
                row.configure(
                    fg_color=T.BG_ROW_SELECTED if active else T.BG_ROW,
                    border_color=T.BTN_PRIMARY if active else T.BORDER_SUBTLE,
                )
        self._highlighted_file_keys = active_keys

    def _render_file_row(self, node: WorkspaceNode, show_location: bool = False):
        key = _path_key(node.path)
        is_checked = key in self._checked_files
        is_selected = is_checked or (
            not self._checked_files
            and self._pasted_markdown is None
            and self._selected_file is not None
            and _path_key(self._selected_file) == key
        )

        info, _err = self._get_cached_info(node.path)
        if info is not None:
            short_badge, _full, badge_bg, badge_fg = _mode_badge_meta(info)
            meta_text = f"{info.total_count} câu"
        else:
            short_badge, badge_bg, badge_fg = "LỖI", T.BADGE_ERROR_BG, T.BADGE_ERROR_FG
            meta_text = ""

        row = ctk.CTkFrame(
            self._explorer_list,
            fg_color=T.BG_ROW_SELECTED if is_selected else T.BG_ROW,
            corner_radius=7,
            border_width=1,
            border_color=T.BTN_PRIMARY if is_selected else T.BORDER_SUBTLE,
            cursor="hand2",
        )
        row.pack(fill="x", padx=4, pady=3)
        row.columnconfigure(2, weight=1)
        self._file_rows[key] = row
        if is_selected:
            self._highlighted_file_keys.add(key)

        chk_var = ctk.BooleanVar(value=is_checked)
        self._file_check_vars[key] = chk_var
        chk = ctk.CTkCheckBox(
            row,
            text="",
            variable=chk_var,
            command=lambda p=node.path: self._on_file_checkbox_toggle(p),
            width=22,
            height=22,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=4,
            border_width=2,
            fg_color=T.BTN_PRIMARY,
            hover_color=T.BTN_PRIMARY_HOVER,
            border_color=T.BORDER_DEFAULT,
            state="normal" if info is not None else "disabled",
        )
        chk.grid(row=0, column=0, padx=(10, 4), pady=8)

        icon = ctk.CTkLabel(
            row,
            text="📄",
            font=T.FONT_SUBTITLE,
            width=24,
        )
        icon.grid(row=0, column=1, padx=(0, 8), pady=8)

        display_name = node.name
        if show_location:
            loc = self._relative_parent_label(node.path)
            if loc:
                display_name = f"{node.name}   ({loc})"

        name_lbl = ctk.CTkLabel(
            row,
            text=display_name,
            font=T.FONT_BODY_BOLD if is_selected else T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            anchor="w",
        )
        name_lbl.grid(row=0, column=2, padx=(0, 8), pady=8, sticky="w")

        # Badge số câu + loại đề
        meta_wrap = ctk.CTkFrame(row, fg_color="transparent")
        meta_wrap.grid(row=0, column=3, padx=(0, 12), pady=6, sticky="e")

        if meta_text:
            cnt_lbl = ctk.CTkLabel(
                meta_wrap,
                text=meta_text,
                font=T.FONT_CAPTION,
                text_color=T.TEXT_MUTED,
            )
            cnt_lbl.pack(side="left", padx=(0, 6))
        else:
            cnt_lbl = None

        badge_lbl = ctk.CTkLabel(
            meta_wrap,
            text=f" {short_badge} ",
            font=T.FONT_TINY_BOLD,
            text_color=badge_fg,
            fg_color=badge_bg,
            corner_radius=4,
        )
        badge_lbl.pack(side="left")

        def _click(e=None, p=node.path):
            if e is not None and (getattr(e, "state", 0) & 0x0004):
                self._toggle_file_checked(p)
            else:
                self._checked_files.clear()
                self._sync_all_checkbox_vars()
                self._select_file(p)

        def _double_click(e=None, p=node.path):
            self._checked_files.clear()
            self._sync_all_checkbox_vars()
            self._select_file(p)
            if self._selected_info is not None:
                self._on_start_click()

        def _right_click(e, p=node.path):
            if len(self._checked_files) >= 2 and _path_key(p) in self._checked_files:
                self._show_multi_context_menu(e)
            else:
                self._checked_files.clear()
                self._sync_all_checkbox_vars()
                self._select_file(p)
                self._show_file_context_menu(e, p)

        clickable = [row, icon, name_lbl, meta_wrap, badge_lbl]
        if cnt_lbl is not None:
            clickable.append(cnt_lbl)
        for widget in clickable:
            widget.bind("<Button-1>", _click)
            widget.bind("<Double-Button-1>", _double_click)
            widget.bind("<Button-3>", _right_click)

    def _close_context_menu(self) -> None:
        top = self.winfo_toplevel()
        for seq, funcid in self._outside_click_bindings:
            try:
                top.unbind(seq, funcid)
            except Exception:
                pass
        self._outside_click_bindings.clear()
        if self._context_menu is not None:
            try:
                if self._context_menu.winfo_exists():
                    self._context_menu.destroy()
            except Exception:
                pass
            self._context_menu = None

    def _show_popup_menu(
        self,
        event,
        entries: List[Optional[Tuple[str, Callable, bool]]],
    ) -> None:
        """
        Hiển thị menu chuột phải tùy biến (CTkToplevel) với cỡ chữ lớn và theme đồng bộ.
        Mỗi phần tử trong entries là (label, callback, is_danger) hoặc None (đường kẻ phân cách).
        """
        self._close_context_menu()
        self._context_menu_items = []

        menu = ctk.CTkToplevel(self)
        menu.overrideredirect(True)
        menu.attributes("-topmost", True)
        menu.configure(fg_color=T.BG_PRIMARY)

        box = ctk.CTkFrame(
            menu,
            fg_color=T.BG_SECONDARY,
            corner_radius=10,
            border_width=1,
            border_color=T.BORDER_DEFAULT,
        )
        box.pack(fill="both", expand=True)

        for entry in entries:
            if entry is None:
                Divider(box, width=10).pack(fill="x", padx=10, pady=4)
                continue
            label, callback, is_danger = entry
            self._context_menu_items.append(label)

            def _run(cb=callback):
                self._close_context_menu()
                cb()

            ctk.CTkButton(
                box,
                text=f" {label} ",
                command=_run,
                anchor="w",
                font=T.FONT_MENU,
                fg_color="transparent",
                hover_color=T.BTN_CHOICE_WRONG if is_danger else T.BG_HOVER,
                text_color=T.TEXT_ERROR if is_danger else T.TEXT_PRIMARY,
                height=34,
                width=10,
                corner_radius=6,
            ).pack(fill="x", padx=6, pady=2)

        menu.update_idletasks()
        req_w = menu.winfo_reqwidth()
        req_h = menu.winfo_reqheight()
        scr_w = menu.winfo_screenwidth()
        scr_h = menu.winfo_screenheight()

        x = min(max(0, event.x_root), max(0, scr_w - req_w - 8))
        y = min(max(0, event.y_root), max(0, scr_h - req_h - 8))
        tk.Toplevel.geometry(menu, f"{req_w}x{req_h}+{x}+{y}")
        menu.focus_force()

        menu.bind("<Escape>", lambda _e: self._close_context_menu())

        def _on_focus_out(_e=None):
            def _check():
                if self._context_menu is None or not self._context_menu.winfo_exists():
                    return
                focused = self._context_menu.focus_get()
                if focused is None or focused.winfo_toplevel() != self._context_menu:
                    self._close_context_menu()

            try:
                menu.after(20, _check)
            except Exception:
                pass

        menu.bind("<FocusOut>", _on_focus_out)

        top = self.winfo_toplevel()

        def _on_outside_click(ev):
            if self._context_menu is None or not self._context_menu.winfo_exists():
                return
            try:
                if ev.widget.winfo_toplevel() == self._context_menu:
                    return
            except Exception:
                pass
            self._close_context_menu()

        for seq in ("<Button-1>", "<Button-3>"):
            fid = top.bind(seq, _on_outside_click, add="+")
            if fid:
                self._outside_click_bindings.append((seq, fid))

        self._context_menu = menu

    def _show_folder_context_menu(self, event, folder_path: Path) -> None:
        entries: List[Optional[Tuple[str, Callable, bool]]] = [
            ("Mở thư mục", lambda p=folder_path: self._open_folder(p), False),
            ("Chọn tất cả đề trong thư mục", lambda p=folder_path: self._select_all_in_folder(p), False),
            None,
            ("Thư mục con mới", lambda p=folder_path: self._open_create_folder_dialog(p), False),
            ("Nhập file .md vào đây", lambda p=folder_path: self._pick_and_import_files(p), False),
            None,
            ("Đổi tên", lambda p=folder_path: self._open_rename_dialog(p), False),
            ("🗑  Xóa thư mục", lambda p=folder_path: self._confirm_delete(p), True),
        ]
        self._show_popup_menu(event, entries)

    def _show_multi_context_menu(self, event) -> None:
        cnt = len(self._checked_files)
        entries: List[Optional[Tuple[str, Callable, bool]]] = []
        if self._selected_info is not None:
            entries.extend([
                (f"Ôn tập ({cnt} bộ đề)", lambda: self._on_start_click(exam_mode_override=False), False),
                (f"Kiểm tra ({cnt} bộ đề)", lambda: self._on_start_click(exam_mode_override=True), False),
                None,
            ])
        entries.append(("Bỏ chọn tất cả", self._clear_checked_files, False))
        self._show_popup_menu(event, entries)

    def _show_file_context_menu(self, event, file_path: Path) -> None:
        entries: List[Optional[Tuple[str, Callable, bool]]] = []
        if self._selected_info is not None:
            entries.extend([
                ("Ôn tập", lambda: self._on_start_click(exam_mode_override=False), False),
                ("Kiểm tra", lambda: self._on_start_click(exam_mode_override=True), False),
                None,
            ])
        entries.extend([
            ("Di chuyển", lambda p=file_path: self._open_move_dialog(p), False),
            ("Đổi tên", lambda p=file_path: self._open_rename_dialog(p), False),
            None,
            ("🗑  Xóa file", lambda p=file_path: self._confirm_delete(p), True),
        ])
        self._show_popup_menu(event, entries)

    # ── Selection Handlers ───────────────────────────────────────────────────

    def _select_file(self, fpath: Path):
        resolved = fpath.resolve()
        self._pasted_markdown = None
        self._banner_frame.grid_remove()
        self._selected_file = resolved
        self._inspect_and_apply_file(resolved)
        self._highlight_file_row(resolved)

    def _select_external_file(self, fpath: Path):
        resolved = fpath.resolve()
        self._pasted_markdown = None
        self._selected_file = resolved
        self._inspect_and_apply_file(resolved)
        self._highlight_file_row(None)

        self._banner_lbl.configure(text=f"📎  Đang mở file ngoài: {resolved.name}")
        self._banner_action_btn.configure(
            text="📥 Lưu vào thư mục",
            command=lambda p=resolved: self._save_external_file_to_workspace(p),
        )
        self._banner_frame.grid()

    def _save_external_file_to_workspace(self, external_path: Path):
        imported = import_files_to_folder(
            [external_path], self._current_folder, self._workspace_root
        )
        if imported:
            self._refresh_tree()
            self._select_file(imported[0])

    # ── File & Folder Actions ────────────────────────────────────────────────

    def _pick_and_import_files(self, target_dir: Path):
        paths = filedialog.askopenfilenames(
            title="Chọn file đề Markdown để thêm vào thư mục",
            filetypes=[
                ("Markdown files", "*.md *.markdown"),
                ("YAML test banks", "*.yaml *.yml"),
                ("Tất cả file đề", "*.md *.markdown *.yaml *.yml"),
            ],
        )
        if not paths:
            return

        imported = import_files_to_folder(
            [Path(p) for p in paths],
            target_dir=target_dir,
            root=self._workspace_root,
        )
        if not imported:
            return

        self._current_folder = target_dir.resolve()
        self._selected_folder = None
        self._refresh_tree()
        self._select_file(imported[0])

    def _create_sample_in_current_folder(self):
        dest = save_markdown_to_folder(
            self._current_folder,
            "de_mau_trac_nghiem.md",
            SAMPLE_MC_MARKDOWN,
            root=self._workspace_root,
        )
        self._refresh_tree()
        self._select_file(dest)

    def _format_rel_folder(self, folder: Path) -> str:
        if folder.resolve() == self._workspace_root:
            return "/ (Thư mục gốc)"
        rel = folder.resolve().relative_to(self._workspace_root)
        return "/ " + " / ".join(rel.parts)

    def _open_create_folder_dialog(self, parent_dir: Path):
        target_parent = parent_dir.resolve()
        dialog = ctk.CTkToplevel(self)
        dialog.title("Tạo thư mục mới")
        dialog.geometry("430x235")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()
        dialog.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dialog, text="Tạo thư mục mới",
            font=T.FONT_HEADING, text_color=T.TEXT_PRIMARY, anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(18, 4), sticky="w")

        loc_lbl = ctk.CTkLabel(
            dialog,
            text=f"Vị trí:  {self._format_rel_folder(target_parent)}",
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="w",
        )
        loc_lbl.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="w")

        entry = ctk.CTkEntry(
            dialog,
            placeholder_text="Nhập tên thư mục (VD: Giải tích, Chương 1, Ôn tập...)",
            font=T.FONT_BODY,
            fg_color=T.BG_PRIMARY,
            border_color=T.BORDER_DEFAULT,
            text_color=T.TEXT_PRIMARY,
            height=38,
        )
        entry.grid(row=2, column=0, padx=20, pady=(0, 6), sticky="ew")

        at_root_var = ctk.BooleanVar(value=False)
        if target_parent != self._workspace_root:
            def _on_root_toggle():
                chosen = self._workspace_root if at_root_var.get() else target_parent
                loc_lbl.configure(text=f"Vị trí:  {self._format_rel_folder(chosen)}")

            ctk.CTkCheckBox(
                dialog,
                text="Tạo ở thư mục gốc thay vì thư mục đang chọn",
                variable=at_root_var,
                command=_on_root_toggle,
                font=T.FONT_SMALL,
                text_color=T.TEXT_SECONDARY,
                fg_color=T.BTN_PRIMARY,
                hover_color=T.BTN_PRIMARY_HOVER,
            ).grid(row=3, column=0, padx=20, pady=(2, 4), sticky="w")

        err_lbl = ctk.CTkLabel(
            dialog, text="", font=T.FONT_SMALL, text_color=T.TEXT_ERROR, anchor="w",
        )
        err_lbl.grid(row=4, column=0, padx=20, pady=(0, 6), sticky="w")

        def _submit(e=None):
            parent = self._workspace_root if at_root_var.get() else target_parent
            try:
                new_dir = create_folder(parent, entry.get(), root=self._workspace_root)
            except Exception as exc:
                err_lbl.configure(text=str(exc))
                return
            dialog.destroy()
            self._current_folder = parent.resolve()
            self._selected_folder = new_dir.resolve()
            self._refresh_tree()

        entry.bind("<Return>", _submit)
        entry.focus()

        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.grid(row=5, column=0, padx=20, pady=(4, 16), sticky="e")

        AppButton(
            btns, text="Hủy", command=dialog.destroy,
            style="neutral", width=86, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left", padx=(0, 8))

        AppButton(
            btns, text="✓  Tạo thư mục", command=_submit,
            style="primary", width=136, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left")

    def _open_rename_dialog(self, entry_path: Path):
        is_dir = entry_path.is_dir()
        dialog = ctk.CTkToplevel(self)
        dialog.title("Đổi tên thư mục" if is_dir else "Đổi tên file")
        dialog.geometry("420x200")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()
        dialog.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dialog,
            text="Đổi tên thư mục" if is_dir else "Đổi tên file đề",
            font=T.FONT_HEADING, text_color=T.TEXT_PRIMARY, anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(18, 10), sticky="w")

        entry = ctk.CTkEntry(
            dialog,
            font=T.FONT_BODY,
            fg_color=T.BG_PRIMARY,
            border_color=T.BORDER_DEFAULT,
            text_color=T.TEXT_PRIMARY,
            height=38,
        )
        entry.grid(row=1, column=0, padx=20, pady=(0, 6), sticky="ew")
        entry.insert(0, entry_path.name)
        entry.select_range(0, len(entry_path.name if is_dir else entry_path.stem))

        err_lbl = ctk.CTkLabel(
            dialog, text="", font=T.FONT_SMALL, text_color=T.TEXT_ERROR, anchor="w",
        )
        err_lbl.grid(row=2, column=0, padx=20, pady=(0, 6), sticky="w")

        def _submit(e=None):
            old_key = _path_key(entry_path)
            was_selected = self._selected_file is not None and _path_key(self._selected_file) == old_key
            was_current = _path_key(self._current_folder) == old_key
            was_sel_folder = self._selected_folder is not None and _path_key(self._selected_folder) == old_key

            try:
                new_path = rename_entry(entry_path, entry.get(), root=self._workspace_root)
            except Exception as exc:
                err_lbl.configure(text=str(exc))
                return

            dialog.destroy()
            self._info_cache.pop(old_key, None)
            if old_key in self._checked_files:
                self._checked_files.pop(old_key, None)
                if not is_dir:
                    self._checked_files[_path_key(new_path)] = new_path.resolve()
            if was_current:
                self._current_folder = new_path
            if was_sel_folder:
                self._selected_folder = new_path
            if was_selected:
                self._selected_file = new_path
                self._inspect_and_apply_file(new_path)
            self._refresh_tree()
            if self._checked_files:
                self._sync_multi_selection_card()

        entry.bind("<Return>", _submit)
        entry.focus()

        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.grid(row=3, column=0, padx=20, pady=(4, 16), sticky="e")

        AppButton(
            btns, text="Hủy", command=dialog.destroy,
            style="neutral", width=86, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left", padx=(0, 8))

        AppButton(
            btns, text="✓  Lưu tên mới", command=_submit,
            style="primary", width=130, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left")

    def _open_move_dialog(self, entry_path: Path):
        all_folders = list_all_folders(self._workspace_root)
        valid_folders: List[Path] = []
        for f in all_folders:
            if f.resolve() == entry_path.parent.resolve():
                continue
            if entry_path.is_dir() and _is_inside(f, entry_path):
                continue
            valid_folders.append(f)

        dialog = ctk.CTkToplevel(self)
        dialog.title("Di chuyển file")
        dialog.geometry("440x210")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()
        dialog.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dialog,
            text=f'Di chuyển "{entry_path.name}"',
            font=T.FONT_HEADING, text_color=T.TEXT_PRIMARY, anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(18, 6), sticky="w")

        if not valid_folders:
            ctk.CTkLabel(
                dialog,
                text="Chưa có thư mục đích nào khác. Hãy tạo thêm thư mục trước.",
                font=T.FONT_BODY, text_color=T.TEXT_SECONDARY, wraplength=390, justify="left",
            ).grid(row=1, column=0, padx=20, pady=14, sticky="w")
            AppButton(
                dialog, text="Đóng", command=dialog.destroy,
                style="primary", width=100, height=T.BTN_HEIGHT_SM,
            ).grid(row=2, column=0, padx=20, pady=(6, 16), sticky="e")
            return

        label_to_path = {self._format_rel_folder(f): f for f in valid_folders}
        labels = list(label_to_path.keys())
        chosen_var = ctk.StringVar(value=labels[0])

        ctk.CTkLabel(
            dialog, text="Chọn thư mục đích:",
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="w",
        ).grid(row=1, column=0, padx=20, pady=(4, 6), sticky="w")

        AppOptionMenu(
            dialog,
            variable=chosen_var,
            values=labels,
            fg_color=T.BG_PRIMARY,
            button_color=T.BTN_NEUTRAL,
            button_hover_color=T.BG_HOVER,
            dropdown_fg_color=T.BG_CARD,
            text_color=T.TEXT_PRIMARY,
            dropdown_text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL,
            height=36,
        ).grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")

        def _confirm_move():
            target_dir = label_to_path[chosen_var.get()]
            old_key = _path_key(entry_path)
            was_selected = self._selected_file is not None and _path_key(self._selected_file) == old_key
            new_path = move_entry(entry_path, target_dir, root=self._workspace_root)
            dialog.destroy()
            self._info_cache.pop(old_key, None)
            if old_key in self._checked_files:
                self._checked_files.pop(old_key, None)
                self._checked_files[_path_key(new_path)] = new_path.resolve()
            self._current_folder = target_dir.resolve()
            self._selected_folder = None
            self._refresh_tree()
            if self._checked_files:
                self._sync_multi_selection_card()
            elif was_selected:
                self._select_file(new_path)

        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.grid(row=3, column=0, padx=20, pady=(4, 16), sticky="e")

        AppButton(
            btns, text="Hủy", command=dialog.destroy,
            style="neutral", width=86, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left", padx=(0, 8))

        AppButton(
            btns, text="↗  Di chuyển", command=_confirm_move,
            style="primary", width=126, height=T.BTN_HEIGHT_SM, font=T.FONT_SMALL_BOLD,
        ).pack(side="left")

    def _confirm_delete(self, entry_path: Path):
        is_dir = entry_path.is_dir()
        dialog = ctk.CTkToplevel(self)
        dialog.title("Xác nhận xóa")
        dialog.geometry("400x185")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()

        if is_dir:
            msg = (
                f'Xóa thư mục "{entry_path.name}"?\n'
                "Toàn bộ thư mục con và file bên trong sẽ bị xóa vĩnh viễn."
            )
        else:
            msg = f'Xóa vĩnh viễn file "{entry_path.name}"?'

        ctk.CTkLabel(
            dialog, text=msg,
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY,
            wraplength=360, justify="center",
        ).pack(pady=(24, 18), padx=20)

        def _do_delete():
            old_key = _path_key(entry_path)
            sel_affected = (
                self._selected_file is not None
                and (
                    _path_key(self._selected_file) == old_key
                    or (is_dir and _is_inside(self._selected_file, entry_path))
                )
            )
            current_affected = (
                _path_key(self._current_folder) == old_key
                or (is_dir and _is_inside(self._current_folder, entry_path))
            )
            sel_folder_affected = (
                self._selected_folder is not None and _path_key(self._selected_folder) == old_key
            )

            delete_entry(entry_path, root=self._workspace_root)
            dialog.destroy()

            self._info_cache.pop(old_key, None)
            removed_keys = [
                k for k, p in self._checked_files.items()
                if k == old_key or (is_dir and _is_inside(p, entry_path))
            ]
            for k in removed_keys:
                self._checked_files.pop(k, None)
            if sel_folder_affected:
                self._selected_folder = None
            if current_affected:
                self._current_folder = (
                    entry_path.parent if entry_path.parent.exists() else self._workspace_root
                )
            if sel_affected:
                self._selected_file = None
                self._reset_selected_card()
                self._set_start_btn_disabled()
            self._refresh_tree()
            if self._checked_files:
                self._sync_multi_selection_card()
            elif removed_keys and not sel_affected:
                self._reset_selected_card()
                self._set_start_btn_disabled()

        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.pack()

        AppButton(
            btns, text="Hủy", command=dialog.destroy,
            style="secondary", width=110, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=0, padx=8)

        AppButton(
            btns, text="🗑  Xóa", command=_do_delete,
            style="danger", width=110, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=1, padx=8)

    # ── Paste Markdown & Format Guide Dialogs ────────────────────────────────

    def _apply_pasted_markdown(self, text: str, title: str, start_immediately: bool = False):
        self._selected_file = None
        self._pasted_markdown = text
        self._pasted_title = title.strip() or "Đề dán trực tiếp"

        try:
            info = inspect_markdown_text(text, default_title=self._pasted_title)
            self._selected_info = info
            self._selected_error = None

            self._banner_lbl.configure(
                text=f"📋  Nội dung dán trực tiếp: {info.title} ({info.total_count} câu)"
            )
            self._banner_action_btn.configure(
                text="💾 Lưu thành .md",
                command=lambda: self._save_pasted_to_current_folder(text, info.title),
            )
            self._banner_frame.grid()

            self._apply_info_to_config_card(info, source_label="Dán trực tiếp")
            self._highlight_file_row(None)
            if start_immediately:
                self._on_start_click()
        except Exception as exc:
            self._selected_info = None
            self._selected_error = str(exc)
            self._banner_frame.grid_remove()
            self._show_card_error(self._pasted_title, str(exc))

    def _save_pasted_to_current_folder(self, text: str, suggested_name: str):
        safe_base = "".join(c if c.isalnum() or c in " -_()" else "_" for c in suggested_name).strip()
        filename = safe_base[:60] or "de_markdown"
        saved = save_markdown_to_folder(
            self._current_folder, filename, text, root=self._workspace_root
        )
        self._refresh_tree()
        self._select_file(saved)

    def _open_paste_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Dán nội dung Markdown")
        dialog.geometry("740x590")
        dialog.minsize(600, 470)
        dialog.configure(fg_color=T.BG_PRIMARY)
        dialog.grab_set()
        dialog.focus()
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(2, weight=1)

        top = ctk.CTkFrame(dialog, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        top.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top, text="Tên file / bộ đề:",
            font=T.FONT_SMALL_BOLD, text_color=T.TEXT_SECONDARY,
        ).grid(row=0, column=0, padx=(0, 10))

        title_entry = ctk.CTkEntry(
            top,
            placeholder_text="Tùy chọn — tự lấy từ # Tiêu đề nếu để trống",
            font=T.FONT_BODY,
            fg_color=T.BG_SECONDARY,
            border_color=T.BORDER_DEFAULT,
            text_color=T.TEXT_PRIMARY,
            height=34,
        )
        title_entry.grid(row=0, column=1, sticky="ew")
        if self._pasted_markdown:
            title_entry.insert(0, self._pasted_title)

        tpl_row = ctk.CTkFrame(dialog, fg_color="transparent")
        tpl_row.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

        ctk.CTkLabel(
            tpl_row,
            text=f"Thư mục lưu: {self._format_rel_folder(self._current_folder)}",
            font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
        ).pack(side="left")

        textbox = ctk.CTkTextbox(
            dialog,
            font=T.FONT_MONO,
            fg_color=T.BG_SECONDARY,
            text_color=T.TEXT_PRIMARY,
            border_color=T.BORDER_DEFAULT,
            border_width=1,
            corner_radius=8,
            wrap="word",
        )
        textbox.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 8))
        if self._pasted_markdown:
            textbox.insert("0.0", self._pasted_markdown)

        def _insert_sample(sample: str):
            textbox.delete("0.0", "end")
            textbox.insert("0.0", sample)
            _check_preview()

        ctk.CTkButton(
            tpl_row, text="Mẫu Tự luận",
            command=lambda: _insert_sample(SAMPLE_ESSAY_MARKDOWN),
            fg_color=T.BG_CARD, hover_color=T.BG_HOVER,
            text_color=T.TEXT_WARNING, font=T.FONT_SMALL,
            corner_radius=6, width=100, height=26,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            tpl_row, text="Mẫu Trắc nghiệm",
            command=lambda: _insert_sample(SAMPLE_MC_MARKDOWN),
            fg_color=T.BG_CARD, hover_color=T.BG_HOVER,
            text_color=T.BADGE_MC_FG, font=T.FONT_SMALL,
            corner_radius=6, width=120, height=26,
        ).pack(side="right")

        status_lbl = ctk.CTkLabel(
            dialog,
            text="Dán nội dung đề Markdown rồi bấm 'Lưu vào thư mục' hoặc 'Làm bài ngay'.",
            font=T.FONT_SMALL,
            text_color=T.TEXT_SECONDARY,
            wraplength=680,
            justify="left",
            anchor="w",
        )
        status_lbl.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))

        def _check_preview() -> Optional[TestBankInfo]:
            raw = textbox.get("0.0", "end").strip()
            custom_title = title_entry.get().strip() or "Đề dán trực tiếp"
            try:
                info = inspect_markdown_text(raw, default_title=custom_title)
                parts = []
                if info.mc_count:
                    parts.append(f"{info.mc_count} câu trắc nghiệm")
                if info.essay_count:
                    parts.append(f"{info.essay_count} câu tự luận")
                status_lbl.configure(
                    text=f'✓ Hợp lệ: "{info.title}" — ' + ", ".join(parts),
                    text_color=T.TEXT_SUCCESS,
                )
                return info
            except Exception as exc:
                status_lbl.configure(text=f"✗ {exc}", text_color=T.TEXT_ERROR)
                return None

        def _save_to_folder():
            info = _check_preview()
            if info is None:
                return
            raw = textbox.get("0.0", "end").strip()
            fname = title_entry.get().strip() or info.title
            dialog.destroy()
            self._save_pasted_to_current_folder(raw, fname)

        def _run_now():
            info = _check_preview()
            if info is None:
                return
            raw = textbox.get("0.0", "end").strip()
            custom_title = title_entry.get().strip() or info.title
            dialog.destroy()
            self._apply_pasted_markdown(raw, custom_title, start_immediately=True)

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.grid(row=4, column=0, sticky="ew", padx=20, pady=(4, 16))

        AppButton(
            footer, text="Kiểm tra cú pháp",
            command=_check_preview,
            style="neutral", width=135, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        ).pack(side="left")

        AppButton(
            footer, text="▶  Làm bài ngay",
            command=_run_now,
            style="primary", width=145, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        ).pack(side="right", padx=(8, 0))

        AppButton(
            footer, text="💾  Lưu vào thư mục",
            command=_save_to_folder,
            style="secondary", width=165, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        ).pack(side="right")

        textbox.focus()

    def _open_format_guide(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Hướng dẫn định dạng Markdown")
        dialog.geometry("680x540")
        dialog.minsize(560, 440)
        dialog.configure(fg_color=T.BG_PRIMARY)
        dialog.grab_set()
        dialog.focus()
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)

        ctk.CTkLabel(
            dialog,
            text="Định dạng file Markdown được hỗ trợ",
            font=T.FONT_HEADING,
            text_color=T.TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(16, 8), sticky="w")

        guide_text = (
            "1. ĐỀ TRẮC NGHIỆM (tự động nhận diện khi có phương án A/B/C/D + Đáp án):\n"
            "   Hỗ trợ tiêu đề câu: **Câu 1.**, **Câu 1:**, ## Câu 1., ### Câu 1., Câu 1.\n"
            "   Hỗ trợ phương án: A. / A) / - A. / **A.** (tối đa A-H)\n"
            "   Hỗ trợ đáp án: **Đáp án: B** hoặc > **Đáp án: B** hoặc Answer: B\n"
            "   Hỗ trợ giải thích: *Giải thích: ...* hoặc dòng > giải thích ngay sau đáp án\n\n"
            + SAMPLE_MC_MARKDOWN.strip()
            + "\n\n"
            + "─" * 58
            + "\n\n"
            "2. ĐỀ TỰ LUẬN (dùng ## Câu N. hoặc ### Câu N., đáp án mẫu nằm bên dưới):\n\n"
            + SAMPLE_ESSAY_MARKDOWN.strip()
        )

        box = ctk.CTkTextbox(
            dialog,
            font=T.FONT_MONO,
            fg_color=T.BG_SECONDARY,
            text_color=T.TEXT_PRIMARY,
            border_color=T.BORDER_DEFAULT,
            border_width=1,
            corner_radius=8,
            wrap="word",
        )
        box.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 12))
        box.insert("0.0", guide_text)
        box.configure(state="disabled")

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 16))

        def _copy(content: str, btn: ctk.CTkButton, orig_label: str):
            dialog.clipboard_clear()
            dialog.clipboard_append(content)
            btn.configure(text="✓ Đã sao chép!")
            dialog.after(1500, lambda: btn.configure(text=orig_label))

        btn_mc = AppButton(
            footer, text="Sao chép mẫu Trắc nghiệm",
            style="secondary", width=190, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        )
        btn_mc.configure(command=lambda: _copy(SAMPLE_MC_MARKDOWN, btn_mc, "Sao chép mẫu Trắc nghiệm"))
        btn_mc.pack(side="left", padx=(0, 8))

        btn_es = AppButton(
            footer, text="Sao chép mẫu Tự luận",
            style="secondary", width=165, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        )
        btn_es.configure(command=lambda: _copy(SAMPLE_ESSAY_MARKDOWN, btn_es, "Sao chép mẫu Tự luận"))
        btn_es.pack(side="left")

        AppButton(
            footer, text="Đóng",
            command=dialog.destroy,
            style="primary", width=96, height=T.BTN_HEIGHT_SM,
            font=T.FONT_SMALL_BOLD,
        ).pack(side="right")

    # ── Config Card Logic ────────────────────────────────────────────────────

    def _visible_valid_file_paths(self) -> List[Path]:
        query = self._search_var.get().strip()
        nodes = (
            self._search_flat_nodes(self._tree_nodes, query)
            if query
            else self._get_current_folder_nodes()
        )
        valid: List[Path] = []
        for node in nodes:
            if not node.is_dir:
                info, _err = self._get_cached_info(node.path)
                if info is not None:
                    valid.append(node.path.resolve())
        return valid

    def _sync_select_all_button(self):
        btn = getattr(self, "_select_all_btn", None)
        if btn is None or not btn.winfo_exists():
            return
        valid = self._visible_valid_file_paths()
        if not valid:
            btn.configure(text="☑ Chọn tất cả", state="disabled", text_color=T.BTN_DISABLED_TEXT)
            return
        all_checked = all(_path_key(p) in self._checked_files for p in valid)
        btn.configure(
            text="☐ Bỏ chọn" if all_checked else "☑ Chọn tất cả",
            state="normal",
            text_color=T.TEXT_PRIMARY if all_checked else T.TEXT_SECONDARY,
        )

    def _sync_all_checkbox_vars(self):
        for k, var in self._file_check_vars.items():
            want = k in self._checked_files
            if var.get() != want:
                var.set(want)
        self._sync_select_all_button()

    def _on_file_checkbox_toggle(self, fpath: Path):
        key = _path_key(fpath)
        var = self._file_check_vars.get(key)
        want = var.get() if var is not None else (key not in self._checked_files)
        self._set_file_checked(fpath, want)

    def _toggle_file_checked(self, fpath: Path):
        key = _path_key(fpath)
        self._set_file_checked(fpath, key not in self._checked_files)

    def _set_file_checked(self, fpath: Path, checked: bool):
        resolved = fpath.resolve()
        key = _path_key(resolved)
        if checked:
            info, _err = self._get_cached_info(resolved)
            if info is None:
                return
            self._pasted_markdown = None
            self._banner_frame.grid_remove()
            self._checked_files[key] = resolved
        else:
            self._checked_files.pop(key, None)
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _toggle_select_all_visible(self):
        valid = self._visible_valid_file_paths()
        if not valid:
            return
        all_checked = all(_path_key(p) in self._checked_files for p in valid)
        if all_checked:
            for p in valid:
                self._checked_files.pop(_path_key(p), None)
        else:
            self._pasted_markdown = None
            self._banner_frame.grid_remove()
            for p in valid:
                self._checked_files[_path_key(p)] = p
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _select_all_in_folder(self, folder_path: Path):
        collected: List[Path] = []

        def _collect(nodes: List[WorkspaceNode]):
            for n in nodes:
                if n.is_dir:
                    _collect(n.children)
                else:
                    info, _err = self._get_cached_info(n.path)
                    if info is not None:
                        collected.append(n.path.resolve())

        target_key = _path_key(folder_path)

        def _find_folder(nodes: List[WorkspaceNode]) -> Optional[WorkspaceNode]:
            for n in nodes:
                if n.is_dir:
                    if _path_key(n.path) == target_key:
                        return n
                    found = _find_folder(n.children)
                    if found is not None:
                        return found
            return None

        folder_node = _find_folder(self._tree_nodes)
        if folder_node is not None:
            _collect(folder_node.children)

        if not collected:
            return
        self._pasted_markdown = None
        self._banner_frame.grid_remove()
        for p in collected:
            self._checked_files[_path_key(p)] = p
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _clear_checked_files(self):
        self._checked_files.clear()
        self._sync_all_checkbox_vars()
        self._clear_multi_btn.grid_remove()
        if self._selected_file is not None and self._selected_file.is_file():
            self._inspect_and_apply_file(self._selected_file)
            self._highlight_file_row(self._selected_file)
        else:
            self._reset_selected_card()
            self._set_start_btn_disabled()
            self._highlight_file_row(None)

    def _sync_multi_selection_card(self):
        files = [p for p in self._checked_files.values() if p.is_file()]
        if not files:
            self._clear_multi_btn.grid_remove()
            if self._selected_file is not None and self._selected_file.is_file():
                self._inspect_and_apply_file(self._selected_file)
            else:
                self._reset_selected_card()
                self._set_start_btn_disabled()
            return

        if len(files) == 1:
            self._selected_file = files[0]
            self._inspect_and_apply_file(files[0])
            self._clear_multi_btn.grid()
            return

        total_mc = 0
        total_essay = 0
        names: List[str] = []
        for f in files:
            info, _err = self._get_cached_info(f)
            if info is not None:
                total_mc += info.mc_count
                total_essay += info.essay_count
                names.append(f.stem)

        preview = ", ".join(names[:2])
        if len(names) > 2:
            preview += f" (+{len(names) - 2} bộ)"

        combined = TestBankInfo(
            title=f"Đã chọn {len(files)} bộ đề",
            description=preview,
            mc_count=total_mc,
            essay_count=total_essay,
        )
        self._selected_info = combined
        self._selected_error = None
        self._apply_info_to_config_card(combined, source_label=preview or f"{len(files)} file")
        self._clear_multi_btn.grid()

    def _inspect_and_apply_file(self, fpath: Path):
        info, err = self._get_cached_info(fpath)
        if _is_inside(fpath, self._workspace_root):
            rel = fpath.resolve().relative_to(self._workspace_root)
            source_label = " / ".join(rel.parts[:-1]) if len(rel.parts) > 1 else "Thư mục gốc"
        else:
            source_label = fpath.name

        if info is not None:
            self._selected_info = info
            self._selected_error = None
            self._apply_info_to_config_card(info, source_label=source_label)
        else:
            self._selected_info = None
            self._selected_error = err or "Lỗi không xác định"
            self._show_card_error(fpath.stem, self._selected_error)

    def _apply_info_to_config_card(self, info: TestBankInfo, source_label: str):
        self._error_lbl.grid_remove()
        _short, full_badge, badge_bg, badge_fg = _mode_badge_meta(info)

        if info.mc_count > 0 and info.essay_count > 0:
            sub = f"{source_label} · {info.mc_count} TN / {info.essay_count} TL"
            self._mode_picker_frame.grid()
            self._mode_seg.set("Trắc nghiệm")
        else:
            sub = f"{source_label} · {info.total_count} câu"
            self._mode_picker_frame.grid_remove()

        self._selected_title_lbl.configure(text=info.title, text_color=T.TEXT_PRIMARY)
        self._selected_sub_lbl.configure(text=sub, text_color=T.TEXT_SECONDARY)
        self._mode_chip.configure(
            text=f"  {full_badge}  ",
            fg_color=badge_bg,
            text_color=badge_fg,
        )

        if not self._checked_files:
            self._clear_multi_btn.grid_remove()
        self._refresh_limit_bounds(reset_to_all=True)

        self._sync_choice_shuffle_state()
        self._set_start_btn_active()

    def _show_card_error(self, title: str, error_msg: str):
        self._mode_picker_frame.grid_remove()
        self._selected_title_lbl.configure(text=title, text_color=T.TEXT_PRIMARY)
        self._selected_sub_lbl.configure(text="Không thể nạp bộ đề này", text_color=T.TEXT_ERROR)
        self._mode_chip.configure(
            text="  LỖI ĐỊNH DẠNG  ",
            fg_color=T.BADGE_ERROR_BG,
            text_color=T.BADGE_ERROR_FG,
        )
        self._error_lbl.configure(text=error_msg)
        self._error_lbl.grid()
        self._set_start_btn_disabled()

    def _reset_selected_card(self):
        self._selected_info = None
        self._selected_error = None
        self._mode_picker_frame.grid_remove()
        self._error_lbl.grid_remove()
        self._clear_multi_btn.grid_remove()
        self._limit_err_lbl.grid_remove()
        self._limit_total_lbl.configure(text="")
        self._selected_title_lbl.configure(text="— Chưa chọn đề —", text_color=T.TEXT_MUTED)
        self._selected_sub_lbl.configure(
            text="Chọn 1 file .md trong Explorer để bắt đầu", text_color=T.TEXT_MUTED
        )
        self._mode_chip.configure(text="", fg_color="transparent")

    def _get_available_question_count(self) -> int:
        if self._selected_info is None:
            return 0
        mode = self._get_effective_mode()
        if mode == QuizMode.MULTIPLE_CHOICE:
            return self._selected_info.mc_count
        if mode == QuizMode.ESSAY:
            return self._selected_info.essay_count
        return self._selected_info.total_count

    def _refresh_limit_bounds(self, reset_to_all: bool = False):
        avail = self._get_available_question_count()
        self._limit_total_lbl.configure(text=f"/ {avail}" if avail > 0 else "")
        if reset_to_all and self._limit_var.get() != _CUSTOM_LIMIT_LABEL:
            if avail > MAX_QUESTIONS:
                self._limit_var.set("50 câu")
            else:
                self._limit_var.set("Tất cả")
            self._custom_limit_frame.grid_remove()
        self._limit_err_lbl.grid_remove()

    def _on_limit_menu_change(self, value: str):
        self._limit_err_lbl.grid_remove()
        if value == _CUSTOM_LIMIT_LABEL:
            self._custom_limit_frame.grid()
            self._custom_limit_entry.focus()
        else:
            self._custom_limit_frame.grid_remove()

    def _on_limit_text_change(self):
        if hasattr(self, "_limit_err_lbl"):
            _val, err = parse_question_limit(self._custom_limit_var.get(), allow_empty=True)
            if err is None:
                self._limit_err_lbl.grid_remove()

    def _on_time_menu_change(self, value: str):
        self._time_err_lbl.grid_remove()
        if value == _CUSTOM_TIME_LABEL:
            self._custom_time_frame.grid()
            self._custom_time_entry.focus()
        else:
            self._custom_time_frame.grid_remove()

    def _on_time_text_change(self):
        if hasattr(self, "_time_err_lbl"):
            _val, err = parse_time_limit(self._custom_time_var.get(), allow_empty=True)
            if err is None:
                self._time_err_lbl.grid_remove()

    def _on_exam_mode_change(self, value: str):
        is_exam = value == "Kiểm tra"
        if is_exam:
            self._exam_mode_hint.configure(
                text="Ẩn đáp án & điểm, chỉ hiển thị sau khi nộp bài."
            )
            self._exam_time_frame.grid()
            self._start_btn.configure(text="📝  Bắt đầu kiểm tra")
        else:
            self._exam_mode_hint.configure(
                text="Hiện đáp án và giải thích ngay sau mỗi câu."
            )
            self._exam_time_frame.grid_remove()
            self._time_err_lbl.grid_remove()
            self._start_btn.configure(text="▶  Bắt đầu")

    def _get_effective_mode(self) -> Optional[QuizMode]:
        if self._selected_info is None:
            return None
        if self._selected_info.detected_mode is not None:
            return self._selected_info.detected_mode
        return (
            QuizMode.MULTIPLE_CHOICE
            if self._mode_seg.get() == "Trắc nghiệm"
            else QuizMode.ESSAY
        )

    def _on_mode_override_change(self, _value: str):
        self._sync_choice_shuffle_state()
        if not self._checked_files:
            self._clear_multi_btn.grid_remove()
        self._refresh_limit_bounds(reset_to_all=True)

    def _sync_choice_shuffle_state(self):
        mode = self._get_effective_mode()
        if mode == QuizMode.ESSAY:
            self._shuffle_choices_var.set(False)
            self._shuffle_choices_switch.configure(state="disabled")
        else:
            self._shuffle_choices_switch.configure(state="normal")

    def _set_start_btn_disabled(self):
        self._start_btn.configure(
            state="disabled",
            fg_color=T.BTN_DISABLED,
            hover_color=T.BTN_DISABLED,
            text_color=T.BTN_DISABLED_TEXT,
            border_color=T.BTN_DISABLED_BORDER,
        )

    def _set_start_btn_active(self):
        self._start_btn.configure(
            state="normal",
            fg_color=T.BTN_PRIMARY,
            hover_color=T.BTN_PRIMARY_HOVER,
            text_color=T.BTN_PRIMARY_TEXT,
            border_color=T.BTN_PRIMARY,
        )

    def _on_start_click(self, exam_mode_override: Optional[bool] = None):
        if self._selected_info is None:
            return
        checked_paths = [p for p in self._checked_files.values() if p.is_file()]
        if not checked_paths and self._selected_file is None and self._pasted_markdown is None:
            return

        if self._limit_var.get() == _CUSTOM_LIMIT_LABEL:
            max_questions, err = parse_question_limit(
                self._custom_limit_var.get(), allow_empty=False
            )
            if err is not None:
                self._limit_err_lbl.configure(text=err)
                self._limit_err_lbl.grid()
                self._custom_limit_entry.focus()
                return
        else:
            max_questions = _LIMIT_CHOICES.get(self._limit_var.get(), MAX_QUESTIONS)

        is_exam_mode = (
            exam_mode_override
            if exam_mode_override is not None
            else (self._exam_mode_seg.get() == "Kiểm tra")
        )

        time_limit_minutes: Optional[int] = None
        if is_exam_mode:
            if self._time_var.get() == _CUSTOM_TIME_LABEL:
                time_limit_minutes, t_err = parse_time_limit(
                    self._custom_time_var.get(), allow_empty=False
                )
                if t_err is not None:
                    self._exam_mode_seg.set("Kiểm tra")
                    self._on_exam_mode_change("Kiểm tra")
                    self._time_err_lbl.configure(text=t_err)
                    self._time_err_lbl.grid()
                    self._custom_time_entry.focus()
                    return
            else:
                time_limit_minutes = _TIME_LIMIT_CHOICES.get(self._time_var.get())

        self._limit_err_lbl.grid_remove()
        self._time_err_lbl.grid_remove()
        if len(checked_paths) > 1:
            req = QuizStartRequest(
                file_path=None,
                file_paths=checked_paths,
                raw_markdown=None,
                title=self._selected_info.title,
                mode=self._get_effective_mode(),
                shuffle=self._shuffle_var.get(),
                shuffle_choices=self._shuffle_choices_var.get(),
                max_questions=max_questions,
                exam_mode=is_exam_mode,
                time_limit_minutes=time_limit_minutes,
            )
        else:
            single_path = checked_paths[0] if checked_paths else self._selected_file
            req = QuizStartRequest(
                file_path=single_path,
                file_paths=[single_path] if single_path is not None else None,
                raw_markdown=self._pasted_markdown,
                title=self._selected_info.title or self._pasted_title,
                mode=self._get_effective_mode(),
                shuffle=self._shuffle_var.get(),
                shuffle_choices=self._shuffle_choices_var.get(),
                max_questions=max_questions,
                exam_mode=is_exam_mode,
                time_limit_minutes=time_limit_minutes,
            )
        self._on_start(req)
