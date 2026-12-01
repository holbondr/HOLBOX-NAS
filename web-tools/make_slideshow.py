#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Ukázkové video Holbox NAS ze screenshotů na webu (prolínání, jemné přiblížení, titulky, hudba).

Titulky = popisy galerie SHOTS z web/index.html (CZ) nebo web/en/index.html (EN), snímky = web/img(/en)/<id>.webp.
Úvod a závěr: logo + animovaný nápis H◉LB◉X NAS (točící se plotny, holbox_brand.py) a www.holbox.cz.
Použití: HOLBOX_LOGO=logo400.png make_slideshow.py <cs|en> <výstup.mp4> <ffmpeg> <hudba.m4a>
"""
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import holbox_brand as brand

LANG, OUT, FFMPEG, MUSIC = sys.argv[1:5]
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WEB = os.path.join(ROOT, "web")
W, H, FPS = 1920, 1080, 30
SCENE, INTRO, OUTRO, FADE = 6.5, 5.0, 6.5, 0.7
SCENES = ["prehled", "uloziste-vm", "slozky", "sdileni", "soubory", "snapshoty", "kos", "zalohy",
          "sifrovani", "timemachine", "aplikace", "ups", "aktualizace", "napajeni", "prehled-svetly"]
FONT_B = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
BG1, BG2, MUTED, ACC = (11, 16, 32), (23, 30, 48), (154, 165, 189), (96, 165, 250)
TXT = {
    "cs": {"tag": "Domácí NAS na vlastním počítači – zdarma", "free": "Zdarma ke stažení",
           "foot": "Debian 13 · ZFS · česky i anglicky · svobodný software (GPL)"},
    "en": {"tag": "A home NAS on your own computer – for free", "free": "Free download",
           "foot": "Debian 13 · ZFS · English and Czech · free software (GPL)"},
}[LANG]


def shots():
    """id → (titulek, popis) z galerie SHOTS na webu."""
    html = open(os.path.join(WEB, "index.html" if LANG == "cs" else "en/index.html"), encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'\{ id: "([^"]+)", tab: "[^"]*", t: "([^"]*)", p: "([^"]*)"', html):
        out[m.group(1)] = (m.group(2), m.group(3))
    return out


def background():
    im = Image.new("RGB", (W, H), BG1)
    d = ImageDraw.Draw(im)
    for y in range(H):                                   # jemný přechod shora dolů
        f = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG1[i] + (BG2[i] - BG1[i]) * f) for i in range(3)))
    return im


def wrap(d, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) > maxw and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def scene(img_path, title, desc):
    im = background()
    d = ImageDraw.Draw(im)
    ft, fd = ImageFont.truetype(FONT_B, 54), ImageFont.truetype(FONT_R, 30)
    d.text((W // 2, 38), title, font=ft, fill=(255, 255, 255), anchor="ma")
    lines = wrap(d, desc, fd, 1560)
    if len(lines) > 1:                                    # dlouhý popis: jen první věta, nejvýš 2 řádky (nikdy useknutá věta)
        first = re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0]
        lines = wrap(d, first, fd, 1560)[:2]
    for k, line in enumerate(lines):
        d.text((W // 2, 108 + k * 40), line, font=fd, fill=MUTED, anchor="ma")
    shot = Image.open(img_path).convert("RGB")
    sw = 1180 if len(lines) < 2 else 1130
    shot = shot.resize((sw, int(shot.height * sw / shot.width)), Image.LANCZOS)
    x, y = (W - sw) // 2, 165 + 40 * (len(lines) - 1)
    shadow = Image.new("RGBA", (sw + 80, shot.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([40, 40, sw + 40, shot.height + 40], 22, fill=(0, 0, 0, 170))
    im.paste(shadow.filter(ImageFilter.GaussianBlur(18)), (x - 40, y - 30), shadow.filter(ImageFilter.GaussianBlur(18)))
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, shot.height - 1], 16, fill=255)
    im.paste(shot, (x, y), mask)
    return im


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def anim_card(t, top, bottom, foot, intro):
    """Snímek úvodu/závěru v čase t: logo, točící se nápis, www.holbox.cz; v úvodu postupné objevení."""
    im = background().convert("RGBA")
    d = ImageDraw.Draw(im)
    k = (lambda a, b: ease((t - a) / b)) if intro else (lambda a, b: 1.0)
    y = 190
    if top:
        d.text((W // 2, 150), top, font=ImageFont.truetype(FONT_B, 64), fill=(255, 255, 255, int(255 * k(0, .5))), anchor="ma")
        y = 270
    s = k(0, .6)
    lg = brand.logo(max(2, int(230 * (.6 + .4 * s))))
    a = lg.getchannel("A").point(lambda v: int(v * s))
    lg.putalpha(a)
    im.alpha_composite(lg, ((W - lg.width) // 2, y + (230 - lg.height) // 2))
    wm = brand.wordmark(150, t, hub=BG1)
    f = k(.4, .6)
    wm.putalpha(wm.getchannel("A").point(lambda v: int(v * f)))
    im.alpha_composite(wm, ((W - wm.width) // 2, y + 290 + int(30 * (1 - f))))
    d.text((W // 2, y + 500), "www.holbox.cz", font=ImageFont.truetype(FONT_B, 64), fill=ACC + (int(255 * k(1.2, .6)),), anchor="ma")
    if bottom:
        d.text((W // 2, y + 600), bottom, font=ImageFont.truetype(FONT_R, 40), fill=MUTED + (int(255 * k(1.8, .6)),), anchor="ma")
    if foot:
        d.text((W // 2, H - 90), foot, font=ImageFont.truetype(FONT_R, 30), fill=MUTED + (int(255 * k(1.8, .6)),), anchor="ma")
    return im.convert("RGB")


def clip(tmp, name, dur, **kw):
    """Animovaná karta → složka PNG snímků (vstup ffmpeg přes -framerate/-i %04d.png)."""
    os.makedirs(os.path.join(tmp, name), exist_ok=True)
    for i in range(int(dur * FPS)):
        anim_card(i / FPS, **kw).save(os.path.join(tmp, name, f"{i:04d}.png"))
    return os.path.join(tmp, name, "%04d.png")


def main():
    sh = shots()
    tmp = tempfile.mkdtemp(prefix="holbox-slides-")
    frames = [(clip(tmp, "intro", INTRO, top="", bottom=TXT["tag"], foot="", intro=True), INTRO)]
    for sid in SCENES:
        p = os.path.join(WEB, "img" if LANG == "cs" else "img/en", sid + ".webp")
        if sid in sh and os.path.exists(p):
            frames.append((scene(p, *sh[sid]), SCENE))
    frames.append((clip(tmp, "outro", OUTRO, top=TXT["free"], bottom="", foot=TXT["foot"], intro=False), OUTRO))
    args, flt = [FFMPEG, "-y", "-loglevel", "error"], []
    for k, (im, dur) in enumerate(frames):
        n = int(dur * FPS)
        if isinstance(im, str):                           # animovaná karta (snímky)
            args += ["-framerate", str(FPS), "-i", im]
            flt.append(f"[{k}:v]fps={FPS},setsar=1,format=yuv420p[v{k}]")
            continue
        fp = os.path.join(tmp, f"{k:02d}.png")
        im.save(fp)
        args += ["-loop", "1", "-t", f"{dur:.2f}", "-framerate", str(FPS), "-i", fp]
        # jemné přiblížení (1,00 → 1,04); vstup se nejdřív zvětší, ať pohyb neposkakuje
        flt.append(f"[{k}:v]scale={W * 2}:{H * 2},zoompan=z='1+0.04*on/{n}':d={n}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                   f":s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{k}]")
    total, last = frames[0][1], "v0"
    for k in range(1, len(frames)):
        off = total - FADE
        flt.append(f"[{last}][v{k}]xfade=transition=fade:duration={FADE}:offset={off:.2f}[x{k}]")
        last, total = f"x{k}", off + frames[k][1]
    a = len(frames)
    flt.append(f"[{a}:a]atrim=0:{total:.2f},afade=t=in:d=1,afade=t=out:st={total - 3:.2f}:d=3[aout]")
    args += ["-i", MUSIC, "-filter_complex", ";".join(flt), "-map", f"[{last}]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{total:.2f}", OUT]
    subprocess.run(args, check=True)
    print(f"{OUT}: {total:.1f} s, {len(frames) - 2} scén")


main()
