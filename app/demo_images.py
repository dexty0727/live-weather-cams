"""Generates simple SVG webcam-like scenes for demo mode (no real images are bundled)."""
from __future__ import annotations

import random

SCENES = {"clear", "partly", "cloudy", "rain", "snow", "fog", "night"}

SKY = {
    "clear": ("#3a8fd9", "#a9d6f5"), "partly": ("#5d9bd1", "#cfe3f2"), "cloudy": ("#8a96a3", "#c9d0d6"),
    "rain": ("#5b6670", "#98a3ad"), "snow": ("#b8c2cc", "#e9eef2"), "fog": ("#c9cfd4", "#e6e9eb"),
    "night": ("#0b1630", "#2a3a5e"),
}


def scene_svg(scene: str, seed: str = "", width: int = 640, height: int = 360) -> str:
    if scene not in SCENES:
        scene = "cloudy"
    rng = random.Random(seed or scene)
    top, bottom = SKY[scene]
    ground = "#f4f6f8" if scene == "snow" else ("#2b3324" if scene == "night" else "#5f7a4a")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs>',
        f'<rect width="{width}" height="{height}" fill="url(#s)"/>',
    ]
    if scene in ("clear", "partly"):
        parts.append(f'<circle cx="{rng.randint(80, 560)}" cy="70" r="34" fill="#ffd86b"/>')
    if scene == "night":
        for _ in range(40):
            parts.append(f'<circle cx="{rng.randint(0, width)}" cy="{rng.randint(0, 180)}" r="1.2" fill="#fff" opacity=".8"/>')
    if scene in ("partly", "cloudy", "rain", "snow"):
        n = 3 if scene == "partly" else 7
        for _ in range(n):
            x, y = rng.randint(-40, width), rng.randint(20, 120)
            parts.append(f'<ellipse cx="{x}" cy="{y}" rx="{rng.randint(60, 120)}" ry="{rng.randint(18, 32)}" fill="#eef1f4" opacity=".85"/>')
    # mountains + ground
    mcol = "#e9eef3" if scene == "snow" else ("#1c2540" if scene == "night" else "#6b7b8c")
    parts.append(f'<polygon points="0,260 120,150 220,230 330,120 450,220 560,160 {width},240 {width},{height} 0,{height}" fill="{mcol}"/>')
    parts.append(f'<rect y="265" width="{width}" height="{height - 265}" fill="{ground}"/>')
    # houses
    for i in range(6):
        x = 40 + i * 100 + rng.randint(-10, 10)
        parts.append(f'<rect x="{x}" y="230" width="56" height="40" fill="#8b5e3c"/>')
        roof = "#ffffff" if scene == "snow" else "#5a2f1b"
        parts.append(f'<polygon points="{x - 6},230 {x + 28},205 {x + 62},230" fill="{roof}"/>')
        win = "#ffd86b" if scene == "night" else "#cfe8ff"
        parts.append(f'<rect x="{x + 20}" y="244" width="14" height="12" fill="{win}"/>')
    if scene == "rain":
        for _ in range(140):
            x, y = rng.randint(0, width), rng.randint(0, height)
            parts.append(f'<line x1="{x}" y1="{y}" x2="{x - 5}" y2="{y + 16}" stroke="#dbe6ef" stroke-width="1.3" opacity=".7"/>')
    if scene == "snow":
        for _ in range(160):
            parts.append(f'<circle cx="{rng.randint(0, width)}" cy="{rng.randint(0, height)}" r="{rng.uniform(1.2, 3.2):.1f}" fill="#fff" opacity=".9"/>')
    if scene == "fog":
        parts.append(f'<rect width="{width}" height="{height}" fill="#e8ebee" opacity=".72"/>')
    parts.append(f'<rect x="8" y="{height - 26}" width="190" height="18" fill="#000" opacity=".45"/>')
    parts.append(f'<text x="14" y="{height - 13}" font-family="monospace" font-size="12" fill="#fff">DEMO CAM · {scene.upper()}</text>')
    parts.append("</svg>")
    return "".join(parts)
