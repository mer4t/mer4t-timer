"""Mola yönetimi penceresi."""
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from .config import FONT
from .widgets import format_hms, two_digit_range, window_alive

DURATION_CHOICES = ["5", "10", "15", "20", "30", "45", "60"]


class BreakWindowMixin:
    def cancel_break(self):
        self.break_active = False
        self.break_start_time = None
        self.break_end_time = None
        self.save_settings()
        if window_alive(self.mola_win):
            self.mola_win.destroy()
            self.open_break_window()

    def _break_status(self):
        """(ikon, başlık, ayrıntı, renk) döndürür."""
        if self.break_active and self.break_end_time:
            total_secs = max(0, int((self.break_end_time - datetime.now()).total_seconds()))
            return ("🟢", "Mola Aktif",
                    f"Kalan: {total_secs // 60:02d}:{total_secs % 60:02d}", self.theme["accent_text"])
        if self.break_start_time:
            total_secs = max(0, int((self.break_start_time - datetime.now()).total_seconds()))
            planned_str = self.break_start_time.strftime("%H:%M")
            return ("🟡", f"Planlandı — {planned_str}",
                    f"Başlamasına: {format_hms(total_secs)}", self.theme["warn_text"])
        return "⚪", "Mola Yok", "Henüz mola planlanmadı", self.theme["faint"]

    def open_break_window(self):
        win = self.open_child_window("mola_win", "Mola Yönetimi", 250, 360)
        if win is None:
            return
        theme = self.theme

        tk.Label(
            win,
            text="☕ MOLA YÖNETİMİ",
            font=(FONT, 10, "bold"),
            bg=theme["bg"], fg=theme["title_fg"],
        ).pack(pady=(14, 6))

        self._build_break_status(win)

        tk.Frame(win, bg=theme["separator"], height=1).pack(fill="x", padx=15, pady=(0, 8))
        self._build_break_form(win, theme)

        tk.Frame(win, bg=theme["separator"], height=1).pack(fill="x", padx=15, pady=(10, 0))
        tk.Label(
            win,
            text=f"Bu oturumda yapılan mola: {self.session_break_count}",
            font=(FONT, 7),
            bg=theme["bg"], fg=theme["faint"],
        ).pack(pady=(5, 8))

    def _build_break_status(self, win):
        if self.break_active:
            card_bg = self.theme["card_active"]
        elif self.break_start_time:
            card_bg = self.theme["card_planned"]
        else:
            card_bg = self.theme["card_idle"]
        status_frame = tk.Frame(win, bg=card_bg, padx=12, pady=10)
        status_frame.pack(fill="x", padx=15, pady=(0, 10))

        icon, text, detail, color = self._break_status()
        tk.Label(
            status_frame,
            text=f"{icon}  {text}",
            font=(FONT, 9, "bold"),
            bg=card_bg, fg=color,
        ).pack(anchor="w")
        tk.Label(
            status_frame,
            text=detail,
            font=(FONT, 8),
            bg=card_bg, fg=self.theme["muted"],
        ).pack(anchor="w", pady=(2, 0))

        if self.break_active or self.break_start_time:
            tk.Button(
                status_frame,
                text="✕ Molayı İptal Et",
                command=self.cancel_break,
                bg=self.theme["danger_soft_bg"], fg=self.theme["danger"],
                font=(FONT, 8, "bold"),
                bd=0, pady=4, cursor="hand2",
            ).pack(fill="x", pady=(8, 0))

    def _build_break_form(self, win, theme):
        tk.Label(
            win,
            text="Yeni Mola Kur",
            font=(FONT, 8, "bold"),
            bg=theme["bg"], fg=theme["muted"],
        ).pack()

        time_frame = tk.Frame(win, bg=theme["bg"])
        time_frame.pack(pady=8)
        combo_opts = {"width": 3, "state": "readonly", "font": ("Consolas", 12)}

        now = datetime.now()
        hour_combo = ttk.Combobox(time_frame, values=two_digit_range(0, 24), **combo_opts)
        hour_combo.set(now.strftime("%H"))
        hour_combo.pack(side="left")

        tk.Label(
            time_frame, text=":",
            font=("Consolas", 14, "bold"),
            bg=theme["bg"], fg=theme["fg"],
        ).pack(side="left", padx=5)

        minute_combo = ttk.Combobox(time_frame, values=two_digit_range(0, 60), **combo_opts)
        minute_combo.set(now.strftime("%M"))
        minute_combo.pack(side="left")

        duration_frame = tk.Frame(win, bg=theme["bg"])
        duration_frame.pack(pady=4)

        tk.Label(
            duration_frame, text="Süre (dk):",
            font=(FONT, 8),
            bg=theme["bg"], fg=theme["fg"],
        ).pack(side="left", padx=(0, 6))

        duration_combo = ttk.Combobox(
            duration_frame,
            values=DURATION_CHOICES,
            width=4, state="readonly",
            font=("Consolas", 10),
        )
        duration_combo.set(str(self.break_duration_minutes))
        duration_combo.pack(side="left")

        def schedule_break():
            hour, minute = int(hour_combo.get()), int(minute_combo.get())
            break_time = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
            if break_time < datetime.now():
                break_time += timedelta(days=1)  # Saat geçtiyse yarına kur
            self.break_start_time = break_time
            self.break_active = False
            self.break_end_time = None
            self.break_duration_minutes = int(duration_combo.get())
            self.save_settings()  # Program kapanıp açılsa da mola planı korunur
            messagebox.showinfo(
                "Mola Planlandı",
                f"Mola {hour:02d}:{minute:02d} için kuruldu ({self.break_duration_minutes} dk).",
            )
            self.mola_win.destroy()

        tk.Button(
            win, text="MOLAYI KUR",
            command=schedule_break,
            bg=theme["accent"], fg="white",
            font=(FONT, 9, "bold"),
            bd=0, padx=20, pady=8, cursor="hand2",
        ).pack(pady=(6, 0))
