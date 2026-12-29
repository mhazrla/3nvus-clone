#!/usr/bin/env python3
"""
Automated Behavioral Delivery Gate v2 for HyperFrames 9:16 Islamic Motion Graphics.
Checks HTML/CSS render safety, GSAP immediateRender traps, cue word limits,
PNG asset hygiene (detached floating blobs & floor baseline), and Audio/SFX DSP.

Usage:
    python scripts/qc_gate.py .
Exits with code 0 only if ALL checks PASS.
"""

import re
import sys
import wave
from pathlib import Path
import numpy as np

try:
    from PIL import Image
    from scipy import ndimage
    HAS_IMG_CHECK = True
except ImportError:
    HAS_IMG_CHECK = False


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def check_gsap_immediate_render(html: str) -> list[str]:
    issues = []
    # Match tl.fromTo(sel, {from}, {to}, pos)
    pattern = re.compile(
        r"tl\.fromTo\(\s*(['\"][^'\"]+['\"]|[A-Za-z0-9_$.]+)\s*,\s*\{([^}]*)\}\s*,\s*\{([^}]*)\}\s*,\s*([^)]+)\)",
        re.S,
    )
    for m in pattern.finditer(html):
        sel, from_vars, to_vars, pos = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        # Position 0 or 0.0 is allowed without immediateRender: false
        if re.fullmatch(r"0(?:\.0+)?", pos):
            continue
        if "immediateRender" not in to_vars:
            issues.append(
                f"GSAP trap: tl.fromTo({sel}, ..., {pos}) tanpa 'immediateRender: false' (rawan bocor tampil di t=0)."
            )
    return issues


def check_png_hygiene(proj_dir: Path, refs: set[str]) -> tuple[list[str], list[str]]:
    failures = []
    warnings = []
    if not HAS_IMG_CHECK:
        warnings.append("Pillow/SciPy tidak tersedia; pengecekan hygiene PNG dilewati.")
        return failures, warnings

    static_prop_keywords = ("stone", "rock", "wall", "ground", "table", "sack")
    effect_keywords = ("water-", "splash", "spray", "ripple", "drop", "spark", "particle", "bang")

    for ref in sorted(refs):
        if not ref.lower().endswith(".png"):
            continue
        p = proj_dir / ref
        if not p.exists():
            continue
        im = Image.open(p).convert("RGBA")
        arr = np.array(im)
        a = arr[:, :, 3]
        if a.min() == 255:
            failures.append(f"{ref} tidak punya transparansi (opaque penuh / baked background).")
            continue

        fname = p.name.lower()
        # Check for detached floating blobs far above main body on static props (e.g. baked water drop in stone.png)
        if any(k in fname for k in static_prop_keywords) and not any(k in fname for k in effect_keywords):
            labeled, ncomp = ndimage.label(a > 20)
            if ncomp > 1:
                comps = []
                for cid in range(1, ncomp + 1):
                    ys, xs = np.where(labeled == cid)
                    if len(xs) >= 150:
                        comps.append((len(xs), int(ys.min()), int(ys.max()), cid))
                comps.sort(reverse=True)
                if len(comps) >= 2:
                    main_area, main_y0, main_y1, _ = comps[0]
                    for area, y0, y1, _ in comps[1:]:
                        gap_above = main_y0 - y1
                        if gap_above >= 20 and area < main_area * 0.15:
                            failures.append(
                                f"{ref} memiliki objek kecil melayang terpisah {gap_above}px di atas bodi utama "
                                f"(area={area}px) — kemungkinan elemen gerak menempel (baked), bersihkan & pisahkan asetnya."
                            )

        # Warn if a non-effect actor has excessive bottom transparent gap (> 25px) that breaks floor alignment
        if not any(k in fname for k in effect_keywords) and "medallion" not in fname and "seal" not in fname:
            ys = np.where(a > 20)[0]
            if len(ys):
                pad_bot = im.height - 1 - int(ys.max())
                if pad_bot > 25:
                    warnings.append(f"{ref} punya padding bawah {pad_bot}px (sebaiknya auto-crop <= 6px agar menapak lantai).")

    return failures, warnings


def check_project(proj_dir: Path) -> int:
    failures: list[str] = []
    warnings: list[str] = []

    html_path = proj_dir / "index.html"
    if not html_path.exists():
        print("FAIL: index.html tidak ditemukan.")
        return 1

    html = html_path.read_text(encoding="utf-8")

    # 1. Render safety & anti-slop
    if "blur(" in html:
        failures.append("Ditemukan 'blur(' di index.html (rawan crash software capture Chromium).")
    if "will-change" in html:
        failures.append("Ditemukan 'will-change' di index.html (boros memori software capture).")
    if "backdrop-filter" in html or "id-pill" in html:
        failures.append("Ditemukan container/pill/backdrop-filter pada terjemahan (melanggar anti-slop).")
    if 'window.__timelines["main"]' not in html and "window.__timelines['main']" not in html:
        failures.append('Hook window.__timelines["main"] tidak ditemukan.')

    # 2. GSAP immediateRender safety check
    failures.extend(check_gsap_immediate_render(html))

    # 3. Cue word count (1-3 words max) & highlight presence
    cue_blocks = re.findall(r'<div class="ar-line[^"]*">(.*?)</div>', html, re.S)
    if not cue_blocks:
        cue_blocks = re.findall(r'<div class="ar"[^>]*>(.*?)</div>', html, re.S)
    if not cue_blocks:
        failures.append("Tidak ditemukan blok teks Arab (.ar-line / .ar).")
    else:
        highlighted = 0
        for idx, blk in enumerate(cue_blocks):
            words = re.findall(r'<span class="w[^"]*">([^<]+)</span>', blk)
            if words and len(words) > 3:
                failures.append(f"Cue #{idx} memiliki {len(words)} kata (batas maksimal 3 kata per frame).")
            if "gold" in blk or "coral" in blk:
                highlighted += 1
        if highlighted < len(cue_blocks) * 0.7:
            failures.append(f"Highlight kata kunci kurang ({highlighted}/{len(cue_blocks)} cue).")

    # 4. Asset references + PNG hygiene
    refs = set(re.findall(r'(?:src\s*=\s*|url\()\s*["\']?(assets/[^"\'\)\s>]+)', html))
    for ref in sorted(refs):
        if not (proj_dir / ref).exists():
            failures.append(f"Aset hilang: {ref}")
    png_fail, png_warn = check_png_hygiene(proj_dir, refs)
    failures.extend(png_fail)
    warnings.extend(png_warn)

    # 5. Audio duration sync + SFX DSP gate
    audio_path = proj_dir / "assets" / "audio.wav"
    sfx_path = proj_dir / "assets" / "sfx.wav"
    durs_html = [float(d) for d in re.findall(r'data-duration="([0-9.]+)"', html)]

    if not audio_path.exists():
        failures.append("assets/audio.wav tidak ditemukan.")
    else:
        aud, sr_a = read_wav(audio_path)
        aud_dur = len(aud) / sr_a
        for d in durs_html:
            if abs(d - aud_dur) > 0.08:
                failures.append(f"Mismatch durasi: HTML data-duration={d:.2f}s vs audio.wav={aud_dur:.2f}s.")
        clipped = int(np.sum(np.abs(aud) >= 0.99))
        if clipped > 0:
            failures.append(f"assets/audio.wav mengalami hard clipping ({clipped} sampel >= 0.99).")

        if sfx_path.exists():
            sfx, sr_s = read_wav(sfx_path)
            sfx_rms = float(np.sqrt(np.mean(sfx**2)))
            aud_rms = float(np.sqrt(np.mean(aud**2)))
            sfx_peak = float(np.max(np.abs(sfx)))
            sfx_clipped = int(np.sum(np.abs(sfx) >= 0.99))
            db_rel = 20 * np.log10((sfx_rms + 1e-9) / (aud_rms + 1e-9))

            spec = np.abs(np.fft.rfft(sfx))
            freqs = np.fft.rfftfreq(len(sfx), 1.0 / sr_s)
            centroid = float(np.sum(freqs * spec) / (np.sum(spec) + 1e-9))
            tonality = float(np.max(spec) / (np.mean(spec) + 1e-9))

            print(f"[AUDIO QC] dur={aud_dur:.2f}s | mix_peak={np.max(np.abs(aud)):.3f} | clip={clipped}")
            print(f"[SFX   QC] peak={sfx_peak:.3f} | rel_to_mix={db_rel:+.1f} dB | centroid={centroid:.0f} Hz | tonality={tonality:.1f}")

            if sfx_clipped > 0:
                failures.append(f"assets/sfx.wav clipping ({sfx_clipped} sampel).")
            if sfx_peak > 0.42:
                failures.append(f"Peak SFX terlalu keras ({sfx_peak:.2f} > 0.42).")
            if db_rel > -10.0:
                failures.append(f"SFX terlalu keras dibanding VO ({db_rel:+.1f} dB; target <= -12 dB).")
            if centroid > 2200:
                failures.append(f"SFX terlalu tajam/desis noise (spectral centroid {centroid:.0f} Hz > 2200 Hz).")
            if tonality > 450:
                failures.append(f"Terdeteksi dengung sinus/nada murni di SFX (tonality {tonality:.0f} > 450).")
        else:
            warnings.append("assets/sfx.wav terpisah tidak ditemukan (hanya cek audio.wav gabungan).")

    # 6. Anti-pattern check: generic per-beat actor reset loop
    if re.search(r'function\s+beat\s*\(.*?\)\s*\{', html) and 'tl.set(a,{opacity:0},nxt)' in html:
        failures.append("Terdeteksi pola loop beat() generik yang me-reset aktor setiap beat (karakter melompat).")

    print("\n=== AUTOMATED DELIVERY GATE REPORT (v2) ===")
    if warnings:
        for w in warnings:
            print(f"  WARN: {w}")
    if failures:
        for f in failures:
            print(f"  FAIL: {f}")
        print(f"\nRESULT: FAIL ({len(failures)} pelanggaran)")
        return 1

    print("  ALL CHECKS PASSED (0 error)")
    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    sys.exit(check_project(target))
