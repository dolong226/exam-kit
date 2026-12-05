"""Unit tests for direct Markdown input, auto-detection, and recent files storage."""

from pathlib import Path
import tempfile
import unittest

from studykit.core.models import QuizConfig, QuizMode
from studykit.core.parser import (
    inspect_markdown_text,
    inspect_testbank,
    parse_markdown_text,
    parse_testbank,
)
from studykit.core.quiz_engine import QuizSession
from studykit.core.recent import (
    add_recent_file,
    clear_recent_files,
    load_recent_files,
    remove_recent_file,
)


class TestMarkdownParser(unittest.TestCase):
    def test_auto_detect_mc_from_external_path(self):
        md = """# Đề Mạng Máy Tính

**Câu 1.** Giao thức nào hoạt động ở tầng ứng dụng?

A. IP
B. HTTP
C. Ethernet
D. ARP

> **Đáp án: B**
> HTTP là giao thức tầng ứng dụng dùng cho Web.

---

**Câu 2:** Thiết bị nào định tuyến gói tin giữa các mạng?

- A. Hub
- B. Switch
- C. Router
- D. Repeater

**Đáp án: C**
*Giải thích: Router hoạt động ở tầng mạng (Layer 3).*
"""
        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "random_exam.md"
            fpath.write_text(md, encoding="utf-8")

            info = inspect_testbank(fpath)
            self.assertEqual(info.title, "Đề Mạng Máy Tính")
            self.assertEqual(info.mc_count, 2)
            self.assertEqual(info.essay_count, 0)
            self.assertEqual(info.detected_mode, QuizMode.MULTIPLE_CHOICE)

            tb = parse_testbank(fpath)
            self.assertEqual(len(tb.questions), 2)
            self.assertEqual(tb.questions[0].correct_answer, 1)
            self.assertIn("HTTP", tb.questions[0].explanation or "")
            self.assertEqual(tb.questions[1].correct_answer, 2)
            self.assertIn("Router", tb.questions[1].explanation or "")

    def test_auto_detect_essay_from_external_path(self):
        md = """# Tự luận Hệ điều hành

## Câu 1. Process và Thread khác nhau như thế nào?

Process có không gian địa chỉ riêng biệt, còn các thread trong cùng một process chia sẻ chung không gian địa chỉ và tài nguyên.

*Giải thích: Nhấn mạnh sự khác biệt về bộ nhớ dùng chung.*

## Câu 2: Deadlock là gì?

Deadlock xảy ra khi tập các tiến trình chờ đợi lẫn nhau giải phóng tài nguyên vô thời hạn.
"""
        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "os_notes.md"
            fpath.write_text(md, encoding="utf-8")

            info = inspect_testbank(fpath)
            self.assertEqual(info.mc_count, 0)
            self.assertEqual(info.essay_count, 2)
            self.assertEqual(info.detected_mode, QuizMode.ESSAY)

            tb = parse_testbank(fpath)
            self.assertEqual(len(tb.questions), 2)
            self.assertEqual(tb.questions[0].type, QuizMode.ESSAY)
            self.assertIn("không gian địa chỉ", str(tb.questions[0].correct_answer))
            self.assertIn("bộ nhớ", tb.questions[0].explanation or "")

    def test_heading_style_mc_not_misclassified_as_essay(self):
        md = """# Đề dùng heading cho trắc nghiệm

## Câu 1. 2 + 2 bằng mấy?

A. 3
B. 4
C. 5

**Đáp án: B**
"""
        info = inspect_markdown_text(md)
        self.assertEqual(info.mc_count, 1)
        self.assertEqual(info.essay_count, 0)
        self.assertEqual(info.detected_mode, QuizMode.MULTIPLE_CHOICE)

    def test_mixed_mc_and_essay_markdown(self):
        md = """# Đề tổng hợp

**Câu 1.** Ngôn ngữ nào biên dịch trực tiếp sang bytecode JVM?
A. Python
B. Java
C. C
**Đáp án: B**

## Câu 2. Trình bày ngắn gọn tính đóng gói trong OOP.

Đóng gói (Encapsulation) ẩn giấu dữ liệu nội bộ và chỉ cho phép tương tác qua giao diện công khai.
"""
        info = inspect_markdown_text(md)
        self.assertEqual(info.mc_count, 1)
        self.assertEqual(info.essay_count, 1)
        self.assertIsNone(info.detected_mode)

        tb_mc = parse_markdown_text(md, mode=QuizMode.MULTIPLE_CHOICE)
        self.assertEqual(len(tb_mc.questions), 1)
        self.assertEqual(tb_mc.questions[0].type, QuizMode.MULTIPLE_CHOICE)

        tb_essay = parse_markdown_text(md, mode=QuizMode.ESSAY)
        self.assertEqual(len(tb_essay.questions), 1)
        self.assertEqual(tb_essay.questions[0].type, QuizMode.ESSAY)

    def test_max_questions_limit_and_none(self):
        blocks = []
        for i in range(1, 61):
            blocks.append(
                f"**Câu {i}.** Câu hỏi số {i}?\nA. Sai\nB. Đúng\n**Đáp án: B**\n"
            )
        md = "# Bộ 60 câu\n\n" + "\n".join(blocks)

        tb_default = parse_markdown_text(md)
        self.assertEqual(len(tb_default.questions), 50)

        tb_all = parse_markdown_text(md, max_questions=None)
        self.assertEqual(len(tb_all.questions), 60)

        tb_10 = parse_markdown_text(md, max_questions=10, shuffle=True, shuffle_choices=True)
        self.assertEqual(len(tb_10.questions), 10)
        for q in tb_10.questions:
            self.assertEqual(q.choices[int(q.correct_answer)], "Đúng")

    def test_invalid_markdown_raises_helpful_error(self):
        with self.assertRaises(ValueError) as ctx:
            parse_markdown_text("# Chỉ có tiêu đề\nKhông có câu hỏi nào.")
        self.assertIn("Không tìm thấy câu hỏi", str(ctx.exception))

    def test_all_existing_testbanks_parse_with_auto_detect(self):
        tb_root = Path(__file__).parent.parent / "testbanks"
        if not tb_root.exists():
            self.skipTest("testbanks directory not present")

        md_files = [p for p in sorted(tb_root.rglob("*.md")) if p.name.lower() != "readme.md"]
        self.assertGreater(len(md_files), 0)

        for md_file in md_files:
            with self.subTest(file=md_file.name):
                by_path = parse_testbank(md_file, max_questions=None)
                by_text = parse_markdown_text(
                    md_file.read_text(encoding="utf-8"),
                    title=md_file.stem,
                    max_questions=None,
                )
                self.assertEqual(len(by_path.questions), len(by_text.questions))
                self.assertGreater(len(by_text.questions), 0)
                # Đảm bảo QuizSession chạy được từ kết quả parse
                session = QuizSession(
                    by_text,
                    QuizConfig(mode=by_text.questions[0].type),
                )
                self.assertEqual(len(session.questions), len(by_text.questions))


class TestRecentFiles(unittest.TestCase):
    def test_recent_files_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            store = tmp_path / "recent.json"
            f1 = tmp_path / "exam1.md"
            f2 = tmp_path / "exam2.md"
            f1.write_text("# 1", encoding="utf-8")
            f2.write_text("# 2", encoding="utf-8")

            self.assertEqual(load_recent_files(storage_path=store), [])

            add_recent_file(f1, storage_path=store)
            add_recent_file(f2, storage_path=store)
            recent = load_recent_files(storage_path=store)
            self.assertEqual(recent, [f2.resolve(), f1.resolve()])

            # Re-adding f1 moves it to the top without duplicates
            add_recent_file(f1, storage_path=store)
            recent = load_recent_files(storage_path=store)
            self.assertEqual(recent, [f1.resolve(), f2.resolve()])

            # Removing f1 leaves only f2
            remove_recent_file(f1, storage_path=store)
            self.assertEqual(load_recent_files(storage_path=store), [f2.resolve()])

            # Deleting f2 on disk hides it from existing list
            f2.unlink()
            self.assertEqual(load_recent_files(storage_path=store), [])

            clear_recent_files(storage_path=store)
            self.assertEqual(load_recent_files(storage_path=store, only_existing=False), [])


if __name__ == "__main__":
    unittest.main()
