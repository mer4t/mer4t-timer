"""Ana pencere ve sayaç mantığı."""
import logging
import os
import queue
import threading
import time
import tkinter as tk
from dataclasses import replace
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

import keyboard
import winsound

from . import winutil
from .break_window import BreakWindowMixin
from .config import (
    CLOCK_TICK_INTERVAL_MS, FONT, ICON_PATH, LOG_FILENAME, PROGRESS_BAR_LENGTH,
    PROGRESS_BAR_THICKNESS, QUEUE_POLL_INTERVAL_MS, SETTINGS_FILENAME, THEMES,
    WARNING_BEEP_DURATION, WARNING_BEEP_FREQ, WINDOW_DEFAULT_Y, data_dir,
    legacy_dir,
)
from .focus_reader import FocusReader
from .log_window import LogWindowMixin
from .notifier import NotifierMixin
from .place import places_match
from .scaling import ScalingMixin, window_size
from .settings_window import SettingsWindowMixin
from .storage import AfkLog, Settings, prepare_data_dir
from .tray import TrayIcon
from .widgets import format_hms, shorten, window_alive

IDLE_HINT = "Başlamak için bir pencerede Enter'a basın"
BLOCKED_HINT = "⚠ Yönetici penceresi: tuşlar algılanamıyor (tıkla: yönetici olarak aç)"
SAVE_DELAY_MS = 400
SLEEP_GAP_SECONDS = 2  # Duvar saati bundan fazla ileri gittiyse bilgisayar uykudaydı


class AfkTimerApp(ScalingMixin, NotifierMixin, SettingsWindowMixin, LogWindowMixin, BreakWindowMixin):
    def __init__(self, data_path=None, tray=True):
        if data_path is None:
            # Normal açılış: AppData klasörü; eski sürümün dosyaları varsa oraya taşınır
            data_path = data_dir()
            prepare_data_dir(data_path, legacy_dir())
        else:
            prepare_data_dir(data_path)
        self.data_path = data_path
        self.settings_file = os.path.join(data_path, SETTINGS_FILENAME)
        self.settings = Settings.load(self.settings_file)
        self.afk_log = AfkLog(os.path.join(data_path, LOG_FILENAME))

        self.root = tk.Tk()
        self.root.title(self.settings.app_name)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", self.settings.alpha_val)
        try:
            self.root.iconbitmap(default=ICON_PATH)  # Alt pencereler de bu ikonu kullanır
        except tk.TclError:
            pass
        self.tray = None
        self._use_tray = tray
        # Ekran ölçeği: %100 = 1.0, %150 = 1.5 (piksel boyutları bununla çarpılır)
        self.dpi = self.root.winfo_fpixels("1i") / 96.0
        self._create_fonts()

        # Klavye thread'inden gelen olaylar ve uyarılar bu kuyrukla ana thread'e aktarılır
        self._event_queue = queue.Queue()

        self.mola_win = None
        self.log_win = None
        self.settings_win = None

        # Sayaç, saniye ekleyerek değil gerçek geçen süreyi ölçerek ilerler (bkz. counter)
        self._warned = False
        self.counter = 0
        self._input_blocked = False  # Ön plandaki yönetici penceresinin tuşları görülemiyor
        self.enter_count = 0
        self.is_running = False
        self.target_place = None     # Kilitlenilen yer: pencere + başlık + yazı kutusu
        self.break_active = False
        self.break_start_time = None
        self.break_end_time = None
        self.break_duration_minutes = 10
        self.session_break_count = 0
        self._save_timer = None
        self._restore_break_plan()

        # Bip sesi tek bir arka plan thread'inde çalınır (her saniye yeni thread açılmaz)
        self._beep_queue = queue.Queue(maxsize=1)
        threading.Thread(target=self._beep_worker, daemon=True).start()

        self.apply_initial_position()
        self.setup_styles()
        self.build_ui()
        self.update_stats()

        # Yazı kutusu bilgisi klavye thread'ini yavaşlatmamak için ayrı thread'de okunur
        self._focus_reader = FocusReader(lambda place: self._event_queue.put(("trigger", place)))
        self._key_hook = self._hook_trigger_key()
        self._pause_hotkey = self._hook_pause_hotkey()
        if tray:
            self.tray = TrayIcon(self.settings.app_name, ICON_PATH, self.toggle_visibility, self._tray_menu)
        self._poll_queue()
        self.update_clock()

    def run(self):
        self.root.mainloop()

    @property
    def counter(self):
        """Son sıfırlamadan bu yana geçen süre (saniye)."""
        return int(self._elapsed)

    @counter.setter
    def counter(self, value):
        self._elapsed = float(value)
        self._last_mono, self._last_wall = time.monotonic(), time.time()
        if value < self.settings.warning_limit:
            self._warned = False

    def _seconds_since_last_tick(self):
        """Gerçek geçen süre. Windows zamanlayıcısı tam 1 sn'de tetiklenmediği için
        saniye saymak saatte ~30 sn eksik sayıyordu."""
        now_mono, now_wall = time.monotonic(), time.time()
        mono_dt, wall_dt = now_mono - self._last_mono, now_wall - self._last_wall
        self._last_mono, self._last_wall = now_mono, now_wall
        # Uyku/hazırda bekleme sonrası: duvar saati daha çok ilerlediyse o süre de sayılır
        if wall_dt > mono_dt + SLEEP_GAP_SECONDS:
            return wall_dt
        return max(0.0, mono_dt)

    @property
    def target_hwnd(self):
        return self.target_place.hwnd if self.target_place else None

    @property
    def target_window(self):
        """Kilitli yerin başlığı (gösterim ve günlük için)."""
        return self.target_place.title if self.target_place else None

    @property
    def theme(self):
        return THEMES[self.settings.current_theme]

    def _hook_pause_hotkey(self):
        """Duraklat/devam kısayolu. Klavye thread'inde tetiklenir; iş ana thread'e iletilir."""
        try:
            return keyboard.add_hotkey(
                self.settings.pause_hotkey, lambda: self._event_queue.put(("toggle_pause",)),
            )
        except ValueError:
            logging.warning(f"Invalid pause hotkey {self.settings.pause_hotkey!r}")
            return None

    # -----------------------------------------------------------------------
    # Sistem tepsisi
    # -----------------------------------------------------------------------
    def _tray_menu(self):
        items = [("Gizle" if self.root.winfo_viewable() else "Göster", self.toggle_visibility)]
        if self.target_place is not None:
            items.append(("Duraklat" if self.is_running else "Devam et", self.toggle_running))
        items += [("Ayarlar", self._show_and(self.open_settings_window)), None,
                  ("Çıkış", self._show_and(self.confirm_exit))]
        return items

    def _show_and(self, action):
        def run():
            self.show_window()
            action()
        return run

    def hide_to_tray(self):
        if self.tray is not None:
            self.root.withdraw()  # Sayaç arka planda çalışmaya devam eder

    def show_window(self):
        self.root.deiconify()
        self.root.attributes("-topmost", True)

    def toggle_visibility(self):
        if self.root.winfo_viewable():
            self.hide_to_tray()
        else:
            self.show_window()

    def _build_title_bar_hide_button(self):
        hide_button = tk.Button(
            self.title_bar, text="—", command=self.hide_to_tray,
            bg=self.theme["btn"], fg=self.theme["fg"], bd=0,
            font=self.fonts["close"], activebackground=self.theme["bg"], cursor="hand2",
        )
        hide_button.pack(side="right", padx=2, before=self.drag_handle)
        self._register_scaled(hide_button, pack={"padx": 2})

    def _hook_trigger_key(self):
        try:
            return keyboard.on_press_key(self.settings.trigger_key, self.handle_enter)
        except ValueError:
            logging.warning(f"Invalid trigger key {self.settings.trigger_key!r}, falling back to 'enter'")
            self.settings.trigger_key = "enter"
            return keyboard.on_press_key(self.settings.trigger_key, self.handle_enter)

    # -----------------------------------------------------------------------
    # Pencere konumu ve ayarlar
    # -----------------------------------------------------------------------
    def save_settings(self):
        if self._save_timer is not None:
            self.root.after_cancel(self._save_timer)
            self._save_timer = None
        self.settings.last_x = self.root.winfo_x()
        self.settings.last_y = self.root.winfo_y()
        # Planlanmış mola program kapansa da korunur
        self.settings.break_start = self.break_start_time.isoformat() if self.break_start_time else None
        self.settings.break_duration_minutes = self.break_duration_minutes
        self.settings.save(self.settings_file)

    def schedule_save(self):
        """Kaydırıcı/yazı gibi sık değişen ayarlar için: kısa bir duraklamadan sonra bir kez kaydeder."""
        if self._save_timer is not None:
            self.root.after_cancel(self._save_timer)
        self._save_timer = self.root.after(SAVE_DELAY_MS, self.save_settings)

    def _restore_break_plan(self):
        """Kayıtlı molayı geri yükler; süresi tamamen geçmişse siler."""
        self.break_duration_minutes = self.settings.break_duration_minutes
        if not self.settings.break_start:
            return
        try:
            start = datetime.fromisoformat(self.settings.break_start)
        except ValueError:
            return
        if start + timedelta(minutes=self.break_duration_minutes) > datetime.now():
            self.break_start_time = start  # Geçmişteyse ilk saat tikinde aktif mola olarak devam eder
        else:
            self.settings.break_start = None

    def apply_initial_position(self):
        s = self.settings
        if s.last_x is not None and not winutil.is_on_screen(s.last_x, s.last_y):
            # Kayıtlı konum artık ekranda değil (ör. ikinci monitör çıkarıldı)
            s.last_x, s.last_y = None, WINDOW_DEFAULT_Y
        width, height = window_size(s.scale, self.dpi)
        if s.last_x is None:
            x = (self.root.winfo_screenwidth() // 2) - (width // 2)
            y = WINDOW_DEFAULT_Y
        else:
            x, y = s.last_x, s.last_y
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def center_window(self, win, width, height):
        win.withdraw()
        if win != self.root:
            win.transient(self.root)
        win.update_idletasks()
        width, height = round(width * self.dpi), round(height * self.dpi)
        height = min(height, win.winfo_screenheight() - 80)  # Küçük ekranlarda taşmasın
        x = (win.winfo_screenwidth() // 2) - (width // 2)
        y = (win.winfo_screenheight() // 2) - (height // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.attributes("-topmost", True)
        win.deiconify()

    def open_child_window(self, attr, title, width, height):
        """Alt pencereyi açar; zaten açıksa öne getirip None döndürür."""
        existing = getattr(self, attr)
        if window_alive(existing):
            existing.lift()
            return None
        win = tk.Toplevel(self.root)
        setattr(self, attr, win)
        win.title(title)
        self.center_window(win, width, height)
        win.configure(bg=self.theme["bg"])
        return win

    # -----------------------------------------------------------------------
    # Stiller
    # -----------------------------------------------------------------------
    def setup_styles(self):
        theme = self.theme
        self.style = ttk.Style()
        self.style.theme_use("default")
        if not hasattr(self, "_style_defaults"):
            # İlk açılıştaki varsayılanlar: tema değişince geri yüklemek için
            options = ("background", "troughcolor", "arrowcolor", "bordercolor")
            self._style_defaults = {
                "combo_map": {opt: self.style.map("TCombobox", opt) for opt in
                              ("fieldbackground", "foreground", "selectbackground", "selectforeground")},
                "scrollbar": {orient: {opt: value for opt in options
                                       if (value := self.style.lookup(f"{orient}.TScrollbar", opt))}
                              for orient in ("Vertical", "Horizontal")},
            }
        self.style.configure(
            "TCombobox",
            fieldbackground=theme["combo_field"],
            foreground=theme["combo_fg"],
            background=theme["combo_bg"],
        )
        # Açılır listenin kendisi (Tk seçenek veritabanı; tema değişince güncellenir)
        self.root.option_add("*TCombobox*Listbox.background", theme["combo_field"])
        self.root.option_add("*TCombobox*Listbox.foreground", theme["combo_fg"])
        if theme["scrollbar_bg"] is not None:
            # Bu temada kaydırma çubukları ve salt okunur açılır kutular da temaya uyar
            self.style.map(
                "TCombobox",
                fieldbackground=[("readonly", theme["combo_field"])],
                foreground=[("readonly", theme["combo_fg"])],
                selectbackground=[("readonly", theme["combo_field"])],
                selectforeground=[("readonly", theme["combo_fg"])],
            )
            for orient in ("Vertical", "Horizontal"):
                self.style.configure(
                    f"{orient}.TScrollbar", background=theme["scrollbar_bg"],
                    troughcolor=theme["bar_trough"], arrowcolor=theme["fg"], bordercolor=theme["bg"],
                )
        else:
            # Bu temadan önce mor tema seçildiyse varsayılan görünüme geri dön
            self.style.map("TCombobox", **self._style_defaults["combo_map"])
            for orient, options in self._style_defaults["scrollbar"].items():
                self.style.configure(f"{orient}.TScrollbar", **options)
        self.style.configure(
            "TProgressbar",
            thickness=PROGRESS_BAR_THICKNESS,
            borderwidth=0,
        )
        self.style.configure(
            "Treeview",
            background=theme["tree_bg"],
            foreground=theme["tree_fg"],
            fieldbackground=theme["tree_bg"],
            borderwidth=0,
            rowheight=25,
            font=(FONT, 9),
        )
        self.style.map("Treeview", background=[("selected", theme["tree_sel"])])
        self.style.configure(
            "Treeview.Heading",
            background=theme["btn"],
            foreground=theme["fg"],
            font=(FONT, 9, "bold"),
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
            font=(FONT, 9, "bold"),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", theme["bg"])],
            foreground=[("selected", theme["accent_text"])],
        )
        for color_name, color in (("green", theme["ok"]), ("yellow", theme["warn"]), ("red", theme["bad"])):
            self.style.configure(
                f"{color_name}.Horizontal.TProgressbar",
                background=color,
                troughcolor=theme["bar_trough"],
            )

    # -----------------------------------------------------------------------
    # Ana pencere
    # -----------------------------------------------------------------------
    def build_ui(self):
        self._scaled_widgets = []
        self.main_frame = tk.Frame(
            self.root,
            bg=self.theme["bg"],
            highlightbackground=self.theme["border"],
            highlightthickness=1,
        )
        self.main_frame.pack(fill="both", expand=True)

        self._build_title_bar()
        self._build_counter_area()
        self._build_buttons()
        self._build_stats_bar()
        self._build_resize_handles()
        self.apply_scale()

    def _build_title_bar(self):
        theme = self.theme
        self.title_bar = tk.Frame(self.main_frame, bg=theme["btn"], height=28)
        self.title_bar.pack(fill="x")

        self.lbl_title = tk.Label(
            self.title_bar,
            text=self.settings.app_name,
            font=self.fonts["title"],
            bg=theme["btn"],
            fg=theme["title_fg"],
        )
        self.lbl_title.pack(side="left", padx=10)
        self._register_scaled(self.lbl_title, pack={"padx": 10})

        close_button = tk.Button(
            self.title_bar,
            text="✕",
            bg=theme["btn"],
            fg=theme["fg"],
            bd=0,
            command=self.confirm_exit,
            font=self.fonts["close"],
            activebackground=theme["danger_strong"],
        )
        close_button.pack(side="right", padx=5)
        self._register_scaled(close_button, pack={"padx": 5})

        self.drag_handle = tk.Label(
            self.title_bar,
            text="⠿",
            bg=theme["btn"],
            fg=theme["muted"],
            font=self.fonts["grip"],
            cursor="fleur",
        )
        self.drag_handle.pack(side="right", padx=2)
        self._register_scaled(self.drag_handle, pack={"padx": 2})
        if self._use_tray:
            self._build_title_bar_hide_button()  # "—": sayacı sistem tepsisine gizler
        # Başlık çubuğuna çift tıklayınca pencere normal boyutuna döner
        for widget in (self.title_bar, self.lbl_title):
            widget.bind("<Double-Button-1>", self.reset_scale)
        self.drag_handle.bind("<Button-1>", self.start_move)
        self.drag_handle.bind("<B1-Motion>", self.do_move)
        self.drag_handle.bind("<ButtonRelease-1>", self.end_move)

    def _build_counter_area(self):
        theme = self.theme
        self.lbl_counter = tk.Label(
            self.main_frame,
            text="ENTER",
            font=self.fonts["counter"],
            bg=theme["bg"],
            fg=theme["ok"],
        )
        self.lbl_counter.pack(pady=(12, 0))
        self._register_scaled(self.lbl_counter, pack={"pady": (12, 0)})

        self.progress = ttk.Progressbar(
            self.main_frame,
            orient="horizontal",
            length=PROGRESS_BAR_LENGTH,
            mode="determinate",
            maximum=self.settings.warning_limit,
            style="green.Horizontal.TProgressbar",
        )
        self.progress.pack(pady=4)
        self._register_scaled(self.progress, pack={"pady": 4}, config={"length": PROGRESS_BAR_LENGTH})

        self.lbl_target = tk.Label(
            self.main_frame,
            text=IDLE_HINT,
            font=self.fonts["target"],
            bg=theme["bg"],
            fg=theme["hint"],
        )
        self.lbl_target.pack()
        self.lbl_target.bind("<Button-1>", self._on_target_label_click)

    def _build_buttons(self):
        theme = self.theme
        self.btn_frame = tk.Frame(self.main_frame, bg=theme["bg"])
        self.btn_frame.pack(pady=8)
        self._register_scaled(self.btn_frame, pack={"pady": 8})

        btn_opts = {
            "font": self.fonts["button"],
            "bg": theme["btn"],
            "fg": theme["fg"],
            "bd": 0,
            "padx": 10,
            "cursor": "hand2",
        }
        buttons = [
            ("☕ Mola", self.open_break_window),
            ("📊 Log", self.show_afk_log_window),
            ("⚙️", self.open_settings_window),
            ("▶", self.toggle_running),
            ("🔄", self.reset_target_window),
        ]
        for text, command in buttons:
            button = tk.Button(self.btn_frame, text=text, command=command, **btn_opts)
            button.pack(side="left", padx=2)
            self._register_scaled(button, pack={"padx": 2}, config={"padx": 10})
            if command == self.toggle_running:
                self.btn_pause = button

    def _build_stats_bar(self):
        theme = self.theme
        self.stats_bar = tk.Frame(self.main_frame, bg=theme["bg"])
        self.stats_bar.pack(fill="x", padx=10, pady=(0, 6))
        self._register_scaled(self.stats_bar, pack={"padx": 10, "pady": (0, 6)})

        self.lbl_stats = tk.Label(
            self.stats_bar,
            text="Enter: 0  |  AFK bugün: 0",
            font=self.fonts["stats"],
            bg=theme["bg"],
            fg=theme["faint"],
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
                elif event == "toggle_pause":
                    self.toggle_running()
            except Exception as e:
                logging.warning(f"Queue poll error: {e}")
        self.root.after(QUEUE_POLL_INTERVAL_MS, self._poll_queue)

    def handle_enter(self, event):
        # Bu fonksiyon keyboard kütüphanesinin kendi thread'inde çalışır. Tkinter
        # thread-safe olmadığı için burada arayüze dokunulmaz: basış anındaki pencere
        # alınır, yazı kutusu bilgisi FocusReader thread'inde okunup ana thread'e iletilir.
        hwnd, title = winutil.get_active_window()
        self._focus_reader.submit(hwnd, title, need_field=True)

    def _process_trigger(self, place):
        if place is None:
            return

        # Kilitli pencere kapatılmışsa kilidi kaldır; sonraki basış yeni yere kilitlenir.
        if self.target_place is not None and not winutil.window_exists(self.target_place.hwnd):
            self._log_pending_afk()
            self.target_place = None
            self.is_running = False

        if not self.is_running and self.target_place is None:
            self.target_place = place
            self.is_running = True
            self.counter = 0
            self._refresh_target_label()
            self.btn_pause.config(text="⏸")
            self.update_ui_state()
            return

        # Sadece kilitlenilen yerdeki basış sayılır (kilit hassasiyeti ayarına göre:
        # pencere / sekme / yazı kutusu). Bildirim sayacı gibi başlık değişiklikleri sorun olmaz.
        if self.is_running and places_match(self.target_place, place, self.settings.lock_precision):
            self.target_place = replace(self.target_place, title=place.title)
            if self.counter >= self.settings.warning_limit:
                self.log_afk(self.counter)
            self.counter = 0
            self.dismiss_toast("afk")
            self.enter_count += 1
            self.update_ui_state()
            self.update_stats()

    def _log_pending_afk(self):
        """Limiti aşmış bir AFK süresi varsa kaybolmadan günlüğe yazar ve sayacı sıfırlar."""
        if self.target_hwnd is not None and self.counter >= self.settings.warning_limit:
            self.log_afk(self.counter)
            self.counter = 0
            self.dismiss_toast("afk")

    def log_afk(self, seconds):
        # Gizlilik ayarı kapalıysa pencere başlığı yerine "-" yazılır
        title = self.target_window if self.settings.log_window_titles else "-"
        self.afk_log.append(seconds, title)
        self.update_stats()

    def _target_description(self):
        """Kilitli yerin kısa adı; yazı kutusunun adı biliniyorsa o da gösterilir."""
        title = self.target_window or ""
        field = self.target_place.field
        if self.settings.lock_precision == "field" and field is not None and field.name.strip():
            return f"{shorten(field.name.strip(), 14)} · {shorten(title, 18)}"
        return shorten(title)

    def _refresh_target_label(self):
        """Durum yazısı: yönetici penceresi uyarısı > kilitli yer > başlama ipucu."""
        if self._input_blocked:
            self.lbl_target.config(text=BLOCKED_HINT, fg=self.theme["danger"], cursor="hand2")
        elif self.target_place is not None:
            self.lbl_target.config(text=f"Kilitli: {self._target_description()}", fg=self.theme["muted"], cursor="")
        else:
            self.lbl_target.config(text=IDLE_HINT, fg=self.theme["hint"], cursor="")

    def _on_target_label_click(self, event=None):
        if self._input_blocked:
            self.restart_as_admin()

    def restart_as_admin(self):
        if not messagebox.askyesno(
            "Yönetici olarak aç",
            "Yönetici olarak çalışan pencerelerdeki tuşları görebilmek için sayaç "
            "yönetici olarak yeniden başlatılsın mı?\n\nWindows izin isteyecek.",
        ):
            return
        self._log_pending_afk()
        self.save_settings()
        winutil.release_single_instance_lock()
        if winutil.relaunch_as_admin():
            self.close()
        else:
            winutil.acquire_single_instance_lock()  # İzin verilmedi: bu kopya devam eder

    def _check_input_blocked(self):
        """Ön plandaki pencere yönetici olarak çalışıyorsa tuşları göremeyiz; uyar."""
        foreground = winutil.foreground_window()
        relevant = self.target_place is None or foreground == self.target_hwnd
        blocked = relevant and winutil.input_blocked(foreground)
        if blocked != self._input_blocked:
            self._input_blocked = blocked
            self._refresh_target_label()

    def update_clock(self):
        elapsed = self._seconds_since_last_tick()
        self._check_break()
        self._check_input_blocked()
        # Kilitli pencerenin tuşları görülemiyorsa sayma: yoksa her an yanlışlıkla AFK olur
        if self.is_running and not self.break_active and not self._input_blocked:
            self._elapsed += elapsed
            self.update_ui_state()
            if self.counter >= self.settings.warning_limit:
                if self.settings.sound_enabled:
                    try:
                        self._beep_queue.put_nowait(True)
                    except queue.Full:
                        pass  # Önceki bip hâlâ çalıyor
                # Uykudan dönüşte sayaç limiti atlayabilir; uyarı bir kez verilir
                if not self._warned:
                    self._warned = True
                    self.notify("AFK!", "Masanızdan biraz uzaklaşmış gibi görünüyorsunuz!", kind="afk")
        self.update_title_bar()
        if self.tray is not None:
            state = f" — {self.counter} sn" if self.is_running else ""
            self.tray.set_tooltip(f"{self.settings.app_name}{state}")
        self.root.after(CLOCK_TICK_INTERVAL_MS, self.update_clock)

    def _beep_worker(self):
        while True:
            self._beep_queue.get()
            try:
                winsound.Beep(WARNING_BEEP_FREQ, WARNING_BEEP_DURATION)
            except RuntimeError as e:
                logging.warning(f"Beep failed: {e}")

    def _check_break(self):
        # Her saniye ana thread'de kontrol edilir; mola durumu thread'ler arasında çakışmaz.
        now = datetime.now()
        if self.break_start_time and now >= self.break_start_time and not self.break_active:
            self._log_pending_afk()
            self.break_active = True
            self.session_break_count += 1
            # Bitiş başlangıca göre hesaplanır: program mola sırasında yeniden açılsa da doğru kalır
            self.break_end_time = self.break_start_time + timedelta(minutes=self.break_duration_minutes)
            self.notify("Mola", "Vakit geldi, keyifli bir mola dilerim!")

        if self.break_active and self.break_end_time and now >= self.break_end_time:
            self.break_active = False
            self.break_start_time = None
            self.counter = 0  # Moladan dönüş AFK sayılmasın
            self.update_ui_state()
            self.save_settings()  # Biten mola kayıttan silinsin
            self.notify("Mola", "Mola süreniz doldu, tekrar hoş geldiniz!")

    def update_ui_state(self):
        if not self.is_running and self.target_hwnd is None:
            self.lbl_counter.config(text="ENTER")
            return

        limit = self.settings.warning_limit
        self.lbl_counter.config(text=str(self.counter))
        self.progress["maximum"] = limit
        self.progress["value"] = min(self.counter, limit)

        ratio = self.counter / limit
        if ratio < 0.5:
            color, bar_style = self.theme["ok"], "green.Horizontal.TProgressbar"
        elif ratio < 0.8:
            color, bar_style = self.theme["warn"], "yellow.Horizontal.TProgressbar"
        else:
            color, bar_style = self.theme["bad"], "red.Horizontal.TProgressbar"

        self.lbl_counter.config(fg=color)
        self.progress.config(style=bar_style)

    def update_title_bar(self):
        if self.break_active and self.break_end_time:
            icon, target = "☕", self.break_end_time
        elif self.break_start_time and not self.break_active:
            icon, target = "⏰", self.break_start_time
        else:
            self.lbl_title.config(text=self.settings.app_name)
            return
        remaining = (target - datetime.now()).total_seconds()
        if remaining > 0:
            self.lbl_title.config(text=f"{icon} {format_hms(int(remaining))}")
        else:
            self.lbl_title.config(text=self.settings.app_name)

    def update_stats(self):
        self.lbl_stats.config(
            text=f"Enter: {self.enter_count}  |  AFK bugün: {self.afk_log.count_today()}"
        )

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
            self.close()

    def close(self):
        """Klavye dinleyicisini bırakır, bekleyen zamanlayıcıları iptal edip pencereyi kapatır."""
        if getattr(self, "_closed", False):
            return
        self._closed = True
        if self._save_timer is not None:
            self.save_settings()  # Bekleyen değişiklik kaybolmasın
        try:
            keyboard.unhook(self._key_hook)
        except (KeyError, ValueError):
            pass
        if self._pause_hotkey is not None:
            try:
                keyboard.remove_hotkey(self._pause_hotkey)
            except (KeyError, ValueError):
                pass
        if self.tray is not None:
            self.tray.remove()
        for after_id in self.root.tk.call("after", "info"):
            self.root.after_cancel(after_id)
        self.root.destroy()

    def toggle_running(self):
        if self.target_hwnd is not None:
            if self.is_running:
                self._log_pending_afk()
            self.is_running = not self.is_running
            self.btn_pause.config(text="⏸" if self.is_running else "▶")
            self.update_ui_state()

    def reset_target_window(self):
        self._log_pending_afk()
        self.target_place = None
        self.is_running = False
        self.counter = 0
        self.enter_count = 0
        self.dismiss_toast("afk")
        self.btn_pause.config(text="▶")
        self._refresh_target_label()
        self.update_ui_state()
        self.update_stats()

    def toggle_theme(self):
        """Sıradaki temaya geçer (Koyu → Açık → Mor Gece → Koyu)."""
        names = list(THEMES)
        self.set_theme(names[(names.index(self.settings.current_theme) + 1) % len(names)])

    def set_theme(self, name):
        if name in THEMES and name != self.settings.current_theme:
            self.settings.current_theme = name
            self.apply_theme_to_all()

    def apply_theme_to_all(self):
        # Açık günlük/mola pencereleri eski temada kalmasın: kapatılıp yeniden açılır
        reopen_settings = window_alive(self.settings_win)
        reopen_log = window_alive(self.log_win)
        reopen_break = window_alive(self.mola_win)
        for win in (self.settings_win, self.log_win, self.mola_win):
            if window_alive(win):
                win.destroy()

        self.main_frame.destroy()
        self.setup_styles()
        self.build_ui()
        if reopen_settings:
            self.open_settings_window()
        if reopen_log:
            self.show_afk_log_window()
        if reopen_break:
            self.open_break_window()

        self.update_ui_state()
        self.update_stats()
        self._refresh_target_label()
        if self.target_hwnd is not None:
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
