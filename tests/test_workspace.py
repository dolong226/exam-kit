"""Unit tests for File Explorer workspace management."""

from pathlib import Path
import tempfile
import unittest

from studykit.core.workspace import (
    create_folder,
    delete_entry,
    import_files_to_folder,
    list_all_folders,
    move_entry,
    rename_entry,
    save_markdown_to_folder,
    scan_workspace,
    validate_entry_name,
)


class TestWorkspace(unittest.TestCase):
    def test_create_nested_folders_and_scan_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()

            math_dir = create_folder(root, "Toán", root=root)
            ch1_dir = create_folder(math_dir, "Chương 1", root=root)
            save_markdown_to_folder(ch1_dir, "de_1", "# Đề 1\n", root=root)
            save_markdown_to_folder(root, "de_goc.md", "# Đề gốc\n", root=root)
            # README.md at root should be ignored
            (root / "README.md").write_text("# Docs", encoding="utf-8")

            tree = scan_workspace(root)
            self.assertEqual(len(tree), 2)
            # Folders come before files
            self.assertTrue(tree[0].is_dir)
            self.assertEqual(tree[0].name, "Toán")
            self.assertEqual(tree[0].file_count, 1)
            self.assertEqual(tree[0].children[0].name, "Chương 1")
            self.assertEqual(tree[0].children[0].children[0].name, "de_1.md")

            self.assertFalse(tree[1].is_dir)
            self.assertEqual(tree[1].name, "de_goc.md")

            all_folders = list_all_folders(root)
            self.assertEqual(len(all_folders), 3)

    def test_import_files_deduplicates_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = tmp_path / "workspace"
            root.mkdir()
            src = tmp_path / "quiz.md"
            src.write_text("# Quiz A", encoding="utf-8")

            first = import_files_to_folder([src], root, root=root)
            self.assertEqual(len(first), 1)
            self.assertEqual(first[0].name, "quiz.md")

            # Importing another file with same name should not overwrite
            src.write_text("# Quiz B", encoding="utf-8")
            second = import_files_to_folder([src], root, root=root)
            self.assertEqual(len(second), 1)
            self.assertEqual(second[0].name, "quiz (1).md")
            self.assertEqual(first[0].read_text(encoding="utf-8"), "# Quiz A")
            self.assertEqual(second[0].read_text(encoding="utf-8"), "# Quiz B")

    def test_rename_move_and_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()

            f_a = create_folder(root, "FolderA", root=root)
            f_b = create_folder(root, "FolderB", root=root)
            md_file = save_markdown_to_folder(f_a, "bai1.md", "# Bai 1", root=root)

            # Rename file omitting suffix preserves .md
            renamed = rename_entry(md_file, "bai_mot", root=root)
            self.assertEqual(renamed.name, "bai_mot.md")
            self.assertTrue(renamed.is_file())

            # Move file to FolderB
            moved = move_entry(renamed, f_b, root=root)
            self.assertEqual(moved.parent.resolve(), f_b.resolve())
            self.assertTrue(moved.is_file())

            # Prevent moving a folder into itself
            sub = create_folder(f_b, "Sub", root=root)
            with self.assertRaises(ValueError):
                move_entry(f_b, sub, root=root)

            # Delete file and folder
            delete_entry(moved, root=root)
            self.assertFalse(moved.exists())

            delete_entry(f_b, root=root)
            self.assertFalse(f_b.exists())

    def test_validation_and_root_protection(self):
        for bad in ("", "   ", ".", "..", ".hidden", "a/b", "a:b", "name."):
            with self.assertRaises(ValueError):
                validate_entry_name(bad)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            outside = Path(tmp) / "outside.md"
            outside.write_text("x", encoding="utf-8")

            with self.assertRaises(ValueError):
                delete_entry(root, root=root)
            with self.assertRaises(ValueError):
                rename_entry(root, "new", root=root)
            with self.assertRaises(ValueError):
                delete_entry(outside, root=root)

    def test_scan_workspace_sort_modes(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()

            d2 = create_folder(root, "Chương 2", root=root)
            d10 = create_folder(root, "Chương 10", root=root)
            d1 = create_folder(root, "Chương 1", root=root)
            save_markdown_to_folder(d1, "a.md", "# A", root=root)
            save_markdown_to_folder(d1, "b.md", "# B", root=root)
            save_markdown_to_folder(d10, "c.md", "# C", root=root)

            f2 = save_markdown_to_folder(root, "bai_2.md", "# B2", root=root)
            f10 = save_markdown_to_folder(root, "bai_10.md", "# B10", root=root)

            # Set explicit mtimes for deterministic mtime sort check
            os.utime(d1, (1000, 1000))
            os.utime(d2, (3000, 3000))
            os.utime(d10, (2000, 2000))
            os.utime(f2, (1000, 1000))
            os.utime(f10, (2000, 2000))

            # Natural name ascending: Chương 1, Chương 2, Chương 10; bai_2, bai_10
            asc_names = [n.name for n in scan_workspace(root, sort_by="name_asc")]
            self.assertEqual(asc_names, ["Chương 1", "Chương 2", "Chương 10", "bai_2.md", "bai_10.md"])

            # Natural name descending (still folders first, files after)
            desc_names = [n.name for n in scan_workspace(root, sort_by="name_desc")]
            self.assertEqual(desc_names, ["Chương 10", "Chương 2", "Chương 1", "bai_10.md", "bai_2.md"])

            # Most recent first
            mtime_desc = [n.name for n in scan_workspace(root, sort_by="mtime_desc")]
            self.assertEqual(mtime_desc, ["Chương 2", "Chương 10", "Chương 1", "bai_10.md", "bai_2.md"])

            # Most items first
            count_desc = [n.name for n in scan_workspace(root, sort_by="count_desc")]
            self.assertEqual(count_desc[:3], ["Chương 1", "Chương 10", "Chương 2"])


if __name__ == "__main__":
    unittest.main()
