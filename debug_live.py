import asyncio, json
from playwright.async_api import async_playwright

URL = "https://wewinjps.github.io/captain-ai/"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                                  is_mobile=True, has_touch=True, service_workers="block")
        page = await ctx.new_page()
        reqs = []
        page.on("request", lambda r: reqs.append((r.method, r.url[:120], r.resource_type)))
        page.on("console", lambda m: print("CONSOLE", m.type, m.text[:300]))
        page.on("pageerror", lambda e: print("PAGEERROR", str(e)[:300]))

        async def gemini(route):
            print("ROUTE HIT", route.request.url[:120])
            await asyncio.sleep(1.0)
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "candidates": [{"content": {"role": "model", "parts": [{"text": "테스트 답변"}]},
                                "finishReason": "STOP"}]}))

        await ctx.route("https://generativelanguage.googleapis.com/**", gemini)
        await ctx.add_init_script("try{localStorage.setItem('mas.keys', JSON.stringify(['TEST-ONLY-NOT-A-REAL-KEY']));}catch(e){}")
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_selector("#composer", state="visible")
        await page.wait_for_function("() => !document.getElementById('splash')")
        await page.fill("#input", "테스트 질문")
        await page.click("#sendBtn")
        for i in range(8):
            await page.wait_for_timeout(2000)
            info = await page.evaluate("""()=>{
              const msgs=(window.CaptainAI&&window.CaptainAI.state.conv.messages)||[];
              return msgs.map(m=>({role:m.role,pending:!!m.pending,text:(m.text||'').slice(0,60),
                stage:m.progStage,pct:m.progPct,err:!!m.err,note:(m.note||'').slice(0,120)}));
            }""")
            print(i, json.dumps(info, ensure_ascii=False)[:500])
        print("GEMINI-ish requests:", [r for r in reqs if "googleapis" in r[1] or "groq" in r[1]][:10])
        await page.screenshot(path="/workspace/deliverables/pages-captain-ai/verify/debug.png")
        await b.close()

asyncio.run(main())
