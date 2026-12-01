"""Günlük toplam AFK süresi çubuk grafiği (Tk Canvas).

Tek seri olduğu için tek renk ve lejant yok (başlık seriyi adlandırır).
Sadece en yüksek gün ve bugün etiketlenir; her çubuğun üzerine gelince
ayrıntı gösterilir. Aynı verinin tablosu "Günlük Özet" sekmesindedir.
"""
import math
import tkinter as tk
from datetime import datetime

from .config import FONT
from .storage import daily_totals

MARGIN_LEFT, MARGIN_RIGHT, MARGIN_TOP, MARGIN_BOTTOM = 48, 14, 34, 30
BAR_FILL_RATIO = 0.7   # Çubuk genişliği / gün aralığı: aradaki boşluk çubukları ayırır
GRID_LINES = 4


def nice_step(max_value, lines=GRID_LINES):
    """Izgara aralığı: 1, 2, 5, 10, 20, 50... katlarından en küçük uygun olanı."""
    if max_value <= 0:
        return 1
    raw = max_value / lines
    magnitude = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 5, 10):
        if raw <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


def minutes_label(seconds):
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes} dk {secs} sn" if minutes else f"{secs} sn"


class AfkChart:
    def __init__(self, parent, theme, get_records, days=14):
        self.theme = theme
        self.get_records = get_records
        self.days = days
        self.canvas = tk.Canvas(parent, bg=theme["bg"], highlightthickness=0, height=320)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.canvas.bind("<Configure>", lambda e: self.refresh())
        self.data = []

    def set_days(self, days):
        self.days = days
        self.refresh()

    def refresh(self, *args):
        self.data = daily_totals(self.get_records(), self.days, datetime.now())
        self.draw()

    def draw(self):
        c, theme = self.canvas, self.theme
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        if width < 50 or height < 50:
            return
        c.create_text(MARGIN_LEFT, 14, text=f"Günlük toplam AFK süresi (dakika) — son {self.days} gün",
                      anchor="w", fill=theme["fg"], font=(FONT, 9, "bold"))

        plot_w = width - MARGIN_LEFT - MARGIN_RIGHT
        plot_h = height - MARGIN_TOP - MARGIN_BOTTOM
        baseline = MARGIN_TOP + plot_h
        max_minutes = max((total / 60 for _, total, _ in self.data), default=0)
        if max_minutes == 0:
            c.create_line(MARGIN_LEFT, baseline, width - MARGIN_RIGHT, baseline, fill=theme["chart_grid"])
            c.create_text(MARGIN_LEFT + plot_w / 2, MARGIN_TOP + plot_h / 2,
                          text="Bu dönemde AFK kaydı yok", fill=theme["chart_text"], font=(FONT, 9))
            return

        step = nice_step(max_minutes)
        top_value = step * math.ceil(max_minutes / step)
        scale_y = plot_h / top_value
        # Izgara ve eksen: soluk, verinin arkasında
        value = 0
        while value <= top_value + 1e-9:
            y = baseline - value * scale_y
            c.create_line(MARGIN_LEFT, y, width - MARGIN_RIGHT, y, fill=theme["chart_grid"])
            c.create_text(MARGIN_LEFT - 6, y, text=f"{value:g}", anchor="e", fill=theme["chart_text"], font=(FONT, 7))
            value += step

        slot = plot_w / len(self.data)
        bar_w = max(2, slot * BAR_FILL_RATIO)
        label_every = 1 if len(self.data) <= 14 else 3
        today = datetime.now().strftime("%d.%m.%Y")
        peak_index = max(range(len(self.data)), key=lambda i: self.data[i][1])
        for i, (date, total, count) in enumerate(self.data):
            center = MARGIN_LEFT + slot * (i + 0.5)
            x0, x1 = center - bar_w / 2, center + bar_w / 2
            if total > 0:
                top = baseline - (total / 60) * scale_y
                c.create_rectangle(x0, min(top, baseline - 2), x1, baseline, fill=theme["chart_bar"], width=0)
                if i == peak_index or date == today:
                    c.create_text(center, min(top, baseline - 2) - 8, text=f"{total / 60:.0f} dk",
                                  fill=theme["fg"], font=(FONT, 7, "bold"))
            is_today = date == today
            if is_today or i % label_every == (len(self.data) - 1) % label_every:
                c.create_text(center, baseline + 12, text="Bugün" if is_today else date[:2],
                              fill=theme["fg"] if is_today else theme["chart_text"],
                              font=(FONT, 7, "bold" if is_today else "normal"))
            # Üzerine gelme alanı çubuktan geniş: tüm sütun
            hit = c.create_rectangle(MARGIN_LEFT + slot * i, MARGIN_TOP, MARGIN_LEFT + slot * (i + 1), baseline,
                                     fill="", outline="", tags=("hit",))
            info = f"{date} · {minutes_label(total)} · {count} AFK"
            c.tag_bind(hit, "<Enter>", lambda e, t=info, x=center: self._show_tip(t, x))
            c.tag_bind(hit, "<Leave>", lambda e: c.delete("tip"))

    def _show_tip(self, text, x):
        c = self.canvas
        c.delete("tip")
        label = c.create_text(0, 0, text=text, fill=self.theme["fg"], font=(FONT, 8), anchor="n", tags=("tip",))
        x0, y0, x1, y1 = c.bbox(label)
        half = (x1 - x0) / 2 + 6
        x = min(max(x, half), c.winfo_width() - half)
        c.coords(label, x, MARGIN_TOP + 4)
        x0, y0, x1, y1 = c.bbox(label)
        box = c.create_rectangle(x0 - 6, y0 - 3, x1 + 6, y1 + 3, fill=self.theme["btn"],
                                 outline=self.theme["chart_grid"], tags=("tip",))
        c.tag_lower(box, label)
