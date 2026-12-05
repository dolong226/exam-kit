"""
GUI App — Entry point và Navigation controller.
"""

from pathlib import Path
import sys
from typing import Optional

import customtkinter as ctk

from studykit.core.models import QuizConfig, QuizMode
from studykit.core.parser import (
    detect_mode_from_path,
    parse_markdown_text,
    parse_testbank,
)
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .home_view import HomeView, QuizStartRequest
from .quiz_view import QuizView
from .result_view import ResultView


def _resolve_app_icon() -> Optional[Path]:
    """Tìm file icon `assets/examkit.ico` khi chạy từ source hoặc file `.exe`."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "assets" / "examkit.ico"
        if bundled.is_file():
            return bundled
    local = Path(__file__).resolve().parent.parent.parent / "assets" / "examkit.ico"
    return local if local.is_file() else None


def launch_gui(initial_file: Optional[Path] = None) -> None:
    initial_theme = T.load_theme_mode()
    ctk.set_appearance_mode(initial_theme)
    ctk.set_default_color_theme("dark-blue")
    app = ExamKitApp(initial_file=initial_file, initial_theme=initial_theme)
    app.mainloop()


class ExamKitApp(ctk.CTk):
    def __init__(
        self,
        initial_file: Optional[Path] = None,
        workspace_root: Optional[Path] = None,
        initial_theme: Optional[str] = None,
    ):
        super().__init__()
        self._theme_mode: str = (initial_theme or T.load_theme_mode()).lower()
        ctk.set_appearance_mode(self._theme_mode)

        self.title("Exam Kit")
        self.geometry(f"{T.WINDOW_WIDTH}x{T.WINDOW_HEIGHT}")
        self.minsize(T.WINDOW_MIN_WIDTH, T.WINDOW_MIN_HEIGHT)
        self.configure(fg_color=T.BG_PRIMARY)

        icon_path = _resolve_app_icon()
        if icon_path is not None:
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        self._workspace_root: Optional[Path] = workspace_root
        self._last_request: Optional[QuizStartRequest] = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._current_view: Optional[ctk.CTkFrame] = None
        self._show_home(initial_file=initial_file)

    # ── Theme Switching ──────────────────────────────────────────────────────

    def get_theme_mode(self) -> str:
        return self._theme_mode

    def set_theme_mode(self, mode: str) -> None:
        normalized = T.save_theme_mode(mode)
        self._theme_mode = normalized
        ctk.set_appearance_mode(normalized)
        if self._current_view is not None and hasattr(self._current_view, "on_theme_changed"):
            self._current_view.on_theme_changed(normalized)

    def toggle_theme_mode(self) -> str:
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self.set_theme_mode(next_mode)
        return next_mode

    # ── Navigation ───────────────────────────────────────────────────────────

    def _clear_view(self):
        if self._current_view is not None:
            self._current_view.destroy()
            self._current_view = None

    def _show_home(self, initial_file: Optional[Path] = None):
        self._clear_view()
        view = HomeView(
            self,
            on_start=self._start_quiz,
            initial_file=initial_file,
            workspace_root=self._workspace_root,
            theme_mode=self._theme_mode,
            on_theme_change=self.set_theme_mode,
        )
        view.grid(row=0, column=0, sticky="nsew")
        self._current_view = view

    def _start_quiz(self, request: QuizStartRequest):
        """Được gọi từ HomeView khi user bấm Bắt đầu (từ file .md hoặc dán nội dung)."""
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

        # Xác định chế độ làm bài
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

        config = QuizConfig(mode=quiz_mode, show_explanation_immediately=False)
        session = QuizSession(testbank, config)

        if not session.questions:
            self._show_error(
                f'Không có câu hỏi nào cho chế độ "{quiz_mode.value}" trong bộ đề này.\n'
                "Hãy kiểm tra lại định dạng file Markdown."
            )
            return

        self._clear_view()
        view = QuizView(
            self,
            session=session,
            on_finish=self._show_result,
            on_back=self._back_to_home,
        )
        view.grid(row=0, column=0, sticky="nsew")
        self._current_view = view

    def _back_to_home(self):
        last_file = self._last_request.file_path if self._last_request else None
        self._show_home(initial_file=last_file if last_file and last_file.is_file() else None)

    def _show_result(self, session: QuizSession):
        self._clear_view()
        view = ResultView(
            self,
            session=session,
            on_home=self._back_to_home,
            on_retry=self._retry_quiz,
        )
        view.grid(row=0, column=0, sticky="nsew")
        self._current_view = view

    def _retry_quiz(self):
        if self._last_request is not None:
            self._start_quiz(self._last_request)
        else:
            self._show_home()

    def _show_error(self, message: str):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Lỗi")
        dialog.geometry("440x220")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()

        ctk.CTkLabel(
            dialog, text="Đã xảy ra lỗi",
            font=T.FONT_HEADING, text_color=T.TEXT_ERROR,
        ).pack(pady=(20, 8))

        ctk.CTkLabel(
            dialog, text=message,
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY,
            wraplength=400, justify="center",
        ).pack(padx=20)

        ctk.CTkButton(
            dialog, text="Đóng", command=dialog.destroy,
            fg_color=T.BTN_PRIMARY, hover_color=T.BTN_PRIMARY_HOVER,
            corner_radius=T.BTN_CORNER, width=100, height=T.BTN_HEIGHT_SM,
        ).pack(pady=16)
