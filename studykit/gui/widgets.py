"""
Các widget tái sử dụng cho Exam Kit (PySide6).
Tất cả màu sắc đọc từ theme tokens (`studykit.gui.theme`) và dùng QSS dynamic properties.
"""

from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Property, QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QTextLayout, QTextOption
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme as T


def format_duration(seconds: int) -> str:
    """Định dạng số giây thành MM:SS (hoặc HH:MM:SS nếu >= 1 giờ)."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def repolish(widget: QWidget) -> None:
    """Ép Qt tính lại QSS khi thay đổi thuộc tính động (property)."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def equalize_buttons(*buttons: QPushButton) -> None:
    """Đặt cùng kích thước (rộng x cao) để các nút cạnh nhau đồng đều."""
    if not buttons:
        return
    for btn in buttons:
        btn.ensurePolished()
    target_w = max(btn.sizeHint().width() for btn in buttons)
    target_h = max(btn.sizeHint().height() for btn in buttons)
    for btn in buttons:
        btn.setFixedSize(target_w, target_h)


def apply_card_shadow(widget: QWidget, blur: int = 26, offset_y: int = 4) -> QGraphicsDropShadowEffect:
    """Gắn hiệu ứng đổ bóng nhẹ (blur lớn, độ mờ thấp) cho Card."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    r, g, b, a = T.get_tokens()["shadow"]  # type: ignore[misc]
    effect.setColor(QColor(r, g, b, a))
    widget.setGraphicsEffect(effect)
    return effect


class Card(QFrame):
    """Khung card bo góc 16-18px với đổ bóng nhẹ và hỗ trợ variant ('default'|'soft'|'chip'|'banner'|'mono')."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        variant: str = "default",
        shadow: bool = True,
    ):
        super().__init__(parent)
        self.setObjectName("Card")
        self._variant = variant
        self._shadow_effect: Optional[QGraphicsDropShadowEffect] = None
        if variant != "default":
            self.setProperty("variant", variant)
        if shadow and variant == "default":
            self._shadow_effect = apply_card_shadow(self)

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self.setProperty("variant", None if variant == "default" else variant)
        repolish(self)

    def refresh_theme(self) -> None:
        if self._shadow_effect is not None:
            r, g, b, a = T.get_tokens()["shadow"]  # type: ignore[misc]
            self._shadow_effect.setColor(QColor(r, g, b, a))
        repolish(self)


class PrimaryButton(QPushButton):
    """Nút chính bo 12px, cao 44px, chữ trắng; hỗ trợ icon SVG và chế độ danger (#E11D48)."""

    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        icon_name: Optional[str] = None,
        danger: bool = False,
        icon_size: int = 18,
    ):
        super().__init__(text, parent)
        self.setObjectName("PrimaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(44)
        self._icon_name = icon_name
        self._danger = danger
        self._icon_size = icon_size
        if danger:
            self.setProperty("danger", "true")
        self.refresh_theme()

    def set_danger(self, danger: bool) -> None:
        self._danger = danger
        self.setProperty("danger", "true" if danger else None)
        repolish(self)

    def set_icon_name(self, icon_name: Optional[str]) -> None:
        self._icon_name = icon_name
        self.refresh_theme()

    def refresh_theme(self) -> None:
        if self._icon_name:
            self.setIcon(T.svg_icon(self._icon_name, "#FFFFFF"))
            self.setIconSize(QSize(self._icon_size, self._icon_size))
        else:
            self.setIcon(self.icon() if not self._icon_name else self.icon())
        repolish(self)


class SecondaryButton(QPushButton):
    """Nút phụ bo 12px, hỗ trợ dạng tiêu chuẩn (44px), compact (36px) hoặc chỉ có icon (40x40)."""

    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        icon_name: Optional[str] = None,
        compact: bool = False,
        icon_only: bool = False,
        icon_size: int = 18,
        muted_icon: bool = False,
    ):
        super().__init__(text, parent)
        self.setObjectName("SecondaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._muted_icon = muted_icon
        if icon_only:
            self.setProperty("iconOnly", "true")
            self.setFixedSize(40, 40)
        elif compact:
            self.setProperty("compact", "true")
            self.setMinimumHeight(36)
        else:
            self.setMinimumHeight(44)
        self.refresh_theme()

    def set_icon_name(self, icon_name: Optional[str]) -> None:
        self._icon_name = icon_name
        self.refresh_theme()

    def refresh_theme(self) -> None:
        if self._icon_name:
            tokens = T.get_tokens()
            col = str(tokens["muted"] if self._muted_icon else tokens["ink"])
            self.setIcon(T.svg_icon(self._icon_name, col))
            self.setIconSize(QSize(self._icon_size, self._icon_size))
        repolish(self)


class Badge(QLabel):
    """Nhãn pill hiển thị loại đề hoặc trạng thái ('primary'|'soft'|'ok'|'bad'|'warn'|'neutral')."""

    def __init__(
        self,
        text: str = "",
        variant: str = "primary",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(text, parent)
        self.setObjectName("Badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setProperty("variant", variant)

    def set_variant(self, variant: str) -> None:
        self.setProperty("variant", variant)
        repolish(self)


class HeaderPill(QFrame):
    """Pill hiển thị trạng thái trên Header (đồng hồ, số câu đã làm, số câu đúng)."""

    def __init__(
        self,
        icon_name: Optional[str],
        text: str = "",
        variant: str = "neutral",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("HeaderPill")
        self._icon_name = icon_name
        self._variant = variant
        if variant != "neutral":
            self.setProperty("variant", variant)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(7)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(16, 16)
        if not icon_name:
            self._icon_lbl.hide()
        layout.addWidget(self._icon_lbl)

        self._text_lbl = QLabel(text, self)
        layout.addWidget(self._text_lbl)

        self.setFixedHeight(36)
        self.refresh_theme()

    def set_text(self, text: str) -> None:
        self._text_lbl.setText(text)

    def text(self) -> str:
        return self._text_lbl.text()

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self.setProperty("variant", None if variant == "neutral" else variant)
        self.refresh_theme()

    def refresh_theme(self) -> None:
        t = T.get_tokens()
        color_map = {
            "ok": str(t["ok"]),
            "warn": str(t["warn"]),
            "bad": str(t["bad"]),
            "neutral": str(t["ink"]),
        }
        fg = color_map.get(self._variant, str(t["ink"]))
        if self._icon_name:
            icon_col = str(t["primary"]) if (self._variant == "neutral" and self._icon_name == "clock") else fg
            self._icon_lbl.setPixmap(T.svg_pixmap(self._icon_name, icon_col, size=16))
            self._icon_lbl.show()
        else:
            self._icon_lbl.hide()
        self._text_lbl.setStyleSheet(f"color: {fg}; font-weight: 600; background: transparent;")
        repolish(self)


class Switch(QAbstractButton):
    """Công tắc bật/tắt mượt mà theo theme, hỗ trợ bàn phím (Space/Enter) và focus ring."""

    def __init__(self, parent: Optional[QWidget] = None, checked: bool = False):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._thumb_pos: float = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumb_pos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setChecked(checked)
        self.toggled.connect(self._animate_to)

    def _get_thumb_pos(self) -> float:
        return self._thumb_pos

    def _set_thumb_pos(self, val: float) -> None:
        self._thumb_pos = val
        self.update()

    thumb_pos = Property(float, _get_thumb_pos, _set_thumb_pos)

    def _animate_to(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._thumb_pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        if not self._anim.state() == QPropertyAnimation.State.Running:
            self._thumb_pos = 1.0 if checked else 0.0
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def paintEvent(self, _event) -> None:
        t = T.get_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self.hasFocus():
            pen = QPen(QColor(str(t["focus_ring"])), 2)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 12, 12)

        track_rect = QRectF(3, 3, self.width() - 6, self.height() - 6)
        if not self.isEnabled():
            track_color = QColor(str(t["line"]))
        elif self.isChecked():
            track_color = QColor(str(t["primary"]))
        else:
            track_color = QColor(str(t["switch_track"]))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(track_rect, track_rect.height() / 2, track_rect.height() / 2)

        margin = 3.0
        diameter = track_rect.height() - margin * 2
        x_start = track_rect.left() + margin
        x_end = track_rect.right() - margin - diameter
        x = x_start + (x_end - x_start) * self._thumb_pos
        y = track_rect.top() + margin

        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, y, diameter, diameter))


class Segmented(QFrame):
    """Control phân đoạn dạng pill ('Ôn tập | Kiểm tra', 'Trắc nghiệm | Tự luận')."""

    changed = Signal(str)

    def __init__(
        self,
        options: List[str],
        default: Optional[str] = None,
        on_change: Optional[Callable[[str], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("SegmentedContainer")
        self._options = list(options)
        self._buttons: dict[str, QPushButton] = {}
        self._value = default if default in self._options else (self._options[0] if self._options else "")
        if on_change is not None:
            self.changed.connect(on_change)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(4)

        for opt in self._options:
            btn = QPushButton(opt, self)
            btn.setObjectName("SegmentBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _=False, v=opt: self.set_value(v, emit=True))
            layout.addWidget(btn)
            self._buttons[opt] = btn

        self._sync_buttons()

    def value(self) -> str:
        return self._value

    def set_value(self, value: str, emit: bool = False) -> None:
        if value not in self._buttons:
            return
        changed = value != self._value
        self._value = value
        self._sync_buttons()
        if emit and changed:
            self.changed.emit(value)

    def _sync_buttons(self) -> None:
        for opt, btn in self._buttons.items():
            btn.setProperty("active", "true" if opt == self._value else "false")
            repolish(btn)


class ThemedComboBox(QComboBox):
    """QComboBox vẽ mũi tên SVG chevron-down sắc nét ở mọi DPI và tùy chọn icon đầu dòng."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        leading_icon: Optional[str] = None,
    ):
        super().__init__(parent)
        self._leading_icon = leading_icon
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_leading_icon(self, icon_name: Optional[str]) -> None:
        self._leading_icon = icon_name
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        t = T.get_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        col = str(t["muted"])
        arrow_rect = QRectF(self.width() - 24, (self.height() - 14) / 2, 14, 14)
        T.svg_icon("chevron-down", col).paint(p, arrow_rect.toRect())
        if self._leading_icon:
            lead_rect = QRectF(12, (self.height() - 15) / 2, 15, 15)
            T.svg_icon(self._leading_icon, col).paint(p, lead_rect.toRect())


class QuestionButton(QPushButton):
    """Ô số câu hỏi 44x44 bo 12px dùng property động `state` và `current`."""

    def __init__(self, number: int, parent: Optional[QWidget] = None):
        super().__init__(str(number), parent)
        self.setObjectName("QuestionButton")
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._state = "unanswered"
        self._current = False
        self.setProperty("state", "unanswered")
        self.setProperty("current", "false")

    def set_state(self, state: str, current: bool = False) -> None:
        """state: 'unanswered' | 'answered' | 'correct' | 'wrong'"""
        if state == self._state and current == self._current:
            return
        self._state = state
        self._current = current
        self.setProperty("state", state)
        self.setProperty("current", "true" if current else "false")
        repolish(self)


class OptionCard(QFrame):
    """
    Thẻ phương án đáp án A–D tự xuống dòng.
    Trạng thái động: 'default' | 'selected' | 'correct' | 'wrong'.
    """

    clicked = Signal()

    def __init__(
        self,
        letter: str,
        text: str,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("OptionCard")
        self.letter = letter
        self._state = "default"
        self._enabled = True
        self._hovered = False

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty("state", "default")
        self.setProperty("hovered", "false")
        self.setProperty("focused", "false")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        self._letter_lbl = QLabel(letter, self)
        self._letter_lbl.setObjectName("OptionLetter")
        self._letter_lbl.setFixedSize(34, 34)
        self._letter_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._letter_lbl.setProperty("state", "default")
        layout.addWidget(self._letter_lbl, 0, Qt.AlignmentFlag.AlignTop)

        self._text_lbl = QLabel(text, self)
        self._text_lbl.setObjectName("OptionText")
        self._text_lbl.setWordWrap(True)
        self._text_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._text_lbl.setProperty("state", "default")
        layout.addWidget(self._text_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        self._status_icon = QLabel(self)
        self._status_icon.setFixedSize(20, 20)
        self._status_icon.hide()
        layout.addWidget(self._status_icon, 0, Qt.AlignmentFlag.AlignVCenter)

    def option_state(self) -> str:
        return self._state

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self._enabled else Qt.CursorShape.ArrowCursor
        )
        if not self._enabled and self._hovered:
            self._hovered = False
            self.setProperty("hovered", "false")
            repolish(self)

    def set_state(self, state: str) -> None:
        """state: 'default' | 'selected' | 'correct' | 'wrong'"""
        if state not in ("default", "selected", "correct", "wrong"):
            state = "default"
        self._state = state
        self.setProperty("state", state)
        self._letter_lbl.setProperty("state", state)
        self._text_lbl.setProperty("state", state)
        self._sync_status_icon()
        repolish(self)
        repolish(self._letter_lbl)
        repolish(self._text_lbl)

    def _sync_status_icon(self) -> None:
        t = T.get_tokens()
        if self._state == "correct":
            self._status_icon.setPixmap(T.svg_pixmap("check", str(t["ok"]), size=20))
            self._status_icon.show()
        elif self._state == "wrong":
            self._status_icon.setPixmap(T.svg_pixmap("x", str(t["bad"]), size=20))
            self._status_icon.show()
        else:
            self._status_icon.hide()

    def refresh_theme(self) -> None:
        self._sync_status_icon()
        repolish(self)
        repolish(self._letter_lbl)
        repolish(self._text_lbl)

    def enterEvent(self, event) -> None:
        if self._enabled and not self._hovered:
            self._hovered = True
            self.setProperty("hovered", "true")
            repolish(self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered:
            self._hovered = False
            self.setProperty("hovered", "false")
            repolish(self)
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:
        self.setProperty("focused", "true")
        repolish(self)
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self.setProperty("focused", "false")
        repolish(self)
        super().focusOutEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self._enabled
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._enabled and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class _LegendDot(QWidget):
    def __init__(self, color_key: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._color_key = color_key
        self.setFixedSize(8, 8)

    def paintEvent(self, _event) -> None:
        t = T.get_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(str(t[self._color_key])))
        p.drawEllipse(0, 0, 8, 8)


class QuestionMiniMap(Card):
    """Bảng số câu 5 cột (QuestionButton 44px, bo 12px) với chú giải màu và nút thu gọn/mở rộng."""

    def __init__(
        self,
        total: int,
        on_select: Optional[Callable[[int], None]] = None,
        columns: int = 5,
        show_correctness: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent=parent, variant="default", shadow=True)
        self.setObjectName("QuestionMiniMap")
        self._total = max(0, int(total))
        self._on_select = on_select
        self._columns = max(1, int(columns))
        self._show_correctness = show_correctness
        self._collapsed = False
        self._buttons: List[QuestionButton] = []

        self.setFixedWidth(312)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._title_lbl = QLabel("Câu hỏi", self)
        self._title_lbl.setObjectName("MiniMapTitle")
        header.addWidget(self._title_lbl)
        header.addStretch(1)

        self._count_lbl = QLabel(f"0/{self._total}", self)
        self._count_lbl.setObjectName("MiniMapMeta")
        header.addWidget(self._count_lbl)

        self._toggle_btn = QPushButton(self)
        self._toggle_btn.setObjectName("IconMiniBtn")
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.setToolTip("Thu gọn bảng câu hỏi")
        self._toggle_btn.clicked.connect(self._toggle_collapse)
        header.addWidget(self._toggle_btn)
        root.addLayout(header)

        self._body_wrap = QWidget(self)
        body_lay = QVBoxLayout(self._body_wrap)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(14)

        rows = (self._total + self._columns - 1) // self._columns if self._total else 1
        needs_scroll = rows > 6

        grid_container = QWidget(self._body_wrap)
        grid_container.setObjectName("ScrollContent")
        grid = QGridLayout(grid_container)
        grid.setContentsMargins(0, 2, 10 if needs_scroll else 0, 2)
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(7)

        for i in range(self._total):
            r, c = divmod(i, self._columns)
            btn = QuestionButton(i + 1, grid_container)
            if self._on_select is not None:
                btn.clicked.connect(lambda _=False, idx=i: self._on_select(idx))
            else:
                btn.setCursor(Qt.CursorShape.ArrowCursor)
            grid.addWidget(btn, r, c)
            self._buttons.append(btn)

        if needs_scroll:
            scroll = QScrollArea(self._body_wrap)
            scroll.setObjectName("MiniMapScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(grid_container)
            scroll.setFixedHeight(310)
            body_lay.addWidget(scroll)
        else:
            body_lay.addWidget(grid_container)

        legend = QHBoxLayout()
        legend.setContentsMargins(2, 0, 2, 0)
        legend.setSpacing(12)
        if self._show_correctness:
            items = [("primary", "Đang làm"), ("ok", "Đúng"), ("bad", "Sai")]
        else:
            items = [("primary", "Đang làm"), ("ok", "Đã làm"), ("muted", "Chưa làm")]
        for color_key, label_text in items:
            item_w = QWidget(self._body_wrap)
            item_l = QHBoxLayout(item_w)
            item_l.setContentsMargins(0, 0, 0, 0)
            item_l.setSpacing(5)
            item_l.addWidget(_LegendDot(color_key, item_w))
            lbl = QLabel(label_text, item_w)
            lbl.setObjectName("MiniMapMeta")
            item_l.addWidget(lbl)
            legend.addWidget(item_w)
        legend.addStretch(1)
        body_lay.addLayout(legend)

        root.addWidget(self._body_wrap)
        self.refresh_theme()

    def _toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self._body_wrap.setVisible(not self._collapsed)
        self._toggle_btn.setToolTip(
            "Mở rộng bảng câu hỏi" if self._collapsed else "Thu gọn bảng câu hỏi"
        )
        self._sync_toggle_icon()

    def _sync_toggle_icon(self) -> None:
        t = T.get_tokens()
        icon_name = "chevron-down" if self._collapsed else "chevron-up"
        self._toggle_btn.setIcon(T.svg_icon(icon_name, str(t["muted"])))
        self._toggle_btn.setIconSize(QSize(15, 15))

    def refresh_theme(self) -> None:
        super().refresh_theme()
        self._sync_toggle_icon()
        for btn in self._buttons:
            repolish(btn)

    def update_states(
        self,
        current_index: int,
        states: List[str],
        answered_count: Optional[int] = None,
    ) -> None:
        done = (
            answered_count
            if answered_count is not None
            else sum(1 for s in states if s != "unanswered")
        )
        self._count_lbl.setText(f"{done}/{self._total}")
        for i, btn in enumerate(self._buttons):
            state = states[i] if i < len(states) else "unanswered"
            btn.set_state(state, current=(i == current_index))


class ExplanationBox(Card):
    """Khung giải thích đáp án dùng font JetBrains Mono."""

    def __init__(self, text: str, parent: Optional[QWidget] = None):
        super().__init__(parent=parent, variant="mono", shadow=False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self._lbl = QLabel(text, self)
        self._lbl.setObjectName("ExplanationText")
        self._lbl.setWordWrap(True)
        self._lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._lbl)


class Divider(QFrame):
    """Đường kẻ ngang phân cách 1px theo theme."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.HLine)
        self.setFixedHeight(1)
        self.refresh_theme()

    def refresh_theme(self) -> None:
        t = T.get_tokens()
        self.setStyleSheet(f"background-color: {t['line']}; border: none;")


class WrappingLabel(QLabel):
    """QLabel tự xuống dòng cả trong chuỗi dài không khoảng trắng mà không kéo giãn layout cha."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.updateGeometry()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
            QEvent.Type.ContentsRectChange,
            QEvent.Type.LayoutDirectionChange,
        ):
            self.updateGeometry()

    def hasHeightForWidth(self) -> bool:
        return True

    def _content_offsets(self) -> tuple[int, int]:
        self.ensurePolished()
        cr = self.contentsRect()
        if cr.isValid() and self.width() > 0:
            pad_x = max(0, self.width() - cr.width())
            pad_y = max(0, self.height() - cr.height())
            return pad_x, pad_y
        m = self.contentsMargins()
        return m.left() + m.right(), m.top() + m.bottom()

    def _build_text_layout(self, avail_width: int) -> tuple[QTextLayout, int]:
        self.ensurePolished()
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        opt.setAlignment(self.alignment())
        text = self.text().replace("\n", "\u2028")
        tl = QTextLayout(text, self.font())
        tl.setTextOption(opt)
        tl.beginLayout()
        y = 0.0
        w = max(1, avail_width)
        while True:
            line = tl.createLine()
            if not line.isValid():
                break
            line.setLineWidth(w)
            line.setPosition(QPointF(0.0, y))
            y += line.height()
        tl.endLayout()
        min_h = self.fontMetrics().height()
        return tl, max(min_h, int(round(y)))

    def heightForWidth(self, width: int) -> int:
        pad_x, pad_y = self._content_offsets()
        _, text_h = self._build_text_layout(max(1, width - pad_x))
        return text_h + pad_y

    def sizeHint(self) -> QSize:
        w = self.width() if self.width() > 0 else 240
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self) -> QSize:
        _pad_x, pad_y = self._content_offsets()
        return QSize(0, self.fontMetrics().height() + pad_y)

    def paintEvent(self, _event) -> None:
        cr = self.contentsRect()
        if cr.width() <= 0 or cr.height() <= 0:
            return
        tl, _ = self._build_text_layout(cr.width())
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        tl.draw(p, QPointF(float(cr.left()), float(cr.top())))
