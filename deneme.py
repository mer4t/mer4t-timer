import tkinter as tk
from tkinter import ttk, messagebox
import threading
import keyboard
from datetime import datetime, timedelta
import winsound
import win32api
import win32event
import win32gui
import winerror
import os
import json
import queue
import logging
import sys

# ---------------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------------
WINDOW_WIDTH = 340
WINDOW_HEIGHT = 220
WINDOW_DEFAULT_Y = 50
PROGRESS_BAR_LENGTH = 270
PROGRESS_BAR_THICKNESS = 14
WARNING_BEEP_FREQ = 1000
WARNING_BEEP_DURATION = 400
QUEUE_POLL_INTERVAL_MS = 100
CLOCK_TICK_INTERVAL_MS = 1000
APP_VERSION = "2.0"

# Ayar ve günlük dosyaları, program nereden açılırsa açılsın
# programın (exe ya da .py) bulunduğu klasörde tutulur.
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def get_active_window():
    """Ön plandaki pencerenin (kimlik, başlık) bilgisini döndürür."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        return hwnd, win32gui.GetWindowText(hwnd)
    except Exception as e:
        logging.warning(f"Could not get active window: {e}")
        return None, "Bilinmeyen Pencere"


def shorten(text, limit=25):
    return text[:limit] + ("..." if len(text) > limit else "")


class UltimateAFKTracker:
    def __init__(self):
        self.root = tk.Tk()
        self.settings_file = os.path.join(APP_DIR, "ayarlar.json")
        self.log_file = os.path.join(APP_DIR, "afk_kayitlari.txt")
        self._event_queue = queue.Queue()

        self.themes = {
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
            },
        }

        self.load_settings()

        self.root.title(self.app_name)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", self.alpha_val)

        self.mola_win = None
        self.log_win = None
        self.settings_win = None

        self.counter = 0
        self.enter_count = 0
        self.is_running = False
        self.target_hwnd = None      # Kilitli pencerenin kimliği
        self.target_window = None    # Kilitli pencerenin başlığı (gösterim ve günlük için)
        self.break_active = False
        self.break_start_time = None
        self.break_end_time = None
        self.break_duration_minutes = 10
        self.session_break_count = 0
        self._today_cache = None     # (tarih, bugünkü AFK sayısı): her seferinde dosya okunmasın

        # Bip sesi tek bir arka plan thread'inde çalınır (her saniye yeni thread açılmaz)
        self._beep_queue = queue.Queue(maxsize=1)
        threading.Thread(target=self._beep_worker, daemon=True).start()

        self.apply_initial_position()
        self.setup_styles()
        self.build_ui()
        self.update_stats()

        try:
            self._key_hook = keyboard.on_press_key(self.trigger_key, self.handle_enter)
        except ValueError:
            logging.warning(f"Invalid trigger key {self.trigger_key!r}, falling back to 'enter'")
            self.trigger_key = "enter"
            self._key_hook = keyboard.on_press_key(self.trigger_key, self.handle_enter)

        self._poll_queue()
        self.update_clock()
        self.root.mainloop()

    # -----------------------------------------------------------------------
    # Ayarlar
    # -----------------------------------------------------------------------
    def load_settings(self):
        self.app_name = f"Sayaç {APP_VERSION}"
        self.warning_limit = 50
        self.alpha_val = 1.0
        self.current_theme = "dark"
        self.last_x = None
        self.last_y = WINDOW_DEFAULT_Y
        self.sound_enabled = True
        self.trigger_key = "enter"

        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.app_name = data.get("app_name", self.app_name)
                self.warning_limit = data.get("warning_limit", self.warning_limit)
                self.alpha_val = data.get("alpha_val", self.alpha_val)
                self.current_theme = data.get("current_theme", self.current_theme)
                self.last_x = data.get("last_x", None)
                self.last_y = data.get("last_y", WINDOW_DEFAULT_Y)
                self.sound_enabled = data.get("sound_enabled", True)
                self.trigger_key = data.get("trigger_key", "enter")
            except Exception as e:
                logging.warning(f"Settings could not be loaded: {e}")
        self._validate_settings()

    def _validate_settings(self):
        """Ayar dosyasından gelen değerleri kontrol eder; geçersiz olanı varsayılana döndürür."""
        if self.current_theme not in self.themes:
            self.current_theme = "dark"
        try:
            self.warning_limit = min(max(int(self.warning_limit), 10), 120)
        except (TypeError, ValueError):
            self.warning_limit = 50
        try:
            self.alpha_val = min(max(float(self.alpha_val), 0.3), 1.0)
        except (TypeError, ValueError):
            self.alpha_val = 1.0
        if not isinstance(self.app_name, str) or not self.app_name.strip():
            self.app_name = f"Sayaç {APP_VERSION}"
        self.sound_enabled = bool(self.sound_enabled)
        if not isinstance(self.trigger_key, str) or not self.trigger_key.strip():
            self.trigger_key = "enter"
        try:
            self.last_x = None if self.last_x is None else int(self.last_x)
            self.last_y = int(self.last_y)
        except (TypeError, ValueError):
            self.last_x, self.last_y = None, WINDOW_DEFAULT_Y

    def save_settings(self):
        try:
            data = {
                "app_name": self.app_name,
                "warning_limit": self.warning_limit,
                "alpha_val": self.alpha_val,
                "current_theme": self.current_theme,
                "last_x": self.root.winfo_x(),
                "last_y": self.root.winfo_y(),
                "sound_enabled": self.sound_enabled,
                "trigger_key": self.trigger_key,
            }
            with open(self.settings_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            logging.warning(f"Settings could not be saved: {e}")

    def apply_initial_position(self):
        if self.last_x is not None and not self._is_on_screen(self.last_x, self.last_y):
            # Kayıtlı konum artık ekranda değil (ör. ikinci monitör çıkarıldı)
            self.last_x, self.last_y = None, WINDOW_DEFAULT_Y
        if self.last_x is None:
            screen_width = self.root.winfo_screenwidth()
            x = (screen_width // 2) - (WINDOW_WIDTH // 2)
            y = WINDOW_DEFAULT_Y
        else:
            x, y = self.last_x, self.last_y
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{x}+{y}")

    @staticmethod
    def _is_on_screen(x, y):
        """Pencerenin tutma yerinin tüm monitörleri kapsayan alanda olup olmadığını kontrol eder."""
        try:
            left = win32api.GetSystemMetrics(76)    # SM_XVIRTUALSCREEN
            top = win32api.GetSystemMetrics(77)     # SM_YVIRTUALSCREEN
            width = win32api.GetSystemMetrics(78)   # SM_CXVIRTUALSCREEN
            height = win32api.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
        except Exception:
            return True
        return (left - WINDOW_WIDTH + 40 <= x <= left + width - 40
                and top <= y <= top + height - 40)

    @staticmethod
    def _window_alive(win):
        return win is not None and win.winfo_exists()

    def center_window(self, win, width, height):
        win.withdraw()
        if win != self.root:
            win.transient(self.root)
        win.update_idletasks()
        screen_width = win.winfo_screenwidth()
        screen_height = win.winfo_screenheight()
        x = (screen_width // 2) - (width // 2)
        y = (screen_height // 2) - (height // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.attributes("-topmost", True)
        win.deiconify()

    # -----------------------------------------------------------------------
    # Stiller
    # -----------------------------------------------------------------------
    def setup_styles(self):
        self.style = ttk.Style()
        self.style.theme_use("default")
        self.style.configure(
            "TCombobox",
            fieldbackground="white",
            foreground="black",
            background="#ccc",
        )
        self.style.configure(
            "TProgressbar",
            thickness=PROGRESS_BAR_THICKNESS,
            borderwidth=0,
        )
        theme = self.themes[self.current_theme]
        self.style.configure(
            "Treeview",
            background=theme["tree_bg"],
            foreground=theme["tree_fg"],
            fieldbackground=theme["tree_bg"],
            borderwidth=0,
            rowheight=25,
            font=("Segoe UI", 9),
        )
        self.style.map("Treeview", background=[("selected", theme["tree_sel"])])
        self.style.configure(
            "Treeview.Heading",
            background=theme["btn"],
            foreground=theme["fg"],
            font=("Segoe UI", 9, "bold"),
        )
        self.style.configure(
            "TNotebook",
            background=theme["bg"],
            borderwidth=0,
            tabmargins=[0, 0, 0, 0],
        )
        self.style.configure(
            "TNotebook.Tab",
            background=theme["btn"],
            foreground=theme["fg"],
            padding=[14, 6],
            font=("Segoe UI", 9, "bold"),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", theme["bg"])],
            foreground=[("selected", "#00cc44")],
        )
        self.update_bar_styles()

    def update_bar_styles(self):
        theme = self.themes[self.current_theme]
        self.style.configure(
            "green.Horizontal.TProgressbar",
            background="#00FF00",
            troughcolor=theme["bar_trough"],
        )
        self.style.configure(
            "yellow.Horizontal.TProgressbar",
            background="#FFFF00",
            troughcolor=theme["bar_trough"],
        )
        self.style.configure(
            "red.Horizontal.TProgressbar",
            background="#FF0000",
            troughcolor=theme["bar_trough"],
        )

    # -----------------------------------------------------------------------
    # Arayüz
    # -----------------------------------------------------------------------
    def build_ui(self):
        theme = self.themes[self.current_theme]
        self.main_frame = tk.Frame(
            self.root,
            bg=theme["bg"],
            highlightbackground="#444",
            highlightthickness=1,
        )
        self.main_frame.pack(fill="both", expand=True)

        self._build_title_bar()
        self._build_counter_area()
        self._build_buttons()
        self._build_stats_bar()

    def _build_title_bar(self):
        theme = self.themes[self.current_theme]
        self.title_bar = tk.Frame(self.main_frame, bg=theme["btn"], height=28)
        self.title_bar.pack(fill="x")

        self.lbl_title = tk.Label(
            self.title_bar,
            text=self.app_name,
            font=("Segoe UI", 8, "bold"),
            bg=theme["btn"],
            fg="#aaa",
        )
        self.lbl_title.pack(side="left", padx=10)

        tk.Button(
            self.title_bar,
            text="✕",
            bg=theme["btn"],
            fg=theme["fg"],
            bd=0,
            command=self.confirm_exit,
            font=("Arial", 10, "bold"),
            activebackground="#ff4444",
        ).pack(side="right", padx=5)

        self.drag_handle = tk.Label(
            self.title_bar,
            text="⠿",
            bg=theme["btn"],
            fg="#888",
            font=("Arial", 12),
            cursor="fleur",
        )
        self.drag_handle.pack(side="right", padx=2)
        self.drag_handle.bind("<Button-1>", self.start_move)
        self.drag_handle.bind("<B1-Motion>", self.do_move)
        self.drag_handle.bind("<ButtonRelease-1>", self.end_move)

    def _build_counter_area(self):
        theme = self.themes[self.current_theme]

        self.lbl_counter = tk.Label(
            self.main_frame,
            text="ENTER",
            font=("Consolas", 26, "bold"),
            bg=theme["bg"],
            fg="#00FF00",
        )
        self.lbl_counter.pack(pady=(12, 0))

        self.progress = ttk.Progressbar(
            self.main_frame,
            orient="horizontal",
            length=PROGRESS_BAR_LENGTH,
            mode="determinate",
            maximum=self.warning_limit,
            style="green.Horizontal.TProgressbar",
        )
        self.progress.pack(pady=4)

        self.lbl_target = tk.Label(
            self.main_frame,
            text="Başlamak için bir pencerede Enter'a basın",
            font=("Segoe UI", 7),
            bg=theme["bg"],
            fg="#ffaa00",
        )
        self.lbl_target.pack()

    def _build_buttons(self):
        theme = self.themes[self.current_theme]
        self.btn_frame = tk.Frame(self.main_frame, bg=theme["bg"])
        self.btn_frame.pack(pady=8)

        btn_opts = {
            "font": ("Segoe UI", 9),
            "bg": theme["btn"],
            "fg": theme["fg"],
            "bd": 0,
            "padx": 10,
            "cursor": "hand2",
        }

        tk.Button(
            self.btn_frame, text="☕ Mola", **btn_opts,
            command=self.open_break_window,
        ).pack(side="left", padx=2)

        tk.Button(
            self.btn_frame, text="📊 Log", **btn_opts,
            command=self.show_afk_log_window,
        ).pack(side="left", padx=2)

        tk.Button(
            self.btn_frame, text="⚙️", **btn_opts,
            command=self.open_settings_window,
        ).pack(side="left", padx=2)

        self.btn_pause = tk.Button(
            self.btn_frame, text="▶", **btn_opts,
            command=self.toggle_running,
        )
        self.btn_pause.pack(side="left", padx=2)

        tk.Button(
            self.btn_frame, text="🔄", **btn_opts,
            command=self.reset_target_window,
        ).pack(side="left", padx=2)

    def _build_stats_bar(self):
        theme = self.themes[self.current_theme]
        self.stats_bar = tk.Frame(self.main_frame, bg=theme["bg"])
        self.stats_bar.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_stats = tk.Label(
            self.stats_bar,
            text="Enter: 0  |  AFK bugün: 0",
            font=("Segoe UI", 7),
            bg=theme["bg"],
            fg="#666",
        )
        self.lbl_stats.pack()

    # -----------------------------------------------------------------------
    # Olaylar
    # -----------------------------------------------------------------------
    def _poll_queue(self):
        while not self._event_queue.empty():
            try:
                event, *args = self._event_queue.get_nowait()
                if event == "trigger":
                    self._process_trigger(*args)
                # Uyarı pencereleri ayrı bir çağrıda açılır; böylece pencere
                # açıkken kuyruk (tuş basışları) işlenmeye devam eder.
                elif event == "show_warning":
                    self.root.after(0, lambda a=args: messagebox.showwarning(*a))
                elif event == "show_info":
                    self.root.after(0, lambda a=args: messagebox.showinfo(*a))
            except Exception as e:
                logging.warning(f"Queue poll error: {e}")
        self.root.after(QUEUE_POLL_INTERVAL_MS, self._poll_queue)

    # -----------------------------------------------------------------------
    # Sayaç mantığı
    # -----------------------------------------------------------------------
    def handle_enter(self, event):
        # Bu fonksiyon keyboard kütüphanesinin kendi thread'inde çalışır.
        # Tkinter thread-safe olmadığı için burada arayüze dokunulmaz;
        # basış anındaki pencere alınıp ana thread'e iletilir.
        hwnd, title = get_active_window()
        self._event_queue.put(("trigger", hwnd, title))

    def _process_trigger(self, hwnd, title):
        if hwnd is None:
            return

        # Kilitli pencere kapatılmışsa kilidi kaldır; sonraki basış yeni pencereye kilitlenir.
        if self.target_hwnd is not None and not win32gui.IsWindow(self.target_hwnd):
            self._log_pending_afk()
            self.target_hwnd = None
            self.target_window = None
            self.is_running = False

        if not self.is_running and self.target_hwnd is None:
            self.target_hwnd = hwnd
            self.target_window = title
            self.is_running = True
            self._show_target_label()
            self.btn_pause.config(text="⏸")
            self.update_ui_state()
            return

        # Başlık değişse bile (sekme, kaydedilmemiş dosya vb.) aynı pencere sayılır.
        if hwnd == self.target_hwnd and self.is_running:
            self.target_window = title
            if self.counter >= self.warning_limit:
                self.log_to_file(self.counter)
            self.counter = 0
            self.enter_count += 1
            self.update_ui_state()
            self.update_stats()

    def _log_pending_afk(self):
        """Limiti aşmış bir AFK süresi varsa kaybolmadan günlüğe yazar ve sayacı sıfırlar."""
        if self.target_hwnd is not None and self.counter >= self.warning_limit:
            self.log_to_file(self.counter)
            self.counter = 0

    def _show_target_label(self):
        self.lbl_target.config(text=f"Kilitli: {shorten(self.target_window or '')}", fg="#888")

    def update_clock(self):
        self._check_break()
        if self.is_running and not self.break_active:
            self.counter += 1
            self.update_ui_state()
            if self.counter >= self.warning_limit:
                if self.sound_enabled:
                    try:
                        self._beep_queue.put_nowait(True)
                    except queue.Full:
                        pass  # Önceki bip hâlâ çalıyor
                if self.counter == self.warning_limit:
                    self._event_queue.put((
                        "show_warning",
                        "AFK!",
                        "Masanızdan biraz uzaklaşmış gibi görünüyorsunuz!",
                    ))
        self.update_title_bar()
        self.root.after(CLOCK_TICK_INTERVAL_MS, self.update_clock)

    def _beep_worker(self):
        while True:
            self._beep_queue.get()
            try:
                winsound.Beep(WARNING_BEEP_FREQ, WARNING_BEEP_DURATION)
            except RuntimeError as e:
                logging.warning(f"Beep failed: {e}")

    def update_ui_state(self):
        if not self.is_running and self.target_hwnd is None:
            self.lbl_counter.config(text="ENTER")
            return

        self.lbl_counter.config(text=str(self.counter))
        self.progress["maximum"] = self.warning_limit
        self.progress["value"] = min(self.counter, self.warning_limit)

        ratio = self.counter / self.warning_limit
        if ratio < 0.5:
            color = "#00FF00"
            bar_style = "green.Horizontal.TProgressbar"
        elif ratio < 0.8:
            color = "#FFFF00"
            bar_style = "yellow.Horizontal.TProgressbar"
        else:
            color = "#FF0000"
            bar_style = "red.Horizontal.TProgressbar"

        self.lbl_counter.config(fg=color)
        self.progress.config(style=bar_style)

    def update_title_bar(self):
        if self.break_active and self.break_end_time:
            remaining = self.break_end_time - datetime.now()
            if remaining.total_seconds() > 0:
                total_secs = int(remaining.total_seconds())
                hours = total_secs // 3600
                minutes = (total_secs % 3600) // 60
                seconds = total_secs % 60
                self.lbl_title.config(text=f"☕ {hours:02d}:{minutes:02d}:{seconds:02d}")
            else:
                self.lbl_title.config(text=self.app_name)
        elif self.break_start_time and not self.break_active:
            remaining = self.break_start_time - datetime.now()
            if remaining.total_seconds() > 0:
                total_secs = int(remaining.total_seconds())
                hours = total_secs // 3600
                minutes = (total_secs % 3600) // 60
                seconds = total_secs % 60
                self.lbl_title.config(text=f"⏰ {hours:02d}:{minutes:02d}:{seconds:02d}")
            else:
                self.lbl_title.config(text=self.app_name)
        else:
            self.lbl_title.config(text=self.app_name)

    def update_stats(self):
        today_afk_count = self._count_today_afk()
        self.lbl_stats.config(
            text=f"Enter: {self.enter_count}  |  AFK bugün: {today_afk_count}"
        )

    def _count_today_afk(self) -> int:
        today = datetime.now().strftime("%d.%m.%Y")
        if self._today_cache is not None and self._today_cache[0] == today:
            return self._today_cache[1]
        count = self._count_afk_in_file(today)
        self._today_cache = (today, count)
        return count

    def _count_afk_in_file(self, today) -> int:
        count = 0
        if not os.path.exists(self.log_file):
            return 0
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                for line in f:
                    # En fazla 3 kez bölünür: pencere başlığında "|" olsa da kayıt bozulmaz.
                    parts = line.strip().split("|", 3)
                    if len(parts) == 4 and parts[0] == today:
                        count += 1
        except Exception as e:
            logging.warning(f"Could not count today's AFK records: {e}")
        return count

    def log_to_file(self, seconds):
        now = datetime.now()
        date_str = now.strftime("%d.%m.%Y")
        time_str = now.strftime("%H:%M:%S")
        # Başlıktaki satır sonları kayıt formatını bozmasın
        window_title = (self.target_window or "").replace("\r", " ").replace("\n", " ")
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(f"{date_str}|{time_str}|{seconds}|{window_title}\n")
            if self._today_cache is not None and self._today_cache[0] == date_str:
                self._today_cache = (date_str, self._today_cache[1] + 1)
        except Exception as e:
            logging.warning(f"Could not write to log file: {e}")
        self.update_stats()

    def _check_break(self):
        # Eskiden ayrı bir thread'de çalışıyordu; artık her saniye ana thread'de
        # kontrol ediliyor, böylece mola durumu iki thread arasında çakışmıyor.
        now = datetime.now()
        # Mola başlangıç zamanı geldiyse molayı başlat
        if self.break_start_time and now >= self.break_start_time and not self.break_active:
            self._log_pending_afk()
            self.break_active = True
            self.session_break_count += 1
            self.break_end_time = now + timedelta(minutes=self.break_duration_minutes)
            self._event_queue.put(("show_info", "Mola", "Vakit geldi, keyifli bir mola dilerim!"))

        if self.break_active and self.break_end_time and now >= self.break_end_time:
            self.break_active = False
            self.break_start_time = None
            self.counter = 0  # Moladan dönüş AFK sayılmasın
            self.update_ui_state()
            self._event_queue.put(("show_info", "Mola", "Mola süreniz doldu, tekrar hoş geldiniz!"))

    # -----------------------------------------------------------------------
    # Pencere kontrolleri
    # -----------------------------------------------------------------------
    def confirm_exit(self):
        if messagebox.askyesno(
            "Çıkış",
            "Uygulamayı kapatmak ve bizden ayrılmak istediğinize emin misiniz? Sizi tekrar görmek isteriz!",
        ):
            self._log_pending_afk()
            self.save_settings()
            self.root.destroy()

    def toggle_running(self):
        if self.target_hwnd is not None:
            if self.is_running:
                self._log_pending_afk()
            self.is_running = not self.is_running
            self.btn_pause.config(text="▶" if not self.is_running else "⏸")
            self.update_ui_state()

    def reset_target_window(self):
        self._log_pending_afk()
        self.target_hwnd = None
        self.target_window = None
        self.is_running = False
        self.counter = 0
        self.enter_count = 0
        self.btn_pause.config(text="▶")
        self.lbl_target.config(
            text="Başlamak için bir pencerede Enter'a basın",
            fg="#ffaa00",
        )
        self.update_ui_state()
        self.update_stats()

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self.apply_theme_to_all()

    def apply_theme_to_all(self):
        # Açık günlük/mola pencereleri eski temada kalmasın: kapatılıp yeniden açılır
        reopen_log = self._window_alive(self.log_win)
        reopen_break = self._window_alive(self.mola_win)
        for win in (self.log_win, self.mola_win):
            if self._window_alive(win):
                win.destroy()

        self.main_frame.destroy()
        self.setup_styles()
        self.build_ui()
        if reopen_log:
            self.show_afk_log_window()
        if reopen_break:
            self.open_break_window()

        self.update_ui_state()
        self.update_stats()
        if self.target_hwnd is not None:
            self._show_target_label()
            self.btn_pause.config(text="⏸" if self.is_running else "▶")

    def start_move(self, event):
        self._drag_start_x = event.x
        self._drag_start_y = event.y

    def do_move(self, event):
        x = self.root.winfo_x() + (event.x - self._drag_start_x)
        y = self.root.winfo_y() + (event.y - self._drag_start_y)
        self.root.geometry(f"+{x}+{y}")

    def end_move(self, event):
        # Konum, sürükleme bitince bir kez kaydedilir (her fare hareketinde değil)
        self.save_settings()

    # -----------------------------------------------------------------------
    # Ayarlar penceresi
    # -----------------------------------------------------------------------
    def open_settings_window(self):
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return

        self.settings_win = tk.Toplevel(self.root)
        self.settings_win.title("Ayarlar")
        self.center_window(self.settings_win, 320, 740)
        theme = self.themes[self.current_theme]
        self.settings_win.configure(bg=theme["bg"])

        self._build_settings_name_group(theme)
        self._build_settings_tracking_group(theme)
        self._build_settings_appearance_group(theme)
        self._build_settings_sound_group(theme)
        self._build_settings_key_group(theme)

    def _build_settings_name_group(self, theme):
        group = tk.LabelFrame(
            self.settings_win,
            text=" Uygulama Kimliği ",
            bg=theme["bg"], fg="#28a745",
            font=("Segoe UI", 9, "bold"),
            padx=10, pady=10,
        )
        group.pack(fill="x", padx=15, pady=15)

        name_entry = tk.Entry(
            group,
            justify="center",
            font=("Segoe UI", 10),
            bg=theme["btn"],
            fg=theme["fg"],
            bd=0,
            insertbackground=theme["fg"],
        )
        name_entry.insert(0, self.app_name)
        name_entry.pack(pady=10, fill="x", ipady=3)

        def save_name():
            new_name = name_entry.get()
            if len(new_name) > 15:
                messagebox.showwarning("Hata", "Maksimum 15 karakter!")
                return
            if not new_name.strip():
                messagebox.showwarning("Hata", "İsim boş olamaz!")
                return
            self.app_name = new_name
            self.lbl_title.config(text=new_name)
            self.root.title(new_name)
            self.save_settings()
            self.settings_win.destroy()

        tk.Button(
            group,
            text="İsmi Kaydet",
            command=save_name,
            bg=theme["btn"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
            bd=1, relief="solid", pady=5, cursor="hand2",
        ).pack(fill="x")

    def _build_settings_tracking_group(self, theme):
        group = tk.LabelFrame(
            self.settings_win,
            text=" Takip Ayarları ",
            bg=theme["bg"], fg="#28a745",
            font=("Segoe UI", 9, "bold"),
            padx=10, pady=10,
        )
        group.pack(fill="x", padx=15, pady=5)

        tk.Label(
            group,
            text="Uyarı Limiti (Saniye)",
            bg=theme["bg"], fg="#888",
            font=("Segoe UI", 8),
        ).pack(pady=(0, 20))

        limit_label = tk.Label(
            group,
            text=str(self.warning_limit),
            bg=theme["bg"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
        )
        limit_label.place(relx=0.5, y=32, anchor="center")

        def update_limit_label(value):
            val = int(float(value))
            limit_label.config(text=str(val))
            position = (val - 10) / (120 - 10)
            limit_label.place(relx=0.07 + (position * 0.86), y=32, anchor="center")

        limit_slider = tk.Scale(
            group,
            from_=10, to=120,
            orient="horizontal",
            command=update_limit_label,
            bg=theme["bg"], fg=theme["fg"],
            highlightthickness=0, showvalue=0,
        )
        limit_slider.set(self.warning_limit)
        limit_slider.pack(fill="x", pady=(5, 10))

        def save_limit():
            self.warning_limit = int(limit_slider.get())
            self.progress.config(maximum=self.warning_limit)
            self.save_settings()
            self.settings_win.destroy()

        tk.Button(
            group,
            text="Limiti Uygula",
            command=save_limit,
            bg=theme["btn"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
            bd=1, relief="solid", pady=5, cursor="hand2",
        ).pack(fill="x")

    def _build_settings_appearance_group(self, theme):
        group = tk.LabelFrame(
            self.settings_win,
            text=" Görünüm ",
            bg=theme["bg"], fg="#28a745",
            font=("Segoe UI", 9, "bold"),
            padx=10, pady=10,
        )
        group.pack(fill="x", padx=15, pady=15)

        tk.Label(
            group,
            text="Pencere Saydamlığı",
            bg=theme["bg"], fg="#888",
            font=("Segoe UI", 8),
        ).pack(pady=(0, 20))

        alpha_label = tk.Label(
            group,
            text=f"{self.alpha_val:.2f}",
            bg=theme["bg"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
        )
        alpha_label.place(relx=0.5, y=32, anchor="center")

        def update_alpha(value):
            val = float(value)
            self.alpha_val = val
            self.root.attributes("-alpha", val)
            alpha_label.config(text=f"{val:.2f}")
            position = (val - 0.3) / (1.0 - 0.3)
            alpha_label.place(relx=0.07 + (position * 0.86), y=32, anchor="center")

        alpha_slider = tk.Scale(
            group,
            from_=0.3, to=1.0,
            resolution=0.05,
            orient="horizontal",
            command=update_alpha,
            bg=theme["bg"], fg=theme["fg"],
            highlightthickness=0, showvalue=0,
        )
        alpha_slider.set(self.alpha_val)
        alpha_slider.pack(fill="x", pady=(5, 15))

        def apply_theme():
            self.toggle_theme()
            self.save_settings()
            self.settings_win.destroy()

        tk.Button(
            group,
            text="🌍 Tema Değiştir",
            command=apply_theme,
            bg=theme["btn"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
            bd=1, relief="solid", pady=8, cursor="hand2",
        ).pack(fill="x")

    def _build_settings_sound_group(self, theme):
        group = tk.LabelFrame(
            self.settings_win,
            text=" Ses Ayarları ",
            bg=theme["bg"], fg="#28a745",
            font=("Segoe UI", 9, "bold"),
            padx=10, pady=10,
        )
        group.pack(fill="x", padx=15, pady=5)

        sound_label = "🔔 Ses Açık" if self.sound_enabled else "🔕 Ses Kapalı"
        self.btn_sound_toggle = tk.Button(
            group,
            text=sound_label,
            command=self.toggle_sound,
            bg=theme["btn"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
            bd=1, relief="solid", pady=8, cursor="hand2",
        )
        self.btn_sound_toggle.pack(fill="x")

    def toggle_sound(self):
        self.sound_enabled = not self.sound_enabled
        label = "🔔 Ses Açık" if self.sound_enabled else "🔕 Ses Kapalı"
        if hasattr(self, "btn_sound_toggle") and self.btn_sound_toggle.winfo_exists():
            self.btn_sound_toggle.config(text=label)
        self.save_settings()

    def _build_settings_key_group(self, theme):
        group = tk.LabelFrame(
            self.settings_win,
            text=" Tetik Tuş ",
            bg=theme["bg"], fg="#28a745",
            font=("Segoe UI", 9, "bold"),
            padx=10, pady=10,
        )
        group.pack(fill="x", padx=15, pady=5)

        info_row = tk.Frame(group, bg=theme["bg"])
        info_row.pack(fill="x", pady=(0, 8))

        tk.Label(
            info_row, text="Mevcut tuş:",
            font=("Segoe UI", 8), bg=theme["bg"], fg="#888",
        ).pack(side="left")

        self.lbl_current_key = tk.Label(
            info_row,
            text=self.trigger_key.upper(),
            font=("Consolas", 10, "bold"),
            bg=theme["btn"], fg="#00cc44",
            padx=8, pady=2,
        )
        self.lbl_current_key.pack(side="left", padx=(6, 0))

        self.btn_listen_key = tk.Button(
            group,
            text="🎹 Tuşu Dinle",
            command=self._start_key_listen,
            bg=theme["btn"], fg=theme["fg"],
            font=("Segoe UI", 9, "bold"),
            bd=1, relief="solid", pady=6, cursor="hand2",
        )
        self.btn_listen_key.pack(fill="x")

        self.lbl_key_hint = tk.Label(
            group,
            text="Butona bas, ardından istediğin tuşa bas.",
            font=("Segoe UI", 7),
            bg=theme["bg"], fg="#555",
        )
        self.lbl_key_hint.pack(pady=(4, 0))

    def _start_key_listen(self):
        self.btn_listen_key.config(text="⌨️ Bekleniyor...", bg="#1a4d1a")
        self.lbl_key_hint.config(text="Şimdi bir tuşa bas...", fg="#ffbb00")
        self.settings_win.after(100, self._capture_next_key)

    def _capture_next_key(self):
        captured = []

        def on_key(event):
            if event.name not in ("shift", "ctrl", "alt", "windows", "caps lock"):
                captured.append(event.name)
                return False

        hook = keyboard.on_press(on_key)

        def poll():
            if captured:
                keyboard.unhook(hook)
                new_key = captured[0]
                self._apply_trigger_key(new_key)
            elif self.btn_listen_key.winfo_exists():
                self.settings_win.after(100, poll)

        self.settings_win.after(100, poll)

    def _apply_trigger_key(self, new_key):
        keyboard.unhook(self._key_hook)
        self.trigger_key = new_key
        self._key_hook = keyboard.on_press_key(self.trigger_key, self.handle_enter)
        self.save_settings()
        if hasattr(self, "lbl_current_key") and self.lbl_current_key.winfo_exists():
            self.lbl_current_key.config(text=new_key.upper())
        if hasattr(self, "btn_listen_key") and self.btn_listen_key.winfo_exists():
            theme = self.themes[self.current_theme]
            self.btn_listen_key.config(text="🎹 Tuşu Dinle", bg=theme["btn"])
        if hasattr(self, "lbl_key_hint") and self.lbl_key_hint.winfo_exists():
            self.lbl_key_hint.config(text=f"✓ Kaydedildi: {new_key.upper()}", fg="#00cc44")

    # -----------------------------------------------------------------------
    # AFK günlüğü
    # -----------------------------------------------------------------------
    def _read_all_log_records(self):
        """Log dosyasını okuyup parse edilmiş satırları döndürür."""
        records = []
        if not os.path.exists(self.log_file):
            return records
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split("|", 3)
                    if len(parts) == 4:
                        records.append(parts)
        except Exception as e:
            logging.warning(f"Could not read log file: {e}")
        return records

    def show_afk_log_window(self):
        if self.log_win is not None and self.log_win.winfo_exists():
            self.log_win.lift()
            return

        self.log_win = tk.Toplevel(self.root)
        self.log_win.title("Günlük")
        self.center_window(self.log_win, 700, 560)
        theme = self.themes[self.current_theme]
        self.log_win.configure(bg=theme["bg"])

        notebook = ttk.Notebook(self.log_win)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        # ---------------- Detay sekmesi ----------------
        tab_detail = tk.Frame(notebook, bg=theme["bg"])
        notebook.add(tab_detail, text="  📋 Detay  ")

        filter_frame = tk.Frame(tab_detail, bg=theme["bg"], pady=10)
        filter_frame.pack(fill="x")

        today = datetime.now()
        day_var = tk.StringVar(value=today.strftime("%d"))
        month_var = tk.StringVar(value=today.strftime("%m"))
        year_var = tk.StringVar(value=today.strftime("%Y"))

        # Özet satırı
        summary_frame = tk.Frame(tab_detail, bg=theme["bg"])
        summary_frame.pack(fill="x", padx=10, pady=(0, 4))
        lbl_summary = tk.Label(
            summary_frame,
            text="0 kayıt  |  Toplam: 0 dk AFK",
            font=("Segoe UI", 8),
            bg=theme["bg"], fg="#666",
        )
        lbl_summary.pack(side="left")

        tree_frame = tk.Frame(tab_detail, bg=theme["bg"], padx=10, pady=2)
        tree_frame.pack(fill="both", expand=True)

        columns = ("tarih", "saat", "sure", "pencere")
        detail_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=11)
        detail_tree.heading("tarih", text="TARİH")
        detail_tree.heading("saat", text="SAAT")
        detail_tree.heading("sure", text="SÜRE(sn)")
        detail_tree.heading("pencere", text="AFK KALINAN PENCERE")
        detail_tree.column("tarih", width=90, anchor="center")
        detail_tree.column("saat", width=70, anchor="center")
        detail_tree.column("sure", width=70, anchor="center")
        detail_tree.column("pencere", width=380, anchor="center")
        detail_tree.tag_configure("alt_row", background=theme["tree_alt"])

        detail_scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=detail_tree.yview)
        detail_tree.configure(yscrollcommand=detail_scrollbar.set)
        detail_tree.pack(side="left", fill="both", expand=True)
        detail_scrollbar.pack(side="right", fill="y")

        def refresh_detail(*args):
            for item in detail_tree.get_children():
                detail_tree.delete(item)
            record_count = 0
            total_seconds = 0
            for parts in self._read_all_log_records():
                record_day, record_month, record_year = parts[0].split(".")
                day_match = not day_var.get() or day_var.get() == record_day
                month_match = not month_var.get() or month_var.get() == record_month
                year_match = not year_var.get() or year_var.get() == record_year
                if day_match and month_match and year_match:
                    tag = "alt_row" if record_count % 2 == 1 else ""
                    detail_tree.insert("", "end", values=parts, tags=(tag,))
                    record_count += 1
                    try:
                        total_seconds += int(parts[2])
                    except ValueError:
                        pass
            total_minutes = total_seconds // 60
            lbl_summary.config(
                text=f"{record_count} kayıt  |  Toplam: {total_minutes} dk {total_seconds % 60} sn AFK"
            )

        combo_opts = {"state": "readonly", "width": 6, "font": ("Segoe UI", 9)}
        ttk.Combobox(
            filter_frame, textvariable=day_var,
            values=[str(i).zfill(2) for i in range(1, 32)], **combo_opts,
        ).pack(side="left", padx=(10, 2))
        ttk.Combobox(
            filter_frame, textvariable=month_var,
            values=[str(i).zfill(2) for i in range(1, 13)], **combo_opts,
        ).pack(side="left", padx=2)
        # Yıl listesi: günlükteki yıllar + içinde bulunulan yıl
        years = {today.strftime("%Y")}
        for parts in self._read_all_log_records():
            date_parts = parts[0].split(".")
            if len(date_parts) == 3:
                years.add(date_parts[2])
        ttk.Combobox(
            filter_frame, textvariable=year_var,
            values=sorted(years), **combo_opts,
        ).pack(side="left", padx=2)

        def show_all():
            day_var.set("")
            month_var.set("")
            year_var.set("")

        tk.Button(
            filter_frame, text="Hepsini Göster",
            command=show_all,
            bg="#444", fg="white",
            font=("Segoe UI", 8, "bold"),
            bd=0, padx=10,
        ).pack(side="left", padx=10)

        for var in (day_var, month_var, year_var):
            var.trace_add("write", refresh_detail)

        refresh_detail()

        def clear_log():
            if messagebox.askyesno(
                "Kayıtları Temizle",
                "Geçmiş kayıtlarınızı tamamen silmek istediğinizden emin misiniz?",
            ):
                if os.path.exists(self.log_file):
                    try:
                        os.remove(self.log_file)
                    except Exception as e:
                        logging.warning(f"Could not remove log file: {e}")
                self._today_cache = None
                self.update_stats()
                refresh_detail()
                refresh_summary()
                messagebox.showinfo("Bilgi", "Kayıt geçmişiniz tertemiz edildi.")

        def export_csv():
            import csv
            from tkinter import filedialog
            rows = [detail_tree.item(row_id, "values") for row_id in detail_tree.get_children()]
            if not rows:
                messagebox.showinfo("Dışa Aktar", "Dışa aktarılacak kayıt yok.")
                return
            file_path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV Dosyası", "*.csv")],
                initialfile=f"afk_kayitlari_{datetime.now().strftime('%Y%m%d')}.csv",
                title="CSV Olarak Kaydet",
            )
            if not file_path:
                return
            try:
                with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Tarih", "Saat", "Süre (sn)", "Pencere"])
                    writer.writerows(rows)
                messagebox.showinfo("Dışa Aktar", f"{len(rows)} kayıt başarıyla aktarıldı.")
            except Exception as e:
                logging.warning(f"CSV export failed: {e}")
                messagebox.showerror("Hata", f"Dışa aktarma başarısız: {e}")

        btn_row = tk.Frame(tab_detail, bg=theme["bg"])
        btn_row.pack(fill="x", padx=10, pady=8)

        tk.Button(
            btn_row, text="🗑️ Günlüğü Temizle",
            command=clear_log,
            bg="#770000", fg="white",
            font=("Segoe UI", 9, "bold"),
            bd=0, pady=7,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        tk.Button(
            btn_row, text="📤 CSV'ye Aktar",
            command=export_csv,
            bg="#1a4d6e", fg="white",
            font=("Segoe UI", 9, "bold"),
            bd=0, pady=7,
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        # ---------------- Günlük özet sekmesi ----------------
        tab_summary = tk.Frame(notebook, bg=theme["bg"])
        notebook.add(tab_summary, text="  📊 Günlük Özet  ")

        summary_tree_frame = tk.Frame(tab_summary, bg=theme["bg"], padx=10, pady=10)
        summary_tree_frame.pack(fill="both", expand=True)

        sum_cols = ("tarih", "afk_sayisi", "toplam_dk", "en_uzun_sn")
        summary_tree = ttk.Treeview(
            summary_tree_frame, columns=sum_cols, show="headings", height=14,
        )
        summary_tree.heading("tarih", text="TARİH")
        summary_tree.heading("afk_sayisi", text="AFK SAYISI")
        summary_tree.heading("toplam_dk", text="TOPLAM AFK")
        summary_tree.heading("en_uzun_sn", text="EN UZUN (sn)")
        summary_tree.column("tarih", width=120, anchor="center")
        summary_tree.column("afk_sayisi", width=100, anchor="center")
        summary_tree.column("toplam_dk", width=130, anchor="center")
        summary_tree.column("en_uzun_sn", width=120, anchor="center")
        summary_tree.tag_configure("alt_row", background=theme["tree_alt"])
        summary_tree.tag_configure("today_row", background=theme["today_bg"], foreground=theme["today_fg"])

        sum_scrollbar = ttk.Scrollbar(
            summary_tree_frame, orient="vertical", command=summary_tree.yview,
        )
        summary_tree.configure(yscrollcommand=sum_scrollbar.set)
        summary_tree.pack(side="left", fill="both", expand=True)
        sum_scrollbar.pack(side="right", fill="y")

        def refresh_summary(*args):
            for item in summary_tree.get_children():
                summary_tree.delete(item)

            daily = {}
            for parts in self._read_all_log_records():
                date_key = parts[0]
                try:
                    secs = int(parts[2])
                except ValueError:
                    secs = 0
                if date_key not in daily:
                    daily[date_key] = {"count": 0, "total": 0, "max": 0}
                daily[date_key]["count"] += 1
                daily[date_key]["total"] += secs
                daily[date_key]["max"] = max(daily[date_key]["max"], secs)

            today_str = datetime.now().strftime("%d.%m.%Y")

            sorted_dates = sorted(daily.keys(), reverse=True,
                                  key=lambda d: datetime.strptime(d, "%d.%m.%Y"))
            for i, date_key in enumerate(sorted_dates):
                info = daily[date_key]
                total_min = info["total"] // 60
                total_sec = info["total"] % 60
                total_str = f"{total_min} dk {total_sec} sn"
                tag = "today_row" if date_key == today_str else ("alt_row" if i % 2 == 1 else "")
                summary_tree.insert("", "end", values=(
                    date_key,
                    info["count"],
                    total_str,
                    info["max"],
                ), tags=(tag,))

        refresh_summary()

        # Sekme değişince özeti yenile
        def on_tab_change(event):
            selected = notebook.index(notebook.select())
            if selected == 1:
                refresh_summary()

        notebook.bind("<<NotebookTabChanged>>", on_tab_change)

    # -----------------------------------------------------------------------
    # Mola
    # -----------------------------------------------------------------------
    def cancel_break(self):
        self.break_active = False
        self.break_start_time = None
        self.break_end_time = None
        if self.mola_win is not None and self.mola_win.winfo_exists():
            self.mola_win.destroy()
            self.open_break_window()

    def open_break_window(self):
        if self.mola_win is not None and self.mola_win.winfo_exists():
            self.mola_win.lift()
            return

        self.mola_win = tk.Toplevel(self.root)
        self.mola_win.title("Mola Yönetimi")
        self.center_window(self.mola_win, 250, 360)
        theme = self.themes[self.current_theme]
        self.mola_win.configure(bg=theme["bg"])

        # Başlık
        tk.Label(
            self.mola_win,
            text="☕ MOLA YÖNETİMİ",
            font=("Segoe UI", 10, "bold"),
            bg=theme["bg"], fg="#aaa",
        ).pack(pady=(14, 6))

        # Durum kartı
        status_frame = tk.Frame(
            self.mola_win,
            bg="#1a2e1a" if self.break_active else "#2e2a1a" if self.break_start_time else "#252525",
            padx=12, pady=10,
        )
        status_frame.pack(fill="x", padx=15, pady=(0, 10))

        if self.break_active and self.break_end_time:
            remaining = self.break_end_time - datetime.now()
            total_secs = max(0, int(remaining.total_seconds()))
            mm = total_secs // 60
            ss = total_secs % 60
            status_icon = "🟢"
            status_text = "Mola Aktif"
            status_detail = f"Kalan: {mm:02d}:{ss:02d}"
            status_color = "#00cc44"
        elif self.break_start_time:
            remaining = self.break_start_time - datetime.now()
            total_secs = max(0, int(remaining.total_seconds()))
            hh = total_secs // 3600
            mm = (total_secs % 3600) // 60
            ss = total_secs % 60
            planned_str = self.break_start_time.strftime("%H:%M")
            status_icon = "🟡"
            status_text = f"Planlandı — {planned_str}"
            status_detail = f"Başlamasına: {hh:02d}:{mm:02d}:{ss:02d}"
            status_color = "#ffbb00"
        else:
            status_icon = "⚪"
            status_text = "Mola Yok"
            status_detail = "Henüz mola planlanmadı"
            status_color = "#666"

        tk.Label(
            status_frame,
            text=f"{status_icon}  {status_text}",
            font=("Segoe UI", 9, "bold"),
            bg=status_frame["bg"], fg=status_color,
        ).pack(anchor="w")

        tk.Label(
            status_frame,
            text=status_detail,
            font=("Segoe UI", 8),
            bg=status_frame["bg"], fg="#999",
        ).pack(anchor="w", pady=(2, 0))

        if self.break_active or self.break_start_time:
            tk.Button(
                status_frame,
                text="✕ Molayı İptal Et",
                command=self.cancel_break,
                bg="#550000", fg="#ff6666",
                font=("Segoe UI", 8, "bold"),
                bd=0, pady=4, cursor="hand2",
            ).pack(fill="x", pady=(8, 0))

        # Ayraç
        tk.Frame(self.mola_win, bg="#333", height=1).pack(fill="x", padx=15, pady=(0, 8))

        # Yeni mola
        tk.Label(
            self.mola_win,
            text="Yeni Mola Kur",
            font=("Segoe UI", 8, "bold"),
            bg=theme["bg"], fg="#888",
        ).pack()

        time_frame = tk.Frame(self.mola_win, bg=theme["bg"])
        time_frame.pack(pady=8)

        hour_combo = ttk.Combobox(
            time_frame,
            values=[str(i).zfill(2) for i in range(24)],
            width=3, state="readonly",
            font=("Consolas", 12),
        )
        hour_combo.set(datetime.now().strftime("%H"))
        hour_combo.pack(side="left")

        tk.Label(
            time_frame, text=":",
            font=("Consolas", 14, "bold"),
            bg=theme["bg"], fg=theme["fg"],
        ).pack(side="left", padx=5)

        minute_combo = ttk.Combobox(
            time_frame,
            values=[str(i).zfill(2) for i in range(60)],
            width=3, state="readonly",
            font=("Consolas", 12),
        )
        minute_combo.set(datetime.now().strftime("%M"))
        minute_combo.pack(side="left")

        duration_frame = tk.Frame(self.mola_win, bg=theme["bg"])
        duration_frame.pack(pady=4)

        tk.Label(
            duration_frame, text="Süre (dk):",
            font=("Segoe UI", 8),
            bg=theme["bg"], fg=theme["fg"],
        ).pack(side="left", padx=(0, 6))

        duration_combo = ttk.Combobox(
            duration_frame,
            values=["5", "10", "15", "20", "30", "45", "60"],
            width=4, state="readonly",
            font=("Consolas", 10),
        )
        duration_combo.set(str(self.break_duration_minutes))
        duration_combo.pack(side="left")

        def schedule_break():
            selected_time = f"{hour_combo.get()}:{minute_combo.get()}"
            hour, minute = map(int, selected_time.split(":"))
            break_time = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
            if break_time < datetime.now():
                break_time += timedelta(days=1)
            self.break_start_time = break_time
            self.break_active = False
            self.break_end_time = None
            self.break_duration_minutes = int(duration_combo.get())
            messagebox.showinfo("Mola Planlandı", f"Mola {selected_time} için kuruldu ({self.break_duration_minutes} dk).")
            self.mola_win.destroy()

        tk.Button(
            self.mola_win, text="MOLAYI KUR",
            command=schedule_break,
            bg="#28a745", fg="white",
            font=("Segoe UI", 9, "bold"),
            bd=0, padx=20, pady=8, cursor="hand2",
        ).pack(pady=(6, 0))

        # Oturum bilgisi
        tk.Frame(self.mola_win, bg="#333", height=1).pack(fill="x", padx=15, pady=(10, 0))
        tk.Label(
            self.mola_win,
            text=f"Bu oturumda yapılan mola: {self.session_break_count}",
            font=("Segoe UI", 7),
            bg=theme["bg"], fg="#555",
        ).pack(pady=(5, 8))


def acquire_single_instance_lock():
    """Program zaten açıksa None döner. Dönen kilit, program açık kaldıkça saklanmalıdır."""
    mutex = win32event.CreateMutex(None, False, "mer4t-timer-tek-kopya")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return mutex


if __name__ == "__main__":
    _instance_lock = acquire_single_instance_lock()
    if _instance_lock is None:
        _root = tk.Tk()
        _root.withdraw()
        messagebox.showinfo("Sayaç", "Program zaten açık.")
        _root.destroy()
    else:
        app = UltimateAFKTracker()
