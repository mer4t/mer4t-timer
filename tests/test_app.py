"""Arayüz testleri.

Program geçici bir klasörde açılır; gerçek ayar/günlük dosyalarına ve
sistem geneli klavye dinleyicisine dokunulmaz.
"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

import win32gui

from mer4t_timer import app as app_module
from mer4t_timer import winutil
from mer4t_timer.place import FieldInfo, Place

FIELD_A = FieldInfo(control_type=50004, name="Mesaj #genel", rect=(10, 400, 600, 440))
FIELD_B = FieldInfo(control_type=50004, name="Ara", rect=(10, 10, 300, 40))


def fake_on_press_key(key, callback):
    if key == "olmayan_tus":
        raise ValueError("bilinmeyen tuş")
    return ("sahte-dinleyici", key)


class AppTestCase(unittest.TestCase):
    settings = None

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mer4t_test_")
        if self.settings is not None:
            with open(os.path.join(self.dir, "ayarlar.json"), "w", encoding="utf-8") as f:
                json.dump(self.settings, f)
        today = datetime.now().strftime("%d.%m.%Y")
        with open(os.path.join(self.dir, "afk_kayitlari.txt"), "w", encoding="utf-8") as f:
            f.write(f"{today}|10:00:00|60|YouTube | Müzik - Chrome\n")
            f.write("01.01.2027|10:00:00|75|Not Defteri\n")

        self.shown = []
        patches = [
            mock.patch("keyboard.on_press_key", fake_on_press_key),
            mock.patch("keyboard.unhook", lambda hook: None),
            mock.patch("tkinter.messagebox.showwarning", lambda *a, **k: self.shown.append("warn")),
            mock.patch("tkinter.messagebox.showinfo", lambda *a, **k: self.shown.append("info")),
            mock.patch("tkinter.messagebox.askyesno", lambda *a, **k: True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        self.app = app_module.AfkTimerApp(data_path=self.dir)
        self.app.settings.sound_enabled = False
        self.addCleanup(self.app.close)
        self.root = self.app.root
        self.root.update()
        self.hwnd = int(self.root.wm_frame(), 16)

    def trigger(self, hwnd, title, field=None):
        self.app._event_queue.put(("trigger", Place(hwnd, title, field)))
        self.app._poll_queue()
        self.root.update()

    def records(self):
        return self.app.afk_log.read_records()


class CounterTests(AppTestCase):
    def test_stats_shown_at_startup(self):
        self.assertIn("AFK bugün: 1", self.app.lbl_stats.cget("text"))

    def test_window_precision_ignores_title(self):
        self.app.settings.lock_precision = "window"
        self.trigger(self.hwnd, "Pencere A")
        self.assertEqual(self.app.target_hwnd, self.hwnd)
        self.app.counter = 5
        self.trigger(self.hwnd, "Bambaşka bir sekme")
        self.assertEqual((self.app.counter, self.app.enter_count), (0, 1))

    def test_tab_precision(self):
        self.app.settings.lock_precision = "tab"
        self.trigger(self.hwnd, "WhatsApp - Ali")
        self.app.counter = 5
        self.trigger(self.hwnd, "WhatsApp - Ayşe")
        self.assertEqual(self.app.counter, 5, "başka sohbetteki Enter sayılmamalı")
        self.trigger(self.hwnd, "(3) WhatsApp - Ali")
        self.assertEqual(self.app.counter, 0, "bildirim sayacı aynı sohbeti değiştirmemeli")

    def test_field_precision(self):
        self.assertEqual(self.app.settings.lock_precision, "field")  # varsayılan
        self.trigger(self.hwnd, "Discord", FIELD_A)
        self.app.counter = 5
        self.trigger(self.hwnd, "Discord", FIELD_B)
        self.assertEqual(self.app.counter, 5, "aynı penceredeki başka yazı kutusu sayılmamalı")
        self.trigger(self.hwnd, "Discord", FIELD_A)
        self.assertEqual(self.app.counter, 0)

    def test_unreadable_field_does_not_block(self):
        # Oyunlarda alan okunamaz: pencere + başlık yeterli olmalı
        self.trigger(self.hwnd, "Oyun")
        self.app.counter = 5
        self.trigger(self.hwnd, "Oyun")
        self.assertEqual(self.app.counter, 0)

    def test_precision_setting_in_settings_window(self):
        self.app.open_settings_window()
        self.root.update()
        self.app.precision_var.set("tab")
        self.app.set_lock_precision("tab")
        with open(self.app.settings_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["lock_precision"], "tab")

    def test_other_window_does_not_reset(self):
        self.trigger(self.hwnd, "Pencere A")
        self.app.counter = 7
        self.trigger(win32gui.GetDesktopWindow(), "Başka")
        self.assertEqual(self.app.counter, 7)

    def test_afk_is_logged_after_limit(self):
        self.trigger(self.hwnd, "Başlık | çizgi")
        self.app.counter = self.app.settings.warning_limit + 3
        self.trigger(self.hwnd, "(2) Başlık | çizgi")
        self.assertEqual(self.records()[-1][2:], [str(self.app.settings.warning_limit + 3), "(2) Başlık | çizgi"])
        self.assertIn("AFK bugün: 2", self.app.lbl_stats.cget("text"))

    def test_warning_at_limit(self):
        self.trigger(self.hwnd, "A")
        self.app.counter = self.app.settings.warning_limit - 1
        self.app.update_clock()
        self.app._poll_queue()
        self.root.update()
        self.assertIn("warn", self.shown)

    def test_pause_logs_pending_afk(self):
        self.trigger(self.hwnd, "A")
        before = len(self.records())
        self.app.counter = self.app.settings.warning_limit + 1
        self.app.toggle_running()
        self.assertEqual((len(self.records()), self.app.counter, self.app.is_running), (before + 1, 0, False))

    def test_exit_logs_afk_and_saves(self):
        self.trigger(self.hwnd, "A")
        before = len(self.records())
        self.app.counter = self.app.settings.warning_limit + 4
        with mock.patch.object(self.app, "close") as close:
            self.app.confirm_exit()
        close.assert_called_once()
        self.assertEqual(len(self.records()), before + 1)
        self.assertTrue(os.path.exists(self.app.settings_file))

    def test_reset(self):
        self.trigger(self.hwnd, "A")
        self.app.reset_target_window()
        self.assertIsNone(self.app.target_hwnd)
        self.assertFalse(self.app.is_running)


class BreakTests(AppTestCase):
    def test_break_flow(self):
        self.trigger(self.hwnd, "A")
        self.app.counter = self.app.settings.warning_limit + 2
        before = len(self.records())
        self.app.break_start_time = datetime.now() - timedelta(seconds=1)
        self.app.update_clock()
        self.assertTrue(self.app.break_active)
        self.assertEqual(len(self.records()), before + 1)
        self.assertTrue(self.app.lbl_title.cget("text").startswith("☕"))

        self.app.counter = 33
        self.app.break_end_time = datetime.now() - timedelta(seconds=1)
        self.app.update_clock()
        self.assertFalse(self.app.break_active)
        self.assertLessEqual(self.app.counter, 1)


class WindowTests(AppTestCase):
    def test_child_windows_open(self):
        self.app.open_settings_window()
        self.app.show_afk_log_window()
        self.app.open_break_window()
        self.root.update()
        for win in (self.app.settings_win, self.app.log_win, self.app.mola_win):
            self.assertTrue(win.winfo_exists())

    def test_year_filter_contains_logged_years(self):
        self.app.show_afk_log_window()
        self.root.update()

        def combos(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TCombobox":
                    yield child
                yield from combos(child)

        values = [tuple(c.cget("values")) for c in combos(self.app.log_win)]
        self.assertTrue(any("2027" in v for v in values))

    def test_theme_change_reopens_log_window(self):
        self.app.show_afk_log_window()
        self.root.update()
        old = self.app.log_win
        self.app.toggle_theme()
        self.root.update()
        self.assertEqual(self.app.settings.current_theme, "light")
        self.assertTrue(self.app.log_win.winfo_exists())
        self.assertIsNot(self.app.log_win, old)

    def test_open_data_folder(self):
        with mock.patch("os.startfile", create=True) as startfile:
            self.app._open_data_folder()
        startfile.assert_called_once_with(self.dir)

    def test_drag_saves_only_on_release(self):
        class Event:
            x = y = 5

        self.app.start_move(Event)
        for _ in range(20):
            self.app.do_move(Event)
        self.assertFalse(os.path.exists(self.app.settings_file))
        self.app.end_move(Event)
        self.assertTrue(os.path.exists(self.app.settings_file))


class BrokenSettingsTests(AppTestCase):
    settings = {"current_theme": "pembe", "warning_limit": "abc", "alpha_val": 5,
                "last_x": 99999, "last_y": 99999, "trigger_key": "olmayan_tus"}

    def test_app_starts_with_safe_values(self):
        s = self.app.settings
        self.assertEqual((s.current_theme, s.warning_limit, s.alpha_val, s.trigger_key, s.last_x),
                         ("dark", 50, 1.0, "enter", None))


class SingleInstanceTests(unittest.TestCase):
    def test_second_instance_is_blocked(self):
        name = f"mer4t-timer-test-{os.getpid()}"
        first = winutil.acquire_single_instance_lock(name)
        second = winutil.acquire_single_instance_lock(name)
        self.assertIsNotNone(first)
        self.assertIsNone(second)


if __name__ == "__main__":
    unittest.main()
