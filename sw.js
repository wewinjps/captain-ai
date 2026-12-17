/* 대빵 AI · 나이트 서비스 워커 — 홈화면 설치형(PWA)의 껍데기 캐시.
   규칙
   · 같은 출처의 화면 파일만 캐시하고, 구글·Groq API 호출은 절대 가로채지 않는다.
   · 같은 출처(github.io)에 앱이 여러 개 살아 있다 — 다른 앱의 캐시는 절대 지우지 않는다(captain-ai-* 만).
   · 4대 앱(캡틴 AI · 나이트 지휘실 · 믿음 AI · 새벽 지휘실)이 각자 설치되도록 화면 껍데기를 모두 담는다. */
const CACHE = "captain-ai-v76";   // 2026-12-16 · 📦 내 상품 큰 화면(products-space) 추가 · 설치 수리 포함
const SHELL = [
  "./pwa-install.js",
  "./icon-install.js",
  "./agent.js",
  "./hub.js",
  "./hq.js",
  "./hq.css",
  "./css/products-space.css",
  "./js/products-space.js",
  "./js/captain-sdk.js",
  "./agent.css",
  "./",
  "./index.html",
  "./night.html",
  "./manifest.json",
  "./manifest-night.json",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/apple-touch-icon-180.png",
  "./icons/night-192.png",
  "./icons/night-512.png",
  "./night-hq.html",
  "./night/css/app.css",
  "./night/css/captain3.css",
  "./night/css/brand.css",
  "./night/js/config.js",
  "./night/js/i18n.js",
  "./night/js/i18n-app.js",
  "./night/js/i18n-screens.js",
  "./night/js/i18n-artifact.js",
  "./night/js/i18n-win.js",
  "./night/js/brand.js",
  "./night/js/credits.js",
  "./night/js/markdown.js",
  "./night/js/deliver.js",
  "./night/js/jobs.js",
  "./night/js/api.js",
  "./night/js/chat-core.js",
  "./night/js/browser.js",
  "./night/js/screens.js",
  "./night/js/win-free.js",
  "./night/js/win-agent.js",
  "./night/js/win-cmd.js",
  "./night/css/cmd.css",
  "./night/css/products-space.css",
  "./night/js/products-space.js",
  "./night/js/settings.js",
  "./night/js/app.js",
  "./night/js/onboarding.js",
  "./night/js/vip.js",
  "./night/js/captain-live.js",
  "./night/js/admin.js",
  "./night/js/support.js",
  "./night/icons/mark-256.png",
  "./night/icons/icon-192.png",
  "./night/icons/night-192.png",
  "./night/icons/night-512.png",
  "./night/icons/night-maskable-512.png",
  "./manifest.webmanifest",
  "./version.json",
  "./share.html",
  "./css/app.css",
  "./css/captain3.css",
  "./css/legal.css",
  "./js/config.js",
  "./js/i18n.js",
  "./js/i18n-app.js",
  "./js/i18n-screens.js",
  "./js/i18n-artifact.js",
  "./js/i18n-win.js",
  "./js/credits.js",
  "./js/markdown.js",
  "./js/deliver.js",
  "./js/jobs.js",
  "./js/api.js",
  "./js/admin-entry.js",
  "./js/admin-hdr.js",
  "./js/agent-exec.js",
  "./js/vault.js",
  "./js/chat-core.js",
  "./js/browser.js",
  "./js/screens.js",
  "./js/win-free.js",
  "./js/win-agent.js",
  "./js/win-cmd-dbg.js",
  "./js/settings.js",
  "./js/app.js",
  "./js/studio.js",
  "./js/onboarding.js",
  "./js/vip.js",
  "./js/captain-live.js",
  "./js/admin.js",
  "./js/support.js",
  "./js/route-classic.js",
  "./js/legal-lang.js",
  "./icons/mark-256.png",
  "./icons/maskable-512.png",
  "./icons/apple-touch-icon.png",
  "./legal/terms.html",
  "./legal/privacy.html",
  "./legal/refund.html",
  "./legal/ai.html",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      /* 2026-12-16 수리: cache.addAll 은 하나만 404 여도 전부 실패해 서비스워커 설치가
         통째로 죽었다(그러면 크롬 '앱 설치'가 영영 뜨지 않는다). 항목별로 따로 담아
         한 파일이 빠져도 설치는 반드시 성공하게 한다. */
      .then((cache) => Promise.all(SHELL.map((url) => cache.add(url).catch(() => {}))))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      /* 같은 출처의 다른 앱 캐시(nighthawk-*, 선행 등)는 건드리지 않는다. */
      .then((keys) => Promise.all(keys.filter((k) => k.indexOf("captain-ai-") === 0 && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;   // AI API·외부 요청은 그대로 통과

  // 화면 이동: 최신을 먼저 보되, 오프라인이면 '그 화면'의 저장본 → 없으면 index
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => {
            c.put(req, copy.clone()).catch(() => {});
            // night.html 로 열었든 index 로 열었든, 같은 경로의 저장본을 갱신한다
            c.put("./" + (url.pathname.split("/").pop() || "index.html"), copy).catch(() => {});
          }).catch(() => {});
          return res;
        })
        .catch(() => caches.match(req).then((hit) => hit || caches.match("./index.html")).then((hit) => hit || caches.match("./")))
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
