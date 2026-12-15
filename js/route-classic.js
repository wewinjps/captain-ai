/* 예전 화면(9개 작업 공간)은 workspace.html 로 그대로 남아 있다.
   나이트 지휘실(night.html)이 부르는 index.html?view=hq 는 그 화면으로 넘긴다. */
(function () {
  var q = new URLSearchParams(location.search);
  if (q.get("view") === "hq" || q.get("pwa") === "night" || q.get("classic") === "1") {
    location.replace("workspace.html" + location.search + location.hash);
    return;
  }
  document.addEventListener("click", function (e) {
    var b = e.target && e.target.closest ? e.target.closest("[data-classic]") : null;
    if (b) location.href = "workspace.html";
  });
})();
