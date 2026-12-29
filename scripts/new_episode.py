#!/usr/bin/env python3
"""Cross-platform episode cloner for master-hadith-reel (works on Linux/macOS/Muse & Windows)."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

EXCLUDE_ASSETS = {"vo_clean.wav", "sfx.wav", "audio.wav"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clone master-hadith-reel menjadi folder episode baru."
    )
    parser.add_argument("name", help="Nama folder episode baru (mis. episode-niat)")
    parser.add_argument(
        "--dest",
        default=None,
        help="Parent directory tujuan (default: parent folder dari master-hadith-reel)",
    )
    args = parser.parse_args()

    master_dir = Path(__file__).resolve().parent.parent
    parent_dir = Path(args.dest).resolve() if args.dest else master_dir.parent
    target_dir = parent_dir / args.name

    if target_dir.exists():
        print(f"ERROR: Folder sudah ada: {target_dir}", file=sys.stderr)
        return 1

    print(f"Membuat episode baru di {target_dir} ...")
    (target_dir / "assets").mkdir(parents=True, exist_ok=True)
    (target_dir / "scripts").mkdir(parents=True, exist_ok=True)

    # Copy shared assets (exclude generated wavs)
    for item in (master_dir / "assets").iterdir():
        if item.is_file() and item.name not in EXCLUDE_ASSETS:
            shutil.copy2(item, target_dir / "assets" / item.name)

    # Copy Python scripts
    for py_file in (master_dir / "scripts").glob("*.py"):
        shutil.copy2(py_file, target_dir / "scripts" / py_file.name)

    # Copy starter episode.json & update project_name
    ep_data = json.loads((master_dir / "episode.json").read_text(encoding="utf-8"))
    ep_data["project_name"] = args.name
    (target_dir / "episode.json").write_text(
        json.dumps(ep_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Build initial index.html, meta.json, hyperframes.json
    res = subprocess.run([sys.executable, str(target_dir / "scripts" / "build_episode.py")])
    if res.returncode != 0:
        print("ERROR: Gagal menjalankan build_episode.py", file=sys.stderr)
        return res.returncode

    print("")
    print(f"Episode baru siap: {target_dir}")
    print("Langkah berikutnya:")
    print(f"  1. Edit {target_dir / 'episode.json'} (naskah Arabic, terjemahan, layout, transisi)")
    print(f"  2. Taruh ilustrasi PNG transparan (opsional) di {target_dir / 'assets'} dan isi actor_img")
    print(f"  3. Jalankan: python {target_dir / 'scripts' / 'generate_vo.py'}")
    print(f"  4. Jalankan: python {target_dir / 'scripts' / 'build_episode.py'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
