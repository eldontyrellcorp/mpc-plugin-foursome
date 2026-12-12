#!/usr/bin/env python3
"""analyse_presets.py - objective numbers for every rendered program (build/render/*.wav, from tests/preset_render).

    python3 tools/analyse_presets.py [dir] [--png out.png name-fragment ...]

Columns: rms (dBFS), peak, centroid (Hz), share of energy above 6 kHz and below 40 Hz, spectral flatness 100 Hz-8 kHz
(0 = a clean tone, 1 = noise), pitch clarity (normalised autocorrelation, 1 = periodic) and the level wobble in dB.
"""
import glob, os, sys, wave
import numpy as np

def load(p):
    w = wave.open(p); n = w.getnframes(); sr = w.getframerate()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, 2).astype(np.float64) / 32768.0
    return a, sr

def metrics(a, sr):
    m = a.mean(axis=1)
    W = int(0.4 * sr); best, bi = -1, 0
    for i in range(0, int(1.9 * sr) - W, int(0.05 * sr)):
        e = np.sum(m[i:i + W] ** 2)
        if e > best: best, bi = e, i
    x = m[bi:bi + W]
    if len(x) < 100: return None
    rms = np.sqrt(np.mean(x ** 2)); pk = np.max(np.abs(a))
    win = np.hanning(len(x)); S = np.abs(np.fft.rfft(x * win)) ** 2; f = np.fft.rfftfreq(len(x), 1 / sr)
    tot = S.sum() + 1e-20
    cen = (f * S).sum() / tot
    hf = S[f > 6000].sum() / tot; lf = S[f < 40].sum() / tot
    band = S[(f > 100) & (f < 8000)] + 1e-20
    flat = np.exp(np.mean(np.log(band))) / np.mean(band)
    seg = x[: int(0.4 * sr)]; seg = seg - seg.mean()
    b1k = 10 * np.log10(S[f > 1000].sum() / tot + 1e-12)
    ac = np.correlate(seg, seg, 'full')[len(seg) - 1:]; ac /= (ac[0] + 1e-20)
    lo, hi = int(sr / 400), int(sr / 33)
    clar = ac[lo:hi].max()
    wob = 0.0
    return dict(b1k=b1k, rms=20 * np.log10(rms + 1e-9), pk=pk, cen=cen, hf=hf, lf=lf, flat=flat, clar=clar, wob=wob)

def main():
    args = sys.argv[1:]
    d = args[0] if args and not args[0].startswith('--') else 'build/render'
    rows = []
    for p in sorted(glob.glob(os.path.join(d, '*.wav'))):
        a, sr = load(p); m = metrics(a, sr)
        if m: rows.append((os.path.basename(p)[3:-4], m, a, sr))
    print('%-18s %6s %5s %6s %5s %5s %5s %5s %6s' % ('program', 'rms', 'peak', 'cent', 'hf%', 'lf%', 'flat', 'clar', '>1k dB'))
    for n, m, *_ in rows:
        flag = []
        if m['hf'] > 0.10: flag.append('HARSH')
        if m['lf'] > 0.25: flag.append('RUMBLE')
        if m['clar'] < 0.35 and m['flat'] < 0.25: flag.append('UNCLEAR')
        if m['pk'] > 0.9: flag.append('HOT')
        print('%-18s %6.1f %5.2f %6.0f %5.1f %5.1f %5.2f %5.2f %6.1f  %s' % (n, m['rms'], m['pk'], m['cen'], 100 * m['hf'], 100 * m['lf'], m['flat'], m['clar'], m['b1k'], ' '.join(flag)))
    if '--png' in args:
        from PIL import Image, ImageDraw
        i = args.index('--png'); out = args[i + 1]; frags = args[i + 2:]
        sel = [r for r in rows if any(fr.lower() in r[0].lower() for fr in frags)] if frags else rows[:12]
        cols = 3; tw, th = 560, 250
        img = Image.new('RGB', (cols * tw, ((len(sel) + cols - 1) // cols) * th), (0, 0, 0))
        for k, (n, m, a, sr) in enumerate(sel):
            x = a.mean(axis=1)[: int(2.4 * sr)]
            N, hop = 2048, 512
            frames = [np.abs(np.fft.rfft(x[j:j + N] * np.hanning(N))) for j in range(0, len(x) - N, hop)]
            S = 20 * np.log10(np.array(frames).T + 1e-9)
            fmax = int(12000 / (sr / N)); S = S[:fmax][::-1]
            v = np.clip((S + 100) / 80.0, 0, 1)
            rgb = np.stack([np.clip(v * 2.0, 0, 1), np.clip(v * 2.0 - 0.6, 0, 1), np.clip(v * 3 - 2, 0, 1)], -1)
            t = Image.fromarray((rgb * 255).astype(np.uint8)).resize((tw - 4, th - 22), Image.BILINEAR)
            img.paste(t, ((k % cols) * tw + 2, (k // cols) * th + 20))
            ImageDraw.Draw(img).text(((k % cols) * tw + 6, (k // cols) * th + 4), '%s  (0-12 kHz, 2.4 s)' % n, fill=(255, 255, 255))
        img.save(out)
main()
