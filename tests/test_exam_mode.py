"""Unit tests for exam mode (kiểm tra), free question count parsing, multi-testbank merge, and format templates."""

from pathlib import Path
import tempfile
import unittest

import customtkinter as ctk

from studykit.core.models import QuizConfig, QuizMode
from studykit.core.parser import parse_markdown_text, parse_multiple_testbanks
from studykit.core.quiz_engine import QuizSession
from studykit.gui.home_view import (
    HomeView,
    SAMPLE_ESSAY_MARKDOWN,
    SAMPLE_MC_MARKDOWN,
    parse_question_limit,
    parse_time_limit,
)
from studykit.gui.quiz_view import QuizView
from studykit.gui.result_view import ResultView, _format_mc_value
from studykit.gui.widgets import format_duration


SAMPLE_QUIZ_MD = """# Đề Triết học mẫu

**Câu 1.** Xét về trọng tâm nghiên cứu trong lịch sử phương Đông, triết học Trung Quốc cổ đại chủ yếu quan tâm đến vấn đề nào?
A. Tự nhiên và vũ trụ
B. Con người và chính trị - đạo đức
C. Ngôn ngữ và logic học
D. Kinh tế học cổ điển
**Đáp án: B**
*Giải thích: Triết học Trung Quốc cổ đại tập trung vào nhân sinh, đạo đức và trị quốc.*

**Câu 2.** Giao thức HTTPS dùng cổng mặc định nào?
A. 80
B. 443
C. 22
D. 21
**Đáp án: B**

**Câu 3.** Ngôn ngữ nào chạy trên JVM?
A. Java
B. C
C. Go
D. Rust
**Đáp án: A**
"""


class TestFreeQuestionLimit(unittest.TestCase):
    def test_valid_free_counts(self):
        self.assertEqual(parse_question_limit(""), (None, None))
        self.assertEqual(parse_question_limit("   "), (None, None))
        self.assertEqual(parse_question_limit("Tất cả"), (None, None))
        self.assertEqual(parse_question_limit("all"), (None, None))
        self.assertEqual(parse_question_limit("1"), (1, None))
        self.assertEqual(parse_question_limit("17"), (17, None))
        self.assertEqual(parse_question_limit(" 42 "), (42, None))
        self.assertEqual(parse_question_limit("120"), (120, None))

    def test_invalid_counts_return_error(self):
        for bad in ("0", "-5", "abc", "12.5", "10 câu"):
            val, err = parse_question_limit(bad)
            self.assertIsNone(val)
            self.assertIsNotNone(err, f"Expected error for input {bad!r}")


class TestExamModeEngine(unittest.TestCase):
    def test_submit_exam_evaluates_all_answers_including_skipped(self):
        tb = parse_markdown_text(SAMPLE_QUIZ_MD, max_questions=None)
        config = QuizConfig(
            mode=QuizMode.MULTIPLE_CHOICE,
            show_explanation_immediately=False,
            exam_mode=True,
        )
        session = QuizSession(tb, config)

        # Câu 1 đúng (B=1), Câu 2 sai (A=0), Câu 3 bỏ trống (None)
        result = session.submit_exam({0: 1, 1: 0})

        self.assertEqual(result.total_questions, 3)
        self.assertEqual(result.correct_count, 1)
        self.assertEqual(result.score_string, "1/3")
        self.assertEqual(len(session.responses), 3)
        self.assertTrue(session.responses[0].is_correct)
        self.assertFalse(session.responses[1].is_correct)
        self.assertFalse(session.responses[2].is_correct)
        self.assertEqual(session.responses[2].user_answer, "(Chưa trả lời)")
        self.assertEqual(len(result.wrong_responses), 2)

    def test_submit_exam_essay_mode(self):
        md = """# Tự luận
## Câu 1. TCP là gì?

Giao thức hướng kết nối.

## Câu 2. UDP là gì?

Giao thức không kết nối.
"""
        tb = parse_markdown_text(md, max_questions=None)
        session = QuizSession(tb, QuizConfig(mode=QuizMode.ESSAY, exam_mode=True))
        result = session.submit_exam({0: "  Giao thức hướng kết nối.  "})

        self.assertEqual(result.total_questions, 2)
        self.assertEqual(len(session.responses), 2)
        self.assertEqual(session.responses[0].user_answer, "Giao thức hướng kết nối.")
        self.assertTrue(session.responses[0].is_correct)
        self.assertEqual(session.responses[1].user_answer, "(Chưa trả lời)")
        self.assertFalse(session.responses[1].is_correct)

    def test_format_mc_value(self):
        tb = parse_markdown_text(SAMPLE_QUIZ_MD, max_questions=None)
        q0 = tb.questions[0]
        self.assertEqual(_format_mc_value("1", q0, include_text=True), "B. Con người và chính trị - đạo đức")
        self.assertEqual(_format_mc_value("1", q0, include_text=False), "B")
        self.assertEqual(
            _format_mc_value("0", None, include_text=True, choices=["Phương án X", "Phương án Y"]),
            "A. Phương án X",
        )
        self.assertEqual(_format_mc_value("(Chưa trả lời)", q0, include_text=True), "(Chưa trả lời)")

    def test_submit_exam_records_time_only_in_exam_mode(self):
        tb = parse_markdown_text(SAMPLE_QUIZ_MD, max_questions=None)

        exam_session = QuizSession(
            tb,
            QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=True, time_limit_minutes=15),
        )
        exam_result = exam_session.submit_exam({0: 1}, elapsed_seconds=95, timed_out=False)
        self.assertEqual(exam_result.elapsed_seconds, 95)
        self.assertEqual(exam_result.time_limit_seconds, 900)
        self.assertFalse(exam_result.timed_out)
        self.assertEqual(
            exam_session.responses[0].choices,
            tb.questions[0].choices,
        )

        practice_session = QuizSession(
            tb,
            QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=False, time_limit_minutes=15),
        )
        practice_session.submit_answer(1)
        practice_result = practice_session.get_result()
        self.assertIsNone(practice_result.elapsed_seconds)
        self.assertIsNone(practice_result.time_limit_seconds)
        self.assertFalse(practice_result.timed_out)


class TestExamTimerHelpers(unittest.TestCase):
    def test_parse_time_limit_valid(self):
        self.assertEqual(parse_time_limit(""), (None, None))
        self.assertEqual(parse_time_limit("Không giới hạn"), (None, None))
        self.assertEqual(parse_time_limit("15"), (15, None))
        self.assertEqual(parse_time_limit(" 45 "), (45, None))

    def test_parse_time_limit_invalid(self):
        for bad in ("0", "-10", "abc", "12.5", "15 phút"):
            val, err = parse_time_limit(bad, allow_empty=False)
            self.assertIsNone(val)
            self.assertIsNotNone(err)
        val, err = parse_time_limit("", allow_empty=False)
        self.assertIsNone(val)
        self.assertIsNotNone(err)

    def test_format_duration(self):
        self.assertEqual(format_duration(0), "00:00")
        self.assertEqual(format_duration(65), "01:05")
        self.assertEqual(format_duration(3661), "01:01:01")


class TestExamGuiBehavior(unittest.TestCase):
    @staticmethod
    def _collect_label_texts(widget) -> list[str]:
        texts = []
        try:
            text = widget.cget("text")
            if text:
                texts.append(str(text))
        except Exception:
            pass
        for child in widget.winfo_children():
            texts.extend(TestExamGuiBehavior._collect_label_texts(child))
        return texts

    def test_timer_only_in_exam_mode_and_full_review_text(self):
        root = ctk.CTk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                home = HomeView(root, on_start=lambda _req: None, workspace_root=Path(tmp))
                home.update_idletasks()
                self.assertEqual(home._exam_time_frame.winfo_manager(), "")
                home._exam_mode_seg.set("Kiểm tra")
                home._on_exam_mode_change("Kiểm tra")
                home.update_idletasks()
                self.assertEqual(home._exam_time_frame.winfo_manager(), "grid")
                home._exam_mode_seg.set("Ôn tập")
                home._on_exam_mode_change("Ôn tập")
                home.update_idletasks()
                self.assertEqual(home._exam_time_frame.winfo_manager(), "")
                home.destroy()

            tb = parse_markdown_text(SAMPLE_QUIZ_MD, max_questions=None)

            # Practice mode: NO timer chip, NO exam time on ResultView, full text in wrong review
            practice_session = QuizSession(
                tb,
                QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=False),
            )
            practice_quiz = QuizView(root, practice_session, on_finish=lambda _s: None, on_back=lambda: None)
            self.assertIsNone(practice_quiz._timer_chip)
            practice_quiz.destroy()

            practice_session.submit_answer(0)  # wrong (A=0, correct B=1)
            practice_session.submit_answer(1)
            practice_session.submit_answer(0)
            practice_res = ResultView(root, practice_session, on_home=lambda: None, on_retry=lambda: None)
            practice_texts = self._collect_label_texts(practice_res)
            self.assertIn("A. Tự nhiên và vũ trụ", practice_texts)
            self.assertIn("B. Con người và chính trị - đạo đức", practice_texts)
            self.assertFalse(any("Thời gian làm bài" in t for t in practice_texts))
            practice_res.destroy()

            # Exam mode: HAS timer chip, HAS exam time on ResultView, full text in review
            exam_session = QuizSession(
                tb,
                QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=True, time_limit_minutes=10),
            )
            exam_quiz = QuizView(root, exam_session, on_finish=lambda _s: None, on_back=lambda: None)
            self.assertIsNotNone(exam_quiz._timer_chip)
            self.assertIn("10:00", exam_quiz._timer_chip.cget("text"))
            exam_quiz.destroy()

            exam_session.submit_exam({0: 0, 1: 1}, elapsed_seconds=125, timed_out=False)
            exam_res = ResultView(root, exam_session, on_home=lambda: None, on_retry=lambda: None)
            exam_texts = self._collect_label_texts(exam_res)
            self.assertIn("A. Tự nhiên và vũ trụ", exam_texts)
            self.assertIn("B. Con người và chính trị - đạo đức", exam_texts)
            self.assertTrue(any("02:05 / 10:00" in t for t in exam_texts))
            exam_res.destroy()
        finally:
            root.destroy()

    def test_question_minimap_tracks_progress_and_jumps_in_exam_mode(self):
        root = ctk.CTk()
        root.withdraw()
        try:
            tb = parse_markdown_text(SAMPLE_QUIZ_MD, max_questions=None)

            # Exam mode: mini-map shows 1..3, tracks answered, and allows jumping
            exam_session = QuizSession(
                tb,
                QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=True),
            )
            exam_quiz = QuizView(root, exam_session, on_finish=lambda _s: None, on_back=lambda: None)
            self.assertIsNotNone(exam_quiz._minimap)
            self.assertEqual(len(exam_quiz._minimap._buttons), 3)
            self.assertEqual(exam_quiz._minimap._count_lbl.cget("text"), "0/3")
            self.assertEqual(exam_quiz._minimap.grid_info()["column"], 1)

            exam_quiz._on_mc_answer(1)
            self.assertEqual(exam_quiz._minimap._count_lbl.cget("text"), "1/3")

            # Click câu 3 (index 2) trên mini-map
            exam_quiz._minimap._buttons[2].invoke()
            self.assertEqual(exam_quiz._exam_index, 2)
            self.assertIn("Câu 3 / 3", exam_quiz._progress_label.cget("text"))
            exam_quiz.destroy()

            # Practice mode: mini-map tracks answered count and correctness
            practice_session = QuizSession(
                tb,
                QuizConfig(mode=QuizMode.MULTIPLE_CHOICE, exam_mode=False),
            )
            practice_quiz = QuizView(root, practice_session, on_finish=lambda _s: None, on_back=lambda: None)
            self.assertEqual(practice_quiz._minimap._count_lbl.cget("text"), "0/3")
            practice_quiz._on_mc_answer(1)
            self.assertEqual(practice_quiz._minimap._count_lbl.cget("text"), "1/3")
            practice_quiz.destroy()
        finally:
            root.destroy()


class TestMultiTestBankAndTemplates(unittest.TestCase):
    def test_parse_multiple_testbanks_combines_with_unique_ids(self):
        md1 = """# Bộ 1
**Câu 1.** Hỏi 1A?
A. Đúng
B. Sai
**Đáp án: A**
"""
        md2 = """# Bộ 2
**Câu 1.** Hỏi 2A?
A. Sai
B. Đúng
**Đáp án: B**

**Câu 2.** Hỏi 2B?
A. Đúng
B. Sai
**Đáp án: A**
"""
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "bo1.md"
            p2 = Path(tmp) / "bo2.md"
            p1.write_text(md1, encoding="utf-8")
            p2.write_text(md2, encoding="utf-8")

            merged = parse_multiple_testbanks([p1, p2], max_questions=None)
            self.assertEqual(len(merged.questions), 3)
            ids = [q.id for q in merged.questions]
            self.assertEqual(len(set(ids)), 3)

            limited = parse_multiple_testbanks([p1, p2], max_questions=2, shuffle=True)
            self.assertEqual(len(limited.questions), 2)

    def test_general_sample_templates_are_valid_and_generic(self):
        mc_tb = parse_markdown_text(SAMPLE_MC_MARKDOWN, max_questions=None)
        essay_tb = parse_markdown_text(SAMPLE_ESSAY_MARKDOWN, max_questions=None)
        self.assertGreaterEqual(len(mc_tb.questions), 2)
        self.assertGreaterEqual(len(essay_tb.questions), 2)
        self.assertNotIn("TCP", SAMPLE_MC_MARKDOWN)
        self.assertNotIn("HTTPS", SAMPLE_MC_MARKDOWN)
        self.assertNotIn("DNS", SAMPLE_ESSAY_MARKDOWN)


if __name__ == "__main__":
    unittest.main()
