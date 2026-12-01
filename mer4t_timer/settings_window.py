"""Ayarlar penceresi."""
import tkinter as tk

import keyboard

from . import autostart
from .config import ALPHA_MAX, ALPHA_MIN, APP_VERSION, FONT, LIMIT_MAX, LIMIT_MIN, THEME_LABELS
from .place import PRECISION_LABELS, PRECISIONS
from .widgets import action_button, labeled_slider, make_group, scrollable_area, window_alive

APP_NAME_MAX_LENGTH = 15
IGNORED_KEYS = ("shift", "ctrl", "alt", "windows", "caps lock")
PRECISION_HINTS = {
    "window": "Pencerenin her yerindeki Enter sayılır.",
    "tab": "Sadece aynı sekme / sohbet / kanaldaki Enter sayılır.",
    "field": "Sadece ilk Enter'a basılan yazı kutusu sayılır.",
}


def sound_label(enabled):
    return "🔔 Ses Açık" if enabled else "🔕 Ses Kapalı"


class SettingsWindowMixin:
    def open_settings_window(self):
        win = self.open_child_window("settings_win", "Ayarlar", 320, 900)
        if win is None:
            return
        theme = self.theme
        # Küçük ekranlarda (ör. 1366x768, %150 ölçek) pencere kısalır; içerik kaydırılabilir
        self.settings_body = scrollable_area(win, theme["bg"])
        tk.Label(
            self.settings_body, text="Değişiklikler anında uygulanır ve kaydedilir.",
            bg=theme["bg"], fg=theme["faint"], font=(FONT, 7),
        ).pack(pady=(10, 0))
        self._build_settings_name_group(theme)
        self._build_settings_tracking_group(theme)
        self._build_settings_appearance_group(theme)
        self._build_settings_sound_group(theme)
        self._build_settings_general_group(theme)
        self._build_settings_key_group(theme)

    def _build_settings_name_group(self, theme):
        group = make_group(self.settings_body, "Uygulama Kimliği", theme, pady=(10, 15))

        self.name_var = tk.StringVar(value=self.settings.app_name)
        tk.Entry(
            group,
            textvariable=self.name_var,
            justify="center",
            font=(FONT, 10),
            bg=theme["btn"],
            fg=theme["fg"],
            bd=0,
            insertbackground=theme["fg"],
        ).pack(pady=(10, 2), fill="x", ipady=3)
        name_error = tk.Label(group, text="", bg=theme["bg"], fg=theme["danger"], font=(FONT, 7))
        name_error.pack()
        tk.Label(group, text=f"Sürüm {APP_VERSION}", bg=theme["bg"], fg=theme["faint"], font=(FONT, 7)).pack()

        def on_name_change(*args):
            new_name = self.name_var.get()
            if not new_name.strip():
                name_error.config(text="İsim boş olamaz")
                return
            if len(new_name) > APP_NAME_MAX_LENGTH:
                name_error.config(text=f"En fazla {APP_NAME_MAX_LENGTH} karakter")
                return
            name_error.config(text="")
            self.settings.app_name = new_name
            self.root.title(new_name)
            self.update_title_bar()
            self.schedule_save()

        self.name_var.trace_add("write", on_name_change)

    def _build_settings_tracking_group(self, theme):
        group = make_group(self.settings_body, "Takip Ayarları", theme, pady=5)

        def apply_limit(raw):
            val = int(float(raw))
            if val != self.settings.warning_limit:
                self.settings.warning_limit = val
                if self.counter < val:
                    self._warned = False
                self.progress.config(maximum=val)
                self.update_ui_state()
                self.schedule_save()
            return val

        limit_slider = labeled_slider(
            group, theme, "Uyarı Limiti (Saniye)",
            from_=LIMIT_MIN, to=LIMIT_MAX,
            value=self.settings.warning_limit,
            fmt=str,
            parse=apply_limit,
        )
        limit_slider.pack(fill="x", pady=(5, 10))
        self.limit_slider = limit_slider
        self._build_precision_selector(group, theme)

    def _build_precision_selector(self, group, theme):
        tk.Label(
            group, text="Kilit hassasiyeti",
            bg=theme["bg"], fg=theme["muted"], font=(FONT, 8),
        ).pack(pady=(10, 2))

        row = tk.Frame(group, bg=theme["bg"])
        row.pack()
        self.precision_var = tk.StringVar(value=self.settings.lock_precision)
        hint = tk.Label(
            group, text=PRECISION_HINTS[self.settings.lock_precision],
            bg=theme["bg"], fg=theme["faint"], font=(FONT, 7),
        )

        def on_change():
            self.set_lock_precision(self.precision_var.get())
            hint.config(text=PRECISION_HINTS[self.settings.lock_precision])

        for value in PRECISIONS:
            tk.Radiobutton(
                row, text=PRECISION_LABELS[value], value=value,
                variable=self.precision_var, command=on_change,
                bg=theme["bg"], fg=theme["fg"], selectcolor=theme["btn"],
                activebackground=theme["bg"], activeforeground=theme["fg"],
                font=(FONT, 9), cursor="hand2",
            ).pack(side="left", padx=4)
        hint.pack(pady=(2, 0))

    def set_lock_precision(self, precision):
        # Kilitliyken değiştirilirse sonraki basışlardan itibaren geçerli olur
        self.settings.lock_precision = precision
        self.save_settings()

    def _build_settings_appearance_group(self, theme):
        group = make_group(self.settings_body, "Görünüm", theme, pady=15)

        def apply_alpha(raw):
            # Saydamlık kaydırıldıkça anında uygulanır
            val = float(raw)
            if val != self.settings.alpha_val:
                self.settings.alpha_val = val
                self.root.attributes("-alpha", val)
                self.schedule_save()
            return val

        alpha_slider = labeled_slider(
            group, theme, "Pencere Saydamlığı",
            from_=ALPHA_MIN, to=ALPHA_MAX, resolution=0.05,
            value=self.settings.alpha_val,
            fmt=lambda v: f"{v:.2f}",
            parse=apply_alpha,
        )
        alpha_slider.pack(fill="x", pady=(5, 15))

        tk.Label(group, text="Tema", bg=theme["bg"], fg=theme["muted"], font=(FONT, 8)).pack(pady=(0, 2))
        row = tk.Frame(group, bg=theme["bg"])
        row.pack()
        self.theme_var = tk.StringVar(value=self.settings.current_theme)

        def apply_theme():
            # Ayarlar penceresi de kapanmadan yeni temayla yeniden çizilir
            self.set_theme(self.theme_var.get())
            self.save_settings()

        for name, label in THEME_LABELS.items():
            tk.Radiobutton(
                row, text=label, value=name, variable=self.theme_var, command=apply_theme,
                bg=theme["bg"], fg=theme["fg"], selectcolor=theme["btn"],
                activebackground=theme["bg"], activeforeground=theme["fg"],
                font=(FONT, 9), cursor="hand2",
            ).pack(side="left", padx=4)

    def _build_settings_sound_group(self, theme):
        group = make_group(self.settings_body, "Ses Ayarları", theme, pady=5)
        self.btn_sound_toggle = action_button(
            group, sound_label(self.settings.sound_enabled), self.toggle_sound, theme, pady=8,
        )
        self.btn_sound_toggle.pack(fill="x")

    def _build_settings_general_group(self, theme):
        group = make_group(self.settings_body, "Genel", theme, pady=5)
        check_opts = {
            "bg": theme["bg"], "fg": theme["fg"], "selectcolor": theme["btn"],
            "activebackground": theme["bg"], "activeforeground": theme["fg"],
            "font": (FONT, 9), "anchor": "w", "cursor": "hand2",
        }
        self.autostart_var = tk.BooleanVar(value=autostart.is_enabled())
        tk.Checkbutton(
            group, text="Windows açılınca başlat", variable=self.autostart_var,
            command=self._apply_autostart, **check_opts,
        ).pack(fill="x")

        self.log_titles_var = tk.BooleanVar(value=self.settings.log_window_titles)
        tk.Checkbutton(
            group, text="Pencere başlıklarını günlüğe yaz", variable=self.log_titles_var,
            command=self._apply_log_titles, **check_opts,
        ).pack(fill="x")

        hints = [f"Duraklat / devam kısayolu: {self.settings.pause_hotkey.title()}"]
        if self.tray is not None:
            hints.append("— butonu sayacı saatin yanındaki tepsiye gizler")
        for hint in hints:
            tk.Label(group, text=hint, bg=theme["bg"], fg=theme["faint"], font=(FONT, 7), anchor="w").pack(fill="x")

    def _apply_autostart(self):
        if not autostart.set_enabled(self.autostart_var.get()):
            self.autostart_var.set(autostart.is_enabled())  # Yazılamadıysa gerçek durumu göster

    def _apply_log_titles(self):
        self.settings.log_window_titles = self.log_titles_var.get()
        self.save_settings()

    def toggle_sound(self):
        self.settings.sound_enabled = not self.settings.sound_enabled
        if window_alive(getattr(self, "btn_sound_toggle", None)):
            self.btn_sound_toggle.config(text=sound_label(self.settings.sound_enabled))
        self.save_settings()

    def _build_settings_key_group(self, theme):
        group = make_group(self.settings_body, "Tetik Tuş", theme, pady=5)

        info_row = tk.Frame(group, bg=theme["bg"])
        info_row.pack(fill="x", pady=(0, 8))

        tk.Label(
            info_row, text="Mevcut tuş:",
            font=(FONT, 8), bg=theme["bg"], fg=theme["muted"],
        ).pack(side="left")

        self.lbl_current_key = tk.Label(
            info_row,
            text=self.settings.trigger_key.upper(),
            font=("Consolas", 10, "bold"),
            bg=theme["btn"], fg=theme["accent_text"],
            padx=8, pady=2,
        )
        self.lbl_current_key.pack(side="left", padx=(6, 0))

        self.btn_listen_key = action_button(group, "🎹 Tuşu Dinle", self._start_key_listen, theme, pady=6)
        self.btn_listen_key.pack(fill="x")

        self.lbl_key_hint = tk.Label(
            group,
            text="Butona bas, ardından istediğin tuşa bas.",
            font=(FONT, 7),
            bg=theme["bg"], fg=theme["faint"],
        )
        self.lbl_key_hint.pack(pady=(4, 0))

    def _start_key_listen(self):
        self.btn_listen_key.config(text="⌨️ Bekleniyor...", bg=self.theme["listen_bg"])
        self.lbl_key_hint.config(text="Şimdi bir tuşa bas...", fg=self.theme["warn_text"])
        self.settings_win.after(100, self._capture_next_key)

    def _capture_next_key(self):
        captured = []

        def on_key(event):
            # keyboard thread'inde çalışır: sadece listeye ekler, arayüze dokunmaz
            if event.name not in IGNORED_KEYS:
                captured.append(event.name)
                return False

        hook = keyboard.on_press(on_key)

        def poll():
            if captured:
                keyboard.unhook(hook)
                self._apply_trigger_key(captured[0])
            elif window_alive(self.btn_listen_key):
                self.settings_win.after(100, poll)
            else:
                keyboard.unhook(hook)  # Pencere kapatıldı: dinlemeyi bırak

        self.settings_win.after(100, poll)

    def _apply_trigger_key(self, new_key):
        keyboard.unhook(self._key_hook)
        self.settings.trigger_key = new_key
        self._key_hook = self._hook_trigger_key()
        self.save_settings()
        if window_alive(getattr(self, "lbl_current_key", None)):
            self.lbl_current_key.config(text=self.settings.trigger_key.upper())
        if window_alive(getattr(self, "btn_listen_key", None)):
            self.btn_listen_key.config(text="🎹 Tuşu Dinle", bg=self.theme["btn"])
        if window_alive(getattr(self, "lbl_key_hint", None)):
            self.lbl_key_hint.config(
                text=f"✓ Kaydedildi: {self.settings.trigger_key.upper()}", fg=self.theme["accent_text"],
            )
