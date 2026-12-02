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

import win32con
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
            mock.patch("keyboard.add_hotkey", lambda *a, **k: "sahte-kisayol"),
            mock.patch("keyboard.remove_hotkey", lambda hotkey: None),
            mock.patch("tkinter.messagebox.showwarning", lambda *a, **k: self.shown.append("warn")),
            mock.patch("tkinter.messagebox.showinfo", lambda *a, **k: self.shown.append("info")),
            mock.patch("tkinter.messagebox.askyesno", lambda *a, **k: True),
            # Testi çalıştıran bilgisayarda öndeki pencere yönetici olsa da sonuç değişmesin
            mock.patch("mer4t_timer.winutil.input_blocked", lambda hwnd: False),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        self.app = app_module.AfkTimerApp(data_path=self.dir, tray=False)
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

    def advance(self, seconds, extra_wall=0.0):
        """Zamanı ileri sarar: son tikten bu yana `seconds` geçmiş gibi.
        extra_wall: bilgisayarın uykuda kaldığı süre (sadece duvar saati ilerler)."""
        self.app._last_mono -= seconds
        self.app._last_wall -= seconds + extra_wall
        self.app.update_clock()
        self.root.update()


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

    def test_warning_is_a_toast_that_does_not_take_focus(self):
        self.trigger(self.hwnd, "A")
        self.app.counter = self.app.settings.warning_limit - 1
        self.advance(1.2)
        self.assertEqual(self.app._toast_kind, "afk")
        self.assertEqual(self.shown, [], "klasik açılır pencere kullanılmamalı")
        toast_hwnd = int(self.app._toast.wm_frame(), 16)
        style = win32gui.GetWindowLong(toast_hwnd, win32con.GWL_EXSTYLE)
        self.assertTrue(style & win32con.WS_EX_NOACTIVATE)
        self.assertNotEqual(win32gui.GetForegroundWindow(), toast_hwnd)
        # Enter'a basınca uyarı kendiliğinden kapanır
        self.trigger(self.hwnd, "A")
        self.assertIsNone(self.app._toast)

    def test_counter_uses_real_elapsed_time(self):
        self.trigger(self.hwnd, "A")
        self.advance(10)  # Tek tik, ama 10 sn geçmiş (zamanlayıcı gecikmesi)
        self.assertEqual(self.app.counter, 10)

    def test_sleep_time_is_counted(self):
        self.trigger(self.hwnd, "A")
        self.advance(1, extra_wall=600)  # Bilgisayar 10 dk uykudaydı
        self.assertEqual(self.app.counter, 601)

    def test_paused_time_is_not_counted(self):
        self.trigger(self.hwnd, "A")
        self.app.counter = 5
        self.app.toggle_running()
        self.advance(30)
        self.app.toggle_running()
        self.advance(0)
        self.assertEqual(self.app.counter, 5)

    def test_warning_once_even_if_limit_is_skipped(self):
        self.trigger(self.hwnd, "A")
        self.app.counter = self.app.settings.warning_limit - 5
        self.advance(20)  # Limit tam değerinde görülmeden aşıldı
        self.assertEqual(self.app._toast_kind, "afk")
        self.app.dismiss_toast()
        self.advance(1)
        self.assertIsNone(self.app._toast, "uyarı ikinci kez çıkmamalı")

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
        self.assertEqual(self.app._toast_kind, "info")
        self.assertIsNotNone(self.app._toast_timer, "mola bildirimi kendiliğinden kapanmalı")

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


class AdminWindowTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.blocked = False
        for p in (mock.patch("mer4t_timer.winutil.input_blocked", lambda hwnd: self.blocked),
                  mock.patch("mer4t_timer.winutil.foreground_window", lambda: self.hwnd)):
            p.start()
            self.addCleanup(p.stop)

    def block(self, blocked):
        self.blocked = blocked

    def test_warns_and_stops_counting(self):
        self.trigger(self.hwnd, "Yönetici programı")
        self.app.counter = 3
        self.block(True)
        self.advance(100)
        self.assertIn("Yönetici", self.app.lbl_target.cget("text"))
        self.assertEqual(self.app.counter, 3, "tuşlar görülemezken AFK sayılmamalı")

    def test_warning_clears_when_window_changes(self):
        self.block(True)
        self.advance(1)
        self.assertIn("Yönetici", self.app.lbl_target.cget("text"))
        self.block(False)
        self.advance(1)
        self.assertEqual(self.app.lbl_target.cget("text"), app_module.IDLE_HINT)

    def test_click_restarts_as_admin(self):
        self.block(True)
        self.advance(1)
        with mock.patch("mer4t_timer.winutil.relaunch_as_admin", return_value=True) as relaunch, \
                mock.patch("mer4t_timer.winutil.release_single_instance_lock") as release, \
                mock.patch.object(self.app, "close") as close:
            self.app._on_target_label_click()
        relaunch.assert_called_once()
        release.assert_called_once()
        close.assert_called_once()

    def test_declined_restart_keeps_running(self):
        self.block(True)
        self.advance(1)
        with mock.patch("mer4t_timer.winutil.relaunch_as_admin", return_value=False), \
                mock.patch("mer4t_timer.winutil.release_single_instance_lock"), \
                mock.patch("mer4t_timer.winutil.acquire_single_instance_lock") as reacquire, \
                mock.patch.object(self.app, "close") as close:
            self.app._on_target_label_click()
        close.assert_not_called()
        reacquire.assert_called_once()


class SmallScreenTests(AppTestCase):
    def open_settings_on_screen(self, screen_height):
        with mock.patch("tkinter.Misc.winfo_screenheight", lambda widget: screen_height):
            self.app.open_settings_window()
        self.root.update()
        return self.app.settings_win

    def test_settings_scroll_on_small_screen(self):
        win = self.open_settings_on_screen(768)
        self.assertEqual(win.winfo_height(), 688)
        canvas = self.app.settings_body.canvas
        scrollbars = [w for w in win.winfo_children() if w.winfo_class() == "TScrollbar"]
        self.assertTrue(scrollbars and scrollbars[0].winfo_ismapped(), "kaydırma çubuğu görünmeli")
        # En alta kaydırınca son bölüm (tetik tuş ipucu) görünür olmalı
        canvas.yview_moveto(1.0)
        self.root.update()
        hint = self.app.lbl_key_hint
        self.assertLessEqual(hint.winfo_rooty() + hint.winfo_height(), win.winfo_rooty() + win.winfo_height())

    def test_scrollbar_only_when_content_does_not_fit(self):
        # Gerçek ekran boyutundan bağımsız: sabit boyutlu pencerede içerik sığarken/sığmazken
        import tkinter as tk
        from mer4t_timer.widgets import scrollable_area
        win = tk.Toplevel(self.root)
        win.geometry("300x400")
        body = scrollable_area(win, "#ffffff")
        filler = tk.Frame(body, height=200, width=100)
        filler.pack()
        self.root.update()
        scrollbar = [w for w in win.winfo_children() if w.winfo_class() == "TScrollbar"][0]
        self.assertFalse(scrollbar.winfo_ismapped(), "içerik sığıyorsa kaydırma çubuğu olmamalı")
        filler.configure(height=900)
        self.root.update()
        self.assertTrue(scrollbar.winfo_ismapped(), "içerik sığmıyorsa kaydırma çubuğu görünmeli")
        filler.configure(height=200)
        self.root.update()
        self.assertFalse(scrollbar.winfo_ismapped(), "içerik küçülünce kaydırma çubuğu gizlenmeli")
        win.destroy()


class InstantSettingsTests(AppTestCase):
    def saved(self):
        self.app.save_settings()  # Bekleyen gecikmeli kaydı hemen yaz
        with open(self.app.settings_file, encoding="utf-8") as f:
            return json.load(f)

    def test_name_applies_while_typing(self):
        self.app.open_settings_window()
        self.app.name_var.set("Benim Sayacım")
        self.assertEqual(self.app.lbl_title.cget("text"), "Benim Sayacım")
        self.assertIsNotNone(self.app._save_timer, "kayıt gecikmeli planlanmalı")
        self.assertEqual(self.saved()["app_name"], "Benim Sayacım")

    def test_invalid_name_is_not_saved(self):
        self.app.open_settings_window()
        self.app.name_var.set("x" * 40)
        self.app.name_var.set("   ")
        self.assertEqual(self.app.settings.app_name, "Sayaç")
        self.assertEqual(self.shown, [], "hata açılır pencereyle değil kutunun altında gösterilmeli")

    def test_limit_applies_immediately(self):
        self.app.open_settings_window()
        self.app.limit_slider.set(90)
        self.root.update()
        self.assertEqual(self.app.settings.warning_limit, 90)
        self.assertEqual(int(float(self.app.progress.cget("maximum"))), 90)
        self.assertEqual(self.saved()["warning_limit"], 90)

    def test_theme_change_keeps_settings_open(self):
        self.app.open_settings_window()
        self.app.toggle_theme()
        self.root.update()
        self.assertTrue(self.app.settings_win.winfo_exists())

    def test_pending_change_saved_on_close(self):
        self.app.open_settings_window()
        self.app.name_var.set("Kapanışta")
        self.app.close()
        with open(self.app.settings_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["app_name"], "Kapanışta")


class BreakPersistenceTests(AppTestCase):
    def restart(self):
        app = app_module.AfkTimerApp(data_path=self.dir, tray=False)
        self.addCleanup(app.close)
        return app

    def test_planned_break_survives_restart(self):
        start = (datetime.now() + timedelta(hours=1)).replace(microsecond=0)
        self.app.break_start_time, self.app.break_duration_minutes = start, 25
        self.app.save_settings()
        app = self.restart()
        self.assertEqual((app.break_start_time, app.break_duration_minutes), (start, 25))

    def test_restart_during_break_keeps_original_end(self):
        start = datetime.now() - timedelta(minutes=4)
        self.app.break_start_time, self.app.break_duration_minutes = start, 10
        self.app.save_settings()
        app = self.restart()
        app.update_clock()
        self.assertTrue(app.break_active)
        self.assertEqual(app.break_end_time, start + timedelta(minutes=10))

    def test_finished_break_is_discarded(self):
        self.app.break_start_time = datetime.now() - timedelta(hours=2)
        self.app.break_duration_minutes = 10
        self.app.save_settings()
        self.assertIsNone(self.restart().break_start_time)


class HighDpiTests(AppTestCase):
    def test_150_percent_screen(self):
        # %150 ekran ölçeği simülasyonu: Tk yazıları büyütür, program piksel boyutlarını.
        # Tk ölçeği aynı süreçteki tüm pencerelerde ortak: test sonunda geri alınır.
        original = self.root.tk.call("tk", "scaling")
        self.addCleanup(lambda: self.root.tk.call("tk", "scaling", original))
        self.root.tk.call("tk", "scaling", 96 * 1.5 / 72)
        self.app.dpi = 1.5
        self.app.set_scale(1.0)
        self.app.main_frame.destroy()
        self.app.build_ui()
        self.root.update()
        self.assertEqual((self.root.winfo_width(), self.root.winfo_height()), (510, 330))
        self.assertLessEqual(self.app.main_frame.winfo_reqwidth(), 510)
        self.assertLessEqual(self.app.main_frame.winfo_reqheight(), 330)
        with mock.patch("tkinter.Misc.winfo_screenheight", lambda widget: 1600):
            self.app.open_settings_window()
        self.root.update()
        self.assertEqual(self.app.settings_win.winfo_width(), 480)


class BrokenSettingsTests(AppTestCase):
    settings = {"current_theme": "pembe", "warning_limit": "abc", "alpha_val": 5,
                "last_x": 99999, "last_y": 99999, "trigger_key": "olmayan_tus"}

    def test_app_starts_with_safe_values(self):
        s = self.app.settings
        self.assertEqual((s.current_theme, s.warning_limit, s.alpha_val, s.trigger_key, s.last_x),
                         ("dark", 50, 1.0, "enter", None))


class ElevationTests(unittest.TestCase):
    def test_own_process_elevation_is_readable(self):
        own = winutil.is_process_elevated()
        self.assertIn(own, (True, False))
        self.assertEqual(winutil.is_process_elevated(os.getpid()), own)

    def test_own_window_is_not_blocked(self):
        hwnd = win32gui.CreateWindowEx(0, "STATIC", "t", 0, 0, 0, 10, 10, 0, 0, 0, None)
        try:
            self.assertFalse(winutil.input_blocked(hwnd))
        finally:
            win32gui.DestroyWindow(hwnd)


class SingleInstanceTests(unittest.TestCase):
    def test_second_instance_is_blocked(self):
        name = f"mer4t-timer-test-{os.getpid()}"
        first = winutil.acquire_single_instance_lock(name)
        second = winutil.acquire_single_instance_lock(name)
        self.assertIsNotNone(first)
        self.assertIsNone(second)


if __name__ == "__main__":
    unittest.main()
