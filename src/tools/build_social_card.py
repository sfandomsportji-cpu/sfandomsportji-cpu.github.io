#!/usr/bin/env python3
"""Build the local, crawler-friendly 1200x630 SFANDOM link-preview PNG (OG image).

The design is the supplied artwork (assets/brand/og/sfandom-og-source.png, 2026-12-09),
resized unchanged to 1200x630. Pillow only; no network, no photos.
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'assets' / 'brand' / 'og' / 'sfandom-og-source.png'
OUTPUT = ROOT / 'assets' / 'share' / 'sfandom-social-20261209c.png'
W, H = 1200, 630


def main():
    im = Image.open(SOURCE).convert('RGB').resize((W, H), Image.Resampling.LANCZOS)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUTPUT, 'PNG', optimize=True)
    print(f'Built {OUTPUT} ({W}x{H}, {OUTPUT.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
