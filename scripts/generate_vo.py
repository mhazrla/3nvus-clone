#!/usr/bin/env python3
"""Generate Gemini TTS (Charon) voiceover, non-musical SFX, and cues.json from episode.json."""

import argparse
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
EPISODE_PATH = ROOT / "episode.json"
ASSETS = ROOT / "assets"
RAW_DIR = ROOT / "vo_raw"

MODEL = "gemini-2.5-flash-preview-tts"
SAMPLE_RATE = 24000

STYLE_PROMPTS = {
    "story": (
        "Read this Classical Arabic narration in a warm, calm, storytelling tone "
        "with clear articulation and natural pauses. Pronounce every harakat accurately: "
    ),
    "hadith": (
        "Read this Prophetic Hadith in Classical Arabic with solemn reverence, "
        "measured pacing, and crystal-clear tajwid-grade pronunciation of Allah and "
        "sallallahu alaihi wa sallam: "
    ),
    "closing": (
        "Read this Classical Arabic conclusion with calm authority and reflective gravity: "
    ),
}

STUDIO_FILTER = (
    "highpass=f=85,"
    "equalizer=f=160:t=q:w=1.2:g=2.5,"
    "equalizer=f=3200:t=q:w=1.5:g=1.5,"
    "acompressor=threshold=-18dB:ratio=3:attack=5:release=60,"
    "aecho=0.8:0.88:35:0.12,"
    "loudnorm=I=-16:TP=-1.5:LRA=7"
)

SILENCE_TRIM = (
    "silenceremove=start_periods=1:start_threshold=-36dB:"
    "stop_periods=-1:stop_duration=0.05:stop_threshold=-36dB"
)


def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {' '.join(cmd)}\n{res.stderr}")


def read_wav_f32(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if nch > 1:
        data = data.reshape(-1, nch).mean(axis=1)
    return data, sr


def write_wav_f32(path: Path, data: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    clipped = np.clip(data, -0.99, 0.99)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def find_sub_cues(samples: np.ndarray, sr: int, n_beats: int) -> list[tuple[float, float]]:
    """Split a segment audio array into n_beats sub-intervals using quietest pause valleys."""
    total_dur = len(samples) / sr
    if n_beats <= 1:
        return [(0.0, total_dur)]

    win = max(1, int(0.02 * sr))
    n_frames = len(samples) // win
    if n_frames < n_beats * 4:
        step = total_dur / n_beats
        return [(i * step, (i + 1) * step) for i in range(n_beats)]

    rms = np.sqrt(np.mean(samples[: n_frames * win].reshape(n_frames, win) ** 2, axis=1) + 1e-12)
    cuts = [0.0]
    for i in range(1, n_beats):
        target = (i / n_beats) * total_dur
        lo_t = max(cuts[-1] + 0.35, target - 0.55)
        hi_t = min(total_dur - (n_beats - i) * 0.35, target + 0.55)
        lo_idx = max(0, min(n_frames - 1, int(lo_t / 0.02)))
        hi_idx = max(lo_idx + 1, min(n_frames, int(hi_t / 0.02)))
        best_idx = lo_idx + int(np.argmin(rms[lo_idx:hi_idx]))
        cuts.append(round(best_idx * 0.02, 3))
    cuts.append(round(total_dur, 3))
    return [(cuts[i], cuts[i + 1]) for i in range(n_beats)]


def synth_gemini_tts(client: genai.Client, text: str, style: str, voice: str, out_raw: Path) -> None:
    prompt = STYLE_PROMPTS.get(style, STYLE_PROMPTS["story"]) + text
    resp = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                )
            ),
        ),
    )
    part = resp.candidates[0].content.parts[0]
    pcm_bytes = part.inline_data.data
    with wave.open(str(out_raw), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)


_PLACEHOLDER_PREFIXES = ("your_", "masukkan_", "replace_", "changeme")


def load_dotenv(dotenv_path: Path) -> None:
    """Load KEY=VALUE pairs from .env without overwriting existing environment variables."""
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1].strip()
        if key and key not in os.environ:
            os.environ[key] = val


def _is_usable_key(val: str) -> bool:
    v = val.strip()
    if not v:
        return False
    low = v.lower()
    return not any(low.startswith(p) for p in _PLACEHOLDER_PREFIXES)


def load_api_keys() -> list[str]:
    """Collect deduplicated Gemini API keys in priority order:
    1. GEMINI_API_KEYS (comma-separated)
    2. GEMINI_API_KEY
    3. GEMINI_API_KEY_1, GEMINI_API_KEY_2, GEMINI_API_KEY_3, ...
    """
    ordered: list[str] = []
    seen: set[str] = set()

    def add(k: str) -> None:
        k = k.strip()
        if _is_usable_key(k) and k not in seen:
            seen.add(k)
            ordered.append(k)

    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi:
        for item in multi.split(","):
            add(item)

    add(os.environ.get("GEMINI_API_KEY", ""))

    numbered: list[tuple[int, str]] = []
    for env_k, env_v in os.environ.items():
        m = re.match(r"^GEMINI_API_KEY_(\d+)$", env_k)
        if m:
            numbered.append((int(m.group(1)), env_v))
    for _, env_v in sorted(numbered, key=lambda pair: pair[0]):
        add(env_v)

    return ordered


class GeminiKeyPool:
    """Manages automatic fallback across multiple Gemini API keys."""

    FALLBACK_MARKERS = (
        "429",
        "resource_exhausted",
        "quota",
        "rate limit",
        "ratelimit",
        "exhausted",
        "api_key_invalid",
        "permission_denied",
        "403",
        "unauthorized",
        "401",
    )

    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        self.idx = 0
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(api_key=self.keys[self.idx])
        return self._client

    def synth(self, text: str, style: str, voice: str, out_raw: Path) -> None:
        total = len(self.keys)
        last_err: Exception | None = None
        while self.idx < total:
            try:
                client = self._get_client()
                synth_gemini_tts(client, text, style, voice, out_raw)
                return
            except Exception as exc:
                last_err = exc
                short_err = str(exc).splitlines()[0][:140]
                err_low = str(exc).lower()
                is_api_or_quota = any(m in err_low for m in self.FALLBACK_MARKERS) or "genai" in type(exc).__module__.lower()
                if not is_api_or_quota:
                    raise
                if self.idx + 1 < total:
                    print(
                        f"[KEY] Key #{self.idx + 1}/{total} gagal ({short_err}), "
                        f"pindah ke Key #{self.idx + 2}..."
                    )
                    self.idx += 1
                    self._client = None
                else:
                    break
        raise RuntimeError(
            f"Semua {total} Gemini API key gagal/habis kuota. Error terakhir: {last_err}"
        )


# --- Non-musical organic SFX generators (no tonal chimes/synths) ---
def _bandlimited_noise(n: int, rng: np.random.Generator, low_pass_alpha: float = 0.22) -> np.ndarray:
    x = rng.standard_normal(n).astype(np.float32)
    y = np.zeros_like(x)
    acc = 0.0
    for i in range(n):
        acc += low_pass_alpha * (float(x[i]) - acc)
        y[i] = acc
    peak = np.max(np.abs(y)) + 1e-6
    return y / peak


def sfx_whoosh_air(sr: int = SAMPLE_RATE, dur: float = 0.34, seed: int = 11) -> np.ndarray:
    n = int(dur * sr)
    t = np.linspace(0, 1, n, dtype=np.float32)
    env = np.sin(np.pi * t) ** 1.6
    noise = _bandlimited_noise(n, np.random.default_rng(seed), 0.18)
    return noise * env * 0.24


def sfx_zoom_swoosh(sr: int = SAMPLE_RATE, dur: float = 0.42, seed: int = 22) -> np.ndarray:
    n = int(dur * sr)
    t = np.linspace(0, 1, n, dtype=np.float32)
    env = (t ** 0.7) * ((1.0 - t) ** 1.4) * 3.2
    noise = _bandlimited_noise(n, np.random.default_rng(seed), 0.14)
    return np.clip(noise * env * 0.22, -0.35, 0.35)


def sfx_shimmer_swell(sr: int = SAMPLE_RATE, dur: float = 0.48, seed: int = 33) -> np.ndarray:
    n = int(dur * sr)
    t = np.linspace(0, 1, n, dtype=np.float32)
    env = np.sin(np.pi * t) ** 1.3
    noise = _bandlimited_noise(n, np.random.default_rng(seed), 0.32)
    return noise * env * 0.18


def sfx_ember_crackle(sr: int = SAMPLE_RATE, dur: float = 0.40, seed: int = 44) -> np.ndarray:
    n = int(dur * sr)
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, n, dtype=np.float32)
    base = _bandlimited_noise(n, rng, 0.15) * np.sin(np.pi * t) * 0.16
    pops = (rng.random(n) > 0.996).astype(np.float32) * rng.uniform(0.1, 0.25, n).astype(np.float32)
    return base + pops


def sfx_sub_punch(sr: int = SAMPLE_RATE, dur: float = 0.22) -> np.ndarray:
    n = int(dur * sr)
    t = np.linspace(0, dur, n, dtype=np.float32)
    freq = 95.0 * np.exp(-t * 14.0) + 38.0
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = np.exp(-t * 18.0) * (1.0 - np.exp(-t * 240.0))
    return np.sin(phase).astype(np.float32) * env * 0.30


def sfx_endcard_rise(sr: int = SAMPLE_RATE, dur: float = 0.65, seed: int = 55) -> np.ndarray:
    n = int(dur * sr)
    t = np.linspace(0, 1, n, dtype=np.float32)
    env = (t ** 1.2) * np.exp(-((t - 0.72) ** 2) / 0.08)
    noise = _bandlimited_noise(n, np.random.default_rng(seed), 0.20)
    return np.clip(noise * env * 0.24, -0.35, 0.35)


def pick_sfx(transition: str, bg: str, shake: bool) -> np.ndarray:
    if shake:
        return sfx_sub_punch() + np.pad(sfx_whoosh_air(), (0, max(0, 0)))[: len(sfx_sub_punch())]
    if bg == "ember":
        return sfx_ember_crackle()
    if bg == "enlighten":
        return sfx_shimmer_swell()
    if transition in ("zoom_through", "zoom_out", "rise"):
        return sfx_zoom_swoosh()
    return sfx_whoosh_air()


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Gemini TTS VO + SFX + cues.json")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate semua segmen VO walaupun *_raw.wav sudah ada.",
    )
    args = parser.parse_args()

    if not EPISODE_PATH.exists():
        print(f"ERROR: {EPISODE_PATH} not found.", file=sys.stderr)
        return 1

    load_dotenv(ROOT / ".env")
    keys = load_api_keys()
    if not keys:
        print(
            "ERROR: Tidak ada GEMINI_API_KEY yang valid di environment atau .env.",
            file=sys.stderr,
        )
        return 1

    print(f"[KEY] Loaded {len(keys)} Gemini API key(s) (auto-fallback aktif).")

    episode = json.loads(EPISODE_PATH.read_text(encoding="utf-8"))
    voice = episode.get("voice", "Charon")
    fps = int(episode.get("fps", 30))
    width = int(episode.get("width", 1080))
    height = int(episode.get("height", 1920))
    endcard_dur = float(episode.get("endcard_duration", 3.5))

    ASSETS.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    pool = GeminiKeyPool(keys)

    vo_chunks: list[np.ndarray] = []
    cues: list[dict] = []
    cursor = 0.25  # brief opening breath
    vo_chunks.append(np.zeros(int(cursor * SAMPLE_RATE), dtype=np.float32))

    for seg in episode["segments"]:
        seg_id = seg["id"]
        raw_wav = RAW_DIR / f"{seg_id}_raw.wav"
        clean_wav = RAW_DIR / f"{seg_id}_clean.wav"

        if raw_wav.exists() and raw_wav.stat().st_size > 44 and not args.force:
            print(f"[CACHE] Reusing {seg_id}_raw.wav")
        else:
            print(f"[TTS] Synthesizing {seg_id} ({voice}, Key #{pool.idx + 1}/{len(keys)})...")
            pool.synth(seg["vo_text"], seg.get("style", "story"), voice, raw_wav)
        run_ffmpeg([
            "-i", str(raw_wav),
            "-af", f"{SILENCE_TRIM},{STUDIO_FILTER}",
            "-ar", str(SAMPLE_RATE), "-ac", "1",
            str(clean_wav),
        ])

        seg_samples, sr = read_wav_f32(clean_wav)
        beats = seg["beats"]
        intervals = find_sub_cues(seg_samples, sr, len(beats))

        for beat, (rel_s, rel_e) in zip(beats, intervals):
            cues.append({
                "id": beat["id"],
                "segment_id": seg_id,
                "start": round(cursor + rel_s, 3),
                "end": round(cursor + rel_e, 3),
                "transition": beat.get("transition", "whip_left"),
                "bg": beat.get("bg", "story"),
                "shake": bool(beat.get("shake", False)),
            })

        vo_chunks.append(seg_samples)
        cursor += len(seg_samples) / sr

        gap = float(seg.get("gap_after", 0.18))
        if gap > 0:
            vo_chunks.append(np.zeros(int(gap * SAMPLE_RATE), dtype=np.float32))
            cursor += gap

    vo_end = round(cursor, 3)
    total_dur = round(vo_end + endcard_dur, 3)

    # Pad VO track to total duration
    vo_full = np.concatenate(vo_chunks)
    total_samples = int(total_dur * SAMPLE_RATE)
    if len(vo_full) < total_samples:
        vo_full = np.pad(vo_full, (0, total_samples - len(vo_full)))
    else:
        vo_full = vo_full[:total_samples]

    vo_clean_path = ASSETS / "vo_clean.wav"
    write_wav_f32(vo_clean_path, vo_full, SAMPLE_RATE)

    # Build non-musical SFX track aligned to beat starts + endcard
    sfx_track = np.zeros(total_samples, dtype=np.float32)
    for cue in cues:
        clip = pick_sfx(cue["transition"], cue["bg"], cue["shake"])
        idx = max(0, int((cue["start"] - 0.04) * SAMPLE_RATE))
        end_idx = min(total_samples, idx + len(clip))
        sfx_track[idx:end_idx] += clip[: end_idx - idx]

    ec_clip = sfx_endcard_rise()
    ec_idx = max(0, int((vo_end - 0.05) * SAMPLE_RATE))
    ec_end = min(total_samples, ec_idx + len(ec_clip))
    sfx_track[ec_idx:ec_end] += ec_clip[: ec_end - ec_idx]

    sfx_track = np.clip(sfx_track, -0.40, 0.40)
    sfx_path = ASSETS / "sfx.wav"
    write_wav_f32(sfx_path, sfx_track, SAMPLE_RATE)

    # Mix final audio.wav
    audio_path = ASSETS / "audio.wav"
    run_ffmpeg([
        "-i", str(vo_clean_path),
        "-i", str(sfx_path),
        "-filter_complex", "[0:a]volume=1.0[v];[1:a]volume=0.85[s];[v][s]amix=inputs=2:duration=first:normalize=0",
        "-ar", str(SAMPLE_RATE), "-ac", "1",
        str(audio_path),
    ])

    cues_payload = {
        "voice": voice,
        "model": MODEL,
        "vo_end": vo_end,
        "endcard_start": vo_end,
        "total_duration": total_dur,
        "cues": cues,
    }
    (ROOT / "cues.json").write_text(json.dumps(cues_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    meta_payload = {
        "project_name": episode.get("project_name", ROOT.name),
        "title": episode.get("title", ""),
        "fps": fps,
        "width": width,
        "height": height,
        "duration": total_dur,
        "voice": voice,
        "model": MODEL,
    }
    (ROOT / "meta.json").write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    hf_payload = {
        "format": "html",
        "entry": "index.html",
        "width": width,
        "height": height,
        "fps": fps,
        "duration": total_dur,
    }
    (ROOT / "hyperframes.json").write_text(json.dumps(hf_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[DONE] Generated VO + SFX + cues.json ({total_dur}s, {len(cues)} beats).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
