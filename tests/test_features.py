"""Tepsi, otomatik başlatma, kısayol, gizlilik ve kilit yazısı testleri."""
import tempfile
import unittest
from unittest import mock

import win32con
import win32gui

from mer4t_timer import autostart
from mer4t_timer.app import AfkTimerApp
from mer4t_timer.place import FieldInfo, Place
from mer4t_timer.tray import WM_TRAY


class FakeRegistry:
    """Gerçek kayıt defterine dokunmadan winreg yerine geçer."""

    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def OpenKey(self, root, path):
        return self._Key()

    def CreateKeyEx(self, root, path, reserved, access):
        return self._Key()

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry()
        patcher = mock.patch.object(autostart, "winreg", self.registry)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_enable_and_disable(self):
        self.assertFalse(autostart.is_enabled())
        self.assertTrue(autostart.set_enabled(True))
        self.assertTrue(autostart.is_enabled())
        command = self.registry.values["mer4t-timer"]
        self.assertTrue(command.endswith('main.py"'))
        self.assertIn("pythonw.exe", command.lower(), "konsol penceresi açılmamalı")
        self.assertTrue(autostart.set_enabled(False))
        self.assertFalse(autostart.is_enabled())
        self.assertTrue(autostart.set_enabled(False), "zaten kapalıyken hata vermemeli")

    def test_frozen_exe_command(self):
        with mock.patch("sys.frozen", True, create=True), mock.patch("sys.executable", r"C:\Apps\mer4t-timer.exe"):
            self.assertEqual(autostart.launch_command(), '"C:\\Apps\\mer4t-timer.exe"')


class AppFeatureTestCase(unittest.TestCase):
    use_tray = False

    def setUp(self):
        self.hotkeys = []
        for p in (mock.patch("keyboard.on_press_key", lambda k, c: "h"),
                  mock.patch("keyboard.unhook", lambda h: None),
                  mock.patch("keyboard.add_hotkey", lambda key, cb: self.hotkeys.append((key, cb)) or "k"),
                  mock.patch("keyboard.remove_hotkey", lambda h: None),
                  mock.patch("mer4t_timer.winutil.input_blocked", lambda h: False),
                  mock.patch.object(autostart, "winreg", FakeRegistry())):
            p.start()
            self.addCleanup(p.stop)
        self.app = AfkTimerApp(data_path=tempfile.mkdtemp(), tray=self.use_tray)
        self.addCleanup(self.app.close)
        self.root = self.app.root
        self.root.update()
        self.hwnd = int(self.root.wm_frame(), 16)

    def lock(self, title="Discord | #genel", field=None):
        self.app._process_trigger(Place(self.hwnd, title, field))
        self.root.update()


class HotkeyAndPrivacyTests(AppFeatureTestCase):
    def test_pause_hotkey_toggles_from_keyboard_thread(self):
        self.assertEqual(self.hotkeys[0][0], "ctrl+alt+p")
        self.lock()
        self.hotkeys[0][1]()  # Kısayol basıldı (klavye thread'i gibi)
        self.app._poll_queue()
        self.assertFalse(self.app.is_running)
        self.hotkeys[0][1]()
        self.app._poll_queue()
        self.assertTrue(self.app.is_running)

    def test_titles_can_be_hidden_in_log(self):
        self.lock("Gizli Proje - Word")
        self.app.settings.log_window_titles = False
        self.app.log_afk(90)
        self.assertEqual(self.app.afk_log.read_records()[-1][3], "-")
        self.app.settings.log_window_titles = True
        self.app.log_afk(90)
        self.assertEqual(self.app.afk_log.read_records()[-1][3], "Gizli Proje - Word")

    def test_label_shows_field_name(self):
        self.lock("Discord | #genel", FieldInfo(50004, name="Mesaj #genel"))
        self.assertEqual(self.app.lbl_target.cget("text"), "Kilitli: Mesaj #genel · Discord | #genel")
        self.app.settings.lock_precision = "tab"
        self.app._refresh_target_label()
        self.assertEqual(self.app.lbl_target.cget("text"), "Kilitli: Discord | #genel")

    def test_general_settings_group(self):
        self.app.open_settings_window()
        self.root.update()
        self.assertFalse(self.app.autostart_var.get())
        self.app.autostart_var.set(True)
        self.app._apply_autostart()
        self.assertTrue(autostart.is_enabled())
        self.app.log_titles_var.set(False)
        self.app._apply_log_titles()
        self.assertFalse(self.app.settings.log_window_titles)

    def test_no_hide_button_without_tray(self):
        texts = [w.cget("text") for w in self.app.title_bar.winfo_children() if w.winfo_class() == "Button"]
        self.assertNotIn("—", texts)


class ChartTests(AppFeatureTestCase):
    def test_daily_totals_fill_missing_days(self):
        from datetime import datetime
        from mer4t_timer.storage import daily_totals
        records = [["30.11.2026", "x", "120", "A"], ["30.11.2026", "x", "60", "B"],
                   ["28.11.2026", "x", "bozuk", "C"], ["01.01.2020", "x", "999", "eski"]]
        totals = daily_totals(records, 4, datetime(2026, 12, 1))
        self.assertEqual(totals, [("28.11.2026", 0, 1), ("29.11.2026", 0, 0),
                                  ("30.11.2026", 180, 2), ("01.12.2026", 0, 0)])

    def test_nice_step(self):
        from mer4t_timer.chart import nice_step
        self.assertEqual([nice_step(v) for v in (0, 3, 67, 130, 900)], [1, 1, 20, 50, 500])

    def open_chart(self):
        self.app.show_afk_log_window()
        notebook = [w for w in self.app.log_win.winfo_children() if w.winfo_class() == "TNotebook"][0]
        notebook.select(2)
        self.root.update()
        return self.app.chart

    def test_empty_chart_message(self):
        chart = self.open_chart()
        texts = [chart.canvas.itemcget(i, "text") for i in chart.canvas.find_all() if chart.canvas.type(i) == "text"]
        self.assertIn("Bu dönemde AFK kaydı yok", texts)

    def test_chart_draws_bars_and_tooltip(self):
        self.lock("Discord")
        self.app.log_afk(600)
        self.app.log_afk(300)
        chart = self.open_chart()
        for days in (7, 30, 14):
            chart.set_days(days)
            self.root.update()
            self.assertEqual(len(chart.data), days)
        bars = [i for i in chart.canvas.find_all()
                if chart.canvas.type(i) == "rectangle" and chart.canvas.itemcget(i, "fill") == self.app.theme["chart_bar"]]
        self.assertEqual(len(bars), 1, "bugün için tek çubuk")
        texts = [chart.canvas.itemcget(i, "text") for i in chart.canvas.find_all() if chart.canvas.type(i) == "text"]
        self.assertIn("15 dk", texts)  # En yüksek gün etiketi
        self.assertIn("Bugün", texts)
        chart._show_tip("deneme", 100)
        self.assertTrue(chart.canvas.find_withtag("tip"))


class ThemeTests(AppFeatureTestCase):
    def test_all_themes_define_every_color(self):
        from mer4t_timer.config import THEME_LABELS, THEMES
        keys = set(THEMES["dark"])
        for name, theme in THEMES.items():
            self.assertEqual(set(theme), keys, f"{name} temasında eksik/fazla renk")
        self.assertEqual(THEME_LABELS, {"dark": "Koyu", "light": "Açık"})

    def test_cycle_and_selector(self):
        self.assertEqual(self.app.settings.current_theme, "dark")
        self.app.toggle_theme()
        self.assertEqual(self.app.settings.current_theme, "light")
        self.app.toggle_theme()
        self.assertEqual(self.app.settings.current_theme, "dark")
        self.app.open_settings_window()
        self.app.theme_var.set("light")
        self.app.set_theme(self.app.theme_var.get())
        self.root.update()
        self.assertEqual(self.app.settings.current_theme, "light")
        self.assertTrue(self.app.settings_win.winfo_exists())

    def test_both_themes_style_every_window(self):
        for name, bg, trough in (("light", "#ffffff", "#e6e6f0"), ("dark", "#2a2a48", "#22223c")):
            self.app.set_theme(name)
            self.app.show_afk_log_window()
            self.app.open_break_window()
            self.app.notify("AFK!", "deneme", kind="afk")
            self.root.update()
            self.assertEqual(self.app.main_frame.cget("bg"), bg)
            self.assertEqual(self.app.log_win.cget("bg"), bg)
            self.assertEqual(self.app.style.lookup("Vertical.TScrollbar", "troughcolor"), trough)

    def test_old_purple_setting_becomes_dark(self):
        from mer4t_timer.storage import Settings
        s = Settings(current_theme="purple")
        s.validate()
        self.assertEqual(s.current_theme, "dark")


class SmoothCounterTests(AppFeatureTestCase):
    def test_gradient_has_no_steps(self):
        from mer4t_timer.config import THEMES
        from mer4t_timer.smooth import blend, gradient_color
        theme = THEMES["dark"]
        self.assertEqual(gradient_color(theme, 0), theme["ok"])
        self.assertEqual(gradient_color(theme, 0.3), theme["ok"])
        self.assertEqual(gradient_color(theme, 0.85), theme["bad"])
        self.assertEqual(gradient_color(theme, 1.5), theme["bad"])
        self.assertEqual(blend("#000000", "#ffffff", 0.5), "#808080")
        colors = {gradient_color(theme, i / 200) for i in range(201)}
        self.assertGreater(len(colors), 50, "renk 3 basamak değil, kademesiz geçmeli")

    def test_bar_fills_between_ticks(self):
        self.lock()
        self.app.counter = 10
        self.app._last_mono -= 0.5  # Son saat tikinden bu yana yarım saniye geçti
        self.app.render_counter()
        self.assertAlmostEqual(float(self.app.progress.cget("value")), 10.5, delta=0.05)
        self.assertEqual(self.app.lbl_counter.cget("text"), "10", "rakam tam saniyeyi gösterir")

    def test_bar_drains_smoothly_on_reset(self):
        self.lock()
        self.app.counter = 40
        self.app.render_counter()
        self.lock()  # Aynı yerde Enter: sayaç sıfırlanır
        self.app.render_counter()
        value = float(self.app.progress.cget("value"))
        self.assertTrue(0 < value < 40, f"çubuk birden sıfırlanmamalı (değer {value})")
        for _ in range(40):
            self.app.render_counter()
        self.assertLess(float(self.app.progress.cget("value")), 0.2)
        self.assertEqual(self.app.lbl_counter.cget("text"), "0")

    def test_color_follows_bar(self):
        from mer4t_timer.smooth import gradient_color
        self.lock()
        self.app.counter = 30  # Limit 50: oran 0.6
        self.app._last_mono = __import__("time").monotonic()
        self.app.render_counter()
        expected = gradient_color(self.app.theme, float(self.app.progress.cget("value")) / 50)
        self.assertEqual(self.app.lbl_counter.cget("fg"), expected)


class ToastPositionTests(AppFeatureTestCase):
    def test_afk_warning_is_centered_on_screen(self):
        from mer4t_timer import winutil
        self.app.notify("AFK!", "Masanızdan biraz uzaklaşmış gibi görünüyorsunuz!", kind="afk")
        self.root.update()
        toast = self.app._toast
        left, top, right, bottom = winutil.monitor_work_area(int(self.root.wm_frame(), 16))
        cx = toast.winfo_rootx() + toast.winfo_width() / 2
        cy = toast.winfo_rooty() + toast.winfo_height() / 2
        self.assertAlmostEqual(cx, (left + right) / 2, delta=3)
        self.assertAlmostEqual(cy, (top + bottom) / 2, delta=3)

    def test_break_toast_stays_next_to_counter(self):
        self.root.geometry("+100+100")
        self.root.update()
        self.app.notify("Mola", "Vakit geldi", kind="info")
        self.root.update()
        self.assertEqual(self.app._toast.winfo_rootx(), self.root.winfo_rootx())
        self.assertGreater(self.app._toast.winfo_rooty(), self.root.winfo_rooty())


class TrayTests(AppFeatureTestCase):
    use_tray = True

    def test_tray_icon_hide_and_show(self):
        self.assertTrue(win32gui.IsWindow(self.app.tray.hwnd))
        hide = [w for w in self.app.title_bar.winfo_children() if w.winfo_class() == "Button" and w.cget("text") == "—"]
        self.assertEqual(len(hide), 1, "başlık çubuğunda gizle butonu olmalı")
        hide[0].invoke()
        self.root.update()
        self.assertFalse(self.root.winfo_viewable())
        # Tepsi ikonuna sol tık (Windows mesajı olarak)
        win32gui.SendMessage(self.app.tray.hwnd, WM_TRAY, 0, win32con.WM_LBUTTONUP)
        self.root.update()
        self.assertTrue(self.root.winfo_viewable())

    def test_hide_button_survives_theme_change(self):
        self.app.toggle_theme()
        self.root.update()
        texts = [w.cget("text") for w in self.app.title_bar.winfo_children() if w.winfo_class() == "Button"]
        self.assertIn("—", texts)

    def test_tray_menu_and_tooltip(self):
        labels = [item[0] for item in self.app._tray_menu() if item]
        self.assertEqual(labels, ["Gizle", "Ayarlar", "Çıkış"])
        self.lock()
        labels = [item[0] for item in self.app._tray_menu() if item]
        self.assertIn("Duraklat", labels)
        self.app.counter = 12
        self.app.update_clock()
        self.assertIn("12 sn", self.app.tray._tooltip)


if __name__ == "__main__":
    unittest.main()
