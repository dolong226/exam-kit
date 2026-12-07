"""Unit tests for theme mode persistence, LIGHT/DARK tokens, QSS builder, and Qt widgets."""

from pathlib import Path
import tempfile
import unittest

from PySide6.QtWidgets import QApplication

from studykit.gui import theme as T


def _get_qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


class TestThemeSettings(unittest.TestCase):
    def test_load_and_save_theme_mode(self):
        _get_qapp()
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertIn(T.load_theme_mode(settings_path=cfg), T.VALID_THEMES)

            T.save_theme_mode("light", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "light")

            T.save_theme_mode("dark", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "dark")

            # Invalid value falls back to system theme (valid)
            T.save_theme_mode("neon", settings_path=cfg)
            self.assertIn(T.load_theme_mode(settings_path=cfg), T.VALID_THEMES)

    def test_load_and_save_zoom_scale(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), 1.0)

            T.save_zoom_scale(1.25, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), 1.25)

            T.save_zoom_scale(3.0, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MAX)

            T.save_zoom_scale(0.1, settings_path=cfg)
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MIN)

            T.save_theme_mode("light", settings_path=cfg)
            self.assertEqual(T.load_theme_mode(settings_path=cfg), "light")
            self.assertEqual(T.load_zoom_scale(settings_path=cfg), T.ZOOM_MIN)

    def test_load_and_save_sort_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "mtime_asc")

            T.save_sort_mode("mtime_desc", settings_path=cfg)
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "mtime_desc")

            T.save_sort_mode("invalid_mode", settings_path=cfg)
            self.assertEqual(T.load_sort_mode(settings_path=cfg), "mtime_asc")

    def test_light_and_dark_token_dicts_consistent(self):
        required = {
            "bg", "surface", "header", "line", "ink", "muted",
            "primary", "soft", "soft_ink", "chip", "ok", "ok_bg",
            "bad", "bad_bg", "submit", "folder", "folder_bg", "shadow",
        }
        self.assertTrue(required.issubset(T.LIGHT.keys()))
        self.assertTrue(required.issubset(T.DARK.keys()))
        self.assertEqual(set(T.LIGHT.keys()), set(T.DARK.keys()))

        self.assertEqual(T.LIGHT["bg"], "#F3F4F8")
        self.assertEqual(T.LIGHT["primary"], "#4F46E5")
        self.assertEqual(T.DARK["bg"], "#0E1020")
        self.assertEqual(T.DARK["primary"], "#6C63F5")
        self.assertEqual(T.LIGHT["submit"], "#E11D48")
        self.assertEqual(T.DARK["submit"], "#E11D48")

    def test_stylesheet_and_assets_load(self):
        app = _get_qapp()
        ui_font, mono_font = T.load_bundled_fonts()
        self.assertEqual(ui_font, "Inter")
        self.assertEqual(mono_font, "JetBrains Mono")

        for name in ("light", "dark"):
            tokens = T.apply_theme(app, name)
            self.assertEqual(tokens["name"], name)
            self.assertIn(str(tokens["primary"]), app.styleSheet())

        icon = T.svg_icon("check", "#4F46E5")
        self.assertFalse(icon.isNull())

    def test_app_zoom_and_option_card_states(self):
        _get_qapp()
        from studykit.gui.app import ExamKitApp
        from studykit.gui.widgets import OptionCard, QuestionButton

        with tempfile.TemporaryDirectory() as tmp:
            app_win = ExamKitApp(workspace_root=Path(tmp), initial_theme="dark")
            try:
                app_win.set_zoom_scale(1.2, persist=False)
                self.assertEqual(app_win.get_zoom_scale(), 1.2)
                self.assertTrue(app_win._zoom_toast_visible)

                app_win.set_zoom_scale(1.3, persist=False)
                self.assertTrue(app_win._zoom_toast_visible)

                opt = OptionCard("A", "Option A")
                self.assertEqual(opt.option_state(), "default")
                opt.set_state("selected")
                self.assertEqual(opt.option_state(), "selected")
                opt.set_state("correct")
                self.assertEqual(opt.option_state(), "correct")
                opt.set_state("wrong")
                self.assertEqual(opt.option_state(), "wrong")
                opt.deleteLater()

                qb = QuestionButton(1)
                qb.set_state("answered", current=True)
                self.assertEqual(qb.property("state"), "answered")
                self.assertEqual(qb.property("current"), "true")
                qb.deleteLater()

                from studykit.gui.widgets import QuestionMiniMap
                mm = QuestionMiniMap(35)
                mm.show()
                app_w_before = mm.width()
                btn_size_before = mm._buttons[0].size()
                self.assertEqual(app_w_before, 312)
                app_win.set_zoom_scale(1.5, persist=False)
                self.assertEqual(mm.width(), app_w_before)
                self.assertEqual(mm._buttons[0].size(), btn_size_before)
                mm.close()
                mm.deleteLater()
            finally:
                app_win.close()
                app_win.deleteLater()

    def test_multi_select_config_panel_no_clipping_on_zoom(self):
        app = _get_qapp()
        from PySide6.QtWidgets import QScrollArea
        from studykit.gui.app import ExamKitApp

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f1 = root / "PLDC1.md"
            f2 = root / "PLDC_pdf_Phenikaa_Chuong1.md"
            f1.write_text("# PLDC 1\n\n**Câu 1.** Test?\n\nA. 1\nB. 2\n\n**Đáp án: A**\n", encoding="utf-8")
            f2.write_text("# PLDC 2\n\n**Câu 1.** Test?\n\nA. 1\nB. 2\n\n**Đáp án: A**\n", encoding="utf-8")

            app_win = ExamKitApp(workspace_root=root, initial_theme="light")
            try:
                app_win.show()
                hv = app_win._current_view
                hv._checked_files = {
                    str(f1.resolve()).lower(): f1,
                    str(f2.resolve()).lower(): f2,
                }
                hv._sync_multi_selection_card()

                scroll = hv._config_card.findChild(QScrollArea)
                self.assertIsNotNone(scroll)
                host = scroll.widget()

                for zoom in (1.0, 1.2, 1.4, 1.6):
                    app_win.set_zoom_scale(zoom, persist=False)
                    app.processEvents()
                    vw = scroll.viewport().width()
                    self.assertLessEqual(host.width(), vw, f"host clipped at zoom={zoom}")
                    self.assertLessEqual(hv._selected_card.width(), vw, f"selected card clipped at zoom={zoom}")
                    self.assertLessEqual(
                        hv._mode_chip.geometry().right(),
                        hv._selected_card.rect().right(),
                        f"mode chip clipped at zoom={zoom}",
                    )
                    self.assertGreater(hv._selected_sub_lbl.height(), 0)
            finally:
                app_win.close()
                app_win.deleteLater()


if __name__ == "__main__":
    unittest.main()
