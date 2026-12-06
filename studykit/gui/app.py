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
    parse_multiple_testbanks,
    parse_testbank,
)
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .home_view import HomeView, QuizStartRequest
from .quiz_view import QuizView
from .result_view import ResultView
from .widgets import refresh_all_auto_wraps


def _install_ctrl_wheel_scroll_guard() -> None:
    """Không cuộn CTkScrollableFrame khi đang giữ phím Ctrl (để Ctrl+lăn chuột chỉ zoom)."""
    orig = getattr(ctk.CTkScrollableFrame, "_mouse_wheel_all", None)
    if orig is None or getattr(orig, "_ctrl_guard_installed", False):
        return

    def _guarded_mouse_wheel_all(self, event):
        if getattr(event, "state", 0) & 0x0004:
            return
        return orig(self, event)

    _guarded_mouse_wheel_all._ctrl_guard_installed = True
    ctk.CTkScrollableFrame._mouse_wheel_all = _guarded_mouse_wheel_all


_install_ctrl_wheel_scroll_guard()


def _install_smooth_draw_guard() -> None:
    """Ngăn CTkScrollbar/CTkOptionMenu gọi update_idletasks() toàn cục giữa lúc layout/zoom đang chạy."""
    for cls in (ctk.CTkScrollbar, ctk.CTkOptionMenu):
        orig = getattr(cls, "_draw", None)
        if orig is None or getattr(orig, "_smooth_draw_guarded", False):
            continue

        def _make_guarded(orig_fn):
            def _guarded_draw(self, *args, **kwargs):
                canvas = getattr(self, "_canvas", None)
                if canvas is not None and not getattr(canvas, "_noop_idle_installed", False):
                    try:
                        canvas.update_idletasks = lambda: None
                        canvas._noop_idle_installed = True
                    except Exception:
                        pass
                return orig_fn(self, *args, **kwargs)

            _guarded_draw._smooth_draw_guarded = True
            return _guarded_draw

        cls._draw = _make_guarded(orig)


_install_smooth_draw_guard()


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
        self._zoom_scale: float = T.load_zoom_scale()
        self._zoom_toast: Optional[ctk.CTkLabel] = None
        self._zoom_toast_visible: bool = False
        self._zoom_toast_after_id: Optional[str] = None
        self._zoom_commit_after_id: Optional[str] = None
        self._zoom_idle_after_id: Optional[str] = None
        self._applied_zoom_scale: float = self._zoom_scale

        T.init_zoom_fonts(self._zoom_scale)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._current_view: Optional[ctk.CTkFrame] = None
        self._bind_zoom_shortcuts()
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

    # ── Zoom (Ctrl + / -, Ctrl + lăn chuột, Ctrl + 0) ────────────────────────

    def _bind_zoom_shortcuts(self) -> None:
        for seq in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.bind_all(seq, lambda _e: self.zoom_in(), add="+")
        for seq in ("<Control-minus>", "<Control-underscore>", "<Control-KP_Subtract>"):
            self.bind_all(seq, lambda _e: self.zoom_out(), add="+")
        for seq in ("<Control-0>", "<Control-KP_0>"):
            self.bind_all(seq, lambda _e: self.reset_zoom(), add="+")
        self.bind_all("<Control-MouseWheel>", self._on_ctrl_mouse_wheel, add="+")
        self.bind_all("<Control-Button-4>", lambda _e: self.zoom_in(), add="+")
        self.bind_all("<Control-Button-5>", lambda _e: self.zoom_out(), add="+")

    def _on_ctrl_mouse_wheel(self, event) -> str:
        delta = getattr(event, "delta", 0)
        if delta > 0:
            self.zoom_in()
        elif delta < 0:
            self.zoom_out()
        return "break"

    def get_zoom_scale(self) -> float:
        return self._zoom_scale

    def set_zoom_scale(self, scale: float, persist: bool = True) -> float:
        normalized = T.clamp_zoom_scale(scale)
        self._zoom_scale = normalized
        self._show_zoom_toast()

        if abs(normalized - self._applied_zoom_scale) < 1e-6:
            if self._zoom_commit_after_id is not None:
                try:
                    self.after_cancel(self._zoom_commit_after_id)
                except Exception:
                    pass
                self._zoom_commit_after_id = None
            return normalized

        if not self.winfo_viewable():
            self._commit_zoom(persist=persist)
            return normalized

        if self._zoom_commit_after_id is not None:
            try:
                self.after_cancel(self._zoom_commit_after_id)
            except Exception:
                pass
        self._zoom_commit_after_id = self.after(28, lambda p=persist: self._commit_zoom(persist=p))
        return normalized

    def _commit_zoom(self, persist: bool = True) -> None:
        self._zoom_commit_after_id = None
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        target = self._zoom_scale
        if abs(target - self._applied_zoom_scale) >= 1e-6:
            self._applied_zoom_scale = target
            T.apply_zoom_fonts(target)
            refresh_all_auto_wraps()
            if self._zoom_idle_after_id is not None:
                try:
                    self.after_cancel(self._zoom_idle_after_id)
                except Exception:
                    pass
            self._zoom_idle_after_id = self.after_idle(refresh_all_auto_wraps)
        if persist:
            T.save_zoom_scale(target)

    def destroy(self):
        for attr in ("_zoom_toast_after_id", "_zoom_commit_after_id", "_zoom_idle_after_id"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
                setattr(self, attr, None)
        super().destroy()

    def zoom_in(self) -> float:
        return self.set_zoom_scale(self._zoom_scale + T.ZOOM_STEP)

    def zoom_out(self) -> float:
        return self.set_zoom_scale(self._zoom_scale - T.ZOOM_STEP)

    def reset_zoom(self) -> float:
        return self.set_zoom_scale(1.0)

    def _show_zoom_toast(self) -> None:
        pct = int(round(self._zoom_scale * 100))
        if self._zoom_toast is None or not self._zoom_toast.winfo_exists():
            self._zoom_toast = ctk.CTkLabel(
                self,
                text="",
                font=T.FONT_SMALL_BOLD,
                fg_color=T.BG_CARD,
                text_color=T.TEXT_PRIMARY,
                corner_radius=8,
                padx=12,
                pady=6,
            )
        self._zoom_toast.configure(text=f"  🔍  {pct}%  ")
        if not self._zoom_toast_visible:
            self._zoom_toast.place(relx=0.985, rely=0.96, anchor="se")
            self._zoom_toast.lift()
            self._zoom_toast_visible = True

        if self._zoom_toast_after_id is not None:
            try:
                self.after_cancel(self._zoom_toast_after_id)
            except Exception:
                pass
        self._zoom_toast_after_id = self.after(1300, self._hide_zoom_toast)

    def _hide_zoom_toast(self) -> None:
        self._zoom_toast_after_id = None
        self._zoom_toast_visible = False
        if self._zoom_toast is not None and self._zoom_toast.winfo_exists():
            self._zoom_toast.place_forget()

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
        last_file = None
        if self._last_request is not None:
            if self._last_request.file_path is not None:
                last_file = self._last_request.file_path
            elif self._last_request.file_paths:
                last_file = self._last_request.file_paths[0]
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
