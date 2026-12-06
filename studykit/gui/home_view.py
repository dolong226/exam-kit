"""
HomeView — Màn hình Thư viện đề (File Explorer + Cấu hình làm bài) viết bằng PySide6.
Giữ nguyên toàn bộ nghiệp vụ: quản lý thư mục, nhập/dán Markdown, sắp xếp, tìm kiếm,
gộp nhiều bộ đề bằng checkbox, double-click làm ngay, menu chuột phải.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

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
from .widgets import (
    Badge,
    Card,
    Divider,
    PrimaryButton,
    SecondaryButton,
    Segmented,
    Switch,
    ThemedComboBox,
    repolish,
)

_SORT_OPTIONS = {
    "Cũ nhất": "mtime_asc",
    "Mới nhất": "mtime_desc",
    "Tên (A → Z)": "name_asc",
    "Tên (Z → A)": "name_desc",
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
    """Parse số lượng câu hỏi người dùng nhập ở chế độ Tùy chỉnh."""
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
    """Parse thời gian làm bài (phút) người dùng nhập ở chế độ Tùy chỉnh."""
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


def _mode_badge_meta(info: TestBankInfo) -> Tuple[str, str, str]:
    """Trả về (short_label, full_label, badge_variant)."""
    if info.mc_count > 0 and info.essay_count > 0:
        return "TN+TL", "HỖN HỢP", "ok"
    if info.essay_count > 0:
        return "TL", "TỰ LUẬN", "warn"
    return "TN", "TRẮC NGHIỆM", "primary"


class _ExplorerRow(QFrame):
    """Một dòng 48px trong danh sách Explorer (thư mục hoặc file đề)."""

    clicked = Signal(object)
    double_clicked = Signal()
    right_clicked = Signal(object)

    def __init__(self, is_last: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("ExplorerRow")
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", "false")
        if is_last:
            self.setProperty("last", "true")

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        repolish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(event.modifiers())
        elif event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(event.globalPosition().toPoint())
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


class HomeView(QWidget):
    def __init__(
        self,
        on_start: Callable[[QuizStartRequest], None],
        initial_file: Optional[Path] = None,
        workspace_root: Optional[Path] = None,
        theme_mode: str = "light",
        on_theme_change: Optional[Callable[[str], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("MainPage")
        self._on_start = on_start
        self._theme_mode = theme_mode
        self._on_theme_change = on_theme_change
        self._workspace_root: Path = (workspace_root or get_workspace_root()).resolve()
        self._workspace_root.mkdir(parents=True, exist_ok=True)

        # Trạng thái Explorer
        self._current_folder: Path = self._workspace_root
        self._selected_folder: Optional[Path] = None
        self._tree_nodes: List[WorkspaceNode] = []
        self._folder_rows: Dict[str, _ExplorerRow] = {}
        self._file_rows: Dict[str, _ExplorerRow] = {}
        self._folder_icons: List[QLabel] = []
        self._file_icons: List[QLabel] = []
        self._highlighted_folder_key: Optional[str] = None
        self._highlighted_file_keys: set[str] = set()
        self._sort_mode: str = T.load_sort_mode()

        # Cache metadata file
        self._info_cache: Dict[str, Tuple[int, int, Optional[TestBankInfo], Optional[str]]] = {}

        # Trạng thái đề đang chọn
        self._selected_file: Optional[Path] = None
        self._checked_files: Dict[str, Path] = {}
        self._file_checkboxes: Dict[str, QCheckBox] = {}
        self._pasted_markdown: Optional[str] = None
        self._pasted_title: str = "Đề dán trực tiếp"
        self._selected_info: Optional[TestBankInfo] = None
        self._selected_error: Optional[str] = None

        self._build_ui()
        self._bind_shortcuts()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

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

    def _bind_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self._search_input.setFocus())
        QShortcut(QKeySequence("F5"), self, activated=self._hard_refresh)

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())
        root.addWidget(self._build_body(), 1)
        root.addWidget(self._build_footer())

    def _build_header(self) -> QWidget:
        header = QFrame(self)
        header.setObjectName("HeaderBar")
        header.setFixedHeight(68)
        lay = QHBoxLayout(header)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        # Brand logo (uses app icon) + title
        self._logo_icon_lbl = QLabel(header)
        self._logo_icon_lbl.setFixedSize(36, 36)
        self._logo_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_file = T.resource_path("assets/examkit.ico")
        if icon_file.is_file():
            from PySide6.QtCore import QSize
            from PySide6.QtGui import QIcon
            pm = QIcon(str(icon_file)).pixmap(QSize(36, 36))
            self._logo_icon_lbl.setPixmap(pm)
        else:
            self._logo_icon_lbl.setPixmap(T.svg_pixmap("check", str(T.get_tokens()["primary"]), size=24))
        lay.addWidget(self._logo_icon_lbl)

        brand = QLabel("Exam Kit", header)
        brand.setObjectName("BrandTitle")
        lay.addWidget(brand)

        lay.addStretch(1)

        # Search box (~420px)
        self._search_box = QFrame(header)
        self._search_box.setObjectName("SearchBox")
        self._search_box.setFixedHeight(42)
        self._search_box.setMinimumWidth(260)
        self._search_box.setMaximumWidth(420)
        self._search_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._search_box.setProperty("focused", "false")

        s_lay = QHBoxLayout(self._search_box)
        s_lay.setContentsMargins(12, 0, 8, 0)
        s_lay.setSpacing(8)

        self._search_icon_lbl = QLabel(self._search_box)
        self._search_icon_lbl.setFixedSize(16, 16)
        s_lay.addWidget(self._search_icon_lbl)

        self._search_input = QLineEdit(self._search_box)
        self._search_input.setObjectName("SearchInput")
        self._search_input.setPlaceholderText("Tìm bộ đề...")
        self._search_input.textChanged.connect(self._on_search_changed)
        self._search_input.installEventFilter(self)
        s_lay.addWidget(self._search_input, 1)

        self._clear_search_btn = QPushButton(self._search_box)
        self._clear_search_btn.setObjectName("IconMiniBtn")
        self._clear_search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_search_btn.setToolTip("Xóa tìm kiếm")
        self._clear_search_btn.clicked.connect(lambda: self._search_input.clear())
        self._clear_search_btn.hide()
        s_lay.addWidget(self._clear_search_btn)

        lay.addWidget(self._search_box, 2)
        lay.addStretch(1)

        # Theme button + Format guide button
        self._theme_btn = SecondaryButton(
            "",
            parent=header,
            icon_name="moon" if self._theme_mode == "light" else "sun",
            icon_only=True,
        )
        self._theme_btn.setToolTip("Đổi chế độ Sáng / Tối")
        self._theme_btn.clicked.connect(self._toggle_theme)
        lay.addWidget(self._theme_btn)

        self._guide_btn = SecondaryButton(
            "Định dạng mẫu",
            parent=header,
            icon_name="help-circle",
            compact=True,
        )
        self._guide_btn.setMinimumHeight(40)
        self._guide_btn.clicked.connect(self._open_format_guide)
        lay.addWidget(self._guide_btn)

        self._sync_header_icons()
        return header

    def eventFilter(self, obj, event) -> bool:
        if obj is getattr(self, "_search_input", None):
            et = event.type()
            if et == event.Type.FocusIn:
                self._search_box.setProperty("focused", "true")
                repolish(self._search_box)
            elif et == event.Type.FocusOut:
                self._search_box.setProperty("focused", "false")
                repolish(self._search_box)
        return super().eventFilter(obj, event)

    def _sync_header_icons(self) -> None:
        t = T.get_tokens()
        muted = str(t["muted"])
        self._search_icon_lbl.setPixmap(T.svg_pixmap("search", muted, size=16))
        self._clear_search_btn.setIcon(T.svg_icon("x", muted))
        self._theme_btn.set_icon_name("moon" if self._theme_mode == "light" else "sun")
        self._guide_btn.refresh_theme()

    def _toggle_theme(self) -> None:
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self._theme_mode = next_mode
        if self._on_theme_change is not None:
            self._on_theme_change(next_mode)
        else:
            T.save_theme_mode(next_mode)
            app = QGuiApplication.instance()
            if app is not None:
                T.apply_theme(app, next_mode)  # type: ignore[arg-type]

    def on_theme_changed(self, mode: str) -> None:
        self._theme_mode = mode
        self._sync_header_icons()
        for btn in (self._import_btn, self._new_folder_btn, self._refresh_btn, self._start_btn):
            btn.refresh_theme()
        self._explorer_card.refresh_theme()
        self._config_card.refresh_theme()
        self._selected_card.refresh_theme()
        self._banner_card.refresh_theme()
        self._sync_row_icons()
        self._render_breadcrumb()

    def _build_body(self) -> QWidget:
        body = QWidget(self)
        lay = QHBoxLayout(body)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(24)

        lay.addWidget(self._build_explorer_panel(), 1)
        lay.addWidget(self._build_config_panel(), 0)
        return body

    # ── Left Column: Explorer ─────────────────────────────────────────────────

    def _build_explorer_panel(self) -> QWidget:
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        # Toolbar row
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        self._import_btn = PrimaryButton("Nhập file .md", parent=panel, icon_name="upload")
        self._import_btn.clicked.connect(lambda: self._pick_and_import_files(self._current_folder))
        toolbar.addWidget(self._import_btn)

        self._new_folder_btn = SecondaryButton("Thư mục mới", parent=panel, icon_name="folder-plus")
        self._new_folder_btn.clicked.connect(lambda: self._open_create_folder_dialog(self._current_folder))
        toolbar.addWidget(self._new_folder_btn)

        toolbar.addStretch(1)

        self._sort_combo = ThemedComboBox(panel, leading_icon="list-filter")
        self._sort_combo.setMinimumWidth(164)
        self._sort_combo.setFixedHeight(40)
        self._sort_combo.setStyleSheet("QComboBox { padding-left: 34px; }")
        self._sort_combo.addItems(list(_SORT_OPTIONS.keys()))
        default_label = _SORT_KEY_TO_LABEL.get(self._sort_mode, "Cũ nhất")
        self._sort_combo.setCurrentText(default_label)
        self._sort_combo.currentTextChanged.connect(self._on_sort_change)
        toolbar.addWidget(self._sort_combo)

        self._refresh_btn = SecondaryButton("", parent=panel, icon_name="refresh-cw", icon_only=True)
        self._refresh_btn.setToolTip("Làm mới danh sách")
        self._refresh_btn.clicked.connect(self._hard_refresh)
        toolbar.addWidget(self._refresh_btn)

        lay.addLayout(toolbar)

        # Breadcrumb + Select All
        bc_row = QHBoxLayout()
        bc_row.setContentsMargins(2, 0, 4, 0)
        bc_row.setSpacing(6)

        self._breadcrumb_wrap = QWidget(panel)
        self._breadcrumb_lay = QHBoxLayout(self._breadcrumb_wrap)
        self._breadcrumb_lay.setContentsMargins(0, 0, 0, 0)
        self._breadcrumb_lay.setSpacing(4)
        bc_row.addWidget(self._breadcrumb_wrap, 1)

        self._select_all_chk = QCheckBox("Chọn tất cả", panel)
        self._select_all_chk.setCursor(Qt.CursorShape.PointingHandCursor)
        self._select_all_chk.clicked.connect(self._toggle_select_all_visible)
        bc_row.addWidget(self._select_all_chk, 0, Qt.AlignmentFlag.AlignRight)

        lay.addLayout(bc_row)

        # Banner (external file / pasted markdown)
        self._banner_card = Card(panel, variant="banner", shadow=False)
        b_lay = QHBoxLayout(self._banner_card)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(10)
        self._banner_lbl = QLabel("", self._banner_card)
        self._banner_lbl.setObjectName("BodyLabel")
        self._banner_lbl.setStyleSheet("font-weight: 600;")
        b_lay.addWidget(self._banner_lbl, 1)
        self._banner_action_btn = SecondaryButton("Lưu vào thư mục", parent=self._banner_card, icon_name="save", compact=True)
        self._banner_action_btn.clicked.connect(self._on_banner_action)
        self._banner_action_cb: Optional[Callable[[], None]] = None
        b_lay.addWidget(self._banner_action_btn)
        self._banner_card.hide()
        lay.addWidget(self._banner_card)

        # Explorer list inside a Card
        self._explorer_card = Card(panel, variant="default", shadow=True)
        card_lay = QVBoxLayout(self._explorer_card)
        card_lay.setContentsMargins(0, 4, 0, 4)
        card_lay.setSpacing(0)

        self._explorer_scroll = QScrollArea(self._explorer_card)
        self._explorer_scroll.setWidgetResizable(True)
        self._explorer_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._explorer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._explorer_list_host = QWidget()
        self._explorer_list_host.setObjectName("ScrollContent")
        self._explorer_list_lay = QVBoxLayout(self._explorer_list_host)
        self._explorer_list_lay.setContentsMargins(0, 0, 0, 0)
        self._explorer_list_lay.setSpacing(0)

        self._explorer_scroll.setWidget(self._explorer_list_host)
        card_lay.addWidget(self._explorer_scroll)

        lay.addWidget(self._explorer_card, 1)
        return panel

    # ── Right Column: Config Card (340px, bottom-aligned button) ──────────────

    def _build_config_panel(self) -> QWidget:
        self._config_card = Card(self, variant="default", shadow=True)
        self._config_card.setFixedWidth(340)
        self._config_card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        card_root = QVBoxLayout(self._config_card)
        card_root.setContentsMargins(18, 16, 18, 16)
        card_root.setSpacing(10)

        heading = QLabel("Cấu hình", self._config_card)
        heading.setObjectName("SectionHeading")
        card_root.addWidget(heading)

        # Scroll area holds config controls so BÀI ĐANG CHỌN & options never get squished
        scroll = QScrollArea(self._config_card)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        scroll_host = QWidget()
        scroll_host.setObjectName("ScrollContent")
        outer = QVBoxLayout(scroll_host)
        outer.setContentsMargins(0, 0, 2, 2)
        outer.setSpacing(8)

        # Selected testbank card (spacious & auto-expanding)
        self._selected_card = Card(scroll_host, variant="soft", shadow=False)
        self._selected_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        sel_lay = QVBoxLayout(self._selected_card)
        sel_lay.setContentsMargins(16, 14, 16, 14)
        sel_lay.setSpacing(7)

        sel_micro = QLabel("BÀI ĐANG CHỌN", self._selected_card)
        sel_micro.setObjectName("MicroLabel")
        sel_lay.addWidget(sel_micro)

        self._selected_title_lbl = QLabel("— Chưa chọn đề —", self._selected_card)
        self._selected_title_lbl.setObjectName("BodyLabel")
        self._selected_title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; padding: 2px 0;")
        self._selected_title_lbl.setWordWrap(True)
        self._selected_title_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        sel_lay.addWidget(self._selected_title_lbl)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self._selected_sub_lbl = QLabel("Chọn 1 file .md để bắt đầu", self._selected_card)
        self._selected_sub_lbl.setObjectName("MutedLabel")
        self._selected_sub_lbl.setWordWrap(True)
        meta_row.addWidget(self._selected_sub_lbl, 1)

        self._mode_chip = Badge("", variant="primary", parent=self._selected_card)
        self._mode_chip.hide()
        meta_row.addWidget(self._mode_chip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        sel_lay.addLayout(meta_row)

        self._clear_multi_btn = QPushButton("✕ Bỏ chọn nhiều bộ đề", self._selected_card)
        self._clear_multi_btn.setObjectName("LinkButton")
        self._clear_multi_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_multi_btn.clicked.connect(self._clear_checked_files)
        self._clear_multi_btn.hide()
        sel_lay.addWidget(self._clear_multi_btn, 0, Qt.AlignmentFlag.AlignLeft)

        self._error_lbl = QLabel("", self._selected_card)
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()
        sel_lay.addWidget(self._error_lbl)

        outer.addWidget(self._selected_card)

        # Mixed mode picker (chỉ hiện khi đề có cả TN và TL)
        self._mode_picker_wrap = QWidget(scroll_host)
        mp_lay = QVBoxLayout(self._mode_picker_wrap)
        mp_lay.setContentsMargins(0, 2, 0, 2)
        mp_lay.setSpacing(5)
        mp_lbl = QLabel("CHẾ ĐỘ LÀM BÀI", self._mode_picker_wrap)
        mp_lbl.setObjectName("MicroLabel")
        mp_lay.addWidget(mp_lbl)
        self._mode_seg = Segmented(
            ["Trắc nghiệm", "Tự luận"],
            default="Trắc nghiệm",
            on_change=self._on_mode_override_change,
            parent=self._mode_picker_wrap,
        )
        mp_lay.addWidget(self._mode_seg)
        self._mode_picker_wrap.hide()
        outer.addWidget(self._mode_picker_wrap)

        # Switches
        sw1_row = QHBoxLayout()
        sw1_lbl = QLabel("Xáo trộn câu hỏi", scroll_host)
        sw1_lbl.setObjectName("BodyLabel")
        sw1_row.addWidget(sw1_lbl, 1)
        self._shuffle_switch = Switch(scroll_host, checked=False)
        sw1_row.addWidget(self._shuffle_switch)
        outer.addLayout(sw1_row)

        sw2_row = QHBoxLayout()
        sw2_lbl = QLabel("Xáo trộn đáp án", scroll_host)
        sw2_lbl.setObjectName("BodyLabel")
        sw2_row.addWidget(sw2_lbl, 1)
        self._shuffle_choices_switch = Switch(scroll_host, checked=False)
        sw2_row.addWidget(self._shuffle_choices_switch)
        outer.addLayout(sw2_row)

        # Question count dropdown (compact)
        limit_row = QHBoxLayout()
        limit_row.setSpacing(10)
        limit_lbl = QLabel("Số lượng câu", scroll_host)
        limit_lbl.setObjectName("BodyLabel")
        limit_row.addWidget(limit_lbl, 1)

        self._limit_combo = ThemedComboBox(scroll_host)
        self._limit_combo.setFixedSize(128, 30)
        self._limit_combo.addItems([*list(_LIMIT_CHOICES.keys()), _CUSTOM_LIMIT_LABEL])
        self._limit_combo.setCurrentText("50 câu")
        self._limit_combo.currentTextChanged.connect(self._on_limit_menu_change)
        limit_row.addWidget(self._limit_combo)
        outer.addLayout(limit_row)

        # Custom question count row (compact)
        self._custom_limit_wrap = QWidget(scroll_host)
        cl_lay = QHBoxLayout(self._custom_limit_wrap)
        cl_lay.setContentsMargins(0, 0, 0, 0)
        cl_lay.setSpacing(8)
        cl_lbl = QLabel("Nhập số câu", self._custom_limit_wrap)
        cl_lbl.setObjectName("MutedLabel")
        cl_lay.addWidget(cl_lbl, 1)

        self._custom_limit_entry = QLineEdit(self._custom_limit_wrap)
        self._custom_limit_entry.setObjectName("TextInput")
        self._custom_limit_entry.setPlaceholderText("VD: 15")
        self._custom_limit_entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._custom_limit_entry.setFixedSize(72, 30)
        self._custom_limit_entry.textChanged.connect(self._on_limit_text_change)
        cl_lay.addWidget(self._custom_limit_entry)

        self._limit_total_lbl = QLabel("", self._custom_limit_wrap)
        self._limit_total_lbl.setObjectName("MutedLabel")
        cl_lay.addWidget(self._limit_total_lbl)
        self._custom_limit_wrap.hide()
        outer.addWidget(self._custom_limit_wrap)

        self._limit_err_lbl = QLabel("", scroll_host)
        self._limit_err_lbl.setObjectName("ErrorLabel")
        self._limit_err_lbl.setWordWrap(True)
        self._limit_err_lbl.hide()
        outer.addWidget(self._limit_err_lbl)

        # Exam mode segmented control
        em_lbl = QLabel("HÌNH THỨC", scroll_host)
        em_lbl.setObjectName("MicroLabel")
        outer.addWidget(em_lbl)

        self._exam_mode_seg = Segmented(
            ["Ôn tập", "Kiểm tra"],
            default="Ôn tập",
            on_change=self._on_exam_mode_change,
            parent=scroll_host,
        )
        outer.addWidget(self._exam_mode_seg)

        self._exam_mode_hint = QLabel(
            "Ẩn đáp án & điểm, chỉ hiển thị sau khi nộp",
            scroll_host,
        )
        self._exam_mode_hint.setObjectName("MutedLabel")
        self._exam_mode_hint.setWordWrap(True)
        self._exam_mode_hint.hide()
        outer.addWidget(self._exam_mode_hint)

        # Time limit (chỉ hiện khi chọn Kiểm tra, compact)
        self._exam_time_wrap = QWidget(scroll_host)
        et_lay = QVBoxLayout(self._exam_time_wrap)
        et_lay.setContentsMargins(0, 0, 0, 0)
        et_lay.setSpacing(6)

        t_row = QHBoxLayout()
        t_lbl = QLabel("Thời gian", self._exam_time_wrap)
        t_lbl.setObjectName("MutedLabel")
        t_row.addWidget(t_lbl, 1)

        self._time_combo = ThemedComboBox(self._exam_time_wrap)
        self._time_combo.setFixedSize(128, 30)
        self._time_combo.addItems([*list(_TIME_LIMIT_CHOICES.keys()), _CUSTOM_TIME_LABEL])
        self._time_combo.setCurrentText("Không giới hạn")
        self._time_combo.currentTextChanged.connect(self._on_time_menu_change)
        t_row.addWidget(self._time_combo)
        et_lay.addLayout(t_row)

        self._custom_time_wrap = QWidget(self._exam_time_wrap)
        ct_lay = QHBoxLayout(self._custom_time_wrap)
        ct_lay.setContentsMargins(0, 0, 0, 0)
        ct_lay.setSpacing(8)
        ct_lbl = QLabel("Nhập số phút", self._custom_time_wrap)
        ct_lbl.setObjectName("MutedLabel")
        ct_lay.addWidget(ct_lbl, 1)

        self._custom_time_entry = QLineEdit(self._custom_time_wrap)
        self._custom_time_entry.setObjectName("TextInput")
        self._custom_time_entry.setPlaceholderText("VD: 30")
        self._custom_time_entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._custom_time_entry.setFixedSize(72, 30)
        self._custom_time_entry.textChanged.connect(self._on_time_text_change)
        ct_lay.addWidget(self._custom_time_entry)

        ct_unit = QLabel("phút", self._custom_time_wrap)
        ct_unit.setObjectName("MutedLabel")
        ct_lay.addWidget(ct_unit)
        self._custom_time_wrap.hide()
        et_lay.addWidget(self._custom_time_wrap)

        self._time_err_lbl = QLabel("", self._exam_time_wrap)
        self._time_err_lbl.setObjectName("ErrorLabel")
        self._time_err_lbl.setWordWrap(True)
        self._time_err_lbl.hide()
        et_lay.addWidget(self._time_err_lbl)

        self._exam_time_wrap.hide()
        outer.addWidget(self._exam_time_wrap)

        outer.addStretch(1)
        scroll.setWidget(scroll_host)
        card_root.addWidget(scroll, 1)

        self._start_btn = PrimaryButton("Bắt đầu", parent=self._config_card, icon_name="play")
        self._start_btn.setEnabled(False)
        self._start_btn.clicked.connect(lambda: self._on_start_click())
        card_root.addWidget(self._start_btn)

        return self._config_card

    def _build_footer(self) -> QWidget:
        footer = QFrame(self)
        footer.setObjectName("FooterBar")
        footer.setFixedHeight(36)
        lay = QHBoxLayout(footer)
        lay.setContentsMargins(24, 0, 24, 0)
        lay.setSpacing(12)

        left = QLabel(f"Thư mục làm việc: {self._workspace_root}", footer)
        left.setObjectName("FooterText")
        lay.addWidget(left, 1)

        right = QLabel(
            "Tick nhiều ô để gộp bộ đề · Chuột phải để thao tác · Double-click để làm ngay",
            footer,
        )
        right.setObjectName("FooterText")
        lay.addWidget(right, 0, Qt.AlignmentFlag.AlignRight)
        return footer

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

    def _on_search_changed(self, text: str) -> None:
        self._clear_search_btn.setVisible(bool(text.strip()))
        self._render_tree()

    def _hard_refresh(self) -> None:
        self._info_cache.clear()
        self._refresh_tree()
        if self._selected_file and self._selected_file.is_file():
            self._inspect_and_apply_file(self._selected_file)

    def _on_sort_change(self, label: str) -> None:
        self._sort_mode = _SORT_OPTIONS.get(label, T.DEFAULT_SORT_MODE)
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

    def _refresh_tree(self) -> None:
        if not self._current_folder.exists() or not _is_inside(self._current_folder, self._workspace_root):
            self._current_folder = self._workspace_root
        self._tree_nodes = scan_workspace(self._workspace_root, sort_by=self._sort_mode)
        self._render_breadcrumb()
        self._render_tree()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_breadcrumb(self) -> None:
        self._clear_layout(self._breadcrumb_lay)
        t = T.get_tokens()
        muted = str(t["muted"])

        lbl = QLabel("Vị trí", self._breadcrumb_wrap)
        lbl.setObjectName("MutedLabel")
        self._breadcrumb_lay.addWidget(lbl)

        sep0 = QLabel(self._breadcrumb_wrap)
        sep0.setPixmap(T.svg_pixmap("chevron-right", muted, size=14))
        self._breadcrumb_lay.addWidget(sep0)

        root_active = self._current_folder.resolve() == self._workspace_root
        root_btn = QPushButton("Thư mục gốc", self._breadcrumb_wrap)
        root_btn.setObjectName("BreadcrumbBtn")
        root_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        root_btn.setProperty("active", "true" if root_active else "false")
        root_btn.clicked.connect(lambda: self._open_folder(self._workspace_root))
        self._breadcrumb_lay.addWidget(root_btn)

        if not root_active:
            try:
                rel_parts = self._current_folder.resolve().relative_to(self._workspace_root).parts
            except ValueError:
                rel_parts = ()

            acc = self._workspace_root
            for idx, part in enumerate(rel_parts):
                acc = acc / part
                is_last = idx == len(rel_parts) - 1
                sep = QLabel(self._breadcrumb_wrap)
                sep.setPixmap(T.svg_pixmap("chevron-right", muted, size=14))
                self._breadcrumb_lay.addWidget(sep)

                target = acc
                btn = QPushButton(part, self._breadcrumb_wrap)
                btn.setObjectName("BreadcrumbBtn")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setProperty("active", "true" if is_last else "false")
                btn.clicked.connect(lambda _=False, p=target: self._open_folder(p))
                self._breadcrumb_lay.addWidget(btn)

        self._breadcrumb_lay.addStretch(1)

    def _open_folder(self, folder: Path) -> None:
        target = folder.resolve()
        if not target.is_dir() or not _is_inside(target, self._workspace_root):
            target = self._workspace_root
        self._current_folder = target
        self._selected_folder = None
        if self._search_input.text().strip():
            self._search_input.clear()
            return
        self._render_breadcrumb()
        self._render_tree()

    def _go_up_folder(self) -> None:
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

        def _walk(items: List[WorkspaceNode]) -> None:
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

    def _render_tree(self) -> None:
        self._clear_layout(self._explorer_list_lay)
        self._folder_rows = {}
        self._file_rows = {}
        self._folder_icons = []
        self._file_icons = []
        self._highlighted_folder_key = None
        self._highlighted_file_keys = set()
        self._file_checkboxes = {}

        query = self._search_input.text().strip()
        if query:
            nodes = self._sort_display_nodes(self._search_flat_nodes(self._tree_nodes, query))
        else:
            nodes = self._sort_display_nodes(self._get_current_folder_nodes())

        if not nodes:
            at_root = self._current_folder.resolve() == self._workspace_root
            if query:
                empty_msg = f'Không tìm thấy kết quả nào khớp với "{query}".'
            elif at_root:
                empty_msg = (
                    "Thư mục làm việc đang trống.\n"
                    'Bấm "Thư mục mới" để tạo thư mục hoặc "Nhập file .md" để thêm đề.'
                )
            else:
                empty_msg = (
                    f'Thư mục "{self._current_folder.name}" đang trống.\n'
                    'Bấm "Nhập file .md" để thêm đề vào đây hoặc "Thư mục mới" để tạo thư mục con.'
                )

            empty_wrap = QWidget(self._explorer_list_host)
            e_lay = QVBoxLayout(empty_wrap)
            e_lay.setContentsMargins(24, 32, 24, 24)
            e_lay.setSpacing(14)

            msg_lbl = QLabel(empty_msg, empty_wrap)
            msg_lbl.setObjectName("MutedLabel")
            msg_lbl.setWordWrap(True)
            e_lay.addWidget(msg_lbl)

            if not query and not at_root:
                back_btn = SecondaryButton("Quay lại thư mục cha", parent=empty_wrap, icon_name="arrow-left", compact=True)
                back_btn.clicked.connect(self._go_up_folder)
                e_lay.addWidget(back_btn, 0, Qt.AlignmentFlag.AlignLeft)

            self._explorer_list_lay.addWidget(empty_wrap)
            self._explorer_list_lay.addStretch(1)
            self._sync_select_all_button()
            return

        is_search = bool(query)
        total = len(nodes)
        for idx, node in enumerate(nodes):
            is_last = idx == total - 1
            if node.is_dir:
                self._render_folder_row(node, show_location=is_search, is_last=is_last)
            else:
                self._render_file_row(node, show_location=is_search, is_last=is_last)

        self._explorer_list_lay.addStretch(1)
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

    def _render_folder_row(
        self,
        node: WorkspaceNode,
        show_location: bool = False,
        is_last: bool = False,
    ) -> None:
        key = _path_key(node.path)
        is_selected = self._selected_folder is not None and _path_key(self._selected_folder) == key
        t = T.get_tokens()

        row = _ExplorerRow(is_last=is_last, parent=self._explorer_list_host)
        row.set_selected(is_selected)
        self._folder_rows[key] = row
        if is_selected:
            self._highlighted_folder_key = key

        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 0, 18, 0)
        lay.setSpacing(12)

        # Spacer matching checkbox column width so folder icon aligns nicely
        lay.addSpacing(26)

        icon_box = QFrame(row)
        icon_box.setObjectName("FolderIconBox")
        icon_box.setFixedSize(30, 30)
        ib_lay = QHBoxLayout(icon_box)
        ib_lay.setContentsMargins(0, 0, 0, 0)
        icon_lbl = QLabel(icon_box)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(T.svg_pixmap("folder", str(t["folder"]), size=16))
        ib_lay.addWidget(icon_lbl)
        self._folder_icons.append(icon_lbl)
        lay.addWidget(icon_box)

        display_name = node.name
        if show_location:
            loc = self._relative_parent_label(node.path)
            if loc:
                display_name = f"{node.name}  ({loc})"

        name_lbl = QLabel(display_name, row)
        name_lbl.setObjectName("BodyLabel")
        name_lbl.setStyleSheet("font-weight: 600;")
        lay.addWidget(name_lbl, 1)

        count_text = f"{node.file_count} mục" if node.file_count else "trống"
        cnt_lbl = QLabel(count_text, row)
        cnt_lbl.setObjectName("MutedLabel")
        lay.addWidget(cnt_lbl)

        row.clicked.connect(lambda _m, p=node.path: self._highlight_folder_row(p))
        row.double_clicked.connect(lambda p=node.path: self._open_folder(p))
        row.right_clicked.connect(
            lambda pos, p=node.path: (self._highlight_folder_row(p), self._show_folder_context_menu(pos, p))
        )

        self._explorer_list_lay.addWidget(row)

    def _render_file_row(
        self,
        node: WorkspaceNode,
        show_location: bool = False,
        is_last: bool = False,
    ) -> None:
        key = _path_key(node.path)
        is_checked = key in self._checked_files
        is_selected = is_checked or (
            not self._checked_files
            and self._pasted_markdown is None
            and self._selected_file is not None
            and _path_key(self._selected_file) == key
        )
        t = T.get_tokens()

        info, _err = self._get_cached_info(node.path)
        if info is not None:
            short_badge, _full, badge_variant = _mode_badge_meta(info)
            meta_text = f"{info.total_count} câu"
        else:
            short_badge, badge_variant = "LỖI", "bad"
            meta_text = ""

        row = _ExplorerRow(is_last=is_last, parent=self._explorer_list_host)
        row.set_selected(is_selected)
        self._file_rows[key] = row
        if is_selected:
            self._highlighted_file_keys.add(key)

        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 0, 18, 0)
        lay.setSpacing(12)

        chk = QCheckBox(row)
        chk.setChecked(is_checked)
        chk.setEnabled(info is not None)
        chk.setCursor(Qt.CursorShape.PointingHandCursor)
        chk.clicked.connect(lambda checked, p=node.path: self._set_file_checked(p, checked))
        self._file_checkboxes[key] = chk
        lay.addWidget(chk)

        icon_box = QFrame(row)
        icon_box.setObjectName("FileIconBox")
        icon_box.setFixedSize(30, 30)
        fb_lay = QHBoxLayout(icon_box)
        fb_lay.setContentsMargins(0, 0, 0, 0)
        icon_lbl = QLabel(icon_box)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(T.svg_pixmap("file-text", str(t["primary"]), size=16))
        fb_lay.addWidget(icon_lbl)
        self._file_icons.append(icon_lbl)
        lay.addWidget(icon_box)

        display_name = node.name
        if show_location:
            loc = self._relative_parent_label(node.path)
            if loc:
                display_name = f"{node.name}  ({loc})"

        name_lbl = QLabel(display_name, row)
        name_lbl.setObjectName("BodyLabel")
        if is_selected:
            name_lbl.setStyleSheet("font-weight: 600;")
        lay.addWidget(name_lbl, 1)

        if meta_text:
            cnt_lbl = QLabel(meta_text, row)
            cnt_lbl.setObjectName("MutedLabel")
            lay.addWidget(cnt_lbl)

        badge = Badge(short_badge, variant=badge_variant, parent=row)
        lay.addWidget(badge)

        def _on_click(mods, p=node.path) -> None:
            if mods & Qt.KeyboardModifier.ControlModifier:
                self._toggle_file_checked(p)
            else:
                self._checked_files.clear()
                self._sync_all_checkbox_vars()
                self._select_file(p)

        def _on_double_click(p=node.path) -> None:
            self._checked_files.clear()
            self._sync_all_checkbox_vars()
            self._select_file(p)
            if self._selected_info is not None:
                self._on_start_click()

        def _on_right_click(pos, p=node.path) -> None:
            if len(self._checked_files) >= 2 and _path_key(p) in self._checked_files:
                self._show_multi_context_menu(pos)
            else:
                self._checked_files.clear()
                self._sync_all_checkbox_vars()
                self._select_file(p)
                self._show_file_context_menu(pos, p)

        row.clicked.connect(_on_click)
        row.double_clicked.connect(_on_double_click)
        row.right_clicked.connect(_on_right_click)

        self._explorer_list_lay.addWidget(row)

    def _sync_row_icons(self) -> None:
        t = T.get_tokens()
        for lbl in self._folder_icons:
            lbl.setPixmap(T.svg_pixmap("folder", str(t["folder"]), size=16))
        for lbl in self._file_icons:
            lbl.setPixmap(T.svg_pixmap("file-text", str(t["primary"]), size=16))

    def _highlight_folder_row(self, folder_path: Path) -> None:
        self._selected_folder = folder_path.resolve()
        target_key = _path_key(self._selected_folder)
        prev_key = self._highlighted_folder_key
        if prev_key == target_key:
            return
        for k in (prev_key, target_key):
            if k is None:
                continue
            row = self._folder_rows.get(k)
            if row is not None:
                row.set_selected(k == target_key)
        self._highlighted_folder_key = target_key

    def _highlight_file_row(self, file_path: Optional[Path]) -> None:
        if self._checked_files:
            active_keys = set(self._checked_files.keys())
        elif file_path is not None:
            active_keys = {_path_key(file_path)}
        else:
            active_keys = set()
        changed_keys = self._highlighted_file_keys ^ active_keys
        for k in changed_keys:
            row = self._file_rows.get(k)
            if row is not None:
                row.set_selected(k in active_keys)
        self._highlighted_file_keys = active_keys

    # ── Context Menus ─────────────────────────────────────────────────────────

    def _show_folder_context_menu(self, global_pos, folder_path: Path) -> None:
        menu = QMenu(self)
        t = T.get_tokens()
        ink = str(t["ink"])
        bad = str(t["bad"])

        act_open = QAction(T.svg_icon("folder", ink), "Mở thư mục", menu)
        act_open.triggered.connect(lambda: self._open_folder(folder_path))
        menu.addAction(act_open)

        act_all = QAction(T.svg_icon("check", ink), "Chọn tất cả đề trong thư mục", menu)
        act_all.triggered.connect(lambda: self._select_all_in_folder(folder_path))
        menu.addAction(act_all)

        menu.addSeparator()

        act_sub = QAction(T.svg_icon("folder-plus", ink), "Thư mục con mới", menu)
        act_sub.triggered.connect(lambda: self._open_create_folder_dialog(folder_path))
        menu.addAction(act_sub)

        act_imp = QAction(T.svg_icon("upload", ink), "Nhập file .md vào đây", menu)
        act_imp.triggered.connect(lambda: self._pick_and_import_files(folder_path))
        menu.addAction(act_imp)

        menu.addSeparator()

        act_ren = QAction(T.svg_icon("edit-3", ink), "Đổi tên", menu)
        act_ren.triggered.connect(lambda: self._open_rename_dialog(folder_path))
        menu.addAction(act_ren)

        act_del = QAction(T.svg_icon("trash-2", bad), "Xóa thư mục", menu)
        act_del.triggered.connect(lambda: self._confirm_delete(folder_path))
        menu.addAction(act_del)

        menu.exec(global_pos)

    def _show_multi_context_menu(self, global_pos) -> None:
        menu = QMenu(self)
        t = T.get_tokens()
        ink = str(t["ink"])
        cnt = len(self._checked_files)
        if self._selected_info is not None:
            act_pr = QAction(T.svg_icon("play", ink), f"Ôn tập ({cnt} bộ đề)", menu)
            act_pr.triggered.connect(lambda: self._on_start_click(exam_mode_override=False))
            menu.addAction(act_pr)

            act_ex = QAction(T.svg_icon("clock", ink), f"Kiểm tra ({cnt} bộ đề)", menu)
            act_ex.triggered.connect(lambda: self._on_start_click(exam_mode_override=True))
            menu.addAction(act_ex)
            menu.addSeparator()

        act_clr = QAction(T.svg_icon("x", ink), "Bỏ chọn tất cả", menu)
        act_clr.triggered.connect(self._clear_checked_files)
        menu.addAction(act_clr)
        menu.exec(global_pos)

    def _show_file_context_menu(self, global_pos, file_path: Path) -> None:
        menu = QMenu(self)
        t = T.get_tokens()
        ink = str(t["ink"])
        bad = str(t["bad"])

        if self._selected_info is not None:
            act_pr = QAction(T.svg_icon("play", ink), "Ôn tập", menu)
            act_pr.triggered.connect(lambda: self._on_start_click(exam_mode_override=False))
            menu.addAction(act_pr)

            act_ex = QAction(T.svg_icon("clock", ink), "Kiểm tra", menu)
            act_ex.triggered.connect(lambda: self._on_start_click(exam_mode_override=True))
            menu.addAction(act_ex)
            menu.addSeparator()

        act_mv = QAction(T.svg_icon("folder-input", ink), "Di chuyển", menu)
        act_mv.triggered.connect(lambda: self._open_move_dialog(file_path))
        menu.addAction(act_mv)

        act_ren = QAction(T.svg_icon("edit-3", ink), "Đổi tên", menu)
        act_ren.triggered.connect(lambda: self._open_rename_dialog(file_path))
        menu.addAction(act_ren)

        menu.addSeparator()

        act_del = QAction(T.svg_icon("trash-2", bad), "Xóa file", menu)
        act_del.triggered.connect(lambda: self._confirm_delete(file_path))
        menu.addAction(act_del)

        menu.exec(global_pos)

    # ── Selection Handlers ───────────────────────────────────────────────────

    def _select_file(self, fpath: Path) -> None:
        resolved = fpath.resolve()
        self._pasted_markdown = None
        self._banner_card.hide()
        self._selected_file = resolved
        self._inspect_and_apply_file(resolved)
        self._highlight_file_row(resolved)

    def _select_external_file(self, fpath: Path) -> None:
        resolved = fpath.resolve()
        self._pasted_markdown = None
        self._selected_file = resolved
        self._inspect_and_apply_file(resolved)
        self._highlight_file_row(None)

        self._banner_lbl.setText(f"Đang mở file ngoài: {resolved.name}")
        self._banner_action_btn.setText("Lưu vào thư mục")
        self._banner_action_cb = lambda p=resolved: self._save_external_file_to_workspace(p)
        self._banner_card.show()

    def _on_banner_action(self) -> None:
        if self._banner_action_cb is not None:
            self._banner_action_cb()

    def _save_external_file_to_workspace(self, external_path: Path) -> None:
        imported = import_files_to_folder(
            [external_path], self._current_folder, self._workspace_root
        )
        if imported:
            self._refresh_tree()
            self._select_file(imported[0])

    # ── File & Folder Actions ────────────────────────────────────────────────

    def _pick_and_import_files(self, target_dir: Path) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Chọn file đề Markdown để thêm vào thư mục",
            str(target_dir),
            "Markdown files (*.md *.markdown);;YAML test banks (*.yaml *.yml);;Tất cả file đề (*.md *.markdown *.yaml *.yml)",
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

    def _format_rel_folder(self, folder: Path) -> str:
        if folder.resolve() == self._workspace_root:
            return "/ (Thư mục gốc)"
        rel = folder.resolve().relative_to(self._workspace_root)
        return "/ " + " / ".join(rel.parts)

    def _open_create_folder_dialog(self, parent_dir: Path) -> None:
        target_parent = parent_dir.resolve()
        dlg = QDialog(self)
        dlg.setWindowTitle("Tạo thư mục mới")
        dlg.setFixedWidth(440)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        title = QLabel("Tạo thư mục mới", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

        loc_lbl = QLabel(f"Vị trí: {self._format_rel_folder(target_parent)}", dlg)
        loc_lbl.setObjectName("MutedLabel")
        lay.addWidget(loc_lbl)

        entry = QLineEdit(dlg)
        entry.setObjectName("TextInput")
        entry.setPlaceholderText("Nhập tên thư mục (VD: Giải tích, Chương 1, Ôn tập...)")
        lay.addWidget(entry)

        at_root_chk: Optional[QCheckBox] = None
        if target_parent != self._workspace_root:
            at_root_chk = QCheckBox("Tạo ở thư mục gốc thay vì thư mục đang chọn", dlg)
            at_root_chk.toggled.connect(
                lambda checked: loc_lbl.setText(
                    f"Vị trí: {self._format_rel_folder(self._workspace_root if checked else target_parent)}"
                )
            )
            lay.addWidget(at_root_chk)

        err_lbl = QLabel("", dlg)
        err_lbl.setObjectName("ErrorLabel")
        err_lbl.setWordWrap(True)
        err_lbl.hide()
        lay.addWidget(err_lbl)

        def _submit() -> None:
            parent = self._workspace_root if (at_root_chk and at_root_chk.isChecked()) else target_parent
            try:
                new_dir = create_folder(parent, entry.text(), root=self._workspace_root)
            except Exception as exc:
                err_lbl.setText(str(exc))
                err_lbl.show()
                return
            dlg.accept()
            self._current_folder = parent.resolve()
            self._selected_folder = new_dir.resolve()
            self._refresh_tree()

        entry.returnPressed.connect(_submit)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = SecondaryButton("Hủy", parent=dlg, compact=True)
        cancel_btn.clicked.connect(dlg.reject)
        btns.addWidget(cancel_btn)

        ok_btn = PrimaryButton("Tạo thư mục", parent=dlg, icon_name="check")
        ok_btn.clicked.connect(_submit)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)

        entry.setFocus()
        dlg.exec()

    def _open_rename_dialog(self, entry_path: Path) -> None:
        is_dir = entry_path.is_dir()
        dlg = QDialog(self)
        dlg.setWindowTitle("Đổi tên thư mục" if is_dir else "Đổi tên file")
        dlg.setFixedWidth(420)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        title = QLabel("Đổi tên thư mục" if is_dir else "Đổi tên file đề", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

        entry = QLineEdit(entry_path.name, dlg)
        entry.setObjectName("TextInput")
        entry.setSelection(0, len(entry_path.name if is_dir else entry_path.stem))
        lay.addWidget(entry)

        err_lbl = QLabel("", dlg)
        err_lbl.setObjectName("ErrorLabel")
        err_lbl.setWordWrap(True)
        err_lbl.hide()
        lay.addWidget(err_lbl)

        def _submit() -> None:
            old_key = _path_key(entry_path)
            was_selected = self._selected_file is not None and _path_key(self._selected_file) == old_key
            was_current = _path_key(self._current_folder) == old_key
            was_sel_folder = self._selected_folder is not None and _path_key(self._selected_folder) == old_key

            try:
                new_path = rename_entry(entry_path, entry.text(), root=self._workspace_root)
            except Exception as exc:
                err_lbl.setText(str(exc))
                err_lbl.show()
                return

            dlg.accept()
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

        entry.returnPressed.connect(_submit)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = SecondaryButton("Hủy", parent=dlg, compact=True)
        cancel_btn.clicked.connect(dlg.reject)
        btns.addWidget(cancel_btn)

        ok_btn = PrimaryButton("Lưu tên mới", parent=dlg, icon_name="check")
        ok_btn.clicked.connect(_submit)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)

        entry.setFocus()
        dlg.exec()

    def _open_move_dialog(self, entry_path: Path) -> None:
        all_folders = list_all_folders(self._workspace_root)
        valid_folders: List[Path] = []
        for f in all_folders:
            if f.resolve() == entry_path.parent.resolve():
                continue
            if entry_path.is_dir() and _is_inside(f, entry_path):
                continue
            valid_folders.append(f)

        dlg = QDialog(self)
        dlg.setWindowTitle("Di chuyển file")
        dlg.setFixedWidth(440)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        title = QLabel(f'Di chuyển "{entry_path.name}"', dlg)
        title.setObjectName("SectionHeading")
        title.setWordWrap(True)
        lay.addWidget(title)

        if not valid_folders:
            msg = QLabel("Chưa có thư mục đích nào khác. Hãy tạo thêm thư mục trước.", dlg)
            msg.setObjectName("MutedLabel")
            msg.setWordWrap(True)
            lay.addWidget(msg)
            ok = PrimaryButton("Đóng", parent=dlg)
            ok.clicked.connect(dlg.accept)
            lay.addWidget(ok, 0, Qt.AlignmentFlag.AlignRight)
            dlg.exec()
            return

        lbl = QLabel("Chọn thư mục đích:", dlg)
        lbl.setObjectName("MutedLabel")
        lay.addWidget(lbl)

        label_to_path = {self._format_rel_folder(f): f for f in valid_folders}
        combo = ThemedComboBox(dlg)
        combo.addItems(list(label_to_path.keys()))
        lay.addWidget(combo)

        def _confirm_move() -> None:
            target_dir = label_to_path[combo.currentText()]
            old_key = _path_key(entry_path)
            was_selected = self._selected_file is not None and _path_key(self._selected_file) == old_key
            new_path = move_entry(entry_path, target_dir, root=self._workspace_root)
            dlg.accept()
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

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = SecondaryButton("Hủy", parent=dlg, compact=True)
        cancel_btn.clicked.connect(dlg.reject)
        btns.addWidget(cancel_btn)

        ok_btn = PrimaryButton("Di chuyển", parent=dlg, icon_name="folder-input")
        ok_btn.clicked.connect(_confirm_move)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)
        dlg.exec()

    def _confirm_delete(self, entry_path: Path) -> None:
        is_dir = entry_path.is_dir()
        dlg = QDialog(self)
        dlg.setWindowTitle("Xác nhận xóa")
        dlg.setFixedWidth(410)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        title = QLabel("Xác nhận xóa", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

        if is_dir:
            msg = (
                f'Xóa thư mục "{entry_path.name}"?\n'
                "Toàn bộ thư mục con và file bên trong sẽ bị xóa vĩnh viễn."
            )
        else:
            msg = f'Xóa vĩnh viễn file "{entry_path.name}"?'

        body = QLabel(msg, dlg)
        body.setObjectName("BodyLabel")
        body.setWordWrap(True)
        lay.addWidget(body)

        def _do_delete() -> None:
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
            dlg.accept()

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

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = SecondaryButton("Hủy", parent=dlg, compact=True)
        cancel_btn.clicked.connect(dlg.reject)
        btns.addWidget(cancel_btn)

        del_btn = PrimaryButton("Xóa", parent=dlg, icon_name="trash-2", danger=True)
        del_btn.clicked.connect(_do_delete)
        btns.addWidget(del_btn)
        lay.addLayout(btns)
        dlg.exec()

    # ── Paste Markdown & Format Guide Dialogs ────────────────────────────────

    def _apply_pasted_markdown(self, text: str, title: str, start_immediately: bool = False) -> None:
        self._selected_file = None
        self._pasted_markdown = text
        self._pasted_title = title.strip() or "Đề dán trực tiếp"

        try:
            info = inspect_markdown_text(text, default_title=self._pasted_title)
            self._selected_info = info
            self._selected_error = None

            self._banner_lbl.setText(f"Nội dung dán trực tiếp: {info.title} ({info.total_count} câu)")
            self._banner_action_btn.setText("Lưu thành .md")
            self._banner_action_cb = lambda: self._save_pasted_to_current_folder(text, info.title)
            self._banner_card.show()

            self._apply_info_to_config_card(info, source_label="Dán trực tiếp")
            self._highlight_file_row(None)
            if start_immediately:
                self._on_start_click()
        except Exception as exc:
            self._selected_info = None
            self._selected_error = str(exc)
            self._banner_card.hide()
            self._show_card_error(self._pasted_title, str(exc))

    def _save_pasted_to_current_folder(self, text: str, suggested_name: str) -> None:
        safe_base = "".join(c if c.isalnum() or c in " -_()" else "_" for c in suggested_name).strip()
        filename = safe_base[:60] or "de_markdown"
        saved = save_markdown_to_folder(
            self._current_folder, filename, text, root=self._workspace_root
        )
        self._refresh_tree()
        self._select_file(saved)

    def _open_paste_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Dán nội dung Markdown")
        dlg.resize(740, 590)
        dlg.setMinimumSize(580, 460)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        top = QHBoxLayout()
        lbl = QLabel("Tên file / bộ đề:", dlg)
        lbl.setObjectName("BodyLabel")
        lbl.setStyleSheet("font-weight: 600;")
        top.addWidget(lbl)

        title_entry = QLineEdit(dlg)
        title_entry.setObjectName("TextInput")
        title_entry.setPlaceholderText("Tùy chọn — tự lấy từ # Tiêu đề nếu để trống")
        if self._pasted_markdown:
            title_entry.setText(self._pasted_title)
        top.addWidget(title_entry, 1)
        lay.addLayout(top)

        tpl_row = QHBoxLayout()
        loc = QLabel(f"Thư mục lưu: {self._format_rel_folder(self._current_folder)}", dlg)
        loc.setObjectName("MutedLabel")
        tpl_row.addWidget(loc, 1)

        mc_tpl_btn = SecondaryButton("Mẫu Trắc nghiệm", parent=dlg, compact=True)
        es_tpl_btn = SecondaryButton("Mẫu Tự luận", parent=dlg, compact=True)
        tpl_row.addWidget(mc_tpl_btn)
        tpl_row.addWidget(es_tpl_btn)
        lay.addLayout(tpl_row)

        textbox = QPlainTextEdit(dlg)
        textbox.setObjectName("CodeEditor")
        if self._pasted_markdown:
            textbox.setPlainText(self._pasted_markdown)
        lay.addWidget(textbox, 1)

        status_lbl = QLabel(
            "Dán nội dung đề Markdown rồi bấm 'Lưu vào thư mục' hoặc 'Làm bài ngay'.",
            dlg,
        )
        status_lbl.setObjectName("MutedLabel")
        status_lbl.setWordWrap(True)
        lay.addWidget(status_lbl)

        def _check_preview() -> Optional[TestBankInfo]:
            raw = textbox.toPlainText().strip()
            custom_title = title_entry.text().strip() or "Đề dán trực tiếp"
            try:
                info = inspect_markdown_text(raw, default_title=custom_title)
                parts = []
                if info.mc_count:
                    parts.append(f"{info.mc_count} câu trắc nghiệm")
                if info.essay_count:
                    parts.append(f"{info.essay_count} câu tự luận")
                t = T.get_tokens()
                status_lbl.setStyleSheet(f"color: {t['ok']}; font-weight: 600;")
                status_lbl.setText(f'Hợp lệ: "{info.title}" — ' + ", ".join(parts))
                return info
            except Exception as exc:
                t = T.get_tokens()
                status_lbl.setStyleSheet(f"color: {t['bad']}; font-weight: 600;")
                status_lbl.setText(str(exc))
                return None

        def _insert_sample(sample: str) -> None:
            textbox.setPlainText(sample)
            _check_preview()

        mc_tpl_btn.clicked.connect(lambda: _insert_sample(SAMPLE_MC_MARKDOWN))
        es_tpl_btn.clicked.connect(lambda: _insert_sample(SAMPLE_ESSAY_MARKDOWN))

        def _save_to_folder() -> None:
            info = _check_preview()
            if info is None:
                return
            raw = textbox.toPlainText().strip()
            fname = title_entry.text().strip() or info.title
            dlg.accept()
            self._save_pasted_to_current_folder(raw, fname)

        def _run_now() -> None:
            info = _check_preview()
            if info is None:
                return
            raw = textbox.toPlainText().strip()
            custom_title = title_entry.text().strip() or info.title
            dlg.accept()
            self._apply_pasted_markdown(raw, custom_title, start_immediately=True)

        footer = QHBoxLayout()
        chk_btn = SecondaryButton("Kiểm tra cú pháp", parent=dlg, compact=True)
        chk_btn.clicked.connect(_check_preview)
        footer.addWidget(chk_btn)
        footer.addStretch(1)

        save_btn = SecondaryButton("Lưu vào thư mục", parent=dlg, icon_name="save", compact=True)
        save_btn.clicked.connect(_save_to_folder)
        footer.addWidget(save_btn)

        run_btn = PrimaryButton("Làm bài ngay", parent=dlg, icon_name="play")
        run_btn.clicked.connect(_run_now)
        footer.addWidget(run_btn)
        lay.addLayout(footer)

        textbox.setFocus()
        dlg.exec()

    def _open_format_guide(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Hướng dẫn định dạng Markdown")
        dlg.resize(700, 560)
        dlg.setMinimumSize(560, 440)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        title = QLabel("Định dạng file Markdown được hỗ trợ", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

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

        box = QPlainTextEdit(dlg)
        box.setObjectName("CodeEditor")
        box.setReadOnly(True)
        box.setPlainText(guide_text)
        lay.addWidget(box, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)

        def _copy(content: str, btn: SecondaryButton, orig_label: str) -> None:
            cb = QGuiApplication.clipboard()
            if cb is not None:
                cb.setText(content)
            btn.setText("Đã sao chép!")

        btn_mc = SecondaryButton("Sao chép mẫu Trắc nghiệm", parent=dlg, compact=True)
        btn_mc.clicked.connect(lambda: _copy(SAMPLE_MC_MARKDOWN, btn_mc, "Sao chép mẫu Trắc nghiệm"))
        footer.addWidget(btn_mc)

        btn_es = SecondaryButton("Sao chép mẫu Tự luận", parent=dlg, compact=True)
        btn_es.clicked.connect(lambda: _copy(SAMPLE_ESSAY_MARKDOWN, btn_es, "Sao chép mẫu Tự luận"))
        footer.addWidget(btn_es)

        btn_paste = SecondaryButton("Dán Markdown trực tiếp", parent=dlg, icon_name="clipboard", compact=True)
        btn_paste.clicked.connect(lambda: (dlg.accept(), self._open_paste_dialog()))
        footer.addWidget(btn_paste)

        footer.addStretch(1)

        close_btn = PrimaryButton("Đóng", parent=dlg)
        close_btn.clicked.connect(dlg.accept)
        footer.addWidget(close_btn)
        lay.addLayout(footer)
        dlg.exec()

    # ── Config Card Logic ────────────────────────────────────────────────────

    def _visible_valid_file_paths(self) -> List[Path]:
        query = self._search_input.text().strip()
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

    def _sync_select_all_button(self) -> None:
        valid = self._visible_valid_file_paths()
        if not valid:
            self._select_all_chk.setEnabled(False)
            self._select_all_chk.setChecked(False)
            return
        all_checked = all(_path_key(p) in self._checked_files for p in valid)
        self._select_all_chk.setEnabled(True)
        self._select_all_chk.blockSignals(True)
        self._select_all_chk.setChecked(all_checked)
        self._select_all_chk.blockSignals(False)

    def _sync_all_checkbox_vars(self) -> None:
        for k, chk in self._file_checkboxes.items():
            want = k in self._checked_files
            if chk.isChecked() != want:
                chk.blockSignals(True)
                chk.setChecked(want)
                chk.blockSignals(False)
        self._sync_select_all_button()

    def _toggle_file_checked(self, fpath: Path) -> None:
        key = _path_key(fpath)
        self._set_file_checked(fpath, key not in self._checked_files)

    def _set_file_checked(self, fpath: Path, checked: bool) -> None:
        resolved = fpath.resolve()
        key = _path_key(resolved)
        if checked:
            info, _err = self._get_cached_info(resolved)
            if info is None:
                return
            self._pasted_markdown = None
            self._banner_card.hide()
            self._checked_files[key] = resolved
        else:
            self._checked_files.pop(key, None)
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _toggle_select_all_visible(self) -> None:
        valid = self._visible_valid_file_paths()
        if not valid:
            return
        all_checked = all(_path_key(p) in self._checked_files for p in valid)
        if all_checked:
            for p in valid:
                self._checked_files.pop(_path_key(p), None)
        else:
            self._pasted_markdown = None
            self._banner_card.hide()
            for p in valid:
                self._checked_files[_path_key(p)] = p
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _select_all_in_folder(self, folder_path: Path) -> None:
        collected: List[Path] = []

        def _collect(nodes: List[WorkspaceNode]) -> None:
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
        self._banner_card.hide()
        for p in collected:
            self._checked_files[_path_key(p)] = p
        self._sync_all_checkbox_vars()
        self._highlight_file_row(self._selected_file)
        self._sync_multi_selection_card()

    def _clear_checked_files(self) -> None:
        self._checked_files.clear()
        self._sync_all_checkbox_vars()
        self._clear_multi_btn.hide()
        if self._selected_file is not None and self._selected_file.is_file():
            self._inspect_and_apply_file(self._selected_file)
            self._highlight_file_row(self._selected_file)
        else:
            self._reset_selected_card()
            self._set_start_btn_disabled()
            self._highlight_file_row(None)

    def _sync_multi_selection_card(self) -> None:
        files = [p for p in self._checked_files.values() if p.is_file()]
        if not files:
            self._clear_multi_btn.hide()
            if self._selected_file is not None and self._selected_file.is_file():
                self._inspect_and_apply_file(self._selected_file)
            else:
                self._reset_selected_card()
                self._set_start_btn_disabled()
            return

        if len(files) == 1:
            self._selected_file = files[0]
            self._inspect_and_apply_file(files[0])
            self._clear_multi_btn.show()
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
        self._clear_multi_btn.show()

    def _inspect_and_apply_file(self, fpath: Path) -> None:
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

    def _apply_info_to_config_card(self, info: TestBankInfo, source_label: str) -> None:
        self._error_lbl.hide()
        _short, full_badge, badge_variant = _mode_badge_meta(info)

        if info.mc_count > 0 and info.essay_count > 0:
            sub = f"{source_label} · {info.mc_count} TN / {info.essay_count} TL"
            self._mode_picker_wrap.show()
            self._mode_seg.set_value("Trắc nghiệm")
        else:
            sub = f"{source_label} · {info.total_count} câu"
            self._mode_picker_wrap.hide()

        self._selected_title_lbl.setText(info.title)
        self._selected_sub_lbl.setText(sub)
        self._mode_chip.setText(full_badge)
        self._mode_chip.set_variant(badge_variant)
        self._mode_chip.show()

        if not self._checked_files:
            self._clear_multi_btn.hide()
        self._refresh_limit_bounds(reset_to_all=True)

        self._sync_choice_shuffle_state()
        self._set_start_btn_active()

    def _show_card_error(self, title: str, error_msg: str) -> None:
        self._mode_picker_wrap.hide()
        self._selected_title_lbl.setText(title)
        self._selected_sub_lbl.setText("Không thể nạp bộ đề này")
        self._mode_chip.setText("LỖI ĐỊNH DẠNG")
        self._mode_chip.set_variant("bad")
        self._mode_chip.show()
        self._error_lbl.setText(error_msg)
        self._error_lbl.show()
        self._set_start_btn_disabled()

    def _reset_selected_card(self) -> None:
        self._selected_info = None
        self._selected_error = None
        self._mode_picker_wrap.hide()
        self._error_lbl.hide()
        self._clear_multi_btn.hide()
        self._limit_err_lbl.hide()
        self._limit_total_lbl.setText("")
        self._selected_title_lbl.setText("— Chưa chọn đề —")
        self._selected_sub_lbl.setText("Chọn 1 file .md để bắt đầu")
        self._mode_chip.hide()

    def _get_available_question_count(self) -> int:
        if self._selected_info is None:
            return 0
        mode = self._get_effective_mode()
        if mode == QuizMode.MULTIPLE_CHOICE:
            return self._selected_info.mc_count
        if mode == QuizMode.ESSAY:
            return self._selected_info.essay_count
        return self._selected_info.total_count

    def _refresh_limit_bounds(self, reset_to_all: bool = False) -> None:
        avail = self._get_available_question_count()
        self._limit_total_lbl.setText(f"/ {avail}" if avail > 0 else "")
        if reset_to_all and self._limit_combo.currentText() != _CUSTOM_LIMIT_LABEL:
            self._limit_combo.setCurrentText("50 câu" if avail > MAX_QUESTIONS else "Tất cả")
            self._custom_limit_wrap.hide()
        self._limit_err_lbl.hide()

    def _on_limit_menu_change(self, value: str) -> None:
        self._limit_err_lbl.hide()
        if value == _CUSTOM_LIMIT_LABEL:
            self._custom_limit_wrap.show()
            self._custom_limit_entry.setFocus()
        else:
            self._custom_limit_wrap.hide()

    def _on_limit_text_change(self) -> None:
        _val, err = parse_question_limit(self._custom_limit_entry.text(), allow_empty=True)
        if err is None:
            self._limit_err_lbl.hide()

    def _on_time_menu_change(self, value: str) -> None:
        self._time_err_lbl.hide()
        if value == _CUSTOM_TIME_LABEL:
            self._custom_time_wrap.show()
            self._custom_time_entry.setFocus()
        else:
            self._custom_time_wrap.hide()

    def _on_time_text_change(self) -> None:
        _val, err = parse_time_limit(self._custom_time_entry.text(), allow_empty=True)
        if err is None:
            self._time_err_lbl.hide()

    def _on_exam_mode_change(self, value: str) -> None:
        is_exam = value == "Kiểm tra"
        self._exam_mode_hint.setVisible(is_exam)
        self._exam_time_wrap.setVisible(is_exam)
        if not is_exam:
            self._time_err_lbl.hide()
        self._start_btn.setText("Bắt đầu kiểm tra" if is_exam else "Bắt đầu")

    def _get_effective_mode(self) -> Optional[QuizMode]:
        if self._selected_info is None:
            return None
        if self._selected_info.detected_mode is not None:
            return self._selected_info.detected_mode
        return (
            QuizMode.MULTIPLE_CHOICE
            if self._mode_seg.value() == "Trắc nghiệm"
            else QuizMode.ESSAY
        )

    def _on_mode_override_change(self, _value: str) -> None:
        self._sync_choice_shuffle_state()
        if not self._checked_files:
            self._clear_multi_btn.hide()
        self._refresh_limit_bounds(reset_to_all=True)

    def _sync_choice_shuffle_state(self) -> None:
        mode = self._get_effective_mode()
        if mode == QuizMode.ESSAY:
            self._shuffle_choices_switch.setChecked(False)
            self._shuffle_choices_switch.setEnabled(False)
        else:
            self._shuffle_choices_switch.setEnabled(True)

    def _set_start_btn_disabled(self) -> None:
        self._start_btn.setEnabled(False)

    def _set_start_btn_active(self) -> None:
        self._start_btn.setEnabled(True)

    def _on_start_click(self, exam_mode_override: Optional[bool] = None) -> None:
        if self._selected_info is None:
            return
        checked_paths = [p for p in self._checked_files.values() if p.is_file()]
        if not checked_paths and self._selected_file is None and self._pasted_markdown is None:
            return

        if self._limit_combo.currentText() == _CUSTOM_LIMIT_LABEL:
            max_questions, err = parse_question_limit(
                self._custom_limit_entry.text(), allow_empty=False
            )
            if err is not None:
                self._limit_err_lbl.setText(err)
                self._limit_err_lbl.show()
                self._custom_limit_entry.setFocus()
                return
        else:
            max_questions = _LIMIT_CHOICES.get(self._limit_combo.currentText(), MAX_QUESTIONS)

        is_exam_mode = (
            exam_mode_override
            if exam_mode_override is not None
            else (self._exam_mode_seg.value() == "Kiểm tra")
        )

        time_limit_minutes: Optional[int] = None
        if is_exam_mode:
            if self._time_combo.currentText() == _CUSTOM_TIME_LABEL:
                time_limit_minutes, t_err = parse_time_limit(
                    self._custom_time_entry.text(), allow_empty=False
                )
                if t_err is not None:
                    self._exam_mode_seg.set_value("Kiểm tra")
                    self._on_exam_mode_change("Kiểm tra")
                    self._time_err_lbl.setText(t_err)
                    self._time_err_lbl.show()
                    self._custom_time_entry.setFocus()
                    return
            else:
                time_limit_minutes = _TIME_LIMIT_CHOICES.get(self._time_combo.currentText())

        self._limit_err_lbl.hide()
        self._time_err_lbl.hide()

        if len(checked_paths) > 1:
            req = QuizStartRequest(
                file_path=None,
                file_paths=checked_paths,
                raw_markdown=None,
                title=self._selected_info.title,
                mode=self._get_effective_mode(),
                shuffle=self._shuffle_switch.isChecked(),
                shuffle_choices=self._shuffle_choices_switch.isChecked(),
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
                shuffle=self._shuffle_switch.isChecked(),
                shuffle_choices=self._shuffle_choices_switch.isChecked(),
                max_questions=max_questions,
                exam_mode=is_exam_mode,
                time_limit_minutes=time_limit_minutes,
            )
        self._on_start(req)
