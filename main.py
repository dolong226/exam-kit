import os
from pathlib import Path
import sys
from typing import Optional

root_dir = os.path.dirname(os.path.abspath(__file__))
studykit_dir = os.path.join(root_dir, "studykit")

_SUPPORTED_SUFFIXES = {".md", ".markdown", ".yaml", ".yml"}


def _parse_initial_file() -> Optional[Path]:
    """Nếu người dùng truyền đường dẫn file (hoặc kéo file vào .exe), nạp sẵn file đó."""
    if len(sys.argv) < 2:
        return None
    candidate = Path(sys.argv[1])
    if candidate.is_file() and candidate.suffix.lower() in _SUPPORTED_SUFFIXES:
        return candidate
    return None


def main() -> None:
    """
    Điểm khởi chạy chính.
    Khi chạy file exe hoặc `python main.py [file.md]`, sẽ mở GUI ngay.
    """
    _launch_gui(initial_file=_parse_initial_file())


def _launch_gui(initial_file: Optional[Path] = None) -> None:
    try:
        import customtkinter  # noqa: F401
    except ImportError:
        print(
            "Lỗi: Thư viện 'customtkinter' chưa được cài đặt.\n"
            "Chạy:  pip install customtkinter\n"
            "hoặc:  pip install -r requirements.txt"
        )
        sys.exit(1)

    from studykit.gui.app import launch_gui
    launch_gui(initial_file=initial_file)


if __name__ == "__main__":
    main()
