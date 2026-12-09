#!/usr/bin/env python3
"""Build the local, crawler-friendly 1200x630 SFANDOM link-preview PNG (OG image).

Uses the untouched original logo (assets/brand/original). Pillow only; no network, no photos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'assets' / 'share' / 'sfandom-social-20261209.png'
LOGO = ROOT / 'assets' / 'brand' / 'original' / 'SFANDOM_Original_Logo.png'
W, H = 1200, 630
RED = (227, 0, 32)


def font(size: int, bold: bool = False, oblique: bool = False):
    name = 'DejaVuSans' + ('-Bold' if bold else '') + ('Oblique' if oblique else '')
    if bold and oblique:
        name = 'DejaVuSans-BoldOblique'
    elif oblique:
        name = 'DejaVuSans-Oblique'
    for p in (Path('/usr/share/fonts/truetype/dejavu') / f'{name}.ttf',
              Path('/usr/share/fonts/truetype/liberation') / ('LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf')):
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.truetype(f'{name}.ttf', size)


def main():
    # black base with a soft navy glow behind the logo
    im = Image.new('RGB', (W, H), (6, 8, 16))
    glow = Image.new('RGB', (W, H), (6, 8, 16))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-80, 60, 620, 700), fill=(20, 26, 52))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    im = Image.blend(im, glow, 1.0)

    d = ImageDraw.Draw(im, 'RGBA')
    # speed stripes (right side), same slant as the logo's red bar
    for i, (x, w, a) in enumerate([(1030, 60, 255), (1115, 30, 190), (1170, 16, 130), (1210, 8, 90)]):
        d.polygon([(x + 190, 0), (x + 190 + w, 0), (x + w - 130, H), (x - 130, H)], fill=RED + (a,))
    d.rectangle((0, H - 10, W, H), fill=RED + (255,))

    # original logo, unchanged proportions, soft shadow
    logo = Image.open(LOGO).convert('RGBA').resize((330, 330), Image.Resampling.LANCZOS)
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 170), (70, 150), logo.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(24))
    im.paste(shadow, (0, 0), shadow)
    im.paste(logo, (62, 125), logo)

    d = ImageDraw.Draw(im, 'RGBA')
    d.text((440, 160), 'SFANDOM', font=font(112, True, True), fill=(255, 255, 255, 255))
    d.rectangle((446, 322, 446 + 120, 330), fill=RED + (255,))
    d.text((446, 356), 'PLAY FIRST. ANALYSIS NEXT.', font=font(33, True), fill=(235, 238, 246, 255))
    d.text((446, 410), 'Sports fan community', font=font(26), fill=(160, 170, 190, 255))
    d.text((446, 540), 'sfandom.com', font=font(30, True), fill=(255, 255, 255, 255))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUTPUT, 'PNG', optimize=True)
    print(f'Built {OUTPUT} ({W}x{H}, {OUTPUT.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
