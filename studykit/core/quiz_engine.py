from typing import Dict, List, Optional, Union
from .models import TestBank, QuizConfig, Question, UserResponse, QuizResult, QuizMode


class QuizSession:
    """Quản lý trạng thái và logic thuần của một phiên làm bài (Session) độc lập."""
    
    def __init__(self, testbank: TestBank, config: QuizConfig):
        self.testbank = testbank
        self.config = config
        # Lọc danh sách câu hỏi (Trắc nghiệm / Tự luận)
        self.questions: List[Question] = [
            q for q in testbank.questions if q.type == config.mode
        ]
        self.current_index = 0
        self.responses: List[UserResponse] = []
        self.elapsed_seconds: Optional[int] = None
        self.timed_out: bool = False

    def get_next_question(self) -> Optional[Question]:
        """Lấy câu hỏi tiếp theo để hiển thị. Trả về None nếu đã hết bộ đề."""
        if self.current_index < len(self.questions):
            return self.questions[self.current_index]
        return None

    def submit_answer(self, user_answer: Union[int, str, None]) -> UserResponse:
        """Nộp câu trả lời cho câu hỏi hiện tại, chấm điểm và chuyển sang câu kế tiếp."""
        if self.current_index >= len(self.questions):
            raise IndexError("Đã hết câu hỏi trong phiên làm bài này.")

        current_q = self.questions[self.current_index]
        is_correct = False
        unanswered = user_answer is None or (isinstance(user_answer, str) and not user_answer.strip())

        # --- Logic Chấm Điểm ---
        if unanswered:
            user_answer_str = "(Chưa trả lời)"
            is_correct = False
        elif current_q.type == QuizMode.MULTIPLE_CHOICE:
            # So sánh index số nguyên của trắc nghiệm (A=0, B=1, C=2...)
            is_correct = int(user_answer) == int(current_q.correct_answer)
            user_answer_str = str(user_answer)
        elif current_q.type == QuizMode.ESSAY:
            # Tự luận đơn giản: Chuẩn hóa chuỗi (bỏ khoảng trống thừa, viết thường) để so sánh thô
            # Phần này sẽ tích hợp Agent/LLM ở các phiên bản sau
            clean_user = str(user_answer).strip().lower()
            clean_correct = str(current_q.correct_answer).strip().lower()
            is_correct = clean_user == clean_correct
            user_answer_str = str(user_answer).strip()
        else:
            user_answer_str = str(user_answer)

        # Lưu lại phản hồi của người dùng cho câu hỏi này
        response = UserResponse(
            question_id=current_q.id,
            question_content=current_q.content,
            user_answer=user_answer_str,
            correct_answer=str(current_q.correct_answer),
            choices=list(current_q.choices) if current_q.choices else None,
            is_correct=is_correct,
            explanation=current_q.explanation
        )
        
        self.responses.append(response)
        self.current_index += 1  # Tịnh tiến sang câu hỏi tiếp theo
        return response

    def submit_exam(
        self,
        answers: Dict[int, Union[int, str, None]],
        elapsed_seconds: Optional[int] = None,
        timed_out: bool = False,
    ) -> QuizResult:
        """Chấm toàn bộ câu hỏi của bài kiểm tra theo map {question_index: answer}."""
        self.current_index = 0
        self.responses = []
        self.elapsed_seconds = max(0, int(elapsed_seconds)) if elapsed_seconds is not None else None
        self.timed_out = bool(timed_out)
        for idx in range(len(self.questions)):
            self.submit_answer(answers.get(idx))
        return self.get_result()

    def get_result(self) -> QuizResult:
        """Tính toán kết quả tổng thể sau khi hoàn thành lượt làm bài."""
        total = len(self.questions)
        correct_count = sum(1 for r in self.responses if r.is_correct)
        wrong_responses = [r for r in self.responses if not r.is_correct]
        if self.config.exam_mode:
            time_limit_seconds = (
                self.config.time_limit_minutes * 60
                if self.config.time_limit_minutes
                else None
            )
            elapsed_seconds = self.elapsed_seconds
            timed_out = self.timed_out
        else:
            time_limit_seconds = None
            elapsed_seconds = None
            timed_out = False

        return QuizResult(
            total_questions=total,
            correct_count=correct_count,
            score_string=f"{correct_count}/{total}",
            wrong_responses=wrong_responses,
            elapsed_seconds=elapsed_seconds,
            time_limit_seconds=time_limit_seconds,
            timed_out=timed_out,
        )