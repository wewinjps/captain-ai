#!/usr/bin/env python3
"""캐릭터 아바타 확대 컷 — 4상태 · 2테마. 눈으로 확인하기 위한 도구."""
import asyncio, os, sys
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811/index.html"
OUT = "/workspace/deliverables/pages-captain-ai/verify"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for theme in ("light", "dark"):
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=4,
                                      locale="ko-KR", is_mobile=True, has_touch=True)
            await ctx.add_init_script("try{localStorage.setItem('mas.theme',%r);}catch(e){}" % theme)
            page = await ctx.new_page()
            await page.goto(URL, wait_until="load")
            await page.wait_for_timeout(600)
            for sel in ["#splashSkip", "#splash.gone"]:
                try:
                    await page.click(sel, timeout=600)
                    break
                except Exception:
                    pass
            await page.wait_for_timeout(500)
            for st in ("idle", "listening", "thinking", "speaking"):
                await page.evaluate("s => document.getElementById('avaHero').setAttribute('data-state', s)", st)
                for t in (250, 700, 1200):
                    await page.wait_for_timeout(t if t == 250 else 450 if t == 700 else 500)
                    await page.locator("#avaHero").screenshot(path=f"{OUT}/pet-{theme}-{st}-{t}.png")
            # 상단바 전체 컷
            await page.evaluate("() => document.getElementById('avaHero').setAttribute('data-state','idle')")
            await page.locator("#topbar").screenshot(path=f"{OUT}/pet-{theme}-topbar.png")
            await ctx.close()
        await b.close()

asyncio.run(main())
print("done")
