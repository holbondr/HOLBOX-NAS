#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""YouTube Short Holbox NAS (1080×1920, ~41 s) ze screenshotů webu.

Úvod: logo + animovaný nápis H◉LB◉X NAS (točící se plotny) + www.holbox.cz, pak 7 scén (titulek nahoře,
výřez snímku s jemným přiblížením), závěr se stažením. Snímky web/img(/en)/<id>.webp, hudba = původní 41 s.
Použití: HOLBOX_LOGO=logo400.png make_short.py <cs|en> <výstup.mp4> <ffmpeg> <hudba.m4a>
"""
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import holbox_brand as brand

LANG, OUT, FFMPEG, MUSIC = sys.argv[1:5]
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
W, H, FPS = 1080, 1920, 30
INTRO, SCENE, OUTRO, FADE = 4.0, 5.0, 5.0, 0.5
FONT_B = "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf"
FONT_R = "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf"
BG1, BG2, MUTED, ACC = (8, 12, 26), (20, 28, 48), (149, 162, 189), (96, 165, 250)
# (snímek, výřez x, y, strana čtverce na snímku 1440×1000, titulek cs, titulek en)
SCENES = [
    ("prehled", 235, 55, 900, "Celý NAS\nna jedné stránce", "The whole NAS\non one page"),
    ("uloziste-vm", 235, 105, 640, "Disky jako\nv profi skříni", "Disks like in a\npro enclosure"),
    ("soubory", 235, 50, 900, "Fotky přímo\nv prohlížeči", "Your photos\nin the browser"),
    ("sifrovani", 410, 225, 610, "Šifrované složky\njedním klikem", "Encrypted folders\nin one click"),
    ("zalohy", 235, 50, 900, "Zálohy na disk\ni jiný Holbox", "Backups to a disk\nor another Holbox"),
    ("aplikace", 235, 50, 900, "Home Assistant\nna pár kliknutí", "Home Assistant\nin a few clicks"),
    ("ups", 235, 50, 900, "Při výpadku proudu\nse sám vypne", "Shuts down safely\non a power cut"),
]
TXT = {"cs": ("Domácí NAS zdarma\nna vlastním počítači", "Zdarma ke stažení", "Debian · ZFS · svobodný software"),
       "en": ("Free home NAS\nfor your own PC", "Free download", "Debian · ZFS · free software")}[LANG]


def background():
    im = Image.new("RGB", (W, H), BG1)
    d = ImageDraw.Draw(im)
    for y in range(H):
        f = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG1[i] + (BG2[i] - BG1[i]) * f) for i in range(3)))
    return im.convert("RGBA")


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def fade(im, f):
    im.putalpha(im.getchannel("A").point(lambda v: int(v * f)))
    return im


def multiline(d, y, text, font, fill, gap=1.12):
    for k, line in enumerate(text.split("\n")):
        d.text((W // 2, y + int(k * font.size * gap)), line, font=font, fill=fill, anchor="ma")


def card(t, end):
    """Úvod (end=False, postupné objevení) nebo závěr (end=True) v čase t – plotny se točí."""
    im = background()
    d = ImageDraw.Draw(im)
    k = (lambda a, b: 1.0) if end else (lambda a, b: ease((t - a) / b))
    y = 470 if not end else 380
    s = k(0, .6)
    lg = fade(brand.logo(max(2, int(300 * (.6 + .4 * s)))), s)
    im.alpha_composite(lg, ((W - lg.width) // 2, y + (300 - lg.height) // 2))
    wm = brand.wordmark(118, t, hub=BG1)
    f = k(.4, .6)
    im.alpha_composite(fade(wm, f), ((W - wm.width) // 2, y + 380 + int(30 * (1 - f))))
    d.text((W // 2, y + 560), "www.holbox.cz", font=ImageFont.truetype(FONT_B, 76), fill=ACC + (int(255 * k(1.1, .6)),), anchor="ma")
    if end:
        bw, bh, by = 640, 130, y + 720
        d.rounded_rectangle([(W - bw) // 2, by, (W + bw) // 2, by + bh], 30, fill=(37, 99, 235))
        d.text((W // 2, by + bh // 2), TXT[1], font=ImageFont.truetype(FONT_B, 58), fill=(255, 255, 255), anchor="mm")
        d.text((W // 2, H - 220), TXT[2], font=ImageFont.truetype(FONT_R, 40), fill=MUTED, anchor="ma")
    else:
        multiline(d, y + 700, TXT[0], ImageFont.truetype(FONT_R, 54), (232, 237, 247, int(255 * k(1.6, .6))))
    return im.convert("RGB")


def scene(sid, x, y, side, cs, en):
    im = background()
    d = ImageDraw.Draw(im)
    multiline(d, 200, cs if LANG == "cs" else en, ImageFont.truetype(FONT_B, 80), (255, 255, 255))
    p = os.path.join(ROOT, "web", "img" if LANG == "cs" else "img/en", sid + ".webp")
    shot = Image.open(p).convert("RGB").crop((x, y, x + side, y + side)).resize((960, 960), Image.LANCZOS)
    sx, sy = (W - 960) // 2, 520
    sh = Image.new("RGBA", (1040, 1040), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([40, 40, 1000, 1000], 30, fill=(0, 0, 0, 190))
    sh = sh.filter(ImageFilter.GaussianBlur(20))
    im.alpha_composite(sh, (sx - 40, sy - 25))
    m = Image.new("L", shot.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, 959, 959], 28, fill=255)
    im.paste(shot, (sx, sy), m)
    wm = brand.wordmark(54, 0, hub=BG2)
    im.alpha_composite(fade(wm, .55), ((W - wm.width) // 2, H - 230))
    return im.convert("RGB")


def frames_dir(tmp, name, dur, end):
    os.makedirs(os.path.join(tmp, name))
    for i in range(int(dur * FPS)):
        card(i / FPS, end).save(os.path.join(tmp, name, f"{i:04d}.png"))
    return os.path.join(tmp, name, "%04d.png")


def main():
    tmp = tempfile.mkdtemp(prefix="holbox-short-")
    parts = [(frames_dir(tmp, "intro", INTRO, False), INTRO)]
    for sc in SCENES:
        fp = os.path.join(tmp, sc[0] + ".png")
        scene(*sc).save(fp)
        parts.append((fp, SCENE))
    parts.append((frames_dir(tmp, "outro", OUTRO, True), OUTRO))
    args, flt = [FFMPEG, "-y", "-loglevel", "error"], []
    for k, (src, dur) in enumerate(parts):
        n = int(dur * FPS)
        if src.endswith("%04d.png"):
            args += ["-framerate", str(FPS), "-i", src]
            flt.append(f"[{k}:v]fps={FPS},setsar=1,format=yuv420p[v{k}]")
        else:
            args += ["-loop", "1", "-t", f"{dur:.2f}", "-framerate", str(FPS), "-i", src]
            flt.append(f"[{k}:v]scale={W * 2}:{H * 2},zoompan=z='1+0.035*on/{n}':d={n}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                       f":s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{k}]")
    total, last = parts[0][1], "v0"
    for k in range(1, len(parts)):
        off = total - FADE
        flt.append(f"[{last}][v{k}]xfade=transition=fade:duration={FADE}:offset={off:.2f}[x{k}]")
        last, total = f"x{k}", off + parts[k][1]
    a = len(parts)
    flt.append(f"[{a}:a]atrim=0:{total:.2f},afade=t=in:d=0.5,afade=t=out:st={total - 2:.2f}:d=2[aout]")
    args += ["-i", MUSIC, "-filter_complex", ";".join(flt), "-map", f"[{last}]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{total:.2f}", OUT]
    subprocess.run(args, check=True)
    print(f"{OUT}: {total:.1f} s")


if __name__ == "__main__":
    main()
