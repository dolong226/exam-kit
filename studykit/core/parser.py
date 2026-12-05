from dataclasses import dataclass
import random
import re
from pathlib import Path
from typing import List, Optional, Union

import yaml
from pydantic import ValidationError

from .models import Question, QuizMode, TestBank

_LETTERS = "ABCDEFGH"

# Tên folder (case-insensitive) → QuizMode
_FOLDER_MODE_MAP = {
    "trắc nghiệm": QuizMode.MULTIPLE_CHOICE,
    "trac nghiem": QuizMode.MULTIPLE_CHOICE,
    "multiple_choice": QuizMode.MULTIPLE_CHOICE,
    "multiplechoice": QuizMode.MULTIPLE_CHOICE,
    "tự luận": QuizMode.ESSAY,
    "tu luan": QuizMode.ESSAY,
    "essay": QuizMode.ESSAY,
}

MAX_QUESTIONS = 50  # Giới hạn tối đa mặc định một phiên làm bài


@dataclass
class TestBankInfo:
    """Thông tin tóm tắt bộ đề để hiển thị preview trước khi làm bài."""

    title: str
    description: Optional[str]
    mc_count: int
    essay_count: int

    @property
    def total_count(self) -> int:
        return self.mc_count + self.essay_count

    @property
    def detected_mode(self) -> Optional[QuizMode]:
        if self.mc_count > 0 and self.essay_count == 0:
            return QuizMode.MULTIPLE_CHOICE
        if self.essay_count > 0 and self.mc_count == 0:
            return QuizMode.ESSAY
        return None


def detect_mode_from_path(file_path: Union[str, Path]) -> Optional[QuizMode]:
    """
    Đọc tên các folder cha của file để suy ra QuizMode.
    VD: testbanks/Toán/Trắc nghiệm/bai1.md → MULTIPLE_CHOICE
    Trả về None nếu không xác định được.
    """
    path = Path(file_path)
    for part in path.parts:
        key = part.strip().lower()
        if key in _FOLDER_MODE_MAP:
            return _FOLDER_MODE_MAP[key]
    return None


def parse_testbank(
    file_path: Union[str, Path],
    shuffle: bool = False,
    shuffle_choices: bool = False,
    mode: Optional[QuizMode] = None,
    max_questions: Optional[int] = MAX_QUESTIONS,
) -> TestBank:
    """
    Đọc file testbank và trả về TestBank.
    Hỗ trợ:
      - .yaml / .yml    → YAML parser
      - .md / .markdown → Markdown parser (tự động nhận dạng loại câu hỏi từ folder hoặc nội dung)

    mode                : ép chế độ (MULTIPLE_CHOICE / ESSAY). Nếu None sẽ tự nhận dạng.
    shuffle=True        : xáo trộn thứ tự câu hỏi.
    shuffle_choices=True: xáo trộn thứ tự đáp án A/B/C/D (chỉ trắc nghiệm).
    max_questions       : giới hạn số câu hỏi (None = lấy tất cả).
    """
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file: {path.absolute()}")

    suffix = path.suffix.lower()

    if suffix in (".yaml", ".yml"):
        tb = _parse_yaml(path)
    elif suffix in (".md", ".markdown"):
        effective_mode = mode if mode is not None else detect_mode_from_path(path)
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
        tb = _parse_markdown_text(
            text,
            default_title=path.stem,
            source_name=path.name,
            mode=effective_mode,
        )
    else:
        raise ValueError(
            f"Định dạng file '{suffix}' không được hỗ trợ. Dùng .md, .markdown, .yaml hoặc .yml"
        )

    return _finalize_testbank(
        tb,
        shuffle=shuffle,
        shuffle_choices=shuffle_choices,
        mode=mode,
        max_questions=max_questions,
    )


def parse_multiple_testbanks(
    file_paths: List[Union[str, Path]],
    title: Optional[str] = None,
    shuffle: bool = False,
    shuffle_choices: bool = False,
    mode: Optional[QuizMode] = None,
    max_questions: Optional[int] = MAX_QUESTIONS,
) -> TestBank:
    """Đọc và gộp nhiều file testbank thành một TestBank duy nhất với ID câu hỏi không trùng lặp."""
    if not file_paths:
        raise ValueError("Chưa chọn bộ đề nào.")

    merged_questions: List[Question] = []
    titles: List[str] = []

    for idx, fp in enumerate(file_paths, start=1):
        tb = parse_testbank(
            fp,
            shuffle=False,
            shuffle_choices=False,
            mode=None,
            max_questions=None,
        )
        titles.append(tb.title)
        for q_idx, q in enumerate(tb.questions, start=1):
            merged_questions.append(
                q.model_copy(update={"id": f"b{idx}_{q_idx}_{q.id}"})
            )

    merged_title = title or (
        titles[0] if len(titles) == 1 else f"Tổng hợp {len(file_paths)} bộ đề"
    )
    merged = TestBank(
        title=merged_title,
        description=", ".join(titles),
        questions=merged_questions,
    )
    return _finalize_testbank(
        merged,
        shuffle=shuffle,
        shuffle_choices=shuffle_choices,
        mode=mode,
        max_questions=max_questions,
    )


def parse_markdown_text(
    text: str,
    title: str = "Đề Markdown",
    shuffle: bool = False,
    shuffle_choices: bool = False,
    mode: Optional[QuizMode] = None,
    max_questions: Optional[int] = MAX_QUESTIONS,
) -> TestBank:
    """Parse trực tiếp nội dung Markdown từ chuỗi văn bản (không cần file)."""
    tb = _parse_markdown_text(
        text,
        default_title=title,
        source_name=title,
        mode=mode,
    )
    return _finalize_testbank(
        tb,
        shuffle=shuffle,
        shuffle_choices=shuffle_choices,
        mode=mode,
        max_questions=max_questions,
    )


def inspect_testbank(file_path: Union[str, Path]) -> TestBankInfo:
    """Đọc nhanh toàn bộ thông tin file đề mà không cắt số lượng câu hay xáo trộn."""
    tb = parse_testbank(file_path, shuffle=False, shuffle_choices=False, max_questions=None)
    return _build_info(tb)


def inspect_markdown_text(text: str, default_title: str = "Đề Markdown") -> TestBankInfo:
    """Đọc nhanh thông tin nội dung Markdown dán trực tiếp."""
    tb = parse_markdown_text(
        text,
        title=default_title,
        shuffle=False,
        shuffle_choices=False,
        max_questions=None,
    )
    return _build_info(tb)


def _build_info(tb: TestBank) -> TestBankInfo:
    mc_count = sum(1 for q in tb.questions if q.type == QuizMode.MULTIPLE_CHOICE)
    essay_count = sum(1 for q in tb.questions if q.type == QuizMode.ESSAY)
    return TestBankInfo(
        title=tb.title,
        description=tb.description,
        mc_count=mc_count,
        essay_count=essay_count,
    )


def _finalize_testbank(
    tb: TestBank,
    shuffle: bool = False,
    shuffle_choices: bool = False,
    mode: Optional[QuizMode] = None,
    max_questions: Optional[int] = MAX_QUESTIONS,
) -> TestBank:
    questions = list(tb.questions)

    # 0. Nếu caller yêu cầu lọc theo mode cụ thể, lọc trước khi giới hạn số câu
    if mode is not None:
        questions = [q for q in questions if q.type == mode]

    # 1. Giới hạn số câu: nếu vượt max_questions thì sample ngẫu nhiên
    if max_questions is not None and len(questions) > max_questions:
        questions = random.sample(questions, max_questions)

    # 2. Xáo trộn thứ tự câu hỏi
    if shuffle:
        random.shuffle(questions)

    # 3. Xáo trộn đáp án (chỉ trắc nghiệm) — cập nhật lại correct_answer
    if shuffle_choices:
        questions = [_shuffle_question_choices(q) for q in questions]

    return TestBank(title=tb.title, description=tb.description, questions=questions)


def _shuffle_question_choices(q: Question) -> Question:
    """
    Xáo trộn danh sách choices của một câu trắc nghiệm.
    Cập nhật correct_answer (index) theo vị trí mới của đáp án đúng.
    Câu tự luận hoặc câu không có choices được trả về nguyên vẹn.
    """
    if q.type != QuizMode.MULTIPLE_CHOICE or not q.choices:
        return q

    old_correct_idx = int(q.correct_answer)
    correct_text = q.choices[old_correct_idx]

    new_choices = list(q.choices)
    random.shuffle(new_choices)

    new_correct_idx = new_choices.index(correct_text)

    return Question(
        id=q.id,
        type=q.type,
        content=q.content,
        choices=new_choices,
        correct_answer=new_correct_idx,
        explanation=q.explanation,
    )


# ── YAML parser ───────────────────────────────────────────────────────────────

def _parse_yaml(path: Path) -> TestBank:
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"Lỗi cú pháp YAML trong '{path.name}':\n{e}")

    if not data:
        raise ValueError(f"File '{path.name}' rỗng hoặc không có dữ liệu.")

    try:
        return TestBank(**data)
    except ValidationError as e:
        raise ValueError(f"Dữ liệu không khớp schema trong '{path.name}':\n{e}")


# ── Markdown parser ───────────────────────────────────────────────────────────

def _extract_title_and_description(text: str, default_title: str) -> tuple[str, Optional[str]]:
    title = default_title
    description = None

    h1_matches = re.findall(r"^#(?!#)\s+(.+)", text, re.MULTILINE)
    for candidate in h1_matches:
        cleaned = candidate.strip()
        if cleaned and not re.match(r"^=+\s*.*\s*=+$", cleaned):
            title = cleaned
            break
    else:
        if h1_matches:
            title = h1_matches[0].strip()

    # Chỉ lấy blockquote ở phần đầu (trước câu hỏi đầu tiên) làm description
    first_q = _MC_SPLIT_RE.search(text)
    first_essay = _ESSAY_SPLIT_RE.search(text)
    cut_positions = [m.start() for m in (first_q, first_essay) if m is not None]
    preamble = text[: min(cut_positions)] if cut_positions else text

    bq_lines = re.findall(r"^>\s*(.+)", preamble, re.MULTILINE)
    if bq_lines:
        description = " ".join(bq_lines).strip()

    return title, description


def _parse_markdown(path: Path, mode: Optional[QuizMode] = None) -> TestBank:
    """Giữ hàm nội bộ tương thích ngược khi đọc trực tiếp từ Path."""
    with open(path, "r", encoding="utf-8-sig") as f:
        text = f.read()
    return _parse_markdown_text(
        text,
        default_title=path.stem,
        source_name=path.name,
        mode=mode,
    )


def _parse_markdown_text(
    text: str,
    default_title: str,
    source_name: str,
    mode: Optional[QuizMode] = None,
) -> TestBank:
    """
    Parse nội dung Markdown.
    Nếu mode=None, tự động nhận dạng câu hỏi Trắc nghiệm và/hoặc Tự luận từ nội dung.
    """
    if not text or not text.strip():
        raise ValueError(f"Nội dung '{source_name}' đang rỗng.")

    title, description = _extract_title_and_description(text, default_title)

    if mode == QuizMode.ESSAY:
        questions = _parse_essay_blocks(text, source_name)
    elif mode == QuizMode.MULTIPLE_CHOICE:
        questions = _parse_mc_blocks(text, source_name)
    else:
        mc_questions = _parse_mc_blocks(text, source_name)
        essay_questions = _parse_essay_blocks(text, source_name)
        questions = mc_questions + essay_questions

    if not questions:
        if mode == QuizMode.ESSAY:
            hint = "tự luận (## Câu N. Nội dung + đáp án mẫu bên dưới)"
        elif mode == QuizMode.MULTIPLE_CHOICE:
            hint = "trắc nghiệm (**Câu N.** Nội dung + A. B. C. D. + **Đáp án: X**)"
        else:
            hint = (
                "trắc nghiệm (**Câu N.** ... / A. B. C. D. / **Đáp án: X**) "
                "hoặc tự luận (## Câu N. ... + đáp án mẫu bên dưới)"
            )
        raise ValueError(
            f"Không tìm thấy câu hỏi hợp lệ nào trong '{source_name}'.\n"
            f"Đảm bảo file dùng định dạng {hint}."
        )

    return TestBank(title=title, description=description, questions=questions)


# ── Multiple Choice blocks ────────────────────────────────────────────────────

# Nhận dạng điểm bắt đầu câu hỏi trắc nghiệm ở đầu dòng:
#   **Câu 1.** ...  | **Câu 1:** ... | **Câu 1**: ... | **1.** ...
#   ## Câu 1. ...   | ### Câu 1: ... | Câu 1. ...
_MC_SPLIT_RE = re.compile(
    r"(?="
    r"^(?:\*\*(?:Câu\s+)?\d+[\.\):]?\*\*[\.\):]?"
    r"|#{2,3}\s+(?:Câu\s+)?\d+[\.\):]"
    r"|Câu\s+\d+[\.\):])"
    r")",
    re.MULTILINE | re.IGNORECASE,
)

_MC_HEADER_RE = re.compile(
    r"^(?:"
    r"\*\*(?:Câu\s+)?(\d+)[\.\):]?\*\*[\.\):]?"
    r"|#{2,3}\s+(?:Câu\s+)?(\d+)[\.\):]"
    r"|Câu\s+(\d+)[\.\):]"
    r")\s*(.*)",
    re.IGNORECASE,
)

_CHOICE_RE = re.compile(
    r"^(?:[-*+]\s+)?(?:\*\*\s*)?([A-H])[\.\)]\*?\*?\s+(.+)",
    re.IGNORECASE,
)

_ANSWER_RE = re.compile(
    r"(?:^>\s*)?(?:\*\*)?(?:Đáp\s*án(?:\s*đúng)?|Answer)\s*(?:\*\*)?\s*:\s*(?:\*\*)?\s*([A-H])(?:\b|[\.\)\*]|$)",
    re.IGNORECASE,
)

_EXPL_RE = re.compile(
    r"^(?:>\s*)?\*?\*?(?:Giải\s*thích|Explanation)\s*\*?\*?\s*:\s*(.*)\*?$",
    re.IGNORECASE,
)


def _parse_mc_blocks(text: str, filename: str) -> List[Question]:
    """Tách và parse từng block trắc nghiệm."""
    blocks = _MC_SPLIT_RE.split(text)
    questions: List[Question] = []
    for block in blocks:
        q = _parse_mc_block(block.strip())
        if q is not None:
            questions.append(q)
    return questions


def _clean_md(text: str) -> str:
    """Bỏ markdown bold/italic/blockquote."""
    text = re.sub(r"^>\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", text)
    text = re.sub(r"_{1,3}(.*?)_{1,3}", r"\1", text)
    return text.strip()


def _parse_mc_block(block: str) -> Optional[Question]:
    if not block:
        return None

    lines = [l.rstrip() for l in block.splitlines()]
    lines = [l for l in lines if l.strip() and not re.match(r"^\s*-{3,}\s*$", l)]
    if not lines:
        return None

    m = _MC_HEADER_RE.match(lines[0].strip())
    if not m:
        return None

    q_id_num = m.group(1) or m.group(2) or m.group(3)
    q_content_first = _clean_md(m.group(4))

    content_lines = [q_content_first] if q_content_first else []
    choices: List[str] = []
    correct_letter = ""
    explanation_parts: List[str] = []

    i = 1
    while i < len(lines):
        stripped = lines[i].strip()
        if _CHOICE_RE.match(stripped) or _ANSWER_RE.search(stripped):
            break
        if re.match(r"^#{1,6}\s+", stripped):
            break
        cleaned = _clean_md(stripped)
        if cleaned:
            content_lines.append(cleaned)
        i += 1

    found_answer = False
    while i < len(lines):
        stripped = lines[i].strip()

        # Gặp heading mới (VD: ## Phần 2 ...) thì dừng block
        if re.match(r"^#{1,6}\s+", stripped):
            break

        cm = _CHOICE_RE.match(stripped)
        if cm and not found_answer:
            choices.append(_clean_md(cm.group(2)))
            i += 1
            continue

        am = _ANSWER_RE.search(stripped)
        if am:
            correct_letter = am.group(1).upper()
            found_answer = True
            i += 1
            continue

        em = _EXPL_RE.match(stripped)
        if em:
            expl_text = _clean_md(em.group(1))
            if expl_text:
                explanation_parts.append(expl_text)
            i += 1
            while i < len(lines):
                nxt = lines[i].strip()
                if (
                    re.match(r"^#{1,6}\s+", nxt)
                    or _CHOICE_RE.match(nxt)
                    or _ANSWER_RE.search(nxt)
                ):
                    break
                cleaned = _clean_md(nxt)
                if cleaned:
                    explanation_parts.append(cleaned)
                i += 1
            continue

        # Hỗ trợ dòng blockquote giải thích ngay sau dòng > **Đáp án: X**
        if found_answer and stripped.startswith(">"):
            cleaned = _clean_md(stripped)
            if cleaned:
                explanation_parts.append(cleaned)
            i += 1
            continue

        i += 1

    content = " ".join(content_lines).strip()
    if not content or not choices or not correct_letter or correct_letter not in _LETTERS:
        return None

    correct_index = _LETTERS.index(correct_letter)
    if correct_index >= len(choices):
        return None

    return Question(
        id=f"q{q_id_num}",
        type=QuizMode.MULTIPLE_CHOICE,
        content=content,
        choices=choices,
        correct_answer=correct_index,
        explanation=" ".join(explanation_parts) if explanation_parts else None,
    )


# ── Essay blocks ──────────────────────────────────────────────────────────────

_ESSAY_SPLIT_RE = re.compile(
    r"(?=^#{2,3}\s+(?:Câu\s+)?\d+[\.\):])",
    re.MULTILINE | re.IGNORECASE,
)

_ESSAY_HEADER_RE = re.compile(
    r"^#{2,3}\s+(?:Câu\s+)?(\d+)[\.\):]\s*(.*)",
    re.IGNORECASE,
)


def _parse_essay_blocks(text: str, filename: str) -> List[Question]:
    """
    Parse tự luận. Format:

        ## Câu N. Nội dung câu hỏi
        (dòng trống)
        Đây là đáp án mẫu.
        Có thể nhiều dòng.
        (dòng trống)
        *Giải thích: ...* (tùy chọn)

    Câu hỏi bắt đầu bằng ## hoặc ### (H2/H3).
    Tự động bỏ qua các block thực chất là trắc nghiệm (có A/B/C/D + Đáp án).
    """
    blocks = _ESSAY_SPLIT_RE.split(text)

    questions: List[Question] = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue

        # Nếu block này hợp lệ theo định dạng trắc nghiệm thì không parse như tự luận
        if _parse_mc_block(block) is not None:
            continue

        lines = [l.rstrip() for l in block.splitlines()]
        lines = [l for l in lines if not re.match(r"^\s*-{3,}\s*$", l)]
        if not lines:
            continue

        hm = _ESSAY_HEADER_RE.match(lines[0].strip())
        if not hm:
            continue

        q_id_num = hm.group(1)
        q_content_first = hm.group(2).strip()

        # Gom thêm dòng nội dung câu hỏi cho đến dòng trống đầu tiên
        content_lines = [q_content_first] if q_content_first else []
        i = 1
        while i < len(lines) and lines[i].strip():
            if re.match(r"^#{1,6}\s+", lines[i].strip()):
                break
            content_lines.append(lines[i].strip())
            i += 1

        # Bỏ qua dòng trống giữa câu hỏi và đáp án
        while i < len(lines) and not lines[i].strip():
            i += 1

        # Gom đáp án: các dòng không phải giải thích, cho đến dòng trống hoặc heading mới
        answer_lines: List[str] = []
        explanation_parts: List[str] = []

        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            if re.match(r"^#{1,6}\s+", stripped):
                break

            em = _EXPL_RE.match(stripped)
            if em:
                expl_text = _clean_md(em.group(1))
                if expl_text:
                    explanation_parts.append(expl_text)
                i += 1
                while i < len(lines) and lines[i].strip() and not re.match(r"^#{1,6}\s+", lines[i].strip()):
                    explanation_parts.append(_clean_md(lines[i]))
                    i += 1
                break
            elif not stripped:
                if answer_lines:
                    i += 1
                    while i < len(lines) and not lines[i].strip():
                        i += 1
                    if i < len(lines):
                        em2 = _EXPL_RE.match(lines[i].strip())
                        if em2:
                            expl_text = _clean_md(em2.group(1))
                            if expl_text:
                                explanation_parts.append(expl_text)
                            i += 1
                            while i < len(lines) and lines[i].strip() and not re.match(r"^#{1,6}\s+", lines[i].strip()):
                                explanation_parts.append(_clean_md(lines[i]))
                                i += 1
                    break
                else:
                    i += 1
                    continue
            else:
                answer_lines.append(stripped)
                i += 1

        content = " ".join(content_lines).strip()
        answer = "\n".join(answer_lines).strip()

        if not content or not answer:
            continue

        questions.append(
            Question(
                id=f"q{q_id_num}",
                type=QuizMode.ESSAY,
                content=content,
                choices=None,
                correct_answer=answer,
                explanation=" ".join(explanation_parts) if explanation_parts else None,
            )
        )

    return questions
