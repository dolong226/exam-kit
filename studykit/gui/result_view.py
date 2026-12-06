"""
ResultView — Màn hình kết quả sau khi hoàn thành quiz / kiểm tra.
Hiển thị điểm, danh sách câu sai (hoặc toàn bộ đáp án trong chế độ Kiểm tra) + giải thích.
"""

import customtkinter as ctk
from pathlib import Path
from typing import Callable, Dict, List, Optional

from studykit.core.models import Question, QuizMode, QuizResult, UserResponse
from studykit.core.quiz_engine import QuizSession
from . import theme as T
from .widgets import AppButton, Card, SectionLabel, BodyLabel, Divider, bind_auto_wrap, format_duration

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


class ResultView(ctk.CTkFrame):
    """
    Frame kết quả.
    on_home() quay về HomeView.
    on_retry() làm lại với cùng testbank.
    """

    def __init__(
        self,
        master,
        session: QuizSession,
        on_home: Callable,
        on_retry: Callable,
    ):
        super().__init__(master, fg_color=T.BG_PRIMARY, corner_radius=0)
        self._session = session
        self._on_home = on_home
        self._on_retry = on_retry

        self._result = session.get_result()
        self._mode = session.config.mode
        self._exam_mode = bool(session.config.exam_mode)
        self._question_map: Dict[str, Question] = {q.id: q for q in session.questions}
        self._review_list_frame: Optional[ctk.CTkFrame] = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self._build_ui()

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_topbar()
        self._build_body()

    def _build_topbar(self):
        bar = ctk.CTkFrame(self, fg_color=T.BG_SECONDARY, corner_radius=0, height=56)
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(1, weight=1)

        AppButton(
            bar,
            text="← Về trang chủ",
            command=self._on_home,
            style="neutral",
            width=130,
            height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=0, padx=12, pady=10)

        ctk.CTkLabel(
            bar,
            text="Kết quả kiểm tra" if self._exam_mode else "Kết quả",
            font=T.FONT_HEADING,
            text_color=T.TEXT_PRIMARY,
        ).grid(row=0, column=1, pady=10)

        AppButton(
            bar,
            text="↺  Làm lại",
            command=self._on_retry,
            style="primary",
            width=110,
            height=T.BTN_HEIGHT_SM,
        ).grid(row=0, column=2, padx=(12, 6), pady=10)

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
        self._theme_btn.grid(row=0, column=3, padx=(0, 12), pady=10)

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

    def _build_body(self):
        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=T.BG_PRIMARY,
            corner_radius=0,
            scrollbar_button_color=T.BG_CARD,
            scrollbar_button_hover_color=T.BTN_PRIMARY,
        )
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.columnconfigure(0, weight=1)

        inner = ctk.CTkFrame(scroll, fg_color="transparent")
        inner.grid(row=0, column=0, sticky="ew", padx=T.PADDING_OUTER, pady=T.PADDING_OUTER)
        inner.columnconfigure(0, weight=1)

        self._build_score_card(inner)
        if self._exam_mode:
            self._build_exam_review(inner)
        else:
            self._build_wrong_list(inner)

    def _build_score_card(self, parent):
        """Card điểm tổng quan."""
        r = self._result
        is_essay_exam = self._exam_mode and self._mode == QuizMode.ESSAY
        is_perfect = (not is_essay_exam) and (r.correct_count == r.total_questions)

        card = Card(parent, color=T.BG_SECONDARY)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        card.columnconfigure(0, weight=1)
        card.columnconfigure(1, weight=0)

        # Cột trái: điểm + thống kê
        left = ctk.CTkFrame(card, fg_color="transparent")
        left.grid(row=0, column=0, padx=T.PADDING_INNER, pady=T.PADDING_INNER, sticky="w")

        ctk.CTkLabel(
            left,
            text="Kết quả bài kiểm tra" if self._exam_mode else "Kết quả bài làm",
            font=T.FONT_SMALL,
            text_color=T.TEXT_SECONDARY,
        ).grid(row=0, column=0, sticky="w")

        if is_essay_exam:
            answered = sum(
                1 for resp in self._session.responses
                if resp.user_answer != "(Chưa trả lời)"
            )
            big_text = f"{answered}/{r.total_questions}"
            score_color = T.TEXT_INFO
            sub_text = "câu đã trả lời · Đối chiếu đáp án mẫu bên dưới"
        else:
            big_text = r.score_string
            score_color = T.TEXT_SUCCESS if is_perfect else (
                T.TEXT_WARNING if r.correct_count >= r.total_questions * 0.6 else T.TEXT_ERROR
            )
            if self._mode == QuizMode.MULTIPLE_CHOICE and r.total_questions > 0:
                score_10 = (r.correct_count / r.total_questions) * 10
                pct = round((r.correct_count / r.total_questions) * 100)
                sub_text = f"câu đúng  ·  Điểm: {score_10:.1f} / 10  ({pct}%)"
            else:
                sub_text = "câu đã hoàn thành"

        ctk.CTkLabel(
            left,
            text=big_text,
            font=T.FONT_SCORE,
            text_color=score_color,
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        ctk.CTkLabel(
            left,
            text=sub_text,
            font=T.FONT_SMALL,
            text_color=T.TEXT_SECONDARY,
        ).grid(row=2, column=0, sticky="w")

        if self._exam_mode and r.elapsed_seconds is not None:
            time_text = f"⏱  Thời gian làm bài: {format_duration(r.elapsed_seconds)}"
            if r.time_limit_seconds is not None:
                time_text += f" / {format_duration(r.time_limit_seconds)}"
            if r.timed_out:
                time_text += "  ·  Hết giờ (tự động nộp bài)"
            ctk.CTkLabel(
                left,
                text=time_text,
                font=T.FONT_SMALL_BOLD if r.timed_out else T.FONT_SMALL,
                text_color=T.TEXT_WARNING if r.timed_out else T.TEXT_SECONDARY,
            ).grid(row=3, column=0, sticky="w", pady=(6, 0))

        # Cột phải: thống kê ô nhỏ
        right = ctk.CTkFrame(card, fg_color="transparent")
        right.grid(row=0, column=1, padx=T.PADDING_INNER, pady=T.PADDING_INNER, sticky="e")

        self._stat_chip(right, 0, "Tổng câu", str(r.total_questions), T.TEXT_PRIMARY)
        if is_essay_exam:
            answered = sum(
                1 for resp in self._session.responses
                if resp.user_answer != "(Chưa trả lời)"
            )
            unanswered = r.total_questions - answered
            self._stat_chip(right, 1, "Đã làm", str(answered), T.TEXT_SUCCESS)
            self._stat_chip(right, 2, "Chưa làm", str(unanswered), T.TEXT_WARNING if unanswered else T.TEXT_SECONDARY)
        else:
            self._stat_chip(right, 1, "Đúng", str(r.correct_count), T.TEXT_SUCCESS)
            wrong_count = len(r.wrong_responses)
            self._stat_chip(right, 2, "Sai", str(wrong_count), T.TEXT_ERROR if wrong_count else T.TEXT_SECONDARY)

        # Thông báo nếu hoàn hảo
        if is_perfect:
            ctk.CTkLabel(
                card,
                text="🎉  Tuyệt vời! Bạn đạt điểm hoàn hảo!",
                font=T.FONT_BODY_BOLD,
                text_color=T.TEXT_SUCCESS,
            ).grid(row=1, column=0, columnspan=2, padx=T.PADDING_INNER, pady=(0, T.PADDING_INNER), sticky="w")

    def _stat_chip(self, parent, row: int, label: str, value: str, color: str):
        chip = ctk.CTkFrame(parent, fg_color=T.BG_CARD, corner_radius=8, width=80)
        chip.grid(row=row, column=0, pady=3, sticky="ew")

        ctk.CTkLabel(chip, text=value, font=T.FONT_HEADING, text_color=color).pack(padx=12, pady=(6, 0))
        ctk.CTkLabel(chip, text=label, font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY).pack(padx=12, pady=(0, 6))

    def _build_exam_review(self, parent):
        """Hiển thị toàn bộ câu hỏi kèm đáp án sau khi nộp bài kiểm tra."""
        responses = self._session.responses
        if not responses:
            return

        header_row = ctk.CTkFrame(parent, fg_color="transparent")
        header_row.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        header_row.columnconfigure(0, weight=1)

        SectionLabel(
            header_row,
            text=f"Đáp án & Chi tiết bài kiểm tra ({len(responses)} câu)",
        ).grid(row=0, column=0, sticky="w")

        if self._mode == QuizMode.MULTIPLE_CHOICE:
            wrong_cnt = len(self._result.wrong_responses)
            correct_cnt = self._result.correct_count
            filter_seg = ctk.CTkSegmentedButton(
                header_row,
                values=[f"Tất cả ({len(responses)})", f"Sai ({wrong_cnt})", f"Đúng ({correct_cnt})"],
                command=self._on_review_filter_change,
                fg_color=T.BG_CARD,
                selected_color=T.BTN_PRIMARY,
                selected_hover_color=T.BTN_PRIMARY_HOVER,
                unselected_color=T.BG_CARD,
                unselected_hover_color=T.BG_HOVER,
                text_color=T.TEXT_PRIMARY,
                font=T.FONT_SMALL_BOLD,
            )
            filter_seg.set(f"Tất cả ({len(responses)})")
            filter_seg.grid(row=0, column=1, sticky="e")

        self._review_list_frame = ctk.CTkFrame(parent, fg_color="transparent")
        self._review_list_frame.grid(row=2, column=0, sticky="ew")
        self._review_list_frame.columnconfigure(0, weight=1)

        self._render_review_cards("Tất cả")

    def _on_review_filter_change(self, label: str):
        if label.startswith("Sai"):
            self._render_review_cards("Sai")
        elif label.startswith("Đúng"):
            self._render_review_cards("Đúng")
        else:
            self._render_review_cards("Tất cả")

    def _render_review_cards(self, mode: str):
        if self._review_list_frame is None:
            return
        for w in self._review_list_frame.winfo_children():
            w.destroy()

        items = []
        for idx, resp in enumerate(self._session.responses, start=1):
            if mode == "Sai" and resp.is_correct:
                continue
            if mode == "Đúng" and not resp.is_correct:
                continue
            items.append((idx, resp))

        if not items:
            ctk.CTkLabel(
                self._review_list_frame,
                text="Không có câu hỏi nào trong mục này.",
                font=T.FONT_BODY,
                text_color=T.TEXT_SECONDARY,
            ).grid(row=0, column=0, pady=16, sticky="w")
            return

        for row_idx, (q_num, resp) in enumerate(items):
            self._build_response_card(
                self._review_list_frame,
                row=row_idx,
                resp=resp,
                num=q_num,
                show_status_badge=True,
            )

    def _build_wrong_list(self, parent):
        """Danh sách câu sai với giải thích (chế độ Ôn tập)."""
        wrong = self._result.wrong_responses

        if not wrong:
            if self._mode == QuizMode.ESSAY:
                ctk.CTkLabel(
                    parent,
                    text="Tự luận: xem lại đáp án ở trên để tự đánh giá.",
                    font=T.FONT_BODY,
                    text_color=T.TEXT_SECONDARY,
                ).grid(row=1, column=0, pady=20)
            return

        SectionLabel(parent, text=f"Các câu làm sai ({len(wrong)} câu)").grid(
            row=1, column=0, sticky="w", pady=(0, 12)
        )

        for i, resp in enumerate(wrong):
            self._build_response_card(parent, row=i + 2, resp=resp, num=i + 1, show_status_badge=False)

    def _build_response_card(
        self,
        parent,
        row: int,
        resp: UserResponse,
        num: int,
        show_status_badge: bool = False,
    ):
        card = Card(parent, color=T.BG_SECONDARY)
        card.grid(row=row, column=0, sticky="ew", pady=6)
        card.columnconfigure(0, weight=1)

        question = self._question_map.get(resp.question_id)
        is_mc = self._mode == QuizMode.MULTIPLE_CHOICE

        # Header câu
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.grid(row=0, column=0, padx=T.PADDING_INNER, pady=(T.PADDING_INNER, 8), sticky="ew")
        header.columnconfigure(1, weight=1)

        if show_status_badge and is_mc:
            badge_bg = T.BTN_SUCCESS if resp.is_correct else T.BTN_PRIMARY
            badge_fg = T.BTN_SUCCESS_TEXT if resp.is_correct else T.BTN_PRIMARY_TEXT
        else:
            badge_bg = T.BTN_PRIMARY
            badge_fg = T.BTN_PRIMARY_TEXT

        ctk.CTkLabel(
            header,
            text=f"  {num}  ",
            font=T.FONT_SMALL_BOLD,
            text_color=badge_fg,
            fg_color=badge_bg,
            corner_radius=4,
        ).grid(row=0, column=0, padx=(0, 8), sticky="nw")

        q_lbl = ctk.CTkLabel(
            header,
            text=resp.question_content,
            font=T.FONT_BODY,
            text_color=T.TEXT_PRIMARY,
            wraplength=300,
            justify="left",
            anchor="w",
        )
        q_lbl.grid(row=0, column=1, sticky="ew")
        bind_auto_wrap(card, q_lbl, horizontal_margin=T.PADDING_INNER * 2 + 120 if show_status_badge else T.PADDING_INNER * 2 + 56)

        if show_status_badge:
            if is_mc:
                if resp.is_correct:
                    st_text, st_fg, st_bg = " ✓ Đúng ", T.TEXT_SUCCESS, T.BTN_CHOICE_CORRECT
                elif resp.user_answer == "(Chưa trả lời)":
                    st_text, st_fg, st_bg = " — Chưa làm ", T.TEXT_WARNING, T.BADGE_ESSAY_BG
                else:
                    st_text, st_fg, st_bg = " ✗ Sai ", T.TEXT_ERROR, T.BTN_CHOICE_WRONG
            else:
                if resp.user_answer == "(Chưa trả lời)":
                    st_text, st_fg, st_bg = " — Chưa làm ", T.TEXT_WARNING, T.BADGE_ESSAY_BG
                else:
                    st_text, st_fg, st_bg = " Đã trả lời ", T.TEXT_INFO, T.BADGE_MIXED_BG
            ctk.CTkLabel(
                header,
                text=st_text,
                font=T.FONT_SMALL_BOLD,
                text_color=st_fg,
                fg_color=st_bg,
                corner_radius=4,
            ).grid(row=0, column=2, padx=(8, 0), sticky="ne")

        Divider(card).grid(row=1, column=0, sticky="ew", padx=T.PADDING_INNER)

        # Đáp án
        ans_frame = ctk.CTkFrame(card, fg_color="transparent")
        ans_frame.grid(row=2, column=0, padx=T.PADDING_INNER, pady=8, sticky="ew")
        ans_frame.columnconfigure(1, weight=1)

        if is_mc:
            choices = resp.choices if resp.choices is not None else (question.choices if question else None)
            user_display = _format_mc_value(resp.user_answer, question, include_text=True, choices=choices)
            correct_display = _format_mc_value(resp.correct_answer, question, include_text=True, choices=choices)
            user_color = T.TEXT_SUCCESS if resp.is_correct else (
                T.TEXT_WARNING if resp.user_answer == "(Chưa trả lời)" else T.TEXT_ERROR
            )

            ctk.CTkLabel(
                ans_frame, text="Bạn chọn:", font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="nw"
            ).grid(row=0, column=0, padx=(0, 8), pady=(0, 4), sticky="nw")
            user_lbl = ctk.CTkLabel(
                ans_frame, text=user_display, font=T.FONT_BODY_BOLD, text_color=user_color,
                wraplength=300, justify="left", anchor="w",
            )
            user_lbl.grid(row=0, column=1, pady=(0, 4), sticky="ew")
            bind_auto_wrap(card, user_lbl, horizontal_margin=T.PADDING_INNER * 2 + 120)

            ctk.CTkLabel(
                ans_frame, text="Đáp án đúng:", font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="nw"
            ).grid(row=1, column=0, padx=(0, 8), sticky="nw")
            correct_lbl = ctk.CTkLabel(
                ans_frame, text=correct_display, font=T.FONT_BODY_BOLD, text_color=T.TEXT_SUCCESS,
                wraplength=300, justify="left", anchor="w",
            )
            correct_lbl.grid(row=1, column=1, sticky="ew")
            bind_auto_wrap(card, correct_lbl, horizontal_margin=T.PADDING_INNER * 2 + 120)
        else:
            user_display = resp.user_answer
            correct_display = resp.correct_answer
            user_color = T.TEXT_WARNING if resp.user_answer == "(Chưa trả lời)" else T.TEXT_PRIMARY

            ctk.CTkLabel(
                ans_frame, text="Bài làm:", font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="nw"
            ).grid(row=0, column=0, padx=(0, 8), pady=(0, 4), sticky="nw")
            user_lbl = ctk.CTkLabel(
                ans_frame, text=user_display, font=T.FONT_BODY_BOLD, text_color=user_color,
                wraplength=300, justify="left", anchor="w",
            )
            user_lbl.grid(row=0, column=1, pady=(0, 4), sticky="ew")
            bind_auto_wrap(card, user_lbl, horizontal_margin=T.PADDING_INNER * 2 + 120)

            ctk.CTkLabel(
                ans_frame, text="Đáp án mẫu:", font=T.FONT_SMALL, text_color=T.TEXT_SECONDARY, anchor="nw"
            ).grid(row=1, column=0, padx=(0, 8), sticky="nw")
            correct_lbl = ctk.CTkLabel(
                ans_frame, text=correct_display, font=T.FONT_BODY_BOLD, text_color=T.TEXT_SUCCESS,
                wraplength=300, justify="left", anchor="w",
            )
            correct_lbl.grid(row=1, column=1, sticky="ew")
            bind_auto_wrap(card, correct_lbl, horizontal_margin=T.PADDING_INNER * 2 + 120)

        # Giải thích
        if resp.explanation:
            Divider(card).grid(row=3, column=0, sticky="ew", padx=T.PADDING_INNER)

            exp_frame = ctk.CTkFrame(card, fg_color="transparent")
            exp_frame.grid(row=4, column=0, padx=T.PADDING_INNER, pady=(8, T.PADDING_INNER), sticky="ew")
            exp_frame.columnconfigure(0, weight=1)

            ctk.CTkLabel(
                exp_frame,
                text="Giải thích:",
                font=T.FONT_SMALL_BOLD,
                text_color=T.TEXT_SECONDARY,
            ).grid(row=0, column=0, sticky="w", pady=(0, 4))

            exp_lbl = ctk.CTkLabel(
                exp_frame,
                text=resp.explanation,
                font=T.FONT_SMALL,
                text_color=T.TEXT_SECONDARY,
                wraplength=300,
                justify="left",
                anchor="w",
            )
            exp_lbl.grid(row=1, column=0, sticky="ew")
            bind_auto_wrap(card, exp_lbl, horizontal_margin=T.PADDING_INNER * 2 + 12)
        else:
            ctk.CTkFrame(card, fg_color="transparent", height=8).grid(row=4, column=0)