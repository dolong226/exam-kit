# StudyKit / Exam Kit

Bộ công cụ học tập hỗ trợ hai chế độ: **trắc nghiệm** và **tự luận**, với giao diện **GUI** (CustomTkinter) và **CLI** (Typer + Rich).

## Tính năng nổi bật

- **Quản lý đề dạng File Explorer**: hiển thị danh sách thư mục và file đề; **click đúp (double-click)** vào thư mục để đi vào xem thư mục con và các file `.md` bên trong, kèm thanh breadcrumb, nút **Lên**, tìm kiếm nhanh, đổi tên, di chuyển và xóa.
- **Tạo thư mục tự do**: tạo thư mục cha/con lồng nhau ngay trong ứng dụng để phân loại đề theo môn học, chương hoặc kỳ thi.
- **Nhập file Markdown trực tiếp để làm đề ngay**: chọn 1 hoặc nhiều file `.md` / `.markdown` (hoặc `.yaml`) đưa thẳng vào thư mục đang chọn và double-click để làm bài ngay.
- **Dán nội dung Markdown trực tiếp**: dán đề bài vào ứng dụng để kiểm tra cú pháp, làm bài ngay hoặc lưu thành file `.md` trong thư mục đang chọn.
- **Tự động nhận diện loại đề**: tự phát hiện câu hỏi **Trắc nghiệm**, **Tự luận**, hoặc **Hỗn hợp** từ nội dung Markdown (không phụ thuộc tên thư mục).
- **Giao diện Sáng / Tối (Light & Dark Mode)**: chuyển đổi trực tiếp ngay trên thanh tiêu đề hoặc màn hình làm bài và tự động ghi nhớ lựa chọn.
- **Mở nhanh bằng dòng lệnh / kéo thả vào `.exe`**: hỗ trợ `python main.py path/to/de_thi.md`.

## Download (Windows)

Tải bản chạy ngay (chỉ gồm **1 file `ExamKit.exe` duy nhất**, không cần cài Python hay file phụ trợ):

- **Tải trực tiếp**: [ExamKit.exe](https://github.com/dolong226/exam-kit/raw/main/dist/ExamKit.exe) (`dist/ExamKit.exe`)

> Chỉ cần tải `ExamKit.exe` về và mở lên để sử dụng. Khi chạy, ứng dụng tự tạo thư mục `testbanks` cùng cấp để lưu bộ đề của bạn.

## Installation

```bash
# Clone repository
git clone https://github.com/dolong226/exam-kit.git

# Move into project directory
cd exam-kit

# Install dependencies
pip install -r requirements.txt
```

## Usage

```bash
# Mở ứng dụng GUI
python main.py

# Mở GUI và nạp sẵn một file Markdown cụ thể
python main.py path/to/de_thi.md
```

## Định dạng file Markdown

### Trắc nghiệm

```markdown
# Tiêu đề bộ đề

**Câu 1.** Nội dung câu hỏi?

A. Lựa chọn A
B. Lựa chọn B
C. Lựa chọn C
D. Lựa chọn D

**Đáp án: B**
*Giải thích: Lý do chọn đáp án B.*
```

*(Cũng hỗ trợ tiêu đề `**Câu 1:**`, `## Câu 1.`, `Câu 1.`, phương án dạng `- A.`, và đáp án/giải thích dạng blockquote `> **Đáp án: B**`.)*

### Tự luận

```markdown
# Tiêu đề bộ đề tự luận

## Câu 1. Nội dung câu hỏi tự luận?

Đáp án mẫu nằm ngay dưới câu hỏi.
Có thể gồm nhiều dòng.

*Giải thích: Gợi ý bổ sung (tùy chọn).*
```

## Cấu trúc thư mục

```
exam-kit/
├── studykit/           # Package chính
│   ├── core/           # Logic nghiệp vụ (parser, engine, models, recent, reporter)
│   ├── cli/            # Giao diện CLI (Typer + Rich)
│   └── gui/            # Giao diện GUI (CustomTkinter)
├── testbanks/          # Thư mục thư viện đề có sẵn (tùy chọn)
├── outputs/            # File báo cáo câu sai xuất ra
├── tests/              # Unit tests
├── config/             # Cấu hình ứng dụng
└── main.py             # Entry point
```
