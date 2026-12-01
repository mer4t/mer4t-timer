"""Ayar ve günlük mantığı testleri (arayüz gerektirmez)."""
import json
import os
import tempfile
import unittest
from datetime import datetime

from unittest import mock

from mer4t_timer import config
from mer4t_timer.storage import (
    AfkLog, Settings, daily_summary, filter_records, parse_line,
    prepare_data_dir, record_years, total_seconds,
)


class DataDirTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.mkdtemp()
        self.legacy = os.path.join(root, "exe_klasoru")
        self.target = os.path.join(root, "AppData", "mer4t-timer")
        os.makedirs(self.legacy)

    def write(self, folder, name, text):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, folder, name):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read()

    def test_data_dir_is_in_appdata(self):
        with mock.patch.dict(os.environ, {"APPDATA": r"C:\Kullanici\AppData\Roaming"}):
            self.assertEqual(config.data_dir(), os.path.join(r"C:\Kullanici\AppData\Roaming", "mer4t-timer"))

    def test_old_files_are_moved_once(self):
        self.write(self.legacy, "ayarlar.json", "{}")
        self.write(self.legacy, "afk_kayitlari.txt", "eski kayıt\n")
        moved = prepare_data_dir(self.target, self.legacy)
        self.assertEqual(sorted(moved), ["afk_kayitlari.txt", "ayarlar.json"])
        self.assertEqual(self.read(self.target, "afk_kayitlari.txt"), "eski kayıt\n")
        self.assertEqual(os.listdir(self.legacy), [])
        self.assertEqual(prepare_data_dir(self.target, self.legacy), [])

    def test_existing_appdata_file_is_not_overwritten(self):
        self.write(self.target, "afk_kayitlari.txt", "yeni\n")
        self.write(self.legacy, "afk_kayitlari.txt", "eski\n")
        self.assertEqual(prepare_data_dir(self.target, self.legacy), [])
        self.assertEqual(self.read(self.target, "afk_kayitlari.txt"), "yeni\n")
        self.assertEqual(self.read(self.legacy, "afk_kayitlari.txt"), "eski\n")

    def test_nothing_to_move_just_creates_folder(self):
        self.assertEqual(prepare_data_dir(self.target, self.legacy), [])
        self.assertTrue(os.path.isdir(self.target))


class ParseTests(unittest.TestCase):
    def test_title_with_pipe_is_kept(self):
        self.assertEqual(
            parse_line("01.02.2026|10:00:00|60|YouTube | Müzik\n"),
            ["01.02.2026", "10:00:00", "60", "YouTube | Müzik"],
        )

    def test_broken_line_is_skipped(self):
        self.assertIsNone(parse_line("bozuk satır"))


class FilterTests(unittest.TestCase):
    records = [
        ["01.02.2026", "10:00:00", "60", "A"],
        ["02.02.2026", "10:00:00", "abc", "B"],
        ["01.03.2027", "10:00:00", "90", "C"],
        ["geçersiz-tarih", "10:00:00", "5", "D"],
    ]

    def test_filter_by_month_and_year(self):
        self.assertEqual([r[3] for r in filter_records(self.records, "", "02", "2026")], ["A", "B"])

    def test_empty_filter_returns_all_valid_dates(self):
        self.assertEqual(len(filter_records(self.records)), 3)

    def test_total_ignores_invalid_seconds(self):
        self.assertEqual(total_seconds(self.records), 155)

    def test_years_include_current_and_logged(self):
        self.assertEqual(record_years(self.records, "2026"), ["2026", "2027"])

    def test_daily_summary_sorted_newest_first(self):
        summary = daily_summary(self.records)
        self.assertEqual(summary[0][0], "01.03.2027")
        self.assertEqual(dict(summary)["01.02.2026"], {"count": 1, "total": 60, "max": 60})


class AfkLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = AfkLog(os.path.join(self.dir, "log.txt"))

    def test_append_and_count_today(self):
        now = datetime(2026, 11, 29, 12, 0, 0)
        self.assertEqual(self.log.count_today(now), 0)
        self.log.append(75, "Başlık\nyeni satır", now)
        self.assertEqual(self.log.count_today(now), 1)
        self.assertEqual(self.log.read_records(), [["29.11.2026", "12:00:00", "75", "Başlık yeni satır"]])

    def test_count_uses_cache(self):
        now = datetime(2026, 11, 29, 12, 0, 0)
        self.log.count_today(now)
        self.log.append(60, "X", now)
        # Dosya dışarıdan silinse bile önbellek doğru sayıyı tutar (dosya yeniden okunmaz)
        os.remove(self.log.path)
        self.assertEqual(self.log.count_today(now), 1)

    def test_clear(self):
        self.log.append(60, "X")
        self.log.clear()
        self.assertFalse(os.path.exists(self.log.path))
        self.assertEqual(self.log.count_today(), 0)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "ayarlar.json")

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_missing_file_gives_defaults(self):
        self.assertEqual(Settings.load(self.path), Settings())

    def test_invalid_values_fall_back(self):
        self.write({"current_theme": "pembe", "warning_limit": "abc", "alpha_val": 5,
                    "last_x": "x", "trigger_key": "", "app_name": "  "})
        s = Settings.load(self.path)
        d = Settings()
        self.assertEqual((s.current_theme, s.warning_limit, s.alpha_val, s.last_x, s.trigger_key, s.app_name),
                         (d.current_theme, d.warning_limit, 1.0, None, d.trigger_key, d.app_name))

    def test_corrupt_json(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{bozuk")
        self.assertEqual(Settings.load(self.path), Settings())

    def test_limits_are_clamped(self):
        self.write({"warning_limit": 5000, "alpha_val": 0.01})
        s = Settings.load(self.path)
        self.assertEqual((s.warning_limit, s.alpha_val), (120, 0.3))

    def test_old_settings_file_is_compatible(self):
        old = {"app_name": "Sayaç 2.0", "warning_limit": 50, "alpha_val": 1.0, "current_theme": "dark",
               "last_x": 39, "last_y": 767, "sound_enabled": True, "trigger_key": "enter"}
        self.write(old)
        s = Settings.load(self.path)
        s.save(self.path)
        with open(self.path, encoding="utf-8") as f:
            # Eski değerler korunur; yeni sürüm sadece boyut ayarını ekler
            # Eski değerler korunur; sadece sürüm gömülü eski varsayılan isim sadeleşir
            self.assertEqual(json.load(f), {
                **old, "app_name": "Sayaç", "scale": 1.0, "lock_precision": "field",
                "break_start": None, "break_duration_minutes": 10,
                "log_window_titles": True, "pause_hotkey": "ctrl+alt+p",
            })

    def test_custom_name_is_kept(self):
        self.write({"app_name": "Sayaç Pro"})
        self.assertEqual(Settings.load(self.path).app_name, "Sayaç Pro")

    def test_scale_is_clamped(self):
        self.write({"scale": 10})
        self.assertEqual(Settings.load(self.path).scale, 2.5)
        self.write({"scale": "büyük"})
        self.assertEqual(Settings.load(self.path).scale, 1.0)


if __name__ == "__main__":
    unittest.main()
