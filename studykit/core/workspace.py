"""
Quản lý không gian làm việc (Workspace) dạng File Explorer cho Exam Kit.

Mọi thư mục và file đề (.md, .markdown, .yaml, .yml) được lưu trực tiếp trên đĩa
trong thư mục workspace (mặc định là `testbanks/`), cho phép tạo thư mục lồng nhau,
nhập file Markdown, lưu nội dung dán trực tiếp, đổi tên, di chuyển và xóa an toàn.
"""

from dataclasses import dataclass, field
from pathlib import Path
import re
import shutil
import sys
from typing import List, Optional, Tuple

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".yaml", ".yml"}
_INVALID_NAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
VALID_SORT_MODES = (
    "name_asc",
    "name_desc",
    "mtime_desc",
    "mtime_asc",
    "count_desc",
    "count_asc",
)


def natural_sort_key(name: str) -> Tuple[Tuple[int, object], ...]:
    """Khóa sắp xếp tự nhiên (VD: 'Chương 2' đứng trước 'Chương 10')."""
    parts = re.split(r"(\d+)", name.strip().lower())
    key: List[Tuple[int, object]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return tuple(key)


@dataclass
class WorkspaceNode:
    """Một nút (thư mục hoặc file đề) trong cây File Explorer."""

    path: Path
    name: str
    is_dir: bool
    depth: int
    file_count: int = 0
    children: List["WorkspaceNode"] = field(default_factory=list)


def get_workspace_root() -> Path:
    """
    Trả về thư mục gốc của File Explorer (tự tạo nếu chưa tồn tại).
    Ưu tiên `testbanks/` cạnh file `.exe` (khi đóng gói) hoặc tại gốc project.
    Fallback sang `~/.exam-kit/workspace` nếu thư mục gốc không ghi được.
    """
    if getattr(sys, "frozen", False):
        candidate = Path(sys.executable).resolve().parent / "testbanks"
    else:
        candidate = Path(__file__).resolve().parent.parent.parent / "testbanks"

    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate
    except OSError:
        fallback = Path.home() / ".exam-kit" / "workspace"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def is_supported_exam_file(path: Path, root: Optional[Path] = None) -> bool:
    if not path.is_file():
        return False
    if path.name.startswith("."):
        return False
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return False
    # Bỏ qua file hướng dẫn README.md đặt ở thư mục gốc testbanks/
    if root is not None and path.parent.resolve() == root.resolve() and path.name.lower() == "readme.md":
        return False
    return True


def _ensure_within_root(path: Path, root: Path, allow_root: bool = True) -> Path:
    resolved_root = root.resolve()
    resolved_path = path.resolve()
    if resolved_path == resolved_root:
        if not allow_root:
            raise ValueError("Không thể thực hiện thao tác này lên thư mục gốc.")
        return resolved_path
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Đường dẫn nằm ngoài thư mục làm việc cho phép.") from exc
    return resolved_path


def validate_entry_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Tên không được để trống.")
    if cleaned in (".", ".."):
        raise ValueError("Tên không hợp lệ.")
    if cleaned.startswith("."):
        raise ValueError("Tên không được bắt đầu bằng dấu chấm.")
    if _INVALID_NAME_RE.search(cleaned):
        raise ValueError('Tên không được chứa các ký tự: \\ / : * ? " < > |')
    if cleaned.endswith(".") or cleaned.endswith(" "):
        raise ValueError("Tên không được kết thúc bằng dấu chấm hoặc khoảng trắng.")
    return cleaned


def _deduplicate_path(target_dir: Path, filename: str) -> Path:
    candidate = target_dir / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    idx = 1
    while True:
        candidate = target_dir / f"{stem} ({idx}){suffix}"
        if not candidate.exists():
            return candidate
        idx += 1


def _safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def sort_workspace_nodes(nodes: List[WorkspaceNode], sort_by: str = "name_asc") -> List[WorkspaceNode]:
    """Sắp xếp cây WorkspaceNode (luôn giữ thư mục trước, file sau)."""
    mode = sort_by if sort_by in VALID_SORT_MODES else "name_asc"
    dirs = [n for n in nodes if n.is_dir]
    files = [n for n in nodes if not n.is_dir]

    for d in dirs:
        if d.children:
            d.children = sort_workspace_nodes(d.children, sort_by=mode)

    if mode == "name_desc":
        dirs.sort(key=lambda n: natural_sort_key(n.name), reverse=True)
        files.sort(key=lambda n: natural_sort_key(n.name), reverse=True)
    elif mode == "mtime_desc":
        dirs.sort(key=lambda n: (_safe_mtime(n.path), n.name.lower()), reverse=True)
        files.sort(key=lambda n: (_safe_mtime(n.path), n.name.lower()), reverse=True)
    elif mode == "mtime_asc":
        dirs.sort(key=lambda n: (_safe_mtime(n.path), natural_sort_key(n.name)))
        files.sort(key=lambda n: (_safe_mtime(n.path), natural_sort_key(n.name)))
    elif mode == "count_desc":
        dirs.sort(key=lambda n: (-n.file_count, natural_sort_key(n.name)))
        files.sort(key=lambda n: natural_sort_key(n.name))
    elif mode == "count_asc":
        dirs.sort(key=lambda n: (n.file_count, natural_sort_key(n.name)))
        files.sort(key=lambda n: natural_sort_key(n.name))
    else:  # name_asc
        dirs.sort(key=lambda n: natural_sort_key(n.name))
        files.sort(key=lambda n: natural_sort_key(n.name))

    return dirs + files


def scan_workspace(root: Path, sort_by: str = "name_asc") -> List[WorkspaceNode]:
    """Quét đệ quy thư mục gốc và trả về cây nút (thư mục trước, file sau)."""
    resolved_root = root.resolve()
    if not resolved_root.exists():
        return []

    def _scan_dir(current_dir: Path, depth: int) -> tuple[List[WorkspaceNode], int]:
        dirs: List[Path] = []
        files: List[Path] = []
        try:
            entries = list(current_dir.iterdir())
        except OSError:
            return [], 0

        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                dirs.append(entry)
            elif is_supported_exam_file(entry, root=resolved_root):
                files.append(entry)

        dirs.sort(key=lambda p: natural_sort_key(p.name))
        files.sort(key=lambda p: natural_sort_key(p.name))

        nodes: List[WorkspaceNode] = []
        total_files = 0

        for d in dirs:
            children, sub_count = _scan_dir(d, depth + 1)
            nodes.append(
                WorkspaceNode(
                    path=d,
                    name=d.name,
                    is_dir=True,
                    depth=depth,
                    file_count=sub_count,
                    children=children,
                )
            )
            total_files += sub_count

        for f in files:
            nodes.append(
                WorkspaceNode(
                    path=f,
                    name=f.name,
                    is_dir=False,
                    depth=depth,
                )
            )
            total_files += 1

        return nodes, total_files

    top_nodes, _ = _scan_dir(resolved_root, 0)
    return sort_workspace_nodes(top_nodes, sort_by=sort_by)


def list_all_folders(root: Path) -> List[Path]:
    """Liệt kê thư mục gốc và toàn bộ thư mục con theo thứ tự cây."""
    resolved_root = root.resolve()
    folders: List[Path] = [resolved_root]

    def _walk(nodes: List[WorkspaceNode]):
        for node in nodes:
            if node.is_dir:
                folders.append(node.path.resolve())
                _walk(node.children)

    _walk(scan_workspace(resolved_root))
    return folders


def create_folder(parent_dir: Path, folder_name: str, root: Path) -> Path:
    """Tạo một thư mục mới bên trong `parent_dir`."""
    safe_parent = _ensure_within_root(parent_dir, root, allow_root=True)
    if not safe_parent.is_dir():
        raise ValueError("Thư mục cha không tồn tại.")

    safe_name = validate_entry_name(folder_name)
    new_dir = safe_parent / safe_name
    if new_dir.exists():
        raise FileExistsError(f'Thư mục hoặc file "{safe_name}" đã tồn tại.')

    new_dir.mkdir(parents=False, exist_ok=False)
    return new_dir


def import_files_to_folder(
    source_files: List[Path],
    target_dir: Path,
    root: Path,
) -> List[Path]:
    """
    Nhập (sao chép) một hoặc nhiều file đề (.md, .markdown, .yaml, .yml)
    vào `target_dir` trong workspace. Tự động tránh ghi đè nếu trùng tên.
    """
    safe_target = _ensure_within_root(target_dir, root, allow_root=True)
    safe_target.mkdir(parents=True, exist_ok=True)

    imported: List[Path] = []
    for src in source_files:
        src_path = Path(src)
        if not src_path.is_file():
            continue
        if src_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        # Nếu file đã nằm đúng trong target_dir thì giữ nguyên, không tạo bản sao thừa
        if src_path.parent.resolve() == safe_target:
            imported.append(src_path.resolve())
            continue

        dest = _deduplicate_path(safe_target, src_path.name)
        shutil.copy2(src_path, dest)
        imported.append(dest.resolve())

    return imported


def save_markdown_to_folder(
    target_dir: Path,
    filename: str,
    content: str,
    root: Path,
) -> Path:
    """Lưu nội dung Markdown dán trực tiếp thành file `.md` trong `target_dir`."""
    safe_target = _ensure_within_root(target_dir, root, allow_root=True)
    safe_target.mkdir(parents=True, exist_ok=True)

    safe_name = validate_entry_name(filename)
    if Path(safe_name).suffix.lower() not in (".md", ".markdown"):
        safe_name = f"{safe_name}.md"

    dest = _deduplicate_path(safe_target, safe_name)
    dest.write_text(content, encoding="utf-8")
    return dest.resolve()


def rename_entry(entry_path: Path, new_name: str, root: Path) -> Path:
    """Đổi tên file hoặc thư mục trong workspace."""
    safe_entry = _ensure_within_root(entry_path, root, allow_root=False)
    if not safe_entry.exists():
        raise FileNotFoundError("Không tìm thấy mục cần đổi tên.")

    safe_name = validate_entry_name(new_name)
    if safe_entry.is_file() and not Path(safe_name).suffix:
        safe_name = f"{safe_name}{safe_entry.suffix}"

    target = safe_entry.parent / safe_name
    same_case_insensitive = str(target).lower() == str(safe_entry).lower()
    if target.exists() and not same_case_insensitive:
        raise FileExistsError(f'Tên "{safe_name}" đã tồn tại trong thư mục này.')

    safe_entry.rename(target)
    return target.resolve()


def move_entry(entry_path: Path, target_dir: Path, root: Path) -> Path:
    """Di chuyển file hoặc thư mục sang `target_dir` trong workspace."""
    safe_entry = _ensure_within_root(entry_path, root, allow_root=False)
    safe_target = _ensure_within_root(target_dir, root, allow_root=True)
    if not safe_entry.exists():
        raise FileNotFoundError("Không tìm thấy mục cần di chuyển.")
    if not safe_target.is_dir():
        raise ValueError("Thư mục đích không tồn tại.")

    if safe_entry.parent == safe_target:
        return safe_entry

    # Chặn di chuyển thư mục vào chính nó hoặc thư mục con của nó
    if safe_entry.is_dir():
        try:
            safe_target.relative_to(safe_entry)
            raise ValueError("Không thể di chuyển một thư mục vào bên trong chính nó.")
        except ValueError as exc:
            if "chính nó" in str(exc):
                raise

    dest = _deduplicate_path(safe_target, safe_entry.name)
    shutil.move(str(safe_entry), str(dest))
    return dest.resolve()


def delete_entry(entry_path: Path, root: Path) -> None:
    """Xóa vĩnh viễn file hoặc thư mục (và nội dung bên trong) trong workspace."""
    safe_entry = _ensure_within_root(entry_path, root, allow_root=False)
    if not safe_entry.exists():
        return
    if safe_entry.is_dir():
        shutil.rmtree(safe_entry)
    else:
        safe_entry.unlink()
