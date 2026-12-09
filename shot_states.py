#!/usr/bin/env python3
"""앱 안에서 실제 상태를 태워 상단 캐릭터를 확대 컷한다(가짜 STT/TTS 주입)."""
import asyncio, json, sys
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811/index.html"
OUT = "/workspace/deliverables/pages-captain-ai/verify"

FAKE_SR = r"""
class FakeRecognition {
  start(){ const s=this; setTimeout(()=>s.onstart&&s.onstart(),20);
           setTimeout(()=>s.onresult&&s.onresult({resultIndex:0,results:[Object.assign([{transcript:"이번 주 할 일 정리해"}],{isFinal:false})]}),120);
           setTimeout(()=>s.onresult&&s.onresult({resultIndex:0,results:[Object.assign([{transcript:"이번 주 할 일 정리해 줘"}],{isFinal:true})]}),9000); }
  stop(){ }
}
window.SpeechRecognition = FakeRecognition; window.webkitSpeechRecognition = FakeRecognition;
"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for theme in ("light", "dark"):
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=4,
                                      locale="ko-KR", is_mobile=True, has_touch=True)
            await ctx.add_init_script("try{localStorage.setItem('mas.theme',%r);localStorage.setItem('mas.keys',JSON.stringify(['AIzaFAKEKEY_1234567890']));}catch(e){}" % theme)
            await ctx.add_init_script(FAKE_SR)
            pg = await ctx.new_page()
            await pg.goto(URL, wait_until="load")
            await pg.wait_for_timeout(600)
            try: await pg.click("#splashSkip", timeout=600)
            except Exception: pass
            await pg.wait_for_timeout(500)
            clip = {"x": 40, "y": 0, "width": 150, "height": 76}
            await pg.screenshot(path=f"{OUT}/app-{theme}-idle.png", clip=clip)
            await pg.click("#btnMic")
            await pg.wait_for_timeout(820)
            await pg.screenshot(path=f"{OUT}/app-{theme}-listening.png", clip=clip)
            await pg.screenshot(path=f"{OUT}/app-{theme}-listening-full.png")
            await pg.click("#btnMic")   # 수동 중지 → 전송 안 함
            await pg.wait_for_timeout(300)
            await ctx.close()
        await b.close()

asyncio.run(main())
print("ok")
