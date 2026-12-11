#!/usr/bin/env python3
"""캡틴 AI v5.3.1 → 독립 웹(PWA) 빌드.

원본(products/my-ai-studio/index.html)은 읽기만 하고 절대 쓰지 않는다.
같은 폴더의 pwa-direct.js · cfg.json 을 index.html 안에 넣어 정적 한 장으로 만든다.
"""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/workspace/products/my-ai-studio/index.html"
OUT = os.path.join(HERE, "index.html")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def once(html, old, new, label):
    n = html.count(old)
    assert n == 1, f"[{label}] 패치 지점이 {n}곳입니다(1곳이어야 함)"
    return html.replace(old, new)


src_hash = sha(SRC)
with open(SRC, encoding="utf-8") as f:
    html = f.read()

with open(os.path.join(HERE, "cfg.json"), encoding="utf-8") as f:
    cfg = json.load(f)
with open(os.path.join(HERE, "pwa-direct.js"), encoding="utf-8") as f:
    engine = f.read()

# 1) head — 설치형 메타·아이콘
head_extra = (
    '<meta name="theme-color" content="#FFFFFF">\n'
    '<link rel="manifest" href="manifest.json">\n'
    '<meta name="application-name" content="캡틴 AI">\n'
    '<meta name="mobile-web-app-capable" content="yes">\n'
    '<meta name="apple-mobile-web-app-capable" content="yes">\n'
    '<meta name="apple-mobile-web-app-title" content="캡틴 AI">\n'
    '<meta name="apple-mobile-web-app-status-bar-style" content="default">\n'
    '<link rel="apple-touch-icon" sizes="180x180" href="icons/apple-touch-icon-180.png">\n'
    '<link rel="icon" type="image/png" sizes="192x192" href="icons/icon-192.png">'
)
html = once(html, '<meta name="theme-color" content="#FFFFFF">', head_extra, "head meta")

# 2) 탭 아이콘 — 방패 + 나침반
favicon = (
    "<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%23F4F4F4'/%3E"
    "%3Cpath d='M18 12h28v22c0 10-6.5 15.5-14 18-7.5-2.5-14-8-14-18z' fill='none' stroke='%230D0D0D' stroke-width='3' stroke-linejoin='round'/%3E"
    "%3Cpath d='M32 21l5 11-5 11-5-11z' fill='%230D0D0D'/%3E"
    "%3Cpath d='M27 32h10' stroke='%230D0D0D' stroke-width='2'/%3E"
    "%3C/svg%3E\">"
)
html, n = re.subn(r'<link rel="icon" href="data:image/svg\+xml,[^"]*">', favicon, html)
assert n == 1, f"[favicon] 교체 지점 {n}곳"

# 3) 독립 웹 설정 — 서버가 넣어 주던 초기 데이터(presets·tones)와 실행 설정
boot = (
    "<title>캡틴 AI</title>\n"
    "<script>\n"
    "/* 독립 웹(PWA) 부트스트랩 — 정적 호스팅에는 서버가 없으므로 필요한 값을 페이지에 심는다. */\n"
    "window.__PWA__ = true;\n"
    "window.initialData = " + json.dumps(
        {"version": cfg["version"], "presets": cfg["presets"], "tones": cfg["tones"]},
        ensure_ascii=False, separators=(",", ":")) + ";\n"
    "window.__CFG__ = " + json.dumps(
        {
            "version": cfg["version"],
            "presets": cfg["presets"],
            "tones": cfg["tones"],
            "baseRules": cfg["baseRules"],
            "agentRules": cfg["agentRules"],
            "toolRules": cfg["toolRules"],
            "creativeRules": cfg["creativeRules"],
            "tools": cfg["tools"],
            "flash": cfg["flash"],
            "pro": cfg["pro"],
            # 2026-12-12 — 공모전 맥락일 때만 쓰는 권리 규칙과, 공간별 산출물 형식
            "ipRules": cfg.get("ipRules"),
            "spaces": cfg.get("spaces"),
            # 2026-12-12 — 국가별 통합 상품 허브(deals.html) 동선·약관 규칙
            "dealsHub": cfg.get("dealsHub"),
        },
        ensure_ascii=False, separators=(",", ":")) + ";\n"
    "</script>"
)
html = once(html, "<title>캡틴 AI</title>", boot, "bootstrap")

# 4) Flask 백엔드 대신 브라우저 직결 엔진
marker = "  /* ===PWA-DIRECT=== (독립 PWA 빌드에서 이 자리에 직접 호출 코드가 들어갑니다) */"
html = once(html, marker, engine.rstrip(), "pwa engine")

# 5) 푸터 문구 — 정적 웹 버전 표기
html = once(
    html,
    '<span id="verLine">v5.4.0</span> · 무료 5엔진(제미나이·그록·챗지피티(GitHub)·오픈라우터·무키백업) · 최강 교차검증',
    '<span id="verLine">v' + cfg["version"] + '</span> · 웹(PWA) · 무료 5엔진 직결(챗지피티·제미나이·그록·오픈라우터·무키백업)',
    "version line",
)

# 6) CSS 이름 충돌 수정 — 할 일 패널의 진행 막대(.prog)와 대화의 진행률 카드(.prog)가 같은 이름이라
#    뒤에 나온 5px 막대 규칙이 카드 높이까지 덮어써 진행률 카드가 잘려 보였다. 패널 범위로 한정한다.
#    원본에 이미 반영된 경우(2026-12-08 20:14 이후)에는 그대로 두고 넘어간다.
_old_prog = (
    "  .prog{height:5px;border-radius:99px;background:var(--line-2);overflow:hidden;margin-top:10px}\n"
    "  .prog i{display:block;height:100%;background:var(--ink);border-radius:99px;transition:width .3s}"
)
if _old_prog in html:
    html = once(
        html,
        _old_prog,
        "  /* 할 일 진행 막대 — 대화의 진행률 카드(.prog)와 이름이 겹쳐 카드가 5px로 눌리던 문제를 패널 안으로 한정 */\n"
        "  .panel .prog{height:5px;border-radius:99px;background:var(--line-2);overflow:hidden;margin-top:10px}\n"
        "  .panel .prog i{display:block;height:100%;background:var(--ink);border-radius:99px;transition:width .3s}",
        "todo progress scope",
    )
else:
    assert "  .panel .prog{height:5px" in html, "할 일 진행 막대 범위 한정이 원본에 없습니다"
    print("todo progress scope: 원본에 이미 반영됨(그대로 진행)")

with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)

assert sha(SRC) == src_hash, "원본 index.html 이 바뀌었습니다!"
print("built", OUT, os.path.getsize(OUT), "bytes")
print("원본 무변경 확인 sha256:", src_hash[:16], "…")
