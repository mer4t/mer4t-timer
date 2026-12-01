"""Sayacın ve ilerleme çubuğunun yumuşak geçişleri.

Eskiden çubuk saniyede bir basamak doluyor, renk %50 ve %80'de birden
değişiyordu. Artık:
  - Çubuk saniyede ~30 kare güncellenir ve gerçek geçen süreyi kesirli
    gösterir: akıcı dolar.
  - Renk tema renkleri (ok → warn → bad) arasında kademesiz karışır;
    sayaç rakamı da aynı rengi alır.
  - Enter'a basılınca çubuk birden sıfırlanmaz, ~0,25 sn'de boşalır.
"""
import time

ANIMATION_INTERVAL_MS = 33   # ~30 kare/sn
IDLE_INTERVAL_MS = 250       # Hareket yokken (çubuk dolu, sayaç durmuş, pencere gizli)
DRAIN_SPEED = 0.25           # Sıfırlanınca her karede kalan yolun bu kadarı boşalır
BAR_STYLE = "counter.Horizontal.TProgressbar"

# Renk durakları: (limit oranı, tema anahtarı). Duraklar arasında renkler karışır.
COLOR_STOPS = ((0.0, "ok"), (0.3, "ok"), (0.6, "warn"), (0.85, "bad"), (1.0, "bad"))


def _rgb(color):
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def blend(start, end, t):
    """İki renk arasında t (0..1) oranında karışım."""
    a, b = _rgb(start), _rgb(end)
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def gradient_color(theme, ratio):
    """Limit oranına göre (0 = başlangıç, 1 = limit) kademesiz renk."""
    ratio = min(max(ratio, 0.0), 1.0)
    for (r0, k0), (r1, k1) in zip(COLOR_STOPS, COLOR_STOPS[1:]):
        if ratio <= r1:
            t = 0.0 if r1 == r0 else (ratio - r0) / (r1 - r0)
            return blend(theme[k0], theme[k1], t)
    return blend(theme[COLOR_STOPS[-1][1]], theme[COLOR_STOPS[-1][1]], 0)


class SmoothCounterMixin:
    _shown_value = 0.0     # Çubuğun şu an gösterdiği değer (boşalma animasyonu için)
    _shown_color = None
    _shown_maximum = None

    def _counting(self):
        return self.is_running and not self.break_active and not self._input_blocked

    def live_elapsed(self):
        """Son saat tikinden bu yana geçen kesirli süre de dahil, şu anki sayaç değeri."""
        if self._counting():
            return self._elapsed + max(0.0, time.monotonic() - self._last_mono)
        return self._elapsed

    def render_counter(self):
        """Sayaç yazısını, rengini ve çubuğu çizer. Animasyon sürüyorsa True döner."""
        idle = not self.is_running and self.target_place is None
        limit = self.settings.warning_limit
        elapsed = 0.0 if idle else self.live_elapsed()
        target = min(elapsed, limit)

        if target < self._shown_value:
            # Sıfırlama: çubuk birden değil, hızlıca ama yumuşak boşalır
            self._shown_value += (target - self._shown_value) * DRAIN_SPEED
            if self._shown_value - target < 0.05:
                self._shown_value = target
        else:
            self._shown_value = target
        draining = self._shown_value != target

        if self._shown_maximum != limit:
            self._shown_maximum = limit
            self.progress["maximum"] = limit
        self.progress["value"] = self._shown_value

        color = gradient_color(self.theme, self._shown_value / limit)
        if color != self._shown_color:
            self._shown_color = color
            self.style.configure(BAR_STYLE, background=color)
            self.lbl_counter.config(fg=color)

        text = "ENTER" if idle else str(int(elapsed))
        if self.lbl_counter.cget("text") != text:
            self.lbl_counter.config(text=text)
        filling = self._counting() and self._shown_value < limit
        return draining or filling

    def reset_render_cache(self):
        """Tema değişince/arayüz yeniden çizilince renk ve sınır yeniden uygulanır."""
        self._shown_color = None
        self._shown_maximum = None

    def _animate(self):
        moving = False
        if self.root.winfo_viewable():
            moving = self.render_counter()
        self.root.after(ANIMATION_INTERVAL_MS if moving else IDLE_INTERVAL_MS, self._animate)
