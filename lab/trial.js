"use strict";
const el = id=>document.getElementById(id);
const usd = n=>n.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0});
const symbols={fix:"+",regression:"−",error:"×",review:"?",same:"·"};
let rule, selected, generation=0;

function display() {
  if (!rule) return;
  el("cohorts").replaceChildren();
  el("trace").replaceChildren();
  el("summary").textContent="";
  const costs={};
  for(const k of ["clear","hold","review"]) {
    if (!el(k).checkValidity()) {
      el("error").textContent="Enter whole dollar costs from 0 to 100,000.";
      return;
    }
    costs[k]=el(k).valueAsNumber;
  }
  el("error").textContent="";
  const chosen=el("policy").value;
  const guard=el("guard").checked;
  const scores=["north","south"].map(tenant=>({tenant,...Replay.compare(rule,fixtures,tenant,costs,chosen,guard)}));
  const summary=scores.map(s=>{
    const delta=s.cost-s.baseCost;
    return s.tenant.toUpperCase()+" "+(delta===0?"unchanged":usd(Math.abs(delta))+(delta>0?" more":" less"));
  }).join("  /  ");
  el("summary").textContent=summary+" per cohort vs baseline · "+scores[0].excluded+" teaching matches excluded";
  const policy=chosen==="actual"?rule:{policy:chosen==="order"?"two_way":"three_way",tolerance:0};
  for(const s of scores) {
    const title=document.createElement("div");
    title.className="metrics";
    const scope=s.tenant===rule.tenant?"in scope":"hypothetical";
    title.innerHTML=`<strong>${s.tenant}</strong> <span>${scope}</span>
      <span>${s.before} → ${s.correct}/${s.rows.length} correct</span>
      <span>${usd(s.baseCost)} → ${usd(s.cost)}</span>
      <span>${s.fixes} fixed · ${s.regressions} worse · ${s.reviews} manual</span>
      <b class="${s.pass?"fix":"regression"}">${s.pass?"PASS":"BLOCK"}</b>`;
    const cells=document.createElement("div");
    cells.className="cells";
    el("cohorts").append(title,cells);
    for (const r of s.rows) {
      const x=r.x;
      const b=document.createElement("button");
      b.className=r.change;
      b.textContent=symbols[r.change];
      const label=`${s.tenant} ${x.name} · ${r.change} · ${r.before} to ${r.after}`;
      b.title=label;b.setAttribute("aria-label",label);
      b.setAttribute("aria-pressed","false");
      b.onclick=()=>{
        selected=s.tenant+x.name;
        document.querySelectorAll(".cells button").forEach(c=>c.setAttribute("aria-pressed",String(c===b)));
        const net=x.received-x.returned;
        const limit=policy.policy==="two_way"?x.ordered:Math.min(x.ordered,net);
        el("trace").innerHTML=`<strong class="${r.change}">${label}</strong>
        <p class="trace">Order ${x.ordered} · Received ${x.received} − ${x.returned} returned = ${net} · Billed ${x.billed}</p>
        <p>Candidate limit ${limit} + ${policy.tolerance} = ${limit+policy.tolerance}
        (${policy.policy==="two_way"?"order":"lower of order and net receipts"}).
        ${r.after==="review"?"Disagreement goes to a reviewer.":""}
        Expected <strong>${r.want}</strong>. Cost ${usd(r.baseCost)} → ${usd(r.cost)}.</p>`;
      };
      cells.append(b);
      if (selected===s.tenant+x.name) b.click();
    }
  }
  if (!el("trace").textContent) document.querySelector(".cells .regression, .cells .fix, .cells .error, .cells .review")?.click();
  if (!el("trace").textContent) document.querySelector(".cells button")?.click();
}
function reject() {
  rule=null;
  el("panel").hidden=true;
  el("source").textContent="No active workflow";
  el("error").textContent="Import blocked. Supply a valid UTF-8 workflow.v2 file (≤4 KiB) with consistent examples.";
}
function apply(raw,origin) {
  try {rule=Workflow.parse(raw);} catch {reject();return;}
  el("source").textContent=`${origin} · ${rule.tenant} r${rule.revision} · ${rule.policy==="two_way"?"order only":"net receipts"} +${rule.tolerance}`;
  selected=null;
  el("panel").hidden=false;
  el("policy").value="actual";el("guard").checked=false;
  el("json").textContent=JSON.stringify(rule,null,2);
  display();
}
function openLink() {
  generation++;
  if (!location.hash) return apply(JSON.stringify(sample),"Sample");
  if(!location.hash.startsWith("#workflow=")||location.hash.length>12300) return reject();
  let raw;
  try {raw=decodeURIComponent(location.hash.slice(10));} catch {return reject();}
  apply(raw,"Imprint link");
}
el("file").onchange=async()=>{
  const file=el("file").files[0];
  if (!file) return;
  const id=++generation;
  el("file").value="";
  if(file.size>4096) return reject();
  let raw;
  try {raw=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());}
  catch {if(id===generation) reject();return;}
  if(id===generation) apply(raw,"File");
};
el("sample").onclick=()=>{generation++;apply(JSON.stringify(sample),"Sample");};
el("policy").onchange=el("guard").onchange=display;
for(const k of ["clear","hold","review"]) el(k).oninput=display;
el("rollback").onclick=()=>{
  el("policy").value="order";el("guard").checked=false;display();
  el("summary").textContent+=" · Simulation rolled back";
};
window.addEventListener("hashchange",openLink);
openLink();
