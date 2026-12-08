#!/usr/bin/env python3
"""캡틴 AI 전용 아이콘 — 방패 + 나침반 (192/512/maskable 512/1024/apple 180).

흰 바탕 · 검정 선의 앱 UI와 같은 톤. 1024 격자에 그린 뒤 4배 슈퍼샘플링으로 줄여
작은 크기에서도 선이 살아 있게 만든다.
"""
import os
from PIL import Image, ImageDraw

S = 4                      # 슈퍼샘플 배율
G = 1024                   # 디자인 격자
INK = (13, 13, 13, 255)
WHITE = (255, 255, 255, 255)
LINE = (232, 232, 232, 255)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
os.makedirs(OUT, exist_ok=True)


def bez(p0, p1, p2, steps=48):
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        pts.append((x, y))
    return pts


def arc(cx, cy, r, a0, a1, steps=24):
    import math
    out = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def shield_points(cx=512, top=280, half=232, shoulder_y=540, tip=784, r=64):
    """방패 외곽선(둥근 위 모서리 → 곧은 옆면 → 아래 곡선 → 꼭지점) 점 목록."""
    ctrl_y = 690
    left, right = cx - half, cx + half
    pts = []
    pts.append((left + r, top))
    pts.append((right - r, top))
    pts += arc(right - r, top + r, r, -90, 0)[1:]                  # 오른쪽 위 모서리
    pts.append((right, shoulder_y))
    pts += bez((right, shoulder_y), (right, ctrl_y), (cx, tip))[1:]  # 오른쪽 → 아래 꼭지
    pts += bez((cx, tip), (left, ctrl_y), (left, shoulder_y))[1:]    # 꼭지 → 왼쪽
    pts.append((left, top + r))
    pts += arc(left + r, top + r, r, 180, 270)[1:]                   # 왼쪽 위 모서리
    return pts


def draw_mark(size_px, rounded=True, scale=1.0):
    """size_px 크기의 아이콘 한 장. scale 로 심볼 크기를 조절한다(마스커블 여백)."""
    W = G * S
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    radius = int(W * 0.225)
    if rounded:
        d.rounded_rectangle([0, 0, W - 1, W - 1], radius=radius, fill=WHITE)
    else:
        d.rectangle([0, 0, W - 1, W - 1], fill=WHITE)

    # 심볼을 가운데 두고 scale 만큼 줄인다.
    def T(p):
        x = (p[0] - G / 2) * scale + G / 2
        y = (p[1] - G / 2) * scale + G / 2
        return (x * S, y * S)

    stroke = int(46 * scale * S)
    pts = [T(p) for p in shield_points()]
    pts.append(pts[0])
    d.line(pts, fill=INK, width=stroke, joint="curve")
    r0 = stroke / 2                                    # 이음매 마감(둥글게)
    for p in (pts[0], T((512, 784))):
        d.ellipse([p[0] - r0, p[1] - r0, p[0] + r0, p[1] + r0], fill=INK)

    # 나침반 바늘 — 북쪽(검정) / 남쪽(흰색 + 테두리)
    cy, hy, hw = 536, 168, 54
    north = [T((512, cy - hy)), T((512 + hw, cy)), T((512 - hw, cy))]
    south = [T((512, cy + hy)), T((512 + hw, cy)), T((512 - hw, cy))]
    d.polygon(south, fill=WHITE, outline=INK, width=max(2, int(26 * scale * S)))
    d.polygon(north, fill=INK)

    # 동·서 눈금
    for a, b in (((386, cy), (430, cy)), ((594, cy), (638, cy))):
        d.line([T(a), T(b)], fill=INK, width=max(3, int(20 * scale * S)))

    # 가운데 축
    c = T((512, cy))
    rr = 24 * scale * S
    d.ellipse([c[0] - rr, c[1] - rr, c[0] + rr, c[1] + rr], fill=WHITE, outline=INK,
              width=max(2, int(18 * scale * S)))

    return img.resize((size_px, size_px), Image.LANCZOS)


def save(img, name, opaque=True):
    if opaque:
        bg = Image.new("RGBA", img.size, WHITE)
        bg.alpha_composite(img)
        img = bg
    path = os.path.join(OUT, name)
    img.save(path, "PNG", optimize=True)
    print("saved", path, img.size)


save(draw_mark(192, rounded=True), "icon-192.png")
save(draw_mark(512, rounded=True), "icon-512.png")
save(draw_mark(512, rounded=False, scale=0.74), "icon-maskable-512.png")   # 안전 여백 74%
save(draw_mark(180, rounded=False), "apple-touch-icon-180.png")
save(draw_mark(1024, rounded=False), "icon-1024.png")
