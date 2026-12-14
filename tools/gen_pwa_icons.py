#!/usr/bin/env python3
"""🛰 나이트 지휘실 아이콘 — 캡틴 AI 아이콘과 같은 결(남색 + 금색 + 청록)로, 확실히 다른 그림.

홈 화면에서 '캡틴 AI'와 '나이트 지휘실'이 한눈에 구분되도록 지휘실의 관제 레이더를 그린다.
출력: icons/night-512.png · night-192.png · night-180.png(사과) · night-maskable-512.png
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

S = 4                 # 슈퍼샘플 배율
G = 512 * S           # 작업 격자
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")
FONT_BLACK = "/workspace/.fonts/Pretendard-Black.otf"
FONT_BOLD = "/workspace/.fonts/Pretendard-ExtraBold.otf"

GOLD_L = (255, 243, 214)
GOLD = (233, 201, 118)
GOLD_D = (176, 138, 58)
CYAN = (86, 196, 255)
CYAN_L = (196, 235, 255)
NAVY_T = (18, 30, 62, 255)
NAVY_B = (8, 13, 30, 255)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(4))


def vgrad(size, top, bottom):
    img = Image.new("RGBA", (size, size), top)
    d = ImageDraw.Draw(img)
    for y in range(size):
        d.line([(0, y), (size, y)], fill=lerp(top, bottom, y / max(1, size - 1)))
    return img


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def glow(size, cx, cy, r, color, alpha=90):
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    steps = 60
    for i in range(steps, 0, -1):
        t = i / steps
        rr = r * t
        a = int(alpha * (1 - t) ** 1.8)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=color[:3] + (a,))
    return layer


def star(d, cx, cy, r, color):
    d.polygon([
        (cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
        (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
        (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
        (cx - r * 0.22, cy - r * 0.22),
    ], fill=color)


def spaced_text(d, xy, text, font, fill, tracking=0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + tracking


def draw_satellite(size, tilt=-24):
    """금색 위성 — 본체 + 양쪽 태양판 + 안테나."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = size / 2, size / 2
    bw, bh = size * 0.15, size * 0.10          # 본체
    pw, ph = size * 0.20, size * 0.135         # 태양판

    for sx in (-1, 1):
        x0 = cx + sx * (bw * 0.55 + pw * 0.52)
        box = [x0 - pw / 2, cy - ph / 2, x0 + pw / 2, cy + ph / 2]
        d.rounded_rectangle(box, radius=ph * 0.16, fill=CYAN + (255,), outline=CYAN_L + (255,), width=int(size * 0.004))
        for k in range(1, 4):
            xx = box[0] + (box[2] - box[0]) * k / 4
            d.line([(xx, box[1] + ph * 0.12), (xx, box[3] - ph * 0.12)], fill=(10, 40, 70, 200), width=int(size * 0.004))
        d.line([(cx + sx * bw * 0.5, cy), (x0 - sx * pw * 0.5, cy)], fill=GOLD + (255,), width=int(size * 0.012))

    d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2],
                        radius=bh * 0.3, fill=GOLD + (255,), outline=GOLD_L + (255,), width=int(size * 0.005))
    # 안테나
    d.line([(cx, cy - bh * 0.5), (cx + size * 0.02, cy - size * 0.20)], fill=GOLD_L + (255,), width=int(size * 0.008))
    d.ellipse([cx + size * 0.02 - size * 0.016, cy - size * 0.216,
               cx + size * 0.02 + size * 0.016, cy - size * 0.184], fill=GOLD_L + (255,))
    return layer.rotate(tilt, resample=Image.BICUBIC, center=(cx, cy))


def build(safe=0.0):
    """safe: 가장자리 여백 비율(마스커블용). 0이면 꽉 찬 그림."""
    pad = int(G * safe / 2)
    canvas = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    inner = G - pad * 2
    bg = vgrad(inner, NAVY_T, NAVY_B)
    bg = Image.composite(bg, Image.new("RGBA", (inner, inner), (0, 0, 0, 0)), rounded_mask(inner, int(inner * 0.215)))
    canvas.paste(bg, (pad, pad))

    layer = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    layer.alpha_composite(glow(G, G / 2, G * 0.33, G * 0.42, (70, 150, 255), 70))

    d = ImageDraw.Draw(layer)
    cx, cy = G / 2, G * 0.40
    R = inner * 0.315

    # 궤도 링(기울어진 타원)
    ring = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([cx - R * 1.32, cy - R * 0.60, cx + R * 1.32, cy + R * 0.60],
               outline=GOLD_D + (255,), width=int(G * 0.020))
    rd.ellipse([cx - R * 1.32, cy - R * 0.60, cx + R * 1.32, cy + R * 0.60],
               outline=GOLD + (185,), width=int(G * 0.009))
    layer.alpha_composite(ring.rotate(-20, resample=Image.BICUBIC, center=(cx, cy)))

    # 레이더 눈금
    for i in range(0, 360, 30):
        a = math.radians(i)
        r1, r2 = R * 0.62, R * 0.80
        d.line([(cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                (cx + r2 * math.cos(a), cy + r2 * math.sin(a))],
               fill=GOLD + (150,), width=int(G * 0.006))
    d.ellipse([cx - R * 0.80, cy - R * 0.80, cx + R * 0.80, cy + R * 0.80],
              outline=GOLD + (110,), width=int(G * 0.006))
    d.ellipse([cx - R * 0.44, cy - R * 0.44, cx + R * 0.44, cy + R * 0.44],
              outline=GOLD + (80,), width=int(G * 0.005))

    # 위성
    sat = draw_satellite(int(G), tilt=-24)
    layer.alpha_composite(sat, (0, int(-G * 0.02)))

    # 반짝임
    star(d, cx - R * 1.12, cy - R * 0.86, G * 0.026, GOLD_L + (235,))
    star(d, cx + R * 1.18, cy + R * 0.52, G * 0.018, CYAN_L + (215,))

    # 이름
    try:
        font = ImageFont.truetype(FONT_BLACK, int(G * 0.085))
    except OSError:
        font = ImageFont.load_default()
    txt = "NIGHT HQ"
    track = G * 0.008
    w = sum(d.textlength(c, font=font) for c in txt) + track * (len(txt) - 1)
    spaced_text(d, (cx - w / 2, G * 0.745), txt, font, GOLD_L + (255,), track)

    canvas.alpha_composite(layer)
    return canvas


def main():
    os.makedirs(OUT, exist_ok=True)
    full = build(0.0)
    targets = [("night-512.png", 512), ("night-192.png", 192), ("night-180.png", 180)]
    for name, size in targets:
        full.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name))
    mask = build(0.10).resize((512, 512), Image.LANCZOS)
    mask.save(os.path.join(OUT, "night-maskable-512.png"))
    print("saved:", ", ".join(n for n, _ in targets), "night-maskable-512.png")


if __name__ == "__main__":
    main()
