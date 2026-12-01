"""Birden çok pencerede tekrar eden arayüz parçaları ve biçimlendirme yardımcıları."""
import tkinter as tk
from tkinter import ttk

from .config import FONT, TITLE_DISPLAY_LIMIT


def shorten(text, limit=TITLE_DISPLAY_LIMIT):
    return text[:limit] + ("..." if len(text) > limit else "")


def format_hms(total_secs):
    hours = total_secs // 3600
    minutes = (total_secs % 3600) // 60
    seconds = total_secs % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def two_digit_range(start, stop):
    """Açılır listeler için ['01', '02', ...]."""
    return [str(i).zfill(2) for i in range(start, stop)]


def window_alive(win):
    return win is not None and win.winfo_exists()


def scrollable_area(parent, bg):
    """Dikey kaydırılabilir alan; içerik sığmazsa kaydırma çubuğu belirir.

    İçeriğin yerleştirileceği çerçeveyi döndürür. Fare tekerleği pencerenin
    her yerinde çalışır.
    """
    canvas = tk.Canvas(parent, bg=bg, highlightthickness=0, bd=0)
    scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg=bg)
    window_id = canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)

    def needs_scroll():
        return inner.winfo_reqheight() > canvas.winfo_height()

    def refresh(event=None):
        canvas.configure(scrollregion=(0, 0, inner.winfo_reqwidth(), inner.winfo_reqheight()))
        if needs_scroll() and not scrollbar.winfo_ismapped():
            scrollbar.pack(side="right", fill="y", before=canvas)
        elif not needs_scroll() and scrollbar.winfo_ismapped():
            scrollbar.pack_forget()
            canvas.yview_moveto(0)

    def on_canvas_resize(event):
        canvas.itemconfigure(window_id, width=event.width)  # İçerik genişliği pencereyi takip etsin
        refresh()

    def on_wheel(event):
        if needs_scroll():
            canvas.yview_scroll(int(-event.delta / 120), "units")

    inner.bind("<Configure>", refresh)
    canvas.bind("<Configure>", on_canvas_resize)
    parent.winfo_toplevel().bind("<MouseWheel>", on_wheel)
    inner.canvas = canvas  # Testler ve kaydırma için
    return inner


def make_group(parent, title, theme, pady):
    """Ayar penceresindeki başlıklı bölüm."""
    group = tk.LabelFrame(
        parent,
        text=f" {title} ",
        bg=theme["bg"], fg=theme["accent"],
        font=(FONT, 9, "bold"),
        padx=10, pady=10,
    )
    group.pack(fill="x", padx=15, pady=pady)
    return group


def action_button(parent, text, command, theme, pady):
    """Ayar penceresindeki tam genişlik butonlar."""
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=theme["btn"], fg=theme["fg"],
        font=(FONT, 9, "bold"),
        bd=1, relief="solid", pady=pady, cursor="hand2",
    )


def labeled_slider(group, theme, caption, from_, to, value, fmt, parse, resolution=1):
    """Değeri, kaydırıcının tutma yerini takip eden bir etikette gösteren kaydırıcı.

    ``parse`` kaydırıcıdan gelen ham değeri sayıya çevirir (ve gerekirse anında uygular),
    ``fmt`` sayıyı etikette gösterilecek metne çevirir.
    """
    tk.Label(
        group,
        text=caption,
        bg=theme["bg"], fg=theme["muted"],
        font=(FONT, 8),
    ).pack(pady=(0, 20))

    value_label = tk.Label(
        group,
        text=fmt(value),
        bg=theme["bg"], fg=theme["fg"],
        font=(FONT, 9, "bold"),
    )
    value_label.place(relx=0.5, y=32, anchor="center")

    def on_move(raw):
        val = parse(raw)
        value_label.config(text=fmt(val))
        position = (val - from_) / (to - from_)
        value_label.place(relx=0.07 + (position * 0.86), y=32, anchor="center")

    extra = {}
    if theme.get("slider_trough"):
        extra = {"troughcolor": theme["slider_trough"], "activebackground": theme["accent"]}
    slider = tk.Scale(
        group,
        from_=from_, to=to,
        resolution=resolution,
        orient="horizontal",
        command=on_move,
        bg=theme["bg"], fg=theme["fg"],
        highlightthickness=0, showvalue=0,
        **extra,
    )
    slider.set(value)
    return slider
