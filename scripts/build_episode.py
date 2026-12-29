#!/usr/bin/env python3
"""Build index.html, meta.json, and hyperframes.json from episode.json (+ cues.json if present)."""

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EPISODE_PATH = ROOT / "episode.json"
CUES_PATH = ROOT / "cues.json"


def estimate_cues(episode: dict) -> tuple[list[dict], float, float]:
    """Fallback estimated timings when cues.json has not been generated yet."""
    cues: list[dict] = []
    cursor = 0.25
    for seg in episode["segments"]:
        for beat in seg["beats"]:
            dur = max(2.2, len(beat.get("ar_words", [])) * 0.9)
            cues.append({
                "id": beat["id"],
                "segment_id": seg["id"],
                "start": round(cursor, 3),
                "end": round(cursor + dur, 3),
                "transition": beat.get("transition", "whip_left"),
                "bg": beat.get("bg", "story"),
                "shake": bool(beat.get("shake", False)),
            })
            cursor += dur
        cursor += float(seg.get("gap_after", 0.18))
    vo_end = round(cursor, 3)
    endcard_dur = float(episode.get("endcard_duration", 3.5))
    return cues, vo_end, round(vo_end + endcard_dur, 3)


def render_beat_html(beat: dict) -> str:
    bid = html.escape(beat["id"])
    layout = beat.get("layout", "center")
    ar_html = " ".join(
        f'<span class="w {html.escape(w.get("cls", "w-cream"))}">{html.escape(w["t"])}</span>'
        for w in beat.get("ar_words", [])
    )
    tr_html = html.escape(beat.get("tr", ""))
    return (
        f'      <div id="cue-{bid}" class="cue layout-{html.escape(layout)}">\n'
        f'        <div class="ar-line" dir="rtl">{ar_html}</div>\n'
        f'        <div class="tr-line">{tr_html}</div>\n'
        f'      </div>'
    )


def render_actor_html(beat: dict) -> str:
    actor_img = beat.get("actor_img")
    if not actor_img:
        return ""
    img_path = ROOT / actor_img
    if not img_path.exists():
        return ""
    bid = html.escape(beat["id"])
    return (
        f'      <div id="actor-{bid}" class="actor">\n'
        f'        <img src="{html.escape(actor_img)}" alt="{bid}" />\n'
        f'      </div>'
    )


def build_html(episode: dict, cues_list: list[dict], vo_end: float, total_dur: float) -> str:
    cue_map = {c["id"]: c for c in cues_list}
    beats_flat: list[dict] = []
    for seg in episode["segments"]:
        for b in seg["beats"]:
            c = cue_map.get(b["id"], {})
            beats_flat.append({
                **b,
                "start": c.get("start", 0.0),
                "end": c.get("end", 2.5),
            })

    cues_html = "\n".join(render_beat_html(b) for b in beats_flat)
    actors_html = "\n".join(x for x in (render_actor_html(b) for b in beats_flat) if x)

    endcard = episode.get("endcard", {})
    title = html.escape(episode.get("title", "Hadith Reel"))
    brand = html.escape(endcard.get("brand", "AT-TADZKIRAH TV"))
    handle = html.escape(endcard.get("handle", "@attadzkirahtv"))
    theme_label = html.escape(endcard.get("theme_label", "TEMA KAJIAN"))
    theme_ar = html.escape(endcard.get("theme_ar", ""))
    quote_ar = html.escape(endcard.get("quote_ar", ""))
    quote_tr = html.escape(endcard.get("quote_tr", ""))
    source = html.escape(endcard.get("source", ""))

    audio_tag = ""
    if (ROOT / "assets" / "audio.wav").exists():
        audio_tag = '  <audio id="vo-audio" src="assets/audio.wav" preload="auto" data-track="master"></audio>\n'

    beats_js = json.dumps(
        [
            {
                "id": b["id"],
                "start": b["start"],
                "end": b["end"],
                "bg": b.get("bg", "story"),
                "transition": b.get("transition", "whip_left"),
                "shake": bool(b.get("shake", False)),
                "letterbox": bool(b.get("letterbox", False)),
                "medallion": bool(b.get("medallion", False)),
                "keywordZoom": b.get("keyword_zoom", False),
                "hasActor": bool(b.get("actor_img") and (ROOT / b["actor_img"]).exists()),
            }
            for b in beats_flat
        ],
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    @font-face {{
      font-family: 'Noto Naskh Arabic';
      src: url('assets/NotoNaskhArabic-Bold.ttf') format('truetype');
      font-weight: 700;
      font-display: block;
    }}
    @font-face {{
      font-family: 'Noto Sans Arabic';
      src: url('assets/NotoSansArabic-Bold.ttf') format('truetype');
      font-weight: 700;
      font-display: block;
    }}
    @font-face {{
      font-family: 'Noto Sans Arabic';
      src: url('assets/NotoSansArabic-ExtraBold.ttf') format('truetype');
      font-weight: 800;
      font-display: block;
    }}
    @font-face {{
      font-family: 'Google Sans';
      src: url('assets/GoogleSans-Regular.ttf') format('truetype');
      font-weight: 400;
      font-display: block;
    }}
    @font-face {{
      font-family: 'Poppins';
      src: url('assets/Poppins-SemiBold.ttf') format('truetype');
      font-weight: 600;
      font-display: block;
    }}

    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #0d0c0b;
      color: #f4ebd9;
      font-family: 'Google Sans', sans-serif;
    }}

    #composition {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #0d0c0b;
    }}

    .bg-layer {{
      position: absolute;
      inset: 0;
      opacity: 0;
      pointer-events: none;
    }}
    #bg-story {{
      opacity: 1;
      background: radial-gradient(circle at 50% 38%, #2a2118 0%, #14100d 55%, #090807 100%);
    }}
    #bg-dark {{
      background: radial-gradient(circle at 50% 45%, #1d1a18 0%, #0d0b0a 60%, #050505 100%);
    }}
    #bg-enlighten {{
      background: radial-gradient(circle at 50% 32%, #3a2d1b 0%, #1c150e 52%, #0a0806 100%);
    }}
    #bg-ember {{
      background: radial-gradient(circle at 50% 48%, #3c1712 0%, #1b0c0a 56%, #080505 100%);
    }}

    #vignette {{
      position: absolute;
      inset: 0;
      background: radial-gradient(circle at 50% 48%, rgba(0,0,0,0) 42%, rgba(0,0,0,0.68) 100%);
      pointer-events: none;
      z-index: 9;
    }}

    .letterbox-bar {{
      position: absolute;
      left: 0;
      width: 1080px;
      height: 0;
      background: #050505;
      z-index: 10;
      pointer-events: none;
    }}
    #lb-top {{ top: 0; }}
    #lb-bot {{ bottom: 0; }}

    #stage {{
      position: absolute;
      inset: 0;
      transform-origin: 50% 50%;
      z-index: 4;
    }}

    #prophet-seal {{
      position: absolute;
      left: 50%;
      top: 340px;
      width: 350px;
      height: 350px;
      margin-left: -175px;
      opacity: 0;
      z-index: 5;
      pointer-events: none;
    }}
    #prophet-seal img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
      filter: drop-shadow(0 24px 48px rgba(0,0,0,0.65));
    }}

    .actor {{
      position: absolute;
      inset: 0;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      opacity: 0;
      z-index: 5;
      pointer-events: none;
    }}
    .actor img {{
      max-width: 860px;
      max-height: 1040px;
      object-fit: contain;
      filter: drop-shadow(0 28px 60px rgba(0,0,0,0.65));
    }}

    /* Always keep text camera ABOVE character illustrations */
    #text-cam {{
      position: absolute;
      inset: 0;
      z-index: 8;
      transform-origin: 50% 50%;
      pointer-events: none;
    }}

    .cue {{
      position: absolute;
      left: 96px;
      right: 96px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 28px;
      opacity: 0;
    }}
    .layout-center {{ top: 50%; transform: translateY(-50%); }}
    .layout-top {{ top: 280px; }}
    .layout-bottom {{ bottom: 320px; }}
    .layout-below-seal {{ top: 760px; }}
    .layout-letterbox {{ top: 50%; transform: translateY(-50%); }}
    .layout-left {{ top: 50%; transform: translateY(-50%); align-items: flex-start; text-align: left; }}

    .ar-line {{
      font-family: 'Noto Naskh Arabic', 'Noto Sans Arabic', serif;
      font-size: 86px;
      line-height: 1.55;
      font-weight: 700;
      text-shadow: 0 10px 30px rgba(0,0,0,0.72);
    }}
    .ar-line .w {{
      display: inline-block;
      margin: 0 8px;
      opacity: 0;
    }}
    .w-cream {{ color: #f6efe2; }}
    .w-gold {{ color: #e9c46a; }}
    .w-coral {{ color: #e76f51; }}

    .tr-line {{
      font-family: 'Google Sans', sans-serif;
      font-size: 40px;
      line-height: 1.45;
      color: #ded5c5;
      max-width: 840px;
      opacity: 0;
      text-shadow: 0 6px 20px rgba(0,0,0,0.8);
    }}

    #card {{
      position: absolute;
      inset: 0;
      z-index: 15;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 140px 96px;
      background: radial-gradient(circle at 50% 40%, #241c14 0%, #100d0a 65%, #070605 100%);
      opacity: 0;
      pointer-events: none;
    }}
    #card .card-logo {{
      width: 132px;
      height: 132px;
      object-fit: contain;
      margin-bottom: 24px;
    }}
    #card .card-brand {{
      font-family: 'Poppins', sans-serif;
      font-size: 38px;
      letter-spacing: 6px;
      color: #e9c46a;
      margin-bottom: 8px;
    }}
    #card .card-handle {{
      font-size: 26px;
      color: #b8ae9c;
      margin-bottom: 64px;
    }}
    #card .card-theme-label {{
      font-family: 'Poppins', sans-serif;
      font-size: 22px;
      letter-spacing: 4px;
      color: #c88d48;
      margin-bottom: 18px;
    }}
    #card .card-theme-ar {{
      font-family: 'Noto Naskh Arabic', serif;
      font-size: 64px;
      color: #f6efe2;
      margin-bottom: 36px;
      text-align: center;
    }}
    #card .card-quote-ar {{
      font-family: 'Noto Naskh Arabic', serif;
      font-size: 46px;
      color: #e9c46a;
      margin-bottom: 18px;
      text-align: center;
    }}
    #card .card-quote-tr {{
      font-size: 32px;
      color: #ded5c5;
      text-align: center;
      max-width: 780px;
      line-height: 1.45;
      margin-bottom: 24px;
    }}
    #card .card-source {{
      font-size: 24px;
      color: #9e9484;
      margin-bottom: 56px;
    }}
    #card .socials {{
      display: flex;
      gap: 32px;
      align-items: center;
    }}
    #card .socials img {{
      width: 44px;
      height: 44px;
      object-fit: contain;
      opacity: 0.9;
    }}
  </style>
</head>
<body>
  <div id="composition" data-composition="true" data-duration="{total_dur:.3f}" data-width="{episode.get('width', 1080)}" data-height="{episode.get('height', 1920)}" data-fps="{episode.get('fps', 30)}">
{audio_tag}    <div id="bg-story" class="bg-layer"></div>
    <div id="bg-dark" class="bg-layer"></div>
    <div id="bg-enlighten" class="bg-layer"></div>
    <div id="bg-ember" class="bg-layer"></div>

    <div id="stage">
      <div id="prophet-seal"><img src="assets/medallion.png" alt="Prophet Seal" /></div>
{actors_html}
    </div>

    <div id="text-cam">
{cues_html}
    </div>

    <div id="vignette"></div>
    <div id="lb-top" class="letterbox-bar"></div>
    <div id="lb-bot" class="letterbox-bar"></div>

    <div id="card">
      <img class="card-logo" src="assets/logo.png" alt="{brand}" />
      <div class="card-brand">{brand}</div>
      <div class="card-handle">{handle}</div>
      <div class="card-theme-label">{theme_label}</div>
      <div class="card-theme-ar" dir="rtl">{theme_ar}</div>
      <div class="card-quote-ar" dir="rtl">{quote_ar}</div>
      <div class="card-quote-tr">{quote_tr}</div>
      <div class="card-source">{source}</div>
      <div class="socials">
        <img src="assets/icon-youtube.png" alt="YouTube" />
        <img src="assets/icon-instagram.png" alt="Instagram" />
        <img src="assets/icon-tiktok.png" alt="TikTok" />
        <img src="assets/icon-facebook.png" alt="Facebook" />
      </div>
    </div>
  </div>

  <script src="assets/gsap.min.js"></script>
  <script>
    const BEATS = {beats_js};
    const VO_END = {vo_end:.3f};
    const TOTAL_DUR = {total_dur:.3f};

    const tl = gsap.timeline({{ paused: true }});

    function setBg(mood, at) {{
      ['story', 'dark', 'enlighten', 'ember'].forEach(m => {{
        tl.to(`#bg-${{m}}`, {{ opacity: m === mood ? 1 : 0, duration: 0.45, ease: 'power2.inOut' }}, at);
      }});
    }}

    function stageZoomThrough(at) {{
      tl.fromTo('#stage', {{ scale: 0.88, filter: 'blur(8px)' }}, {{ scale: 1.0, filter: 'blur(0px)', duration: 0.42, ease: 'expo.out', immediateRender: false }}, at);
    }}

    function stageZoomOutReveal(at) {{
      tl.fromTo('#stage', {{ scale: 1.14, filter: 'blur(6px)' }}, {{ scale: 1.0, filter: 'blur(0px)', duration: 0.48, ease: 'expo.out', immediateRender: false }}, at);
    }}

    function whipSlideActor(sel, dir, at) {{
      const dx = dir === 'left' ? 180 : dir === 'right' ? -180 : 0;
      const dy = dir === 'up' ? 140 : 0;
      tl.fromTo(sel, {{ opacity: 0, x: dx, y: dy, filter: 'blur(8px)' }}, {{ opacity: 1, x: 0, y: 0, filter: 'blur(0px)', duration: 0.36, ease: 'power4.out', immediateRender: false }}, at);
    }}

    function splitWipeActor(sel, axis, at) {{
      const fromClip = axis === 'x' ? 'inset(0 50% 0 50%)' : 'inset(50% 0 50% 0)';
      tl.fromTo(sel, {{ opacity: 0, clipPath: fromClip }}, {{ opacity: 1, clipPath: 'inset(0 0% 0 0%)', duration: 0.38, ease: 'expo.out', immediateRender: false }}, at);
    }}

    function cardFlipActor(sel, at) {{
      tl.fromTo(sel, {{ opacity: 0, rotationY: -35, scale: 0.92 }}, {{ opacity: 1, rotationY: 0, scale: 1.0, duration: 0.42, ease: 'power3.out', immediateRender: false }}, at);
    }}

    function impactShake(at) {{
      tl.to('#stage', {{ x: -10, duration: 0.05, yoyo: true, repeat: 3, ease: 'power1.inOut' }}, at);
      tl.to('#stage', {{ x: 0, duration: 0.05 }}, at + 0.2);
    }}

    function keywordZoom(at, dur, mode) {{
      const scaleTarget = mode === 'coral' ? 1.08 : 1.06;
      tl.to('#text-cam', {{ scale: scaleTarget, duration: Math.min(0.45, dur * 0.45), ease: 'power2.out' }}, at + 0.15);
      tl.to('#text-cam', {{ scale: 1.0, duration: 0.3, ease: 'power2.inOut' }}, at + Math.max(0.6, dur - 0.25));
    }}

    function showCue(id, at, dur) {{
      const sel = `#cue-${{id}}`;
      tl.fromTo(sel, {{ opacity: 0, y: 24, filter: 'blur(6px)' }}, {{ opacity: 1, y: 0, filter: 'blur(0px)', duration: 0.32, ease: 'expo.out', immediateRender: false }}, at);
      tl.fromTo(`${{sel}} .ar-line .w`, {{ opacity: 0, y: 26, filter: 'blur(6px)' }}, {{ opacity: 1, y: 0, filter: 'blur(0px)', duration: 0.28, stagger: 0.08, ease: 'power3.out', immediateRender: false }}, at + 0.04);
      tl.fromTo(`${{sel}} .tr-line`, {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.32, ease: 'power2.out', immediateRender: false }}, at + 0.16);
    }}

    function hideCue(id, at) {{
      tl.to(`#cue-${{id}}`, {{ opacity: 0, y: -18, filter: 'blur(6px)', duration: 0.24, ease: 'power2.in' }}, at);
    }}

    BEATS.forEach((b, idx) => {{
      const dur = Math.max(0.8, b.end - b.start);
      setBg(b.bg, b.start);

      if (b.transition === 'zoom_through') stageZoomThrough(b.start);
      else if (b.transition === 'zoom_out') stageZoomOutReveal(b.start);

      if (b.medallion) {{
        tl.fromTo('#prophet-seal', {{ opacity: 0, scale: 0.78, filter: 'blur(10px)' }}, {{ opacity: 1, scale: 1.0, filter: 'blur(0px)', duration: 0.44, ease: 'expo.out', immediateRender: false }}, b.start);
        tl.to('#prophet-seal', {{ opacity: 0, scale: 0.9, filter: 'blur(8px)', duration: 0.26, ease: 'power2.in' }}, b.end - 0.1);
      }}

      if (b.hasActor) {{
        const aSel = `#actor-${{b.id}}`;
        if (b.transition === 'split_x') splitWipeActor(aSel, 'x', b.start);
        else if (b.transition === 'split_y') splitWipeActor(aSel, 'y', b.start);
        else if (b.transition === 'flip_l' || b.transition === 'flip_r') cardFlipActor(aSel, b.start);
        else whipSlideActor(aSel, b.transition === 'whip_right' ? 'right' : 'left', b.start);
        tl.to(aSel, {{ opacity: 0, duration: 0.24, ease: 'power2.in' }}, b.end - 0.1);
      }}

      tl.to('#lb-top, #lb-bot', {{ height: b.letterbox ? 170 : 0, duration: 0.35, ease: 'power2.inOut' }}, b.start);

      if (b.shake) impactShake(b.start + 0.08);
      if (b.keywordZoom) keywordZoom(b.start, dur, b.keywordZoom);

      showCue(b.id, b.start, dur);
      hideCue(b.id, b.end - 0.08);
    }});

    // Endcard reveal
    tl.to('#lb-top, #lb-bot', {{ height: 0, duration: 0.3, ease: 'power2.inOut' }}, VO_END);
    tl.fromTo('#card', {{ opacity: 0, scale: 0.96, filter: 'blur(8px)' }}, {{ opacity: 1, scale: 1.0, filter: 'blur(0px)', duration: 0.55, ease: 'expo.out', immediateRender: false }}, VO_END);

    window.__hfSeek = function(t) {{
      tl.seek(Math.max(0, Math.min(TOTAL_DUR, t)), false);
      const au = document.getElementById('vo-audio');
      if (au && Math.abs(au.currentTime - t) > 0.12) {{
        try {{ au.currentTime = t; }} catch (_) {{}}
      }}
    }};
    window.__hfSeek(0);
  </script>
</body>
</html>
"""


def main() -> int:
    if not EPISODE_PATH.exists():
        print(f"ERROR: {EPISODE_PATH} not found.", file=sys.stderr)
        return 1

    episode = json.loads(EPISODE_PATH.read_text(encoding="utf-8"))
    if CUES_PATH.exists():
        cues_data = json.loads(CUES_PATH.read_text(encoding="utf-8"))
        cues_list = cues_data["cues"]
        vo_end = float(cues_data["vo_end"])
        total_dur = float(cues_data["total_duration"])
    else:
        cues_list, vo_end, total_dur = estimate_cues(episode)

    out_html = build_html(episode, cues_list, vo_end, total_dur)
    (ROOT / "index.html").write_text(out_html, encoding="utf-8")

    hf_payload = {
        "format": "html",
        "entry": "index.html",
        "width": int(episode.get("width", 1080)),
        "height": int(episode.get("height", 1920)),
        "fps": int(episode.get("fps", 30)),
        "duration": total_dur,
    }
    (ROOT / "hyperframes.json").write_text(json.dumps(hf_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    meta_payload = {
        "project_name": episode.get("project_name", ROOT.name),
        "title": episode.get("title", ""),
        "fps": int(episode.get("fps", 30)),
        "width": int(episode.get("width", 1080)),
        "height": int(episode.get("height", 1920)),
        "duration": total_dur,
        "voice": episode.get("voice", "Charon"),
        "model": "gemini-2.5-flash-preview-tts",
    }
    (ROOT / "meta.json").write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[DONE] Built index.html ({len(cues_list)} beats, duration={total_dur}s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
