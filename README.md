# Master Hadith Reel (`master-hadith-reel`)

Template master reusable untuk membuat video pendek hadits & kajian vertikal (`1080x1920`, `30 fps`) berbasis HyperFrames HTML + GSAP.

Fitur utama:
- **Voiceover (VO):** Gemini TTS (`gemini-2.5-flash-preview-tts`, voice `Charon`) + `STUDIO_FILTER` (EQ, compressor, subtle room, `-16 LUFS` loudnorm) + deteksi jeda otomatis (`cues.json`).
- **Tanpa Musik (Zero Music):** Hanya memakai VO + **SFX non-musikal organik** (`whoosh_air`, `zoom_swoosh`, `shimmer_swell`, `ember_crackle`, `sub_punch`, `endcard_rise`).
- **Visual & Animasi (`kalbunyan-hf2` style):** Optical-blur GSAP choreography, `#prophet-seal` (`assets/medallion.png`), layer teks `#text-cam` (`z-index: 8`) yang selalu berada di atas layer gambar ilustrasi, efek `keywordZoom`, dan endcard **AT-TADZKIRAH TV**.
- **100% Offline-Ready Rendering:** Semua font (`Noto Naskh Arabic`, `Noto Sans Arabic`, `Google Sans`, `Poppins`) dan `gsap.min.js` sudah di-bundle di `assets/`.

---

## Yang Dibutuhkan (Prerequisites)

Pastikan environment (di **Muse / Linux / macOS / Windows**) sudah memiliki:

1. **Python `3.10+`** beserta paket di `requirements.txt` (`google-genai`, `numpy`, serta opsional `pillow` & `scipy` untuk inspeksi PNG di `qc_gate.py`).
2. **FFmpeg** tersedia di `PATH` (`ffmpeg -version` berjalan normal).
3. **Node.js `18+`** dan **HyperFrames CLI** (`npx hyperframes` atau plugin CLI HyperFrames).
4. **`GEMINI_API_KEY`** dari Google AI Studio (dibutuhkan oleh `scripts/generate_vo.py` untuk sintesis suara `Charon`).

---

## Instalasi Setelah `git clone` (Muse / Linux / macOS / Windows)

```bash
git clone <repo-url>
cd master-hadith-reel
pip install -r requirements.txt
```

Set environment variable `GEMINI_API_KEY` atau buat file `.env` dari `.env.example` (mendukung **auto-fallback multi-key** jika kuota key #1 habis):

**Cara A — File `.env` (disarankan, otomatis dibaca `generate_vo.py`):**
```env
# Bisa pakai daftar dipisah koma:
GEMINI_API_KEYS=key_pertama,key_kedua,key_ketiga

# Atau bernomor:
# GEMINI_API_KEY=key_pertama
# GEMINI_API_KEY_2=key_kedua
# GEMINI_API_KEY_3=key_ketiga
```

**Cara B — Export di Terminal (Bash / Muse / Linux / macOS):**
```bash
export GEMINI_API_KEYS="key_pertama,key_kedua,key_ketiga"
```

**Windows PowerShell:**
```powershell
$env:GEMINI_API_KEYS="key_pertama,key_kedua,key_ketiga"
```

---

## Struktur Folder

- `episode.json` — Storyboard utama (segmen VO, beats, kata Arab, terjemahan, layout, transisi, background mood, endcard).
- `assets/` — Font lokal, `gsap.min.js`, `medallion.png`, `logo.png`, ikon sosial media (`icon-*.png`), serta output audio yang di-generate (`vo_clean.wav`, `sfx.wav`, `audio.wav`).
- `scripts/generate_vo.py` — Generate VO Gemini `Charon` + `STUDIO_FILTER` + SFX non-musikal + `cues.json`.
- `scripts/build_episode.py` — Build `index.html`, `meta.json`, dan `hyperframes.json` dari `episode.json` (+ `cues.json` jika ada).
- `scripts/new_episode.py` — Clone master ini menjadi folder episode baru (lintas platform: Muse/Linux/macOS/Windows).
- `scripts/new_episode.ps1` — Versi PowerShell untuk Windows.
- `scripts/qc_gate.py` — Quality gate opsional untuk cek HTML/GSAP/SFX/PNG.
- `requirements.txt` & `.env.example` — Daftar dependency Python dan contoh env var.

---

## Penjelasan Schema `episode.json`

| Field | Lokasi | Opsi / Nilai | Keterangan |
| :--- | :--- | :--- | :--- |
| `style` | `segments[]` | `"story"`, `"hadith"`, `"closing"` | Gaya pembacaan prompt Gemini TTS (`Charon`). |
| `vo_text` | `segments[]` | String Arab berharakat | Naskah Arab lengkap untuk 1 segmen VO. |
| `gap_after` | `segments[]` | Angka detik (mis. `0.18`) | Jeda singkat setelah segmen selesai. |
| `ar_words` | `beats[]` | `[{ "t": "...", "cls": "w-cream\|w-gold\|w-coral" }]` | Kata Arab per beat & warna highlight. |
| `tr` | `beats[]` | String Indonesia | Terjemahan / narasi bawah teks Arab. |
| `bg` | `beats[]` | `"story"`, `"dark"`, `"enlighten"`, `"ember"` | Mood background radial gradient. |
| `layout` | `beats[]` | `"center"`, `"top"`, `"bottom"`, `"below-seal"`, `"letterbox"`, `"left"` | Posisi blok teks pada frame `1080x1920`. |
| `transition` | `beats[]` | `"zoom_through"`, `"zoom_out"`, `"whip_left"`, `"whip_right"`, `"whip_up"`, `"split_x"`, `"split_y"`, `"flip_l"`, `"flip_r"`, `"rise"` | Jenis transisi stage/aktor antar beat. |
| `medallion` | `beats[]` | `true` / `false` | Menampilkan `assets/medallion.png` (gunakan untuk penyebutan Rasulullah ﷺ). |
| `shake` | `beats[]` | `true` / `false` | Efek impact shake singkat + sub punch SFX. |
| `letterbox` | `beats[]` | `true` / `false` | Bar sinematik hitam atas-bawah. |
| `keyword_zoom` | `beats[]` | `false`, `true`, `"coral"` | Micro zoom-in penekanan ke teks (`1.06` / `1.08`). |
| `actor_img` | `beats[]` | `null` atau `"assets/nama.png"` | Gambar ilustrasi PNG transparan opsional (teks tetap di layer atas). |
| `endcard` | root | `{ brand, handle, theme_label, theme_ar, quote_ar, quote_tr, source }` | Konten kartu penutup `AT-TADZKIRAH TV`. |

---

## Cara Pakai (Step-by-Step)

1. **Buat folder episode baru** (atau edit langsung `episode.json` di dalam repo jika hanya membuat 1 video):
   - Lintas platform (Muse / Linux / macOS / Windows):
     ```bash
     python scripts/new_episode.py episode-baru
     cd ../episode-baru
     ```
   - Khusus Windows PowerShell:
     ```powershell
     .\scripts\new_episode.ps1 -Name episode-baru
     cd ..\episode-baru
     ```
2. **Edit storyboard `episode.json`** dan (opsional) taruh ilustrasi PNG transparan di `assets/` lalu isi path-nya di `actor_img`.
3. **Generate VO (`Charon`) + SFX + `cues.json`:**
   ```bash
   python scripts/generate_vo.py
   ```
   - Jika kuota key #1 habis (`429` / `RESOURCE_EXHAUSTED` / `quota`), script otomatis pindah ke key #2, #3, dst. tanpa mengulang segmen yang sudah tersimpan di `vo_raw/`.
   - Gunakan `python scripts/generate_vo.py --force` jika ingin memaksa generate ulang seluruh segmen VO.
4. **Build `index.html`, `meta.json`, dan `hyperframes.json`:**
   ```bash
   python scripts/build_episode.py
   ```
5. **Verifikasi, preview, dan render MP4 via HyperFrames CLI:**
   ```bash
   npx hyperframes check --json
   npx hyperframes preview
   npx hyperframes render --quality delivery
   ```
   *(Jika memakai plugin CLI Antigravity di Windows, ganti `npx hyperframes` dengan `node "C:\Users\mhazr\.gemini\skills\hyperframes\scripts\plugin-cli.mjs" --cli-version 0.10.70`.)*

---

## Tips & Catatan Penting

- **Tanpa Musik:** Template ini memang dirancang 100% bebas musik; seluruh atmosfer audio berasal dari VO studio-grade + SFX non-musikal organik.
- **Tipografi Lega:** Usahakan maksimal **3 kata Arab** (atau frasa pendek) per beat di `ar_words` agar ukuran font `86px` tetap terbaca tegas dan tidak menumpuk.
- **Teks Selalu di Atas Gambar:** `#text-cam` memiliki `z-index: 8` di atas `#stage` (`z-index: 4–5`), sehingga ilustrasi tidak akan menutupi teks.
- **Harokat Lengkap:** Gunakan harokat lengkap pada `vo_text` (termasuk `صَلَّى اللهُ عَلَيْهِ وَسَلَّمَ` dan lafadz `اللهُ`) agar pelafalan Gemini `Charon` natural dan akurat.
