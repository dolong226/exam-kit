"""
EssayResultView — Màn hình tổng kết sau khi chấm xong toàn bộ câu tự luận (PySide6).
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from studykit.core.models import EssayGradeResult, GradeLevel
from studykit.core.reporter import export_essay_grades
from . import theme as T
from .widgets import Badge, Card, Divider, ExplanationBox, PrimaryButton, SecondaryButton

_GRADE_META = {
    GradeLevel.EXCELLENT: ("XUẤT SẮC", "ok"),
    GradeLevel.GOOD: ("TỐT", "primary"),
    GradeLevel.PARTIAL: ("MỘT PHẦN", "warn"),
    GradeLevel.INCORRECT: ("CHƯA ĐẠT", "bad"),
}


class EssayResultView(QWidget):
    def __init__(
        self,
        grades: List[EssayGradeResult],
        testbank_title: str,
        on_home: Callable[[], None],
        on_retry: Callable[[], None],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("MainPage")
        self._grades = grades
        self._testbank_title = testbank_title
        self._on_home = on_home
        self._on_retry = on_retry
        self._report_path = ""
        self._export_report()
        self._build_ui()

    def _export_report(self) -> None:
        safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in self._testbank_title)
        safe = safe.strip().replace(" ", "_")[:40] or "essay"
        output = Path("outputs") / f"{safe}.essay_grades.md"
        try:
            export_essay_grades(self._grades, output, testbank_title=self._testbank_title)
            self._report_path = str(output)
        except Exception as e:
            self._report_path = f"(Lỗi xuất: {e})"

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QFrame(self)
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(68)
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(24, 12, 24, 12)

        home_btn = SecondaryButton("Về trang chủ", parent=bar, icon_name="arrow-left", compact=True)
        home_btn.setMinimumHeight(40)
        home_btn.clicked.connect(self._on_home)
        b_lay.addWidget(home_btn)
        b_lay.addStretch(1)

        title = QLabel("Kết quả Tự luận", bar)
        title.setObjectName("HeaderProgress")
        b_lay.addWidget(title)
        b_lay.addStretch(1)

        retry_btn = PrimaryButton("Làm lại", parent=bar, icon_name="rotate-ccw")
        retry_btn.setMinimumHeight(40)
        retry_btn.clicked.connect(self._on_retry)
        b_lay.addWidget(retry_btn)
        root.addWidget(bar)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        container.setObjectName("ScrollContent")
        body = QVBoxLayout(container)
        body.setContentsMargins(24, 22, 24, 24)
        body.setSpacing(16)

        self._build_summary(body)
        self._build_detail_list(body)
        body.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

    def _build_summary(self, parent_lay: QVBoxLayout) -> None:
        t = T.get_tokens()
        total = len(self._grades)
        avg = int(sum(g.score_pct for g in self._grades) / total) if total else 0
        errors = sum(1 for g in self._grades if g.error)
        avg_color = str(t["ok"] if avg >= 80 else (t["warn"] if avg >= 50 else t["bad"]))

        card = Card(self, variant="default", shadow=True)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(10)

        cap = QLabel("ĐIỂM TRUNG BÌNH", card)
        cap.setObjectName("MicroLabel")
        lay.addWidget(cap)

        score_lbl = QLabel(f"{avg} / 100", card)
        score_lbl.setObjectName("ScoreBig")
        score_lbl.setStyleSheet(f"color: {avg_color};")
        lay.addWidget(score_lbl)

        if errors:
            err = QLabel(f"{errors} câu không chấm được do lỗi API.", card)
            err.setObjectName("ErrorLabel")
            lay.addWidget(err)
        elif self._report_path and not self._report_path.startswith("(Lỗi"):
            rep = QLabel(f"Báo cáo đã lưu tại: {self._report_path}", card)
            rep.setObjectName("MutedLabel")
            lay.addWidget(rep)

        parent_lay.addWidget(card)

    def _build_detail_list(self, parent_lay: QVBoxLayout) -> None:
        hdr = QLabel(f"Chi tiết từng câu ({len(self._grades)} câu)", self)
        hdr.setObjectName("SectionHeading")
        parent_lay.addWidget(hdr)

        for i, g in enumerate(self._grades, start=1):
            card = Card(self, variant="default", shadow=True)
            lay = QVBoxLayout(card)
            lay.setContentsMargins(20, 18, 20, 18)
            lay.setSpacing(10)

            h = QHBoxLayout()
            h.addWidget(Badge(f"Câu {i}", variant="primary", parent=card))
            ql = QLabel(g.question_content, card)
            ql.setObjectName("BodyLabel")
            ql.setStyleSheet("font-weight: 600;")
            ql.setWordWrap(True)
            h.addWidget(ql, 1)

            if not g.error:
                lbl, variant = _GRADE_META.get(g.grade, ("N/A", "neutral"))
                h.addWidget(Badge(f"{lbl} {g.score_pct}/100", variant=variant, parent=card))
            lay.addLayout(h)
            lay.addWidget(Divider(card))

            if g.error:
                el = QLabel(g.error, card)
                el.setObjectName("ErrorLabel")
                el.setWordWrap(True)
                lay.addWidget(el)
            else:
                if g.feedback:
                    fl = QLabel(g.feedback, card)
                    fl.setObjectName("BodyLabel")
                    fl.setWordWrap(True)
                    lay.addWidget(fl)
                lay.addWidget(ExplanationBox(g.reference_answer, parent=card))

            parent_lay.addWidget(card)
