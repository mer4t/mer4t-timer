"""Odak çalmayan bildirimler.

Eski sürüm uyarıları klasik açılır pencereyle gösteriyordu. Kullanıcı bir
süredir bilgisayara dokunmadıysa Windows bu pencerenin öne geçip klavyeyi
almasına izin verir; döndüğünde basılan Enter ve yazılan metin uyarıya gider.
Bu bildirim ise hiçbir zaman odak almaz: sayaç penceresinin yanında belirir,
bilgi bildirimleri kendiliğinden kaybolur.
"""
import tkinter as tk

from . import winutil
from .config import FONT

TOAST_SECONDS = 8
TOAST_WIDTH = 280
KIND_COLOR_KEYS = {"afk": "danger_strong", "info": "accent"}  # Tema anahtarları


class NotifierMixin:
    _toast = None
    _toast_kind = None
    _toast_timer = None

    def notify(self, title, message, kind="info"):
        """kind='afk' bildirimi kendiliğinden kapanmaz; sayaç sıfırlanınca kapanır."""
        self.dismiss_toast()
        theme = self.theme
        accent = theme[KIND_COLOR_KEYS[kind]]

        toast = tk.Toplevel(self.root)
        toast.withdraw()
        toast.overrideredirect(True)
        toast.attributes("-topmost", True)

        frame = tk.Frame(toast, bg=theme["btn"], highlightbackground=accent, highlightthickness=2)
        frame.pack(fill="both", expand=True)
        header = tk.Frame(frame, bg=theme["btn"])
        header.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(header, text=title, font=(FONT, 9, "bold"), bg=theme["btn"], fg=accent).pack(side="left")
        tk.Button(
            header, text="✕", command=self.dismiss_toast,
            bd=0, bg=theme["btn"], fg=theme["fg"], activebackground=theme["btn"],
            font=(FONT, 8, "bold"), cursor="hand2",
        ).pack(side="right")
        base_width = round(TOAST_WIDTH * self.dpi)
        tk.Label(
            frame, text=message, font=(FONT, 9), bg=theme["btn"], fg=theme["fg"],
            wraplength=base_width - round(20 * self.dpi), justify="left", anchor="w",
        ).pack(fill="x", padx=10, pady=(4, 10))

        toast.update_idletasks()
        winutil.make_no_activate(int(toast.wm_frame(), 16))
        width = max(base_width, toast.winfo_reqwidth())
        x, y = self._toast_position(width, toast.winfo_reqheight())
        toast.geometry(f"{width}x{toast.winfo_reqheight()}+{x}+{y}")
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
