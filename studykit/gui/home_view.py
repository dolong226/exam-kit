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
    rename_entry,
    save_markdown_to_folder,
    scan_workspace,
)
from . import theme as T
from .widgets import AppButton

_LIMIT_CHOICES = {
    "Tất cả": None,
    "10 câu": 10,
    "20 câu": 20,
    "30 câu": 30,
    "50 câu": 50,
}

SAMPLE_MC_MARKDOWN = """# Đề Trắc Nghiệm Mẫu

**Câu 1.** Giao thức nào đảm bảo truyền dữ liệu tin cậy ở tầng giao vận?

A. UDP
B. TCP
C. IP
D. ICMP

**Đáp án: B**
*Giải thích: TCP cung cấp cơ chế bắt tay 3 bước, đánh số thứ tự gói tin và truyền lại khi mất gói.*

---

**Câu 2.** Cổng (port) mặc định của giao thức HTTPS là gì?

A. 21
B. 53
C. 80
D. 443

**Đáp án: D**
*Giải thích: HTTP dùng port 80, còn HTTPS (HTTP over TLS) dùng port 443.*
"""

SAMPLE_ESSAY_MARKDOWN = """# Đề Tự Luận Mẫu

## Câu 1. So sánh ngắn gọn giữa giao thức TCP và UDP.

TCP là giao thức hướng kết nối, đảm bảo truyền tin cậy và đúng thứ tự nhưng có độ trễ cao hơn.
UDP là giao thức không kết nối, tốc độ nhanh, độ trễ thấp nhưng không đảm bảo gói tin đến đích.

*Giải thích: Cần nêu rõ tính hướng kết nối, độ tin cậy và đánh đổi về tốc độ.*

## Câu 2. Hệ thống DNS có vai trò gì trên Internet?

DNS (Domain Name System) phân giải tên miền dễ đọc (như example.com) thành địa chỉ IP để máy tính có thể định tuyến và kết nối tới máy chủ đích.
"""


@dataclass
class QuizStartRequest:
    """Thông tin cấu hình để bắt đầu một phiên làm bài."""

    file_path: Optional[Path] = None
    raw_markdown: Optional[str] = None
    title: str = "Đề Markdown"
    mode: Optional[QuizMode] = None
    shuffle: bool = False
    shuffle_choices: bool = False
    max_questions: Optional[int] = MAX_QUESTIONS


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
        self._search_var = ctk.StringVar(value="")

        # Cache metadata file theo (mtime_ns, size) để duyệt thư mục mượt mà
        self._info_cache: Dict[str, Tuple[int, int, Optional[TestBankInfo], Optional[str]]] = {}

        # Trạng thái đề đang chọn
        self._selected_file: Optional[Path] = None
        self._pasted_markdown: Optional[str] = None
        self._pasted_title: str = "Đề dán trực tiếp"
        self._selected_info: Optional[TestBankInfo] = None
        self._selected_error: Optional[str] = None

        self._build_ui()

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
        header = ctk.CTkFrame(self, fg_color=T.BG_HEADER, corner_radius=0, height=58)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(2, weight=1)
        header.grid_propagate(False)

        # Brand
        ctk.CTkLabel(
            header, text="●",
            font=(T.FONT_FAMILY, 13), text_color=T.BTN_PRIMARY,
        ).grid(row=0, column=0, padx=(20, 8), pady=16)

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
        toolbar.columnconfigure(4, weight=1)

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

        AppButton(
            toolbar,
            text="📋  Dán MD",
            command=self._open_paste_dialog,
            style="secondary",
            width=102,
            height=34,
            font=T.FONT_SMALL_BOLD,
        ).grid(row=0, column=2, padx=(0, 8), pady=10)

        AppButton(
            toolbar,
            text="✨  File mẫu",
            command=self._create_sample_in_current_folder,
            style="neutral",
            width=96,
            height=34,
            font=T.FONT_SMALL,
        ).grid(row=0, column=3, padx=(0, 8), pady=10)

        # Nút tiện ích bên phải toolbar
        right_tools = ctk.CTkFrame(toolbar, fg_color="transparent")
        right_tools.grid(row=0, column=5, padx=(0, 14), pady=10, sticky="e")

        self._up_btn = ctk.CTkButton(
            right_tools,
            text="⬆  Lên",
            command=self._go_up_folder,
            fg_color="transparent",
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_SECONDARY,
            font=T.FONT_SMALL_BOLD,
            width=66,
            height=28,
            corner_radius=6,
        )
        self._up_btn.grid(row=0, column=0, padx=(0, 4))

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
        ).grid(row=0, column=1)

        # ── Thanh Breadcrumb vị trí thư mục đang chọn ──
        self._breadcrumb_bar = ctk.CTkFrame(panel, fg_color=T.BG_BREADCRUMB, corner_radius=0, height=34)
        self._breadcrumb_bar.grid(row=1, column=0, sticky="ew")
        self._breadcrumb_bar.grid_propagate(False)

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
        panel.rowconfigure(10, weight=1)

        ctk.CTkLabel(
            panel, text="CẤU HÌNH",
            font=(T.FONT_FAMILY, 11, "bold"),
            text_color=T.TEXT_MUTED,
        ).grid(row=0, column=0, padx=16, pady=(20, 12), sticky="w")

        ctk.CTkLabel(
            panel, text="BÀI ĐANG CHỌN",
            font=(T.FONT_FAMILY, 10, "bold"),
            text_color=T.TEXT_MUTED,
        ).grid(row=1, column=0, padx=16, pady=(0, 6), sticky="w")

        # Card bài đang chọn
        self._selected_card = ctk.CTkFrame(
            panel, fg_color=T.BG_CARD, corner_radius=10,
            border_width=1, border_color=T.BORDER_SUBTLE,
        )
        self._selected_card.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 14))
        self._selected_card.columnconfigure(0, weight=1)

        self._selected_title_lbl = ctk.CTkLabel(
            self._selected_card, text="— Chưa chọn đề —",
            font=T.FONT_BODY_BOLD, text_color=T.TEXT_MUTED,
            wraplength=225, justify="left", anchor="w",
        )
        self._selected_title_lbl.grid(row=0, column=0, padx=12, pady=(12, 2), sticky="w")

        self._selected_sub_lbl = ctk.CTkLabel(
            self._selected_card, text="Chọn 1 file .md trong Explorer để bắt đầu",
            font=T.FONT_SMALL, text_color=T.TEXT_MUTED,
            wraplength=225, justify="left", anchor="w",
        )
        self._selected_sub_lbl.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        self._mode_chip = ctk.CTkLabel(
            self._selected_card, text="",
            font=(T.FONT_FAMILY, 10, "bold"),
            text_color=T.BTN_PRIMARY_TEXT,
            fg_color="transparent", corner_radius=4,
        )
        self._mode_chip.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="w")

        self._error_lbl = ctk.CTkLabel(
            self._selected_card, text="",
            font=T.FONT_SMALL, text_color=T.TEXT_ERROR,
            wraplength=225, justify="left", anchor="w",
        )
        self._error_lbl.grid(row=3, column=0, padx=12, pady=(0, 10), sticky="w")
        self._error_lbl.grid_remove()

        # Chọn chế độ (khi đề hỗn hợp)
        self._mode_picker_frame = ctk.CTkFrame(panel, fg_color="transparent")
        self._mode_picker_frame.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 12))
        self._mode_picker_frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self._mode_picker_frame, text="CHẾ ĐỘ LÀM BÀI",
            font=(T.FONT_FAMILY, 10, "bold"),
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
            panel, text="TÙY CHỌN",
            font=(T.FONT_FAMILY, 10, "bold"),
            text_color=T.TEXT_MUTED,
        ).grid(row=4, column=0, padx=16, pady=(0, 8), sticky="w")

        self._shuffle_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(
            panel,
            text="Xáo trộn câu hỏi",
            variable=self._shuffle_var,
            font=T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            fg_color=T.BG_SWITCH_TRACK,
            progress_color=T.BTN_PRIMARY,
            button_color=("#ffffff", "#ffffff"),
            button_hover_color=("#f0f0f0", "#dddddd"),
        ).grid(row=5, column=0, padx=16, pady=(0, 10), sticky="w")

        self._shuffle_choices_var = ctk.BooleanVar(value=False)
        self._shuffle_choices_switch = ctk.CTkSwitch(
            panel,
            text="Xáo trộn đáp án",
            variable=self._shuffle_choices_var,
            font=T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            fg_color=T.BG_SWITCH_TRACK,
            progress_color=T.BTN_PRIMARY,
            button_color=("#ffffff", "#ffffff"),
            button_hover_color=("#f0f0f0", "#dddddd"),
        )
        self._shuffle_choices_switch.grid(row=6, column=0, padx=16, pady=(0, 14), sticky="w")

        limit_row = ctk.CTkFrame(panel, fg_color="transparent")
        limit_row.grid(row=7, column=0, sticky="ew", padx=16, pady=(0, 12))
        limit_row.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            limit_row, text="Số lượng câu:",
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY,
        ).grid(row=0, column=0, padx=(0, 10), sticky="w")

        self._limit_var = ctk.StringVar(value="50 câu")
        self._limit_menu = ctk.CTkOptionMenu(
            limit_row,
            variable=self._limit_var,
            values=list(_LIMIT_CHOICES.keys()),
            fg_color=T.BG_CARD,
            button_color=T.BTN_NEUTRAL,
            button_hover_color=T.BG_HOVER,
            dropdown_fg_color=T.BG_SECONDARY,
            dropdown_hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            dropdown_text_color=T.TEXT_PRIMARY,
            font=T.FONT_SMALL,
            width=110,
            height=30,
        )
        self._limit_menu.grid(row=0, column=1, sticky="e")

        # Spacer
        ctk.CTkFrame(panel, fg_color="transparent", height=1).grid(row=10, column=0)

        # Nút Bắt đầu
        self._start_btn = ctk.CTkButton(
            panel,
            text="▶  Bắt đầu",
            command=self._on_start_click,
            font=T.FONT_BODY_BOLD,
            fg_color=T.BTN_DISABLED,
            hover_color=T.BTN_DISABLED,
            text_color=T.BTN_DISABLED_TEXT,
            corner_radius=10,
            height=50,
            border_width=1,
            border_color=T.BTN_DISABLED_BORDER,
            state="disabled",
        )
        self._start_btn.grid(row=11, column=0, padx=12, pady=16, sticky="ew")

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
            text="Double-click thư mục để mở · Double-click file .md để làm đề ngay",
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

    def _refresh_tree(self):
        if not self._current_folder.exists() or not _is_inside(self._current_folder, self._workspace_root):
            self._current_folder = self._workspace_root
        self._tree_nodes = scan_workspace(self._workspace_root)
        self._update_up_button_state()
        self._render_breadcrumb()
        self._render_tree()

    def _update_up_button_state(self):
        at_root = self._current_folder.resolve() == self._workspace_root
        if at_root:
            self._up_btn.configure(state="disabled", text_color=T.BTN_DISABLED_TEXT)
        else:
            self._up_btn.configure(state="normal", text_color=T.TEXT_PRIMARY)

    def _render_breadcrumb(self):
        for w in self._breadcrumb_bar.winfo_children():
            w.destroy()

        ctk.CTkLabel(
            self._breadcrumb_bar,
            text="Vị trí:",
            font=(T.FONT_FAMILY, 11),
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

    def _open_folder(self, folder: Path):
        target = folder.resolve()
        if not target.is_dir() or not _is_inside(target, self._workspace_root):
            target = self._workspace_root
        self._current_folder = target
        self._selected_folder = None
        if self._search_var.get().strip():
            self._search_var.set("")
            return
        self._update_up_button_state()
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

        query = self._search_var.get().strip()
        if query:
            self._clear_search_btn.grid()
            nodes = self._search_flat_nodes(self._tree_nodes, query)
        else:
            self._clear_search_btn.grid_remove()
            nodes = self._get_current_folder_nodes()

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

        icon = ctk.CTkLabel(
            row,
            text="📁",
            font=(T.FONT_FAMILY, 14),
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
            font=(T.FONT_FAMILY, 10),
            text_color=T.TEXT_SECONDARY,
            fg_color=T.BTN_NEUTRAL,
            corner_radius=4,
        )
        count_lbl.grid(row=0, column=2, padx=(0, 6), pady=8, sticky="w")

        # Nút thao tác nhanh trên dòng thư mục
        actions = ctk.CTkFrame(row, fg_color="transparent")
        actions.grid(row=0, column=3, padx=(4, 8), pady=4, sticky="e")

        self._mini_icon_btn(
            actions, "+📁", lambda p=node.path: self._open_create_folder_dialog(p),
            hover=T.BG_HOVER, text_color=("#2d5db5", "#88a8e0"), width=32,
        ).pack(side="left", padx=1)

        self._mini_icon_btn(
            actions, "📄+", lambda p=node.path: self._pick_and_import_files(p),
            hover=T.BTN_CHOICE_CORRECT, text_color=T.TEXT_SUCCESS, width=32,
        ).pack(side="left", padx=1)

        self._mini_icon_btn(
            actions, "✏", lambda p=node.path: self._open_rename_dialog(p),
            hover=T.BG_HOVER, text_color=T.TEXT_SECONDARY, width=26,
        ).pack(side="left", padx=1)

        self._mini_icon_btn(
            actions, "🗑", lambda p=node.path: self._confirm_delete(p),
            hover=T.BTN_CHOICE_WRONG, text_color=T.TEXT_ERROR, width=26,
        ).pack(side="left", padx=1)

        def _click(e=None, p=node.path):
            self._highlight_folder_row(p)

        def _double_click(e=None, p=node.path):
            self._open_folder(p)

        for widget in (row, icon, name_lbl, count_lbl):
            widget.bind("<Button-1>", _click)
            widget.bind("<Double-Button-1>", _double_click)

    def _highlight_folder_row(self, folder_path: Path):
        self._selected_folder = folder_path.resolve()
        target_key = _path_key(self._selected_folder)
        for k, row in self._folder_rows.items():
            if row.winfo_exists():
                active = k == target_key
                row.configure(
                    fg_color=T.BG_ROW_SELECTED if active else T.BG_FOLDER_ROW,
                    border_color=T.BTN_PRIMARY if active else T.BORDER_SUBTLE,
                )

    def _highlight_file_row(self, file_path: Optional[Path]):
        target_key = _path_key(file_path) if file_path is not None else ""
        for k, row in self._file_rows.items():
            if row.winfo_exists():
                active = bool(target_key) and (k == target_key)
                row.configure(
                    fg_color=T.BG_ROW_SELECTED if active else T.BG_ROW,
                    border_color=T.BTN_PRIMARY if active else T.BORDER_SUBTLE,
                )

    def _render_file_row(self, node: WorkspaceNode, show_location: bool = False):
        key = _path_key(node.path)
        is_selected = (
            self._pasted_markdown is None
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

        icon = ctk.CTkLabel(
            row,
            text="📄",
            font=(T.FONT_FAMILY, 13),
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
            font=T.FONT_BODY_BOLD if is_selected else T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            anchor="w",
        )
        name_lbl.grid(row=0, column=1, columnspan=2, padx=(0, 8), pady=8, sticky="w")

        # Badge số câu + loại đề
        meta_wrap = ctk.CTkFrame(row, fg_color="transparent")
        meta_wrap.grid(row=0, column=3, padx=(0, 6), pady=6, sticky="e")

        if meta_text:
            cnt_lbl = ctk.CTkLabel(
                meta_wrap,
                text=meta_text,
                font=(T.FONT_FAMILY, 11),
                text_color=T.TEXT_MUTED,
            )
            cnt_lbl.pack(side="left", padx=(0, 6))
        else:
            cnt_lbl = None

        badge_lbl = ctk.CTkLabel(
            meta_wrap,
            text=f" {short_badge} ",
            font=(T.FONT_FAMILY, 10, "bold"),
            text_color=badge_fg,
            fg_color=badge_bg,
            corner_radius=4,
        )
        badge_lbl.pack(side="left")

        # Nút thao tác nhanh trên dòng file
        actions = ctk.CTkFrame(row, fg_color="transparent")
        actions.grid(row=0, column=4, padx=(2, 8), pady=4, sticky="e")

        self._mini_icon_btn(
            actions, "↗", lambda p=node.path: self._open_move_dialog(p),
            hover=T.BG_HOVER, text_color=T.TEXT_SECONDARY, width=26,
        ).pack(side="left", padx=1)

        self._mini_icon_btn(
            actions, "✏", lambda p=node.path: self._open_rename_dialog(p),
            hover=T.BG_HOVER, text_color=T.TEXT_SECONDARY, width=26,
        ).pack(side="left", padx=1)

        self._mini_icon_btn(
            actions, "🗑", lambda p=node.path: self._confirm_delete(p),
            hover=T.BTN_CHOICE_WRONG, text_color=T.TEXT_ERROR, width=26,
        ).pack(side="left", padx=1)

        def _click(e=None, p=node.path):
            self._select_file(p)

        def _double_click(e=None, p=node.path):
            self._select_file(p)
            if self._selected_info is not None:
                self._on_start_click()

        clickable = [row, icon, name_lbl, meta_wrap, badge_lbl]
        if cnt_lbl is not None:
            clickable.append(cnt_lbl)
        for widget in clickable:
            widget.bind("<Button-1>", _click)
            widget.bind("<Double-Button-1>", _double_click)

    def _mini_icon_btn(
        self,
        parent,
        text: str,
        command: Callable,
        hover: str,
        text_color: str,
        width: int = 26,
    ) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent,
            text=text,
            command=command,
            fg_color="transparent",
            hover_color=hover,
            text_color=text_color,
            font=(T.FONT_FAMILY, 11),
            width=width,
            height=24,
            corner_radius=5,
        )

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
            if was_current:
                self._current_folder = new_path
            if was_sel_folder:
                self._selected_folder = new_path
            if was_selected:
                self._selected_file = new_path
                self._inspect_and_apply_file(new_path)
            self._refresh_tree()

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

        ctk.CTkOptionMenu(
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
            self._current_folder = target_dir.resolve()
            self._selected_folder = None
            self._refresh_tree()
            if was_selected:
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

        if info.total_count > MAX_QUESTIONS:
            self._limit_var.set("50 câu")
        else:
            self._limit_var.set("Tất cả")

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
        self._selected_title_lbl.configure(text="— Chưa chọn đề —", text_color=T.TEXT_MUTED)
        self._selected_sub_lbl.configure(
            text="Chọn 1 file .md trong Explorer để bắt đầu", text_color=T.TEXT_MUTED
        )
        self._mode_chip.configure(text="", fg_color="transparent")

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

    def _on_start_click(self):
        if self._selected_info is None:
            return
        if self._selected_file is None and self._pasted_markdown is None:
            return

        req = QuizStartRequest(
            file_path=self._selected_file,
            raw_markdown=self._pasted_markdown,
            title=self._selected_info.title or self._pasted_title,
            mode=self._get_effective_mode(),
            shuffle=self._shuffle_var.get(),
            shuffle_choices=self._shuffle_choices_var.get(),
            max_questions=_LIMIT_CHOICES.get(self._limit_var.get(), MAX_QUESTIONS),
        )
        self._on_start(req)
