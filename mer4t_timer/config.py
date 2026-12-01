"""Sabitler, temalar ve veri klasörü."""
import os
import sys

from . import __version__

APP_VERSION = __version__

WINDOW_WIDTH = 340
WINDOW_HEIGHT = 220
WINDOW_DEFAULT_Y = 50
PROGRESS_BAR_LENGTH = 270
PROGRESS_BAR_THICKNESS = 14
WARNING_BEEP_FREQ = 1000
WARNING_BEEP_DURATION = 400
QUEUE_POLL_INTERVAL_MS = 100
CLOCK_TICK_INTERVAL_MS = 1000

# Ayar penceresindeki kaydırıcıların sınırları (ayar dosyası da bunlara göre doğrulanır)
LIMIT_MIN, LIMIT_MAX = 10, 120
ALPHA_MIN, ALPHA_MAX = 0.3, 1.0

# Ana pencere köşelerden orantılı boyutlandırılır (1.0 = 340x220)
SCALE_MIN, SCALE_MAX = 0.7, 2.5
RESIZE_HANDLE_SIZE = 9  # Köşelerdeki tutma alanının boyutu (piksel)

SETTINGS_FILENAME = "ayarlar.json"
LOG_FILENAME = "afk_kayitlari.txt"
DATE_FORMAT = "%d.%m.%Y"
TIME_FORMAT = "%H:%M:%S"

FONT = "Segoe UI"
ACCENT = "#28a745"
TITLE_DISPLAY_LIMIT = 25

# İki tema: Koyu (lacivert-mor) ve Açık (beyaz paneller). Aynı renk dili: mor vurgu,
# camgöbeği, turuncu ve pembe-kırmızı yardımcı renkler.
# Anahtarlar rengin işini anlatır: hangi tema olursa olsun aynı anahtar aynı işi yapar.
THEMES = {
    "dark": {
        "bg": "#2a2a48",            # Pencere/panel zemini
        "fg": "#e9e9f5",            # Ana yazı
        "btn": "#383862",           # Butonlar, başlık çubuğu
        "border": "#4a4a78",        # Ana pencere çerçevesi
        "title_fg": "#c9c9f0",      # Başlık çubuğundaki uygulama adı
        "muted": "#9a9ac0",         # İkincil yazılar
        "faint": "#7f7fa6",         # İpuçları, açıklamalar
        "separator": "#3d3d66",     # Ayraç çizgileri
        "hint": "#ffa53a",          # "Başlamak için..." yazısı
        "accent": "#7b61ff",        # Bölüm başlıkları, ana eylem butonu
        "accent_text": "#00c2ff",   # Seçili sekme, başarı yazıları
        "ok": "#20c997",            # Sayaç: limitin yarısından az
        "warn": "#ffb020",          # Sayaç: limite yaklaşıyor
        "bad": "#ff4d6d",           # Sayaç: limit aşıldı
        "warn_text": "#ffa53a",     # Planlanmış mola, tuş bekleniyor
        "danger": "#ff5c7a",        # Hata yazıları, yönetici uyarısı
        "danger_strong": "#ff3b5c",  # Kapat butonu üzerine gelince, AFK bildirimi çerçevesi
        "danger_bg": "#5c2340",     # Günlüğü temizle
        "danger_soft_bg": "#4a1f3a",  # Molayı iptal et
        "info_bg": "#1e6a93",       # CSV'ye aktar
        "neutral_btn": "#3d3d66",   # Hepsini göster, klasörü aç
        "listen_bg": "#1e6a93",     # Tuş dinlenirken buton
        "card_active": "#1d3a42",   # Mola kartı: aktif
        "card_planned": "#3f3424",  # Mola kartı: planlandı
        "card_idle": "#30305a",     # Mola kartı: mola yok
        "bar_trough": "#22223c",    # İlerleme çubuğu ve kaydırma çubuğu oluğu
        "tree_bg": "#22223c",       # Tablolar
        "tree_fg": "#e9e9f5",
        "tree_sel": "#4b3fa0",
        "tree_alt": "#27274a",
        "today_bg": "#2f2a5c",      # Günlük özette bugünün satırı
        "today_fg": "#00c2ff",
        "combo_field": "#22223c",   # Açılır kutular
        "combo_fg": "#e9e9f5",
        "combo_bg": "#383862",
        "slider_trough": "#22223c",
        "scrollbar_bg": "#383862",
        # Grafik çubuğu bu yüzeye göre doğrulandı (açıklık bandı + 3:1 kontrast)
        "chart_bar": "#7b61ff",
        "chart_grid": "#3d3d66",
        "chart_text": "#9a9ac0",
    },
    "light": {
        "bg": "#ffffff",
        "fg": "#2b2b3a",
        "btn": "#f0f0f7",
        "border": "#dcdce8",
        "title_fg": "#5a5a70",
        "muted": "#6b6b80",
        "faint": "#7c7c94",
        "separator": "#e6e6ef",
        # Beyaz zeminde küçük yazılar okunsun diye turuncu/camgöbeği/kırmızının koyu tonları
        "hint": "#ad5800",
        "accent": "#6f5bf0",
        "accent_text": "#0a7f9e",
        "ok": "#12b886",
        "warn": "#f59f00",
        "bad": "#e5384f",
        "warn_text": "#ad5800",
        "danger": "#c92a42",
        "danger_strong": "#e5384f",
        "danger_bg": "#c92a42",
        "danger_soft_bg": "#fde4ea",
        "info_bg": "#0a7f9e",
        "neutral_btn": "#6b6b80",
        "listen_bg": "#d8f3fb",
        "card_active": "#e3f8ef",
        "card_planned": "#fff3e0",
        "card_idle": "#f4f4f8",
        "bar_trough": "#e6e6f0",
        "tree_bg": "#ffffff",
        "tree_fg": "#2b2b3a",
        "tree_sel": "#e2ddff",
        "tree_alt": "#f7f7fb",
        "today_bg": "#d8f3fb",
        "today_fg": "#0a6b85",
        "combo_field": "#ffffff",
        "combo_fg": "#2b2b3a",
        "combo_bg": "#f0f0f7",
        "slider_trough": "#e6e6f0",
        "scrollbar_bg": "#dcdce8",
        # Grafik çubuğu beyaz yüzeye göre doğrulandı
        "chart_bar": "#6f5bf0",
        "chart_grid": "#e6e6ef",
        "chart_text": "#6b6b80",
    },
}

THEME_LABELS = {"dark": "Koyu", "light": "Açık"}


APP_FOLDER_NAME = "mer4t-timer"
ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
DEFAULT_PAUSE_HOTKEY = "ctrl+alt+p"


def data_dir():
    """Ayar ve günlük dosyalarının tutulduğu klasör: %APPDATA%\\mer4t-timer.

    Böylece exe'nin yanında dosya oluşmaz ve exe taşınsa da kayıtlar kaybolmaz.
    """
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_FOLDER_NAME)


def legacy_dir():
    """Eski sürümlerin dosyaları tuttuğu yer: exe'nin (ya da main.py'nin) yanı."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
