/* 캡틴 AI — ⚡ Action-First 실행 엔진 (2026-12-17 · #46676·#46689·#46739)
 *
 *  2번 AI 에이전트가 '이론 나열'로 끝나지 않도록, 서버의 실제 실행기(/api/captain/agent/exec)에
 *  지시를 넘기고 단계(검색 → 원문 → 번역 → 파일 → 금고 → 브라우저 → 3번 커맨드센터)를 실시간으로 그린다.
 *
 *  · 서버가 실제로 하는 일: web_search / find_original / fetch_page / translate / compose /
 *    build_artifact(PDF) / vault_lookup / browser_execute(Playwright) / dispatch_to_command_center
 *  · 비밀번호 원문은 앱으로 오지 않는다. 금고 참조(vault_ref)만 서버 안에서 브라우저 입력칸에 주입된다.
 *  · 2FA·캡차·결제는 서버가 awaiting_approval 로 멈추고 '다음 액션 1건'만 돌려준다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var base = function () { return (C.live && C.live.base) || "https://donjul-api.onrender.com"; };
  function token() { try { return (global.CPT_AUTH && global.CPT_AUTH.token) ? global.CPT_AUTH.token() : ""; } catch (e) { return ""; } }

  var ICON = {
    web_search: "🔎", find_original: "📚", fetch_page: "📄", translate: "🌐",
    compose: "✍️", build_artifact: "📕", vault_lookup: "🔐",
    browser_execute: "🖥", dispatch_to_command_center: "🛰"
  };

  /* 이 지시를 '실행형'으로 보낼지 — 잡담까지 파일로 만들면 안 된다. */
  var ACT = /(번역|고서|원문|고전|전자책|pdf|PDF|ebook|문서|보고서|기획서|제안서|사업계획|만들|작성|제작|팔|판매|출판|올려|업로드|등록|찾아|찾아서|검색해|조사해|모아|모아서|추출|다운로드|스크랩|크몽|리디|교보|예스24|gumroad|아마존|쿠팡|이베이|감시|추적|매일|24시간)/;
  function support(text) {
    var s = String(text || "").trim();
    if (s.length < 4) return false;
    if (!ACT.test(s)) return false;
    return s.length <= 1500;
  }

  function headers() {
    var h = { "Content-Type": "application/json", "X-Proxy-Token": C.api && C.api.token };
    var tk = token();
    if (tk) h["Authorization"] = "Bearer " + tk;
    /* 가입 없는 관리자 모드 — 서버가 발급한 관리자 토큰(검증은 서버가 한다) */
    try { if (global.CPT_ADMIN_HDR) h = global.CPT_ADMIN_HDR.add(h); } catch (e) {}
    return h;
  }

  function post(path, body) {
    return fetch(base() + path, { method: "POST", headers: headers(), cache: "no-store",
      body: JSON.stringify(body || {}) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j }; });
    });
  }
  function get(path) {
    return fetch(base() + path, { headers: headers(), cache: "no-store" }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j }; });
    });
  }
  function delay(ms) { return new Promise(function (res) { setTimeout(res, ms); }); }

  /* 실행 시작 → 단계 폴링. onStep(state) 는 1.4초마다, 완료되면 resolve(state). */
  function run(opts) {
    opts = opts || {};
    var instruction = String(opts.instruction || "").slice(0, 1900);
    var stop = false;
    var api = { stop: function () { stop = true; } };
    var p = post("/api/captain/agent/exec", { instruction: instruction, base: base() })
      .then(function (r) {
        var b = r.body || {};
        if (r.status === 401) { var e1 = new Error("login"); e1.code = "login"; throw e1; }
        if (r.status === 402) { var e2 = new Error(b.error && b.error.message || "paywall"); e2.code = "paywall"; throw e2; }
        if (r.status === 403) { var e3 = new Error("gate"); e3.code = "gate"; throw e3; }
        if (r.status !== 200 || !b.task_id) {
          var e4 = new Error((b.error && b.error.message) || "agent_unavailable");
          e4.code = "unavailable";
          throw e4;
        }
        var taskId = b.task_id;
        var deadline = Date.now() + (opts.timeoutMs || 210000);
        var lastCount = -1;
        function tick() {
          if (stop) { var es = new Error("abort"); es.code = "abort"; throw es; }
          if (Date.now() > deadline) { var et = new Error("timeout"); et.code = "timeout"; throw et; }
          return get("/api/captain/agent/exec/" + taskId).then(function (g) {
            var s = g.body || {};
            if (s.steps && s.steps.length !== lastCount) {
              lastCount = s.steps.length;
              if (opts.onStep) { try { opts.onStep(s); } catch (e) {} }
            }
            if (s.status === "running") return delay(1400).then(tick);
            if (opts.onStep) { try { opts.onStep(s); } catch (e) {} }
            return s;
          });
        }
        return tick();
      });
    p.cancel = api.stop;
    return p;
  }

  /* 2번 → 3번: 유저가 [실행]을 누른 순간에만 실제 24시간 업무를 등록한다. */
  function dispatch(opts) {
    opts = opts || {};
    return post("/api/captain/agent/dispatch", {
      instruction: String(opts.instruction || "").slice(0, 900),
      title: String(opts.title || "").slice(0, 46),
      every_min: Math.max(15, Math.min(1440, Number(opts.every_min) || 60)),
      approve: true
    }).then(function (r) { return r.body || {}; });
  }

  /* 🔐 금고 열기 — 사이트·항목 이름을 미리 채워 두고 사용자는 비밀번호만 넣으면 된다. */
  function vaultOpen(prefill) {
    prefill = prefill || {};
    try {
      if (global.CPT_SCREENS && global.CPT_SCREENS.openSheet) global.CPT_SCREENS.openSheet("vaultSheet");
      else {
        var b = document.querySelector('[data-sheet="vaultSheet"]');
        if (b) b.click();
      }
    } catch (e) {}
    setTimeout(function () {
      var lab = document.getElementById("vaultLabel");
      var site = document.getElementById("vaultSite");
      var val = document.getElementById("vaultValue");
      if (lab && prefill.label) lab.value = String(prefill.label).slice(0, 80);
      if (site && prefill.site) site.value = String(prefill.site).slice(0, 200);
      if (val) { try { val.focus(); } catch (e) {} }
    }, 260);
  }

  /* 말풍선 안 실행 기록 — 실제로 돈 단계만 보여 준다(끝난 단계 ✓, 실패 ✕, 진행 중 …). */
  function stepsHtml(m) {
    var rows = m.steps || [];
    if (!rows.length) return "";
    return '<div class="agx-steps">' + rows.map(function (s) {
      var ic = ICON[s.tool] || "•";
      var cls = s.ok ? "ok" : "bad";
      var note = String(s.note || "").replace(/\s+/g, " ").slice(0, 140);
      return '<div class="agx-step ' + cls + '"><span class="agx-ic">' + ic + '</span>' +
        '<span class="agx-lb">' + esc(s.label || s.tool) + "</span>" +
        (note ? '<span class="agx-nt">' + esc(note) + "</span>" : "") +
        '<span class="agx-ms">' + (s.ok ? "✓" : "✕") + "</span></div>";
    }).join("") + "</div>";
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  function filesHtml(m) {
    var arts = m.artifacts || [];
    var shots = m.screenshots || [];
    if (!arts.length && !shots.length) return "";
    var h = '<div class="agx-files">';
    arts.forEach(function (a) {
      h += '<a class="agx-file" href="' + esc(a.url) + '" target="_blank" rel="noopener" download>' +
        '<b>📕 ' + esc(a.name) + "</b><span>" + esc(a.size || "") + " · 내려받기</span></a>";
    });
    shots.slice(0, 3).forEach(function (s) {
      h += '<a class="agx-shot" href="' + esc(s.url) + '" target="_blank" rel="noopener">' +
        '<img src="' + esc(s.url) + '" alt="' + esc(s.label || "화면") + '" loading="lazy"></a>';
    });
    return h + "</div>";
  }

  function nextHtml(m) {
    var na = m.nextAction || {};
    if (!na.type || na.type === "none") return "";
    if (na.type === "vault_add") {
      return '<div class="agx-next"><b>🔐 로그인이 한 단계 남았어요</b>' +
        '<span>' + esc(na.message || "") + "</span>" +
        '<button type="button" class="agx-btn" data-vaultadd="' + m.id + '" data-site="' +
        esc(na.site || "") + '" data-label="' + esc(na.label || "") + '">내 금고에 계정 넣기</button></div>';
    }
    if (na.type === "approval" || na.type === "human") {
      return '<div class="agx-next"><b>🛑 여기서 멈췄어요</b><span>' + esc(na.message || "") + "</span>" +
        (na.url ? '<a class="agx-link" href="' + esc(na.url) + '" target="_blank" rel="noopener">사이트 열기</a>' : "") +
        "</div>";
    }
    return '<div class="agx-next"><b>다음</b><span>' + esc(na.message || "") + "</span></div>";
  }

  function bind(root, getMsg) {
    Array.prototype.forEach.call(root.querySelectorAll("[data-vaultadd]"), function (b) {
      b.addEventListener("click", function () {
        var m = getMsg && getMsg(b.getAttribute("data-vaultadd"));
        vaultOpen({ site: b.getAttribute("data-site"), label: b.getAttribute("data-label") });
      });
    });
  }

  global.CPT_AGENT_EXEC = {
    support: support, run: run, dispatch: dispatch, vaultOpen: vaultOpen,
    stepsHtml: stepsHtml, filesHtml: filesHtml, nextHtml: nextHtml, bind: bind, ICON: ICON
  };
})(window);
