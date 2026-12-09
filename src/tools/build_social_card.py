#!/usr/bin/env python3
"""Build the local, crawler-friendly 1200x630 SFANDOM link-preview PNG (OG image).

Simple sporty layout: near-black background, big slogan, one red accent.
Uses the untouched original logo (assets/brand/original). Pillow only; no network, no photos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'assets' / 'share' / 'sfandom-social-20261209b.png'
LOGO = ROOT / 'assets' / 'brand' / 'original' / 'SFANDOM_Original_Logo.png'
W, H = 1200, 630
RED = (227, 0, 32)


def font(size: int, bold: bool = True, oblique: bool = True):
    name = 'DejaVuSans' + ('-Bold' if bold else '') + ('Oblique' if oblique else '')
    for p in (Path('/usr/share/fonts/truetype/dejavu') / f'{name}.ttf',
              Path('/usr/share/fonts/truetype/liberation') / ('LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf')):
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.truetype(f'{name}.ttf', size)


def main():
    im = Image.new('RGB', (W, H), (16, 16, 18))
    d = ImageDraw.Draw(im)
    d.polygon([(70, 70), (250, 70), (226, 112), (46, 112)], fill=RED)
    d.text((64, 160), 'PLAY FIRST.', font=font(110), fill=(255, 255, 255))
    d.text((64, 282), 'ANALYSIS NEXT.', font=font(110), fill=(255, 255, 255))
    logo = Image.open(LOGO).convert('RGBA').resize((120, 120), Image.Resampling.LANCZOS)
    im.paste(logo, (64, 450), logo)
    d.text((206, 470), 'SFANDOM', font=font(46), fill=(255, 255, 255))
    d.text((208, 530), 'sfandom.com', font=font(26, True, False), fill=(150, 150, 155))
    d.rectangle((0, H - 10, W, H), fill=RED)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUTPUT, 'PNG', optimize=True)
    print(f'Built {OUTPUT} ({W}x{H}, {OUTPUT.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
