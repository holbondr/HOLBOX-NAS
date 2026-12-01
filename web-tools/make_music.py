#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Vlastní hudební podklad k videím (syntéza v numpy, 110 BPM, Am–F–C–G) – bez cizích licencí. Použití: make_music.py <délka-s> <výstup.wav>
import numpy as np, sys, wave
SR = 44100; BPM = 110; BEAT = 60 / BPM; BAR = 4 * BEAT
DUR = float(sys.argv[1]); OUT = sys.argv[2]
N = int(DUR * SR); L = np.zeros(N); R = np.zeros(N)
rng = np.random.default_rng(7)
def hz(m): return 440 * 2 ** ((m - 69) / 12)
# Am – F – C – G (MIDI chord tones)
CH = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
ROOT = [45, 41, 48, 43]
def add(buf, start, sig, gain=1.0):
    i = int(start * SR)
    if i >= N: return
    sig = sig[: N - i]; buf[i:i + len(sig)] += sig * gain
def env(n, a, d):
    t = np.arange(n) / SR; e = np.minimum(1, t / a) * np.exp(-t / d); return e
def lp(x, a):                       # jednopólový dolní propust
    y = np.empty_like(x); s = 0.0
    for i in range(len(x)): s += a * (x[i] - s); y[i] = s
    return y
nbars = int(np.ceil(DUR / BAR))
end_bar = nbars - 1
for b in range(nbars):
    t0 = b * BAR; c = CH[b % 4]; r = ROOT[b % 4]
    full = 2 <= b < end_bar        # první 2 takty jen plocha, poslední takt dozvuk
    # pad: rozladěné pily přes LP, pomalý náběh
    n = int(BAR * SR * 1.05); t = np.arange(n) / SR
    pad = np.zeros(n)
    for m in c + (c[0] + 12,):
        for det in (-0.12, 0.12):
            f = hz(m) * 2 ** (det / 12)
            pad += 2 * ((t * f) % 1) - 1
    pad = lp(pad, 0.035) * (np.minimum(1, t / 0.6) * np.minimum(1, (n / SR - t) / 0.4))
    add(L, t0, pad, 0.035); add(R, t0, np.roll(pad, 300), 0.035)
    # basa
    if b >= 2 and b < end_bar:
        for k in range(8):
            n2 = int(BEAT / 2 * SR); t2 = np.arange(n2) / SR
            sig = np.sin(2 * np.pi * hz(r - 12 + (12 if k % 4 == 3 else 0)) * t2) * env(n2, 0.005, 0.18)
            add(L, t0 + k * BEAT / 2, sig, 0.22); add(R, t0 + k * BEAT / 2, sig, 0.22)
    # arpeggio (šestnáctiny), střídavě L/R s ozvěnou
    if b >= 1 and b < end_bar:
        seq = [c[0], c[1], c[2], c[0] + 12, c[2], c[1], c[0] + 12, c[2] + 12]
        for k in range(16):
            m = seq[k % 8] + 12
            n3 = int(0.35 * SR); t3 = np.arange(n3) / SR
            sig = (np.sin(2 * np.pi * hz(m) * t3) + 0.3 * np.sin(4 * np.pi * hz(m) * t3)) * env(n3, 0.003, 0.09)
            st = t0 + k * BEAT / 4; g = 0.06 if b >= 2 else 0.04
            pan = 0.65 if k % 2 else 0.35
            add(L, st, sig, g * (1 - pan) * 2); add(R, st, sig, g * pan * 2)
            add(R, st + BEAT * 0.75, sig, g * 0.5); add(L, st + BEAT * 1.5, sig, g * 0.25)
    # bicí
    if full:
        for k in range(4):
            n4 = int(0.4 * SR); t4 = np.arange(n4) / SR
            f = 50 + 90 * np.exp(-t4 / 0.04)
            kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t4 / 0.16)
            add(L, t0 + k * BEAT, kick, 0.45); add(R, t0 + k * BEAT, kick, 0.45)
            n5 = int(0.06 * SR)
            hat = np.diff(rng.standard_normal(n5 + 1)) * np.exp(-np.arange(n5) / SR / 0.015)
            add(L, t0 + k * BEAT + BEAT / 2, hat, 0.05); add(R, t0 + k * BEAT + BEAT / 2, hat, 0.07)
            if k in (1, 3):
                n6 = int(0.25 * SR); t6 = np.arange(n6) / SR
                clap = lp(rng.standard_normal(n6), 0.5) * np.exp(-t6 / 0.06)
                add(L, t0 + k * BEAT, clap, 0.10); add(R, t0 + k * BEAT, clap, 0.10)
# zeslabení na konci + měkké omezení
t = np.arange(N) / SR
fade = np.clip((DUR - t) / 3.0, 0, 1) * np.clip(t / 1.0, 0, 1)
L *= fade; R *= fade
mx = max(np.abs(L).max(), np.abs(R).max())
L = np.tanh(1.2 * L / mx) / np.tanh(1.2) * 0.85; R = np.tanh(1.2 * R / mx) / np.tanh(1.2) * 0.85
pcm = (np.stack([L, R], 1) * 32767).astype(np.int16)
w = wave.open(OUT, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes()); w.close()
print(OUT, DUR)
