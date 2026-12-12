#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""캡틴 AI 라이브 검증 — 실제 배포본에서 🧠 슈퍼컴 앙상블(2개 두뇌 융합) 1회 실행 + 스크린샷.

키는 shell 환경변수(GEMINI_API_KEY·GROQ_API_KEY)에서만 읽어 브라우저 localStorage 에 심는다.
화면·파일·출력에는 키를 쓰지 않는다. 결과 스크린샷은 browser/ 아래에 남긴다.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime

from playwright.async_api import async_playwright

URL = os.environ.get("CAPTAIN_URL", "https://wewinjps.github.io/captain-ai/?v=moa")
TASK = ("세계에서 지금 잘 팔리는 주제(TOP50) 안에서 2027년 전자책 1종을 기획해줘. "
        "제목·목차·차별점·판매 문안을 900자 이상으로 쓰고, 확인되지 않은 수치는 [확인 필요]로 표시해.")
OUT = "browser/captain-moa-{ts}.png"


async def main() -> int:
    gem = (os.environ.get("GEMINI_API_KEY") or "").strip()
    groq = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not (gem and groq):
        print("키 환경변수가 없습니다(GEMINI_API_KEY/GROQ_API_KEY).")
        return 2
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = OUT.format(ts=stamp)
    os.makedirs("browser", exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--no-sandbox"])
        page = await browser.new_page(viewport={"width": 1280, "height": 1600})
        await page.add_init_script(
            "try{localStorage.setItem('mas.keys', JSON.stringify([%s]));"
            "localStorage.setItem('mas.key', JSON.stringify(%s));"
            "localStorage.setItem('mas.groqKey', JSON.stringify(%s));"
            "localStorage.setItem('mas.ensFast', '0');}catch(e){}"
            % (json.dumps(gem), json.dumps(gem), json.dumps(groq)))
        page.on("console", lambda m: print("[console]", m.text[:300]) if m.type in ("log", "error") else None)
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(2500)
        # 자율 에이전트 화면이 기본으로 뜬다 — 입력창에 과제를 넣고 실행
        box = page.locator("#agInput")
        await box.wait_for(state="visible", timeout=15000)
        await box.click()
        await box.fill(TASK)
        if len((await box.input_value()).strip()) < 20:
            await page.keyboard.type(TASK, delay=1)
        print("task chars:", len((await box.input_value()).strip()))
        await page.get_by_role("button", name="바로 실행").click()
        # 진행 로그에서 슈퍼컴 라인 또는 결과 요약을 기다린다(최대 4분)
        seen = False
        for _ in range(80):
            await page.wait_for_timeout(3000)
            txt = await page.inner_text("body")
            if "슈퍼컴 앙상블" in txt:
                seen = True
            if "실행 요약" in txt:
                break
        await page.wait_for_timeout(2000)
        await page.screenshot(path=out, full_page=True)
        body = await page.inner_text("body")
        lines = [ln.strip() for ln in body.splitlines() if "슈퍼컴" in ln or "실행 요약" in ln or "융합" in ln]
        print(json.dumps({"screenshot": out, "moa_seen": seen, "lines": lines[:12]}, ensure_ascii=False, indent=2))
        await browser.close()
    return 0 if seen else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
