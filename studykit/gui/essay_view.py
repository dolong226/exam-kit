"""
EssayView — Màn hình làm bài tự luận có AI chấm (PySide6).
"""

from __future__ import annotations

import threading
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from studykit.core.models import EssayGradeResult, GradeLevel, GraderConfig, Question
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .widgets import (
    Badge,
    Card,
    Divider,
    ExplanationBox,
    PrimaryButton,
    QuestionMiniMap,
    SecondaryButton,
    equalize_buttons,
)

_GRADE_META = {
    GradeLevel.EXCELLENT: ("XUẤT SẮC", "ok"),
    GradeLevel.GOOD: ("TỐT", "primary"),
    GradeLevel.PARTIAL: ("MỘT PHẦN", "warn"),
    GradeLevel.INCORRECT: ("CHƯA ĐẠT", "bad"),
}


class EssayView(QWidget):
    """Frame làm bài tự luận tích hợp AI chấm."""

    _grade_ready = Signal(object)

    def __init__(
        self,
        session: QuizSession,
        grader_config: GraderConfig,
        on_finish: Callable[[List[EssayGradeResult]], None],
        on_back: Callable[[], None],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("MainPage")
        self._session = session
        self._grader_config = grader_config
        self._on_finish = on_finish
        self._on_back = on_back

        self._total = len(session.questions)
        self._current_q: Optional[Question] = None
        self._grades: List[EssayGradeResult] = []
        self._grading = False
        self._grade_ready.connect(self._on_grade_done)

        self._build_ui()
        self._load_current_question()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QFrame(self)
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(68)
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(24, 12, 24, 12)

        exit_btn = SecondaryButton("Thoát", parent=bar, icon_name="arrow-left", compact=True)
        exit_btn.setMinimumHeight(40)
        exit_btn.clicked.connect(self._confirm_back)
        b_lay.addWidget(exit_btn)
        b_lay.addStretch(1)

        self._progress_label = QLabel("", bar)
        self._progress_label.setObjectName("HeaderProgress")
        b_lay.addWidget(self._progress_label)
        b_lay.addStretch(1)

        b_lay.addWidget(Badge("TỰ LUẬN + AI CHẤM", variant="warn", parent=bar))
        root.addWidget(bar)

        self._progress_bar = QProgressBar(self)
        self._progress_bar.setObjectName("QuizTopProgress")
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 1000)
        root.addWidget(self._progress_bar)

        body_host = QWidget(self)
        body_lay = QHBoxLayout(body_host)
        body_lay.setContentsMargins(24, 22, 24, 16)
        body_lay.setSpacing(24)

        self._scroll = QScrollArea(body_host)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._body_container = QWidget()
        self._body_container.setObjectName("ScrollContent")
        self._body_lay = QVBoxLayout(self._body_container)
        self._body_lay.setContentsMargins(0, 0, 6, 8)
        self._body_lay.setSpacing(14)
        self._scroll.setWidget(self._body_container)
        body_lay.addWidget(self._scroll, 1)

        self._minimap = QuestionMiniMap(
            total=self._total,
            on_select=None,
            columns=5,
            show_correctness=False,
            parent=body_host,
        )
        body_lay.addWidget(self._minimap, 0, Qt.AlignmentFlag.AlignTop)
        root.addWidget(body_host, 1)

        bottom = QWidget(self)
        bot_lay = QHBoxLayout(bottom)
        bot_lay.setContentsMargins(24, 8, 24, 20)
        bot_lay.setSpacing(12)
        bot_lay.addStretch(1)

        self._submit_btn = PrimaryButton("Nộp bài & Chấm", parent=bottom, icon_name="check")
        self._submit_btn.clicked.connect(self._submit_answer)
        bot_lay.addWidget(self._submit_btn)

        self._next_btn = SecondaryButton("Câu tiếp theo →", parent=bottom)
        self._next_btn.clicked.connect(self._next_question)
        self._next_btn.hide()
        bot_lay.addWidget(self._next_btn)
        bot_lay.addStretch(1)
        root.addWidget(bottom)

    def _update_minimap(self, answered_current: bool = False) -> None:
        done = len(self._grades)
        states = ["answered" if i < done else "unanswered" for i in range(self._total)]
        current_idx = max(0, self._session.current_index - 1) if answered_current else self._session.current_index
        self._minimap.update_states(current_index=current_idx, states=states, answered_count=done)

    def _clear_body(self) -> None:
        while self._body_lay.count():
            item = self._body_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._grading = False
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("Nộp bài & Chấm")
        self._next_btn.hide()

    def _load_current_question(self) -> None:
        self._clear_body()
        q = self._session.get_next_question()
        if q is None:
            self._finish()
            return

        self._current_q = q
        idx = self._session.current_index + 1
        self._progress_label.setText(f"Câu {idx} / {self._total}")
        self._progress_bar.setValue(round(((idx - 1) / self._total) * 1000) if self._total else 0)
        self._update_minimap(answered_current=False)

        q_card = Card(self._body_container, variant="default", shadow=True)
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(24, 22, 24, 22)
        q_lbl = QLabel(q.content, q_card)
        q_lbl.setObjectName("QuestionText")
        q_lbl.setWordWrap(True)
        q_lay.addWidget(q_lbl)
        self._body_lay.addWidget(q_card)

        lbl = QLabel("Nhập câu trả lời của bạn bên dưới:", self._body_container)
        lbl.setObjectName("MutedLabel")
        self._body_lay.addWidget(lbl)

        self._answer_box = QPlainTextEdit(self._body_container)
        self._answer_box.setObjectName("CodeEditor")
        self._answer_box.setMinimumHeight(180)
        self._body_lay.addWidget(self._answer_box)

        self._warn_lbl = QLabel("", self._body_container)
        self._warn_lbl.setObjectName("ErrorLabel")
        self._warn_lbl.hide()
        self._body_lay.addWidget(self._warn_lbl)

        self._result_wrap = QWidget(self._body_container)
        self._result_lay = QVBoxLayout(self._result_wrap)
        self._result_lay.setContentsMargins(0, 4, 0, 0)
        self._result_lay.setSpacing(10)
        self._result_wrap.hide()
        self._body_lay.addWidget(self._result_wrap)
        self._body_lay.addStretch(1)
        self._answer_box.setFocus()

    def _submit_answer(self) -> None:
        if self._grading or self._current_q is None:
            return
        user_text = self._answer_box.toPlainText().strip()
        if not user_text:
            self._warn_lbl.setText("Vui lòng nhập câu trả lời trước khi nộp.")
            self._warn_lbl.show()
            QTimer.singleShot(3000, self._warn_lbl.hide)
            return

        self._grading = True
        self._answer_box.setReadOnly(True)
        self._submit_btn.setEnabled(False)
        self._submit_btn.setText("Đang chấm...")

        q = self._current_q

        def _grade_thread() -> None:
            from studykit.core.grader import grade_essay
            result = grade_essay(q, user_text, self._grader_config)
            self._grade_ready.emit(result)

        threading.Thread(target=_grade_thread, daemon=True).start()

    def _on_grade_done(self, grade_result: EssayGradeResult) -> None:
        self._grading = False
        self._grades.append(grade_result)
        self._session.submit_answer(grade_result.user_answer)
        self._update_minimap(answered_current=True)

        self._submit_btn.setText("Đã nộp")
        self._render_grade_result(grade_result)

        is_last = self._session.current_index >= self._total
        self._next_btn.setText("Xem kết quả" if is_last else "Câu tiếp theo →")
        self._next_btn.show()

    def _render_grade_result(self, g: EssayGradeResult) -> None:
        self._result_lay.addWidget(Divider(self._result_wrap))
        if g.error:
            err = QLabel(g.error, self._result_wrap)
            err.setObjectName("ErrorLabel")
            err.setWordWrap(True)
            self._result_lay.addWidget(err)
        else:
            label, variant = _GRADE_META.get(g.grade, ("KHÔNG RÕ", "neutral"))
            row = QHBoxLayout()
            row.addWidget(Badge(f"{label} · {g.score_pct}/100", variant=variant, parent=self._result_wrap))
            row.addStretch(1)
            self._result_lay.addLayout(row)

            if g.feedback:
                fb_title = QLabel("NHẬN XÉT CỦA AI", self._result_wrap)
                fb_title.setObjectName("MicroLabel")
                self._result_lay.addWidget(fb_title)
                fb_lbl = QLabel(g.feedback, self._result_wrap)
                fb_lbl.setObjectName("BodyLabel")
                fb_lbl.setWordWrap(True)
                self._result_lay.addWidget(fb_lbl)

        ans_title = QLabel("ĐÁP ÁN MẪU", self._result_wrap)
        ans_title.setObjectName("MicroLabel")
        self._result_lay.addWidget(ans_title)
        self._result_lay.addWidget(ExplanationBox(str(g.reference_answer), parent=self._result_wrap))

        if g.explanation:
            exp_title = QLabel("GIẢI THÍCH", self._result_wrap)
            exp_title.setObjectName("MicroLabel")
            self._result_lay.addWidget(exp_title)
            self._result_lay.addWidget(ExplanationBox(g.explanation, parent=self._result_wrap))

        self._result_wrap.show()

    def _next_question(self) -> None:
        if self._session.current_index >= self._total:
            self._finish()
        else:
            self._load_current_question()

    def _finish(self) -> None:
        self._progress_bar.setValue(1000)
        self._on_finish(self._grades)

    def _confirm_back(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Xác nhận thoát")
        dlg.setMinimumWidth(380)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        body = QLabel("Bạn chắc chắn muốn thoát?\nTiến độ hiện tại sẽ không được lưu.", dlg)
        body.setObjectName("BodyLabel")
        body.setWordWrap(True)
        lay.addWidget(body)

        btns = QHBoxLayout()
        btns.addStretch(1)
        c_btn = SecondaryButton("Tiếp tục làm", parent=dlg)
        c_btn.clicked.connect(dlg.reject)
        btns.addWidget(c_btn)
        e_btn = PrimaryButton("Thoát", parent=dlg, danger=True)
        e_btn.clicked.connect(lambda: (dlg.accept(), self._on_back()))
        btns.addWidget(e_btn)
        equalize_buttons(c_btn, e_btn)
        lay.addLayout(btns)
        dlg.exec()
