#!/usr/bin/env python3
"""캡틴 AI 자율 에이전트 V2 검증 — PDF 보고서 · PNG 카드 · GitHub 쓰기 게이트.

검사
  1) 📄 PDF: 결과 카드의 📄 버튼 → A4 보고서(제목·메타·표·본문·권리 푸터) · 인쇄(PDF) 실물 생성
  2) 🖼️ PNG: 1080×1350 카드 렌더 · 미리보기 · PNG 저장(다운로드 실물)
  3) 🐙 GitHub: 일반 화면 숨김 · 관리자+PAT 에서만 라우팅 · 승인 게이트의 repo/path/message · Contents API 커밋 · 실패 코드 안내 · PAT 노출 0건
  4) 390 / 1280 콘솔 오류 0 · 넘침 0

  python3 verify_v2.py            # 로컬(./index.html)
  python3 verify_v2.py --live     # 배포본까지
"""
import base64
import json
import os
import re
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

import verify_agent as va

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "qa-agent")
PORT = 8793
LIVE = "https://wewinjps.github.io/captain-ai/"

GOOD_PDF = """## 12월 떡 소포장 POP 문구 5종

1. **한 입에 쫀득, 우리 동네 떡** — 3,000원 / 1팩
2. **아침엔 한 팩, 오후엔 한 팩** — 3,000원 / 1팩
3. **아이 간식으로 딱, 설탕 줄인 찹쌀떡** — 3,500원 / 1팩
4. **손님 pick! 이번 주 가장 많이 나간 떡** — 2,800원 / 1팩
5. **선물은 작게, 마음은 크게** — 5,000원 / 1보자기

| 문구 | 가격 | 비고 |
|---|---|---|
| 한 입에 쫀득 | 3,000원 | 입구 POP |
| 손님 pick | 2,800원 | 진열대 POP |
| 선물은 작게 | 5,000원 | 보자기 포함 여부 확인 |

- 가격은 매장 표기 기준이며, [확인 필요: 12월 행사 할인가 적용 여부] 입니다.
- 글자 크기는 60pt 이상, 매장 입구와 냉장 진열대 두 곳에 붙입니다.
- 인쇄 전 가로 210mm 실물 크기로 한 번 더 확인합니다.
"""

GH_PAT = "ghp_V2TESTSECRETTOKEN0123456789abcdef"


def _plan_pdf():
    return json.dumps({"steps": [
        {"title": "POP 문구 5종 작성", "adapter": "ai",
         "instruction": "12월 떡 소포장 POP 문구 5종을 20자 이내로 만든다", "output": "문구 5종", "approval": False},
        {"title": "PDF 보고서 조판", "adapter": "pdf",
         "instruction": "지금까지 결과를 A4 보고서로 조판한다", "output": "A4 보고서", "approval": False},
    ]}, ensure_ascii=False)


def _plan_image():
    return json.dumps({"steps": [
        {"title": "카드 문구 정리", "adapter": "ai",
         "instruction": "카드에 넣을 핵심 3~5줄을 정리한다", "output": "핵심 줄", "approval": False},
        {"title": "PNG 카드 렌더", "adapter": "image",
         "instruction": "결과를 1080x1350 카드로 렌더한다", "output": "PNG 카드", "approval": False},
    ]}, ensure_ascii=False)


def _sys(body):
    s = body.get("system") or ""
    if not s:
        for m in body.get("messages", []):
            if isinstance(m, dict) and m.get("role") == "system":
                s = m.get("content") or ""
                break
    return s


def mock(body):
    system = _sys(body)
    last = va._last_user(body)
    if "「이해」" in system:
        return json.dumps({
            "goal": "POP 문구 5종을 만들고 보고서로 정리한다",
            "deliverable": "문구 5종 + A4 보고서",
            "constraints": ["비용 0원", "법적 위험 표현 0건"],
            "risks": [], "needsApproval": False, "approvalReasons": [], "keywords": ["POP", "보고서"],
        }, ensure_ascii=False)
    if "「계획」" in system:
        if "카드" in last:
            return _plan_image()
        return _plan_pdf()
    return GOOD_PDF


def route_ai(route):
    try:
        body = json.loads(route.request.post_data or "{}")
    except Exception:
        body = {}
    txt = mock(body)
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps({"choices": [{"message": {"content": txt}}], "usage": {}}, ensure_ascii=False))


def route_gemini(route):
    try:
        body = json.loads(route.request.post_data or "{}")
    except Exception:
        body = {}
    si = body.get("systemInstruction") or {}
    system = ""
    if isinstance(si, dict):
        parts = si.get("parts") or []
        if parts and isinstance(parts[0], dict):
            system = parts[0].get("text") or ""
    last = ""
    contents = body.get("contents") or []
    if contents:
        last = "\n".join(p.get("text", "") for p in (contents[-1].get("parts") or []) if isinstance(p, dict))
    txt = mock({"system": system, "messages": [{"role": "user", "content": last}]})
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps({"candidates": [{"content": {"parts": [{"text": txt}]}, "finishReason": "STOP"}]},
                                  ensure_ascii=False))


GH = {"put_status": 201, "file_exists": False, "last_put": None, "last_issue": None, "calls": []}


def route_gh(route):
    req = route.request
    hdr = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "authorization,content-type,accept,x-github-api-version",
        "Access-Control-Allow-Methods": "GET,PUT,POST,OPTIONS",
        "Content-Type": "application/json",
    }
    m, url = req.method, req.url
    GH["calls"].append(m + " " + url)
    if m == "OPTIONS":
        return route.fulfill(status=204, headers=hdr)
    if m == "GET" and re.search(r"/repos/[\w.-]+/[\w.-]+$", url.split("?")[0]):
        return route.fulfill(status=200, headers=hdr,
                             body=json.dumps({"default_branch": "main", "full_name": "wewinjps/captain-ai"}))
    if m == "GET" and "/contents/" in url:
        if GH["file_exists"]:
            return route.fulfill(status=200, headers=hdr, body=json.dumps({"sha": "oldsha123", "path": "docs/x.md"}))
        return route.fulfill(status=404, headers=hdr, body=json.dumps({"message": "Not Found"}))
    if m == "PUT" and "/contents/" in url:
        try:
            GH["last_put"] = json.loads(req.post_data or "{}")
        except Exception:
            GH["last_put"] = {}
        if GH["put_status"] >= 400:
            return route.fulfill(status=GH["put_status"], headers=hdr, body=json.dumps({"message": "Forbidden"}))
        return route.fulfill(status=201, headers=hdr, body=json.dumps({
            "content": {"path": "docs/x.md"},
            "commit": {"sha": "deadbeefcafe1234", "html_url": "https://github.com/wewinjps/captain-ai/commit/deadbee"},
        }))
    if m == "POST" and url.split("?")[0].endswith("/issues"):
        try:
            GH["last_issue"] = json.loads(req.post_data or "{}")
        except Exception:
            GH["last_issue"] = {}
        return route.fulfill(status=201, headers=hdr, body=json.dumps({
            "html_url": "https://github.com/wewinjps/captain-ai/issues/7", "number": 7}))
    return route.fulfill(status=200, headers=hdr, body="{}")


def serve():
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                         cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    return p


def prep(page):
    page.route(re.compile(r".*text\.pollinations\.ai.*"), route_ai)
    page.route(re.compile(r".*api\.groq\.com.*"), route_ai)
    page.route(re.compile(r".*generativelanguage\.googleapis\.com.*"), route_ai)
    page.route(re.compile(r".*openrouter\.ai.*"), route_ai)
    page.route(re.compile(r".*nighthawk-command/data/.*"), va.route_nh)
    page.route(re.compile(r".*api\.github\.com.*"), route_gh)


def errors_of(page):
    errs = []

    def on_console(m):
        if m.type != "error":
            return
        try:
            url = (m.location or {}).get("url", "")
        except Exception:
            url = ""
        # 일부러 실패시키는 GitHub 호출(Contents 404·PUT 403)은 기대된 오류다 — 아래에서 따로 검사한다.
        if "api.github.com" in url:
            return
        errs.append(m.text + (" @ " + url if url else ""))

    page.on("console", on_console)
    page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    return errs


def overflow(page, tag, fails):
    m = page.evaluate("""() => {
      const d = document.documentElement;
      const p = document.getElementById('agentPanel');
      const r = document.getElementById('agReport');
      return { docW: d.scrollWidth, winW: window.innerWidth,
               panelSW: p ? p.scrollWidth : 0, panelCW: p ? p.clientWidth : 0,
               repSW: r ? r.scrollWidth : 0, repCW: r ? r.clientWidth : 0 };
    }""")
    if m["docW"] > m["winW"] + 1:
        fails.append(f"[{tag}] 가로 넘침: 문서 {m['docW']} > 화면 {m['winW']}")
    if m["repSW"] > m["repCW"] + 1:
        fails.append(f"[{tag}] 보고서 넘침: {m['repSW']} > {m['repCW']}")
    return m


def begin(page, text):
    """입력 → 실행 → 실제로 돌기 시작(버튼 disabled)한 것을 확인한 뒤 기다린다."""
    page.evaluate("document.getElementById('agInput').value=''")
    page.fill("#agInput", text)
    page.click("#agRun")
    for _ in range(50):
        if page.evaluate("() => !!document.getElementById('agRun').disabled"):
            return True
        page.wait_for_timeout(100)
    return False


def open_panel(page, timeout=8000):
    """기본 화면이 에이전트이므로, 이미 열려 있으면 누르지 않는다(누르면 닫힌다)."""
    if page.locator("#agentPanel.on").count():
        return True
    page.click("#agentBtn")
    page.wait_for_selector("#agentPanel.on", timeout=timeout)
    return True


def wait_out(page, needle, timeout=90):
    for _ in range(int(timeout * 4)):
        try:
            if needle in page.inner_text("#agOutMd"):
                return True
        except Exception:
            pass
        page.wait_for_timeout(250)
    return False


def run_pdf(page, fails, tag, shot_prefix):
    page.evaluate("document.getElementById('agInput').value=''")
    begin(page, "그린마트 12월 떡 소포장 POP 문구 5종 만들고 PDF 보고서로 저장해줘")
    if not va.wait_done(page):
        fails.append(f"[{tag}] PDF 실행이 끝나지 않았습니다")
        return
    try:
        page.wait_for_selector("#agReport.on", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(600)
    if not page.locator("#agReport").is_visible():
        fails.append(f"[{tag}] PDF 보고서 화면이 자동으로 열리지 않았습니다")
        page.screenshot(path=os.path.join(SHOTS, shot_prefix + "-pdf-fail.png"))
        return
    sheet = page.inner_text("#agrSheet")
    for need in ["CAPTAIN AI · REPORT", "MoneyArchiveLab", "ⓒ 2026", "요약 표", "품질", "0원"]:
        if need not in sheet:
            fails.append(f"[{tag}] 보고서에 '{need}' 이 없습니다")
    if not page.locator("#agrSheet table").count():
        fails.append(f"[{tag}] 보고서에 표가 없습니다")
    has_btn = page.locator("#agOutPdf").count() and page.locator("#agOutPng").count()
    if not has_btn:
        fails.append(f"[{tag}] 결과 카드에 📄 PDF / 🖼️ PNG 버튼이 없습니다")
    page.screenshot(path=os.path.join(SHOTS, shot_prefix + "-pdf.png"))
    overflow(page, tag + "-pdf", fails)

    # 인쇄(PDF) 실물 — 인쇄용 클래스 + print 미디어로 A4 PDF 를 만든다
    pdf_rel = os.path.join("qa-agent", shot_prefix + "-report.pdf")
    page.evaluate("document.body.classList.add('ag-printing')")
    page.emulate_media(media="print")
    page.pdf(path=os.path.join(HERE, pdf_rel), format="A4", print_background=True)
    page.emulate_media(media="screen")
    page.evaluate("document.body.classList.remove('ag-printing')")
    try:
        import pypdf
        rd = pypdf.PdfReader(os.path.join(HERE, pdf_rel))
        page_count = len(rd.pages)
        txt = (rd.pages[0].extract_text() or "") + (rd.pages[-1].extract_text() or "")
        if page_count < 1:
            fails.append(f"[{tag}] 인쇄 PDF 페이지가 없습니다")
        if "MoneyArchiveLab" not in re.sub(r"\s+", "", txt):
            fails.append(f"[{tag}] 인쇄 PDF 에 권리 푸터가 없습니다: {txt[:120]!r}")
    except Exception as e:
        fails.append(f"[{tag}] 인쇄 PDF 검사 실패: {e}")

    # 닫고 📄 버튼으로 다시 열기
    if page.locator("#agrClose").is_visible():
        page.click("#agrClose")
    page.wait_for_timeout(250)
    if page.locator("#agReport").is_visible():
        fails.append(f"[{tag}] 보고서 닫기가 동작하지 않습니다")
    page.click("#agOutPdf")
    page.wait_for_timeout(400)
    if not page.locator("#agReport").is_visible():
        fails.append(f"[{tag}] 📄 PDF 버튼으로 다시 열리지 않습니다")
    if page.locator("#agrClose").is_visible():
        page.click("#agrClose")
    page.wait_for_timeout(200)


def run_png(page, fails, tag, shot_prefix):
    begin(page, "12월 떡 소포장 POP 문구를 카드 이미지로 만들어줘")
    if not va.wait_done(page):
        fails.append(f"[{tag}] PNG 실행이 끝나지 않았습니다")
        return
    try:
        page.wait_for_selector("#agPng.on", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(400)
    if not page.locator("#agPng").is_visible():
        fails.append(f"[{tag}] PNG 카드 화면이 자동으로 열리지 않았습니다")
        page.screenshot(path=os.path.join(SHOTS, shot_prefix + "-card-fail.png"))
        return
    dims = page.evaluate("() => { const c = document.getElementById('agPngCanvas'); return [c.width, c.height]; }")
    if dims != [1080, 1350]:
        fails.append(f"[{tag}] 캔버스 크기가 1080×1350 이 아닙니다: {dims}")
    page.screenshot(path=os.path.join(SHOTS, shot_prefix + "-card-preview.png"))
    png_rel = os.path.join("qa-agent", shot_prefix + "-card.png")
    try:
        with page.expect_download(timeout=15000) as dl:
            page.click("#agPngSave")
        d = dl.value
        d.save_as(os.path.join(HERE, png_rel))
    except Exception as e:
        fails.append(f"[{tag}] PNG 저장 다운로드가 시작되지 않았습니다: {e}")
    try:
        from PIL import Image
        im = Image.open(os.path.join(HERE, png_rel))
        if im.size != (1080, 1350):
            fails.append(f"[{tag}] 저장된 PNG 크기가 다릅니다: {im.size}")
    except Exception as e:
        fails.append(f"[{tag}] 저장된 PNG 검사 실패: {e}")
    if page.locator("#agPngClose").is_visible():
        page.click("#agPngClose")
    page.wait_for_timeout(200)
    if page.locator("#agPng").is_visible():
        fails.append(f"[{tag}] PNG 미리보기 닫기가 동작하지 않습니다")


def run_github(page, fails, tag):
    # ① 일반 화면 — 카드 숨김 · PAT 가 있어도 라우팅 제외
    page.evaluate("sessionStorage.setItem('mas.agent.pat', '%s')" % GH_PAT)
    page.reload(wait_until="load")
    page.wait_for_timeout(2200)
    if page.locator("#splash").count() and page.locator("#splash").is_visible():
        try:
            page.locator(".sp-skip").first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(500)
    open_panel(page)
    vis = page.evaluate("() => { const n = document.getElementById('agPatCard'); return n ? n.getBoundingClientRect().height : -1; }")
    if vis > 0:
        fails.append(f"[{tag}] 일반 화면에 GitHub/PAT 카드가 보입니다(h={vis})")
    route = page.evaluate("() => window.CaptainAgent.route('깃허브 저장소에 커밋해줘')")
    if "github.write" in route:
        fails.append(f"[{tag}] 일반 화면인데 라우터가 github.write 를 골랐습니다: {route}")
    if page.evaluate("() => window.CaptainAgent.githubReady()"):
        fails.append(f"[{tag}] 일반 화면인데 githubReady() 가 true 입니다")

    # ② 관리자 모드 + PAT — 카드 표시 · 라우팅 · 승인 게이트 · 커밋
    page.evaluate("document.body.classList.add('adm-ok')")
    page.wait_for_timeout(250)
    vis = page.evaluate("() => { const n = document.getElementById('agPatCard'); return n ? n.getBoundingClientRect().height : -1; }")
    if vis <= 0:
        fails.append(f"[{tag}] 관리자 모드인데 GitHub 카드가 보이지 않습니다(h={vis})")
    if not page.evaluate("() => window.CaptainAgent.githubReady()"):
        fails.append(f"[{tag}] 관리자+PAT 인데 githubReady() 가 false 입니다")
    route = page.evaluate("() => window.CaptainAgent.route('깃허브 저장소에 커밋해줘')")
    if "github.write" not in route:
        fails.append(f"[{tag}] 관리자 모드인데 라우터가 github.write 를 고르지 않았습니다: {route}")

    page.fill("#agGhRepo", "wewinjps/captain-ai")
    page.fill("#agGhPath", "docs/v2-report.md")
    page.fill("#agGhMsg", "docs: 캡틴 AI V2 보고서")
    page.fill("#agGhBody", "# 캡틴 AI V2 보고서\n\n- PDF·PNG·GitHub 어댑터 검증\n")
    GH["put_status"] = 201
    GH["last_put"] = None
    page.click("#agGhRun")
    gate_seen = False
    for _ in range(60):
        if page.locator("#agGate.on").count():
            gate_seen = True
            gt = page.inner_text("#agGate")
            page.screenshot(path=os.path.join(SHOTS, tag + "-gh-gate.png"))
            for need in ["저장소: wewinjps/captain-ai", "docs/v2-report.md", "docs: 캡틴 AI V2 보고서", "GitHub 저장소에 실제로 기록"]:
                if need not in gt:
                    fails.append(f"[{tag}] 승인 게이트에 '{need}' 가 없습니다")
            if GH["last_put"] is not None:
                fails.append(f"[{tag}] 승인 전에 이미 커밋 요청이 나갔습니다")
            page.click("#agGateOk")
            break
        page.wait_for_timeout(250)
    if not gate_seen:
        fails.append(f"[{tag}] GitHub 승인 게이트가 뜨지 않았습니다")
    if not wait_out(page, "GitHub 파일 커밋 — 완료"):
        fails.append(f"[{tag}] GitHub 커밋 실행이 끝나지 않았습니다")
    page.wait_for_timeout(300)
    out = page.inner_text("#agOutMd")
    if "GitHub 파일 커밋 — 완료" not in out:
        fails.append(f"[{tag}] 커밋 완료 결과가 없습니다: {out[:160]}")
    if "commit/deadbee" not in out:
        fails.append(f"[{tag}] 커밋 주소가 결과에 없습니다")
    put = GH["last_put"] or {}
    if put.get("message") != "docs: 캡틴 AI V2 보고서":
        fails.append(f"[{tag}] 커밋 메시지가 다릅니다: {put.get('message')!r}")
    try:
        body = base64.b64decode(put.get("content", "")).decode("utf-8")
    except Exception:
        body = ""
    if "PDF·PNG·GitHub 어댑터 검증" not in body:
        fails.append(f"[{tag}] 커밋 본문이 보낸 내용과 다릅니다: {body[:80]!r}")
    if put.get("sha"):
        fails.append(f"[{tag}] 새 파일인데 sha 를 보냈습니다: {put.get('sha')}")
    page.screenshot(path=os.path.join(SHOTS, tag + "-gh-done.png"))

    # ③ 실패 — 403 이면 한국어 안내 + 크래시 없음
    GH["put_status"] = 403
    page.fill("#agGhBody", "두 번째 커밋 실패 확인")
    page.click("#agGhRun")
    for _ in range(60):
        if page.locator("#agGate.on").count():
            page.click("#agGateOk")
            break
        page.wait_for_timeout(250)
    wait_out(page, "커밋하지 못했습니다", 40)
    page.wait_for_timeout(200)
    out2 = page.inner_text("#agOutMd")
    if "커밋하지 못했습니다" not in out2 or "권한" not in out2:
        fails.append(f"[{tag}] 403 실패 안내가 부족합니다: {out2[:200]}")

    # ④ 비밀값이 든 내용은 커밋 금지
    GH["put_status"] = 201
    GH["last_put"] = None
    page.fill("#agGhBody", "API 키: gsk_ABCDEFGHIJKLMNOPQRSTUVWX")
    page.click("#agGhRun")
    for _ in range(60):
        if page.locator("#agGate.on").count():
            page.click("#agGateOk")
            break
        page.wait_for_timeout(250)
    wait_out(page, "비밀값이 들어 있습니다", 40)
    page.wait_for_timeout(200)
    out3 = page.inner_text("#agOutMd")
    if "비밀값이 들어 있습니다" not in out3:
        fails.append(f"[{tag}] 비밀값 커밋 차단이 동작하지 않습니다: {out3[:160]}")
    if GH["last_put"] is not None:
        fails.append(f"[{tag}] 비밀값이 든 내용이 GitHub 으로 나갔습니다")

    # ⑤ PAT 노출 0건
    txt = page.inner_text("body")
    if GH_PAT in txt or GH_PAT[-12:] in txt:
        fails.append(f"[{tag}] PAT 가 화면 글자에 남았습니다")
    ls = page.evaluate("() => JSON.stringify(localStorage)")
    if GH_PAT in ls:
        fails.append(f"[{tag}] PAT 가 localStorage 에 저장됐습니다")
    page.evaluate("document.body.classList.remove('adm-ok')")


def mobile(browser, base, fails):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale="ko-KR")
    page = ctx.new_page()
    errs = errors_of(page)
    prep(page)
    page.goto(base + "index.html", wait_until="load")
    page.wait_for_timeout(2400)
    if page.locator("#splash").count() and page.locator("#splash").is_visible():
        try:
            page.locator(".sp-skip").first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(500)
    ver = page.evaluate("() => window.__CAPTAIN_AGENT__")
    if ver != "2.1.0":
        fails.append(f"에이전트 버전이 2.1.0 이 아닙니다: {ver}")
    # 2026-12-12 — 첫 화면이 곧 에이전트(버튼 클릭 없음) + 💬 일반 대화 보조 전환
    page.wait_for_selector("#agentPanel.on", timeout=6000)
    if not page.locator("#agentPanel.on").count():
        fails.append("[390] 첫 화면이 자율 에이전트가 아닙니다")
        open_panel(page)
    if not page.locator("#agChat").is_visible():
        fails.append("[390] 💬 일반 대화 전환 버튼이 보이지 않습니다")
    page.click("#agChat")
    page.wait_for_timeout(400)
    if page.locator("#agentPanel.on").count():
        fails.append("[390] 일반 대화로 전환되지 않습니다")
    open_panel(page)
    overflow(page, "390-열림", fails)
    run_pdf(page, fails, "390", "390")
    run_png(page, fails, "390", "390")
    run_github(page, fails, "390")
    if errs:
        fails.append("390 콘솔 오류 %d건: %s" % (len(errs), " | ".join(errs[:4])))
    ctx.close()


def desktop(browser, base, fails):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
    page = ctx.new_page()
    errs = errors_of(page)
    prep(page)
    page.goto(base + "index.html", wait_until="load")
    page.wait_for_timeout(2400)
    if page.locator("#splash").count() and page.locator("#splash").is_visible():
        try:
            page.locator(".sp-skip").first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(500)
    open_panel(page)
    run_pdf(page, fails, "1280", "1280")
    page.screenshot(path=os.path.join(SHOTS, "1280-v2.png"))
    if errs:
        fails.append("1280 콘솔 오류 %d건: %s" % (len(errs), " | ".join(errs[:4])))
    ctx.close()


def live_captain(browser, fails):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
    page = ctx.new_page()
    errs = errors_of(page)
    prep(page)
    resp = page.goto(LIVE, wait_until="load")
    print("  captain-ai 배포본 HTTP", resp.status if resp else "?")
    if not resp or resp.status != 200:
        fails.append("캡틴 AI 배포본이 200 이 아닙니다")
    page.wait_for_timeout(2600)
    if page.locator("#splash").count() and page.locator("#splash").is_visible():
        try:
            page.locator(".sp-skip").first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(500)
    js = page.request.get(LIVE + "agent.js?v=" + str(int(time.time())))
    if "id: \"github.write\"" not in js.text() or "id: \"pdf\"" not in js.text():
        fails.append("배포본 agent.js 에 V2 어댑터(pdf·github.write)가 없습니다")
    if js.text().count("2-V2") == 0:
        fails.append("배포본 agent.js 가 V2 빌드가 아닙니다")
    if js.text().count("2-V3") == 0:
        fails.append("배포본 agent.js 가 V2.1(에이전트 기본 화면) 빌드가 아닙니다")
    sw = page.request.get(LIVE + "sw.js")
    if "5.8.0" not in sw.text():
        fails.append("배포본 sw.js 캐시 버전이 5.8.0 이 아닙니다")
    ver = page.evaluate("() => window.__CAPTAIN_AGENT__")
    if ver != "2.1.0":
        fails.append(f"배포본 에이전트 버전: {ver}")
    page.wait_for_selector("#agentPanel.on", timeout=8000)
    if not page.locator("#agentPanel.on").count():
        fails.append("배포본 첫 화면이 자율 에이전트가 아닙니다")
        open_panel(page)
    run_pdf(page, fails, "live-390", "live-390")
    overflow(page, "live-390", fails)
    page.screenshot(path=os.path.join(SHOTS, "live-390-v2.png"))
    if errs:
        fails.append("배포본 콘솔 오류 %d건: %s" % (len(errs), " | ".join(errs[:4])))
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    libs = "/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.local-chromium-libs/root/lib/x86_64-linux-gnu"
    if os.path.isdir("/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu"):
        os.environ["LD_LIBRARY_PATH"] = libs + ":" + os.environ.get("LD_LIBRARY_PATH", "")
    fails = []
    srv = serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            mobile(b, "http://127.0.0.1:%d/" % PORT, fails)
            desktop(b, "http://127.0.0.1:%d/" % PORT, fails)
            if "--live" in sys.argv:
                live_captain(b, fails)
            b.close()
    finally:
        srv.terminate()
    if fails:
        print("\n❌ 실패 %d건" % len(fails))
        for f in fails:
            print(" -", f)
        sys.exit(1)
    print("\n✅ V2 검증 통과 — PDF(A4·인쇄 실물)·PNG(1080×1350 저장)·GitHub(숨김/게이트/커밋/실패/비밀값 차단) · 콘솔 오류 0 · 넘침 0")
    print("   스크린샷·산출물:", SHOTS)


if __name__ == "__main__":
    main()
