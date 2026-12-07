"""
QuizView — Màn hình Làm bài (Kiểm tra) và Xem đáp án (Ôn tập / Review từng câu sau nộp) bằng PySide6.
Hỗ trợ cả Trắc nghiệm và Tự luận, đồng hồ đếm ngược, thanh tiến độ 4px, mini-map 5 cột.
"""

from __future__ import annotations

import time
from typing import Callable, Dict, List, Optional, Union

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from studykit.core.models import Question, QuizMode, UserResponse
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .widgets import (
    Badge,
    Card,
    Divider,
    ExplanationBox,
    HeaderPill,
    OptionCard,
    PrimaryButton,
    QuestionMiniMap,
    SecondaryButton,
    equalize_buttons,
    format_duration,
)

CHOICE_LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"]


class QuizView(QWidget):
    """
    Màn hình làm bài & xem đáp án.
    - review_mode=False: làm bài (Ôn tập hoặc Kiểm tra)
    - review_mode=True: xem lại từng câu sau khi nộp bài Kiểm tra (Màn 3)
    """

    def __init__(
        self,
        session: QuizSession,
        on_finish: Callable[[QuizSession], None],
        on_back: Callable[[], None],
        review_mode: bool = False,
        initial_index: int = 0,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("MainPage")
        self._session = session
        self._on_finish = on_finish
        self._on_back = on_back
        self._review_mode = review_mode

        self._total = len(session.questions)
        self._exam_mode = bool(session.config.exam_mode) and not review_mode
        self._exam_index = max(0, min(initial_index, max(0, self._total - 1)))
        self._exam_answers: Dict[int, Union[int, str]] = {}
        self._essay_textbox: Optional[QPlainTextEdit] = None

        self._time_limit_seconds: Optional[int] = (
            session.config.time_limit_minutes * 60
            if (self._exam_mode and session.config.time_limit_minutes)
            else None
        )
        self._start_monotonic: Optional[float] = time.monotonic() if self._exam_mode else None
        self._elapsed_seconds: int = 0
        self._exam_submitted: bool = False
        self._timer: Optional[QTimer] = None
        self._timer_pill: Optional[HeaderPill] = None

        self._current_q: Optional[Question] = None
        self._answered = False
        self._answer_revealed = False
        self._correct_so_far = 0
        self._option_cards: List[OptionCard] = []
        self._feedback_wrap: Optional[QWidget] = None
        self._essay_answer_wrap: Optional[QWidget] = None
        self._active_dialog: Optional[QDialog] = None

        self._build_ui()
        self._bind_shortcuts()
        self._load_current_question()

        if self._exam_mode:
            self._update_timer_display()
            self._timer = QTimer(self)
            self._timer.setInterval(250)
            self._timer.timeout.connect(self._tick_timer)
            self._timer.start()

    def _bind_shortcuts(self) -> None:
        for i in range(4):
            QShortcut(QKeySequence(str(i + 1)), self, activated=lambda idx=i: self._shortcut_pick(idx))
        QShortcut(QKeySequence("Left"), self, activated=self._prev_question)
        QShortcut(QKeySequence("Right"), self, activated=self._shortcut_next)

    def _shortcut_pick(self, idx: int) -> None:
        if self._review_mode:
            return
        if self._essay_textbox is not None and self._essay_textbox.hasFocus():
            return
        if 0 <= idx < len(self._option_cards) and self._current_q is not None:
            if self._current_q.type == QuizMode.MULTIPLE_CHOICE and (self._exam_mode or not self._answered):
                self._on_mc_answer(idx)

    def _shortcut_next(self) -> None:
        if self._essay_textbox is not None and self._essay_textbox.hasFocus():
            return
        if self._exam_mode or self._review_mode or self._answered or self._answer_revealed:
            self._next_question()

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_topbar())

        self._progress_bar = QProgressBar(self)
        self._progress_bar.setObjectName("QuizTopProgress")
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 1000)
        self._progress_bar.setValue(0)
        root.addWidget(self._progress_bar)

        body_host = QWidget(self)
        body_lay = QHBoxLayout(body_host)
        body_lay.setContentsMargins(24, 18, 24, 10)
        body_lay.setSpacing(24)

        self._scroll = QScrollArea(body_host)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._body_container = QWidget()
        self._body_container.setObjectName("ScrollContent")
        self._body_lay = QVBoxLayout(self._body_container)
        self._body_lay.setContentsMargins(0, 0, 6, 8)
        self._body_lay.setSpacing(10)
        self._scroll.setWidget(self._body_container)
        body_lay.addWidget(self._scroll, 1)

        has_mc = any(q.type == QuizMode.MULTIPLE_CHOICE for q in self._session.questions)
        self._minimap = QuestionMiniMap(
            total=self._total,
            on_select=(self._jump_to_question if (self._exam_mode or self._review_mode) else None),
            columns=5,
            show_correctness=(not self._exam_mode and has_mc),
            parent=body_host,
        )
        body_lay.addWidget(self._minimap, 0, Qt.AlignmentFlag.AlignTop)

        root.addWidget(body_host, 1)
        root.addWidget(self._build_bottombar())

    def _build_topbar(self) -> QWidget:
        bar = QFrame(self)
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(68)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        exit_text = "Tổng kết" if self._review_mode else "Thoát"
        self._exit_btn = SecondaryButton(exit_text, parent=bar, icon_name="arrow-left", compact=True)
        self._exit_btn.setMinimumHeight(40)
        self._exit_btn.clicked.connect(self._on_back if self._review_mode else self._confirm_back)
        lay.addWidget(self._exit_btn)

        lay.addStretch(1)

        center = QWidget(bar)
        c_lay = QVBoxLayout(center)
        c_lay.setContentsMargins(0, 0, 0, 0)
        c_lay.setSpacing(1)
        self._mode_tag_lbl = QLabel(
            "KIỂM TRA" if self._exam_mode else "KẾT QUẢ",
            center,
        )
        self._mode_tag_lbl.setObjectName("HeaderModeTag")
        self._mode_tag_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_lay.addWidget(self._mode_tag_lbl)

        self._progress_label = QLabel("", center)
        self._progress_label.setObjectName("HeaderProgress")
        self._progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_lay.addWidget(self._progress_label)
        lay.addWidget(center)

        lay.addStretch(1)

        if self._exam_mode:
            self._timer_pill = HeaderPill("clock", "00:00", variant="neutral", parent=bar)
            lay.addWidget(self._timer_pill)

            self._status_pill = HeaderPill(None, f"Đã làm: 0/{self._total}", variant="neutral", parent=bar)
            lay.addWidget(self._status_pill)
        else:
            self._status_pill = HeaderPill("check", "0/0", variant="ok", parent=bar)
            lay.addWidget(self._status_pill)

        cur_theme = self._current_theme_mode()
        self._theme_btn = SecondaryButton(
            "",
            parent=bar,
            icon_name="moon" if cur_theme == "light" else "sun",
            icon_only=True,
        )
        self._theme_btn.setToolTip("Đổi chế độ Sáng / Tối")
        self._theme_btn.clicked.connect(self._on_toggle_theme)
        lay.addWidget(self._theme_btn)

        return bar

    def _build_bottombar(self) -> QWidget:
        bar = QWidget(self)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 8, 24, 20)
        lay.setSpacing(14)

        lay.addStretch(1)

        self._prev_btn = SecondaryButton("← Câu trước", parent=bar)
        self._prev_btn.setMinimumWidth(140)
        self._prev_btn.clicked.connect(self._prev_question)
        lay.addWidget(self._prev_btn)

        self._reveal_btn = SecondaryButton("Xem đáp án", parent=bar, icon_name="eye")
        self._reveal_btn.setMinimumWidth(155)
        self._reveal_btn.clicked.connect(self._reveal_essay_answer)
        lay.addWidget(self._reveal_btn)

        self._next_btn = PrimaryButton("Tiếp theo →", parent=bar)
        self._next_btn.setMinimumWidth(160)
        self._next_btn.clicked.connect(self._next_question)
        lay.addWidget(self._next_btn)

        self._submit_exam_btn = PrimaryButton("Nộp bài", parent=bar, icon_name="check", danger=True)
        self._submit_exam_btn.setMinimumWidth(140)
        self._submit_exam_btn.clicked.connect(self._confirm_submit_exam)
        lay.addWidget(self._submit_exam_btn)

        lay.addStretch(1)

        self._prev_btn.hide()
        self._reveal_btn.hide()
        self._next_btn.hide()
        self._submit_exam_btn.hide()
        return bar

    def _current_theme_mode(self) -> str:
        win = self.window()
        if hasattr(win, "get_theme_mode"):
            return win.get_theme_mode()  # type: ignore[no-any-return]
        return T.get_current_theme_name()

    def _on_toggle_theme(self) -> None:
        win = self.window()
        if hasattr(win, "toggle_theme_mode"):
            win.toggle_theme_mode()
        else:
            next_mode = "light" if self._current_theme_mode() == "dark" else "dark"
            T.save_theme_mode(next_mode)
            app = QGuiApplication.instance()
            if app is not None:
                T.apply_theme(app, next_mode)  # type: ignore[arg-type]

    def on_theme_changed(self, mode: str) -> None:
        self._theme_btn.set_icon_name("moon" if mode == "light" else "sun")
        self._exit_btn.refresh_theme()
        self._prev_btn.refresh_theme()
        self._reveal_btn.refresh_theme()
        self._next_btn.refresh_theme()
        self._submit_exam_btn.refresh_theme()
        if self._timer_pill is not None:
            self._timer_pill.refresh_theme()
        self._status_pill.refresh_theme()
        self._minimap.refresh_theme()
        for card in self._option_cards:
            card.refresh_theme()
        if self._current_q is not None and self._answered and not self._exam_mode:
            # Re-render feedback icon color cleanly
            pass

    # ── Timer (chỉ ở chế độ Kiểm tra) ────────────────────────────────────────

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.stop()

    def closeEvent(self, event) -> None:
        self._stop_timer()
        super().closeEvent(event)

    def _update_timer_display(self) -> None:
        if not self._exam_mode or self._timer_pill is None:
            return
        if self._start_monotonic is not None:
            self._elapsed_seconds = max(0, int(time.monotonic() - self._start_monotonic))

        if self._time_limit_seconds is not None:
            remaining = max(0, self._time_limit_seconds - self._elapsed_seconds)
            if remaining <= 60:
                variant = "bad"
            elif remaining <= 300 and self._time_limit_seconds > 300:
                variant = "warn"
            else:
                variant = "neutral"
            self._timer_pill.set_text(format_duration(remaining))
            self._timer_pill.set_variant(variant)
        else:
            self._timer_pill.set_text(format_duration(self._elapsed_seconds))
            self._timer_pill.set_variant("neutral")

    def _tick_timer(self) -> None:
        if not self._exam_mode or self._exam_submitted:
            return
        self._update_timer_display()
        if self._time_limit_seconds is not None and self._elapsed_seconds >= self._time_limit_seconds:
            self._submit_exam(timed_out=True)

    # ── Render câu hỏi ───────────────────────────────────────────────────────

    def _clear_body(self) -> None:
        while self._body_lay.count():
            item = self._body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._option_cards = []
        self._feedback_wrap = None
        self._essay_answer_wrap = None
        self._essay_textbox = None
        self._answered = False
        self._answer_revealed = False
        self._reveal_btn.setEnabled(True)
        self._prev_btn.hide()
        self._reveal_btn.hide()
        self._next_btn.hide()
        self._submit_exam_btn.hide()

    def _exam_answered_count(self) -> int:
        count = 0
        for i in range(self._total):
            val = self._exam_answers.get(i)
            if val is not None and (not isinstance(val, str) or val.strip() != ""):
                count += 1
        return count

    def _set_progress_ratio(self, ratio: float) -> None:
        clamped = max(0.0, min(1.0, ratio))
        self._progress_bar.setValue(round(clamped * 1000))

    def _update_exam_progress(self) -> None:
        answered = self._exam_answered_count()
        self._status_pill.set_text(f"Đã làm: {answered}/{self._total}")
        self._set_progress_ratio(answered / self._total if self._total else 0.0)
        self._update_minimap()

    def _update_minimap(self) -> None:
        if self._exam_mode:
            states: List[str] = []
            for i in range(self._total):
                val = self._exam_answers.get(i)
                is_done = val is not None and (not isinstance(val, str) or val.strip() != "")
                states.append("answered" if is_done else "unanswered")
            self._minimap.update_states(
                current_index=self._exam_index,
                states=states,
                answered_count=self._exam_answered_count(),
            )
            return

        responses = self._session.responses
        states = []
        for i in range(self._total):
            if i < len(responses):
                r = responses[i]
                q_type = self._session.questions[i].type
                if q_type == QuizMode.MULTIPLE_CHOICE:
                    states.append("correct" if r.is_correct else "wrong")
                else:
                    states.append("answered")
            else:
                states.append("unanswered")

        if self._review_mode:
            current_idx = self._exam_index
        elif self._answered or self._answer_revealed:
            current_idx = max(0, self._session.current_index - 1)
        else:
            current_idx = self._session.current_index

        self._minimap.update_states(
            current_index=current_idx,
            states=states,
            answered_count=len(responses),
        )

    def _load_current_question(self) -> None:
        self._clear_body()

        if self._review_mode:
            self._load_review_question()
            return

        if self._exam_mode:
            if not (0 <= self._exam_index < self._total):
                self._finish()
                return
            q = self._session.questions[self._exam_index]
            self._current_q = q
            idx = self._exam_index + 1
            self._progress_label.setText(f"Câu {idx} / {self._total}")
            self._update_exam_progress()

            if q.type == QuizMode.MULTIPLE_CHOICE:
                self._render_mc_question(q)
            else:
                self._render_essay_question(q)

            self._prev_btn.setEnabled(self._exam_index > 0)
            self._next_btn.setText("Tiếp theo →")
            self._next_btn.setEnabled(self._exam_index < self._total - 1)
            self._prev_btn.show()
            self._next_btn.show()
            self._submit_exam_btn.show()
            self._scroll.verticalScrollBar().setValue(0)
            return

        q = self._session.get_next_question()
        if q is None:
            self._finish()
            return

        self._current_q = q
        idx = self._session.current_index + 1
        self._progress_label.setText(f"Câu {idx} / {self._total}")
        self._status_pill.set_text(f"{self._correct_so_far}/{self._session.current_index}")
        self._set_progress_ratio(self._session.current_index / self._total if self._total else 0.0)
        self._update_minimap()

        if q.type == QuizMode.MULTIPLE_CHOICE:
            self._render_mc_question(q)
        else:
            self._render_essay_question(q)
        self._scroll.verticalScrollBar().setValue(0)

    def _load_review_question(self) -> None:
        if not (0 <= self._exam_index < self._total):
            return
        q = self._session.questions[self._exam_index]
        resp = self._session.responses[self._exam_index] if self._exam_index < len(self._session.responses) else None
        self._current_q = q
        idx = self._exam_index + 1
        correct_total = sum(1 for r in self._session.responses if r.is_correct)
        self._progress_label.setText(f"Câu {idx} / {self._total}")
        self._status_pill.set_text(f"{correct_total}/{len(self._session.responses)}")
        self._set_progress_ratio(idx / self._total if self._total else 1.0)
        self._update_minimap()

        if q.type == QuizMode.MULTIPLE_CHOICE:
            self._render_mc_question(q)
            for card in self._option_cards:
                card.set_enabled(False)
            correct_idx = int(q.correct_answer)
            chosen_idx: Optional[int] = None
            if resp is not None and resp.user_answer != "(Chưa trả lời)":
                try:
                    chosen_idx = int(resp.user_answer)
                except ValueError:
                    chosen_idx = None
            for i, card in enumerate(self._option_cards):
                if i == correct_idx:
                    card.set_state("correct")
                elif chosen_idx is not None and i == chosen_idx and chosen_idx != correct_idx:
                    card.set_state("wrong")
            if resp is not None:
                self._show_mc_feedback(resp, chosen_idx, correct_idx)
        else:
            self._render_essay_review(q, resp)

        self._prev_btn.setEnabled(self._exam_index > 0)
        self._prev_btn.show()
        self._next_btn.setText("Xem tổng kết" if self._exam_index >= self._total - 1 else "Tiếp theo →")
        self._next_btn.setEnabled(True)
        self._next_btn.show()
        self._scroll.verticalScrollBar().setValue(0)

    def _render_mc_question(self, q: Question) -> None:
        badge = Badge("TRẮC NGHIỆM", variant="primary", parent=self._body_container)
        self._body_lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        q_card = Card(self._body_container, variant="default", shadow=True)
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(22, 18, 22, 18)
        q_lbl = QLabel(q.content, q_card)
        q_lbl.setObjectName("QuestionText")
        q_lbl.setWordWrap(True)
        q_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        q_lay.addWidget(q_lbl)
        self._body_lay.addWidget(q_card)

        saved_choice = self._exam_answers.get(self._exam_index) if self._exam_mode else None
        for i, choice_text in enumerate(q.choices or []):
            letter = CHOICE_LETTERS[i] if i < len(CHOICE_LETTERS) else str(i)
            card = OptionCard(letter=letter, text=choice_text, parent=self._body_container)
            card.clicked.connect(lambda idx=i: self._on_mc_answer(idx))
            if self._exam_mode and saved_choice is not None and i == saved_choice:
                card.set_state("selected")
            self._option_cards.append(card)
            self._body_lay.addWidget(card)

        self._feedback_wrap = QWidget(self._body_container)
        fb_lay = QVBoxLayout(self._feedback_wrap)
        fb_lay.setContentsMargins(0, 4, 0, 0)
        fb_lay.setSpacing(8)
        self._feedback_wrap.hide()
        self._body_lay.addWidget(self._feedback_wrap)
        self._body_lay.addStretch(1)

    def _render_essay_question(self, q: Question) -> None:
        badge = Badge("TỰ LUẬN", variant="warn", parent=self._body_container)
        self._body_lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        q_card = Card(self._body_container, variant="default", shadow=True)
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(22, 18, 22, 18)
        q_lbl = QLabel(q.content, q_card)
        q_lbl.setObjectName("QuestionText")
        q_lbl.setWordWrap(True)
        q_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        q_lay.addWidget(q_lbl)
        self._body_lay.addWidget(q_card)

        if self._exam_mode:
            hint = QLabel(
                "Nhập câu trả lời của bạn (đáp án mẫu sẽ hiện sau khi nộp bài):",
                self._body_container,
            )
            hint.setObjectName("MutedLabel")
            self._body_lay.addWidget(hint)

            self._essay_textbox = QPlainTextEdit(self._body_container)
            self._essay_textbox.setObjectName("CodeEditor")
            self._essay_textbox.setMinimumHeight(180)
            draft = str(self._exam_answers.get(self._exam_index, ""))
            if draft:
                self._essay_textbox.setPlainText(draft)
            self._essay_textbox.textChanged.connect(
                lambda: (self._save_current_essay_draft(), self._update_exam_progress())
            )
            self._body_lay.addWidget(self._essay_textbox)
            self._body_lay.addStretch(1)
            return

        hint = QLabel(
            'Hãy suy nghĩ câu trả lời, sau đó bấm "Xem đáp án" để kiểm tra.',
            self._body_container,
        )
        hint.setObjectName("MutedLabel")
        self._body_lay.addWidget(hint)

        self._essay_answer_wrap = QWidget(self._body_container)
        ea_lay = QVBoxLayout(self._essay_answer_wrap)
        ea_lay.setContentsMargins(0, 4, 0, 0)
        ea_lay.setSpacing(8)
        self._essay_answer_wrap.hide()
        self._body_lay.addWidget(self._essay_answer_wrap)
        self._body_lay.addStretch(1)

        self._reveal_btn.show()
        self._next_btn.hide()

    def _render_essay_review(self, q: Question, resp: Optional[UserResponse]) -> None:
        badge = Badge("TỰ LUẬN", variant="warn", parent=self._body_container)
        self._body_lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        q_card = Card(self._body_container, variant="default", shadow=True)
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(22, 18, 22, 18)
        q_lbl = QLabel(q.content, q_card)
        q_lbl.setObjectName("QuestionText")
        q_lbl.setWordWrap(True)
        q_lay.addWidget(q_lbl)
        self._body_lay.addWidget(q_card)

        if resp is not None:
            u_lbl = QLabel("BÀI LÀM CỦA BẠN", self._body_container)
            u_lbl.setObjectName("MicroLabel")
            self._body_lay.addWidget(u_lbl)
            self._body_lay.addWidget(ExplanationBox(resp.user_answer, parent=self._body_container))

        a_lbl = QLabel("ĐÁP ÁN MẪU", self._body_container)
        a_lbl.setObjectName("MicroLabel")
        self._body_lay.addWidget(a_lbl)
        self._body_lay.addWidget(ExplanationBox(str(q.correct_answer), parent=self._body_container))

        if q.explanation:
            e_lbl = QLabel("GIẢI THÍCH", self._body_container)
            e_lbl.setObjectName("MicroLabel")
            self._body_lay.addWidget(e_lbl)
            self._body_lay.addWidget(ExplanationBox(q.explanation, parent=self._body_container))

        self._body_lay.addStretch(1)

    # ── Logic trả lời ────────────────────────────────────────────────────────

    def _on_mc_answer(self, chosen_idx: int) -> None:
        if self._review_mode:
            return
        if self._exam_mode:
            self._exam_answers[self._exam_index] = chosen_idx
            for i, card in enumerate(self._option_cards):
                card.set_state("selected" if i == chosen_idx else "default")
            self._update_exam_progress()
            return

        if self._answered or self._current_q is None:
            return
        self._answered = True

        for card in self._option_cards:
            card.set_enabled(False)

        correct_idx = int(self._current_q.correct_answer)
        for i, card in enumerate(self._option_cards):
            if i == correct_idx:
                card.set_state("correct")
            elif i == chosen_idx and chosen_idx != correct_idx:
                card.set_state("wrong")

        response = self._session.submit_answer(chosen_idx)
        if response.is_correct:
            self._correct_so_far += 1

        self._status_pill.set_text(f"{self._correct_so_far}/{self._session.current_index}")
        self._set_progress_ratio(self._session.current_index / self._total if self._total else 1.0)
        self._update_minimap()
        self._show_mc_feedback(response, chosen_idx, correct_idx)

        is_last = self._session.current_index >= self._total
        self._next_btn.setText("Xem kết quả" if is_last else "Tiếp theo →")
        self._next_btn.show()

    def _show_mc_feedback(self, response: UserResponse, chosen: Optional[int], correct: int) -> None:
        if self._feedback_wrap is None:
            return
        lay = self._feedback_wrap.layout()
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        t = T.get_tokens()
        row = QWidget(self._feedback_wrap)
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(2, 4, 2, 0)
        r_lay.setSpacing(8)

        icon_lbl = QLabel(row)
        icon_lbl.setFixedSize(18, 18)
        if response.is_correct:
            icon_lbl.setPixmap(T.svg_pixmap("check", str(t["ok"]), size=18))
            st_lbl = QLabel("Đúng rồi!", row)
            st_lbl.setObjectName("FeedbackCorrect")
        elif chosen is None:
            icon_lbl.setPixmap(T.svg_pixmap("x", str(t["bad"]), size=18))
            correct_letter = CHOICE_LETTERS[correct] if 0 <= correct < len(CHOICE_LETTERS) else str(correct)
            st_lbl = QLabel(f"Chưa trả lời · Đáp án đúng là {correct_letter}", row)
            st_lbl.setObjectName("FeedbackWrong")
        else:
            icon_lbl.setPixmap(T.svg_pixmap("x", str(t["bad"]), size=18))
            correct_letter = CHOICE_LETTERS[correct] if 0 <= correct < len(CHOICE_LETTERS) else str(correct)
            st_lbl = QLabel(f"Chưa đúng · Đáp án đúng là {correct_letter}", row)
            st_lbl.setObjectName("FeedbackWrong")

        r_lay.addWidget(icon_lbl)
        r_lay.addWidget(st_lbl)
        r_lay.addStretch(1)
        lay.addWidget(row)

        if response.explanation:
            exp_title = QLabel("GIẢI THÍCH", self._feedback_wrap)
            exp_title.setObjectName("MicroLabel")
            lay.addWidget(exp_title)
            lay.addWidget(ExplanationBox(response.explanation, parent=self._feedback_wrap))

        self._feedback_wrap.show()

    def _reveal_essay_answer(self) -> None:
        if self._answer_revealed or self._current_q is None or self._essay_answer_wrap is None:
            return
        self._answer_revealed = True
        self._reveal_btn.setEnabled(False)

        lay = self._essay_answer_wrap.layout()
        lay.addWidget(Divider(self._essay_answer_wrap))

        ans_title = QLabel("ĐÁP ÁN MẪU", self._essay_answer_wrap)
        ans_title.setObjectName("MicroLabel")
        lay.addWidget(ans_title)
        lay.addWidget(ExplanationBox(str(self._current_q.correct_answer), parent=self._essay_answer_wrap))

        if self._current_q.explanation:
            exp_title = QLabel("GIẢI THÍCH", self._essay_answer_wrap)
            exp_title.setObjectName("MicroLabel")
            lay.addWidget(exp_title)
            lay.addWidget(ExplanationBox(self._current_q.explanation, parent=self._essay_answer_wrap))

        self._essay_answer_wrap.show()

        self._session.submit_answer("[đã xem đáp án]")
        self._status_pill.set_text(f"{len(self._session.responses)}/{self._total}")
        self._set_progress_ratio(self._session.current_index / self._total if self._total else 1.0)
        self._update_minimap()

        is_last = self._session.current_index >= self._total
        self._next_btn.setText("Xem kết quả" if is_last else "Tiếp theo →")
        self._next_btn.show()

    # ── Điều hướng ───────────────────────────────────────────────────────────

    def _save_current_essay_draft(self) -> None:
        if (
            self._exam_mode
            and self._current_q is not None
            and self._current_q.type == QuizMode.ESSAY
            and self._essay_textbox is not None
        ):
            txt = self._essay_textbox.toPlainText().strip()
            if txt:
                self._exam_answers[self._exam_index] = txt
            else:
                self._exam_answers.pop(self._exam_index, None)

    def _jump_to_question(self, target_idx: int) -> None:
        if not (self._exam_mode or self._review_mode):
            return
        if not (0 <= target_idx < self._total) or target_idx == self._exam_index:
            return
        self._save_current_essay_draft()
        self._exam_index = target_idx
        self._load_current_question()

    def _prev_question(self) -> None:
        if not (self._exam_mode or self._review_mode):
            return
        self._save_current_essay_draft()
        if self._exam_index > 0:
            self._exam_index -= 1
            self._load_current_question()

    def _next_question(self) -> None:
        if self._review_mode:
            if self._exam_index < self._total - 1:
                self._exam_index += 1
                self._load_current_question()
            else:
                self._on_back()
            return

        if self._exam_mode:
            self._save_current_essay_draft()
            if self._exam_index < self._total - 1:
                self._exam_index += 1
                self._load_current_question()
            return

        if self._session.current_index >= self._total:
            self._finish()
        else:
            self._load_current_question()

    def _confirm_submit_exam(self) -> None:
        self._save_current_essay_draft()
        answered = self._exam_answered_count()
        unanswered = self._total - answered

        if unanswered > 0:
            msg = (
                f"Bạn đã trả lời {answered}/{self._total} câu "
                f"(còn {unanswered} câu chưa trả lời).\n"
                "Bạn có chắc chắn muốn nộp bài?"
            )
        else:
            msg = (
                f"Bạn đã hoàn thành tất cả {self._total} câu.\n"
                "Xác nhận nộp bài để xem điểm và đáp án?"
            )

        dlg = QDialog(self)
        self._active_dialog = dlg
        dlg.setWindowTitle("Xác nhận nộp bài")
        dlg.setFixedWidth(400)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        title = QLabel("Xác nhận nộp bài", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

        body = QLabel(msg, dlg)
        body.setObjectName("BodyLabel")
        body.setWordWrap(True)
        lay.addWidget(body)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cont_btn = SecondaryButton("Làm tiếp", parent=dlg)
        cont_btn.clicked.connect(dlg.reject)
        btns.addWidget(cont_btn)

        sub_btn = PrimaryButton("Nộp bài", parent=dlg, icon_name="check", danger=True)
        sub_btn.clicked.connect(lambda: (dlg.accept(), self._submit_exam()))
        btns.addWidget(sub_btn)
        equalize_buttons(cont_btn, sub_btn)
        lay.addLayout(btns)

        dlg.exec()
        self._active_dialog = None

    def _submit_exam(self, timed_out: bool = False) -> None:
        if self._exam_submitted:
            return
        self._exam_submitted = True
        self._stop_timer()
        if self._active_dialog is not None:
            try:
                self._active_dialog.reject()
            except Exception:
                pass
            self._active_dialog = None
        self._save_current_essay_draft()

        if self._start_monotonic is not None:
            elapsed = max(0, int(time.monotonic() - self._start_monotonic))
        else:
            elapsed = self._elapsed_seconds
        if timed_out and self._time_limit_seconds is not None:
            elapsed = self._time_limit_seconds

        self._session.submit_exam(
            self._exam_answers,
            elapsed_seconds=elapsed,
            timed_out=timed_out,
        )
        self._finish()

    def _finish(self) -> None:
        self._stop_timer()
        self._set_progress_ratio(1.0)
        self._on_finish(self._session)

    def _confirm_back(self) -> None:
        dlg = QDialog(self)
        self._active_dialog = dlg
        dlg.setWindowTitle("Xác nhận thoát")
        dlg.setMinimumWidth(380)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        title = QLabel("Xác nhận thoát", dlg)
        title.setObjectName("SectionHeading")
        lay.addWidget(title)

        body = QLabel("Bạn chắc chắn muốn thoát?\nTiến độ hiện tại sẽ không được lưu.", dlg)
        body.setObjectName("BodyLabel")
        body.setWordWrap(True)
        lay.addWidget(body)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cont_btn = SecondaryButton("Tiếp tục làm", parent=dlg)
        cont_btn.clicked.connect(dlg.reject)
        btns.addWidget(cont_btn)

        exit_btn = PrimaryButton("Thoát", parent=dlg, danger=True)
        exit_btn.clicked.connect(lambda: (dlg.accept(), self._stop_timer(), self._on_back()))
        btns.addWidget(exit_btn)
        equalize_buttons(cont_btn, exit_btn)
        lay.addLayout(btns)

        dlg.exec()
        self._active_dialog = None
