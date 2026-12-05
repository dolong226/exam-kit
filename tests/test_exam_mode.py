"""Unit tests for exam mode (kiểm tra), free question count parsing, multi-testbank merge, and format templates."""

from pathlib import Path
import tempfile
import unittest

from studykit.core.models import QuizConfig, QuizMode
from studykit.core.parser import parse_markdown_text, parse_multiple_testbanks
from studykit.core.quiz_engine import QuizSession
from studykit.gui.home_view import (
    SAMPLE_ESSAY_MARKDOWN,
    SAMPLE_MC_MARKDOWN,
    parse_question_limit,
)
from studykit.gui.result_view import _format_mc_value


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
        self.assertEqual(_format_mc_value("(Chưa trả lời)", q0, include_text=True), "(Chưa trả lời)")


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
