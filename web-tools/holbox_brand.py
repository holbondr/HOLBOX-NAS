# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Nápis H◉LB◉X NAS s točícími se plotnami (jako na webu) – snímky pro videa (make_slideshow.py, make_short.py).

wordmark(F, t) vrátí RGBA obrázek nápisu ve velikosti písma F px v čase t (s): tečka na plotně se otáčí
(1. plotna 4,2 s/otáčku, 2. plotna 3 s), kontrolka 2. plotny bliká jako na webu (animace hbact 2,6 s).
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

FONT_BLACK = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
FONT_LIGHT = "/usr/share/fonts/truetype/noto/NotoSans-Light.ttf"
WHITE, ACC2, MUTED = (232, 237, 247), (96, 165, 250), (149, 162, 189)
LOGO = os.environ.get("HOLBOX_LOGO", "logo400.png")   # logo.svg převedené do PNG 400×400 (průhledné pozadí)
# klíčové snímky blikání kontrolky (procento, průhlednost) – stejné jako @keyframes hbact na webu
_ACT = [(0, .3), (6, 1), (9, .3), (14, 1), (17, .3), (41, 1), (43, .3), (70, 1), (72, .3), (75, 1), (78, .3)]


def led(t):
    p = (t % 2.6) / 2.6 * 100
    o = .3
    for k, v in _ACT:
        if p >= k:
            o = v
    return o


def platter(h, t, period, color, led_color, led_alpha, hub):
    """Jedna plotna (viewBox 43×50 jako SVG na webu), vykreslená 3× větší a zmenšená kvůli hladkým okrajům."""
    s = h / 50 * 3
    w = int(43 * s)
    im = Image.new("RGBA", (w, int(50 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = 21.5 * s, 25 * s
    r, sw = 18 * s, 7.5 * s
    d.ellipse([cx - r - sw / 2, cy - r - sw / 2, cx + r + sw / 2, cy + r + sw / 2], fill=color)
    d.ellipse([cx - r + sw / 2, cy - r + sw / 2, cx + r - sw / 2, cy + r - sw / 2], fill=(0, 0, 0, 0))
    a = 2 * math.pi * (t / period)                        # tečka na kroužku (r = 12,4 od středu)
    mx, my = cx + 12.4 * s * math.sin(a), cy - 12.4 * s * math.cos(a)
    d.ellipse([mx - 1.9 * s, my - 1.9 * s, mx + 1.9 * s, my + 1.9 * s], fill=color)
    lc = led_color + (int(255 * led_alpha),)
    d.ellipse([cx - 7.2 * s, cy - 7.2 * s, cx + 7.2 * s, cy + 7.2 * s], fill=lc)
    d.ellipse([cx - 3.2 * s, cy - 3.2 * s, cx + 3.2 * s, cy + 3.2 * s], fill=hub)
    return im.resize((round(w / 3), round(h)), Image.LANCZOS)


def wordmark(F, t, hub=(11, 16, 32), nas=True):
    fb, fl = ImageFont.truetype(FONT_BLACK, F), ImageFont.truetype(FONT_LIGHT, F)
    ls = .12 * F                                          # proložení písmen jako na webu
    ph = .82 * F
    parts = [("t", "H"), ("p", 1), ("t", "LB"), ("p", 2), ("t", "X")]
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    asc, desc = fb.getmetrics()
    cap = probe.textbbox((0, 0), "H", font=fb)            # střed velkých písmen = svislý střed plotny
    mid = (cap[1] + cap[3]) / 2
    width = 0
    for kind, v in parts:
        width += (sum(probe.textlength(c, font=fb) + ls for c in v) if kind == "t" else .7 * F + .04 * F + ls)
    nas_w = probe.textlength("NAS", font=fl) + 2 * ls if nas else 0
    W, H = int(width + (.3 * F + nas_w if nas else 0)) + 4, asc + desc
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 0
    for kind, v in parts:
        if kind == "t":
            for c in v:
                d.text((x, 0), c, font=fb, fill=WHITE)
                x += probe.textlength(c, font=fb) + ls
        else:
            p = platter(ph, t, 4.2 if v == 1 else 3.0, WHITE if v == 1 else ACC2,
                        WHITE if v == 1 else ACC2, 1 if v == 1 else led(t), hub)
            x += .02 * F
            im.alpha_composite(p, (int(x + (.7 * F - p.width) / 2), int(mid - p.height / 2)))
            x += .7 * F + .02 * F + ls
    if nas:
        x += .3 * F
        for c in "NAS":
            d.text((x, 0), c, font=fl, fill=MUTED)
            x += probe.textlength(c, font=fl) + ls
    return im.crop(im.getbbox())


def logo(size):
    return Image.open(LOGO).convert("RGBA").resize((size, size), Image.LANCZOS)
