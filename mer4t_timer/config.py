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

# Koyu ve açık temada ortak renkler (tema sözlüğü bunları ezebilir).
# Anahtarlar rengin işini anlatır: hangi tema olursa olsun aynı anahtar aynı işi yapar.
_COMMON = {
    "border": "#444",          # Ana pencere çerçevesi
    "title_fg": "#aaa",        # Başlık çubuğundaki uygulama adı, pencere başlıkları
    "muted": "#888",           # İkincil yazılar
    "faint": "#666",           # İpuçları, açıklamalar
    "separator": "#333",       # Ayraç çizgileri
    "hint": "#ffaa00",         # "Başlamak için..." yazısı
    "accent": "#28a745",       # Bölüm başlıkları, ana eylem butonu
    "accent_text": "#00cc44",  # Seçili sekme, başarı yazıları
    "ok": "#00FF00",           # Sayaç: limitin yarısından az
    "warn": "#FFFF00",         # Sayaç: limite yaklaşıyor
    "bad": "#FF0000",          # Sayaç: limit aşıldı
    "warn_text": "#ffbb00",    # Planlanmış mola, tuş bekleniyor
    "danger": "#ff6666",       # Hata yazıları, yönetici uyarısı
    "danger_strong": "#ff4444",  # Kapat butonu üzerine gelince, AFK bildirimi çerçevesi
    "danger_bg": "#770000",    # Günlüğü temizle
    "danger_soft_bg": "#550000",  # Molayı iptal et
    "info_bg": "#1a4d6e",      # CSV'ye aktar
    "neutral_btn": "#444",     # Hepsini göster, klasörü aç
    "listen_bg": "#1a4d1a",    # Tuş dinlenirken buton
    "card_active": "#1a2e1a",  # Mola kartı: aktif
    "card_planned": "#2e2a1a",  # Mola kartı: planlandı
    "card_idle": "#252525",    # Mola kartı: mola yok
    "combo_field": "white",
    "combo_fg": "black",
    "combo_bg": "#ccc",
    "slider_trough": None,     # None: Windows'un varsayılanı
    "scrollbar_bg": None,      # None: Windows'un varsayılanı
}

THEMES = {
    "dark": {
        **_COMMON,
        "bg": "#1e1e1e",
        "fg": "#ffffff",
        "btn": "#333333",
        "bar_trough": "#333",
        "tree_bg": "#2a2a2a",
        "tree_fg": "#ffffff",
        "tree_sel": "#444444",
        "tree_alt": "#222222",
        "today_bg": "#1a3a1a",
        "today_fg": "#00cc44",
        # Grafik: çubuk rengi koyu yüzeye göre doğrulandı (açıklık bandı + 3:1 kontrast)
        "chart_bar": "#00b33c",
        "chart_grid": "#333333",
        "chart_text": "#aaaaaa",
    },
    "light": {
        **_COMMON,
        "bg": "#f0f0f0",
        "fg": "#2c2c2c",
        "btn": "#e0e0e0",
        "bar_trough": "#ccc",
        "tree_bg": "#ffffff",
        "tree_fg": "#000000",
        "tree_sel": "#d0d0d0",
        "tree_alt": "#f9f9f9",
        "today_bg": "#d4f5dc",
        "today_fg": "#006622",
        "chart_bar": "#1a8a3a",
        "chart_grid": "#d8d8d8",
        "chart_text": "#555555",
    },
    # Lacivert-mor zemin, mor vurgu, camgöbeği/turuncu/pembe yardımcı renkler
    "purple": {
        "bg": "#2a2a48",
        "fg": "#e9e9f5",
        "btn": "#383862",
        "bar_trough": "#22223c",
        "tree_bg": "#22223c",
        "tree_fg": "#e9e9f5",
        "tree_sel": "#4b3fa0",
        "tree_alt": "#27274a",
        "today_bg": "#2f2a5c",
        "today_fg": "#00c2ff",
        # Grafik çubuğu bu yüzeye göre doğrulandı (açıklık bandı + 3:1 kontrast)
        "chart_bar": "#7b61ff",
        "chart_grid": "#3d3d66",
        "chart_text": "#9a9ac0",
        "border": "#4a4a78",
        "title_fg": "#c9c9f0",
        "muted": "#9a9ac0",
        "faint": "#7f7fa6",
        "separator": "#3d3d66",
        "hint": "#ffa53a",
        "accent": "#7b61ff",
        "accent_text": "#00c2ff",
        "ok": "#20c997",
        "warn": "#ffb020",
        "bad": "#ff4d6d",
        "warn_text": "#ffa53a",
        "danger": "#ff5c7a",
        "danger_strong": "#ff3b5c",
        "danger_bg": "#5c2340",
        "danger_soft_bg": "#4a1f3a",
        "info_bg": "#1e6a93",
        "neutral_btn": "#3d3d66",
        "listen_bg": "#1e6a93",
        "card_active": "#1d3a42",
        "card_planned": "#3f3424",
        "card_idle": "#30305a",
        "combo_field": "#22223c",
        "combo_fg": "#e9e9f5",
        "combo_bg": "#383862",
        "slider_trough": "#22223c",
        "scrollbar_bg": "#383862",
    },
}

THEME_LABELS = {"dark": "Koyu", "light": "Açık", "purple": "Mor Gece"}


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
