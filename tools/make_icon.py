"""Uygulama ikonunu (mer4t_timer/assets/icon.ico) üretir.

Sadece geliştirme sırasında gerekir (Pillow):
    py -3.14 tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw

SIZE = 256
BG = (30, 30, 30, 255)
GREEN = (0, 204, 68, 255)
WHITE = (255, 255, 255, 255)
OUT = os.path.join(os.path.dirname(__file__), "..", "mer4t_timer", "assets", "icon.ico")


def draw(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = size * 0.04
    d.ellipse([pad, pad, size - pad, size - pad], fill=BG)
    ring = size * 0.12
    box = [pad + ring * 0.6, pad + ring * 0.6, size - pad - ring * 0.6, size - pad - ring * 0.6]
    d.arc(box, start=-90, end=180, fill=GREEN, width=max(2, int(ring)))  # Saat dilimi gibi dolan halka
    c = size / 2
    hand = max(2, int(size * 0.07))
    d.line([c, c, c, size * 0.3], fill=WHITE, width=hand)          # Akrep
    d.line([c, c, size * 0.66, c], fill=WHITE, width=hand)         # Yelkovan
    r = hand
    d.ellipse([c - r, c - r, c + r, c + r], fill=WHITE)
    return img


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    draw(SIZE).save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("kaydedildi:", os.path.abspath(OUT))
