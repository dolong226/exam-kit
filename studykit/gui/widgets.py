"""
Các widget tái sử dụng cho toàn bộ GUI.
Tất cả đều kế thừa CustomTkinter và áp dụng theme thống nhất.
"""

import tkinter
import customtkinter as ctk
from typing import Callable, List, Optional
from . import theme as T


def format_duration(seconds: int) -> str:
    """Định dạng số giây thành MM:SS (hoặc HH:MM:SS nếu >= 1 giờ)."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class AppButton(ctk.CTkButton):
    """Nút bấm chuẩn với 3 kiểu: primary / secondary / neutral."""

    STYLES = {
        "primary": {
            "fg_color": T.BTN_PRIMARY,
            "hover_color": T.BTN_PRIMARY_HOVER,
            "text_color": T.BTN_PRIMARY_TEXT,
            "border_width": 0,
        },
        "secondary": {
            "fg_color": T.BTN_SECONDARY,
            "hover_color": T.BTN_SECONDARY_HOVER,
            "text_color": T.BTN_SECONDARY_TEXT,
            "border_width": 1,
            "border_color": T.BORDER_DEFAULT,
        },
        "neutral": {
            "fg_color": T.BTN_NEUTRAL,
            "hover_color": T.BTN_NEUTRAL_HOVER,
            "text_color": T.BTN_NEUTRAL_TEXT,
            "border_width": 1,
            "border_color": T.BORDER_DEFAULT,
        },
        "success": {
            "fg_color": T.BTN_SUCCESS,
            "hover_color": ("#14966a", "#3ab890"),
            "text_color": T.BTN_SUCCESS_TEXT,
            "border_width": 0,
        },
        "danger": {
            "fg_color": T.BTN_PRIMARY,
            "hover_color": T.BTN_PRIMARY_HOVER,
            "text_color": T.BTN_PRIMARY_TEXT,
            "border_width": 0,
        },
    }

    def __init__(
        self,
        master,
        text: str,
        command: Optional[Callable] = None,
        style: str = "primary",
        width: int = 140,
        height: int = T.BTN_HEIGHT,
        font=None,
        **kwargs,
    ):
        s = self.STYLES.get(style, self.STYLES["primary"])
        super().__init__(
            master,
            text=text,
            command=command,
            width=width,
            height=height,
            corner_radius=T.BTN_CORNER,
            font=font or T.FONT_BODY_BOLD,
            **s,
            **kwargs,
        )


class Card(ctk.CTkFrame):
    """Frame dạng card với bo góc và màu nền card."""

    def __init__(self, master, color: str = T.BG_SECONDARY, **kwargs):
        super().__init__(
            master,
            fg_color=color,
            corner_radius=T.CORNER_RADIUS,
            **kwargs,
        )


class SectionLabel(ctk.CTkLabel):
    """Label tiêu đề section."""

    def __init__(self, master, text: str, **kwargs):
        super().__init__(
            master,
            text=text,
            font=T.FONT_HEADING,
            text_color=T.TEXT_ACCENT,
            **kwargs,
        )


class BodyLabel(ctk.CTkLabel):
    """Label nội dung thông thường."""

    def __init__(self, master, text: str, secondary: bool = False, **kwargs):
        super().__init__(
            master,
            text=text,
            font=T.FONT_BODY,
            text_color=T.TEXT_SECONDARY if secondary else T.TEXT_PRIMARY,
            **kwargs,
        )


class ProgressBar(ctk.CTkProgressBar):
    """Thanh tiến trình có màu accent."""

    def __init__(self, master, **kwargs):
        super().__init__(
            master,
            height=T.PROGRESS_HEIGHT,
            corner_radius=3,
            fg_color=T.BG_CARD,
            progress_color=T.BTN_PRIMARY,
            **kwargs,
        )


class Divider(ctk.CTkFrame):
    """Đường kẻ ngang phân cách."""

    def __init__(self, master, **kwargs):
        super().__init__(
            master,
            height=1,
            fg_color=T.BORDER_DEFAULT,
            corner_radius=0,
            **kwargs,
        )


class ScoreChip(ctk.CTkLabel):
    """Badge hiển thị điểm ở góc màn hình quiz."""

    def __init__(self, master, score_str: str = "0/0", **kwargs):
        super().__init__(
            master,
            text=f"  {score_str}  ",
            font=T.FONT_SMALL_BOLD,
            text_color=T.TEXT_SECONDARY,
            fg_color=T.BG_CARD,
            corner_radius=6,
            **kwargs,
        )

    def update_score(self, correct: int, total: int):
        self.configure(text=f"  ✓ {correct}/{total}  ")


class ExplanationBox(ctk.CTkTextbox):
    """Hộp hiển thị giải thích (read-only)."""

    def __init__(self, master, text: str, **kwargs):
        super().__init__(
            master,
            font=T.FONT_MONO,
            fg_color=T.BG_PRIMARY,
            text_color=T.TEXT_PRIMARY,
            border_color=T.BORDER_DEFAULT,
            border_width=1,
            corner_radius=8,
            wrap="word",
            state="normal",
            **kwargs,
        )
        self.insert("0.0", text)
        self.configure(state="disabled")


_AUTO_WRAP_REFRESHERS: List[Callable[[], bool]] = []


def refresh_all_auto_wraps() -> None:
    """Cập nhật lại wraplength cho tất cả label đang hiển thị sau khi đổi zoom."""
    alive: List[Callable[[], bool]] = []
    for fn in _AUTO_WRAP_REFRESHERS:
        try:
            if fn():
                alive.append(fn)
        except Exception:
            pass
    _AUTO_WRAP_REFRESHERS[:] = alive


def bind_auto_wrap(
    container: ctk.CTkBaseClass,
    label: ctk.CTkLabel,
    horizontal_margin: int = T.PADDING_INNER * 2 + 12,
    min_wrap: int = 140,
) -> None:
    """Tự động cập nhật wraplength của label theo chiều rộng hiện tại của container."""
    last_wrap = [0]
    pending_after: List[Optional[str]] = [None]
    pending_width = [0]

    def _apply_width(pixel_width: int, force: bool = False) -> None:
        if pixel_width <= 120:
            return
        try:
            if not container.winfo_exists() or not label.winfo_exists():
                return
            scaling = container._get_widget_scaling() or 1.0
        except Exception:
            return
        target = max(min_wrap, int(pixel_width / scaling) - horizontal_margin)
        if target != last_wrap[0] and (force or abs(target - last_wrap[0]) >= 4):
            last_wrap[0] = target
            label.configure(wraplength=target)

    def _flush_configure() -> None:
        pending_after[0] = None
        _apply_width(pending_width[0])

    def _on_configure(event) -> None:
        pending_width[0] = event.width
        if pending_after[0] is None:
            try:
                pending_after[0] = container.after_idle(_flush_configure)
            except Exception:
                pending_after[0] = None

    def _refresh() -> bool:
        try:
            if not container.winfo_exists() or not label.winfo_exists():
                return False
            _apply_width(container.winfo_width(), force=True)
            return True
        except Exception:
            return False

    # Ước lượng wraplength ban đầu từ ancestor đã có kích thước để tránh nhảy khung hình đầu
    try:
        top = container.winfo_toplevel()
        anc = container
        for _ in range(4):
            if anc is None or anc is top:
                break
            w = anc.winfo_width()
            if w > 120:
                _apply_width(w)
                break
            anc = getattr(anc, "master", None)
    except Exception:
        pass

    _AUTO_WRAP_REFRESHERS.append(_refresh)
    container.bind("<Configure>", _on_configure, add="+")
    container.after_idle(
        lambda: _apply_width(container.winfo_width() if container.winfo_exists() else 0)
    )


class ChoiceButton(ctk.CTkFrame):
    """
    Nút phương án trắc nghiệm hỗ trợ tự động xuống dòng khi đáp án dài.
    Có 4 trạng thái: default / selected / correct / wrong.
    """

    def __init__(self, master, letter: str, text: str, command: Callable, **kwargs):
        kwargs.pop("height", None)
        kwargs.pop("width", None)
        self.letter = letter
        self._command = command
        self._state = "default"
        self._enabled = True
        self._hovered = False

        self._fg_default = T.BTN_CHOICE_DEFAULT
        self._hover_color = T.BTN_CHOICE_HOVER

        super().__init__(
            master,
            fg_color=T.BTN_CHOICE_DEFAULT,
            border_color=T.BTN_CHOICE_DEFAULT_BORDER,
            border_width=1,
            corner_radius=T.BTN_CORNER,
            cursor="hand2",
            **kwargs,
        )

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, minsize=T.CHOICE_BTN_HEIGHT)

        self._letter_lbl = ctk.CTkLabel(
            self,
            text=f"{letter}.",
            font=T.FONT_BODY_BOLD,
            text_color=T.TEXT_PRIMARY,
            anchor="nw",
            width=26,
        )
        self._letter_lbl.grid(row=0, column=0, padx=(16, 8), pady=12, sticky="w")

        self._text_lbl = ctk.CTkLabel(
            self,
            text=text,
            font=T.FONT_CHOICE,
            text_color=T.TEXT_PRIMARY,
            justify="left",
            anchor="w",
            wraplength=300,
        )
        self._text_lbl.grid(row=0, column=1, padx=(0, 16), pady=12, sticky="ew")

        bind_auto_wrap(self, self._text_lbl, horizontal_margin=80)

        for widget in (self, self._letter_lbl, self._text_lbl):
            widget.bind("<Button-1>", self._on_click, add="+")
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")

    def _on_click(self, _event=None):
        if self._enabled and self._command is not None:
            self._command()

    def _on_enter(self, _event=None):
        if self._enabled and self._state == "default" and not self._hovered:
            self._hovered = True
            super().configure(fg_color=self._hover_color)

    def _on_leave(self, event=None):
        if not self._hovered and self._state != "default":
            return
        if event is not None:
            try:
                rx = self.winfo_rootx()
                ry = self.winfo_rooty()
                rw = self.winfo_width()
                rh = self.winfo_height()
                if rx <= event.x_root < rx + rw and ry <= event.y_root < ry + rh:
                    return
            except Exception:
                pass
        if self._hovered:
            self._hovered = False
            if self._state == "default":
                super().configure(fg_color=self._fg_default)

    def configure(self, require_redraw: bool = False, **kwargs):
        state = kwargs.pop("state", None)
        if state is not None:
            self._enabled = state != "disabled"
            kwargs.setdefault("cursor", "hand2" if self._enabled else "")
        if kwargs:
            super().configure(require_redraw=require_redraw, **kwargs)

    def set_state(self, state: str):
        """state: 'default' | 'selected' | 'correct' | 'wrong'"""
        if state == self._state:
            return
        self._state = state
        self._hovered = False
        styles = {
            "default": {
                "fg_color": T.BTN_CHOICE_DEFAULT,
                "border_color": T.BTN_CHOICE_DEFAULT_BORDER,
                "text_color": T.TEXT_PRIMARY,
                "hover_color": T.BTN_CHOICE_HOVER,
            },
            "selected": {
                "fg_color": T.BTN_CHOICE_SELECTED,
                "border_color": T.BORDER_ACCENT,
                "text_color": T.TEXT_PRIMARY,
                "hover_color": T.BTN_CHOICE_SELECTED,
            },
            "correct": {
                "fg_color": T.BTN_CHOICE_CORRECT,
                "border_color": T.BTN_CHOICE_CORRECT_BORDER,
                "text_color": T.TEXT_SUCCESS,
                "hover_color": T.BTN_CHOICE_CORRECT,
            },
            "wrong": {
                "fg_color": T.BTN_CHOICE_WRONG,
                "border_color": T.BTN_CHOICE_WRONG_BORDER,
                "text_color": T.TEXT_ERROR,
                "hover_color": T.BTN_CHOICE_WRONG,
            },
        }
        s = styles.get(state, styles["default"])
        self._fg_default = s["fg_color"]
        self._hover_color = s["hover_color"]
        super().configure(fg_color=s["fg_color"], border_color=s["border_color"])
        self._letter_lbl.configure(text_color=s["text_color"])
        self._text_lbl.configure(text_color=s["text_color"])


class AppOptionMenu(ctk.CTkOptionMenu):
    """Menu chọn tùy chọn gọn gàng, bỏ hoàn toàn icon mũi tên dropdown mặc định."""

    def __init__(self, master, border_color=None, **kwargs):
        self._border_color = self._check_color_type(border_color or T.BORDER_DEFAULT)
        super().__init__(master, **kwargs)

    def _create_grid(self):
        self._canvas.grid(row=0, column=0, sticky="nsew")
        pad = self._apply_widget_scaling(10)
        self._text_label.grid(row=0, column=0, sticky="ew", padx=(pad, pad))

    def _draw(self, no_color_updates: bool = False):
        ctk.CTkBaseClass._draw(self, no_color_updates)

        requires_recoloring = self._draw_engine.draw_rounded_rect_with_border(
            self._apply_widget_scaling(self._current_width),
            self._apply_widget_scaling(self._current_height),
            self._apply_widget_scaling(self._corner_radius),
            self._apply_widget_scaling(1),
        )

        if no_color_updates is False or requires_recoloring:
            self._canvas.configure(bg=self._apply_appearance_mode(self._bg_color))
            border_c = self._apply_appearance_mode(self._border_color)
            fg_c = self._apply_appearance_mode(self._fg_color)

            self._canvas.itemconfig("border_parts", outline=border_c, fill=border_c)
            self._canvas.itemconfig("inner_parts", outline=fg_c, fill=fg_c)

            if self._state == tkinter.DISABLED:
                self._text_label.configure(fg=self._apply_appearance_mode(self._text_color_disabled))
            else:
                self._text_label.configure(fg=self._apply_appearance_mode(self._text_color))

            self._text_label.configure(bg=fg_c)

    def configure(self, require_redraw: bool = False, **kwargs):
        if "border_color" in kwargs:
            self._border_color = self._check_color_type(kwargs.pop("border_color"))
            require_redraw = True
        super().configure(require_redraw=require_redraw, **kwargs)

    def _on_enter(self, event=0):
        if self._hover is True and self._state == tkinter.NORMAL and len(self._values) > 0:
            hover_c = self._apply_appearance_mode(self._button_hover_color)
            self._canvas.itemconfig("inner_parts", outline=hover_c, fill=hover_c)
            self._text_label.configure(bg=hover_c)

    def _on_leave(self, event=0):
        fg_c = self._apply_appearance_mode(self._fg_color)
        self._canvas.itemconfig("inner_parts", outline=fg_c, fill=fg_c)
        self._text_label.configure(bg=fg_c)


class QuestionMiniMap(ctk.CTkFrame):
    """Mini-map hiển thị thứ tự câu hỏi và trạng thái đã làm ở góc trên bên phải."""

    STATE_COLORS = {
        "unanswered": {
            "fg_color": T.BG_CARD,
            "hover_color": T.BG_HOVER,
            "text_color": T.TEXT_SECONDARY,
            "border_color": T.BORDER_DEFAULT,
        },
        "answered": {
            "fg_color": T.BTN_CHOICE_SELECTED,
            "hover_color": T.BTN_CHOICE_HOVER,
            "text_color": T.TEXT_PRIMARY,
            "border_color": T.TEXT_INFO,
        },
        "correct": {
            "fg_color": T.BTN_CHOICE_CORRECT,
            "hover_color": T.BTN_CHOICE_CORRECT,
            "text_color": T.TEXT_SUCCESS,
            "border_color": T.BTN_CHOICE_CORRECT_BORDER,
        },
        "wrong": {
            "fg_color": T.BTN_CHOICE_WRONG,
            "hover_color": T.BTN_CHOICE_WRONG,
            "text_color": T.TEXT_ERROR,
            "border_color": T.BTN_CHOICE_WRONG_BORDER,
        },
    }

    def __init__(
        self,
        master,
        total: int,
        on_select: Optional[Callable[[int], None]] = None,
        columns: int = 5,
        show_correctness: bool = False,
        **kwargs,
    ):
        super().__init__(
            master,
            fg_color=T.BG_SECONDARY,
            corner_radius=T.CORNER_RADIUS,
            border_width=1,
            border_color=T.BORDER_DEFAULT,
            **kwargs,
        )
        self._total = max(0, int(total))
        self._on_select = on_select
        self._columns = max(1, int(columns))
        self._show_correctness = show_correctness
        self._collapsed = False
        self._buttons: List[ctk.CTkButton] = []

        self.columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        header.columnconfigure(0, weight=1)

        self._title_lbl = ctk.CTkLabel(
            header,
            text="Câu hỏi",
            font=T.FONT_SMALL_BOLD,
            text_color=T.TEXT_PRIMARY,
            anchor="w",
        )
        self._title_lbl.grid(row=0, column=0, sticky="w")

        self._count_lbl = ctk.CTkLabel(
            header,
            text=f"0/{self._total}",
            font=T.FONT_CAPTION_BOLD,
            text_color=T.TEXT_SECONDARY,
        )
        self._count_lbl.grid(row=0, column=1, padx=(8, 6))

        self._toggle_btn = ctk.CTkButton(
            header,
            text="▴",
            command=self._toggle_collapse,
            width=24,
            height=22,
            corner_radius=6,
            font=T.FONT_CAPTION_BOLD,
            fg_color=T.BG_CARD,
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_SECONDARY,
        )
        self._toggle_btn.grid(row=0, column=2)

        # Grid container
        self._body_wrap = ctk.CTkFrame(self, fg_color="transparent")
        self._body_wrap.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self._body_wrap.columnconfigure(0, weight=1)

        rows = (self._total + self._columns - 1) // self._columns if self._total else 1
        if rows > 6:
            grid_host = ctk.CTkScrollableFrame(
                self._body_wrap,
                fg_color="transparent",
                width=self._columns * 38 + 6,
                height=210,
                scrollbar_button_color=T.BG_CARD,
                scrollbar_button_hover_color=T.BTN_PRIMARY,
            )
        else:
            grid_host = ctk.CTkFrame(self._body_wrap, fg_color="transparent")
        grid_host.grid(row=0, column=0, sticky="nsew")

        for i in range(self._total):
            r, c = divmod(i, self._columns)
            cmd = (lambda idx=i: self._on_select(idx)) if self._on_select is not None else None
            btn = ctk.CTkButton(
                grid_host,
                text=str(i + 1),
                command=cmd,
                width=34,
                height=28,
                corner_radius=6,
                font=T.FONT_CAPTION_BOLD,
                fg_color=T.BG_CARD,
                hover_color=T.BG_HOVER if self._on_select is not None else T.BG_CARD,
                text_color=T.TEXT_SECONDARY,
                border_width=1,
                border_color=T.BORDER_DEFAULT,
            )
            btn.grid(row=r, column=c, padx=2, pady=2)
            self._buttons.append(btn)

        # Chú thích màu sắc nhỏ gọn
        legend = ctk.CTkFrame(self._body_wrap, fg_color="transparent")
        legend.grid(row=1, column=0, sticky="ew", pady=(6, 0), padx=2)
        if self._show_correctness:
            items = [
                ("■", T.BTN_PRIMARY, "Đang làm"),
                ("■", T.BTN_CHOICE_CORRECT_BORDER, "Đúng"),
                ("■", T.BTN_CHOICE_WRONG_BORDER, "Sai"),
            ]
        else:
            items = [
                ("■", T.BTN_PRIMARY, "Đang làm"),
                ("■", T.TEXT_INFO, "Đã làm"),
                ("■", T.TEXT_SECONDARY, "Chưa làm"),
            ]
        for idx, (sym, col, lbl) in enumerate(items):
            cell = ctk.CTkFrame(legend, fg_color="transparent")
            cell.grid(row=0, column=idx, padx=(0, 8))
            ctk.CTkLabel(cell, text=sym, font=T.FONT_TINY_BOLD, text_color=col).pack(side="left")
            ctk.CTkLabel(cell, text=f" {lbl}", font=T.FONT_TINY, text_color=T.TEXT_SECONDARY).pack(side="left")

    def _toggle_collapse(self):
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._body_wrap.grid_remove()
            self._toggle_btn.configure(text="▾")
        else:
            self._body_wrap.grid()
            self._toggle_btn.configure(text="▴")

    def update_states(self, current_index: int, states: List[str], answered_count: Optional[int] = None):
        """Cập nhật màu sắc các ô câu hỏi theo trạng thái hiện tại."""
        done = answered_count if answered_count is not None else sum(1 for s in states if s != "unanswered")
        self._count_lbl.configure(text=f"{done}/{self._total}")

        for i, btn in enumerate(self._buttons):
            state = states[i] if i < len(states) else "unanswered"
            style = self.STATE_COLORS.get(state, self.STATE_COLORS["unanswered"])
            is_current = (i == current_index)

            if is_current:
                if state == "unanswered":
                    btn.configure(
                        fg_color=T.BTN_PRIMARY,
                        hover_color=T.BTN_PRIMARY_HOVER if self._on_select is not None else T.BTN_PRIMARY,
                        text_color=T.BTN_PRIMARY_TEXT,
                        border_width=2,
                        border_color=T.BTN_PRIMARY,
                    )
                else:
                    btn.configure(
                        fg_color=style["fg_color"],
                        hover_color=style["hover_color"] if self._on_select is not None else style["fg_color"],
                        text_color=style["text_color"],
                        border_width=2,
                        border_color=T.BTN_PRIMARY,
                    )
            else:
                btn.configure(
                    fg_color=style["fg_color"],
                    hover_color=style["hover_color"] if self._on_select is not None else style["fg_color"],
                    text_color=style["text_color"],
                    border_width=1,
                    border_color=style["border_color"],
                )