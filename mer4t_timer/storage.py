"""Ayar dosyası ve AFK günlüğü.

Bu modül arayüzden bağımsızdır; böylece otomatik testlerle denenebilir.
Günlük formatı: her satırda ``tarih|saat|saniye|pencere başlığı``.
"""
import json
import logging
import os
import re
import shutil
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta

from .config import (
    ALPHA_MAX, ALPHA_MIN, DATE_FORMAT, DEFAULT_PAUSE_HOTKEY, LIMIT_MAX, LIMIT_MIN,
    LOG_FILENAME, SCALE_MAX, SCALE_MIN, SETTINGS_FILENAME, THEMES, TIME_FORMAT,
    WINDOW_DEFAULT_Y,
)
from .place import PRECISION_FIELD, PRECISIONS


def prepare_data_dir(target, legacy=None):
    """Veri klasörünü oluşturur; eski sürümün exe yanındaki dosyalarını bir kez taşır.

    Hedefte aynı isimde dosya varsa üzerine yazılmaz, eski dosya yerinde bırakılır.
    Taşınan dosya adlarının listesini döndürür.
    """
    os.makedirs(target, exist_ok=True)
    if legacy is None or os.path.normcase(os.path.abspath(legacy)) == os.path.normcase(os.path.abspath(target)):
        return []
    moved = []
    for name in (SETTINGS_FILENAME, LOG_FILENAME):
        src, dst = os.path.join(legacy, name), os.path.join(target, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.move(src, dst)
                moved.append(name)
            except OSError as e:
                logging.warning(f"Could not move {src} to {dst}: {e}")
    return moved


_OLD_DEFAULT_NAME = re.compile(r"Sayaç \d+(\.\d+)*")


def _clamp(value, low, high):
    return min(max(value, low), high)


@dataclass
class Settings:
    app_name: str = "Sayaç"
    warning_limit: int = 50
    alpha_val: float = 1.0
    current_theme: str = "dark"
    last_x: int | None = None
    last_y: int = WINDOW_DEFAULT_Y
    sound_enabled: bool = True
    trigger_key: str = "enter"
    scale: float = 1.0
    lock_precision: str = PRECISION_FIELD
    break_start: str | None = None      # Planlanmış molanın başlangıcı (ISO tarih-saat)
    break_duration_minutes: int = 10
    log_window_titles: bool = True      # Gizlilik: kapalıysa günlüğe pencere başlığı yazılmaz
    pause_hotkey: str = DEFAULT_PAUSE_HOTKEY

    @classmethod
    def load(cls, path):
        settings = cls()
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for field in fields(cls):
                        if field.name in data:
                            setattr(settings, field.name, data[field.name])
            except Exception as e:
                logging.warning(f"Settings could not be loaded: {e}")
        settings.validate()
        return settings

    def validate(self):
        """Geçersiz değerleri varsayılana döndürür; bozuk ayar dosyası programı çökertmez."""
        default = Settings()
        if self.current_theme == "purple":
            self.current_theme = "dark"  # Ara sürümdeki "Mor Gece" artık Koyu tema
        if self.current_theme not in THEMES:
            self.current_theme = default.current_theme
        if self.lock_precision not in PRECISIONS:
            self.lock_precision = default.lock_precision
        try:
            self.warning_limit = _clamp(int(self.warning_limit), LIMIT_MIN, LIMIT_MAX)
        except (TypeError, ValueError):
            self.warning_limit = default.warning_limit
        try:
            self.alpha_val = _clamp(float(self.alpha_val), ALPHA_MIN, ALPHA_MAX)
        except (TypeError, ValueError):
            self.alpha_val = default.alpha_val
        try:
            self.scale = _clamp(float(self.scale), SCALE_MIN, SCALE_MAX)
        except (TypeError, ValueError):
            self.scale = default.scale
        if not isinstance(self.app_name, str) or not self.app_name.strip():
            self.app_name = default.app_name
        elif _OLD_DEFAULT_NAME.fullmatch(self.app_name):
            # Eski sürümler varsayılan isme sürüm numarasını gömüyordu ("Sayaç 2.0");
            # sürüm artık ayarlarda ayrıca gösteriliyor.
            self.app_name = default.app_name
        try:
            self.break_duration_minutes = _clamp(int(self.break_duration_minutes), 1, 240)
        except (TypeError, ValueError):
            self.break_duration_minutes = default.break_duration_minutes
        if self.break_start is not None:
            try:
                datetime.fromisoformat(self.break_start)
            except (TypeError, ValueError):
                self.break_start = None
        self.sound_enabled = bool(self.sound_enabled)
        self.log_window_titles = bool(self.log_window_titles)
        if not isinstance(self.pause_hotkey, str) or not self.pause_hotkey.strip():
            self.pause_hotkey = default.pause_hotkey
        if not isinstance(self.trigger_key, str) or not self.trigger_key.strip():
            self.trigger_key = default.trigger_key
        try:
            self.last_x = None if self.last_x is None else int(self.last_x)
            self.last_y = int(self.last_y)
        except (TypeError, ValueError):
            self.last_x, self.last_y = default.last_x, default.last_y

    def save(self, path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, ensure_ascii=False, indent=4)
        except Exception as e:
            logging.warning(f"Settings could not be saved: {e}")


def parse_line(line):
    """Bir günlük satırını [tarih, saat, saniye, başlık] listesine çevirir; bozuksa None.

    En fazla 3 kez bölünür: pencere başlığında "|" olsa da kayıt bozulmaz.
    """
    parts = line.strip().split("|", 3)
    return parts if len(parts) == 4 else None


def split_date(date_str):
    """'gg.aa.yyyy' -> (gün, ay, yıl); geçersizse None."""
    date_parts = date_str.split(".")
    return tuple(date_parts) if len(date_parts) == 3 else None


def filter_records(records, day="", month="", year=""):
    """Boş bırakılan alanlar filtrelenmez."""
    result = []
    for parts in records:
        date_parts = split_date(parts[0])
        if date_parts is None:
            continue
        record_day, record_month, record_year = date_parts
        if ((not day or day == record_day)
                and (not month or month == record_month)
                and (not year or year == record_year)):
            result.append(parts)
    return result


def total_seconds(records):
    total = 0
    for parts in records:
        try:
            total += int(parts[2])
        except ValueError:
            pass
    return total


def record_years(records, current_year):
    """Filtre için yıl listesi: günlükteki yıllar + içinde bulunulan yıl."""
    years = {current_year}
    for parts in records:
        date_parts = split_date(parts[0])
        if date_parts is not None:
            years.add(date_parts[2])
    return sorted(years)


def daily_summary(records):
    """Gün bazında özet; en yeni gün başta.

    Dönen liste: [(tarih, {"count": .., "total": .., "max": ..}), ...]
    """
    daily = {}
    for parts in records:
        date_key = parts[0]
        try:
            secs = int(parts[2])
        except ValueError:
            secs = 0
        info = daily.setdefault(date_key, {"count": 0, "total": 0, "max": 0})
        info["count"] += 1
        info["total"] += secs
        info["max"] = max(info["max"], secs)

    def sort_key(date_key):
        try:
            return datetime.strptime(date_key, DATE_FORMAT)
        except ValueError:
            return datetime.min

    return [(d, daily[d]) for d in sorted(daily, key=sort_key, reverse=True)]


def daily_totals(records, days, today):
    """Grafik için son `days` günün toplamları, eskiden yeniye; kaydı olmayan günler 0.

    Dönen liste: [(tarih_str, toplam_saniye, afk_sayısı), ...]
    """
    totals = {d: [0, 0] for d in (
        (today - timedelta(days=offset)).strftime(DATE_FORMAT) for offset in range(days)
    )}
    for parts in records:
        if parts[0] in totals:
            try:
                totals[parts[0]][0] += int(parts[2])
            except ValueError:
                pass
            totals[parts[0]][1] += 1
    return [
        (d, *totals[d]) for d in (
            (today - timedelta(days=offset)).strftime(DATE_FORMAT) for offset in range(days - 1, -1, -1)
        )
    ]


class AfkLog:
    def __init__(self, path):
        self.path = path
        self._today_cache = None  # (tarih, bugünkü kayıt sayısı): her seferinde dosya okunmasın

    def read_records(self):
        """Günlük dosyasını okuyup parse edilmiş satırları döndürür."""
        records = []
        if not os.path.exists(self.path):
            return records
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                for line in f:
                    parts = parse_line(line)
                    if parts is not None:
                        records.append(parts)
        except Exception as e:
            logging.warning(f"Could not read log file: {e}")
        return records

    def append(self, seconds, window_title, now=None):
        now = now or datetime.now()
        date_str = now.strftime(DATE_FORMAT)
        # Başlıktaki satır sonları kayıt formatını bozmasın
        window_title = (window_title or "").replace("\r", " ").replace("\n", " ")
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"{date_str}|{now.strftime(TIME_FORMAT)}|{seconds}|{window_title}\n")
        except Exception as e:
            logging.warning(f"Could not write to log file: {e}")
            return
        if self._today_cache is not None and self._today_cache[0] == date_str:
            self._today_cache = (date_str, self._today_cache[1] + 1)

    def count_today(self, now=None):
        today = (now or datetime.now()).strftime(DATE_FORMAT)
        if self._today_cache is None or self._today_cache[0] != today:
            count = sum(1 for parts in self.read_records() if parts[0] == today)
            self._today_cache = (today, count)
        return self._today_cache[1]

    def clear(self):
        self._today_cache = None
        if os.path.exists(self.path):
            try:
                os.remove(self.path)
            except Exception as e:
                logging.warning(f"Could not remove log file: {e}")
