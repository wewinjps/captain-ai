#!/usr/bin/env bash
# 캡틴 AI 웹(PWA) → GitHub Pages 배포. 저장소가 이미 있어야 합니다.
set -euo pipefail
cd "$(dirname "$0")"

REPO="wewinjps/captain-ai"
REMOTE="https://github.com/${REPO}.git"

git add -A
git -c user.email="wewinjps@users.noreply.github.com" -c user.name="wewinjps" commit -m "${1:-캡틴 AI v4.2.0 — 웹 배포}" || true

if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$REMOTE"
fi
git branch -M main
# 저장소가 비어 있지 않으면(README 등) 새 이력으로 덮어쓴다 — 이 폴더가 사이트의 전부다.
git push -u origin main --force

# GitHub Pages: main 브랜치 루트
gh api -X POST "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || gh api -X PUT "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || true

echo "푸시 완료 → https://wewinjps.github.io/captain-ai/ (Pages 빌드 1~2분)"
