#!/usr/bin/env python3
"""자율 에이전트(agent.js) 검증 — 실제 크로미움으로 화면·루프·게이트·관제·히스토리를 돌려 본다.

검사 항목
  1) 로드: 콘솔 오류 0건 · 상단 🤖 버튼 · 패널 열림 · 390/1280 넘침 0건
  2) 6단계 루프: 이해 → 계획 → 실행 → 관찰 → 검증 → 복구(품질 미달 재시도) 실동작
  3) 승인 게이트: 되돌리기 어려운 단계에서 멈추고 승인 후 계속
  4) 자기 성찰: 계속 미달인 단계가 있으면 보완 단계를 스스로 추가
  5) 나이트호크 총괄 관제: 4종 JSON 진단 → 분석 → 피클 인계 3줄
  6) 히스토리: localStorage 저장 · 다시 보기 · 재실행
  7) 도구 라우터·가림·채점 함수, localStorage 비밀 0건

무료 엔진·나이트호크 호출은 크로미움 라우팅으로 가짜 응답을 준다(실제 키를 쓰지 않는다).
  python3 verify_agent.py            # 로컬(./index.html) 검사
  python3 verify_agent.py --live     # 배포본까지 검사
"""
import json
import os
import re
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "qa-agent")
PORT = 8791

GOOD_1 = """## 12월 떡 소포장 POP 문구 5종

1. **한 입에 쫀득, 우리 동네 떡** — 3,000원 / 1팩
2. **아침엔 한 팩, 오후엔 한 팩** — 3,000원 / 1팩
3. **아이 간식으로 딱, 설탕 줄인 찹쌀떡** — 3,500원 / 1팩
4. **손님 pick! 이번 주 가장 많이 나간 떡** — 2,800원 / 1팩
5. **선물은 작게, 마음은 크게** — 5,000원 / 1보자기

- 가격은 매장 표기 기준이며, [확인 필요: 12월 행사 할인가 적용 여부] 입니다.
- 글자 크기는 60pt 이상, 매장 입구와 냉장 진열대 두 곳에 붙입니다.
"""

BAD_1 = "수익 보장! 최선을 다하겠습니다."

GOOD_REVIEW = """## 검수 의견

- 문구 5종 모두 20자 이내로 POP에 바로 들어갑니다.
- 가격 표기 4곳은 매장 표기와 일치합니다. 5번(5,000원)은 [확인 필요: 보자기 포함가]로 남겼습니다.
- 보증·단정 표현 0건, 개인정보 0건입니다.
- 다음 단계: 인쇄 전 매장 실물 크기(가로 210mm)로 한 번 더 확인하세요.
"""

NH = {
    "runs-status.json": {
        "schema": 1, "generated_at": "2026-12-12T19:29:03+09:00",
        "overall": {"percent": 88, "state": "자율 완료", "done": 31, "target": 33, "tracks_done": 7, "tracks_total": 8, "quality": 92},
        "tracks": [
            {"key": "monitor", "idx": 1, "name": "앱·채널 점검", "state": "완료", "percent": 100, "done": 17, "target": 17},
            {"key": "blog", "idx": 2, "name": "콘텐츠·블로그", "state": "완료", "percent": 100, "done": 9, "target": 9},
            {"key": "brief", "idx": 3, "name": "일일 브리핑", "state": "완료", "percent": 100, "done": 2, "target": 2},
            {"key": "coupang", "idx": 4, "name": "쿠팡·해외제휴", "state": "실패", "percent": 40, "done": 4, "target": 10,
             "error": "제휴 링크 응답 404 (해외 2곳)"},
            {"key": "yt", "idx": 5, "name": "유튜브 3채널", "state": "완료", "percent": 100, "done": 3, "target": 3},
            {"key": "contest", "idx": 6, "name": "공모전 패키지", "state": "완료", "percent": 100, "done": 4, "target": 4},
            {"key": "money", "idx": 7, "name": "수익 발굴", "state": "완료", "percent": 100, "done": 5, "target": 5},
            {"key": "pop", "idx": 8, "name": "POP 틀", "state": "완료", "percent": 100, "done": 3, "target": 3},
        ],
    },
    "engines-status.json": {
        "schema": 1, "updated_at": "2026-12-12T19:29:03+09:00", "engines_total": 25, "engines_ready": 13,
        "ai": {"count": 14, "ready": 10, "order": ["gemini", "groq"],
               "engines": [
                   {"key": "groq-gptoss-20b", "label": "Groq · GPT-OSS 20B", "state": "연결됨", "fail": 0},
                   {"key": "gemini-31-flash-lite", "label": "Gemini 3.1 Flash Lite", "state": "연결됨", "fail": 1, "last_error": "429"},
                   {"key": "openrouter-x", "label": "OpenRouter Nemotron", "state": "대기(키 필요)", "fail": 0},
               ]},
    },
    "blocked-for-pickle.json": {
        "schema": 1, "count": 2, "items": [
            {"id": "pp-1", "title": "대구 리빙랩 지역문제 해결 — 1등 패키지", "platform": "공모전 접수",
             "reason": "본인인증·첨부 업로드 필요", "waited_min": 180, "actor": "피클"},
            {"id": "pp-2", "title": "그린마트 소포장 떡 납품 문의", "platform": "이메일",
             "reason": "거래처 회신 대기", "waited_min": 60, "actor": "피클"},
        ],
    },
    "pending-publish.json": {
        "schema": 1, "items": [
            {"id": "pp-a", "title": "🥒 피클 홍보 — 인스타 릴스 캡션", "platform": "인스타 릴스", "status": "대기", "urgent": True},
            {"id": "pp-b", "title": "12월 떡 소포장 블로그 글", "platform": "블로그", "status": "대기", "urgent": False},
        ],
    },
}


NH_ANALYSIS = ("## 나이트호크 관제 분석\n\n"
               "- 8트랙 중 7개 완료, 4번(쿠팡·해외제휴)만 실패입니다. 원인은 제휴 링크 404로 보입니다.\n"
               "- 엔진은 AI 10/14 연결입니다. OpenRouter는 키가 없어 대기 상태입니다.\n"
               "- 막힌 건 2건, 대기열 2건입니다. 가장 급한 것은 인스타 릴스 캡션입니다.\n\n"
               "**다음 조치 3개**\n"
               "1. 쿠팡·해외제휴 트랙의 404 링크 2곳을 실제 상품 URL로 교체합니다.\n"
               "2. 인스타 릴스 캡션을 오늘 안에 게시합니다(급함 표시).\n"
               "3. [확인 필요: 대구 리빙랩 접수 마감일] 을 확인한 뒤 피클에게 인계합니다.\n")


def _last_user(body):
    for m in reversed(body.get("messages", [])):
        if isinstance(m, dict) and m.get("role") == "user":
            return m.get("content") or ""
    return ""


def mock_answer(body):
    system = body.get("system") or ""
    if not system:
        for m in body.get("messages", []):
            if isinstance(m, dict) and m.get("role") == "system":
                system = m.get("content") or ""
                break
    allmsg = "\n".join(m.get("content", "") for m in body.get("messages", []) if isinstance(m, dict))
    last = _last_user(body)
    if "\u300c\uc774\ud574\u300d" in system:
        return json.dumps({
            "goal": "그린마트 12월 떡 소포장 POP 문구 5종을 만들고 검수한다",
            "deliverable": "POP 문구 5종 + 검수 의견",
            "constraints": ["비용 0원", "바로 인쇄 가능한 길이", "법적 위험 표현 0건"],
            "risks": ["가격 표기는 매장 실제 가격과 맞아야 함"],
            "needsApproval": True, "approvalReasons": ["매장 게시"], "keywords": ["POP", "떡"],
        }, ensure_ascii=False)
    if "\u300c\uacc4\ud68d\u300d" in system:
        if "반성" in allmsg:
            return json.dumps({"steps": [
                {"title": "강제미달 작성", "adapter": "ai", "instruction": "강제미달 결과를 쓴다", "output": "초안", "approval": False},
                {"title": "결과 검수", "adapter": "ai", "instruction": "결과를 검수한다", "output": "검수", "approval": False},
            ]}, ensure_ascii=False)
        return json.dumps({"steps": [
            {"title": "POP 문구 5종 작성", "adapter": "ai",
             "instruction": "12월 떡 소포장 POP 문구 5종을 20자 이내로 만든다", "output": "문구 5종", "approval": False},
            {"title": "매장 게시", "adapter": "handoff",
             "instruction": "완성된 POP를 매장 입구와 진열대에 게시하고 사진을 남긴다", "output": "게시 확인", "approval": True},
            {"title": "결과 검수", "adapter": "ai",
             "instruction": "문구 5종의 길이·가격 표기·위험 표현을 검수한다", "output": "검수 의견", "approval": False},
        ]}, ensure_ascii=False)
    # 실행 단계 — "[이번 단계]" 제목으로 구분한다(지난 결과 텍스트에 흔들리지 않게)
    step = ""
    for line in last.split("\n"):
        if line.startswith("[이번 단계]"):
            step = line
            break
    if "강제미달" in step:
        return "짧음."
    if step.startswith("[이번 단계] 보완"):
        return GOOD_1
    if "보완 지시" in last:
        return GOOD_1
    if "결과 검수" in step:
        return GOOD_REVIEW
    if "막힌 건" in step or "분석" in step:
        return NH_ANALYSIS
    return BAD_1


def route_ai(route):
    try:
        body = json.loads(route.request.post_data or "{}")
    except Exception:
        body = {}
    txt = mock_answer(body)
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps({"choices": [{"message": {"content": txt}}], "usage": {}}))


def route_gemini(route):
    """Gemini 직결 경로 — 사용자 폰과 같은 엔진(키 있음) 상태를 검사한다."""
    try:
        body = json.loads(route.request.post_data or "{}")
    except Exception:
        body = {}
    system = ""
    si = body.get("systemInstruction") or {}
    if isinstance(si, dict):
        parts = si.get("parts") or []
        if parts and isinstance(parts[0], dict):
            system = parts[0].get("text") or ""
    last = ""
    contents = body.get("contents") or []
    if contents:
        parts = contents[-1].get("parts") or []
        last = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
    txt = mock_answer({"system": system, "messages": [{"role": "system", "content": system}, {"role": "user", "content": last}]})
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps({"candidates": [{"content": {"parts": [{"text": txt}]}, "finishReason": "STOP"}]}, ensure_ascii=False))


def route_nh(route):
    name = route.request.url.split("/data/")[-1].split("?")[0]
    route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                  body=json.dumps(NH.get(name, {}), ensure_ascii=False))


def serve():
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                         cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    return p


def prep(page, fails):
    page.route(re.compile(r".*text\.pollinations\.ai.*"), route_ai)
    page.route(re.compile(r".*api\.groq\.com.*"), route_ai)
    page.route(re.compile(r".*generativelanguage\.googleapis\.com.*"), route_ai)
    page.route(re.compile(r".*openrouter\.ai.*"), route_ai)
    page.route(re.compile(r".*nighthawk-command/data/.*"), route_nh)


def open_agent(page, fails, url):
    page.goto(url, wait_until="load")
    page.wait_for_timeout(2500)
    if page.locator("#splash").count() and page.locator("#splash").is_visible():
        try:
            page.locator(".sp-skip").first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(600)
    if not page.locator("#agentBtn").count():
        fails.append("상단 🤖 자율 에이전트 버튼이 없습니다")
        return False
    # 2026-12-12 — 기본 화면이 에이전트다. 버튼을 누르지 않아도 열려 있어야 한다.
    page.wait_for_selector("#agentPanel.on", timeout=6000)
    if not page.locator("#agentPanel.on").count():
        fails.append("첫 화면이 자율 에이전트가 아닙니다(버튼을 눌러야만 열림)")
        page.click("#agentBtn")
        page.wait_for_selector("#agentPanel.on", timeout=6000)
    return page.is_visible("#agInput")


def ensure_agent_open(page, timeout=8000):
    """이미 열려 있으면(기본 화면) 그대로, 닫혀 있으면 🤖 버튼으로 연다."""
    if page.locator("#agentPanel.on").count():
        return True
    page.click("#agentBtn")
    page.wait_for_selector("#agentPanel.on", timeout=timeout)
    return True


def wait_done(page, timeout=90000):
    for _ in range(int(timeout / 250)):
        if page.locator("#agGate.on").count():
            page.wait_for_timeout(200)
            page.click("#agGateOk")
            continue
        if page.locator("#agOutCard").count() and page.locator("#agOutCard").is_visible() and not page.locator("#agRun").is_disabled():
            return True
        page.wait_for_timeout(250)
    return False


def check_overflow(page, tag, fails):
    m = page.evaluate("""() => {
      const p = document.getElementById('agentPanel');
      const d = document.documentElement;
      return { docW: d.scrollWidth, winW: window.innerWidth,
               panelSW: p ? p.scrollWidth : 0, panelCW: p ? p.clientWidth : 0 };
    }""")
    if m["docW"] > m["winW"] + 1:
        fails.append(f"[{tag}] 가로 넘침: 문서 {m['docW']} > 화면 {m['winW']}")
    if m["panelSW"] > m["panelCW"] + 1:
        fails.append(f"[{tag}] 패널 안쪽 가로 넘침: {m['panelSW']} > {m['panelCW']}")
    return m


def run_mobile(browser, fails, base):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale="ko-KR")
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    prep(page, fails)
    if not open_agent(page, fails, base + "index.html"):
        fails.append("에이전트 입력창이 보이지 않습니다")
        return
    check_overflow(page, "390-열림", fails)

    # ── 1) 일반 작업: 게이트 → 복구 → 결과
    page.fill("#agInput", "그린마트 12월 떡 소포장 POP 문구 5종 만들고 검수까지 해줘")
    page.click("#agRun")
    gate_seen = False
    for _ in range(80):
        if page.locator("#agGate.on").count():
            gate_seen = True
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(SHOTS, "390-gate.png"))
            page.click("#agGateOk")
            break
        page.wait_for_timeout(250)
    if not wait_done(page):
        fails.append("첫 실행이 끝나지 않았습니다")
    page.wait_for_timeout(400)

    rows = page.locator("#agLogRows .ag-row").count()
    plan = page.locator("#agPlanCard .ag-pl").count()
    logtext = page.inner_text("#agLogRows")
    outtext = page.inner_text("#agOutMd")
    sumtext = page.inner_text("#agSum")
    if not gate_seen:
        fails.append("승인 게이트가 뜨지 않았습니다")
    if rows < 10:
        fails.append(f"작업 로그가 부족합니다: {rows}줄")
    if plan != 3:
        fails.append(f"계획 단계 수가 3이 아닙니다: {plan}")
    if "복구" not in logtext:
        fails.append("품질 미달 → 복구 재시도 기록이 없습니다")
    if "검수 의견" not in outtext:
        fails.append("마지막 단계 결과가 결과에 없습니다")
    if "평균" not in sumtext:
        fails.append("실행 요약이 없습니다")
    if "이관" not in logtext:
        fails.append("이관 카드 단계가 기록되지 않았습니다")
    check_overflow(page, "390-결과", fails)
    page.screenshot(path=os.path.join(SHOTS, "390-result.png"))
    page.evaluate("document.getElementById('agSum').scrollIntoView({block:'center'})")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, "390-output.png"))
    page.evaluate("document.querySelector('.ag-body').scrollTop = 0")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, "390-top.png"))

    for sel in ["#agLogCopy", "#agLogClear", "#agOutCopy", "#agOutSave", "#agNighthawk"]:
        if not page.locator(sel).count():
            fails.append(f"{sel} 버튼이 없습니다")

    # ── 2) 자기 성찰: 계속 미달인 단계 → 보완 단계 자동 추가
    page.evaluate("document.getElementById('agInput').value=''")
    page.fill("#agInput", "반성 테스트 — 강제미달 포함 작업")
    page.click("#agRun")
    if not wait_done(page):
        fails.append("자기 성찰 실행이 끝나지 않았습니다")
    page.wait_for_timeout(300)
    refl_log = page.inner_text("#agLogRows")
    refl_plan = page.locator("#agPlanCard .ag-pl").count()
    if "자기 성찰" not in refl_log:
        fails.append("자기 성찰(보완 단계) 기록이 없습니다")
    if refl_plan < 3:
        fails.append(f"보완 단계가 계획에 추가되지 않았습니다: {refl_plan}")

    # ── 3) 나이트호크 총괄 관제
    page.click("#agNighthawk")
    if not wait_done(page):
        fails.append("나이트호크 관제 실행이 끝나지 않았습니다")
    page.wait_for_timeout(400)
    nh_out = page.inner_text("#agOutMd")
    nh_log = page.inner_text("#agLogRows")
    if "나이트호크" not in nh_out:
        fails.append("관제 결과에 나이트호크 진단이 없습니다")
    if "트랙" not in nh_out and "8트랙" not in nh_out:
        fails.append("진단표(트랙)가 결과에 없습니다")
    if "인계" not in nh_out and "다음 조치" not in nh_out:
        fails.append("관제 분석 결과가 없습니다")
    page.screenshot(path=os.path.join(SHOTS, "390-nighthawk.png"))

    # ── 4) 히스토리
    hist = page.evaluate("() => { const A = window.CaptainAgent; return { list: A.history().length, route: A.route('나이트호크 현황 진단해줘'), masked: A.mask('연락처 010-1234-5678 계좌 349-0206-1524').text, risks: A.risks('결제하고 게시해줘'), bad: A.score('원금 보장! 무조건 수익 100% 보장').score }; }")
    if hist["list"] < 3:
        fails.append(f"히스토리 저장이 부족합니다: {hist['list']}건")
    if "nighthawk" not in hist["route"]:
        fails.append("도구 라우터가 나이트호크 요청을 고르지 못했습니다: %s" % hist["route"])
    if "010-1234" in hist["masked"]:
        fails.append("휴대폰 번호가 가려지지 않습니다: %s" % hist["masked"])
    if not hist["risks"]:
        fails.append("결제·게시 위험 감지가 동작하지 않습니다")
    if hist["bad"] > 80:
        fails.append("금칙어 문장이 만점에 가깝게 채점됩니다: %s" % hist["bad"])
    if not page.locator("#agHistCard").is_visible():
        fails.append("작업 히스토리 카드가 보이지 않습니다")
    page.evaluate("document.getElementById('agHistCard').scrollIntoView({block:'start'})")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(SHOTS, "390-history.png"))

    # ── 5) 기본 진입 = 에이전트 · 일반 대화 전환/복귀
    if page.evaluate("() => window.CaptainAgent.screen()") != "agent":
        fails.append("기본 화면이 에이전트가 아닙니다")
    if not page.locator("#agChat").is_visible():
        fails.append("💬 일반 대화 전환 버튼이 보이지 않습니다")
    page.click("#agChat")
    page.wait_for_timeout(400)
    if page.locator("#agentPanel.on").count():
        fails.append("💬 일반 대화를 눌러도 에이전트 화면이 닫히지 않습니다")
    if not page.locator("#composer").is_visible():
        fails.append("일반 대화 화면(입력창)이 보이지 않습니다")
    page.click("#agentBtn")
    page.wait_for_selector("#agentPanel.on", timeout=6000)
    if page.evaluate("() => window.CaptainAgent.screen()") != "agent":
        fails.append("🤖 버튼으로 에이전트 화면에 돌아오지 못합니다")

    # ── 6) 스마트 분기: 인사는 6단계·게이트 없이 빠른 답변
    page.evaluate("document.getElementById('agInput').value=''")
    page.fill("#agInput", "안녕")
    page.click("#agRun")
    page.wait_for_selector("#agQuickCard:not([hidden])", timeout=15000)
    page.wait_for_timeout(600)
    q = page.inner_text("#agQuickMd")
    if not q.strip():
        fails.append("인사에 빠른 답변이 나오지 않았습니다")
    if page.locator("#agGate.on").count():
        fails.append("인사인데 승인 게이트가 떴습니다")
    if "6단계로" in page.inner_text("#agQuickCard") and not q.strip():
        fails.append("빠른 답변 카드가 비었습니다")
    if page.evaluate("() => window.CaptainAgent.light('그린마트 POP 문구 5종 만들어줘')"):
        fails.append("일 요청을 인사(빠른 답변)로 잘못 분류했습니다")
    if not page.evaluate("() => window.CaptainAgent.light('고마워')"):
        fails.append("인사를 빠른 답변으로 분류하지 못했습니다")
    page.screenshot(path=os.path.join(SHOTS, "390-quick.png"))
    check_overflow(page, "390-빠른답변", fails)

    # 비밀 저장 점검
    ls = page.evaluate("() => Object.keys(localStorage).filter(k => k.indexOf('mas.agent') === 0)")
    if any("key" in k.lower() or "pat" in k.lower() for k in ls):
        fails.append("에이전트가 저장한 키성 항목이 있습니다: %s" % ls)
    blob = page.evaluate("() => { const h = localStorage.getItem('mas.agent.hist') || ''; return h.length; }")
    if blob > 900000:
        fails.append("히스토리 저장량이 너무 큽니다: %s bytes" % blob)

    if errors:
        fails.append("콘솔 오류 %d건: %s" % (len(errors), " | ".join(errors[:4])))
    ctx.close()


def run_gemini_path(browser, fails):
    """키가 있는 사용자(폰)와 같은 Gemini 직결 경로 — 하루 주요 경로라 따로 검사한다."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.add_init_script("try{localStorage.setItem('mas.keys', JSON.stringify(['AIzaFAKEFORPATHCHECK0123456789']));}catch(e){}")
    page.route(re.compile(r".*generativelanguage\.googleapis\.com.*"), route_gemini)
    page.route(re.compile(r".*nighthawk-command/data/.*"), route_nh)
    page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="load")
    page.wait_for_timeout(2500)
    av = page.evaluate("() => (window.CaptainBridge && window.CaptainBridge.available()) || []")
    if av != ["gemini"]:
        fails.append("키가 있을 때 Gemini 가 1순위가 아닙니다: %s" % av)
    ensure_agent_open(page)
    page.fill("#agInput", "그린마트 POP 문구 만들기")
    page.click("#agRun")
    wait_done(page)
    page.wait_for_timeout(400)
    log = page.inner_text("#agLogRows")
    out = page.inner_text("#agOutMd")
    if "Gemini" not in log:
        fails.append("Gemini 엔진 경로가 로그에 없습니다")
    if "POP 문구" not in out:
        fails.append("Gemini 경로 실행 결과가 비었습니다")
    if errors:
        fails.append("Gemini 경로 콘솔 오류 %d건: %s" % (len(errors), " | ".join(errors[:3])))
    ctx.close()


def run_desktop(browser, fails):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    prep(page, fails)
    if not open_agent(page, fails, f"http://127.0.0.1:{PORT}/index.html"):
        return
    page.fill("#agInput", "진주 국시집 블로그 글 초안 쓰고 확인 필요한 값 표시해줘")
    page.click("#agRun")
    wait_done(page)
    page.wait_for_timeout(400)
    check_overflow(page, "1280", fails)
    page.screenshot(path=os.path.join(SHOTS, "1280-result.png"))
    if errors:
        fails.append("데스크톱 콘솔 오류 %d건: %s" % (len(errors), " | ".join(errors[:4])))
    ctx.close()


def run_live(browser, fails):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    prep(page, fails)
    resp = page.goto("https://wewinjps.github.io/captain-ai/", wait_until="load")
    print("  배포본 HTTP", resp.status if resp else "?")
    if not resp or resp.status != 200:
        fails.append("배포본이 200이 아닙니다")
    page.wait_for_timeout(2600)
    if not open_agent(page, fails, "https://wewinjps.github.io/captain-ai/"):
        return
    page.fill("#agInput", "배포 확인 — 짧게 3단계로 실행해줘")
    page.click("#agRun")
    wait_done(page)
    page.wait_for_timeout(400)
    check_overflow(page, "live-390", fails)
    page.screenshot(path=os.path.join(SHOTS, "live-390.png"))
    if errors:
        fails.append("배포본 콘솔 오류 %d건: %s" % (len(errors), " | ".join(errors[:4])))
    ctx.close()


def main():
    live = "--live" in sys.argv
    os.makedirs(SHOTS, exist_ok=True)
    libs = "/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.local-chromium-libs/root/lib/x86_64-linux-gnu"
    if os.path.isdir("/workspace/.local-chromium-libs/root/usr/lib/x86_64-linux-gnu"):
        os.environ["LD_LIBRARY_PATH"] = libs + ":" + os.environ.get("LD_LIBRARY_PATH", "")
    fails = []
    srv = serve()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            run_mobile(browser, fails, f"http://127.0.0.1:{PORT}/")
            run_gemini_path(browser, fails)
            run_desktop(browser, fails)
            if live:
                run_live(browser, fails)
            browser.close()
    finally:
        srv.terminate()
    if fails:
        print("\n❌ 실패 %d건" % len(fails))
        for f in fails:
            print(" -", f)
        sys.exit(1)
    print("\n✅ 자율 에이전트 검증 통과 — 콘솔 오류 0 · 넘침 0 · 6단계 루프/게이트/복구/자기성찰/관제/히스토리 동작")
    print("   스크린샷:", SHOTS)


if __name__ == "__main__":
    main()
