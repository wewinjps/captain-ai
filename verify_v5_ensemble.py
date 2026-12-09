#!/usr/bin/env python3
"""캡틴 AI v5.0 — 최강 멀티 AI 앙상블 검증 (로컬 빌드/배포 URL 공용).

python3 verify_v5_ensemble.py [URL]
기본값 http://127.0.0.1:8811/index.html (deliverables/pages-captain-ai 를 http.server 로 연 주소)

무료 엔진 호출은 전부 가짜 응답으로 가로채서 확인한다(실제 키·쿼터 소모 없음).
검증:
  A 무키 → 설정 안내
  B 키 1개 → 단일 엔진(교차검증 없음 · 추가 지연 0)
  C 키 3개(기본값) → 주 엔진 + 보조 엔진 2곳 병렬 초안 → 통합 1개 답 · 🔍 원본 요약 보기
  D 보조 엔진 429 → 다음 백업 엔진으로 이어서 통합
  E 보조 엔진 전부 실패 → 주 엔진 답으로 단독 완성(오류 화면 없음)
  F 주 엔진 429 → 살아 있는 엔진 답으로 완성(오류 화면 없음)
  G 설정 '초고속' → 교차검증 없이 1회 호출
  H 진행률 카드에 엔진 이름(⚡) 표시
  I 기존 기능 유지(📝 블로그 원고함 7편·대화 검색·설정 키 입력란)
  J 콘솔·페이지 오류 0건 + 스크린샷
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811/index.html"
OUT = "/workspace/deliverables/pages-captain-ai/verify"
TAG = "deploy" if URL.startswith("https://wewinjps.github.io") else "local"
os.makedirs(OUT, exist_ok=True)

PRIMARY_TEXT = "주 엔진 원본 답변입니다. 확인된 사실 세 가지를 정리했습니다."
DRAFT_TEXT = "보조 엔진 원본 초안입니다. 근거와 예외를 함께 적었습니다."
SYNTH_TEXT = "통합 답안입니다. 두 엔진의 공통 사실과 보완된 근거를 합쳤습니다."

checks = {}
net = {"gemini": 0, "groq": 0, "openrouter": 0, "github": 0, "cerebras": 0, "mistral": 0, "bodies": []}
mode = {"groq": 200, "openrouter": 200, "github": 200, "mistral": 200, "gemini": 200, "delay": 0.0}


def ok(name, passed, detail=""):
    checks[name] = {"pass": bool(passed), "detail": detail}
    print(("PASS " if passed else "FAIL ") + name + (" — " + str(detail) if detail else ""))


def gemini_ok(text):
    return json.dumps({
        "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 20, "totalTokenCount": 30},
    }).encode()


def openai_ok(text):
    return json.dumps({"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}).encode()


async def route_all(route, request):
    url = request.url
    host = ""
    if "generativelanguage.googleapis.com" in url:
        host = "gemini"
    elif "api.groq.com" in url:
        host = "groq"
    elif "openrouter.ai" in url:
        host = "openrouter"
    elif "api.mistral.ai" in url:
        host = "mistral"
    elif "models.github.ai" in url:
        host = "github"
    elif "models.inference.ai.azure.com" in url:
        host = "github"
    elif "api.cerebras.ai" in url:
        host = "cerebras"
    if not host:
        await route.continue_()
        return
    net[host] += 1
    body = request.post_data or ""
    net["bodies"].append({"host": host, "body": body})
    if mode["delay"]:
        await asyncio.sleep(mode["delay"])
    if mode.get(host, 200) != 200:
        await route.fulfill(status=mode[host], content_type="application/json",
                            body=json.dumps({"error": {"message": "rate limit exceeded"}}).encode())
        return
    if host == "gemini":
        text = SYNTH_TEXT if "[작성 규칙]" in body or "\uc791\uc131 \uaddc\uce59" in body else PRIMARY_TEXT
        await route.fulfill(status=200, content_type="application/json", body=gemini_ok(text))
        return
    await route.fulfill(status=200, content_type="application/json", body=openai_ok(DRAFT_TEXT))


async def boot(p, keys=("AIzaFAKEKEY_1234567890",), groq="", orv="", gh="", cb="", mi="", fast=""):
    browser = await p.chromium.launch()
    ctx = await browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True, has_touch=True,
        permissions=["clipboard-read", "clipboard-write"],
    )
    init = (
        "try{"
        "localStorage.setItem('mas.keys', JSON.stringify(%s));"
        "localStorage.setItem('mas.groqKey', %s);"
        "localStorage.setItem('mas.orKey', %s);"
        "localStorage.setItem('mas.ghKey', %s);"
        "localStorage.setItem('mas.cbKey', %s);"
        "localStorage.setItem('mas.miKey', %s);"
        "localStorage.setItem('mas.ensFast', %s);"
        "}catch(e){}"
    ) % (json.dumps(list(keys)), json.dumps(groq), json.dumps(orv), json.dumps(gh), json.dumps(cb), json.dumps(mi), json.dumps(fast))
    await ctx.add_init_script(init)
    page = await ctx.new_page()
    errors, page_errors = [], []
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await page.route("**/*", route_all)
    r = await page.goto(URL, wait_until="load", timeout=45000)
    await page.wait_for_timeout(900)
    for sel in ["#splashSkip", "#splash.gone"]:
        try:
            await page.click(sel, timeout=700)
            break
        except Exception:
            pass
    await page.wait_for_timeout(600)
    return browser, ctx, page, errors, page_errors, (r.status if r else None)


def reset_net():
    net["gemini"] = net["groq"] = net["openrouter"] = net["github"] = net["cerebras"] = net["mistral"] = 0
    net["bodies"] = []
    mode.update({"groq": 200, "openrouter": 200, "github": 200, "mistral": 200, "gemini": 200, "delay": 0.0})


async def ask(page, q, timeout=25000, shot=None):
    await page.fill("#input", q)
    await page.press("#input", "Enter")
    try:
        await page.wait_for_function(
            "() => { const m=document.querySelectorAll('.msg .ai-body'); if(!m.length) return false;"
            " const last=m[m.length-1]; return !last.querySelector('.prog[data-prog]'); }",
            timeout=timeout)
    except Exception:
        pass
    await page.wait_for_timeout(300)
    if shot:
        await page.screenshot(path=f"{OUT}/{shot}", full_page=False)
    return await page.evaluate(
        "() => { const m=document.querySelectorAll('.msg .ai-body'); if(!m.length) return {};"
        " const last=m[m.length-1]; const eb=last.querySelector('.ensbox'); if(eb) eb.open=true;"
        " return {text:(last.querySelector('.md')||{}).innerText||'',"
        "  tag:(last.querySelector('.ens-tag')||{}).innerText||'',"
        "  ens:!!last.querySelector('.ensbox'),"
        "  ensText:(last.querySelector('.ensbox')||{}).innerText||'',"
        "  err:!!last.querySelector('.stopbox'),"
        "  errText:(last.querySelector('.stopbox')||{}).innerText||''}; }")


async def main():
    async with async_playwright() as p:
        # ---------- A 무키 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(p, keys=(), groq="")
        ok("A 페이지 응답", status == 200, f"HTTP {status}")
        await page.fill("#input", "안녕")
        await page.press("#input", "Enter")
        await page.wait_for_timeout(700)
        sheet = await page.locator("#sheet").evaluate("el => el.classList.contains('on')")
        ok("A 무키 → 설정 화면 안내", sheet and net["gemini"] == 0 and net["groq"] == 0,
           f"설정 열림={sheet} · 호출 {net['gemini'] + net['groq']}건")
        await b.close()

        # ---------- B 키 1개 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(p, keys=("AIzaFAKEKEY_1234567890",))
        res = await ask(page, "한 문장으로 자기소개 해줘", shot=f"v5-{TAG}-b-single.png")
        ok("B 키 1개 → 단일 엔진 즉답", PRIMARY_TEXT[:10] in res.get("text", "") and net["gemini"] == 1 and net["groq"] == 0,
           f"gemini {net['gemini']} · groq {net['groq']} · 교차검증={res.get('ens')}")
        ok("B 키 1개 → 교차검증 박스 없음", not res.get("ens"), res.get("tag", ""))
        await b.close()

        # ---------- C 키 3개 = 기본 최강 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890", orv="sk-or-v1-FAKE1234567890")
        res = await ask(page, "이번 주 할 일 정리하고 우선순위 매겨줘", timeout=30000, shot=f"v5-{TAG}-c-ensemble.png")
        bodies = " || ".join(x["body"] for x in net["bodies"])
        ok("C 보조 엔진 두 곳 병렬 초안", net["gemini"] >= 2 and net["groq"] == 1 and net["openrouter"] == 1,
           f"gemini {net['gemini']} · groq {net['groq']} · openrouter {net['openrouter']}")
        ok("C 미국·유럽산 모델만 사용",
           "llama-3.3-70b-versatile" in bodies and "google/gemma-4-31b-it:free" in bodies,
           "gemma/nemotron 계열 OpenRouter 모델 요청 확인")
        bad = [w for w in ("deepseek", "qwen", "glm", "baichuan", "moonshot", "minimax", "yi-")
               if w in bodies.lower()]
        ok("C 요청 본문에 중국계 모델 0건", not bad, str(bad))
        ok("C 통합 답안 출력", SYNTH_TEXT[:12] in res.get("text", ""),
           res.get("text", "")[:40].replace("\n", " "))
        ok("C 원본 요약 보기(접이식)", res.get("ens") and "Groq" in res.get("ensText", "") and "OpenRouter" in res.get("ensText", ""),
           res.get("ensText", "")[:60].replace("\n", " "))
        ok("C 엔진 태그 표시", "교차검증" in res.get("tag", ""), res.get("tag", ""))
        ok("C 오류 화면 없음", not res.get("err"), res.get("errText", "")[:60])
        await b.close()

        # ---------- D 보조 429 → 백업 엔진 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890", orv="sk-or-v1-FAKE1234567890")
        mode["groq"] = 429
        res = await ask(page, "이번 주 할 일 정리해줘", timeout=30000, shot=f"v5-{TAG}-d-backup.png")
        ok("D 보조 429 → 백업 엔진으로 계속", net["groq"] >= 1 and net["openrouter"] >= 1 and "OpenRouter" in res.get("ensText", ""),
           f"groq {net['groq']} · openrouter {net['openrouter']} · {res.get('ensText','')[:50].replace(chr(10),' ')}")
        ok("D 통합 답안 유지", SYNTH_TEXT[:12] in res.get("text", ""), res.get("text", "")[:30])
        await b.close()

        # ---------- E 보조 전부 실패 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890")
        mode["groq"] = 429
        res = await ask(page, "이번 주 할 일 정리해줘", timeout=30000, shot=f"v5-{TAG}-e-solo.png")
        ok("E 보조 전부 실패 → 주 엔진 단독 완성", PRIMARY_TEXT[:12] in res.get("text", "") and not res.get("err"),
           f"답변={res.get('text','')[:24].replace(chr(10),' ')} · 오류={res.get('err')}")
        ok("E 단독 안내 문구", "단독" in res.get("ensText", "") or "단독" in res.get("tag", ""), res.get("ensText", "")[:60])
        await b.close()

        # ---------- F 주 엔진 429 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890")
        mode["gemini"] = 429
        res = await ask(page, "이번 주 할 일 정리해줘", timeout=30000, shot=f"v5-{TAG}-f-primary-down.png")
        ok("F 주 엔진 429 → 답은 완성(오류 화면 없음)",
           bool(res.get("text", "").strip()) and not res.get("err"),
           f"답변={res.get('text','')[:30].replace(chr(10),' ')} · 오류={res.get('err')}")
        await b.close()

        # ---------- G 초고속 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890", orv="sk-or-v1-FAKE1234567890", fast="1")
        res = await ask(page, "이번 주 할 일 정리해줘", timeout=25000)
        ok("G 설정 '초고속' → 교차검증 없음", net["groq"] == 0 and net["openrouter"] == 0 and not res.get("ens"),
           f"gemini {net['gemini']} · groq {net['groq']} · 교차검증={res.get('ens')}")
        await b.close()

        # ---------- H 진행률 + I 기존 기능 ----------
        reset_net()
        b, ctx, page, errs, perrs, status = await boot(
            p, keys=("AIzaFAKEKEY_1234567890",), groq="gsk_FAKE1234567890", orv="sk-or-v1-FAKE1234567890")
        mode["delay"] = 1.2
        await page.fill("#input", "이번 주 할 일 정리해줘")
        await page.press("#input", "Enter")
        stage = ""
        for _ in range(20):
            await page.wait_for_timeout(150)
            stage = await page.evaluate(
                "() => { const e=document.querySelector('.prog-stage'); return e? e.innerText : ''; }")
            if "⚡" in (stage or ""):
                break
        ok("H 진행률 카드에 엔진 이름 표시", "⚡" in (stage or ""), stage)
        await page.screenshot(path=f"{OUT}/v5-{TAG}-h-progress.png")
        await page.wait_for_timeout(3500)

        ver = await page.evaluate("() => (document.getElementById('verLine')||{}).textContent")
        ok("I 버전 표기 v5.1.0", "v5.1.0" in (ver or ""), ver)

        await page.click("#navBtn")
        await page.wait_for_timeout(400)
        drafts_visible = await page.locator("#blogDraftsBtn").is_visible()
        cnt = await page.locator("#blogDraftCount").inner_text()
        ok("I 📝 블로그 원고함 유지", drafts_visible and cnt.strip() == "7", f"배지 {cnt.strip()}")
        search_vis = await page.locator("#searchInp").is_visible()
        ok("I 대화 검색 유지", search_vis, str(search_vis))
        await page.click("#blogDraftsBtn")
        await page.wait_for_timeout(500)
        ncards = await page.locator(".dw-card").count()
        ok("I 원고함 7편 목록", ncards == 7, f"{ncards}장")
        try:
            await page.click("#draftBack", timeout=4000)
        except Exception:
            pass
        try:
            await page.click("#scrim", timeout=3000)
        except Exception:
            pass
        await page.evaluate(
            "() => { ['draftSheet','sheet'].forEach(id=>{const e=document.getElementById(id); if(e) e.classList.remove('on');});"
            " const s=document.getElementById('scrim'); if(s) s.classList.remove('on'); }")
        await page.wait_for_timeout(300)

        await page.evaluate("() => { document.body.classList.remove('nav-open'); const s=document.getElementById('scrim'); if(s) s.classList.remove('on'); }")
        await page.wait_for_timeout(300)
        await page.evaluate("() => document.getElementById('footSetting').click()")
        await page.wait_for_timeout(700)
        settings = await page.evaluate(
            "() => ({or:!!document.getElementById('orKeyInp'), gh:!!document.getElementById('ghKeyInp'),"
            " cb:!!document.getElementById('cbKeyInp'), mi:!!document.getElementById('miKeyInp'), seg:!!document.getElementById('ensSeg'),"
            " now:(document.getElementById('ensNow')||{}).innerText||''})")
        ok("I 설정에 무료 키 4종 + 응답 방식", settings["or"] and settings["gh"] and settings["cb"] and settings["mi"] and settings["seg"],
           settings["now"])
        ok("I 설정 상태 문구", "최강" in settings["now"] and "Gemini" in settings["now"], settings["now"])
        # 키 입력 즉시 저장
        await page.fill("#orKeyInp", "sk-or-v1-NEWKEY999888777")
        await page.wait_for_timeout(300)
        stored = await page.evaluate("() => localStorage.getItem('mas.orKey')")
        ok("I OpenRouter 키 저장", (stored or "").find("NEWKEY999888777") >= 0, stored)
        await page.fill("#miKeyInp", "MISTRALKEY888777")
        await page.wait_for_timeout(300)
        mistored = await page.evaluate("() => localStorage.getItem('mas.miKey')")
        ok("I Mistral 키 저장", (mistored or "").find("MISTRALKEY888777") >= 0, mistored)
        src = await page.evaluate("() => document.documentElement.outerHTML")
        bads = [w for w in ("deepseek", "DeepSeek", "qwen", "Qwen", "GLM", "baichuan", "moonshot", "MiniMax", "minimax")
                if w in src]
        ok("K 화면·스크립트에 중국계 모델 0건", not bads, str(bads))
        await page.screenshot(path=f"{OUT}/v5-{TAG}-settings.png")
        try:
            await page.click("#sheetBack", timeout=3000)
        except Exception:
            await page.evaluate("() => document.getElementById('sheet').classList.remove('on')")
        await page.wait_for_timeout(300)

        dark = await page.evaluate("() => document.getElementById('footTheme')")
        if dark:
            await page.evaluate("() => document.getElementById('footTheme').click()")
            await page.wait_for_timeout(500)
            await page.screenshot(path=f"{OUT}/v5-{TAG}-dark.png")

        ok("J 콘솔 오류 0건", len(errs) == 0, errs[:3])
        ok("J 페이지 오류 0건", len(perrs) == 0, perrs[:3])
        await b.close()

    total = len(checks)
    passed = sum(1 for v in checks.values() if v["pass"])
    print(f"\n{passed}/{total} 통과")
    with open(f"{OUT}/v5-{TAG}-result.json", "w", encoding="utf-8") as f:
        json.dump(checks, f, ensure_ascii=False, indent=1)
    return 0 if passed == total else 1


sys.exit(asyncio.run(main()))
