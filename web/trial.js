"use strict";
const $ = id => document.getElementById(id);
const cap = s => s[0].toUpperCase() + s.slice(1);
const money = n => "$" + n.toLocaleString("en-US");
const pad = n => String(n).padStart(2, "0");
const spaced = s => s.replace(/[-_]/g, " ");
const short = hash => hash.slice(0, 12);
const label = row => row.day !== 1 || row.id === "d01"
  ? "Day " + pad(row.day) + " · " + spaced(row.scenario)
  : (row.id.match(/^h\d+$/) ? "Case " + row.id.toUpperCase() : cap(spaced(row.id)));
const longNames = { "short-one":"One unit short", exact:"Exact match", "partial-short":"Partial shipment short",
  "receipt-pending":"Receipt pending", "neither-matches":"Both limits exceeded" };
const pretty = row => longNames[row.id] || label(row);
const errors = {false_clear:"False clearance", needless_hold:"Unnecessary hold", correct:"Correct"};
const suites = {public:"9 public examples", holdout:"24 separate cases", month:"30 simulated days"};
const letters = {fix:"Fixed", fail:"Regressed", miss:"Still wrong", even:"Still correct"};
const style = row => row.change === "fixed" ? "fix" : row.change === "regressed" ? "fail" :
  row.verdict === "correct" ? "even" : "miss";
const el = (tag, cls = "", content = "") => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (content !== "") n.textContent = content;
  return n;
};
function button(text, cls, fn, name) {
  const b = el("button", cls, text);
  if (fn) b.addEventListener("click", fn);
  if (name) { b.setAttribute("aria-label",name); b.title = name; }
  return b;
}
const rowBox = (cls, ...children) => {
  const d = el("div", cls);
  d.append(...children);
  return d;
};
let state, scope = "south", key, loading = false, source = null;
const result = () => state.results[scope];
const selected = () => result().rows.find(row => row.id === key);
const target = () => ({run:state.run, tenant:scope, key});
const mobile = () => matchMedia("(max-width:740px)").matches;
const setNotice = msg => { $("notice").hidden = !msg; $("notice").textContent = msg; };
async function api(path, data) {
  const r = await fetch("/api/" + path, {
    method:"POST", headers:{"Content-Type":"application/json","X-Local":"1"}, body:JSON.stringify(data)
  });
  if (r.status === 401) throw Error("This session expired. Reload the page to start again.");
  if (r.status === 403) throw Error("Access denied. Check the workflow distributor or rerun this review.");
  if (!r.ok) throw Error((await r.json()).error || "Local review failed.");
  return r.json();
}
function reflect() {
  if (!state) return;
  for (const b of document.querySelectorAll("[data-suite]")) {
    b.setAttribute("aria-pressed", String(b.dataset.suite === state.config.suite));
  }
  const isImport = state.config.agent === "import";
  const preset = $("agent").querySelector('[value="import"]');
  if (isImport && !preset) $("agent").add(new Option("Imported rule","import"));
  if (!isImport && preset) preset.remove();
  $("agent").value = state.config.agent;
  $("agent").querySelector('[value="qwen"]').disabled = state.config.suite === "month";
}
async function work(fn, dialog) {
  if (loading) { reflect(); return; }
  loading = true;
  setNotice("");
  const message = dialog?.querySelector(".error");
  if (message) message.hidden = true;
  const timer = setTimeout(() => { $("busy").hidden = false; $("busy").textContent = "Reconciling saved records…"; },150);
  try { await fn(); }
  catch (err) {
    reflect();
    const msg = err instanceof TypeError ? "Cannot read the local review. Check the file or restart Trial and reload." : err.message;
    if (dialog && dialog.open) { message.textContent = msg; message.hidden = false; }
    else setNotice(msg);
  } finally { clearTimeout(timer); $("busy").hidden = true; loading = false; }
}
function preferred(r) {
  return r.rows.find(row => row.change === "regressed") || r.rows.find(row => row.verdict !== "correct") ||
    r.rows.find(row => row.change === "fixed") || r.rows.find(row => row.manual) || r.rows[0];
}
async function run(agent, suite, imported = null) {
  const config = {agent, suite};
  if (agent === "import") Object.assign(config, imported || source);
  const next = await api("run", config);
  state = next;
  source = agent === "import" ? imported || source : null;
  scope = state.results.south ? "south" : "north";
  key = preferred(result()).id;
  $("failures").checked = false;
  $("events").open = false;
  $("export").disabled = false;
  await render();
}
function changeRun(agent, suite) {
  if (loading) { reflect(); return; }
  if (state && Object.values(state.results).some(r => r.rows.some(x=>x.dispute)) &&
      !window.confirm("Start a new run? This clears current label challenges and custom costs.")) { reflect(); return; }
  if (suite === "month" && agent === "qwen") {
    if (!window.confirm("Qwen has no recorded month. Switch to the order + receipt rule?")) { reflect(); return; }
    agent = "workflow";
  }
  work(() => run(agent, suite));
}
function selectCase(tenant, id, scroll = false, focus = false) {
  work(async () => {
    scope = tenant;
    key = id;
    await render();
    if (focus) document.querySelector('.tile[aria-pressed="true"]')?.focus({preventScroll:true});
    if (scroll) {
      $("evidence").scrollIntoView({block:"start"});
      $("evidence").focus({preventScroll:true});
    }
  });
}
function move(by) {
  const rows = result().rows;
  const index = rows.findIndex(r => r.id === key);
  selectCase(scope, rows[(index + by + rows.length) % rows.length].id, false, true);
}
function summary() {
  const c = state.config;
  const exact = result().rows.find(x => x.id === "exact");
  $("title").textContent = c.agent === "import" ? "Should " + cap(c.tenant) + " switch?" :
    c.agent === "workflow" ? "Who gets the receipt check?" :
    c.agent === "qwen" ? "Can Qwen catch a short delivery?" : "Can five neighbors decide?";
  $("subhead").textContent = exact ?
    "Original demo · 96 ordered, 96 received, 96 billed. " +
    (exact.candidate === "clear" ? "Both versions clear it." : "The candidate holds it.") :
    c.suite === "month" ? "A month of supplier updates, delayed receipts and a worker crash. Pick day 8 to inspect recovery." :
    "A separate reviewer labeled these cases after the agents were frozen. Labels are now visible.";
  const note = [];
  if (c.agent === "import") note.push([c.schema, c.policy === "three_way" ? "Order + receipt" : "Order only",
    "Tolerance " + c.tolerance + " units", "Only " + cap(c.tenant) + " authorized"].join(" · "));
  if (c.agent === "qwen") note.push("Replaying local Qwen3-8B 4-bit outputs. The CPU run took " +
    state.model_s + " s. Decisions use the higher of the clear and hold logits. No model runs in this page.");
  if (c.agent === "nearest") note.push("Live 5-neighbor classifier trained on 128 synthetic margin examples. Seed 731.");
  if (Object.values(state.results).some(r=>r.rows.some(x=>x.dispute))) note.push("Alternative labels active. The saved verdict retains original scores.");
  $("special").hidden = !note.length;
  $("special").textContent = note.join(" ");
  $("limits").textContent = "Illustrative costs · " + money(state.prices.false_clear) + " per false clear, " +
    money(state.prices.needless_hold) + " per unnecessary hold. Costs are estimates, not actual losses. " +
    "Event IDs are scoped by distributor and fork. Each rerun creates a fresh copy of starting state " + short(state.start_hash) +
    ". This session expires after 30 minutes.";
  $("stamp").textContent = "Replay " + state.replay_id + " · ERP " + state.timing_ms.total.toFixed(1) + " ms";
}
function cards() {
  $("cards").replaceChildren();
  for (const [t,r] of Object.entries(state.results)) {
    const card = el("article", "card" + (t===scope?" active":""));
    const brief = button("Release brief", "brief-open", () => work(() => openBrief(t)), "Release brief for "+cap(t));
    brief.setAttribute("aria-haspopup","dialog");
    const top = rowBox("card-top",
      button(cap(t), "", () => selectCase(t,preferred(r).id,mobile()), "Show " + cap(t) + " cases"),
      rowBox("brief-links", brief,
        el("span", "chip " + (r.decision === "block" ? "block" : "pass"), r.decision === "block" ? "Blocked" : "Fixture pass")));
    const score = el("div","score");
    score.setAttribute("aria-label",r.baseline.correct + " to " + r.candidate.correct + " correct of " + r.count);
    score.append(el("span","before",r.baseline.correct),el("span","arr","→"),el("span","",r.candidate.correct),el("small","","/ " + r.count));
    const status = [];
    if (r.fixed) status.push(r.fixed + " fixed");
    if (r.regressed) status.push(r.regressed + " regressed");
    if (r.manual.length) status.push(r.manual.length + " manual");
    const headline = rowBox("headline",score,el("span","change " + (r.regressed ? "negative" : r.fixed ? "positive" : ""),
                                              status.join(" · ") || "No decisions changed"));
    const grid = el("div","tiles " + (r.count===30 ? "month" : r.count>9 ? "long" : ""));
    r.rows.forEach((row,i)=>{
      const name = pad(i+1) + " · " + cap(t) + " · " + pretty(row) + " · " + letters[style(row)] + (row.manual?" · manual review":"");
      const b = button(pad(i+1),"tile " + style(row) + (row.dispute||row.manual?" flag":""),
        e => selectCase(t,row.id,mobile(),e.detail===0),name);
      b.setAttribute("aria-pressed",String(t===scope && row.id===key));
      grid.append(b);
    });
    const notes = el("p","terms");
    notes.append(el("span","",r.candidate.false_clears+" false clears · "+r.candidate.needless_holds+" extra holds"),
      el("b","",money(r.baseline.cost)+" → "+money(r.candidate.cost)+" est."));
    card.append(top,headline,grid,notes);
    $("cards").append(card);
  }
}
function invoice(row) {
  const n = result().rows.findIndex(x=>x.id===row.id)+1;
  const line = row.line;
  const top = rowBox("case-top",el("span","mono",cap(scope) + "  /  " + pad(n) + " of " + result().count),
    rowBox("tools",button("←","boundary",()=>move(-1),"Previous case"),button("→","boundary",()=>move(1),"Next case")));
  const d = el("dl");
  for (const f of ["ordered","billed","received","returned"]) {
    d.append(rowBox("",el("dt","",cap(f)),el("dd","",line[f] ?? "?")));
  }
  const gap = line.received == null || line.returned == null ? null : line.received-line.returned-line.billed;
  const text = gap == null ? "Net receipts unknown" : gap === 0 ? "Net receipts match bill" :
    Math.abs(gap) + (Math.abs(gap)===1?" unit":" units") + (gap<0?" short of bill":" over bill");
  $("paper").replaceChildren(top, el("h2","",pretty(row)), d, el("p","gap " + (gap<0?"negative":""),text));
}
// Historical replay IDs cover the original SQLite reason text. Explain that
// two-way matching skips a quantity comparison but still requires known counts.
function describe(text) {
  return text.replace("Receipt quantity is optional.",
    "Receipt and returns must be known. Only the order sets the billing limit.");
}
function timeline(detail) {
  $("event-list").replaceChildren();
  for (const [name, saved] of Object.entries(detail)) {
    const log = el("section");
    log.append(el("h3","",cap(scope)+" · "+cap(name)+" / "+cap(saved.result)),
      el("div","mono","v"+saved.version+" · "+saved.id+" · "+short(saved.fingerprint)));
    const list = el("ol");
    for (const e of saved.events) {
      const li = el("li",["manual","denied","lost_ack"].includes(e.kind)?"alert":"");
      li.append(el("span","mono","D"+pad(e.day)+" · "+e.id+" · "+spaced(e.kind)),document.createTextNode(describe(e.detail)));
      list.append(li);
    }
    log.append(list);
    $("event-list").append(log);
  }
}
function trace(row, detail) {
  const trace = $("trace");
  const outcome = row.manual ? "Manual review required" :
    row.verdict !== "correct" ? errors[row.verdict] :
    row.change === "fixed" ? "A mistake prevented" : "Matches the customer rule";
  const triplet = el("div","triplet");
  [["baseline","Baseline"],["candidate","Candidate"],["expected","Expected"]].forEach(([field,title])=>{
    triplet.append(rowBox("",el("span","",title),el("strong",field==="expected"?"":row[field]===row.expected?"positive":"negative",cap(row[field]))));
  });
  const reason = row.manual ? detail.candidate.reason :
    row.expected !== row.frozen ? "The disputed label supersedes the frozen answer in this view." :
    scope==="south" && row.line.billed<=row.line.ordered && row.verdict==="needless_hold"
      ? "South allows billing within the order before delivery is complete." :
      scope==="north" && row.line.received!=null && row.line.returned!=null &&
          row.line.billed>row.line.received-row.line.returned ? "North requires enough net receipts to cover every unit billed." :
        row.line.billed>row.line.ordered ? "Both distributors reject bills above the order." : "";
  const tag = row.recovered ? "Worker recovered" : row.manual ? "Manual hold" :
    row.denied ? "Blocked request" : letters[style(row)];
  const top = el("div","mono","Saved decision · "+tag);
  trace.replaceChildren(top,el("h2","",outcome),el("p","",describe(detail.candidate.reason) +
    (reason && reason!==detail.candidate.reason ? " "+reason : "")),triplet);
  if (row.dispute) trace.append(el("p","outcome","Frozen answer "+row.frozen+" · "+row.dispute.reason));
  const ops = el("div","run-ops");
  if (row.manual || row.recovered || row.denied || state.config.agent==="qwen" ||
      row.line.received==null || row.line.returned==null) {
    ops.append(button("Inspect saved events ↓","accent",()=>{
      $("events").open = true; $("events").scrollIntoView({block:"nearest"});
    }));
  }
  if (!row.manual && state.config.agent!=="qwen" && row.line.received!=null && row.line.returned!=null)
    ops.append(button("Find smallest reversal ↗","accent",()=>work(replay)));
  ops.append(button(row.dispute ? "Restore frozen label" : "Challenge score","textbtn",openChallenge));
  trace.append(ops);
}
async function replay() {
  const alt = await api("replay",target());
  $("trace").querySelector(".reversal")?.remove();
  const region = el("div","reversal");
  region.setAttribute("role","status");
  if (alt.blocked) region.append(el("p","",alt.blocked));
  else region.append(el("strong","",cap(alt.field)+" "+alt.before+" → "+alt.after+" · "+cap(alt.recorded)),
    el("p","",describe(alt.reason)+" Smallest one-field change"+
      (state.config.agent==="nearest"?" within 8 units":"")+". Fresh ERP record "+short(alt.fingerprint)+". The scored case is unchanged."));
  $("trace").append(region);
  region.scrollIntoView({block:"nearest"});
}
function register() {
  const r = result();
  $("review-name").textContent = cap(scope)+" · Case register";
  const t = el("table"), head = el("thead"), tr = el("tr"), body = el("tbody");
  ["Case","Baseline","Candidate","Expected","Result"].forEach(s=>tr.append(el("th","",s)));
  head.append(tr);
  let count=0;
  r.rows.forEach(row=>{
    if ($("failures").checked && row.verdict==="correct" && !row.dispute && !row.manual) return;
    const rr = el("tr",row.id===key?"selected":"");
    const titleCell = el("td");
    titleCell.append(button(pretty(row),"",()=>selectCase(scope,row.id,true)));
    rr.append(titleCell);
    ["baseline","candidate","expected"].forEach(f=>rr.append(el("td","",cap(row[f]))));
    rr.append(el("td",row.verdict==="correct"?"":"negative",row.manual?"Manual review":
      row.dispute ? "Disputed" : errors[row.verdict]));
    body.append(rr);
    count++;
  });
  t.append(head,body);
  const note = [];
  if (state.config.suite==="month") note.push(r.final_stock+" confirmed units",r.blocked_attempts+" attempts denied",
     r.legacy_requests+" unkeyed request", "purple dots mark manual holds or challenges");
  if (r.rows.some(x=>x.dispute)) note.push("Frozen score "+r.frozen.correct+"/"+r.count);
  $("matrix").replaceChildren();
  if (note.length) $("matrix").append(el("p","limits",note.join(" · ")));
  $("matrix").append(count ? t : el("p","","No errors or open concerns on this set."));
}
async function render() {
  reflect();
  summary(); cards(); register();
  const row = selected();
  $("evidence").hidden = true;
  $("event-area").hidden = true;
  $("legend").hidden = $("review").hidden = false;
  const detail = await api("inspect",target());
  invoice(row); trace(row,detail); timeline(detail);
  $("evidence").hidden = $("event-area").hidden = false;
}
function show(dialog) {
  dialog.querySelector(".error").hidden = true;
  dialog.showModal();
}
function openChallenge() {
  const row = selected();
  if (row.dispute) {
    work(async()=>{
      state = await api("challenge",{...target(),expected:row.frozen,reason:""});
      await render();
    });
    return;
  }
  const next = row.expected==="clear" ? "hold" : "clear";
  $("challenge-id").textContent = cap(scope)+" · "+pretty(row);
  $("challenge-text").textContent = "The reference expects "+row.expected+". Change the expected decision to "+next+" for this case?";
  $("apply").textContent = "Expect "+next;
  $("reason").replaceChildren(...state.reasons.map(s=>new Option(s,s)));
  show($("challenge-dialog"));
}
function submit(id, fn) {
  $(id+"-form").addEventListener("submit",e=>{
    e.preventDefault();
    const d=$(id+"-dialog");
    work(async()=>{ await fn(); d.close(); }, d);
  });
}
submit("challenge",async()=>{
  state = await api("challenge",{...target(),expected:selected().expected==="clear"?"hold":"clear",reason:$("reason").value});
  await render();
});
$("price").onclick=()=>{
  if (!state) return;
  $("false").value=state.prices.false_clear;
  $("needless").value=state.prices.needless_hold;
  show($("price-dialog"));
};
submit("price",async()=>{
  state = await api("price",{run:state.run,prices:{false_clear:$("false").valueAsNumber,needless_hold:$("needless").valueAsNumber}});
  await render();
});
$("open-import").onclick=()=>{ $("file").value=""; show($("import-dialog")); };
submit("import",async()=>{
  const f=$("file").files[0];
  if (!f || f.size>4096) throw Error("Select a JSON file no larger than 4 KiB.");
  let workflow;
  try { workflow = new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer()); }
  catch { throw Error("The selected file must be valid UTF-8 JSON."); }
  await run("import",state?.config.suite || "public",{workflow,tenant:$("tenant").value});
  $("file").value="";
});
function saveFile(filename,text,type) {
  const blob = new Blob([text],{type});
  const href=URL.createObjectURL(blob);
  const a=el("a"); a.download=filename; a.href=href;
  document.body.append(a); a.click(); a.remove(); setTimeout(()=>URL.revokeObjectURL(href),3000);
}
$("export").onclick=()=>work(async()=>{
  const report = await api("export",{run:state.run});
  saveFile("trial-"+report.replay_id+".json",JSON.stringify(report,null,2),"application/json");
});

async function openBrief(tenant) {
  const modal=$("brief-dialog"), save=$("save-brief"), body=$("brief-body");
  const run=state.run, release=state.replay_id;
  const request=async()=>{
    const b=await api("brief",{run,tenant});
    if(!state || state.run!==run || b.tenant!==tenant || b.replay_id!==release)
      throw Error("This release changed. Reopen the brief for the current results.");
    return b;
  };
  const b=await request();
  $("brief-title").textContent=b.title;
  const banner=el("div","brief-banner");
  banner.append(el("span","chip "+(b.verdict==="Blocked"?"block":"pass"),b.verdict),
    el("strong","",b.decision));
  const stats=el("div","brief-stats");
  for(const [title, value] of [
      ["Correct",b.before.correct+" → "+b.after.correct+" / "+b.count],
      ["Estimated cost",money(b.before.cost)+" → "+money(b.after.cost)],
      ["Decision errors",b.after.false_clears+" false clears · "+b.after.needless_holds+" extra holds"]]) {
    stats.append(rowBox("",el("span","mono",title),el("strong","",value)));
  }
  body.replaceChildren(el("p","",b.suite+" · "+b.candidate),banner,stats,
    el("p","limits",b.delta+" at "+money(b.prices.false_clear)+" per false clearance and "+
      money(b.prices.needless_hold)+" per unnecessary hold. Recovery labor excluded."),
    el("p","limits",b.manual+" manual holds · "+b.disputed+" disputed labels · "+b.blocked_attempts+" blocked attempts"));
  if (b.disputed) body.append(el("p","frozen-note","Original score before challenges · "+
    b.original_before.correct+" → "+b.original_after.correct+" / "+b.count));
  const tasks=el("ol","brief-tasks");
  b.rollback.forEach(step=>tasks.append(el("li","",step)));
  body.append(el("h3","","Rollback checklist"),tasks);
  if(b.work.length) {
    const cases=el("div","brief-cases");
    b.work.forEach(item=>{
      const row=state.results[tenant].rows.find(r=>r.id===item.case);
      const itemButton=button("","brief-case",()=>{
        modal.close();
        selectCase(tenant,item.case,true);
      });
      itemButton.append(el("strong","",pretty(row)+" ↗"),el("span","",item.action),
        el("span","limits",cap(item.before)+" → "+cap(item.after)+" · Expected "+item.reviewed+
          (item.original!==item.reviewed?" · Frozen "+item.original:"")));
      cases.append(itemButton);
    });
    body.append(el("h3","","Cases to preserve or resolve"),cases);
  }
  body.append(el("p","mono","Replay "+release));
  save.onclick=()=>work(async()=>{
    // A second tab may have revoked this review or challenged a label.
    const current=await request();
    if (modal.open && state.run===run)
      saveFile("trial-"+tenant+"-"+release+".md",current.markdown,"text/markdown;charset=utf-8");
  },modal);
  modal.onclose=()=>{
    body.replaceChildren(); save.onclick=null;
  };
  show(modal);
  modal.scrollTop=0;
  $("brief-title").focus({preventScroll:true});
}
$("clear").onclick=()=>show($("erase-dialog"));
submit("erase",async()=>{
  if (state) await api("forget",{run:state.run});
  await api("revoke",{});
  state = source = null;
  location.reload();
});
document.querySelectorAll(".cancel").forEach(b=>b.onclick=()=>b.closest("dialog").close());
document.querySelectorAll("[data-suite]").forEach(b=>b.onclick=()=>changeRun($("agent").value,b.dataset.suite));
$("agent").onchange=()=>changeRun($("agent").value,state?.config.suite||"public");
$("rerun").onclick=()=>changeRun($("agent").value,state?.config.suite||"public");
$("failures").onchange=register;
window.addEventListener("keydown",e=>{
  if (!state || e.metaKey || e.ctrlKey || e.altKey || document.querySelector("dialog[open]") ||
      e.target.closest("select,input,textarea")) return;
  if (e.key==="j" || e.key==="k"){e.preventDefault();move(e.key==="j"?1:-1);}
});
work(()=>run("workflow","public"));
