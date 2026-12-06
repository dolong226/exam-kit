"""
GUI App — Entry point và Navigation controller (PySide6).
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from studykit.core.models import QuizConfig, QuizMode
from studykit.core.parser import (
    detect_mode_from_path,
    parse_markdown_text,
    parse_multiple_testbanks,
    parse_testbank,
)
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .home_view import HomeView, QuizStartRequest
from .quiz_view import QuizView
from .result_view import ResultView
from .widgets import PrimaryButton, apply_card_shadow


def _resolve_app_icon() -> Optional[Path]:
    """Tìm file icon `assets/examkit.ico` khi chạy từ source hoặc file `.exe`."""
    p = T.resource_path("assets/examkit.ico")
    return p if p.is_file() else None


class _CtrlWheelFilter(QObject):
    """Chặn cuộn trang khi đang giữ Ctrl + lăn chuột và chuyển sang zoom UI."""

    def __init__(self, app_win: "ExamKitApp"):
        super().__init__(app_win)
        self._win = app_win

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                delta = event.angleDelta().y()
                if delta > 0:
                    self._win.zoom_in()
                elif delta < 0:
                    self._win.zoom_out()
                return True
        return super().eventFilter(obj, event)


class ExamKitApp(QMainWindow):
    def __init__(
        self,
        initial_file: Optional[Path] = None,
        workspace_root: Optional[Path] = None,
        initial_theme: Optional[str] = None,
    ):
        super().__init__()
        self._theme_mode: str = (initial_theme or T.load_theme_mode()).lower()
        self._zoom_scale: float = T.load_zoom_scale()
        self._workspace_root: Optional[Path] = workspace_root
        self._last_request: Optional[QuizStartRequest] = None
        self._last_session: Optional[QuizSession] = None
        self._current_view: Optional[QWidget] = None

        self.setWindowTitle("Exam Kit")
        self.resize(T.WINDOW_WIDTH, T.WINDOW_HEIGHT)
        self.setMinimumSize(T.WINDOW_MIN_WIDTH, T.WINDOW_MIN_HEIGHT)

        icon_path = _resolve_app_icon()
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))

        self._zoom_toast: Optional[QFrame] = None
        self._zoom_toast_lbl: Optional[QLabel] = None
        self._zoom_toast_icon: Optional[QLabel] = None
        self._zoom_toast_visible: bool = False
        self._zoom_toast_timer = QTimer(self)
        self._zoom_toast_timer.setSingleShot(True)
        self._zoom_toast_timer.timeout.connect(self._hide_zoom_toast)

        app = QApplication.instance()
        if app is not None:
            T.apply_theme(app, self._theme_mode, zoom_scale=self._zoom_scale)
            self._wheel_filter = _CtrlWheelFilter(self)
            app.installEventFilter(self._wheel_filter)

        self._bind_zoom_shortcuts()
        self._show_home(initial_file=initial_file)

    # ── Theme Switching ──────────────────────────────────────────────────────

    def get_theme_mode(self) -> str:
        return self._theme_mode

    def set_theme_mode(self, mode: str) -> None:
        normalized = T.save_theme_mode(mode)
        self._theme_mode = normalized
        app = QApplication.instance()
        if app is not None:
            T.apply_theme(app, normalized, zoom_scale=self._zoom_scale)
        if self._current_view is not None and hasattr(self._current_view, "on_theme_changed"):
            self._current_view.on_theme_changed(normalized)
        self._refresh_zoom_toast_theme()

    def toggle_theme_mode(self) -> str:
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self.set_theme_mode(next_mode)
        return next_mode

    def on_theme_changed(self, mode: str) -> None:
        self._theme_mode = mode
        if self._current_view is not None and hasattr(self._current_view, "on_theme_changed"):
            self._current_view.on_theme_changed(mode)
        self._refresh_zoom_toast_theme()

    # ── Zoom (Ctrl + / -, Ctrl + lăn chuột, Ctrl + 0) ────────────────────────

    def _bind_zoom_shortcuts(self) -> None:
        for seq in ("Ctrl++", "Ctrl+="):
            QShortcut(QKeySequence(seq), self, activated=self.zoom_in)
        for seq in ("Ctrl+-", "Ctrl+_"):
            QShortcut(QKeySequence(seq), self, activated=self.zoom_out)
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.reset_zoom)

    def get_zoom_scale(self) -> float:
        return self._zoom_scale

    def set_zoom_scale(self, scale: float, persist: bool = True) -> float:
        normalized = T.clamp_zoom_scale(scale)
        self._zoom_scale = normalized
        app = QApplication.instance()
        if app is not None:
            T.apply_theme(app, self._theme_mode, zoom_scale=normalized)
        if persist:
            T.save_zoom_scale(normalized)
        self._show_zoom_toast()
        return normalized

    def zoom_in(self) -> float:
        return self.set_zoom_scale(self._zoom_scale + T.ZOOM_STEP)

    def zoom_out(self) -> float:
        return self.set_zoom_scale(self._zoom_scale - T.ZOOM_STEP)

    def reset_zoom(self) -> float:
        return self.set_zoom_scale(1.0)

    def _ensure_zoom_toast(self) -> None:
        if self._zoom_toast is not None:
            return
        toast = QFrame(self)
        toast.setObjectName("Card")
        apply_card_shadow(toast, blur=18, offset_y=2)
        lay = QHBoxLayout(toast)
        lay.setContentsMargins(12, 8, 14, 8)
        lay.setSpacing(6)
        icon_lbl = QLabel(toast)
        icon_lbl.setFixedSize(16, 16)
        lay.addWidget(icon_lbl)
        txt_lbl = QLabel("", toast)
        txt_lbl.setObjectName("BodyLabel")
        txt_lbl.setStyleSheet("font-weight: 700;")
        lay.addWidget(txt_lbl)

        self._zoom_toast = toast
        self._zoom_toast_icon = icon_lbl
        self._zoom_toast_lbl = txt_lbl
        self._refresh_zoom_toast_theme()

    def _refresh_zoom_toast_theme(self) -> None:
        if self._zoom_toast_icon is not None:
            t = T.get_tokens()
            self._zoom_toast_icon.setPixmap(T.svg_pixmap("search", str(t["primary"]), size=15))

    def _show_zoom_toast(self) -> None:
        self._ensure_zoom_toast()
        assert self._zoom_toast is not None and self._zoom_toast_lbl is not None
        pct = int(round(self._zoom_scale * 100))
        self._zoom_toast_lbl.setText(f"{pct}%")
        self._zoom_toast.adjustSize()
        self._position_zoom_toast()
        self._zoom_toast.show()
        self._zoom_toast.raise_()
        self._zoom_toast_visible = True
        self._zoom_toast_timer.start(1300)

    def _position_zoom_toast(self) -> None:
        if self._zoom_toast is None:
            return
        margin = 20
        x = max(margin, self.width() - self._zoom_toast.width() - margin)
        y = max(margin, self.height() - self._zoom_toast.height() - margin - 24)
        self._zoom_toast.move(x, y)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._zoom_toast_visible:
            self._position_zoom_toast()

    def _hide_zoom_toast(self) -> None:
        self._zoom_toast_visible = False
        if self._zoom_toast is not None:
            self._zoom_toast.hide()

    # ── Navigation ───────────────────────────────────────────────────────────

    def _set_view(self, view: QWidget) -> None:
        old = self._current_view
        self._current_view = view
        self.setCentralWidget(view)
        if old is not None:
            old.deleteLater()

    def _show_home(self, initial_file: Optional[Path] = None) -> None:
        view = HomeView(
            on_start=self._start_quiz,
            initial_file=initial_file,
            workspace_root=self._workspace_root,
            theme_mode=self._theme_mode,
            on_theme_change=self.set_theme_mode,
            parent=self,
        )
        self._set_view(view)

    def _start_quiz(self, request: QuizStartRequest) -> None:
        self._last_request = request

        try:
            if request.raw_markdown is not None:
                testbank = parse_markdown_text(
                    request.raw_markdown,
                    title=request.title,
                    shuffle=request.shuffle,
                    shuffle_choices=request.shuffle_choices,
                    mode=request.mode,
                    max_questions=request.max_questions,
                )
            elif request.file_paths and len(request.file_paths) > 1:
                testbank = parse_multiple_testbanks(
                    request.file_paths,
                    title=request.title,
                    shuffle=request.shuffle,
                    shuffle_choices=request.shuffle_choices,
                    mode=request.mode,
                    max_questions=request.max_questions,
                )
            elif request.file_path is not None:
                testbank = parse_testbank(
                    request.file_path,
                    shuffle=request.shuffle,
                    shuffle_choices=request.shuffle_choices,
                    mode=request.mode,
                    max_questions=request.max_questions,
                )
            else:
                self._show_error("Chưa chọn file hoặc nội dung Markdown nào.")
                return
        except Exception as e:
            self._show_error(f"Lỗi nạp bộ đề:\n{e}")
            return

        quiz_mode = request.mode
        if quiz_mode is None and request.file_path is not None:
            quiz_mode = detect_mode_from_path(request.file_path)

        if quiz_mode is None:
            has_mc = any(q.type == QuizMode.MULTIPLE_CHOICE for q in testbank.questions)
            has_essay = any(q.type == QuizMode.ESSAY for q in testbank.questions)
            if has_mc and not has_essay:
                quiz_mode = QuizMode.MULTIPLE_CHOICE
            elif has_essay and not has_mc:
                quiz_mode = QuizMode.ESSAY
            elif has_mc:
                quiz_mode = QuizMode.MULTIPLE_CHOICE
            else:
                self._show_error(
                    "Không thể xác định chế độ (Trắc nghiệm/Tự luận) từ nội dung đề."
                )
                return

        config = QuizConfig(
            mode=quiz_mode,
            show_explanation_immediately=not request.exam_mode,
            exam_mode=request.exam_mode,
            time_limit_minutes=request.time_limit_minutes if request.exam_mode else None,
        )
        session = QuizSession(testbank, config)

        if not session.questions:
            self._show_error(
                f'Không có câu hỏi nào cho chế độ "{quiz_mode.value}" trong bộ đề này.\n'
                "Hãy kiểm tra lại định dạng file Markdown."
            )
            return

        view = QuizView(
            session=session,
            on_finish=self._show_result,
            on_back=self._back_to_home,
            parent=self,
        )
        self._set_view(view)

    def _back_to_home(self) -> None:
        last_file = None
        if self._last_request is not None:
            if self._last_request.file_path is not None:
                last_file = self._last_request.file_path
            elif self._last_request.file_paths:
                last_file = self._last_request.file_paths[0]
        self._show_home(initial_file=last_file if last_file and last_file.is_file() else None)

    def _show_result(self, session: QuizSession) -> None:
        self._last_session = session
        view = ResultView(
            session=session,
            on_home=self._back_to_home,
            on_retry=self._retry_quiz,
            on_review_question=self._show_review_question,
            parent=self,
        )
        self._set_view(view)

    def _show_review_question(self, index: int = 0) -> None:
        if self._last_session is None:
            return
        view = QuizView(
            session=self._last_session,
            on_finish=self._show_result,
            on_back=lambda: self._show_result(self._last_session),  # type: ignore[arg-type]
            review_mode=True,
            initial_index=index,
            parent=self,
        )
        self._set_view(view)

    def _retry_quiz(self) -> None:
        if self._last_request is not None:
            self._start_quiz(self._last_request)
        else:
            self._show_home()

    def _show_error(self, message: str) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Lỗi")
        dlg.setFixedWidth(430)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        title = QLabel("Đã xảy ra lỗi", dlg)
        title.setObjectName("FeedbackWrong")
        lay.addWidget(title)

        body = QLabel(message, dlg)
        body.setObjectName("BodyLabel")
        body.setWordWrap(True)
        lay.addWidget(body)

        ok_btn = PrimaryButton("Đóng", parent=dlg)
        ok_btn.clicked.connect(dlg.accept)
        lay.addWidget(ok_btn, 0, Qt.AlignmentFlag.AlignRight)

        dlg.exec()


def launch_gui(initial_file: Optional[Path] = None) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ExamKit.App")
        except Exception:
            pass

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Exam Kit")
    app.setOrganizationName("ExamKit")

    icon_path = _resolve_app_icon()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))

    T.load_bundled_fonts()
    initial_theme = T.load_theme_mode()
    zoom = T.load_zoom_scale()
    T.apply_theme(app, initial_theme, zoom_scale=zoom)

    win = ExamKitApp(initial_file=initial_file, initial_theme=initial_theme)
    win.show()
    app.exec()
