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

THEMES = {
    "dark": {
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
}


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
