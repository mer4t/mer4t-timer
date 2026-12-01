"""Odak çalmayan bildirimler.

Eski sürüm uyarıları klasik açılır pencereyle gösteriyordu. Kullanıcı bir
süredir bilgisayara dokunmadıysa Windows bu pencerenin öne geçip klavyeyi
almasına izin verir; döndüğünde basılan Enter ve yazılan metin uyarıya gider.
Bu bildirim ise hiçbir zaman odak almaz. AFK uyarısı ekranın ortasında belirir
ve Enter'a basılınca kapanır; mola bildirimleri sayacın yanında belirip
kendiliğinden kaybolur.
"""
import tkinter as tk

from . import winutil
from .config import FONT

TOAST_SECONDS = 8
KIND_COLOR_KEYS = {"afk": "danger_strong", "info": "accent"}  # Tema anahtarları
# AFK uyarısı ekranın ortasında ve daha büyük; mola bildirimleri sayacın yanında, küçük
KIND_LAYOUT = {
    "afk": {"width": 380, "title": 13, "text": 11, "pad": 18, "border": 3},
    "info": {"width": 280, "title": 9, "text": 9, "pad": 10, "border": 2},
}


class NotifierMixin:
    _toast = None
    _toast_kind = None
    _toast_timer = None

    def notify(self, title, message, kind="info"):
        """kind='afk' bildirimi kendiliğinden kapanmaz; sayaç sıfırlanınca kapanır."""
        self.dismiss_toast()
        theme = self.theme
        accent = theme[KIND_COLOR_KEYS[kind]]
        layout = KIND_LAYOUT[kind]
        pad = round(layout["pad"] * self.dpi)

        toast = tk.Toplevel(self.root)
        toast.withdraw()
        toast.overrideredirect(True)
        toast.attributes("-topmost", True)

        frame = tk.Frame(toast, bg=theme["btn"], highlightbackground=accent,
                         highlightthickness=round(layout["border"] * self.dpi))
        frame.pack(fill="both", expand=True)
        header = tk.Frame(frame, bg=theme["btn"])
        header.pack(fill="x", padx=pad, pady=(round(pad * 0.8), 0))
        tk.Label(header, text=title, font=(FONT, layout["title"], "bold"),
                 bg=theme["btn"], fg=accent).pack(side="left")
        tk.Button(
            header, text="✕", command=self.dismiss_toast,
            bd=0, bg=theme["btn"], fg=theme["fg"], activebackground=theme["btn"],
            font=(FONT, 8, "bold"), cursor="hand2",
        ).pack(side="right")
        base_width = round(layout["width"] * self.dpi)
        tk.Label(
            frame, text=message, font=(FONT, layout["text"]), bg=theme["btn"], fg=theme["fg"],
            wraplength=base_width - 2 * pad, justify="left", anchor="w",
        ).pack(fill="x", padx=pad, pady=(round(pad * 0.4), pad))

        toast.update_idletasks()
        winutil.make_no_activate(int(toast.wm_frame(), 16))
        width, height = max(base_width, toast.winfo_reqwidth()), toast.winfo_reqheight()
        if kind == "afk":
            x, y = self._screen_center_position(width, height)
        else:
            x, y = self._toast_position(width, height)
        toast.geometry(f"{width}x{height}+{x}+{y}")
        toast.deiconify()

        self._toast, self._toast_kind = toast, kind
        if kind != "afk":
            self._toast_timer = self.root.after(TOAST_SECONDS * 1000, self.dismiss_toast)

    def _toast_position(self, width, height):
        """Sayaç penceresinin altında; yer yoksa üstünde."""
        gap = 6
        x = self.root.winfo_x()
        below = self.root.winfo_y() + self.root.winfo_height() + gap
        if below + height <= self.root.winfo_screenheight():
            return x, below
        return x, max(0, self.root.winfo_y() - height - gap)

    def _screen_center_position(self, width, height):
        """Sayacın bulunduğu monitörün (görev çubuğu hariç) tam ortası."""
        area = winutil.monitor_work_area(int(self.root.wm_frame(), 16))
        if area is None:
            area = (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        left, top, right, bottom = area
        return left + (right - left - width) // 2, top + (bottom - top - height) // 2

    def dismiss_toast(self, kind=None):
        """Bildirimi kapatır; kind verilirse sadece o türdeyse."""
        if self._toast is None or (kind is not None and kind != self._toast_kind):
            return
        if self._toast_timer is not None:
            self.root.after_cancel(self._toast_timer)
            self._toast_timer = None
        if self._toast.winfo_exists():
            self._toast.destroy()
        self._toast, self._toast_kind = None, None
