"""
ResultView — Màn hình tổng kết sau khi hoàn thành quiz / kiểm tra (PySide6).
Hiển thị điểm tổng quan, danh sách câu sai hoặc toàn bộ bài làm, và cho phép mở
Màn 3 (xem đáp án từng câu tương tác).
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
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
    PrimaryButton,
    SecondaryButton,
    Segmented,
    format_duration,
)

CHOICE_LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"]


def _format_mc_value(
    raw_val: str,
    question: Optional[Question] = None,
    include_text: bool = True,
    choices: Optional[List[str]] = None,
) -> str:
    """Chuyển index lựa chọn ('0', '1'...) thành 'A' hoặc 'A. Nội dung phương án'."""
    if raw_val == "(Chưa trả lời)":
        return raw_val
    try:
        idx = int(raw_val)
        letter = CHOICE_LETTERS[idx] if 0 <= idx < len(CHOICE_LETTERS) else str(idx)
        opts = choices if choices is not None else (question.choices if question is not None else None)
        if include_text and opts and 0 <= idx < len(opts):
            return f"{letter}. {opts[idx]}"
        return letter
    except (ValueError, TypeError):
        return raw_val


class ResultView(QWidget):
    """Màn hình kết quả: tổng quan điểm, lọc câu đúng/sai, mở xem từng câu."""

    def __init__(
        self,
        session: QuizSession,
        on_home: Callable[[], None],
        on_retry: Callable[[], None],
        on_review_question: Optional[Callable[[int], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("MainPage")
        self._session = session
        self._on_home = on_home
        self._on_retry = on_retry
        self._on_review_question = on_review_question

        self._result = session.get_result()
        self._mode = session.config.mode
        self._exam_mode = bool(session.config.exam_mode)
        self._question_map: Dict[str, Question] = {q.id: q for q in session.questions}
        self._review_list_lay: Optional[QVBoxLayout] = None
        self._cards: List[Card] = []

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_topbar())

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        container.setObjectName("ScrollContent")
        body = QVBoxLayout(container)
        body.setContentsMargins(24, 22, 24, 24)
        body.setSpacing(18)

        self._build_score_card(body)
        if self._exam_mode:
            self._build_exam_review(body)
        else:
            self._build_wrong_list(body)

        body.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

    def _build_topbar(self) -> QWidget:
        bar = QFrame(self)
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(68)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(10)

        self._home_btn = SecondaryButton("Về trang chủ", parent=bar, icon_name="arrow-left", compact=True)
        self._home_btn.setMinimumHeight(40)
        self._home_btn.clicked.connect(self._on_home)
        lay.addWidget(self._home_btn)

        lay.addStretch(1)

        title = QLabel("Kết quả kiểm tra" if self._exam_mode else "Kết quả", bar)
        title.setObjectName("HeaderProgress")
        lay.addWidget(title)

        lay.addStretch(1)

        if self._on_review_question is not None and self._session.responses:
            self._detail_btn = SecondaryButton("Xem từng câu", parent=bar, icon_name="eye", compact=True)
            self._detail_btn.setMinimumHeight(40)
            self._detail_btn.clicked.connect(lambda: self._on_review_question(0))
            lay.addWidget(self._detail_btn)
        else:
            self._detail_btn = None

        self._retry_btn = PrimaryButton("Làm lại", parent=bar, icon_name="rotate-ccw")
        self._retry_btn.setMinimumHeight(40)
        self._retry_btn.clicked.connect(self._on_retry)
        lay.addWidget(self._retry_btn)

        cur = self._current_theme_mode()
        self._theme_btn = SecondaryButton(
            "",
            parent=bar,
            icon_name="moon" if cur == "light" else "sun",
            icon_only=True,
        )
        self._theme_btn.setToolTip("Đổi chế độ Sáng / Tối")
        self._theme_btn.clicked.connect(self._on_toggle_theme)
        lay.addWidget(self._theme_btn)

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
        self._home_btn.refresh_theme()
        self._retry_btn.refresh_theme()
        if self._detail_btn is not None:
            self._detail_btn.refresh_theme()
        for card in self._cards:
            card.refresh_theme()

    def _build_score_card(self, parent_lay: QVBoxLayout) -> None:
        r = self._result
        t = T.get_tokens()
        is_essay_exam = self._exam_mode and self._mode == QuizMode.ESSAY
        is_perfect = (not is_essay_exam) and (r.correct_count == r.total_questions)

        card = Card(self, variant="default", shadow=True)
        self._cards.append(card)
        outer = QVBoxLayout(card)
        outer.setContentsMargins(24, 22, 24, 22)
        outer.setSpacing(12)

        row = QHBoxLayout()
        row.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(4)

        cap = QLabel("KẾT QUẢ BÀI KIỂM TRA" if self._exam_mode else "KẾT QUẢ BÀI LÀM", card)
        cap.setObjectName("MicroLabel")
        left.addWidget(cap)

        if is_essay_exam:
            answered = sum(1 for resp in self._session.responses if resp.user_answer != "(Chưa trả lời)")
            big_text = f"{answered}/{r.total_questions}"
            score_color = str(t["primary"])
            sub_text = "câu đã trả lời · Đối chiếu đáp án mẫu bên dưới"
        else:
            big_text = r.score_string
            if is_perfect:
                score_color = str(t["ok"])
            elif r.total_questions > 0 and r.correct_count >= r.total_questions * 0.6:
                score_color = str(t["warn"])
            else:
                score_color = str(t["bad"])

            if self._mode == QuizMode.MULTIPLE_CHOICE and r.total_questions > 0:
                score_10 = (r.correct_count / r.total_questions) * 10
                pct = round((r.correct_count / r.total_questions) * 100)
                sub_text = f"câu đúng  ·  Điểm: {score_10:.1f} / 10  ({pct}%)"
            else:
                sub_text = "câu đã hoàn thành"

        big_lbl = QLabel(big_text, card)
        big_lbl.setObjectName("ScoreBig")
        big_lbl.setStyleSheet(f"color: {score_color};")
        left.addWidget(big_lbl)

        sub_lbl = QLabel(sub_text, card)
        sub_lbl.setObjectName("MutedLabel")
        left.addWidget(sub_lbl)

        if self._exam_mode and r.elapsed_seconds is not None:
            time_text = f"Thời gian làm bài: {format_duration(r.elapsed_seconds)}"
            if r.time_limit_seconds is not None:
                time_text += f" / {format_duration(r.time_limit_seconds)}"
            if r.timed_out:
                time_text += "  ·  Hết giờ (tự động nộp bài)"
            t_lbl = QLabel(time_text, card)
            t_lbl.setObjectName("MutedLabel")
            if r.timed_out:
                t_lbl.setStyleSheet(f"color: {t['warn']}; font-weight: 600;")
            left.addWidget(t_lbl)

        row.addLayout(left, 1)

        # Right stat chips
        right = QHBoxLayout()
        right.setSpacing(10)
        right.addWidget(self._stat_chip(card, "Tổng câu", str(r.total_questions), str(t["ink"])))
        if is_essay_exam:
            answered = sum(1 for resp in self._session.responses if resp.user_answer != "(Chưa trả lời)")
            unanswered = r.total_questions - answered
            right.addWidget(self._stat_chip(card, "Đã làm", str(answered), str(t["ok"])))
            right.addWidget(
                self._stat_chip(card, "Chưa làm", str(unanswered), str(t["warn"] if unanswered else t["muted"]))
            )
        else:
            wrong_count = len(r.wrong_responses)
            right.addWidget(self._stat_chip(card, "Đúng", str(r.correct_count), str(t["ok"])))
            right.addWidget(
                self._stat_chip(card, "Sai", str(wrong_count), str(t["bad"] if wrong_count else t["muted"]))
            )
        row.addLayout(right)
        outer.addLayout(row)

        if is_perfect:
            badge = Badge("Hoàn hảo — 100% chính xác!", variant="ok", parent=card)
            outer.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        parent_lay.addWidget(card)

    def _stat_chip(self, parent: QWidget, label: str, value: str, color: str) -> Card:
        chip = Card(parent, variant="chip", shadow=False)
        chip.setFixedWidth(96)
        lay = QVBoxLayout(chip)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(2)

        val_lbl = QLabel(value, chip)
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        val_lbl.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 700; background: transparent;")
        lay.addWidget(val_lbl)

        txt_lbl = QLabel(label, chip)
        txt_lbl.setObjectName("MutedLabel")
        txt_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(txt_lbl)
        return chip

    def _build_exam_review(self, parent_lay: QVBoxLayout) -> None:
        responses = self._session.responses
        if not responses:
            return

        hdr = QHBoxLayout()
        title = QLabel(f"Đáp án & Chi tiết ({len(responses)} câu)", self)
        title.setObjectName("SectionHeading")
        hdr.addWidget(title, 1)

        if self._mode == QuizMode.MULTIPLE_CHOICE:
            wrong_cnt = len(self._result.wrong_responses)
            correct_cnt = self._result.correct_count
            seg = Segmented(
                [f"Tất cả ({len(responses)})", f"Sai ({wrong_cnt})", f"Đúng ({correct_cnt})"],
                default=f"Tất cả ({len(responses)})",
                on_change=self._on_review_filter_change,
                parent=self,
            )
            hdr.addWidget(seg)

        parent_lay.addLayout(hdr)

        list_host = QWidget(self)
        self._review_list_lay = QVBoxLayout(list_host)
        self._review_list_lay.setContentsMargins(0, 0, 0, 0)
        self._review_list_lay.setSpacing(12)
        parent_lay.addWidget(list_host)

        self._render_review_cards("Tất cả")

    def _on_review_filter_change(self, label: str) -> None:
        if label.startswith("Sai"):
            self._render_review_cards("Sai")
        elif label.startswith("Đúng"):
            self._render_review_cards("Đúng")
        else:
            self._render_review_cards("Tất cả")

    def _render_review_cards(self, mode: str) -> None:
        if self._review_list_lay is None:
            return
        while self._review_list_lay.count():
            item = self._review_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        items = []
        for idx, resp in enumerate(self._session.responses, start=1):
            if mode == "Sai" and resp.is_correct:
                continue
            if mode == "Đúng" and not resp.is_correct:
                continue
            items.append((idx, resp))

        if not items:
            lbl = QLabel("Không có câu hỏi nào trong mục này.", self)
            lbl.setObjectName("MutedLabel")
            self._review_list_lay.addWidget(lbl)
            return

        for q_num, resp in items:
            self._review_list_lay.addWidget(
                self._build_response_card(resp, num=q_num, q_index=q_num - 1, show_status_badge=True)
            )

    def _build_wrong_list(self, parent_lay: QVBoxLayout) -> None:
        wrong = self._result.wrong_responses
        if not wrong:
            if self._mode == QuizMode.ESSAY:
                lbl = QLabel("Tự luận: xem lại đáp án mẫu ở phần làm bài để tự đánh giá.", self)
                lbl.setObjectName("MutedLabel")
                parent_lay.addWidget(lbl)
            return

        title = QLabel(f"Các câu làm sai ({len(wrong)} câu)", self)
        title.setObjectName("SectionHeading")
        parent_lay.addWidget(title)

        for i, resp in enumerate(wrong, start=1):
            q_idx = next(
                (idx for idx, r in enumerate(self._session.responses) if r.question_id == resp.question_id),
                i - 1,
            )
            parent_lay.addWidget(
                self._build_response_card(resp, num=i, q_index=q_idx, show_status_badge=False)
            )

    def _build_response_card(
        self,
        resp: UserResponse,
        num: int,
        q_index: int,
        show_status_badge: bool = False,
    ) -> Card:
        t = T.get_tokens()
        card = Card(self, variant="default", shadow=True)
        self._cards.append(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        question = self._question_map.get(resp.question_id)
        is_mc = self._mode == QuizMode.MULTIPLE_CHOICE

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(10)

        num_variant = "ok" if (show_status_badge and is_mc and resp.is_correct) else "primary"
        num_badge = Badge(f"Câu {num}", variant=num_variant, parent=card)
        hdr.addWidget(num_badge, 0, Qt.AlignmentFlag.AlignTop)

        q_lbl = QLabel(resp.question_content, card)
        q_lbl.setObjectName("BodyLabel")
        q_lbl.setStyleSheet("font-weight: 600;")
        q_lbl.setWordWrap(True)
        hdr.addWidget(q_lbl, 1)

        if show_status_badge:
            if is_mc:
                if resp.is_correct:
                    st_badge = Badge("Đúng", variant="ok", parent=card)
                elif resp.user_answer == "(Chưa trả lời)":
                    st_badge = Badge("Chưa làm", variant="warn", parent=card)
                else:
                    st_badge = Badge("Sai", variant="bad", parent=card)
            else:
                st_badge = (
                    Badge("Chưa làm", variant="warn", parent=card)
                    if resp.user_answer == "(Chưa trả lời)"
                    else Badge("Đã trả lời", variant="primary", parent=card)
                )
            hdr.addWidget(st_badge, 0, Qt.AlignmentFlag.AlignTop)

        if self._on_review_question is not None:
            open_btn = SecondaryButton("Chi tiết", parent=card, compact=True)
            open_btn.setMinimumHeight(30)
            open_btn.clicked.connect(lambda _=False, idx=q_index: self._on_review_question(idx))
            hdr.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignTop)

        lay.addLayout(hdr)
        lay.addWidget(Divider(card))

        # Answers
        ans_lay = QVBoxLayout()
        ans_lay.setSpacing(6)
        if is_mc:
            choices = resp.choices if resp.choices is not None else (question.choices if question else None)
            user_display = _format_mc_value(resp.user_answer, question, include_text=True, choices=choices)
            correct_display = _format_mc_value(resp.correct_answer, question, include_text=True, choices=choices)
            user_color = (
                str(t["ok"])
                if resp.is_correct
                else (str(t["warn"]) if resp.user_answer == "(Chưa trả lời)" else str(t["bad"]))
            )
            u_lbl_title = "Bạn chọn:"
            c_lbl_title = "Đáp án đúng:"
        else:
            user_display = resp.user_answer
            correct_display = resp.correct_answer
            user_color = str(t["warn"]) if resp.user_answer == "(Chưa trả lời)" else str(t["ink"])
            u_lbl_title = "Bài làm:"
            c_lbl_title = "Đáp án mẫu:"

        row_u = QHBoxLayout()
        row_u.setSpacing(8)
        lu = QLabel(u_lbl_title, card)
        lu.setObjectName("MutedLabel")
        lu.setFixedWidth(96)
        row_u.addWidget(lu, 0, Qt.AlignmentFlag.AlignTop)
        vu = QLabel(user_display, card)
        vu.setWordWrap(True)
        vu.setStyleSheet(f"color: {user_color}; font-weight: 600;")
        row_u.addWidget(vu, 1)
        ans_lay.addLayout(row_u)

        row_c = QHBoxLayout()
        row_c.setSpacing(8)
        lc = QLabel(c_lbl_title, card)
        lc.setObjectName("MutedLabel")
        lc.setFixedWidth(96)
        row_c.addWidget(lc, 0, Qt.AlignmentFlag.AlignTop)
        vc = QLabel(correct_display, card)
        vc.setWordWrap(True)
        vc.setStyleSheet(f"color: {t['ok']}; font-weight: 600;")
        row_c.addWidget(vc, 1)
        ans_lay.addLayout(row_c)

        lay.addLayout(ans_lay)

        if resp.explanation:
            exp_title = QLabel("GIẢI THÍCH", card)
            exp_title.setObjectName("MicroLabel")
            lay.addWidget(exp_title)
            lay.addWidget(ExplanationBox(resp.explanation, parent=card))

        return card
