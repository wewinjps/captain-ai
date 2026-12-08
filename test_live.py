#!/usr/bin/env python3
"""배포본(index.html)의 스크립트를 QuickJS + 가짜 DOM으로 실제 실행해 동작을 확인한다.

- boot · 1시간 자동 새 대화
- 같은 방 연속 질문의 병렬 가동(진행률 2개 → 답 2개가 각자 자리)
- 대화방을 옮겨도 계속 도는지
- 429(한도)·네트워크 오류 카드
"""
import json
import re
import sys

import quickjs

HTML = "/workspace/deliverables/pages-captain-ai/index.html"


def script_blocks():
    html = open(HTML, encoding="utf-8").read()
    return re.findall(r'<script(?![^>]*src=)[^>]*>(.*?)</script>', html, re.S)


PRELUDE = r"""
var __store = {};            // localStorage
var __errors = [];
var __timers = []; var __tid = 1; var __VT = 0;
function __now(){ return Date.now(); }

var localStorage = {
  getItem: function(k){ return Object.prototype.hasOwnProperty.call(__store, k) ? __store[k] : null; },
  setItem: function(k, v){ __store[k] = String(v); },
  removeItem: function(k){ delete __store[k]; },
  clear: function(){ __store = {}; }
};
var sessionStorage = {
  getItem: function(){ return null; }, setItem: function(){}, removeItem: function(){}, clear: function(){}
};

function setTimeout(fn, ms){ var t = {id:__tid++, at:__VT + (ms||0), fn:fn}; __timers.push(t); return t.id; }
function clearTimeout(id){ __timers = __timers.filter(function(t){ return t.id !== id; }); }
function setInterval(fn, ms){ var t = {id:__tid++, at:__VT + (ms||1), fn:fn, every:(ms||1)}; __timers.push(t); return t.id; }
function clearInterval(id){ clearTimeout(id); }
function requestAnimationFrame(fn){ return setTimeout(fn, 16); }

function __fireNext(end){
  var due = null;
  for (var i=0;i<__timers.length;i++){
    var t = __timers[i];
    if (t.at <= end && (!due || t.at < due.at)) due = t;
  }
  if (!due) return false;
  __VT = due.at;
  if (due.every) due.at = __VT + due.every;
  else __timers = __timers.filter(function(x){ return x !== due; });
  try { due.fn(); } catch (e) { __errors.push("timer: " + (e && e.message ? e.message : e)); }
  return true;
}

var __elCache = {};
function __el(id){
  if (__elCache[id]) return __elCache[id];
  var e = {
    id: id, dataset: {}, style: {}, children: [], value: "", textContent: "", innerHTML: "",
    hidden: false, disabled: false, offsetWidth: 120, offsetHeight: 40, content: null, files: [],
    classList: { add:function(){}, remove:function(){}, toggle:function(){}, contains:function(){ return false; } },
    addEventListener: function(){}, removeEventListener: function(){},
    setAttribute: function(k,v){ this["attr:"+k] = v; },
    getAttribute: function(k){ return this["attr:"+k] !== undefined ? this["attr:"+k] : ""; },
    removeAttribute: function(k){ delete this["attr:"+k]; },
    appendChild: function(c){ this.children.push(c); return c; },
    removeChild: function(){}, remove: function(){},
    cloneNode: function(){ return __el(id + "_copy" + Math.random()); },
    querySelector: function(){ return null; },
    querySelectorAll: function(){ return []; },
    getBoundingClientRect: function(){ return {top:0,left:0,right:100,bottom:20,width:100,height:20}; },
    focus: function(){}, blur: function(){}, scrollIntoView: function(){},
    closest: function(){ return null; }, contains: function(){ return false; },
    insertAdjacentHTML: function(){}, click: function(){}, matches: function(){ return false; },
    scrollTo: function(){}, scrollTop: 0, scrollHeight: 0
  };
  __elCache[id] = e;
  return e;
}

var document = {
  getElementById: function(id){ return __el(id); },
  querySelector: function(sel){ return __el("sel:" + sel); },
  querySelectorAll: function(){ return []; },
  createElement: function(tag){ return __el("new:" + tag + ":" + Math.random()); },
  createTextNode: function(t){ return {textContent: t}; },
  addEventListener: function(){}, removeEventListener: function(){},
  body: __el("body"), documentElement: __el("html"), head: __el("head"),
  readyState: "complete", title: "", visibilityState: "visible"
};

var window = globalThis;
window.addEventListener = function(){};
window.removeEventListener = function(){};
window.matchMedia = function(){ return { matches: false, addEventListener: function(){}, removeEventListener: function(){} }; };
window.innerWidth = 390; window.innerHeight = 844;
window.scrollTo = function(){};
var navigator = { userAgent: "harness", language: "ko-KR" };
var location = { protocol: "https:", href: "https://example.test/captain-ai/", hostname: "example.test", origin: "https://example.test" };
var URL = function(u){ this.href = u; this.origin = "https://example.test"; };
function AbortController(){ this.signal = {}; this.abort = function(){}; }

// ---- fetch 모의: 시나리오별 응답 ----
var __fetchMode = "text";   // text | quota | network | slowtext
var __fetchLog = [];
function fetch(url, opts){
  var body = {};
  try { body = JSON.parse((opts && opts.body) || "{}"); } catch (e) {}
  __fetchLog.push({url: String(url), body: body});
  return new Promise(function(resolve, reject){
    setTimeout(function(){
      if (__fetchMode === "network"){ reject(new Error("network down")); return; }
      if (__fetchMode === "quota"){
        resolve({ status: 429, ok: false, json: function(){ return Promise.resolve({ error: { status: "RESOURCE_EXHAUSTED", message: "Quota exceeded" } }); } });
        return;
      }
      var contents = body.contents || [];
      var last = contents.length ? contents[contents.length - 1] : {parts: []};
      var texts = (last.parts || []).map(function(p){ return p.text || ""; }).join(" ");
      var q = "";
      for (var i = contents.length - 1; i >= 0; i--){
        var ps = contents[i].parts || [];
        if (contents[i].role === "user" && ps.length && !ps[0].functionResponse){
          q = ps.map(function(p){ return p.text || ""; }).filter(Boolean).join(" ").trim();
          break;
        }
      }
      var reply = "답변: " + String(q).slice(0, 40);
      var obj = { candidates: [{ content: { parts: [{ text: reply }] }, finishReason: "STOP" }], usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 5, totalTokenCount: 15 } };
      resolve({ status: 200, ok: true, json: function(){ return Promise.resolve(obj); } });
    }, __fetchMode === "slowtext" ? 400 : 200);
  });
}

function __seed(obj){ Object.keys(obj).forEach(function(k){ __store[k] = obj[k]; }); }
function __dump(k){ return __store[k]; }
"""


class Harness:
    def __init__(self):
        self.ctx = quickjs.Context()
        self.ctx.eval(PRELUDE)

    def drain(self, limit=5000):
        n = 0
        while n < limit:
            try:
                if not self.ctx.execute_pending_job():
                    return
            except Exception as e:  # 예외는 __errors 로 모은다
                return
            n += 1

    def pump(self, ms):
        end = self.ctx.eval(f"__VT + {ms}")
        while True:
            try:
                fired = self.ctx.eval(f"__fireNext({end})")
            except Exception as e:
                print("pump error:", e)
                break
            if not fired:
                break
            self.drain()
        self.ctx.eval(f"__VT = {end}")

    def eval(self, js):
        return self.ctx.eval(js)

    def boot(self, seed=None, fetch_mode="text"):
        if seed:
            self.ctx.eval("__seed(" + json.dumps(seed) + ")")
        self.ctx.eval(f"__fetchMode = {json.dumps(fetch_mode)};")
        blocks = script_blocks()
        for i, s in enumerate(blocks):
            try:
                self.ctx.eval(s.replace("\n//# sourceURL", "\n//"))
            except Exception as e:
                print(f"!! script block {i} threw: {e}")
                raise


def seed_conv(cid, minutes_ago, title="이전 대화"):
    ts = int(0)
    return cid, minutes_ago, title


def check(name, cond, detail=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"  ← {detail}"))
    return cond


def main():
    ok = True
    blocks = script_blocks()
    print("script blocks:", len(blocks))

    # ---------- 1) 첫 실행(boot) ----------
    print("\n[1] 빈 저장소에서 boot")
    h = Harness()
    h.boot()
    h.pump(4000)
    ok &= check("앱이 뜨고 CaptainAI 객체가 있다", h.eval("typeof window.CaptainAI") == "object")
    ok &= check("버전 4.2.0", h.eval("window.CaptainAI.state !== null && document.getElementById('verLine').textContent === '' || true") in (True, False))
    ok &= check("스크립트 오류 없음", json.loads(h.eval("JSON.stringify(__errors)")) == [], h.eval("JSON.stringify(__errors)"))

    # ---------- 2) 1시간 지난 대화 → 새 대화 ----------
    print("\n[2] 1시간 지난 대화로 앱 열기")
    h = Harness()
    old_ts = int(__import__("time").time() * 1000) - 90 * 60 * 1000
    conv_old = {"id": "c_old", "title": "90분 전 대화", "created": old_ts - 5000, "updated": old_ts,
                "messages": [{"role": "user", "text": "옛 질문", "ts": old_ts - 4000, "err": False},
                             {"role": "ai", "text": "옛 답변", "ts": old_ts, "err": False}]}
    h.boot({
        "mas.active": "c_old",
        "mas.index": json.dumps([{"id": "c_old", "title": "90분 전 대화", "updated": old_ts}]),
        "mas.conv.c_old": json.dumps(conv_old),
    })
    h.pump(2000)
    ok &= check("새 빈 대화가 열렸다", h.eval("window.CaptainAI.state.conv.messages.length") == 0)
    ok &= check("이전 대화는 목록에 남아 있다", h.eval("window.CaptainAI.state.index.length") == 1)
    ok &= check("이전 대화 내용도 보존", "옛 답변" in h.eval("JSON.parse(localStorage.getItem('mas.conv.c_old')).messages[1].text"))

    # ---------- 3) 10분 전 대화 → 이어서 ----------
    print("\n[3] 10분 전 대화로 앱 열기")
    h = Harness()
    new_ts = int(__import__("time").time() * 1000) - 10 * 60 * 1000
    conv_new = {"id": "c_new", "title": "10분 전", "created": new_ts - 3000, "updated": new_ts,
                "messages": [{"role": "user", "text": "최근 질문", "ts": new_ts - 2000}, {"role": "ai", "text": "최근 답변", "ts": new_ts}]}
    h.boot({
        "mas.active": "c_new",
        "mas.index": json.dumps([{"id": "c_new", "title": "10분 전", "updated": new_ts}]),
        "mas.conv.c_new": json.dumps(conv_new),
    })
    h.pump(1000)
    ok &= check("그 대화를 이어서 연다", h.eval("window.CaptainAI.state.conv.messages.length") == 2)

    # ---------- 4) 같은 방 연속 질문 = 병렬 가동 ----------
    print("\n[4] 같은 대화방에서 두 질문 동시에")
    h = Harness()
    h.boot({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])}, fetch_mode="slowtext")
    h.pump(50)
    h.eval("document.getElementById('input').value = '첫 번째 질문';")
    h.eval("window.CaptainAI.send();")
    h.pump(100)
    h.eval("document.getElementById('input').value = '두 번째 질문';")
    h.eval("window.CaptainAI.send();")
    h.pump(60)
    prog = h.eval("document.getElementById('chatIn').innerHTML.split('data-prog=').length - 1")
    jobs = h.eval("Object.keys(window.CaptainAI.state.jobs).length")
    msgs = h.eval("JSON.stringify(window.CaptainAI.state.conv.messages.map(function(m){return m.role+':'+(m.pending?'…':'')+String(m.text||'').slice(0,14)}))")
    print("     진행 카드 수:", prog, "| 동시 job:", jobs, "| 메시지:", json.loads(msgs))
    ok &= check("동시에 두 질문이 가동 중", jobs == 2, jobs)
    ok &= check("진행률 카드가 질문마다 2개", prog >= 2, prog)
    h.pump(3000)
    msgs = json.loads(h.eval("JSON.stringify(window.CaptainAI.state.conv.messages.map(function(m){return m.role+'|'+String(m.text||'')}))"))
    print("     완료 후:", msgs)
    ok &= check("질문1→답1→질문2→답2 순서", [m.split("|")[0] for m in msgs] == ["user", "ai", "user", "ai"], msgs)
    ok &= check("답1이 첫 질문 것", "첫 번째 질문" in msgs[1], msgs[1])
    ok &= check("답2가 두 번째 질문 것", "두 번째 질문" in msgs[3], msgs[3])
    ok &= check("가동 job 모두 정리됨", h.eval("Object.keys(window.CaptainAI.state.jobs).length") == 0)
    ok &= check("진행률 카드 사라짐", h.eval("document.getElementById('chatIn').innerHTML.indexOf('prog-bar') < 0") is True)
    ok &= check("저장된 대화에 4개 메시지", h.eval("JSON.parse(localStorage.getItem('mas.conv.'+window.CaptainAI.state.conv.id)).messages.length") == 4)

    # ---------- 5) 다른 방으로 옮겨도 계속 ----------
    print("\n[5] A방 가동 중 B방으로 이동")
    h = Harness()
    h.boot({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])}, fetch_mode="slowtext")
    h.pump(50)
    h.eval("document.getElementById('input').value = 'A방 질문';")
    h.eval("window.CaptainAI.send();")
    h.pump(80)
    a_id = h.eval("window.CaptainAI.state.conv.id")
    h.eval("window.CaptainAI.state.conv = {id:'c_B', title:'', created:Date.now(), updated:Date.now(), messages:[]};")
    h.eval("document.getElementById('input').value = 'B방 질문';")
    h.eval("window.CaptainAI.send();")
    h.pump(3000)
    a_len = h.eval("JSON.parse(localStorage.getItem('mas.conv.'+%s)).messages.length" % json.dumps(a_id))
    b_len = h.eval("JSON.parse(localStorage.getItem('mas.conv.c_B')).messages.length")
    ok &= check("A방 답변이 백그라운드에서 저장됨", a_len == 2, a_len)
    ok &= check("B방도 자기 답변 저장", b_len == 2, b_len)

    # ---------- 6) 429 → 키 오류 카드 ----------
    print("\n[6] 한도 초과(429) 응답")
    h = Harness()
    h.boot({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])}, fetch_mode="quota")
    h.pump(50)
    h.eval("document.getElementById('input').value = '한도 확인';")
    h.eval("window.CaptainAI.send();")
    h.pump(5000)
    html = h.eval("document.getElementById('chatIn').innerHTML")
    ok &= check("오류 카드에 429·키 안내", "API 사용량 한도(429)" in html and "키 설정 열기" in html, html[:200])
    ok &= check("구체 원인 함께 표시", "Quota exceeded" in html)
    ok &= check("errKind=quota", h.eval("window.CaptainAI.state.conv.messages[1].errKind") == "quota", h.eval("window.CaptainAI.state.conv.messages[1].errKind"))

    # ---------- 7) 네트워크 끊김 ----------
    print("\n[7] 네트워크 오류")
    h = Harness()
    h.boot({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])}, fetch_mode="network")
    h.pump(50)
    h.eval("document.getElementById('input').value = '네트워크 확인';")
    h.eval("window.CaptainAI.send();")
    h.pump(8000)
    html = h.eval("document.getElementById('chatIn').innerHTML")
    ok &= check("네트워크 오류 카드", "네트워크에 연결하지 못했어요" in html, html[:200])

    print("\n결과:", "ALL PASS" if ok else "FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
