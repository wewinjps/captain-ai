#!/usr/bin/env python3
"""미니앱(서버 경로)과 PWA(직결 경로) 양쪽의 도구 호출 루프를 확인한다."""
import json, re, sys, time
import quickjs

HTML = "/workspace/deliverables/pages-captain-ai/index.html"


def blocks():
    html = open(HTML, encoding="utf-8").read()
    return re.findall(r'<script(?![^>]*src=)[^>]*>(.*?)</script>', html, re.S)


PRELUDE = open("/workspace/deliverables/pages-captain-ai/test_live.py", encoding="utf-8").read()
PRELUDE = PRELUDE.split('PRELUDE = r"""', 1)[1].split('"""', 1)[0]

# 도구 호출 시나리오 추가(기존 PRELUDE 의 fetch 를 확장)
TOOL_EXTRA = r"""
var __url0 = "";
var __origFetch = fetch;
fetch = function(url, opts){
  var isServer = String(url).indexOf("api/turn") >= 0;
  if (__fetchMode !== "tool") return __origFetch(url, opts);
  var body = {}; try { body = JSON.parse((opts && opts.body) || "{}"); } catch(e){}
  var contents = body.contents || body.history || [];
  var hasResult = false, q = "";
  if (isServer && body.rounds && body.rounds.length) hasResult = true;
  for (var i=0;i<contents.length;i++){
    var ps = contents[i].parts || [];
    for (var j=0;j<ps.length;j++){ if (ps[j] && ps[j].functionResponse) hasResult = true; }
    if (contents[i].role === "user" && ps.length && !ps[0].functionResponse){
      q = ps.map(function(p){ return p.text || ""; }).filter(Boolean).join(" ").trim();
    }
  }
  var payload;
  if (!hasResult){
    var args = {kind:"margin", cost:3000, price:5000};
    payload = isServer
      ? { ok:true, kind:"tools", text:"", calls:[{name:"run_calculation", args:args, result:{ok:true, summary:"판매가 5,000원 · 원가 3,000원 · 이익 2,000원 · 마진율 40.0%"}}],
          parts:[{functionCall:{name:"run_calculation", args:args}}], finish:"STOP", model:{id:"gemini-3.5-flash-lite",label:"Flash-Lite 3.5",tier:"lite"}, key_index:0, dead:[], usage:{} }
      : { candidates:[{content:{parts:[{functionCall:{name:"run_calculation", args:args}}]}, finishReason:"STOP"}], usageMetadata:{} };
  } else {
    payload = isServer
      ? { ok:true, kind:"text", text:"마진은 40%입니다. "+String(q).slice(0,20), calls:[], parts:[{text:"마진은 40%입니다."}], finish:"STOP", model:{id:"gemini-3.5-flash-lite",label:"Flash-Lite 3.5",tier:"lite"}, key_index:0, dead:[], usage:{} }
      : { candidates:[{content:{parts:[{text:"마진은 40%입니다. "+String(q).slice(0,20)}]}, finishReason:"STOP"}], usageMetadata:{} };
  }
  return new Promise(function(resolve){
    setTimeout(function(){ resolve({ status:200, ok:true, json:function(){ return Promise.resolve(payload); } }); }, 150);
  });
};
"""


class H:
    def __init__(self, pwa=True):
        self.ctx = quickjs.Context()
        self.ctx.eval(PRELUDE)
        self.ctx.eval(TOOL_EXTRA)
        self.blocks = blocks()
        self.pwa = pwa

    def eval(self, js):
        return self.ctx.eval(js)

    def drain(self, limit=5000):
        n = 0
        while n < limit and self.ctx.execute_pending_job():
            n += 1

    def pump(self, ms):
        end = self.ctx.eval(f"__VT + {ms}")
        while True:
            fired = self.ctx.eval(f"__fireNext({end})")
            if not fired:
                break
            self.drain()
        self.ctx.eval(f"__VT = {end}")

    def boot(self, seed=None, mode="tool"):
        if seed:
            self.ctx.eval("__seed(" + json.dumps(seed) + ")")
        self.ctx.eval(f"__fetchMode = {json.dumps(mode)};")
        # 0: 부트스트랩(__PWA__ = true), 1: 테마, 2: 앱
        self.ctx.eval(self.blocks[0])
        if not self.pwa:
            self.ctx.eval("window.__PWA__ = false;")
        self.ctx.eval(self.blocks[1])
        self.ctx.eval(self.blocks[2])
        self.pump(80)


def check(name, cond, detail=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else f"  ← {detail}"))
    return cond


def run(pwa, label):
    print(f"\n[{label}]")
    h = H(pwa=pwa)
    h.boot({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])})
    h.eval("document.getElementById('input').value = '마진 계산해줘';")
    h.eval("window.CaptainAI.send();")
    h.pump(4000)
    msgs = json.loads(h.eval("JSON.stringify(window.CaptainAI.state.conv.messages.map(function(m){return {role:m.role,text:m.text,err:m.err,steps:(m.steps||[]).length,cards:(m.cards||[]).length}}) )"))
    print("     ", json.dumps(msgs, ensure_ascii=False)[:220])
    ok = True
    ok &= check("답변이 도착", msgs[-1]["role"] == "ai" and "40%" in msgs[-1]["text"], msgs[-1])
    ok &= check("도구 단계 기록", msgs[-1]["steps"] >= 1, msgs[-1]["steps"])
    ok &= check("계산 카드 생성", msgs[-1]["cards"] >= 1, msgs[-1]["cards"])
    ok &= check("오류 아님", msgs[-1]["err"] is False)
    ok &= check("job 정리", h.eval("Object.keys(window.CaptainAI.state.jobs).length") == 0)
    return ok


ok = run(True, "PWA 직결 경로 — 계산 도구")
ok &= run(False, "미니앱 서버 경로 — 계산 도구")
print("\n결과:", "ALL PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)
