"""Build the browser-only edition (for GitHub Pages and the Android app) into dist/.

  python scripts/build_static.py                 # dist/ with engine=direct
  WINDY_API_KEY=... python scripts/build_static.py   # also bakes in a default Windy key

A baked-in key is visible to anyone who opens the site. Users can always add their own key in Settings.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend"


def build(out: Path, windy_key: str = "") -> Path:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SRC, out, ignore=shutil.ignore_patterns("android-foreground-*.png"))
    config = {"engine": "direct", "windyKey": windy_key}
    (out / "config.js").write_text(f"window.APP_CONFIG = {json.dumps(config)};\n")
    (out / ".nojekyll").write_text("")
    (out / "404.html").write_text((out / "index.html").read_text())
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    path = build(out, os.getenv("WINDY_API_KEY", "").strip())
    print(f"built {path}")
