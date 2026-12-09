#!/usr/bin/env python3
"""캡틴 AI — 📝 블로그 원고함 검증 (로컬 빌드/배포 URL 공용).

python3 verify_blog_drafts.py [URL]
기본값은 배포 주소. 로컬은 http://127.0.0.1:8811/index.html 처럼 넘긴다.

검증: ① ☰ → 원고함 버튼 ② 원고함 목록(최신 7편) ③ 원고 선택 시 제목·태그·본문
④ 제목/본문 복사 동작(클립보드 실제 값 비교) ⑤ 옮겨적기 완료 토글(저장·배지·흐림)
⑥ 콘솔 에러 0건 ⑦ 화이트/블랙 테마 스크린샷
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "https://wewinjps.github.io/captain-ai/"
OUT = "/workspace/deliverables/pages-captain-ai/verify"
TAG = "deploy" if URL.startswith("https://wewinjps.github.io") else "local"
os.makedirs(OUT, exist_ok=True)

checks = {}


def ok(name, passed, detail=""):
    checks[name] = {"pass": bool(passed), "detail": detail}
    print(("PASS " if passed else "FAIL ") + name + (" — " + str(detail) if detail else ""))


async def main():
    console_errors, page_errors = [], []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2,
            locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True, has_touch=True,
            permissions=["clipboard-read", "clipboard-write"],
        )
        page = await ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        r = await page.goto(URL, wait_until="load", timeout=45000)
        ok("페이지 응답", r is not None and r.status == 200, f"HTTP {getattr(r,'status',None)}")
        await page.wait_for_timeout(1200)
        # 스플래시 건너뛰기
        for sel in ["#splashSkip", "#splash.gone"]:
            try:
                await page.click(sel, timeout=700)
                break
            except Exception:
                pass
        await page.wait_for_timeout(900)

        # ① 왼쪽 ☰ → 블로그 원고함 버튼
        await page.click("#navBtn")
        await page.wait_for_timeout(500)
        btn = page.locator("#blogDraftsBtn")
        vis = await btn.is_visible()
        text = (await btn.inner_text()) if vis else ""
        cnt = await page.locator("#blogDraftCount").inner_text() if vis else ""
        ok("① ☰ → 원고함 버튼 표시", vis and "블로그 원고함" in text, f"'{text.strip()}' · 배지 {cnt}")

        # ② 원고함 열기 → 목록
        await btn.click()
        await page.wait_for_timeout(600)
        sheet_on = await page.locator("#draftSheet").evaluate("el => el.classList.contains('on')")
        cards = page.locator(".dw-card")
        n = await cards.count()
        titles = [await cards.nth(i).locator(".ttl").inner_text() for i in range(n)]
        ok("② 목록 표시", sheet_on and n == 7, f"시트 열림={sheet_on} · 카드 {n}편")
        newest = titles[0] if titles else ""
        ok("② 최신 원고가 맨 위", "근로장려금" in newest, newest[:40])

        await page.screenshot(path=f"{OUT}/blog-{TAG}-light-list.png")

        # ③ 원고 선택 → 제목·태그·본문
        await cards.nth(0).click()
        await page.wait_for_timeout(500)
        h1 = await page.locator(".dw-det h1").inner_text()
        tags = await page.locator(".dw-tags").inner_text()
        body = await page.locator("#dwBodyText").inner_text()
        ok("③ 상세: 제목·태그·본문", bool(h1) and "#" in tags and len(body) > 2000,
           f"제목 {len(h1)}자 · 태그 {tags.count('#')}개 · 본문 {len(body)}자")
        await page.screenshot(path=f"{OUT}/blog-{TAG}-light-detail.png")

        # ④-1 제목 복사
        await page.click('[data-copy="title"]')
        await page.wait_for_timeout(350)
        clip = await page.evaluate("() => navigator.clipboard.readText()")
        ok("④ 제목 복사", clip.strip() == h1.strip(), f"클립보드 {len(clip)}자 / 화면 제목 {len(h1)}자")

        # ④-2 본문 전체 복사 (하단 버튼)
        await page.click("#dwCopyBody")
        await page.wait_for_timeout(450)
        clip2 = await page.evaluate("() => navigator.clipboard.readText()")
        ok("④ 본문 전체 복사", clip2.strip() == body.strip(), f"클립보드 {len(clip2)}자 / 화면 본문 {len(body)}자")
        ok("④ 본문 복사 = 제목 제외 순수 본문", not clip2.startswith("제목"), clip2[:28].replace("\n", " "))

        # ⑤ 옮겨적기 완료 토글
        await page.click("#dwDone")
        await page.wait_for_timeout(500)
        done_lbl = await page.locator("#dwDone").inner_text()
        store = await page.evaluate("() => localStorage.getItem('mas.blog.done')")
        stored = json.loads(store) if store else {}
        ok("⑤ 완료 토글 저장", "완료 취소" in done_lbl and len(stored) == 1, f"버튼 '{done_lbl.strip()}' · 저장 {list(stored)[:1]}")
        await page.click("#draftBack")
        await page.wait_for_timeout(450)
        first_cls = await page.locator(".dw-card").nth(0).get_attribute("class")
        badge = await page.locator("#blogDraftCount").inner_text()
        ok("⑤ 목록 흐림 처리·배지 갱신", "done" in (first_cls or "") and badge.strip() == "6",
           f"첫 카드 class='{first_cls}' · 배지 {badge}")

        # 미발행만 보기
        await page.click("#dwOnly")
        await page.wait_for_timeout(400)
        n_only = await page.locator(".dw-card").count()
        ok("⑤ 미발행만 보기", n_only == 6, f"카드 {n_only}편")
        await page.click("#dwOnly")
        await page.wait_for_timeout(300)

        # ⑥ 블랙 테마
        await page.click("#draftClose")
        await page.wait_for_timeout(300)
        await page.click("#navBtn")
        await page.wait_for_timeout(400)
        await page.click("#footTheme")
        await page.wait_for_timeout(500)
        theme = await page.evaluate("() => document.documentElement.getAttribute('data-theme')")
        await page.click("#blogDraftsBtn")
        await page.wait_for_timeout(500)
        await page.screenshot(path=f"{OUT}/blog-{TAG}-dark-list.png")
        await page.locator(".dw-card").nth(1).click()
        await page.wait_for_timeout(500)
        await page.screenshot(path=f"{OUT}/blog-{TAG}-dark-detail.png")
        bg = await page.evaluate("() => getComputedStyle(document.querySelector('#draftSheet')).backgroundColor")
        ok("⑥ 블랙 테마", theme == "dark", f"data-theme={theme} · 시트 배경 {bg}")

        # ⑦ 완료 상태에서 새로고침해도 유지
        await page.reload(wait_until="load")
        await page.wait_for_timeout(1200)
        try:
            await page.click("#splashSkip", timeout=800)
        except Exception:
            pass
        await page.wait_for_timeout(600)
        await page.click("#navBtn")
        await page.wait_for_timeout(400)
        badge2 = await page.locator("#blogDraftCount").inner_text()
        ok("⑦ 새로고침 후 완료 유지", badge2.strip() == "6", f"배지 {badge2}")
        # 테스트로 만든 완료 표시는 되돌린다(사용자 화면 오염 방지)
        await page.evaluate("() => localStorage.removeItem('mas.blog.done')")
        await page.click("#blogDraftsBtn")
        await page.wait_for_timeout(400)
        await page.screenshot(path=f"{OUT}/blog-{TAG}-mobile-light.png")

        ok("콘솔 에러 0건", len(console_errors) == 0, "; ".join(console_errors[:3]) or "없음")
        ok("페이지 예외 0건", len(page_errors) == 0, "; ".join(page_errors[:3]) or "없음")
        await browser.close()

    result = {"url": URL, "checks": checks,
              "all_pass": all(v["pass"] for v in checks.values())}
    with open(f"{OUT}/blog-{TAG}-result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("\nALL PASS" if result["all_pass"] else "\nSOME FAILED")
    return 0 if result["all_pass"] else 1


sys.exit(asyncio.run(main()))
