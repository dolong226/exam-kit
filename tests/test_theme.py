"""Unit tests for theme mode persistence and palette token consistency."""

import re
from pathlib import Path
import tempfile
import unittest

from studykit.gui import theme as T


class TestThemeSettings(unittest.TestCase):
    def test_load_and_save_theme_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "dark")

            T.save_theme_mode("light", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "light")

            T.save_theme_mode("dark", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "dark")

            # Invalid value falls back to dark
            T.save_theme_mode("neon", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "dark")

    def test_load_and_save_zoom_scale(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), 1.0)

            T.save_zoom_scale(1.25, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), 1.25)

            # Clamping bounds
            T.save_zoom_scale(3.0, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MAX)

            T.save_zoom_scale(0.1, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MIN)

            # Theme setting is preserved alongside zoom
            T.save_theme_mode("light", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "light")
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MIN)

    def test_load_and_save_sort_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "name_asc")

            T.save_sort_mode("mtime_desc", settings_path=cfg)
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "mtime_desc")

            T.save_sort_mode("invalid_mode", settings_path=cfg)
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "name_asc")

    def test_color_tokens_are_light_dark_tuples(self):
        size_tokens = {"BTN_CORNER", "BTN_HEIGHT", "BTN_HEIGHT_SM"}
        color_attrs = [
            name for name in dir(T)
            if name.startswith(("BG_", "TEXT_", "BTN_", "BADGE_", "BORDER_"))
            and name not in size_tokens
        ]
        self.assertGreater(len(color_attrs), 20)
        for name in color_attrs:
            val = getattr(T, name)
            self.assertIsInstance(val, tuple, f"{name} must be a (light, dark) tuple")
            self.assertEqual(len(val), 2, f"{name} must have 2 colors")
            self.assertTrue(val[0].startswith("#"), f"{name}[0] must be hex")
            self.assertTrue(val[1].startswith("#"), f"{name}[1] must be hex")

    def test_all_gui_theme_references_exist(self):
        gui_dir = Path(__file__).parent.parent / "studykit" / "gui"
        missing = []
        for py_file in gui_dir.glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for attr in re.findall(r"\bT\.([A-Z0-9_]+)\b", content):
                if not hasattr(T, attr):
                    missing.append(f"{py_file.name}: T.{attr}")
        self.assertEqual(missing, [])

    def test_smooth_draw_guard_and_zoom_app_behavior(self):
        import customtkinter as ctk
        from studykit.gui.app import ExamKitApp
        from studykit.gui.widgets import ChoiceButton, refresh_all_auto_wraps

        self.assertTrue(getattr(ctk.CTkScrollbar._draw, "_smooth_draw_guarded", False))
        self.assertTrue(getattr(ctk.CTkOptionMenu._draw, "_smooth_draw_guarded", False))

        with tempfile.TemporaryDirectory() as tmp:
            app = ExamKitApp(workspace_root=Path(tmp), initial_theme="dark")
            app.withdraw()
            try:
                app.set_zoom_scale(1.2, persist=False)
                self.assertEqual(app.get_zoom_scale(), 1.2)
                self.assertEqual(T.FONT_BODY.cget("size"), round(14 * 1.2))
                # Toast visible flag stays consistent across repeated zoom calls
                app.set_zoom_scale(1.3, persist=False)
                self.assertTrue(app._zoom_toast_visible)

                btn = ChoiceButton(app, "A", "Option A", command=lambda: None)
                btn._on_enter()
                self.assertTrue(btn._hovered)
                btn.set_state("selected")
                self.assertFalse(btn._hovered)
                btn.destroy()
                refresh_all_auto_wraps()
            finally:
                app.destroy()


if __name__ == "__main__":
    unittest.main()
