#!/usr/bin/env python3
"""캡틴 AI v5.3.1 — 음성 인식 침묵 유예(생각 시간) 검증 (390×844).

  python3 verify_grace.py [URL]
  기본값 http://127.0.0.1:8812/index.html

실제 마이크는 헤드리스에 없으므로 SpeechRecognition 을 가짜로 끼워 넣고,
테스트가 직접 발화(중간·확정)와 onend(안드로이드 크롬식 조기 종료)를 일으켜
'말 중간에 1.2초 쉬어도 한 문장으로 합쳐져 보내지는지'를 실제 코드 경로로 확인한다.
"""
import asyncio
import json
import os
import sys
import time

from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8812/index.html"
OUT = "/workspace/deliverables/pages-captain-ai/verify"
TAG = "deploy" if URL.startswith("https://wewinjps.github.io") else "local"
os.makedirs(OUT, exist_ok=True)

ANSWER = "회의가 취소됐군요. 그럼 그 시간에 다른 일을 정리해 두면 좋겠습니다. 캘린더에서 그 일정을 지울까요?"

checks = {}


def ok(name, passed, detail=""):
    checks[name] = {"pass": bool(passed), "detail": detail}
    print(("PASS " if passed else "FAIL ") + name + (" — " + str(detail) if detail else ""))


# 가짜 음성 인식 — 테스트가 window.__sr 로 직접 말을 시킨다.
FAKE_SR = r"""
window.__sr = { log: [], cur: null, made: 0, onStart: null };
class FakeRecognition {
  constructor(){
    this.lang=""; this.interimResults=false; this.continuous=false; this.maxAlternatives=1;
    this.onresult=null; this.onend=null; this.onerror=null; this.onstart=null;
    this.dead=false;
    window.__sr.made++;
    window.__sr.log.push("new#"+window.__sr.made);
  }
  start(){
    if(this.dead) throw new Error("dead rec");
    window.__sr.cur = this;
    window.__sr.log.push("start#"+window.__sr.made);
    const self=this;
    if(window.__sr.onStart) window.__sr.onStart(self);
    setTimeout(()=>{ if(!self.dead && self.onstart) self.onstart(); }, 5);
  }
  stop(){ this.dead=true; window.__sr.log.push("stop#"+window.__sr.made);
          const f=this.onend; this.onend=null; if(f) setTimeout(f, 10); }
  abort(){ this.dead=true; window.__sr.log.push("abort#"+window.__sr.made); }
}
window.SpeechRecognition = FakeRecognition;
window.webkitSpeechRecognition = FakeRecognition;
/* 확정 발화 하나를 보낸다. replay=true 면 '이전 확정 + 새 확정'이 함께 오는
   안드로이드 크롬식 재전송을 흉내 낸다(resultIndex 0). */
window.__srSay = function(text, isFinal, prev){
  const r = window.__sr.cur;
  if(!r || r.dead || !r.onresult) return false;
  const arr = [];
  if(prev) arr.push(Object.assign([{transcript: prev}], {isFinal: true}));
  arr.push(Object.assign([{transcript: text}], {isFinal: !!isFinal}));
  r.onresult({ resultIndex: 0, results: arr });
  return true;
};
window.__srEnd = function(){
  const r = window.__sr.cur;
  if(!r || r.dead) return false;
  r.dead = true;
  window.__sr.log.push("end#"+window.__sr.made);
  const f = r.onend; r.onend = null;
  if(f) f();
  return true;
};
window.__srErr = function(kind){
  const r = window.__sr.cur;
  if(!r || r.dead) return false;
  r.onerror && r.onerror({ error: kind });
  return true;
};
/* 가짜 음성 합성 — 라이브가 답을 '읽는' 시간을 짧게 만든다. */
window.__ttsLog = [];
(function(){
  const synth = {
    _cur: null,
    getVoices(){ return [{name:"Google 한국의", lang:"ko-KR", default:true}]; },
    addEventListener(){}, removeEventListener(){},
    cancel(){ window.__ttsLog.push("cancel"); const u=this._cur; this._cur=null; if(u&&u.onerror){try{u.onerror({error:"canceled"});}catch(e){}} },
    speak(u){
      window.__ttsLog.push("speak:"+String(u.text).slice(0,20));
      this._cur = u; const self=this;
      setTimeout(()=>{ if(self._cur!==u) return; self._cur=null; if(u.onend) u.onend(); }, 140);
    }
  };
  Object.defineProperty(window, "speechSynthesis", {value: synth, configurable: true});
  window.SpeechSynthesisUtterance = function(text){ this.text=text; this.lang=""; this.rate=1; this.pitch=1; };
})();
"""


def gemini_ok(text):
    return json.dumps({
        "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 20, "totalTokenCount": 30},
    }).encode()


def openai_ok(text):
    return json.dumps({"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}).encode()


async def route_all(route, request):
    url = request.url
    if "generativelanguage.googleapis.com" in url:
        await route.fulfill(status=200, content_type="application/json", body=gemini_ok(ANSWER))
        return
    if any(h in url for h in ("api.groq.com", "openrouter.ai", "api.mistral.ai", "models.github.ai", "api.cerebras.ai")):
        await route.fulfill(status=200, content_type="application/json", body=openai_ok(ANSWER))
        return
    await route.continue_()


async def boot(p, voice_initial=None):
    browser = await p.chromium.launch()
    ctx = await browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True, has_touch=True,
    )
    init = (
        "try{"
        "localStorage.setItem('mas.keys', JSON.stringify(['AIzaFAKEKEY_1234567890']));"
        "localStorage.setItem('mas.groqKey','gsk_FAKE1234567890');"
        "%s"
        "}catch(e){}"
    ) % (("localStorage.setItem('mas.voice', %s);" % json.dumps(json.dumps(voice_initial))) if voice_initial else "")
    await ctx.add_init_script(init)
    await ctx.add_init_script(FAKE_SR)
    page = await ctx.new_page()
    errors, page_errors = [], []
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await page.route("**/*", route_all)
    r = await page.goto(URL, wait_until="load", timeout=45000)
    await page.wait_for_timeout(600)
    for sel in ["#splashSkip", "#splash.gone"]:
        try:
            await page.click(sel, timeout=600)
            break
        except Exception:
            pass
    await page.wait_for_timeout(400)
    return browser, ctx, page, errors, page_errors, (r.status if r else None)


async def user_msgs(page):
    return await page.evaluate("() => Array.from(document.querySelectorAll('.msg.user .bubble')).map(x=>x.innerText.trim())")


async def main():
    t0 = time.time()
    async with async_playwright() as p:
        # ---------- A: 화면·기본 상태 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        ok("A 페이지 응답", status == 200, f"HTTP {status}")
        ok("A 390×844 레이아웃", await page.evaluate("() => document.documentElement.clientWidth") == 390)
        v = await page.evaluate("() => [document.getElementById('verLine').textContent, window.CaptainAI && window.CaptainAI.state ? 'state' : '']")
        ok("A 버전 v5.3.1", v[0] == "v5.3.1", v[0])
        await b.close()

        # ---------- B: 말 중간에 1.2초 쉬어도 한 문장 (기본 2.5초 유예) ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.click("#btnMic")
        await page.wait_for_timeout(250)
        ui = await page.evaluate("""() => ({on:document.getElementById('btnMic').classList.contains('on'),
            hint:!document.getElementById('listenHint').hidden,
            txt:document.getElementById('listenHintTxt').textContent,
            sendBtn:!document.getElementById('listenSendNow').hidden})""")
        ok("B 듣기 시작 — 마이크 켜짐·안내문", ui["on"] and ui["hint"], ui["txt"])
        ok("B 안내문에 생각 시간 안내", "기다려요" in ui["txt"] and "5.0" in ui["txt"], ui["txt"])
        ok("B 아직 들은 말 없으면 '바로 보내기' 숨김", ui["sendBtn"] is False)

        await page.evaluate("() => window.__srSay('어제 회의에서', true)")
        await page.wait_for_timeout(120)
        s1 = await page.evaluate("""() => ({val:document.getElementById('input').value,
            txt:document.getElementById('listenHintTxt').textContent,
            sendBtn:!document.getElementById('listenSendNow').hidden})""")
        ok("B 첫 문장이 입력창에 적힘", s1["val"] == "어제 회의에서", s1["val"])
        ok("B 확정 뒤 유예 카운트다운 표시", "더 조용하면" in s1["txt"], s1["txt"])
        ok("B 들은 말이 있으면 '바로 보내기' 표시", s1["sendBtn"] is True)

        # 안드로이드 크롬처럼 세션이 스스로 닫힘 — 이때 바로 보내면 안 된다.
        made0 = await page.evaluate("() => window.__sr.made")
        await page.evaluate("() => window.__srEnd()")
        await page.wait_for_timeout(600)
        mid = await page.evaluate("""() => ({msgs:document.querySelectorAll('.msg.user').length,
            made:window.__sr.made, val:document.getElementById('input').value,
            on:document.getElementById('btnMic').classList.contains('on')})""")
        ok("B ① 조기 onend 뒤에도 전송하지 않음", mid["msgs"] == 0, mid)
        ok("B ① 조기 onend 뒤 자동 재연결", mid["made"] > made0, f"{made0} → {mid['made']}")
        ok("B ① 재연결 중에도 들은 문장 유지", mid["val"] == "어제 회의에서", mid["val"])
        ok("B ① 재연결 중에도 듣기 상태 유지", mid["on"] is True)

        # 1.2초 쉬었다가 이어 말한다(크롬식 재전송: 이전 확정 + 새 확정)
        await page.wait_for_timeout(500)
        await page.evaluate("() => window.__srSay('결국 취소됐어', true, '어제 회의에서')")
        await page.wait_for_timeout(150)
        s2 = await page.evaluate("() => document.getElementById('input').value")
        ok("B ② 1.2초 쉬고 이어 말하면 한 문장으로 합쳐짐", s2 == "어제 회의에서 결국 취소됐어", s2)
        ok("B ② 중복 누적 없음", s2.count("어제 회의에서") == 1, s2)
        still = await page.evaluate("() => document.querySelectorAll('.msg.user').length")
        ok("B ② 확정 직후에도 아직 전송 안 함(유예 대기)", still == 0, still)
        await page.screenshot(path=f"{OUT}/grace-{TAG}-b-waiting.png")

        # 4.2초를 더 쉬어도(기본 5.0초 유예) 아직 보내지 않는다
        await page.wait_for_timeout(4200)
        ok("B ② 4.2초를 더 쉬어도 끊기지 않음", await page.evaluate("() => document.querySelectorAll('.msg.user').length") == 0,
           await page.evaluate("() => document.querySelectorAll('.msg.user').length"))
        # 유예(5.0초)가 지나면 그때 한 번 보낸다
        await page.wait_for_function("() => document.querySelectorAll('.msg.user').length === 1", timeout=6000)
        sent_at = time.time()
        msgs = await user_msgs(page)
        ok("B ③ 유예 경과 뒤 한 번만 전송", msgs == ["어제 회의에서 결국 취소됐어"], msgs)
        st = await page.evaluate("""() => ({on:document.getElementById('btnMic').classList.contains('on'),
            hint:document.getElementById('listenHint').hidden, val:document.getElementById('input').value})""")
        ok("B ③ 전송 뒤 마이크·안내 정리", st["on"] is False and st["hint"] is True and st["val"] == "", st)
        await page.wait_for_timeout(2500)
        ok("B ③ 같은 말이 두 번 전송되지 않음", len(await user_msgs(page)) == 1, await user_msgs(page))
        await page.screenshot(path=f"{OUT}/grace-{TAG}-b-sent.png")
        ok("B 콘솔·페이지 오류 0", len(errs) == 0 and len(perrs) == 0, f"{errs[:2]} {perrs[:2]}")
        await b.close()

        # ---------- B2: 마이크를 다시 눌러 멈추면 보내지 않고 입력창에 남긴다(기존 동작) ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.click("#btnMic")
        await page.wait_for_timeout(200)
        await page.evaluate("() => window.__srSay('멈추면 보내지 마', true)")
        await page.wait_for_timeout(150)
        await page.click("#btnMic")
        await page.wait_for_timeout(700)
        stop = await page.evaluate("""() => ({msgs:document.querySelectorAll('.msg.user').length,
            val:document.getElementById('input').value,
            on:document.getElementById('btnMic').classList.contains('on'),
            hint:document.getElementById('listenHint').hidden})""")
        ok("B2 손으로 멈추면 전송하지 않음", stop["msgs"] == 0, stop)
        ok("B2 멈춰도 들은 문장은 입력창에 남음", stop["val"] == "멈추면 보내지 마", stop["val"])
        ok("B2 멈추면 마이크·안내 원복", stop["on"] is False and stop["hint"] is True, stop)
        await page.wait_for_timeout(5500)
        ok("B2 멈춘 뒤 시간이 지나도 저절로 보내지 않음", await page.evaluate("() => document.querySelectorAll('.msg.user').length") == 0)
        await b.close()

        # ---------- C: '바로 보내기' — 기다리지 않고 즉시 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.click("#btnMic")
        await page.wait_for_timeout(200)
        await page.evaluate("() => window.__srSay('지금 바로 보내줘', true)")
        await page.wait_for_timeout(120)
        t_click = time.time()
        await page.click("#listenSendNow")
        await page.wait_for_function("() => document.querySelectorAll('.msg.user').length === 1", timeout=3000)
        waited = time.time() - t_click
        ok("C '바로 보내기' 즉시 전송", waited < 1.2, f"{waited:.2f}s")
        ok("C 문장 그대로 전송", (await user_msgs(page)) == ["지금 바로 보내줘"], await user_msgs(page))
        await b.close()

        # ---------- D: 설정 — 1.5 / 2.5 / 4.0 저장·복원, 4.0 은 실제로 더 기다림 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.evaluate("() => window.CaptainAI.setScreen('settings')")
        await page.wait_for_timeout(300)
        seg = await page.evaluate("""() => ({has:!!document.getElementById('graceSeg'),
            on:Array.from(document.querySelectorAll('#graceSeg [data-grace]')).filter(b=>b.classList.contains('on')).map(b=>b.getAttribute('data-grace')),
            note:(document.getElementById('graceNote')||{}).textContent||'',
            mic:(document.getElementById('micNote')||{}).textContent||''})""")
        ok("D 설정에 '생각 기다림 시간' 3단계", seg["has"] and seg["on"] == ["5"], seg)
        ok("D 기본 5.0초 표시", "5.0초" in seg["note"] and "5.0초" in seg["mic"], seg["note"])
        await page.screenshot(path=f"{OUT}/grace-{TAG}-d-settings.png")
        await page.click('#graceSeg [data-grace="2.5"]')
        await page.wait_for_timeout(200)
        g15 = await page.evaluate("() => JSON.parse(localStorage.getItem('mas.voice')||'{}').grace")
        ok("D 2.5초(빠르게) 선택 저장", g15 == 2.5, g15)
        await page.click('#graceSeg [data-grace="7.5"]')
        await page.wait_for_timeout(200)
        g4 = await page.evaluate("""() => ({saved:JSON.parse(localStorage.getItem('mas.voice')||'{}').grace,
            on:Array.from(document.querySelectorAll('#graceSeg [data-grace]')).filter(b=>b.classList.contains('on')).map(b=>b.getAttribute('data-grace')),
            note:document.getElementById('graceNote').textContent})""")
        ok("D 7.5초(여유롭게) 선택 저장", g4["saved"] == 7.5 and g4["on"] == ["7.5"], g4)
        ok("D 7.5초 안내문 갱신", "7.5초" in g4["note"], g4["note"])
        await page.evaluate("() => window.CaptainAI.setScreen('chat')")
        await page.wait_for_timeout(200)

        # 7.5초 설정에서 6.0초 시점엔 아직, 8.2초 안에 전송
        await page.click("#btnMic")
        await page.wait_for_timeout(200)
        await page.evaluate("() => window.__srSay('넉넉히 기다려 줘', true)")
        t_say = time.time()
        await page.wait_for_timeout(6000)
        early = await page.evaluate("() => document.querySelectorAll('.msg.user').length")
        ok("D 7.5초 설정 — 6.0초까지는 보내지 않음", early == 0, early)
        await page.wait_for_function("() => document.querySelectorAll('.msg.user').length === 1", timeout=4000)
        took = time.time() - t_say
        ok("D 7.5초 설정 — 그 뒤 전송", 7.3 <= took <= 9.2, f"{took:.2f}s")
        await b.close()

        # 저장된 값 복원(새로 열어도 유지)
        b, ctx, page, errs, perrs, status = await boot(p, voice_initial={"auto": True, "rate": 1, "name": "", "preset": "natural", "grace": 2.5})
        await page.evaluate("() => window.CaptainAI.setScreen('settings')")
        await page.wait_for_timeout(300)
        r15 = await page.evaluate("""() => ({on:Array.from(document.querySelectorAll('#graceSeg [data-grace]')).filter(b=>b.classList.contains('on')).map(b=>b.getAttribute('data-grace')),
            note:document.getElementById('graceNote').textContent})""")
        ok("D 저장된 2.5초 설정 복원", r15["on"] == ["2.5"] and "2.5초" in r15["note"], r15)
        await b.close()

        # ---------- E: 라이브 모드 — 합쳐진 문장으로 한 번 답하고 '그만'으로 종료 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.evaluate("() => window.CaptainAI.openLive()")
        await page.wait_for_timeout(500)
        live0 = await page.evaluate("() => ({on:window.CaptainAI.live.on, phase:window.CaptainAI.live.phase})")
        ok("E 라이브 시작 — 듣는 중", live0["on"] and live0["phase"] == "listening", live0)
        await page.evaluate("() => window.__srSay('오늘 회의는', true)")
        await page.wait_for_timeout(150)
        cap = await page.evaluate("""() => ({cap:document.getElementById('liveCap').textContent,
            grace:document.getElementById('liveGrace').textContent,
            btn:!document.getElementById('liveSendNow').hidden})""")
        ok("E 라이브 자막에 들은 말", cap["cap"] == "오늘 회의는", cap)
        ok("E 라이브 '기다려요' 안내", "기다려" in cap["grace"], cap["grace"])
        ok("E 라이브 '바로 답하기' 버튼 표시", cap["btn"] is True)
        await page.screenshot(path=f"{OUT}/grace-{TAG}-e-live-waiting.png")

        await page.evaluate("() => window.__srEnd()")            # 조기 종료
        await page.wait_for_timeout(700)
        mid2 = await page.evaluate("""() => ({phase:window.CaptainAI.live.phase,
            msgs:(window.CaptainAI.state.conv.messages||[]).length, made:window.__sr.made})""")
        ok("E 라이브 ① 조기 onend 뒤 답하지 않고 계속 듣기", mid2["phase"] == "listening", mid2)
        ok("E 라이브 ① 자동 재연결", mid2["made"] >= 2, mid2["made"])

        await page.wait_for_timeout(500)
        await page.evaluate("() => window.__srSay('결국 취소됐어', true, '오늘 회의는')")
        await page.wait_for_timeout(150)
        cap2 = await page.evaluate("() => document.getElementById('liveCap').textContent")
        ok("E 라이브 ② 한 문장으로 합쳐짐", cap2 == "오늘 회의는 결국 취소됐어", cap2)
        ok("E 라이브 ② 아직 답하지 않음(유예)", await page.evaluate("() => window.CaptainAI.live.phase") == "listening")

        await page.wait_for_function("() => window.CaptainAI.live.phase !== 'listening'", timeout=9000)
        conv = await page.evaluate("() => (window.CaptainAI.state.conv.messages||[]).filter(m=>m.role==='user').map(m=>m.text)")
        ok("E 라이브 ③ 유예 뒤 합쳐진 문장으로 한 번 질문", conv == ["오늘 회의는 결국 취소됐어"], conv)
        await page.wait_for_function("() => window.CaptainAI.live.phase === 'listening'", timeout=15000)
        ok("E 라이브 ③ 답을 읽은 뒤 다시 듣기", await page.evaluate("() => window.CaptainAI.live.phase") == "listening")

        # '그만' — 유예 뒤 종료 (다시 듣기가 켜진 뒤에 말한다)
        await page.wait_for_function("() => window.__sr.cur && !window.__sr.cur.dead", timeout=4000)
        await page.evaluate("() => window.__srSay('그만', true)")
        await page.wait_for_function("() => !window.CaptainAI.live.on", timeout=8000)
        ok("E '그만' → 라이브 종료", await page.evaluate("() => window.CaptainAI.live.on") is False)
        bye = await page.evaluate("() => (window.__ttsLog||[]).slice(-3)")
        ok("E 종료 인사 읽음", any("speak:" in x for x in bye), bye)
        await page.wait_for_timeout(300)
        ok("E 라이브 콘솔·페이지 오류 0", len(errs) == 0 and len(perrs) == 0, f"{errs[:2]} {perrs[:2]}")
        await b.close()

        # ---------- F: 라이브 '바로 답하기' — 기다리지 않고 바로 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.evaluate("() => window.CaptainAI.openLive()")
        await page.wait_for_timeout(400)
        await page.evaluate("() => window.__srSay('바로 답해줘', true)")
        await page.wait_for_timeout(150)
        await page.click("#liveSendNow")
        await page.wait_for_function("() => window.CaptainAI.live.phase !== 'listening'", timeout=2500)
        conv2 = await page.evaluate("() => (window.CaptainAI.state.conv.messages||[]).filter(m=>m.role==='user').map(m=>m.text)")
        ok("F 라이브 '바로 답하기' 즉시 질문", conv2 == ["바로 답해줘"], conv2)
        await b.close()

        # ---------- G: 좁은 화면(320) 가로 넘침 0 — 라이브 버튼 3개 포함 ----------
        b, ctx, page, errs, perrs, status = await boot(p)
        await page.set_viewport_size({"width": 320, "height": 700})
        await page.evaluate("() => window.CaptainAI.openLive()")
        await page.wait_for_timeout(500)
        await page.evaluate("() => window.__srSay('가로 넘침 확인', true)")
        await page.wait_for_timeout(200)
        wide = await page.evaluate("""() => ({sw:document.documentElement.scrollWidth, iw:window.innerWidth,
            foot:document.getElementById('liveSendNow').getBoundingClientRect().width,
            footW:document.querySelector('.lv-foot').scrollWidth})""")
        ok("G 320px 라이브 가로 넘침 0", wide["sw"] <= wide["iw"], wide)
        ok("G 320px '바로 답하기' 보임", wide["foot"] > 0, wide)
        await page.screenshot(path=f"{OUT}/grace-{TAG}-g-320-live.png")
        await page.evaluate("() => window.CaptainAI.live && window.CaptainAI.live.on && window.CaptainAI.live.phase")
        await b.close()

    bad = [k for k, v in checks.items() if not v["pass"]]
    print("\n%d checks · %d FAIL · %.1fs" % (len(checks), len(bad), time.time() - t0))
    if bad:
        print("FAILED:", bad)
    json.dump(checks, open(f"{OUT}/grace-{TAG}-report.json", "w"), ensure_ascii=False, indent=1)
    return 1 if bad else 0


sys.exit(asyncio.run(main()))
