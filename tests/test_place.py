"""Kilitlenilen yerin (pencere / sekme / yazı kutusu) eşleştirme testleri."""
import queue
import threading
import time
import unittest

import win32con
import win32gui

from mer4t_timer.focus_reader import FocusReader, create_automation, field_from_element
from mer4t_timer.place import FieldInfo, Place, fields_match, normalize_title, places_match

MSG = FieldInfo(control_type=50004, automation_id="", name="Mesaj #genel", rect=(10, 400, 600, 440))


class NormalizeTitleTests(unittest.TestCase):
    def test_unread_counters_are_ignored(self):
        self.assertEqual(normalize_title("(3) WhatsApp"), "WhatsApp")
        self.assertEqual(normalize_title("Gelen Kutusu (12) - Gmail"), "Gelen Kutusu - Gmail")
        self.assertEqual(normalize_title("[99+] Teams"), "Teams")

    def test_unsaved_markers_are_ignored(self):
        self.assertEqual(normalize_title("*Belge1 - Not Defteri"), "Belge1 - Not Defteri")
        self.assertEqual(normalize_title("● main.py - VS Code"), "main.py - VS Code")

    def test_different_tabs_stay_different(self):
        self.assertNotEqual(normalize_title("YouTube - Chrome"), normalize_title("Gmail - Chrome"))


class FieldMatchTests(unittest.TestCase):
    def test_same_name(self):
        self.assertTrue(fields_match(MSG, FieldInfo(50004, name="Mesaj #genel", rect=(0, 0, 1, 1))))

    def test_textbox_growing_keeps_match(self):
        # İsim değişse bile (ör. taslak metin) alt kenar aynıysa aynı yazı kutusu
        grown = FieldInfo(50004, name="taslak", rect=(10, 340, 600, 440))
        self.assertTrue(fields_match(MSG, grown))

    def test_other_textbox(self):
        self.assertFalse(fields_match(MSG, FieldInfo(50004, name="Ara", rect=(10, 10, 300, 40))))

    def test_different_control_type(self):
        # Sayfaya tıklayınca odak belgeye geçer: farklı yer
        self.assertFalse(fields_match(MSG, FieldInfo(50030, name="Mesaj #genel", rect=MSG.rect)))

    def test_automation_id_and_runtime_id(self):
        a = FieldInfo(50004, automation_id="q", rect=(0, 0, 100, 20), runtime_id=(1, 2, 3))
        self.assertTrue(fields_match(a, FieldInfo(50004, automation_id="q", rect=(0, 0, 100, 20))))
        self.assertTrue(fields_match(a, FieldInfo(50004, runtime_id=(1, 2, 3))))
        self.assertFalse(fields_match(a, FieldInfo(50004, automation_id="z", rect=(0, 0, 100, 20))))

    def test_shared_automation_id_needs_same_spot(self):
        # Aynı kimlikli (ör. "0") ama farklı yerdeki iki kutu farklı yer sayılır
        top = FieldInfo(50004, automation_id="0", rect=(10, 10, 290, 34))
        bottom = FieldInfo(50004, automation_id="0", rect=(10, 60, 290, 84))
        self.assertFalse(fields_match(top, bottom))
        self.assertFalse(fields_match(FieldInfo(50004, rect=top.rect), FieldInfo(50004, rect=bottom.rect)))

    def test_unknown_field_never_blocks(self):
        self.assertTrue(fields_match(MSG, None))
        self.assertTrue(fields_match(None, MSG))


class PlaceMatchTests(unittest.TestCase):
    def test_different_window_never_matches(self):
        for precision in ("window", "tab", "field"):
            self.assertFalse(places_match(Place(1, "A"), Place(2, "A"), precision))

    def test_precision_levels(self):
        locked = Place(1, "(1) Discord | #genel", MSG)
        other_field = Place(1, "Discord | #genel", FieldInfo(50004, name="Ara", rect=(10, 10, 300, 40)))
        other_tab = Place(1, "Discord | #oyun", MSG)
        self.assertTrue(places_match(locked, other_tab, "window"))
        self.assertFalse(places_match(locked, other_tab, "tab"))
        self.assertTrue(places_match(locked, other_field, "tab"))
        self.assertFalse(places_match(locked, other_field, "field"))
        self.assertTrue(places_match(locked, Place(1, "Discord | #genel", MSG), "field"))


class FocusReaderTests(unittest.TestCase):
    def test_reads_field_off_the_keyboard_thread(self):
        results = queue.Queue()
        threads = []

        def fake_read(automation, hwnd):
            threads.append(threading.current_thread().name)
            return MSG

        reader = FocusReader(results.put, read_field=fake_read, automation_factory=lambda: "uia")
        reader.submit(42, "Başlık", need_field=True)
        place = results.get(timeout=2)
        self.assertEqual(place, Place(42, "Başlık", MSG))
        self.assertEqual(threads, ["focus-field"])

    def test_hung_read_does_not_block_later_presses(self):
        results = queue.Queue()
        calls = []

        def read(automation, hwnd):
            calls.append(hwnd)
            if hwnd == 1:
                time.sleep(3)  # Yanıt vermeyen uygulama
            return MSG

        reader = FocusReader(results.put, read_field=read, automation_factory=lambda: "uia", timeout=0.3)
        time.sleep(0.1)  # İşçi hazır olsun
        started = time.monotonic()
        reader.submit(1, "Takılan", need_field=True)
        reader.submit(2, "Normal", need_field=True)
        first = results.get(timeout=2)
        second = results.get(timeout=2)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual(first, Place(1, "Takılan", None), "takılan okuma alan bilgisi olmadan işlenmeli")
        self.assertEqual(second, Place(2, "Normal", MSG), "sonraki basış yeni okuyucuyla okunmalı")

    def test_no_window(self):
        results = queue.Queue()
        FocusReader(results.put, read_field=lambda a, h: MSG, automation_factory=lambda: None).submit(None, "", True)
        self.assertIsNone(results.get(timeout=2))


class RealUIAutomationTests(unittest.TestCase):
    """Gerçek UI Automation verisiyle yazı kutularının ayırt edildiğini doğrular.

    Odak gerektirmez: her yazı kutusunun bilgisi doğrudan okunur (Windows,
    programların odağı çalmasını engellediği için odak tabanlı test güvenilmez olurdu).
    """

    def read_fields(self, parent, controls):
        """UI Automation, okunan pencerenin thread'inden çağrılmamalı: ayrı thread'de okur,
        bu sırada ana thread pencere mesajlarını işlemeye devam eder."""
        box = {}

        def work():
            automation = create_automation()
            if automation is None:
                box["fields"] = None
                return
            box["fields"] = [field_from_element(automation.ElementFromHandle(c), parent) for c in controls]

        worker = threading.Thread(target=work)
        worker.start()
        while worker.is_alive():
            win32gui.PumpWaitingMessages()
            time.sleep(0.01)
        if box["fields"] is None:
            win32gui.DestroyWindow(parent)
            self.skipTest("Bu ortamda UI Automation kullanılamıyor")
        return box["fields"]

    def test_native_textboxes_are_different_places(self):
        # Windows'un kendi yazı kutuları; ikisine bilerek aynı kimlik (0) verilir.
        style = win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE
        parent = win32gui.CreateWindowEx(0, "STATIC", "mer4t test", style, 120, 120, 320, 160, 0, 0, 0, None)
        edit_style = win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_BORDER
        top = win32gui.CreateWindowEx(0, "EDIT", "", edit_style, 10, 10, 280, 24, parent, 0, 0, None)
        bottom = win32gui.CreateWindowEx(0, "EDIT", "", edit_style, 10, 60, 280, 24, parent, 0, 0, None)
        try:
            first, second, first_again = self.read_fields(parent, [top, bottom, top])
            # Pencere taşınsa da konum pencereye göre tutulduğu için aynı kutu tanınmalı
            win32gui.MoveWindow(parent, 400, 300, 320, 160, True)
            (first_after_move,) = self.read_fields(parent, [top])
        finally:
            win32gui.DestroyWindow(parent)

        self.assertIsNotNone(first)
        self.assertEqual(first.control_type, 50004)  # Edit
        self.assertFalse(fields_match(first, second), "farklı yazı kutuları ayırt edilmeli")
        self.assertTrue(fields_match(first, first_again), "aynı yazı kutusu tanınmalı")
        self.assertTrue(fields_match(first, first_after_move), "pencere taşınınca da tanınmalı")

    def test_focused_window_itself_gives_no_field(self):
        # Odak pencerenin kendisindeyse (oyunlar) alan bilgisi yok: engel olmaz
        parent = win32gui.CreateWindowEx(0, "STATIC", "mer4t test", win32con.WS_OVERLAPPEDWINDOW,
                                         0, 0, 100, 100, 0, 0, 0, None)
        try:
            (field,) = self.read_fields(parent, [parent])
        finally:
            win32gui.DestroyWindow(parent)
        self.assertIsNone(field)


if __name__ == "__main__":
    unittest.main()
