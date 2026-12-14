/* 캡틴 AI 서비스 워커 — 홈화면 설치형(PWA)의 껍데기 캐시.
   규칙: 같은 출처의 화면 파일만 캐시하고, 구글·Groq API 호출은 절대 가로채지 않는다. */
const CACHE = "captain-ai-6.2.4-hq";   // 2026-12-14 · 첫 화면=채팅 · 🛰 나이트 지휘실(관제·보류함·성과·업글)
const SHELL = [
  "./icon-install.js",
  "./agent.js",
  "./hub.js",
  "./hq.js",
  "./hq.css",
  "./agent.css",
  "./",
  "./index.html",
  "./manifest.json",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/apple-touch-icon-180.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;   // AI API·아이콘 외부 요청은 그대로 통과

  // 화면 이동: 최신을 먼저 보되, 오프라인이면 저장된 화면으로
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("./index.html", copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match("./index.html").then((hit) => hit || caches.match("./")))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((hit) => {
      if (hit) return hit;
      return fetch(req).then((res) => {
        if (res && res.status === 200 && res.type === "basic") {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      });
    })
  );
});
