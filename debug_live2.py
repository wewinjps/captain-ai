import asyncio, json
from playwright.async_api import async_playwright

URL = "https://wewinjps.github.io/captain-ai/"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                                  is_mobile=True, has_touch=True, service_workers="block")
        page = await ctx.new_page()
        page.on("console", lambda m: print("CONSOLE", m.type, m.text[:200]))
        page.on("pageerror", lambda e: print("PAGEERROR", str(e)[:300]))
        calls = []

        async def gemini(route):
            calls.append(route.request.url[-60:])
            await asyncio.sleep(2.5)
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "candidates": [{"content": {"role": "model", "parts": [{"text": "배포 검증용 답변입니다."}]},
                                "finishReason": "STOP"}]}))

        await ctx.route("https://generativelanguage.googleapis.com/**", gemini)
        await ctx.add_init_script("try{localStorage.setItem('mas.keys', JSON.stringify(['TEST-ONLY-NOT-A-REAL-KEY']));}catch(e){}")
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_selector("#composer", state="visible")
        await page.wait_for_function("() => !document.getElementById('splash')")
        await page.fill("#input", "첫 번째 질문")
        await page.click("#sendBtn")
        await page.wait_for_timeout(700)
        await page.fill("#input", "두 번째 질문")
        await page.click("#sendBtn")
        await page.wait_for_timeout(700)
        dump = await page.evaluate("""()=>{
          const out={progs:[], msgs:[]};
          document.querySelectorAll('.prog').forEach(e=>{
            out.progs.push({vis:e.offsetParent!==null, txt:e.innerText.replace(/\\n/g,'|'),
              parent:e.parentElement&&e.parentElement.className, inChat:!!e.closest('#chatIn'),
              chain:(function(){let p=[],n=e;for(let i=0;i<4&&n;i++){p.push(n.tagName+'.'+n.className);n=n.parentElement}return p.join(' < ')})()});
          });
          const msgs=(window.CaptainAI&&window.CaptainAI.state.conv.messages)||[];
          out.msgs=msgs.map(m=>({role:m.role,pending:!!m.pending,text:(m.text||'').slice(0,30)}));
          return out;
        }""")
        print(json.dumps(dump, ensure_ascii=False, indent=1))
        for i in range(10):
            await page.wait_for_timeout(2000)
            st = await page.evaluate("""()=>({
              progDom:document.querySelectorAll('.prog').length,
              progVis:[...document.querySelectorAll('.prog')].filter(e=>e.offsetParent!==null).length,
              msgs:((window.CaptainAI&&window.CaptainAI.state.conv.messages)||[]).map(m=>({r:m.role,p:!!m.pending,t:(m.text||'').slice(0,20),e:!!m.err}))
            })""")
            print(i, json.dumps(st, ensure_ascii=False)[:400])
        print("calls", calls)
        await page.screenshot(path="/workspace/deliverables/pages-captain-ai/verify/debug2.png", full_page=True)
        await b.close()

asyncio.run(main())
