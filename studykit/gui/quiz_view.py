"""
QuizView — Màn hình làm bài.
Xử lý cả 2 chế độ: Multiple Choice và Essay.

Fixes so với bản cũ:
- _show_mc_feedback: không còn destroy frame → dùng clear children đúng cách
- _reveal_essay_answer: fix điều kiện text nút "Xem kết quả" câu cuối
- Essay mode: luôn submit sau khi xem đáp án để engine tịnh tiến index đúng
"""

import time
import customtkinter as ctk
from typing import Callable, Dict, List, Optional, Union

from studykit.core.models import Question, QuizMode, UserResponse
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .widgets import (
    AppButton, Card, SectionLabel, BodyLabel,
    ProgressBar, ScoreChip, ExplanationBox, ChoiceButton, Divider,
    QuestionMiniMap, bind_auto_wrap, format_duration,
)

CHOICE_LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"]


class QuizView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        session: QuizSession,
        on_finish: Callable[[QuizSession], None],
        on_back: Callable,
    ):
        super().__init__(master, fg_color=T.BG_PRIMARY, corner_radius=0)
        self._session = session
        self._on_finish = on_finish
        self._on_back = on_back

        self._total = len(session.questions)
        self._exam_mode = bool(session.config.exam_mode)
        self._exam_index = 0
        self._exam_answers: Dict[int, Union[int, str]] = {}
        self._essay_textbox: Optional[ctk.CTkTextbox] = None

        self._time_limit_seconds: Optional[int] = (
            session.config.time_limit_minutes * 60
            if (self._exam_mode and session.config.time_limit_minutes)
            else None
        )
        self._start_monotonic: Optional[float] = time.monotonic() if self._exam_mode else None
        self._elapsed_seconds: int = 0
        self._timer_after_id: Optional[str] = None
        self._exam_submitted: bool = False
        self._active_dialog: Optional[ctk.CTkToplevel] = None
        self._timer_chip: Optional[ctk.CTkLabel] = None

        self._current_q: Optional[Question] = None
        self._answered = False
        self._answer_revealed = False
        self._correct_so_far = 0
        self._choice_buttons: List[ChoiceButton] = []
        self._feedback_frame: Optional[ctk.CTkFrame] = None
        self._essay_answer_frame: Optional[ctk.CTkFrame] = None

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0)
        self.rowconfigure(1, weight=1)

        self._build_topbar()
        self._build_body()
        self._build_minimap()
        self._build_bottombar()
        self._load_current_question()

        if self._exam_mode:
            self.bind("<Destroy>", lambda e: self._stop_timer() if e.widget is self else None, add="+")
            self._update_timer_display()
            self._timer_after_id = self.after(250, self._tick_timer)

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_topbar(self):
        bar = ctk.CTkFrame(self, fg_color=T.BG_SECONDARY, corner_radius=0, height=56)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        bar.columnconfigure(1, weight=1)

        AppButton(
            bar, text="← Thoát", command=self._confirm_back,
            style="neutral", width=90, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=0, padx=12, pady=10)

        self._progress_label = ctk.CTkLabel(
            bar, text="", font=T.FONT_BODY_BOLD, text_color=T.TEXT_PRIMARY,
        )
        self._progress_label.grid(row=0, column=1, pady=10)

        next_col = 2
        if self._exam_mode:
            self._timer_chip = ctk.CTkLabel(
                bar,
                text="",
                font=T.FONT_SMALL_BOLD,
                text_color=T.TEXT_PRIMARY,
                fg_color=T.BG_CARD,
                corner_radius=6,
            )
            self._timer_chip.grid(row=0, column=next_col, padx=(12, 0), pady=10)
            next_col += 1

        self._score_chip = ScoreChip(bar, "0/0")
        self._score_chip.grid(row=0, column=next_col, padx=(8 if self._exam_mode else 12, 6), pady=10)
        next_col += 1

        self._theme_btn = ctk.CTkButton(
            bar,
            text=self._theme_btn_label(),
            command=self._on_toggle_theme,
            fg_color=T.BG_CARD,
            hover_color=T.BG_HOVER,
            text_color=T.TEXT_PRIMARY,
            border_width=1,
            border_color=T.BORDER_DEFAULT,
            font=T.FONT_BODY,
            width=T.BTN_HEIGHT_SM,
            height=T.BTN_HEIGHT_SM,
            corner_radius=T.BTN_CORNER,
        )
        self._theme_btn.grid(row=0, column=next_col, padx=(0, 12), pady=10)

    def _theme_btn_label(self, mode: Optional[str] = None) -> str:
        cur = mode or (
            self.winfo_toplevel().get_theme_mode()
            if hasattr(self.winfo_toplevel(), "get_theme_mode")
            else "dark"
        )
        return "☀" if cur == "dark" else "☾"

    def _on_toggle_theme(self):
        top = self.winfo_toplevel()
        if hasattr(top, "toggle_theme_mode"):
            top.toggle_theme_mode()

    def on_theme_changed(self, mode: str):
        self._theme_btn.configure(text=self._theme_btn_label(mode))

    # ── Bộ đếm thời gian (chỉ ở chế độ Kiểm tra) ────────────────────────────

    def _stop_timer(self):
        if self._timer_after_id is not None:
            try:
                self.after_cancel(self._timer_after_id)
            except Exception:
                pass
            self._timer_after_id = None

    def _close_active_dialog(self):
        if self._active_dialog is not None:
            try:
                if self._active_dialog.winfo_exists():
                    self._active_dialog.destroy()
            except Exception:
                pass
            self._active_dialog = None

    def _update_timer_display(self):
        if not self._exam_mode or self._timer_chip is None or not self._timer_chip.winfo_exists():
            return
        if self._start_monotonic is not None:
            self._elapsed_seconds = max(0, int(time.monotonic() - self._start_monotonic))

        if self._time_limit_seconds is not None:
            remaining = max(0, self._time_limit_seconds - self._elapsed_seconds)
            if remaining <= 60:
                color = T.TEXT_ERROR
            elif remaining <= 300 and self._time_limit_seconds > 300:
                color = T.TEXT_WARNING
            else:
                color = T.TEXT_PRIMARY
            self._timer_chip.configure(
                text=f"  ⏱  {format_duration(remaining)}  ",
                text_color=color,
            )
        else:
            self._timer_chip.configure(
                text=f"  ⏱  {format_duration(self._elapsed_seconds)}  ",
                text_color=T.TEXT_PRIMARY,
            )

    def _tick_timer(self):
        if not self._exam_mode or self._exam_submitted:
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return

        self._update_timer_display()
        if self._time_limit_seconds is not None and self._elapsed_seconds >= self._time_limit_seconds:
            self._submit_exam(timed_out=True)
            return

        self._timer_after_id = self.after(250, self._tick_timer)

    def _build_body(self):
        self._body = ctk.CTkScrollableFrame(
            self, fg_color=T.BG_PRIMARY, corner_radius=0,
            scrollbar_button_color=T.BG_CARD,
            scrollbar_button_hover_color=T.BTN_PRIMARY,
        )
        self._body.grid(row=1, column=0, sticky="nsew")
        self._body.columnconfigure(0, weight=1)

    def _build_minimap(self):
        has_mc = any(q.type == QuizMode.MULTIPLE_CHOICE for q in self._session.questions)
        self._minimap = QuestionMiniMap(
            self,
            total=self._total,
            on_select=self._jump_to_exam_question if self._exam_mode else None,
            columns=5,
            show_correctness=(not self._exam_mode and has_mc),
        )
        self._minimap.grid(
            row=1, column=1, sticky="ne",
            padx=(0, T.PADDING_OUTER), pady=(T.PADDING_OUTER, T.PADDING_OUTER),
        )

    def _build_bottombar(self):
        bar = ctk.CTkFrame(self, fg_color=T.BG_SECONDARY, corner_radius=0, height=64)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        bar.columnconfigure(0, weight=1)

        self._progress_bar = ProgressBar(bar)
        self._progress_bar.grid(row=0, column=0, columnspan=3, sticky="ew", padx=0, pady=(0, 0))
        self._progress_bar.set(0)

        btn_frame = ctk.CTkFrame(bar, fg_color="transparent")
        btn_frame.grid(row=1, column=0, columnspan=3, pady=(8, 8))

        self._prev_btn = AppButton(
            btn_frame, text="← Câu trước",
            command=self._prev_question,
            style="secondary", width=135, height=T.BTN_HEIGHT_SM,
        )
        self._prev_btn.grid(row=0, column=0, padx=8)

        self._reveal_btn = AppButton(
            btn_frame, text="👁  Xem đáp án",
            command=self._reveal_essay_answer,
            style="secondary", width=160, height=T.BTN_HEIGHT_SM,
        )
        self._reveal_btn.grid(row=0, column=1, padx=8)

        self._next_btn = AppButton(
            btn_frame, text="Tiếp theo →",
            command=self._next_question,
            style="primary" if not self._exam_mode else "secondary",
            width=150, height=T.BTN_HEIGHT_SM,
        )
        self._next_btn.grid(row=0, column=2, padx=8)

        self._submit_exam_btn = AppButton(
            btn_frame, text="🏁  Nộp bài",
            command=self._confirm_submit_exam,
            style="primary", width=140, height=T.BTN_HEIGHT_SM,
        )
        self._submit_exam_btn.grid(row=0, column=3, padx=8)

        self._prev_btn.grid_remove()
        self._reveal_btn.grid_remove()
        self._next_btn.grid_remove()
        self._submit_exam_btn.grid_remove()

    # ── Render câu hỏi ───────────────────────────────────────────────────────

    def _clear_body(self):
        for widget in self._body.winfo_children():
            widget.destroy()
        self._choice_buttons = []
        self._feedback_frame = None
        self._essay_answer_frame = None
        self._essay_textbox = None
        self._answered = False
        self._answer_revealed = False
        self._reveal_btn.configure(state="normal")
        self._prev_btn.grid_remove()
        self._reveal_btn.grid_remove()
        self._next_btn.grid_remove()
        self._submit_exam_btn.grid_remove()

    def _exam_answered_count(self) -> int:
        count = 0
        for i in range(self._total):
            val = self._exam_answers.get(i)
            if val is not None and (not isinstance(val, str) or val.strip() != ""):
                count += 1
        return count

    def _update_exam_progress(self):
        answered = self._exam_answered_count()
        self._score_chip.configure(text=f"  Đã làm: {answered}/{self._total}  ")
        self._progress_bar.set(answered / self._total if self._total else 0)
        self._update_minimap()

    def _update_minimap(self):
        if not hasattr(self, "_minimap") or self._minimap is None:
            return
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

        if self._answered or self._answer_revealed:
            current_idx = max(0, self._session.current_index - 1)
        else:
            current_idx = self._session.current_index
        self._minimap.update_states(
            current_index=current_idx,
            states=states,
            answered_count=len(responses),
        )

    def _load_current_question(self):
        self._clear_body()

        if self._exam_mode:
            if not (0 <= self._exam_index < self._total):
                self._finish()
                return
            q = self._session.questions[self._exam_index]
            self._current_q = q
            idx = self._exam_index + 1

            self._progress_label.configure(text=f"Kiểm tra  ·  Câu {idx} / {self._total}")
            self._update_exam_progress()

            if q.type == QuizMode.MULTIPLE_CHOICE:
                self._render_mc_question(q)
            else:
                self._render_essay_question(q)

            self._prev_btn.configure(state="normal" if self._exam_index > 0 else "disabled")
            self._next_btn.configure(
                text="Tiếp theo →",
                state="normal" if self._exam_index < self._total - 1 else "disabled",
            )
            self._prev_btn.grid()
            self._next_btn.grid()
            self._submit_exam_btn.grid()
            return

        q = self._session.get_next_question()
        if q is None:
            self._finish()
            return

        self._current_q = q
        idx = self._session.current_index + 1

        self._progress_label.configure(text=f"Câu {idx} / {self._total}")
        self._score_chip.update_score(self._correct_so_far, self._session.current_index)
        self._progress_bar.set(self._session.current_index / self._total)
        self._update_minimap()

        if q.type == QuizMode.MULTIPLE_CHOICE:
            self._render_mc_question(q)
        else:
            self._render_essay_question(q)

    def _render_mc_question(self, q: Question):
        outer = ctk.CTkFrame(self._body, fg_color="transparent")
        outer.grid(row=0, column=0, sticky="nsew", padx=T.PADDING_OUTER, pady=T.PADDING_OUTER)
        outer.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            outer, text="  TRẮC NGHIỆM  ",
            font=T.FONT_SMALL_BOLD, text_color=T.BTN_PRIMARY,
            fg_color=T.BG_CARD, corner_radius=4,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        q_card = Card(outer, color=T.BG_SECONDARY)
        q_card.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        q_card.columnconfigure(0, weight=1)

        q_lbl = ctk.CTkLabel(
            q_card, text=q.content,
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY,
            wraplength=300, justify="left", anchor="w",
        )
        q_lbl.grid(row=0, column=0, padx=T.PADDING_INNER, pady=T.PADDING_INNER, sticky="ew")
        bind_auto_wrap(q_card, q_lbl, horizontal_margin=T.PADDING_INNER * 2 + 12)

        choices_frame = ctk.CTkFrame(outer, fg_color="transparent")
        choices_frame.grid(row=2, column=0, sticky="ew")
        choices_frame.columnconfigure(0, weight=1)

        saved_choice = self._exam_answers.get(self._exam_index) if self._exam_mode else None
        for i, choice_text in enumerate(q.choices or []):
            letter = CHOICE_LETTERS[i] if i < len(CHOICE_LETTERS) else str(i)
            btn = ChoiceButton(
                choices_frame, letter=letter, text=choice_text,
                command=lambda i=i: self._on_mc_answer(i),
            )
            btn.grid(row=i, column=0, sticky="ew", pady=4)
            if self._exam_mode and saved_choice is not None and i == saved_choice:
                btn.set_state("selected")
            self._choice_buttons.append(btn)

        # Vùng feedback (ẩn ban đầu, dùng CTkFrame thật để có thể add child sau)
        self._feedback_frame = ctk.CTkFrame(outer, fg_color="transparent")
        self._feedback_frame.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self._feedback_frame.columnconfigure(0, weight=1)

    def _render_essay_question(self, q: Question):
        outer = ctk.CTkFrame(self._body, fg_color="transparent")
        outer.grid(row=0, column=0, sticky="nsew", padx=T.PADDING_OUTER, pady=T.PADDING_OUTER)
        outer.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            outer, text="  TỰ LUẬN  ",
            font=T.FONT_SMALL_BOLD, text_color=T.TEXT_WARNING,
            fg_color=T.BG_CARD, corner_radius=4,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        q_card = Card(outer, color=T.BG_SECONDARY)
        q_card.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        q_card.columnconfigure(0, weight=1)

        q_lbl = ctk.CTkLabel(
            q_card, text=q.content,
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY,
            wraplength=300, justify="left", anchor="w",
        )
        q_lbl.grid(row=0, column=0, padx=T.PADDING_INNER, pady=T.PADDING_INNER, sticky="ew")
        bind_auto_wrap(q_card, q_lbl, horizontal_margin=T.PADDING_INNER * 2 + 12)

        if self._exam_mode:
            ctk.CTkLabel(
                outer,
                text="✏️  Nhập câu trả lời của bạn (đáp án mẫu sẽ hiện sau khi nộp bài):",
                font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, justify="left",
            ).grid(row=2, column=0, sticky="w", pady=(0, 8))

            self._essay_textbox = ctk.CTkTextbox(
                outer,
                height=180,
                font=T.FONT_BODY,
                fg_color=T.BG_SECONDARY,
                text_color=T.TEXT_PRIMARY,
                border_color=T.BORDER_DEFAULT,
                border_width=1,
                corner_radius=8,
                wrap="word",
            )
            self._essay_textbox.grid(row=3, column=0, sticky="ew")
            draft = str(self._exam_answers.get(self._exam_index, ""))
            if draft:
                self._essay_textbox.insert("0.0", draft)
            self._essay_textbox.bind(
                "<KeyRelease>",
                lambda _e: (self._save_current_essay_draft(), self._update_exam_progress()),
            )
            return

        ctk.CTkLabel(
            outer,
            text='Hãy suy nghĩ câu trả lời, sau đó bấm "Xem đáp án" để kiểm tra.',
            font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, justify="left",
        ).grid(row=2, column=0, sticky="w", pady=(0, 12))

        self._essay_answer_frame = ctk.CTkFrame(outer, fg_color="transparent")
        self._essay_answer_frame.grid(row=3, column=0, sticky="ew")
        self._essay_answer_frame.columnconfigure(0, weight=1)

        self._reveal_btn.grid()
        self._next_btn.grid_remove()

    # ── Logic trả lời ────────────────────────────────────────────────────────

    def _on_mc_answer(self, chosen_idx: int):
        if self._exam_mode:
            self._exam_answers[self._exam_index] = chosen_idx
            for i, btn in enumerate(self._choice_buttons):
                btn.set_state("selected" if i == chosen_idx else "default")
            self._update_exam_progress()
            return

        if self._answered:
            return
        self._answered = True

        for btn in self._choice_buttons:
            btn.configure(state="disabled")

        correct_idx = int(self._current_q.correct_answer)

        for i, btn in enumerate(self._choice_buttons):
            if i == correct_idx:
                btn.set_state("correct")
            elif i == chosen_idx and chosen_idx != correct_idx:
                btn.set_state("wrong")

        response = self._session.submit_answer(chosen_idx)

        if response.is_correct:
            self._correct_so_far += 1

        self._score_chip.update_score(self._correct_so_far, self._session.current_index)
        self._update_minimap()

        # Luôn hiện feedback inline (đáp án đúng/sai + giải thích nếu có)
        self._show_mc_feedback(response, chosen_idx, correct_idx)

        is_last = self._session.current_index >= self._total
        self._next_btn.configure(
            text="🏁  Xem kết quả" if is_last else "Tiếp theo →"
        )
        self._next_btn.grid()

    def _show_mc_feedback(self, response: UserResponse, chosen: int, correct: int):
        """Hiện kết quả đúng/sai và giải thích trong feedback_frame."""
        # Xóa nội dung cũ trong frame (KHÔNG destroy frame)
        for w in self._feedback_frame.winfo_children():
            w.destroy()

        if response.is_correct:
            status_color = T.TEXT_SUCCESS
            status_text = "✓  Đúng rồi!"
        else:
            correct_letter = CHOICE_LETTERS[correct] if correct < len(CHOICE_LETTERS) else str(correct)
            status_color = T.TEXT_ERROR
            status_text = f"✗  Sai!  Đáp án đúng là:  {correct_letter}"

        ctk.CTkLabel(
            self._feedback_frame, text=status_text,
            font=T.FONT_BODY_BOLD, text_color=status_color,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        if response.explanation:
            ctk.CTkLabel(
                self._feedback_frame, text="Giải thích:",
                font=T.FONT_SMALL_BOLD, text_color=T.TEXT_SECONDARY,
            ).grid(row=1, column=0, sticky="w", pady=(0, 4))

            ExplanationBox(
                self._feedback_frame, text=response.explanation, height=100,
            ).grid(row=2, column=0, sticky="ew")

    def _reveal_essay_answer(self):
        if self._answer_revealed:
            return
        self._answer_revealed = True
        self._reveal_btn.configure(state="disabled")

        q = self._current_q
        container = self._essay_answer_frame
        container.columnconfigure(0, weight=1)

        Divider(container).grid(row=0, column=0, sticky="ew", pady=(0, 12))

        ctk.CTkLabel(
            container, text="Đáp án mẫu:",
            font=T.FONT_SMALL_BOLD, text_color=T.TEXT_SECONDARY,
        ).grid(row=1, column=0, sticky="w", pady=(0, 6))

        answer_box = ctk.CTkFrame(
            container, fg_color=T.BG_CARD, corner_radius=8,
            border_width=1, border_color=T.BORDER_SUCCESS,
        )
        answer_box.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        answer_box.columnconfigure(0, weight=1)

        ans_lbl = ctk.CTkLabel(
            answer_box, text=str(q.correct_answer),
            font=T.FONT_BODY, text_color=T.TEXT_SUCCESS,
            wraplength=300, justify="left", anchor="w",
        )
        ans_lbl.grid(row=0, column=0, padx=T.PADDING_INNER, pady=T.PADDING_INNER, sticky="ew")
        bind_auto_wrap(answer_box, ans_lbl, horizontal_margin=T.PADDING_INNER * 2 + 12)

        if q.explanation:
            ctk.CTkLabel(
                container, text="Giải thích:",
                font=T.FONT_SMALL_BOLD, text_color=T.TEXT_SECONDARY,
            ).grid(row=3, column=0, sticky="w", pady=(0, 6))

            ExplanationBox(
                container, text=q.explanation, height=100,
            ).grid(row=4, column=0, sticky="ew", pady=(0, 12))

        # Submit để engine tịnh tiến index
        self._session.submit_answer("[đã xem đáp án]")
        self._update_minimap()

        # Fix: kiểm tra đúng sau khi submit (current_index đã tăng)
        is_last = self._session.current_index >= self._total
        self._next_btn.configure(
            text="🏁  Xem kết quả" if is_last else "Tiếp theo →"
        )
        self._next_btn.grid()

    # ── Điều hướng ───────────────────────────────────────────────────────────

    def _save_current_essay_draft(self):
        if (
            self._exam_mode
            and self._current_q is not None
            and self._current_q.type == QuizMode.ESSAY
            and self._essay_textbox is not None
        ):
            txt = self._essay_textbox.get("0.0", "end").strip()
            if txt:
                self._exam_answers[self._exam_index] = txt
            else:
                self._exam_answers.pop(self._exam_index, None)

    def _jump_to_exam_question(self, target_idx: int):
        if not self._exam_mode:
            return
        if not (0 <= target_idx < self._total) or target_idx == self._exam_index:
            return
        self._save_current_essay_draft()
        self._exam_index = target_idx
        self._load_current_question()

    def _prev_question(self):
        if not self._exam_mode:
            return
        self._save_current_essay_draft()
        if self._exam_index > 0:
            self._exam_index -= 1
            self._load_current_question()

    def _next_question(self):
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

    def _confirm_submit_exam(self):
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

        dialog = ctk.CTkToplevel(self)
        self._active_dialog = dialog
        dialog.title("Xác nhận nộp bài")
        dialog.geometry("380x170")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()

        ctk.CTkLabel(
            dialog,
            text=msg,
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY,
            wraplength=340, justify="center",
        ).pack(pady=(24, 16), padx=20)

        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack()

        AppButton(
            btn_frame, text="Làm tiếp", command=dialog.destroy,
            style="secondary", width=130, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=0, padx=8)

        AppButton(
            btn_frame, text="🏁  Nộp bài",
            command=lambda: (dialog.destroy(), self._submit_exam()),
            style="primary", width=130, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=1, padx=8)

    def _submit_exam(self, timed_out: bool = False):
        if self._exam_submitted:
            return
        self._exam_submitted = True
        self._stop_timer()
        self._close_active_dialog()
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

    def _finish(self):
        self._stop_timer()
        self._progress_bar.set(1.0)
        self._on_finish(self._session)

    def _confirm_back(self):
        dialog = ctk.CTkToplevel(self)
        self._active_dialog = dialog
        dialog.title("Xác nhận thoát")
        dialog.geometry("340x160")
        dialog.resizable(False, False)
        dialog.configure(fg_color=T.BG_SECONDARY)
        dialog.grab_set()
        dialog.focus()

        ctk.CTkLabel(
            dialog,
            text="Bạn chắc chắn muốn thoát?\nTiến độ hiện tại sẽ không được lưu.",
            font=T.FONT_BODY, text_color=T.TEXT_PRIMARY, justify="center",
        ).pack(pady=(24, 16))

        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack()

        AppButton(
            btn_frame, text="Tiếp tục làm", command=dialog.destroy,
            style="secondary", width=130, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=0, padx=8)

        AppButton(
            btn_frame, text="Thoát",
            command=lambda: (dialog.destroy(), self._stop_timer(), self._on_back()),
            style="danger", width=130, height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=1, padx=8)