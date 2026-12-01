"""Enter'a basılan "yer"in parmak izi ve karşılaştırılması.

Bir yer üç katmandan oluşur:
  1. Pencere   - program penceresinin kimliği (hwnd)
  2. Sekme     - pencere başlığı (tarayıcı sekmesi, Discord kanalı, WhatsApp sohbeti...)
  3. Alan      - klavyenin o an bulunduğu yazı kutusu/alan (Windows UI Automation ile)

Kilit hassasiyeti ayarı hangi katmanların karşılaştırılacağını belirler.
Alan bilgisi okunamazsa (oyunlar, bilgi vermeyen uygulamalar) o katman
engel olmaz; böylece sayaç yanlışlıkla AFK saymaz.
"""
import re
from dataclasses import dataclass

PRECISION_WINDOW = "window"
PRECISION_TAB = "tab"
PRECISION_FIELD = "field"
PRECISIONS = (PRECISION_WINDOW, PRECISION_TAB, PRECISION_FIELD)
PRECISION_LABELS = {
    PRECISION_WINDOW: "Pencere",
    PRECISION_TAB: "Sekme",
    PRECISION_FIELD: "Alan",
}

# Başlıklardaki bildirim sayaçları ve "kaydedilmedi" işaretleri yer değişikliği sayılmaz:
# "(3) WhatsApp", "Gelen Kutusu (12) - Gmail", "*Belge1 - Not Defteri", "● main.py - VS Code"
_UNREAD_COUNT = re.compile(r"[(\[]\s*\d+\+?\s*[)\]]")
_MARKERS = re.compile(r"^[\s*●•]+|[\s*●•]+$")
_SPACES = re.compile(r"\s+")

# Aynı alanın yeri bu kadar piksel kayabilir (ör. yazı kutusu satır eklendikçe büyür)
RECT_TOLERANCE = 30


def normalize_title(title):
    title = _UNREAD_COUNT.sub(" ", title or "")
    title = _MARKERS.sub("", title)
    return _SPACES.sub(" ", title).strip()


@dataclass(frozen=True)
class FieldInfo:
    """Odaklı yazı kutusunun/alanın kimlik bilgileri. rect: pencereye göre (sol, üst, sağ, alt)."""
    control_type: int
    automation_id: str = ""
    name: str = ""
    class_name: str = ""
    rect: tuple = (0, 0, 0, 0)
    runtime_id: tuple = ()


@dataclass(frozen=True)
class Place:
    hwnd: int
    title: str
    field: FieldInfo | None = None

    @property
    def title_key(self):
        return normalize_title(self.title)


def _rects_near(a, b, tolerance=RECT_TOLERANCE):
    """Yatayda aynı hizada ve üst ya da alt kenarı yakın (yazı kutusu büyüse de aynı alan)."""
    if a == (0, 0, 0, 0) or b == (0, 0, 0, 0):
        return False
    same_columns = abs(a[0] - b[0]) <= tolerance and abs(a[2] - b[2]) <= tolerance
    same_row = abs(a[1] - b[1]) <= tolerance or abs(a[3] - b[3]) <= tolerance
    return same_columns and same_row


def fields_match(locked, current):
    """İki alan bilgisi aynı yazı kutusunu mu gösteriyor?

    Bilgilerden herhangi biri güvenilir şekilde eşleşirse aynı alan sayılır;
    tek bir bilginin değişmesi (ör. isimde taslak metin) kilidi bozmasın diye.
    """
    if locked is None or current is None:
        return True  # Alan bilgisi okunamadı: engel olma
    if locked.control_type != current.control_type:
        return False
    if locked.runtime_id and locked.runtime_id == current.runtime_id:
        return True  # Windows'a göre aynı nesne
    near = _rects_near(locked.rect, current.rect)
    same_name = bool(locked.name) and locked.name == current.name
    if locked.automation_id and current.automation_id:
        if locked.automation_id != current.automation_id:
            return False
        # Bazı programlar tüm kutulara aynı kimliği verir: yer ya da isim de tutmalı
        return near or same_name
    return same_name or near


def places_match(locked, current, precision):
    if locked.hwnd != current.hwnd:
        return False
    if precision == PRECISION_WINDOW:
        return True
    if locked.title_key != current.title_key:
        return False
    if precision == PRECISION_TAB:
        return True
    return fields_match(locked.field, current.field)
