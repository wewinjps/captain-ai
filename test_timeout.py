#!/usr/bin/env python3
"""60초 타임아웃이 실제로 중단 상태 카드로 바뀌는지 확인(미니앱 서버 경로)."""
import json, re, sys
import quickjs

BASE = "/workspace/deliverables/pages-captain-ai/"
PRELUDE = open(BASE + "test_live.py", encoding="utf-8").read().split('PRELUDE = r"""', 1)[1].split('"""', 1)[0]
html = open(BASE + "index.html", encoding="utf-8").read()
blocks = re.findall(r'<script(?![^>]*src=)[^>]*>(.*?)</script>', html, re.S)

ctx = quickjs.Context()
ctx.eval(PRELUDE)
# 절대 응답하지 않는 fetch(네트워크 hang)
ctx.eval("""
var fetch = function(url, opts){ return new Promise(function(){}); };
""")
ctx.eval("__seed(" + json.dumps({"mas.keys": json.dumps(["AIzaTESTKEY0123456789"])}) + ")")
ctx.eval(blocks[0]); ctx.eval("window.__PWA__ = false;"); ctx.eval(blocks[1]); ctx.eval(blocks[2])


def drain(limit=5000):
    n = 0
    while n < limit and ctx.execute_pending_job():
        n += 1


def pump(ms):
    end = ctx.eval(f"__VT + {ms}")
    while True:
        fired = ctx.eval(f"__fireNext({end})")
        if not fired:
            break
        drain()
    ctx.eval(f"__VT = {end}")


pump(80)
ctx.eval("document.getElementById('input').value = '멈춤 확인';")
ctx.eval("window.CaptainAI.send();")
pump(30000)
mid = ctx.eval("window.CaptainAI.state.conv.messages[1].err")
pump(35000)
html_after = ctx.eval("document.getElementById('chatIn').innerHTML")
kind = ctx.eval("window.CaptainAI.state.conv.messages[1].errKind || ''")
pending = ctx.eval("window.CaptainAI.state.conv.messages[1].pending")
jobs = ctx.eval("Object.keys(window.CaptainAI.state.jobs).length")
print("30초 시점 err:", mid, "| 60초 후 kind:", kind, "| pending:", pending, "| jobs:", jobs)
print("카드 포함:", "응답 시간 초과 (60초)" in html_after, "| 다시 시도:", "다시 시도" in html_after)
ok = (mid is False) and kind == "timeout" and pending is False and jobs == 0 and "응답 시간 초과 (60초)" in html_after
print("결과:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
