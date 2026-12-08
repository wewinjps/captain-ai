#!/usr/bin/env python3
"""배포된 GitHub Pages 사이트(https://wewinjps.github.io/captain-ai/)를 실제 Chromium으로 열어 검증한다.

검증 항목
1. 페이지 로드(HTTP 200) / 스플래시 → 본 화면
2. 콘솔 에러 0건, 페이지 JS 예외 0건, 실패 요청 0건
3. manifest.json · sw.js · icons/icon-192.png · icons/icon-512.png 전부 200
4. 서비스워커 등록(scope=/captain-ai/)
5. 화이트/블랙 테마 전환
6. 같은 방 연속 질문 2개 → 진행률 카드 2개가 동시에(각 %·단계) → 답 2개가 각자 자리
   (AI 공급자 응답은 실제 무료 키가 없어 testsupport 로 스텁: 페이지 코드·네트워크 경로는 실제)
7. 1시간 지난 대화 → 앱 재진입 시 새 대화창 + 이전 대화는 목록에 보존

스크린샷: /workspace/deliverables/pages-captain-ai/verify/ 아래
"""
import asyncio
import json
import os
import sys
import time

from playwright.async_api import async_playwright

URL = "https://wewinjps.github.io/captain-ai/"
OUT = "/workspace/deliverables/pages-captain-ai/verify"
os.makedirs(OUT, exist_ok=True)

result = {"url": URL, "assets": {}, "console_errors": [], "page_errors": [], "failed_requests": [], "checks": {}}


def ok(name, passed, detail=""):
    result["checks"][name] = {"pass": bool(passed), "detail": detail}
    print(("PASS " if passed else "FAIL ") + name + (" — " + str(detail) if detail else ""))


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            locale="ko-KR",
            timezone_id="Asia/Seoul",
            is_mobile=True,
            has_touch=True,
        )
        page = await ctx.new_page()

        page.on("console", lambda m: result["console_errors"].append(f"{m.type}: {m.text}")
                if m.type == "error" else None)
        page.on("pageerror", lambda e: result["page_errors"].append(str(e)))
        page.on("requestfailed", lambda r: result["failed_requests"].append(
            f"{r.url} :: {r.failure}"))

        def on_response(r):
            u = r.url
            if "generativelanguage.googleapis.com" in u:
                return
            if any(k in u for k in ("manifest.json", "sw.js", "icon-192.png", "icon-512.png",
                                    "icon-maskable-512.png", "apple-touch-icon-180.png", "pwa-direct.js")):
                result["assets"][u] = r.status
        page.on("response", on_response)

        # --- AI 공급자 스텁: 실제로는 무료 Gemini 키가 없으므로 응답만 대신한다. 2.5초 지연으로 진행률이 보이게.
        calls = []

        async def gemini(route):
            calls.append({"t": time.time(), "url": route.request.url})
            await asyncio.sleep(2.5)
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "candidates": [{
                    "content": {"role": "model", "parts": [{"text": "배포 검증용 답변입니다."}]},
                    "finishReason": "STOP",
                }],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 10},
            }))

        await ctx.route("https://generativelanguage.googleapis.com/**", gemini)
        await ctx.route("https://api.groq.com/**", lambda route: route.abort())

        await ctx.add_init_script(
            "try{localStorage.setItem('mas.keys', JSON.stringify(['TEST-ONLY-NOT-A-REAL-KEY']));"
            "localStorage.setItem('mas.theme','light');}catch(e){}")

        resp = await page.goto(URL, wait_until="domcontentloaded")
        ok("HTTP 200 (page)", resp is not None and resp.status == 200, resp.status if resp else "no response")

        # 스플래시 캡처
        splash_visible = await page.locator("#splash").is_visible() if await page.locator("#splash").count() else False
        title = await page.title()
        splash_title = await page.locator("#splash .sp-title").text_content() if splash_visible else ""
        await page.screenshot(path=f"{OUT}/01-splash.png")
        ok("스플래시 표시", splash_visible and splash_title.strip() == "캡틴 AI", f"title={title!r} sp={splash_title!r}")

        # 스플래시 종료 + 본 화면
        await page.wait_for_selector("#composer", state="visible", timeout=15000)
        await page.wait_for_function("() => !document.getElementById('splash')", timeout=15000)
        await page.wait_for_timeout(400)
        await page.screenshot(path=f"{OUT}/02-main-light.png")
        has_composer = await page.locator("#input").is_visible()
        has_sidebar = await page.locator("#drawer").count() > 0
        ok("본 화면(입력창·사이드바) 렌더", has_composer and has_sidebar)

        # 테마
        theme0 = await page.evaluate("document.documentElement.getAttribute('data-theme')")
        styles = await page.evaluate(
            "()=>{const s=getComputedStyle(document.body);return {bg:s.backgroundColor,color:s.color,font:s.fontFamily};}")
        await page.click("#navBtn")            # 모바일에서는 사이드바를 열어야 테마 버튼이 보인다
        await page.wait_for_timeout(500)
        await page.click("#footTheme")
        await page.wait_for_timeout(400)
        theme1 = await page.evaluate("document.documentElement.getAttribute('data-theme')")
        styles2 = await page.evaluate(
            "()=>{const s=getComputedStyle(document.body);return {bg:s.backgroundColor,color:s.color};}")
        await page.screenshot(path=f"{OUT}/03-main-black.png")
        ok("테마 화이트↔블랙 전환", theme0 != theme1 and styles["bg"] != styles2["bg"],
           f"{theme0}->{theme1} body {styles['bg']}->{styles2['bg']}")
        await page.click("#footTheme")  # 화이트로 되돌림
        await page.wait_for_timeout(300)
        await page.mouse.click(360, 500)  # 사이드바 바깥(스크림)을 눌러 닫기
        await page.wait_for_timeout(500)

        # manifest · sw · 아이콘 (브라우저 캐시 히트까지 반영된 실제 응답)
        for name in ("manifest.json", "sw.js", "icons/icon-192.png", "icons/icon-512.png",
                     "icons/icon-maskable-512.png", "icons/apple-touch-icon-180.png"):
            st = await page.evaluate(
                "async (u)=>{const r=await fetch(u,{cache:'no-store'});"
                "const b=await r.arrayBuffer();return [r.status,r.headers.get('content-type'),b.byteLength];}", name)
            result["assets"][URL + name] = st[0]
            ok(f"asset {name}", st[0] == 200 and st[2] > 0, f"{st[0]} {st[1]} {st[2]}B")
        manifest = await page.evaluate(
            "async()=>{const r=await fetch('manifest.json',{cache:'no-store'});return await r.json();}")
        icon_ok = all(i.get("src") in ("icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png")
                      for i in manifest.get("icons", []))
        ok("manifest 내용(이름·standalone·아이콘 3종)", manifest.get("name") == "캡틴 AI"
           and manifest.get("display") == "standalone" and icon_ok and len(manifest.get("icons", [])) >= 3,
           json.dumps({k: manifest.get(k) for k in ("name", "short_name", "display", "start_url", "theme_color")},
                      ensure_ascii=False))

        # 서비스워커
        sw = await page.evaluate(
            "async()=>{const rs=await navigator.serviceWorker.getRegistrations();"
            "return rs.map(r=>({scope:r.scope,active:!!(r.active||r.installing||r.waiting)}));}")
        ok("서비스워커 등록", any("/captain-ai/" in s["scope"] for s in sw), json.dumps(sw, ensure_ascii=False))

        await page.close()

        # --- AI 상호작용은 서비스워커를 끈 새 컨텍스트에서(Playwright route가 SW 우회 요청을 못 잡으므로)
        ctx2 = await browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2,
            locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True, has_touch=True,
            service_workers="block")
        page = await ctx2.new_page()
        page.on("console", lambda m: result["console_errors"].append(f"[ctx2] {m.type}: {m.text}")
                if m.type == "error" else None)
        page.on("pageerror", lambda e: result["page_errors"].append(f"[ctx2] {e}"))
        page.on("requestfailed", lambda r: result["failed_requests"].append(f"[ctx2] {r.url} :: {r.failure}"))
        await ctx2.route("https://generativelanguage.googleapis.com/**", gemini)
        await ctx2.route("https://api.groq.com/**", lambda route: route.abort())
        await ctx2.add_init_script(
            "try{localStorage.setItem('mas.keys', JSON.stringify(['TEST-ONLY-NOT-A-REAL-KEY']));"
            "localStorage.setItem('mas.theme','light');}catch(e){}")
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_selector("#composer", state="visible", timeout=15000)
        await page.wait_for_function("() => !document.getElementById('splash')", timeout=15000)
        await page.wait_for_timeout(300)

        # --- 병렬/연속 질문: 같은 방에서 두 번 연달아 보낸다
        await page.fill("#input", "첫 번째 테스트 질문입니다. 이번 주 할 일 체크리스트 만들어줘")
        await page.click("#sendBtn")
        await page.wait_for_timeout(600)
        progressed_after_first = await page.locator(".prog").count()
        await page.fill("#input", "두 번째 테스트 질문입니다. 진행률이 동시에 보이는지 확인해줘")
        await page.click("#sendBtn")
        await page.wait_for_timeout(700)
        progs_all = await page.locator("#chatIn .prog").count()
        progs = await page.locator("#chatIn .prog").evaluate_all(
            "els=>els.filter(e=>e.offsetParent!==null && e.innerText.trim()).length")
        prog_texts = await page.locator(".prog").all_inner_texts()
        debug_progs = await page.locator(".prog").evaluate_all(
            "els=>els.map(e=>({vis:e.offsetParent!==null, html:e.outerHTML.slice(0,200)}))")
        result["checks"]["_debug_prog"] = {"pass": True, "detail": json.dumps(debug_progs, ensure_ascii=False)[:1500]}
        input_enabled = await page.locator("#input").is_enabled()
        await page.screenshot(path=f"{OUT}/04-progress-parallel.png")
        ok("첫 질문 진행 중에도 입력창 잠기지 않음", input_enabled and progressed_after_first >= 1,
           f"prog={progressed_after_first}")
        ok("질문 2개 진행률 카드 동시 표시", progs == 2, f"visible_cards={progs} (dom={progs_all}) :: {prog_texts}")
        pct_ok = all("%" in t for t in prog_texts if t.strip()) and any(
            k in " ".join(prog_texts) for k in ("질문 파악", "확인 중", "작성 중", "정리 중"))
        ok("진행률 카드에 단계명 + % 표시", pct_ok, " | ".join(t.replace("\n", " ") for t in prog_texts))

        # 답 2개
        await page.wait_for_function("()=>[...document.querySelectorAll('#chatIn .prog')].filter(e=>e.offsetParent!==null).length===0", timeout=40000)
        await page.wait_for_timeout(600)
        bubbles = await page.locator("#chatIn .md").count()
        answers = await page.locator("#chatIn .md").all_inner_texts()
        users = await page.locator("#chatIn .u, #chatIn [class*=user]").count()
        await page.screenshot(path=f"{OUT}/05-answers.png")
        concurrency = len(calls) >= 2 and abs(calls[0]["t"] - calls[1]["t"]) < 2.0
        ok("답변 2개가 각 질문 아래에 도착", bubbles >= 2 and all("배포 검증용 답변" in a for a in answers[:2]),
           f"answers={len(answers)} :: {[a[:40] for a in answers]}")
        ok("두 요청이 실제로 동시에 나감(Gemini 호출 간격 < 2초)", concurrency,
           f"calls={len(calls)} t0={calls[0]['t'] if calls else None} t1={calls[1]['t'] if calls else None}")

        # --- 1시간 규칙: 2시간 전 대화를 심고 재진입
        await page.evaluate("""()=>{
          const id='cverify_old';
          const old=Date.now()-2*3600*1000;
          const conv={id,title:'두 시간 전 대화',created:old,updated:old,
            messages:[{role:'user',text:'예전 질문',ts:old},{role:'assistant',text:'예전 답변',ts:old}]};
          localStorage.setItem('mas.conv.'+id, JSON.stringify(conv));
          localStorage.setItem('mas.active', id);
          let idx=[]; try{idx=JSON.parse(localStorage.getItem('mas.index')||'[]')}catch(e){}
          idx=idx.filter(x=>x&&x.id!==id); idx.unshift({id,title:conv.title,updated:old});
          localStorage.setItem('mas.index', JSON.stringify(idx));
        }""")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_selector("#composer", state="visible", timeout=15000)
        await page.wait_for_timeout(2500)
        chat_text = (await page.locator("#chatIn").inner_text()).strip()
        top_title = (await page.locator("#topTitle").inner_text()).strip()
        toast = await page.evaluate("()=>{const t=document.querySelector('.toast,#toast');return t?t.innerText:''}")
        # 목록에 이전 대화가 남아 있는지
        await page.click("#navBtn")
        await page.wait_for_timeout(500)
        list_text = await page.locator("#convList").inner_text()
        await page.screenshot(path=f"{OUT}/06-idle-new-conv.png")
        old_gone = ("예전 질문" not in chat_text) and ("예전 답변" not in chat_text)
        ok("1시간 지난 대화 → 빈 새 대화창으로 시작", old_gone and top_title in ("새 대화", ""),
           f"chat={chat_text[:60]!r} title={top_title!r} toast={toast!r}")
        ok("이전 대화는 목록에 보존", "두 시간 전 대화" in list_text, list_text.replace("\n", " / ")[:160])

        # 콘솔/예외/실패 요청
        ok("콘솔 에러 0건", len(result["console_errors"]) == 0, result["console_errors"][:5])
        ok("페이지 JS 예외 0건", len(result["page_errors"]) == 0, result["page_errors"][:5])
        ok("실패 요청 0건", len(result["failed_requests"]) == 0, result["failed_requests"][:5])

        await browser.close()

    passed = sum(1 for c in result["checks"].values() if c["pass"])
    total = len(result["checks"])
    result["summary"] = f"{passed}/{total} 통과"
    print("\n" + result["summary"])
    json.dump(result, open(f"{OUT}/result.json", "w"), ensure_ascii=False, indent=2)
    return 0 if passed == total else 1


sys.exit(asyncio.run(main()))
