/* ================= 독립 웹(PWA) 직결 엔진 =================
   피클 미니앱에서는 Flask(api/turn)가 하던 일을, 정적 웹에서는 브라우저가
   구글 Gemini · Groq API를 직접 불러서 같은 모양의 응답을 만든다.
   - 설정·대화·메모·작업물은 전부 localStorage(원래 앱이 쓰던 mas.* 키)에 있다.
   - 도구(검색·계산·문서·홈페이지·기억·전송지시서)는 화면 쪽(runLoop)이 실행하고,
     여기서는 '모델 호출 한 스텝'만 담당한다(서버 turn()과 같은 계약). */

  const PWA_TIMEOUT = 20000;     // 모델 한 번 시도에 주는 시간(ms)
  const PWA_BUDGET  = 52000;     // 한 스텝 전체에 주는 시간(ms)
  const PWA_MAX_MSG = 8000;
  const PWA_MAX_TOTAL = 26000;
  const PWA_MAX_SYS = 12000;
  const PWA_MAX_IMG = 150000;

  const pwaChainFlash = () => (Array.isArray(CFG.flash) && CFG.flash.length ? CFG.flash : [
    {id:"gemini-3.5-flash-lite", label:"Flash-Lite 3.5", tier:"lite", think:"none"},
    {id:"gemini-3.1-flash-lite", label:"Flash-Lite 3.1", tier:"lite", think:"off"},
    {id:"gemini-flash-lite-latest", label:"Flash-Lite Latest", tier:"lite", think:"none"},
    {id:"gemini-3.5-flash", label:"Flash 3.5", tier:"flash", think:"off"},
    {id:"gemini-flash-latest", label:"Flash Latest", tier:"flash", think:"off"}
  ]);
  const pwaChainPro = () => (Array.isArray(CFG.pro) && CFG.pro.length ? CFG.pro : [
    {id:"gemini-3.1-pro-preview", label:"Pro 3.1", tier:"pro", think:"low"},
    {id:"gemini-pro-latest", label:"Pro Latest", tier:"pro", think:"low"}
  ]);
  const pwaTools = () => (Array.isArray(CFG.tools) ? CFG.tools : []);
  const pwaToolNames = () => new Set(pwaTools().map(t=>t && t.name).filter(Boolean));

  function pwaModelEntry(id){
    const all = pwaChainFlash().concat(pwaChainPro());
    const hit = all.find(m=>m.id===id);
    if(hit) return Object.assign({}, hit);
    const mid = String(id||"").toLowerCase();
    if(mid.indexOf("-lite")>=0) return {id, label:String(id).replace("gemini-",""), tier:"lite", think:"none"};
    if(mid.indexOf("-pro")>=0)  return {id, label:String(id).replace("gemini-",""), tier:"pro", think:"low"};
    return {id, label:String(id).replace("gemini-",""), tier:"flash", think:"off"};
  }
  function pwaChainFor(mode, extraIds){
    const base = mode === "pro" ? pwaChainPro().concat(pwaChainFlash()) : pwaChainFlash().slice();
    if(Array.isArray(extraIds) && extraIds.length){
      const seen = new Set(), out = [];
      extraIds.forEach(mid=>{
        if(typeof mid !== "string" || !/^gemini-[a-z0-9._\-]{2,50}$/.test(mid) || seen.has(mid)) return;
        seen.add(mid); out.push(pwaModelEntry(mid));
      });
      base.forEach(m=>{ if(!seen.has(m.id)) out.push(m); });
      return out.slice(0,12);
    }
    return base;
  }
  function pwaThinking(model){
    if(model.think === "off") return {thinkingBudget:0};
    if(model.think === "low") return {thinkingLevel:"low"};
    return null;
  }
  function pwaTodayLine(){
    const d = new Date();
    const week = "월화수목금토일"[d.getDay()===0?6:d.getDay()-1];
    return "오늘은 " + d.getFullYear() + "년 " + (d.getMonth()+1) + "월 " + d.getDate() + "일 (" + week + ")입니다.";
  }
  function pwaCleanText(v, limit){
    return typeof v === "string" ? v.trim().slice(0, limit) : "";
  }

  /* 2026-12-12 — 공모전·지원사업 맥락일 때만 붙는 권리 규칙.
     baseRules 에서 장문을 걷어냈으므로, 일반 대화에는 지재권 문구가 한 줄도 들어가지 않는다. */
  function pwaLastAsk(body){
    const msgs = Array.isArray(body && body.messages) ? body.messages : [];
    for(let i=msgs.length-1; i>=0; i--){
      const m = msgs[i];
      if(!m || typeof m !== "object") continue;
      if(m.role === "model" || m.role === "assistant" || m.role === "ai") continue;
      const t = pwaCleanText(m.content != null ? m.content : m.text, 2000);
      if(t) return t;
    }
    return "";
  }
  function pwaIpBlock(text){
    const ip = CFG.ipRules || null;
    if(!ip || !ip.trigger) return "";
    let re = null;
    try{ re = new RegExp(ip.trigger); }catch(e){ return ""; }
    if(!re.test(String(text || ""))) return "";
    const lines = ["[공모전·지원사업 산출물 — 이때만 적용]"];
    if(ip.notice) lines.push("- 산출물 끝에 권리 고지를 글자 그대로 넣습니다: \"" + ip.notice + "\"");
    if(ip.gate) lines.push("- " + ip.gate);
    return lines.join("\n");
  }
  function pwaSpaceBlock(text){
    const spaces = Array.isArray(CFG.spaces) ? CFG.spaces : [];
    if(!spaces.length) return "";
    const t = String(text || "");
    const hit = spaces.find(sp=>(sp.aliases || []).some(a=>a && t.indexOf(a) >= 0));
    if(!hit) return "";
    return "[지금 업무 공간 — " + hit.label + "]\n" + (hit.context || "");
  }
  /* 2026-12-12 — 상품·제휴 문안일 때만 붙는 '통합 허브 동선 + 약관 규칙'.
     허브(deals.html)는 언어·시간대로 섹션 순서만 바꾸고 자동 리디렉션을 하지 않는다. */
  function pwaDealsBlock(text){
    const H = CFG.dealsHub || null;
    if(!H || !H.url) return "";
    const t = String(text || "");
    if(!/쿠팡|파트너스|직구|제휴|아마존|어소시에이트|Jolse|졸스|StyleKorean|YesStyle|K-뷰티|애드센스|AdSense/.test(t)) return "";
    const lines = ["[상품·제휴 문안 — 이때만 적용]",
      "- 링크 착지점: " + H.url + (H.littly ? " (국내는 리틀리 " + H.littly + ")" : "")];
    const d = H.disclosures || {};
    if(d.ko) lines.push("- 대가성 고지(글자 그대로): " + d.ko);
    if(d.en) lines.push("- " + d.en);
    (Array.isArray(H.rules) ? H.rules : []).forEach(r=>lines.push("- " + r));
    if(Array.isArray(H.channels) && H.channels.length) lines.push("- 추가 매체: " + H.channels.join(" · "));
    return lines.join("\n");
  }

  /* 시스템 프롬프트 — app.py _build_system() 과 같은 순서·같은 규칙 */
  function pwaBuildSystem(body){
    body = body || {};
    const presets = (Array.isArray(CFG.presets) && CFG.presets.length) ? CFG.presets : [];
    const tones = (Array.isArray(CFG.tones) && CFG.tones.length) ? CFG.tones : [];
    const preset = presets.find(p=>p.id === body.preset) || presets[0] || {};
    const tone = tones.find(t=>t.id === body.tone) || tones[0] || {};
    const parts = [
      CFG.baseRules || "",
      pwaTodayLine(),
      preset.system || "",
      tone.system || ""
    ];
    const about = pwaCleanText(body.about, 2000);
    if(about) parts.push("[사용자가 직접 적은 상황 메모]\n" + about);
    const extra = pwaCleanText(body.extra, 600);
    if(extra) parts.push("[사용자 추가 지시]\n" + extra);
    const memos = Array.isArray(body.memos) ? body.memos : [];
    const lines = memos.slice(0,8).map(m=>pwaCleanText(m,200)).filter(Boolean);
    if(lines.length) parts.push("[기억해 둔 사실]\n- " + lines.join("\n- "));
    // 공간·권리 규칙은 '이번 요청'의 맥락으로만 붙인다(대화 전체에 상시 주입하지 않음).
    const ctx = [pwaLastAsk(body), pwaCleanText(body.space, 120), about, extra].join("\n");
    const space = pwaSpaceBlock(ctx);
    if(space) parts.push(space);
    const deals = pwaDealsBlock(ctx);
    if(deals) parts.push(deals);
    parts.push(CFG.agentRules || "");
    parts.push(CFG.toolRules || "");
    parts.push(CFG.creativeRules || "");
    const ip = pwaIpBlock(ctx);
    if(ip) parts.push(ip);
    return parts.filter(Boolean).join("\n\n").slice(0, PWA_MAX_SYS);
  }

  /* 대화 기록 → Gemini contents (app.py _to_contents() 와 같은 규칙) */
  function pwaToContents(messages){
    const src = (Array.isArray(messages) ? messages : []).filter(m=>m && typeof m === "object").slice(-24);
    const picked = [];
    let budget = PWA_MAX_TOTAL;
    for(let i=src.length-1; i>=0; i--){
      const m = src[i];
      const role = (m.role === "assistant" || m.role === "model" || m.role === "ai") ? "model" : "user";
      let text = pwaCleanText(m.content != null ? m.content : m.text, PWA_MAX_MSG);
      const parts = [];
      const img = (role === "user") ? m.image : null;
      if(img && typeof img === "object" && /^image\/(jpeg|png|webp)$/.test(String(img.mimeType||"")) &&
         typeof img.data === "string" && img.data.length >= 32 && img.data.length <= PWA_MAX_IMG){
        parts.push({inlineData:{mimeType:img.mimeType, data:img.data}});
      }
      if(text) parts.push({text});
      if(!parts.length) continue;
      if(text.length > budget){
        if(picked.length) break;
        text = text.slice(0, Math.max(budget,0));
        const trimmed = [];
        if(img && parts[0]) trimmed.push(parts[0]);
        if(text) trimmed.push({text});
        if(!trimmed.length) break;
        picked.push({role, parts:trimmed});
        break;
      }
      picked.push({role, parts});
      budget -= text.length;
    }
    picked.reverse();
    while(picked.length && picked[0].role !== "user") picked.shift();
    const merged = [];
    picked.forEach(item=>{
      if(merged.length && merged[merged.length-1].role === item.role) merged[merged.length-1].parts.push.apply(merged[merged.length-1].parts, item.parts);
      else merged.push({role:item.role, parts:item.parts.slice()});
    });
    return merged;
  }

  /* 모델이 준 parts 중 되돌려 보내도 되는 것만(thoughtSignature 보존) */
  function pwaSafeParts(parts){
    const names = pwaToolNames();
    const out = [];
    (Array.isArray(parts) ? parts : []).slice(0,24).forEach(part=>{
      if(!part || typeof part !== "object") return;
      const q = {};
      if(typeof part.text === "string" && part.text.trim()) q.text = part.text.slice(0, PWA_MAX_MSG);
      const fc = part.functionCall;
      if(fc && typeof fc === "object" && names.has(String(fc.name||""))){
        q.functionCall = {name:String(fc.name), args:(fc.args && typeof fc.args === "object") ? fc.args : {}};
        if(typeof fc.id === "string") q.functionCall.id = fc.id.slice(0,120);
      }
      if(typeof part.thoughtSignature === "string") q.thoughtSignature = part.thoughtSignature;
      if(Object.keys(q).length) out.push(q);
    });
    return out;
  }

  /* 도구 실행 결과 → functionResponse 파트 */
  function pwaResponseParts(results){
    const names = pwaToolNames();
    const out = [];
    (Array.isArray(results) ? results : []).slice(0,10).forEach(item=>{
      if(!item || typeof item !== "object") return;
      const name = String(item.name||"");
      if(!names.has(name)) return;
      let resp = (item.response && typeof item.response === "object") ? item.response : {ok:true};
      let blob = "";
      try{ blob = JSON.stringify(resp); }catch(e){ resp = {ok:false, error:"결과를 읽지 못했어요."}; blob = ""; }
      if(blob.length > 20000){
        const t = {};
        Object.keys(resp).slice(0,12).forEach(k=>{ t[k] = (typeof resp[k] === "string") ? resp[k].slice(0,4000) : resp[k]; });
        resp = t;
      }
      out.push({functionResponse:{name, response:resp}});
    });
    return out;
  }

  function pwaClassify(status, detail){
    const low = String(detail||"").toLowerCase();
    if(status === 429 || low.indexOf("resource_exhausted") >= 0) return "quota";
    if(status === 401 || status === 403) return "auth";
    if(low.indexOf("api key not valid") >= 0 || low.indexOf("api_key_invalid") >= 0 || low.indexOf("invalid api key") >= 0) return "auth";
    if(status === 404 || low.indexOf("not found") >= 0 || low.indexOf("no longer available") >= 0) return "model";
    if(status === 400) return "bad";
    if(status >= 500) return "server";
    return "api";
  }

  function pwaFetch(url, opts, ms){
    const ctl = new AbortController();
    const t = setTimeout(()=>{ try{ ctl.abort(); }catch(e){} }, ms);
    return fetch(url, Object.assign({}, opts || {}, {signal: ctl.signal})).then(
      r=>{ clearTimeout(t); return r; },
      e=>{ clearTimeout(t); throw e; }
    );
  }

  function pwaPayload(systemText, contents, model, toolMode, temperature, maxTokens){
    const payload = {
      systemInstruction:{parts:[{text:systemText}]},
      contents:contents,
      generationConfig:{temperature:temperature, topP:0.95, maxOutputTokens:maxTokens},
      safetySettings:[
        {category:"HARM_CATEGORY_HARASSMENT", threshold:"BLOCK_ONLY_HIGH"},
        {category:"HARM_CATEGORY_HATE_SPEECH", threshold:"BLOCK_ONLY_HIGH"},
        {category:"HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold:"BLOCK_ONLY_HIGH"},
        {category:"HARM_CATEGORY_DANGEROUS_CONTENT", threshold:"BLOCK_ONLY_HIGH"}
      ]
    };
    const th = pwaThinking(model);
    if(th) payload.generationConfig.thinkingConfig = th;
    if(toolMode !== "none" && pwaTools().length){
      payload.tools = [{functionDeclarations:pwaTools()}];
      payload.toolConfig = {functionCallingConfig:{mode: toolMode === "auto" ? "AUTO" : "ANY"}};
    }
    return payload;
  }

  function pwaFailure(attempts){
    const kinds = new Set(attempts.map(a=>a.kind));
    const last = attempts.length ? attempts[attempts.length-1] : {};
    const detail = String(last.detail || "").slice(0,300);
    const dead = attempts.filter(a=>a.kind === "quota").map(a=>a.key + "|" + a.model);
    const only = (list)=> Array.from(kinds).every(k=>list.indexOf(k) >= 0);
    if(kinds.has("quota") && only(["quota","model","bad","timeout","network"])){
      return {kind:"quota", dead:dead, detail:detail, message:"무료 한도를 다 썼어요. 무료 키는 모델마다 하루 사용량이 정해져 있는데, 지금 등록된 키로는 남은 게 없습니다. 설정에서 무료 키를 하나 더 넣으면 바로 이어서 쓸 수 있어요. (한도는 한국시간 오후 5시 무렵 풀립니다)"};
    }
    if(kinds.has("auth") && only(["auth"])){
      return {kind:"auth", dead:dead, detail:detail, message:"API 키가 거부됐어요. 설정에서 키를 다시 확인하거나 새 키를 넣어 주세요."};
    }
    if(kinds.has("timeout")) return {kind:"timeout", dead:dead, detail:detail, message:"이번 단계가 시간 안에 끝나지 않았어요. 한 번 더 보내면 대개 이어서 됩니다."};
    if(kinds.has("network")) return {kind:"network", dead:dead, detail:detail, message:"구글 서버에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요."};
    if(kinds.has("server")) return {kind:"server", dead:dead, detail:detail, message:"구글 쪽이 잠시 붐비고 있어요. 10초 뒤에 다시 시도해 주세요."};
    return {kind:"api", dead:dead, detail:detail, message:"요청을 처리하지 못했어요. 잠시 뒤 다시 시도해 주세요."};
  }

  /* 키 × 모델 순서대로 시도. 성공하면 결과, 모두 실패하면 실패 정보. */
  async function pwaGenerate(keys, build, chain, skip){
    skip = skip || new Set();
    const started = Date.now();
    const deadline = started + PWA_BUDGET;
    const attempts = [];
    const liteChain = chain.filter(m=>m.tier === "lite");
    const lite = liteChain.length ? liteChain : chain.slice();
    let timedOut = false;

    for(let ki=0; ki<keys.length; ki++){
      const key = keys[ki];
      let models = timedOut ? lite : chain.slice();
      let idx = 0;
      while(idx < models.length){
        const model = models[idx++];
        const tag = ki + "|" + model.id;
        if(skip.has(tag)) continue;
        const left = deadline - Date.now();
        if(left < 1500) return {error: pwaFailure(attempts)};
        const timeout = Math.min(PWA_TIMEOUT, Math.max(4000, left - 500));
        let res;
        try{
          res = await pwaFetch(
            "https://generativelanguage.googleapis.com/v1beta/models/" + encodeURIComponent(model.id) +
              ":generateContent?key=" + encodeURIComponent(key),
            {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(build(model))},
            timeout
          );
        }catch(e){
          const aborted = e && (e.name === "AbortError" || e.name === "TimeoutError");
          attempts.push({key:ki, model:model.id, kind: aborted ? "timeout" : "network"});
          if(aborted){
            if(timedOut) return {error: pwaFailure(attempts)};
            timedOut = true; models = lite; idx = 0;
          }
          continue;
        }
        if(res.status === 200){
          let body;
          try{ body = await res.json(); }
          catch(e){ attempts.push({key:ki, model:model.id, kind:"parse"}); continue; }
          return {result:{
            body: body, model: model, key_index: ki, attempts: attempts,
            elapsed: Math.round((Date.now()-started)/100)/10
          }};
        }
        let detail = "";
        try{ const j = await res.json(); detail = (j && j.error && j.error.message) || ""; }
        catch(e){ detail = ""; }
        const kind = pwaClassify(res.status, detail);
        attempts.push({key:ki, model:model.id, kind:kind, status:res.status, detail:String(detail||"").slice(0,200)});
        if(kind === "auth") break;
      }
    }
    return {error: pwaFailure(attempts)};
  }

  /* Gemini 한도 소진·실패 시 Groq(무료)로 한 번 더 — 도구 없이 텍스트 답변 */
  async function pwaGroq(groqKey, systemText, contents, maxTokens, temperature){
    const msgs = [{role:"system", content:systemText}];
    contents.forEach(c=>{
      const role = c.role === "model" ? "assistant" : "user";
      const text = (c.parts || []).map(p=>p.text || "").filter(Boolean).join("\n").trim();
      if(text) msgs.push({role:role, content:text});
    });
    // 2026-12-12 실측 갱신: Groq 은 이제 gpt-oss 계열만 제공(llama-3.3/3.1 은 폐기·404). 빠른 20B → 강한 120B 순.
    const models = [["openai/gpt-oss-20b","Groq GPT-OSS 20B (초고속)"], ["openai/gpt-oss-120b","Groq GPT-OSS 120B"]];
    for(let i=0; i<models.length; i++){
      const t0 = Date.now();
      try{
        const res = await pwaFetch("https://api.groq.com/openai/v1/chat/completions", {
          method:"POST",
          headers:{"Authorization":"Bearer " + groqKey, "Content-Type":"application/json"},
          body:JSON.stringify({model:models[i][0], messages:msgs, max_tokens:maxTokens, temperature:temperature})
        }, 40000);
        if(res.status !== 200) continue;
        const j = await res.json();
        const txt = (((j.choices || [])[0] || {}).message || {}).content || "";
        if(!txt) continue;
        return {
          ok:true, kind:"text", text:txt, calls:[], parts:[{text:txt}], finish:"STOP",
          model:{id:models[i][0], label:models[i][1], tier:"groq"},
          key_index:0, used_key:0, attempts:[], dead:[],
          elapsed:Math.round((Date.now()-t0)/100)/10, usage:{prompt:0, reply:0, total:0}
        };
      }catch(e){ /* 다음 모델 */ }
    }
    return null;
  }

  /* api/turn 대체 */
  async function pwaTurn(body){
    body = body || {};
    const keys = (Array.isArray(body.keys) ? body.keys : []).filter(k=>typeof k === "string" && k.trim().length > 8).map(k=>k.trim());
    const groqKey = String(body.groqKey || "").trim();
    if(!keys.length && !groqKey){
      throw new ApiError("무료 Gemini 또는 Groq API 키가 필요해요. 왼쪽 ☰ › API 키·모델 설정에서 넣어 주세요.", "no_key");
    }
    const history = Array.isArray(body.history) ? body.history : [];
    let contents = pwaToContents(history);
    while(contents.length && contents[0].role !== "user") contents.shift();
    if(!contents.length) throw new ApiError("보낼 메시지가 비어 있어요.", "no_message");

    const rounds = Array.isArray(body.rounds) ? body.rounds : [];
    rounds.slice(0, 6).forEach(rnd=>{
      if(!rnd || typeof rnd !== "object") return;
      const parts = pwaSafeParts(rnd.parts);
      const results = pwaResponseParts(rnd.results);
      if(!parts.length || !results.length) return;
      if(!parts.some(p=>p.functionCall)) return;
      contents.push({role:"model", parts:parts});
      contents.push({role:"user", parts:results});
    });

    const systemText = pwaBuildSystem(body);
    const mode = String(body.mode || "").toLowerCase() === "pro" ? "pro" : "auto";
    const forceText = !!body.force_text;
    const chain = pwaChainFor(mode, Array.isArray(body.chain) ? body.chain : []);
    const skip = new Set((Array.isArray(body.skip) ? body.skip : []).filter(s=>typeof s === "string").slice(0,40));
    let temperature = 0.6;
    const toolMode = forceText ? "none" : "auto";
    const cont = rounds.length > 0;
    const maxTokens = toolMode === "none" ? 2400 : (cont ? 2800 : 4800);

    if(!keys.length && groqKey){
      const g = await pwaGroq(groqKey, systemText, contents, maxTokens, temperature);
      if(g) return g;
      throw new ApiError("Groq 키 호출에 실패했어요. 키를 다시 확인해 주세요.", "api");
    }

    const build = (model)=> pwaPayload(systemText, contents, model, toolMode, temperature, maxTokens);
    const gen = await pwaGenerate(keys, build, chain, skip);
    if(gen.error){
      if(groqKey){
        const g = await pwaGroq(groqKey, systemText, contents, maxTokens, temperature);
        if(g) return g;
      }
      // 한도 소진으로 실패한 키는 화면 쪽에서도 '죽은 키'로 기록해 두 번 쓰지 않게 한다.
      try{
        const deadMarks = (gen.error.dead || []).map(d=>{
          const bits = String(d).split("|");
          return keyFp(keys[+bits[0]] || "") + "|" + bits[1];
        }).filter(Boolean);
        if(deadMarks.length) markDead(deadMarks);
      }catch(e){}
      throw new ApiError(gen.error.message, gen.error.kind, {dead: gen.error.dead || [], attempts: gen.error.attempts || [], detail: gen.error.detail || ""});
    }

    const result = gen.result;
    const respBody = result.body || {};
    const cand = (respBody.candidates || [])[0] || {};
    const rawParts = ((cand.content || {}).parts) || [];
    const names = pwaToolNames();
    const texts = [], calls = [];
    rawParts.forEach(part=>{
      if(!part || typeof part !== "object" || part.thought) return;
      const fc = part.functionCall;
      if(fc && typeof fc === "object" && names.has(String(fc.name||""))){
        calls.push({name:String(fc.name), args:(fc.args && typeof fc.args === "object") ? fc.args : {}, id: typeof fc.id === "string" ? fc.id : ""});
      }
      if(typeof part.text === "string" && part.text.trim()) texts.push(part.text);
    });
    const reply = texts.join("").trim();
    const finish = cand.finishReason || "";
    const blocked = ((respBody.promptFeedback || {}).blockReason) || "";

    if(!reply && !calls.length){
      if(blocked || finish === "SAFETY") throw new ApiError("이 내용은 안전 정책에 걸려 답을 만들 수 없어요.", "blocked");
      if(finish === "MAX_TOKENS") throw new ApiError("답이 길어져 중간에 끊겼어요. '더 짧게'라고 붙여 다시 보내 주세요.", "truncated");
      throw new ApiError("빈 답변이 왔어요. 한 번 더 보내 주세요.", "empty");
    }
    const usage = respBody.usageMetadata || {};
    return {
      ok:true,
      kind:(calls.length && !forceText) ? "tools" : "text",
      text: reply,
      calls: forceText ? [] : calls,
      parts: pwaSafeParts(rawParts),
      finish: finish,
      model:{id:result.model.id, label:result.model.label, tier:result.model.tier},
      key_index:result.key_index, used_key:result.key_index,
      attempts:result.attempts, dead:(result.attempts||[]).filter(a=>a.kind === "quota").map(a=>a.key + "|" + a.model),
      elapsed:result.elapsed,
      usage:{prompt:usage.promptTokenCount || 0, reply:usage.candidatesTokenCount || 0, total:usage.totalTokenCount || 0}
    };
  }

  /* api/search 대체 — 정적 웹에서는 공개 API(위키백과·DuckDuckGo 요약)만 쓴다. */
  async function pwaSearch(query){
    const q = String(query || "").trim();
    if(!q) return {ok:false, error:{message:"검색어가 비었어요."}};
    const strip = (s)=> String(s||"").replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();

    // 1) DuckDuckGo 요약(Instant Answer) — 짧은 답·관련 주제
    try{
      const r = await pwaFetch("https://api.duckduckgo.com/?no_html=1&skip_disambig=1&format=json&q=" + encodeURIComponent(q), {}, 9000);
      if(r.status === 200){
        const j = await r.json();
        const results = [];
        if(j.AbstractText && j.AbstractURL) results.push({title:j.Heading || q, url:j.AbstractURL, snippet:strip(j.AbstractText)});
        (j.RelatedTopics || []).forEach(t=>{
          if(results.length >= 5) return;
          if(t && t.FirstURL && t.Text) results.push({title:strip(t.Text).slice(0,80), url:t.FirstURL, snippet:strip(t.Text)});
        });
        if(results.length) return {ok:true, query:q, results:results.slice(0,5), top_page:null, source:"duckduckgo"};
      }
    }catch(e){ /* 다음 소스 */ }

    // 2) 위키백과(한국어 → 영어)
    const wikis = [["ko","https://ko.wikipedia.org/w/api.php"], ["en","https://en.wikipedia.org/w/api.php"]];
    for(let i=0; i<wikis.length; i++){
      try{
        const base = wikis[i][1];
        const r = await pwaFetch(base + "?action=query&format=json&origin=*&list=search&srlimit=5&srsearch=" + encodeURIComponent(q), {}, 9000);
        if(r.status !== 200) continue;
        const j = await r.json();
        const hits = ((j.query || {}).search) || [];
        if(!hits.length) continue;
        const results = hits.map(h=>({
          title: h.title,
          url: base.replace("/w/api.php", "/wiki/") + encodeURIComponent(String(h.title).replace(/ /g,"_")),
          snippet: strip(h.snippet)
        }));
        return {ok:true, query:q, results:results, top_page:null, source:"wikipedia-" + wikis[i][0]};
      }catch(e){ /* 다음 소스 */ }
    }
    return {ok:false, query:q, error:{message:"독립 웹 버전에서는 인터넷 검색을 가져오지 못했어요. 아는 범위에서 답하세요."}};
  }

  /* api/calc 대체 — app.py _calc_business() 와 같은 계산 */
  const PWA_UNITS = {
    "평":["area",3.305785], "㎡":["area",1.0], "m2":["area",1.0], "제곱미터":["area",1.0],
    "kg":["mass",1.0], "킬로":["mass",1.0], "근":["mass",0.6], "g":["mass",0.001], "그램":["mass",0.001], "t":["mass",1000.0], "톤":["mass",1000.0],
    "L":["vol",1.0], "리터":["vol",1.0], "ml":["vol",0.001],
    "cm":["len",0.01], "m":["len",1.0], "미터":["len",1.0], "km":["len",1000.0], "inch":["len",0.0254], "인치":["len",0.0254], "ft":["len",0.3048], "피트":["len",0.3048]
  };
  function pwaNum(v, dft){
    const n = (typeof v === "boolean") ? NaN : Number(v);
    return isFinite(n) ? n : (dft == null ? 0 : dft);
  }
  function pwaWon(v){ return Math.round(v); }
  function pwaG(v){ return String(Number(v)); }
  function localCalc(args){
    if(!args || typeof args !== "object") return {ok:false, error:"계산할 값을 읽지 못했어요."};
    const kind = String(args.kind || "").trim().toLowerCase();
    const fmt = (n)=> pwaWon(n).toLocaleString("ko-KR");

    if(kind === "margin"){
      const cost = pwaNum(args.cost), price = pwaNum(args.price);
      if(price <= 0) return {ok:false, error:"판매가를 0보다 크게 알려 주세요."};
      const profit = price - cost;
      const marginRate = profit / price * 100;
      const markup = cost > 0 ? (profit / cost * 100) : null;
      return {ok:true, kind:"margin", cost:pwaWon(cost), price:pwaWon(price), profit:pwaWon(profit),
        margin_rate:Math.round(marginRate*10)/10, markup_rate: markup === null ? null : Math.round(markup*10)/10,
        summary:"판매가 " + fmt(price) + "원 · 원가 " + fmt(cost) + "원 · 이익 " + fmt(profit) + "원 · 마진율 " + marginRate.toFixed(1) + "%"};
    }
    if(kind === "vat"){
      const amount = pwaNum(args.amount);
      if(amount <= 0) return {ok:false, error:"금액을 0보다 크게 알려 주세요."};
      const rate = pwaNum(args.rate, 10.0) || 10.0;
      const included = !!args.included;
      let supply, vat, total;
      if(included){ supply = amount / (1 + rate/100); vat = amount - supply; total = amount; }
      else { supply = amount; vat = amount * rate / 100; total = amount + vat; }
      return {ok:true, kind:"vat", included:included, rate:rate, supply:pwaWon(supply), vat:pwaWon(vat), total:pwaWon(total),
        summary:"공급가 " + fmt(supply) + "원 · 부가세 " + fmt(vat) + "원 · 합계 " + fmt(total) + "원 (" + (included?"포함":"별도") + ")"};
    }
    if(kind === "loan"){
      const principal = pwaNum(args.principal);
      const annual = pwaNum(args.annual_rate);
      const months = Math.trunc(pwaNum(args.months));
      if(principal <= 0 || months <= 0) return {ok:false, error:"대출 원금과 기간(개월)을 알려 주세요."};
      const r = annual / 100 / 12;
      const factor = Math.pow(1 + r, months);
      let monthly;
      if(r > 0) monthly = principal * r * factor / (factor - 1);
      else monthly = principal / months;
      const totalPayment = monthly * months;
      const totalInterest = totalPayment - principal;
      return {ok:true, kind:"loan", principal:pwaWon(principal), annual_rate:annual, months:months,
        monthly_payment:pwaWon(monthly), total_interest:pwaWon(totalInterest), total_payment:pwaWon(totalPayment),
        summary:"월 상환 " + fmt(monthly) + "원 · 총 이자 " + fmt(totalInterest) + "원 · 총 상환 " + fmt(totalPayment) + "원 (원리금균등, " + months + "개월)"};
    }
    if(kind === "convert"){
      const value = pwaNum(args.value);
      const fu = String(args.from_unit || "").trim(), tu = String(args.to_unit || "").trim();
      if(!PWA_UNITS[fu] || !PWA_UNITS[tu]) return {ok:false, error:"지원하는 단위로 알려 주세요. (평·㎡, kg·근, cm·inch 등)"};
      if(PWA_UNITS[fu][0] !== PWA_UNITS[tu][0]) return {ok:false, error:"같은 종류의 단위끼리만 바꿀 수 있어요."};
      const out = value * PWA_UNITS[fu][1] / PWA_UNITS[tu][1];
      const r4 = Math.round(out*10000)/10000;
      return {ok:true, kind:"convert", value:value, from_unit:fu, to_unit:tu, result:r4, summary: pwaG(value) + fu + " = " + pwaG(r4) + tu};
    }
    if(kind === "percent"){
      const before = pwaNum(args.before), after = pwaNum(args.after);
      if(before === 0) return {ok:false, error:"이전 값을 0이 아닌 숫자로 알려 주세요."};
      const rate = (after - before) / Math.abs(before) * 100;
      const diff = Math.round((after-before)*10000)/10000;
      return {ok:true, kind:"percent", before:before, after:after, diff:diff, rate:Math.round(rate*100)/100,
        summary: pwaG(before) + " → " + pwaG(after) + " = " + (rate>=0?"+":"") + rate.toFixed(2) + "% (차이 " + (diff>=0?"+":"") + pwaG(diff) + ")"};
    }
    return {ok:false, error:"계산 종류를 알 수 없어요. (margin·vat·loan·convert·percent)"};
  }

  /* 서비스 워커 등록 — 홈화면 설치·오프라인 껍데기 */
  if(PWA && "serviceWorker" in navigator && location.protocol === "https:"){
    window.addEventListener("load", function(){
      navigator.serviceWorker.register("sw.js").catch(function(){ /* 등록 실패는 앱 동작에 영향 없음 */ });
    });
  }
