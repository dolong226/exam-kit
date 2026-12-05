"""
Quản lý danh sách các file đề Markdown người dùng đã nhập gần đây.
Lưu trữ nhẹ dạng JSON tại ~/.exam-kit/recent_files.json để hoạt động
ổn định cả khi chạy từ source lẫn file .exe đóng gói bởi PyInstaller.
"""

import json
from pathlib import Path
from typing import List, Optional, Union

MAX_RECENT_FILES = 20
DEFAULT_STORAGE_PATH = Path.home() / ".exam-kit" / "recent_files.json"


def load_recent_files(
    storage_path: Optional[Path] = None,
    only_existing: bool = True,
) -> List[Path]:
    """Đọc danh sách file nhập gần đây theo thứ tự mới nhất trước."""
    store = storage_path or DEFAULT_STORAGE_PATH
    if not store.is_file():
        return []

    try:
        raw = json.loads(store.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
    except Exception:
        return []

    result: List[Path] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            continue
        p = Path(item)
        key = str(p).lower()
        if key in seen:
            continue
        if only_existing and not p.is_file():
            continue
        seen.add(key)
        result.append(p)
    return result


def _save_recent_files(paths: List[Path], storage_path: Optional[Path] = None) -> None:
    store = storage_path or DEFAULT_STORAGE_PATH
    try:
        store.parent.mkdir(parents=True, exist_ok=True)
        payload = [str(p) for p in paths[:MAX_RECENT_FILES]]
        store.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        # Không làm crash ứng dụng nếu không ghi được file lịch sử
        pass


def add_recent_file(
    file_path: Union[str, Path],
    storage_path: Optional[Path] = None,
) -> List[Path]:
    """Thêm file vào đầu danh sách gần đây (loại bỏ trùng lặp)."""
    resolved = Path(file_path).resolve()
    existing = load_recent_files(storage_path=storage_path, only_existing=False)

    target_key = str(resolved).lower()
    updated = [resolved] + [p for p in existing if str(p).lower() != target_key]
    updated = updated[:MAX_RECENT_FILES]

    _save_recent_files(updated, storage_path=storage_path)
    return [p for p in updated if p.is_file()]


def remove_recent_file(
    file_path: Union[str, Path],
    storage_path: Optional[Path] = None,
) -> List[Path]:
    """Xóa một file khỏi danh sách gần đây."""
    target_key = str(Path(file_path).resolve()).lower()
    raw_key = str(Path(file_path)).lower()
    existing = load_recent_files(storage_path=storage_path, only_existing=False)
    updated = [
        p
        for p in existing
        if str(p).lower() not in (target_key, raw_key)
    ]
    _save_recent_files(updated, storage_path=storage_path)
    return [p for p in updated if p.is_file()]


def clear_recent_files(storage_path: Optional[Path] = None) -> None:
    """Xóa toàn bộ lịch sử file đã nhập."""
    _save_recent_files([], storage_path=storage_path)
