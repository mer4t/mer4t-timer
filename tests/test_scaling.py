"""Köşeden orantılı boyutlandırma testleri."""
import os
import tempfile
import unittest
from unittest import mock

from mer4t_timer.app import AfkTimerApp
from mer4t_timer.scaling import anchored_geometry, scale_from_drag, window_size


class ScaleMathTests(unittest.TestCase):
    def test_ratio_is_fixed(self):
        for scale in (0.7, 1.0, 1.5, 2.5):
            w, h = window_size(scale)
            self.assertAlmostEqual(w / h, 340 / 220, places=2)

    def test_dragging_only_sideways_grows_both(self):
        # Sağ alt köşe 170 px sağa: genişlik 510 -> ölçek 1.5, yükseklik de büyür
        self.assertAlmostEqual(scale_from_drag(1.0, 170, 0, 1, 1), 1.5)

    def test_dragging_only_down_grows_both(self):
        self.assertAlmostEqual(scale_from_drag(1.0, 0, 110, 1, 1), 1.5)

    def test_left_corner_moves_left_to_grow(self):
        # Sol köşede sola (eksi yönde) çekmek büyütür
        self.assertAlmostEqual(scale_from_drag(1.0, -170, 0, -1, 1), 1.5)
        self.assertAlmostEqual(scale_from_drag(1.0, 170, 0, -1, 1), 0.7)

    def test_limits(self):
        self.assertEqual(scale_from_drag(1.0, 5000, 0, 1, 1), 2.5)
        self.assertEqual(scale_from_drag(1.0, -5000, 0, 1, 1), 0.7)

    def test_opposite_corner_stays(self):
        # Sol üst köşeden büyütünce sağ alt köşe yerinde kalır
        x, y, w, h = anchored_geometry(100, 100, 1.0, 1.5, -1, -1)
        self.assertEqual((x + w, y + h), (100 + 340, 100 + 220))
        # Sağ alt köşeden büyütünce sol üst köşe yerinde kalır
        self.assertEqual(anchored_geometry(100, 100, 1.0, 1.5, 1, 1)[:2], (100, 100))


class Event:
    def __init__(self, x_root, y_root):
        self.x_root, self.y_root = x_root, y_root


class ResizeWindowTests(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch("keyboard.on_press_key", lambda k, c: "h"),
                  mock.patch("keyboard.unhook", lambda h: None),
                  mock.patch("keyboard.add_hotkey", lambda *a, **k: "k"),
                  mock.patch("keyboard.remove_hotkey", lambda h: None)):
            p.start()
            self.addCleanup(p.stop)
        self.app = AfkTimerApp(data_path=tempfile.mkdtemp(), tray=False)
        self.addCleanup(self.app.close)
        self.root = self.app.root
        self.root.geometry("340x220+200+200")
        self.root.update()

    def geometry(self):
        self.root.update()
        return (self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_width(), self.root.winfo_height())

    def drag(self, corner, dx, dy):
        self.app._start_resize(Event(500, 500), corner)
        self.app._do_resize(Event(500 + dx / 2, 500 + dy / 2))
        self.app._do_resize(Event(500 + dx, 500 + dy))
        self.app._end_resize(Event(500 + dx, 500 + dy))

    def test_bottom_right_corner(self):
        font_before = self.app.fonts["counter"].cget("size")
        self.drag("se", 170, 0)
        self.assertEqual(self.geometry(), (200, 200, 510, 330))
        self.assertGreater(self.app.fonts["counter"].cget("size"), font_before)
        self.assertTrue(os.path.exists(self.app.settings_file))

    def test_top_left_corner_keeps_bottom_right(self):
        self.drag("nw", -170, -110)
        x, y, w, h = self.geometry()
        self.assertEqual((w, h), (510, 330))
        self.assertEqual((x + w, y + h), (540, 420))

    def test_shrink(self):
        self.drag("se", -102, 0)
        self.assertEqual(self.geometry()[2:], (238, 154))

    def test_four_handles_exist(self):
        cursors = sorted(
            w.cget("cursor") for w in self.app.main_frame.winfo_children()
            if w.winfo_class() == "Frame" and w.cget("cursor").startswith("size_")
        )
        self.assertEqual(cursors, ["size_ne_sw", "size_ne_sw", "size_nw_se", "size_nw_se"])

    def test_double_click_resets(self):
        self.drag("se", 170, 0)
        self.app.reset_scale()
        self.assertEqual(self.geometry(), (200, 200, 340, 220))
        self.assertEqual(self.app.settings.scale, 1.0)

    def test_content_fits_at_all_scales(self):
        for scale in (0.7, 1.0, 1.6, 2.5):
            self.app.set_scale(scale)
            self.root.update()
            w, h = window_size(scale)
            self.assertLessEqual(self.app.main_frame.winfo_reqwidth(), w, scale)
            self.assertLessEqual(self.app.main_frame.winfo_reqheight(), h, scale)

    def test_scale_survives_theme_change_and_restart(self):
        self.drag("se", 170, 0)
        self.app.toggle_theme()
        self.root.update()
        self.assertEqual(self.app.fonts["counter"].cget("size"), round(26 * 1.5))
        restarted = AfkTimerApp(data_path=os.path.dirname(self.app.settings_file), tray=False)
        self.addCleanup(restarted.close)
        restarted.root.update()
        self.assertEqual(restarted.root.winfo_width(), 510)


if __name__ == "__main__":
    unittest.main()
