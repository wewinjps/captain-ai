/* 나이트 AI — 브랜드 문구(7개 언어). 캡틴 사전을 덮어쓴다. */
(function (global) {
  "use strict";
  var I = global.CPT_I18N;
  if (!I || !I.dict) return;
  var P = {
  "ko": {
    "brand": "나이트 AI",
    "brandLatin": "Night AI",
    "brandSub": "에이전트 지휘실",
    "heroTitle": "일반 AI · AI 에이전트",
    "bootTagline": "질문은 1번, 실행은 2번 — 지시만 하면 알아서 끝내는 AI",
    "bootChip1": "무제한 무료",
    "introHeadline": "나이트 AI — 1번 일반 AI, 2번 AI 에이전트",
    "introBody": "묻고 싶으면 1번, 실행은 2번. 사진·동영상·파일을 올려도 읽고, 1회 실행은 1/30 크레딧입니다.",
    "wFreeLabel": "나이트 AI",
    "wFreeVip": "무제한 · 무료",
    "wSug4Prompt": "심야 궤도 위의 위성과 시안빛 레이더가 있는 프리미엄 브랜드 로고 이미지를 그려 줘."
  },
  "en": {
    "brand": "Night AI",
    "brandLatin": "Night AI",
    "brandSub": "Agent Command Room",
    "heroTitle": "General AI · AI Agent",
    "bootTagline": "Ask in window 1, command in window 2 — an AI that finishes the job itself",
    "bootChip1": "Free · unlimited",
    "introHeadline": "Night AI — window 1 general AI, window 2 AI agent",
    "introBody": "Ask in window 1, execute in window 2. Photos, videos and files are read; one agent run costs 1/30 credit.",
    "wFreeLabel": "Night AI",
    "wFreeVip": "Unlimited · free"
  },
  "ja": {
    "brand": "ナイトAI",
    "brandLatin": "Night AI",
    "brandSub": "エージェント司令室",
    "heroTitle": "一般AI · AIエージェント",
    "wFreeLabel": "ナイトAI",
    "wFreeVip": "無制限・無料"
  },
  "zh": {
    "brand": "夜间 AI",
    "brandLatin": "Night AI",
    "brandSub": "智能体指挥室",
    "heroTitle": "通用 AI · AI 智能体",
    "wFreeLabel": "夜间 AI",
    "wFreeVip": "无限 · 免费"
  },
  "es": {
    "brand": "Night AI",
    "brandLatin": "Night AI",
    "brandSub": "Agent Command Room",
    "heroTitle": "IA general · Agente IA",
    "wFreeLabel": "Night AI",
    "wFreeVip": "Ilimitado · gratis"
  },
  "fr": {
    "brand": "Night AI",
    "brandLatin": "Night AI",
    "brandSub": "Agent Command Room",
    "heroTitle": "IA générale · Agent IA",
    "wFreeLabel": "Night AI",
    "wFreeVip": "Illimité · gratuit"
  },
  "de": {
    "brand": "Night AI",
    "brandLatin": "Night AI",
    "brandSub": "Agent Command Room",
    "heroTitle": "Allgemeine KI · KI-Agent",
    "wFreeLabel": "Night AI",
    "wFreeVip": "Unbegrenzt · kostenlos"
  }
};
  Object.keys(P).forEach(function (lang) {
    var d = I.dict[lang];
    if (!d) return;
    Object.keys(P[lang]).forEach(function (k) { d[k] = P[lang][k]; });
  });
  try { I.apply(); } catch (e) {}
  document.addEventListener("DOMContentLoaded", function () { try { I.apply(); } catch (e) {} });
})(window);
