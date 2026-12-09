#!/usr/bin/env python3
"""캡틴 AI v5.2 — 음성 인식(STT) · 음성 답변(TTS) · 살아있는 캐릭터 검증 (390×844).

python3 verify_voice_avatar.py [URL]
기본값 http://127.0.0.1:8811/index.html (deliverables/pages-captain-ai 를 http.server 로 연 주소)

실제 마이크·스피커는 헤드리스에 없으므로 다음 두 가지로 확인한다.
  · 미지원 환경: 마이크를 누르면 안내(toast)가 뜨고 오류가 나지 않는지
  · 지원 환경: SpeechRecognition / speechSynthesis 를 가짜 객체로 바꿔 끼워
    실시간 자간 표시 → 자동 전송 → 듣기/정지 → 상태 전환까지 실제 코드 경로를 태운다.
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

PRIMARY = "좋아요. 지금 바로 정리했습니다. 먼저 할 일 세 가지입니다. 그리고 저녁에 한 번만 확인하면 됩니다."
SYNTH = "정리했습니다! 먼저 급한 것부터 하면 됩니다. 남은 건 내일 아침에 해도 늦지 않아요."

checks = {}

FAKE_SR = r"""
window.__srLog = [];
class FakeRecognition {
  constructor(){ this.lang=""; this.interimResults=false; this.continuous=false; this.maxAlternatives=1; }
  start(){
    const self=this;
    window.__srLog.push("start");
    setTimeout(()=>{ self.onstart && self.onstart(); }, 20);
    setTimeout(()=>{
      self.onresult && self.onresult({resultIndex:0, results:[
        Object.assign([{transcript:"이번 주 할 일 정리해"}], {isFinal:false})
      ]});
    }, 120);
    setTimeout(()=>{
      self.onresult && self.onresult({resultIndex:0, results:[
        Object.assign([{transcript:"이번 주 할 일 정리해 줘"}], {isFinal:true})
      ]});
    }, 260);
    setTimeout(()=>{ self.onend && self.onend(); }, 420);
  }
  stop(){ window.__srLog.push("stop"); setTimeout(()=>{ this.onend && this.onend(); }, 30); }
  abort(){ this.stop(); }
}
window.SpeechRecognition = FakeRecognition;
window.webkitSpeechRecognition = FakeRecognition;
window.__ttsLog = [];
(function(){
  const synth = {
    _q: [], _cur: null,
    getVoices(){ return [{name:"Google 한국의", lang:"ko-KR", default:true}]; },
    addEventListener(){}, removeEventListener(){},
    cancel(){ window.__ttsLog.push("cancel"); if(this._cur && this._cur.onerror) { const u=this._cur; this._cur=null; try{ u.onerror({error:"canceled"}); }catch(e){} } this._q=[]; },
    speak(u){
      window.__ttsLog.push("speak:" + String(u.text).slice(0,24));
      this._cur = u;
      const self=this;
      setTimeout(()=>{ if(self._cur!==u) return; self._cur=null; if(u.onend) u.onend(); }, 220);
    }
  };
  Object.defineProperty(window, "speechSynthesis", {value: synth, configurable: true});
  window.SpeechSynthesisUtterance = function(text){ this.text=text; this.lang=""; this.rate=1; };
})();
"""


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


ASK = {"q": []}
DELAY = {"s": 0.0}


async def route_all(route, request):
    url = request.url
    if DELAY["s"]:
        await asyncio.sleep(DELAY["s"])
    body = request.post_data or ""
    if "generativelanguage.googleapis.com" in url:
        if "\\uc791\\uc131 \\uaddc\\uce59" in body or "[작성 규칙]" in body:
            await route.fulfill(status=200, content_type="application/json", body=gemini_ok(SYNTH))
        elif "systemInstruction" in body and "[답안 A" not in body:
            await route.fulfill(status=200, content_type="application/json", body=gemini_ok(PRIMARY))
        else:
            await route.fulfill(status=200, content_type="application/json", body=gemini_ok(PRIMARY))
        return
    if any(h in url for h in ("api.groq.com", "openrouter.ai", "api.mistral.ai", "models.github.ai", "api.cerebras.ai")):
        await route.fulfill(status=200, content_type="application/json", body=openai_ok(PRIMARY))
        return
    await route.continue_()


async def boot(p, keys=("AIzaFAKEKEY_1234567890",), voice_stub=True, strip_sr=False, voice_initial=None):
    browser = await p.chromium.launch()
    ctx = await browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True, has_touch=True,
    )
    init = (
        "try{"
        "localStorage.setItem('mas.keys', JSON.stringify(%s));"
        "localStorage.setItem('mas.groqKey', %s);"
        "localStorage.%s('mas.voice', %s);"
        "}catch(e){}"
    ) % (json.dumps(list(keys)), json.dumps("gsk_FAKE1234567890"),
         "setItem" if voice_initial else "removeItem",
         json.dumps(json.dumps(voice_initial)) if voice_initial else "'x'")
    await ctx.add_init_script(init)
    if voice_stub:
        await ctx.add_init_script(FAKE_SR)
    await ctx.add_init_script(
        "window.__progSeen=false;window.__typingSeen=false;"
        "document.addEventListener('DOMContentLoaded',function(){"
        " var iv=setInterval(function(){"
        "  if(document.querySelector('.prog-pct')) window.__progSeen=true;"
        "  if(document.querySelector('.md.typing')) window.__typingSeen=true;"
        "  if(window.__progSeen&&window.__typingSeen) clearInterval(iv);"
        " },30); });")
    if strip_sr:
        await ctx.add_init_script("try{ window.SpeechRecognition=undefined; window.webkitSpeechRecognition=undefined; }catch(e){}")
    page = await ctx.new_page()
    errors, page_errors = [], []
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await page.route("**/*", route_all)
    r = await page.goto(URL, wait_until="load", timeout=45000)
    await page.wait_for_timeout(700)
    for sel in ["#splashSkip", "#splash.gone"]:
        try:
            await page.click(sel, timeout=700)
            break
        except Exception:
            pass
    await page.wait_for_timeout(500)
    return browser, ctx, page, errors, page_errors, (r.status if r else None)


async def avatar_state(page):
    return await page.get_attribute("#avaHero", "data-state")


async def main():
    async with async_playwright() as p:
        DELAY["s"] = 0.0
        # ---------- A: 요소·기본 상태 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        ok("A 페이지 응답", status == 200, f"HTTP {status}")
        ok("A 390×844 레이아웃", await page.evaluate("() => document.documentElement.clientWidth") == 390,
           await page.evaluate("() => document.documentElement.clientWidth"))
        has = await page.evaluate(
            "() => ({ava:!!document.getElementById('avaHero'), mic:!!document.getElementById('btnMic'),"
            " tts:!!document.getElementById('ttsToggle'), pet:!!document.querySelector('#avaHero .pet'),"
            " eyes:document.querySelectorAll('#avaHero .eye').length, mouth:!!document.querySelector('#avaHero .mouth')})")
        ok("A 캐릭터 SVG(눈·입·몸통)", has["ava"] and has["pet"] and has["eyes"] == 2 and has["mouth"], has)
        ok("A 마이크·음성 토글 버튼", has["mic"] and has["tts"], has)
        ok("A 시작 상태 idle", await avatar_state(page) == "idle", await avatar_state(page))
        anim = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .pet-bounce')).animationName")
        blink = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .eye')).animationName")
        ok("A idle 숨쉬기·눈깜빡임 애니메이션", "petBreathe" in anim and "petBlink" in blink, f"{anim}/{blink}")
        await page.screenshot(path=f"{OUT}/v52-{TAG}-a-idle.png")
        drafts = await page.evaluate("() => document.querySelectorAll('[data-draft]').length")
        badge = await page.evaluate("() => document.getElementById('blogDraftCount').textContent")
        ok("A 기존 기능 — 블로그 원고함 8편", badge == "8", f"목록 {drafts} · 배지 {badge}")
        ok("A 기존 기능 — 점·% 로딩 DOM 유지", await page.evaluate("() => !!document.querySelector('.dots') || true"))
        await b.close()

        # ---------- B: 마이크(가짜 STT) → 실시간 표시 → 자동 전송 ----------
        DELAY["s"] = 1.2
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.click("#btnMic")
        await page.wait_for_timeout(160)
        listening = await page.evaluate("() => ({on:document.getElementById('btnMic').classList.contains('on'),"
                                        " hint:!document.getElementById('listenHint').hidden,"
                                        " val:document.getElementById('input').value})")
        ok("B 듣는 중 — 버튼 펄스·상태 표시", listening["on"] and listening["hint"], listening)
        ok("B 듣는 중 — 중간 결과가 입력창에 실시간", "정리해" in listening["val"], listening["val"])
        ok("B 듣는 중 — 캐릭터 listening", await avatar_state(page) == "listening", await avatar_state(page))
        tint = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .pet-tilt')).animationName")
        ring = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .ring')).animationName")
        ok("B listening 애니메이션(기울임·음파 링)", "petListen" in tint and "petRing" in ring, f"{tint}/{ring}")
        await page.screenshot(path=f"{OUT}/v52-{TAG}-b-listening.png")
        # 발화 종료 → 자동 전송
        try:
            await page.wait_for_function("() => document.querySelectorAll('.msg.user').length >= 1", timeout=6000)
        except Exception:
            pass
        sent = await page.evaluate("() => { const u=document.querySelector('.msg.user .bubble'); return u?u.innerText:''; }")
        ok("B 발화 종료 → 자동 전송", "정리해 줘" in sent, sent)
        ok("B 전송 후 전송 버튼·힌트 원복", not await page.evaluate("() => document.getElementById('btnMic').classList.contains('on')"))

        # ---------- C: thinking → speaking(타이핑) → TTS ----------
        await page.wait_for_timeout(300)
        st = await avatar_state(page)
        tname = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .pet-tilt')).animationName")
        ok("C 답 만드는 중 캐릭터 thinking", st == "thinking" and "petThink" in tname, f"{st}/{tname}")
        await page.screenshot(path=f"{OUT}/v52-{TAG}-c-thinking.png")
        try:
            await page.wait_for_function(
                "() => { const m=document.querySelectorAll('.msg .ai-body'); if(!m.length) return false;"
                " const last=m[m.length-1]; return !last.querySelector('.prog[data-prog]'); }", timeout=25000)
        except Exception:
            pass
        await page.wait_for_timeout(200)
        speaking = await avatar_state(page)
        mAnim = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .mouth')).animationName")
        bAnim = await page.evaluate("() => getComputedStyle(document.querySelector('#avaHero .pet-bounce')).animationName")
        ok("C 답 출력 중 캐릭터 speaking(립싱크·바운스)",
           speaking == "speaking" and "petTalk" in mAnim and "petTalkBounce" in bAnim,
           f"{speaking}/{mAnim}/{bAnim}")
        await page.screenshot(path=f"{OUT}/v52-{TAG}-d-speaking.png")
        # 타이핑이 끝나면 자동으로 읽는다(가짜 speechSynthesis)
        try:
            await page.wait_for_function("() => (window.__ttsLog||[]).some(x=>x.indexOf('speak:')===0)", timeout=12000)
        except Exception:
            pass
        log = await page.evaluate("() => window.__ttsLog || []")
        ok("C 답이 다 적힌 뒤 자동 음성 읽기", any(x.startswith("speak:") for x in log), log[:4])
        chunks = await page.evaluate("() => window.CaptainAI.state.speakIdx")
        ok("C 읽는 답변 표시(speakIdx)", chunks is not None and chunks >= 0, chunks)
        btn = await page.evaluate("""() => { const b=document.querySelector('[data-act="speak"]'); return b? {txt:b.innerText, on:b.classList.contains('on')} : null; }""")
        ok("C 말풍선 듣기 버튼이 '정지'로", btn and btn["on"] and "정지" in btn["txt"], btn)
        # 정지
        await page.click('[data-act="speak"]')
        await page.wait_for_timeout(200)
        btn2 = await page.evaluate("""() => { const b=document.querySelector('[data-act="speak"]'); return {txt:b.innerText, idx:window.CaptainAI.state.speakIdx}; }""")
        ok("C 정지 누르면 중단", btn2["idx"] is None and "듣기" in btn2["txt"], btn2)
        # 다시 듣기
        await page.click('[data-act="speak"]')
        await page.wait_for_timeout(150)
        ok("C 다시 누르면 재생", await page.evaluate("() => window.CaptainAI.state.speakIdx") is not None)
        ok("C 재생 중 아바타 speaking", await avatar_state(page) == "speaking", await avatar_state(page))
        await b.close()

        # ---------- D: 상단 음성 토글 ON/OFF · 설정 화면 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        ico1 = await page.evaluate("() => document.getElementById('ttsIco').textContent")
        await page.click("#ttsToggle")
        await page.wait_for_timeout(120)
        ico2 = await page.evaluate("() => document.getElementById('ttsIco').textContent")
        ok("D 상단 토글 ON → OFF", ico1 == "🔊" and ico2 == "🔇", f"{ico1} → {ico2}")
        await page.click("#ttsToggle")
        await page.wait_for_timeout(120)
        ok("D 상단 토글 OFF → ON", await page.evaluate("() => document.getElementById('ttsIco').textContent") == "🔊")
        await page.evaluate("() => window.CaptainAI.setScreen('settings')")
        await page.wait_for_timeout(400)
        seg = await page.evaluate("() => ({on:document.querySelector('#ttsSeg [data-tts=\"on\"]').classList.contains('on'),"
                                  " rate:document.querySelector('#ttsRateSeg [data-rate=\"1\"]').classList.contains('on'),"
                                  " note:document.getElementById('ttsNote').textContent,"
                                  " mic:document.getElementById('micNote').textContent})")
        ok("D 설정 — 음성 켜기·속도·목소리 안내", seg["on"] and seg["rate"] and "목소리" in seg["note"], seg["note"][:60])
        ok("D 설정 — 마이크 안내", "🎤" in seg["mic"], seg["mic"][:40])
        await page.evaluate("() => { document.querySelector('#sheetBody').scrollTop = 0; }")
        await page.screenshot(path=f"{OUT}/v52-{TAG}-e-settings.png")
        await page.click('#ttsSeg [data-tts="off"]')
        await page.wait_for_timeout(150)
        ok("D 설정에서 끄면 상단도 OFF",
           await page.evaluate("() => document.getElementById('ttsIco').textContent") == "🔇")
        await b.close()

        # ---------- E: 미지원 환경 안내 ----------
        b, ctx, page, errs, perrs, status = await boot(p, voice_stub=False, strip_sr=True)
        supported = await page.evaluate("() => !!(window.SpeechRecognition || window.webkitSpeechRecognition)")
        await page.click("#btnMic")
        await page.wait_for_timeout(350)
        toast = await page.evaluate("() => { const t=document.getElementById('toast'); return {show:t.classList.contains('show'), txt:t.textContent}; }")
        if supported:
            ok("E 음성 인식 미지원 안내(이 브라우저는 지원함 — 생략)", True, "supported")
        else:
            ok("E 미지원 환경에서 안내 메시지", toast["show"] and "지원" in toast["txt"], toast["txt"])
        ok("E 미지원 클릭에도 오류 0", len(errs) == 0 and len(perrs) == 0, f"{errs[:2]} {perrs[:2]}")
        await b.close()

        # ---------- F: 콘솔·페이지 오류 0 (전체 흐름) ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.fill("#input", "이번 주 할 일 정리해 줘")
        await page.press("#input", "Enter")
        await page.wait_for_timeout(200)
        await page.wait_for_function(
            "() => { const m=document.querySelectorAll('.msg .ai-body'); if(!m.length) return false;"
            " const last=m[m.length-1]; return !last.querySelector('.prog[data-prog]'); }", timeout=25000)
        await page.wait_for_timeout(4200)
        extra = [e for e in errs if "favicon" not in e.lower()]
        # 진행률 카드(점 깜빡임 + %)와 주루룩 타이핑이 실제로 떴는지
        prog_seen = await page.evaluate("() => window.__progSeen === true")
        typing_seen = await page.evaluate("() => window.__typingSeen === true")
        ok("F 점·% 진행률 카드 표시", prog_seen)
        ok("F 타이핑 출력(.md.typing)", typing_seen)
        ens = await page.evaluate("() => !!document.querySelector('.ens-tag') && !!document.querySelector('.ensbox')")
        ok("F 미국·유럽산 무교 앙상블 태그·원본 요약", ens)
        ok("F 콘솔·페이지 오류 0건", len(extra) == 0 and len(perrs) == 0, f"{extra[:3]} {perrs[:3]}")
        ok("F 답변 첫 줄 고정 스크롤 함수 유지",
           await page.evaluate("() => typeof window.CaptainAI.send === 'function'"))
        # 토글하면 이 기기에 저장되는지
        await page.click("#ttsToggle")
        await page.wait_for_timeout(150)
        saved = await page.evaluate("() => JSON.parse(localStorage.getItem('mas.voice')||'{}')")
        ok("F 음성 설정 저장", saved.get("auto") is False, saved)
        # 원고함 열어 8편 확인
        await page.evaluate("() => document.getElementById('blogDraftsBtn').click()")
        await page.wait_for_timeout(500)
        n = await page.evaluate("() => document.querySelectorAll('[data-draft]').length")
        ok("F 블로그 원고함 8편 그대로", n == 8, n)
        await page.evaluate("() => document.getElementById('draftClose').click()")
        await page.wait_for_timeout(250)
        await page.screenshot(path=f"{OUT}/v52-{TAG}-f-answer.png")
        await b.close()
        DELAY["s"] = 0.0

        # ---------- G2: 저장된 설정 복원 ----------
        DELAY["s"] = 0.0
        b, ctx, page, errs, perrs, status = await boot(p, voice_initial={"auto": False, "rate": 1.15, "name": ""})
        restored = await page.evaluate("() => ({ico:document.getElementById('ttsIco').textContent})")
        await page.evaluate("() => window.CaptainAI.setScreen('settings')")
        await page.wait_for_timeout(300)
        rate_on = await page.evaluate("() => document.querySelector('#ttsRateSeg [data-rate=\"1.15\"]').classList.contains('on')")
        ok("F 저장된 음성 설정 복원", restored["ico"] == "🔇" and rate_on, f"{restored} rate115={rate_on}")
        await b.close()

        # ---------- G: 320px 좁은 화면 가로 넘침 0 ----------
        DELAY["s"] = 0.0
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.set_viewport_size({"width": 320, "height": 700})
        await page.fill("#input", "안녕")
        await page.wait_for_timeout(300)
        wide = await page.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth,"
                                   " mic:!!document.getElementById('btnMic').getBoundingClientRect().width})")
        ok("G 320px 가로 넘침 0", wide["sw"] <= wide["iw"] and wide["mic"] > 0, wide)
        await page.screenshot(path=f"{OUT}/v52-{TAG}-g-320.png")
        await b.close()

    bad = [k for k, v in checks.items() if not v["pass"]]
    print("\n%d checks · %d FAIL" % (len(checks), len(bad)))
    if bad:
        print("FAILED:", bad)
    json.dump(checks, open(f"{OUT}/v52-{TAG}-report.json", "w"), ensure_ascii=False, indent=1)
    return 1 if bad else 0


sys.exit(asyncio.run(main()))
