#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🦅 나이트호크 공간 라이선스 키 발급기 (관리자 전용).

캡틴 AI의 🦅 나이트호크 공간은 라이선스 키로 잠금을 풉니다.
키 형식: NH-AAAA-BBBB  (BBBB = sha256("moneyarchive|AAAA") 첫 4자리 대문자)
이 파일의 알고리즘은 앱(index.html 의 licOk)과 같습니다.

사용:
    python3 tools/make_license.py            # 새 키 1개
    python3 tools/make_license.py 5          # 5개
    python3 tools/make_license.py --check NH-ABCD-1234
"""
from __future__ import annotations

import hashlib
import secrets
import string
import sys

ALPHABET = string.ascii_uppercase + string.digits


def make(seed: str | None = None) -> str:
    a = (seed or "".join(secrets.choice(ALPHABET) for _ in range(4))).upper()[:4].ljust(4, "X")
    b = hashlib.sha256(("moneyarchive|" + a).encode()).hexdigest()[:4].upper()
    return f"NH-{a}-{b}"


def check(key: str) -> bool:
    k = str(key or "").strip().upper()
    if len(k) != 12 or not k.startswith("NH-") or k[7] != "-":
        return False
    return make(k[3:7]) == k


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    if args and args[0] == "--check":
        print("유효" if check(args[1] if len(args) > 1 else "") else "무효")
    else:
        n = int(args[0]) if args and args[0].isdigit() else 1
        for _ in range(n):
            print(make())
