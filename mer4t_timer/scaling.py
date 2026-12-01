"""Ana pencerenin köşelerden orantılı boyutlandırılması.

Pencerenin Windows çerçevesi olmadığı için boyutlandırma program tarafından
yapılır: dört köşede görünmez tutma alanları vardır. Boyut değişince oran
(340:220) sabit kalır ve içerik (yazılar, butonlar, ilerleme çubuğu) aynı
oranda büyüyüp küçülür.
"""
import tkinter as tk
import tkinter.font as tkfont

from .config import (
    FONT, PROGRESS_BAR_THICKNESS, RESIZE_HANDLE_SIZE, SCALE_MAX, SCALE_MIN,
    WINDOW_HEIGHT, WINDOW_WIDTH,
)

# Ana penceredeki yazı tipleri (1.0 ölçekteki boyutları)
BASE_FONTS = {
    "title": (FONT, 8, "bold"),
    "close": ("Arial", 10, "bold"),
    "grip": ("Arial", 12, "normal"),
    "counter": ("Consolas", 26, "bold"),
    "target": (FONT, 7, "normal"),
    "button": (FONT, 9, "normal"),
    "stats": (FONT, 7, "normal"),
}

# Köşe -> (yatay yön, dikey yön, imleç). -1: sol/üst kenar hareket eder, +1: sağ/alt kenar.
CORNERS = {
    "nw": (-1, -1, "size_nw_se"),
    "ne": (1, -1, "size_ne_sw"),
    "sw": (-1, 1, "size_ne_sw"),
    "se": (1, 1, "size_nw_se"),
}


def scaled(value, scale):
    """Sayıyı (ya da sayı demetini) ölçekle çarpıp tam sayıya yuvarlar."""
    if isinstance(value, (tuple, list)):
        return tuple(scaled(v, scale) for v in value)
    return max(0, round(value * scale))


def window_size(scale, dpi=1.0):
    """Pencere boyutu (piksel). dpi: ekran ölçeği (%150 ekranda 1.5)."""
    return round(WINDOW_WIDTH * scale * dpi), round(WINDOW_HEIGHT * scale * dpi)


def clamp_scale(scale):
    return min(max(scale, SCALE_MIN), SCALE_MAX)


def scale_from_drag(start_scale, dx, dy, x_dir, y_dir, dpi=1.0):
    """Köşe sürüklemesinden yeni ölçeği hesaplar; oran sabit kalır.

    Fare hangi eksende daha çok hareket ettiyse ölçeği o belirler. Böylece
    sadece yana ya da sadece aşağı çekmek de pencereyi iki yönde büyütür.
    """
    start_w, start_h = window_size(start_scale, dpi)
    by_width = (start_w + dx * x_dir) / (WINDOW_WIDTH * dpi)
    by_height = (start_h + dy * y_dir) / (WINDOW_HEIGHT * dpi)
    if abs(by_width - start_scale) >= abs(by_height - start_scale):
        return clamp_scale(by_width)
    return clamp_scale(by_height)


def anchored_geometry(start_x, start_y, start_scale, new_scale, x_dir, y_dir, dpi=1.0):
    """Tutulan köşenin karşısındaki köşe yerinde kalacak şekilde yeni konum ve boyut."""
    start_w, start_h = window_size(start_scale, dpi)
    w, h = window_size(new_scale, dpi)
    x = start_x + start_w - w if x_dir < 0 else start_x
    y = start_y + start_h - h if y_dir < 0 else start_y
    return x, y, w, h


class ScalingMixin:
    def _create_fonts(self):
        self.fonts = {
            name: tkfont.Font(root=self.root, family=family, size=size, weight=weight)
            for name, (family, size, weight) in BASE_FONTS.items()
        }
        self._scaled_widgets = []
        self._resize_state = None

    def _register_scaled(self, widget, pack=None, config=None):
        """Ölçek değişince boşlukları (pack) ve seçenekleri (config) orantılı güncellenecek widget."""
        self._scaled_widgets.append((widget, pack or {}, config or {}))

    def apply_scale(self):
        scale = self.settings.scale
        # Yazı tipleri punto cinsinden: ekran ölçeğine (DPI) göre Tk kendisi büyütür.
        for name, (_, size, _) in BASE_FONTS.items():
            self.fonts[name].configure(size=max(1, round(size * scale)))
        # Piksel cinsinden olanlar (boşluklar, çubuk) ekran ölçeğiyle de çarpılır.
        pixels = scale * self.dpi
        self.style.configure("TProgressbar", thickness=scaled(PROGRESS_BAR_THICKNESS, pixels))
        for widget, pack, config in self._scaled_widgets:
            if pack:
                widget.pack_configure(**{k: scaled(v, pixels) for k, v in pack.items()})
            if config:
                widget.configure(**{k: scaled(v, pixels) for k, v in config.items()})

    def _build_resize_handles(self):
        theme = self.theme
        size = scaled(RESIZE_HANDLE_SIZE, self.dpi)
        for corner, (x_dir, y_dir, cursor) in CORNERS.items():
            # Üst köşeler başlık çubuğunun, alt köşeler ana alanın renginde (görünmez)
            handle = tk.Frame(
                self.main_frame,
                width=size, height=size,
                bg=theme["btn"] if y_dir < 0 else theme["bg"],
                cursor=cursor,
            )
            handle.place(relx=(x_dir + 1) / 2, rely=(y_dir + 1) / 2, anchor=corner)
            handle.lift()
            handle.bind("<Button-1>", lambda event, c=corner: self._start_resize(event, c))
            handle.bind("<B1-Motion>", self._do_resize)
            handle.bind("<ButtonRelease-1>", self._end_resize)

    def _start_resize(self, event, corner):
        x_dir, y_dir, _ = CORNERS[corner]
        self._resize_state = {
            "dir": (x_dir, y_dir),
            "pointer": (event.x_root, event.y_root),
            "origin": (self.root.winfo_x(), self.root.winfo_y()),
            "scale": self.settings.scale,
        }

    def _do_resize(self, event):
        state = self._resize_state
        if state is None:
            return
        x_dir, y_dir = state["dir"]
        dx = event.x_root - state["pointer"][0]
        dy = event.y_root - state["pointer"][1]
        new_scale = round(scale_from_drag(state["scale"], dx, dy, x_dir, y_dir, self.dpi), 3)
        if new_scale == self.settings.scale:
            return
        origin = anchored_geometry(*state["origin"], state["scale"], new_scale, x_dir, y_dir, self.dpi)
        self.set_scale(new_scale, *origin[:2])

    def _end_resize(self, event):
        if self._resize_state is not None:
            self._resize_state = None
            self.save_settings()

    def set_scale(self, scale, x=None, y=None):
        self.settings.scale = clamp_scale(scale)
        w, h = window_size(self.settings.scale, self.dpi)
        x = self.root.winfo_x() if x is None else x
        y = self.root.winfo_y() if y is None else y
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.apply_scale()

    def reset_scale(self, event=None):
        """Başlık çubuğuna çift tıklanınca normal boyuta döner (sol üst köşe yerinde kalır)."""
        self.set_scale(1.0)
        self.save_settings()
