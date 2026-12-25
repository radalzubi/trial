"use strict";
const el = id=>document.getElementById(id);
const usd = n=>n.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0});
const symbols={fix:"+",regression:"−",error:"×",review:"?",same:"·"};
let checking=false, patched=false;
let rule, selected, generation=0, previous=null;
if (/\/trial\/(index\.html)?$/.test(location.pathname)) el("teach").href="../imprint/index.html";

function display() {
  el("report").hidden=true;
  el("diagnose").disabled=true;
  el("linkBox").hidden=true;
  for(const id of ["share","find","flip","other","nextCase","openWorker","inspectWorker","rollback"])
    el(id).disabled=true;
  el("undoRollback").hidden=!previous;
  el("advice").textContent=el("flipResult").textContent="";
  if (!rule) return;
  el("cohorts").replaceChildren();
  el("trace").replaceChildren();
  el("summary").textContent="";
  const costs={};
  for(const k of ["clear","hold","review"]) {
    if (!el(k).checkValidity()) {
      el("comparisonSettings").open=true;
      el("error").textContent="Enter whole dollar costs from 0 to 100,000.";
      return;
    }
    costs[k]=el(k).valueAsNumber;
  }
  el("error").textContent="";
  el("diagnose").disabled=false;
  if(checking) renderTest(costs);
  const chosen=el("policy").value;
  const guard=el("guard").checked;
  const scores=["north","south"].map(tenant=>({tenant,...Replay.compare(rule,fixtures,tenant,costs,chosen,guard)}));
  const summary=scores.map(s=>{
    const delta=s.cost-s.baseCost;
    return s.tenant.toUpperCase()+" "+(delta===0?"unchanged":usd(Math.abs(delta))+(delta>0?" more":" less"));
  }).join("  /  ");
  el("summary").textContent="Cost compared with checking the order alone · "+summary+(scores[0].excluded?". Skipped "+scores[0].excluded+" teaching examples.":"");
  for(const id of ["share","other","nextCase","openWorker","inspectWorker","rollback"])
    el(id).disabled=false;
  el("invoice").replaceChildren(...scores[0].rows.map(({x})=>new Option(x.name,x.name)));
  el("advice").textContent="Checking only the order gives "+scores.map(s=>
    (s.rows.length-s.before)+" "+s.tenant+" errors").join(" and ")+
    ".";
  const policy=chosen==="actual"?rule:{policy:chosen==="order"?"two_way":"three_way",tolerance:0};
  for(const s of scores) {
    const title=document.createElement("div");
    title.className="metrics";
    const scope=s.tenant===rule.tenant?"selected customer":"what if";
    title.innerHTML=`<strong>${s.tenant}</strong> <span>${scope}</span>
      <span>${s.correct}/${s.rows.length} correct (was ${s.before})</span>
      <span>${usd(s.cost)} (was ${usd(s.baseCost)})</span>
      <span>${s.fixes} fixed · ${s.regressions} worse · ${s.reviews} manual</span>
      <b class="${s.pass?"fix":"regression"}">${s.pass?"PASS":"BLOCK"}</b>`;
    const cells=document.createElement("div");
    cells.className="cells";
    cells.setAttribute("role","toolbar");
    cells.setAttribute("aria-label",s.tenant+" invoices");
    cells.setAttribute("aria-describedby","caseKeys");
    el("cohorts").append(title,cells);
    for (const r of s.rows) {
      const x=r.x;
      const b=document.createElement("button");
      b.className=r.change;
      b.textContent=symbols[r.change];
      const label=`${s.tenant} ${x.name} · ${r.change} · ${r.before} to ${r.after}`;
      b.title=label;b.setAttribute("aria-label",label);
      b.dataset.key=s.tenant+x.name;
      b.tabIndex=cells.childElementCount===0?0:-1;
      b.setAttribute("aria-pressed","false");
      b.onclick=()=>{
        selected=s.tenant+x.name;
        setTabStop(b);
        el("invoice").value=x.name;
        const next=s.rows[(s.rows.indexOf(r)+1)%s.rows.length].x.name;
        el("nextCase").textContent="Next invoice · "+next;
        el("nextCase").onclick=()=>chooseCase(s.tenant+next);
        Recovery.bind(rule,x);
        el("other").textContent="Compare "+(s.tenant==="north"?"South":"North")+" on "+x.name;
        el("openWorker").textContent="Test a crash on "+x.name+"";
        el("linkBox").hidden=true;
        el("flipResult").textContent="";
        const flip=Replay.opposite(policy,x);
        el("flip").disabled=!flip;
        el("flip").textContent=flip?"Try "+flip.billed+" billed":"Every positive bill fails";
        el("flip").onclick=()=>{
          const result=Workflow.decide(policy,flip);
          const abstain=guard&&result!==Workflow.decide({policy:"two_way",tolerance:0},flip);
          el("flipResult").textContent="The rule would "+result+
            (abstain?" before manual review":"")+". The score still uses the original bill.";
        };
        document.querySelectorAll(".cells button").forEach(c=>c.setAttribute("aria-pressed",String(c===b)));
        const net=x.received-x.returned;
        const limit=policy.policy==="two_way"?x.ordered:Math.min(x.ordered,net);
        const difference=x.north===x.south?"Both customers expect the same result.":
          "North checks cartons kept. South accepts early billing up to the order quantity.";
        el("trace").innerHTML=`<strong class="${r.change}">${label}</strong>
        <p class="trace">Order ${x.ordered} · Received ${x.received} − ${x.returned} returned = ${net} · Billed ${x.billed}</p>
        <p>Bill limit ${limit} + ${policy.tolerance} = ${limit+policy.tolerance}
        (${policy.policy==="two_way"?"order":"lower of order and net receipts"}).
        ${r.after==="review"?"Disagreement goes to a reviewer.":""}
        Expected <strong>${r.want}</strong>. Cost ${usd(r.cost)} instead of ${usd(r.baseCost)}.</p>
        <p>${difference} ${r.change==="regression"?"The new rule gets this bill wrong.":r.change==="fix"?"The new rule fixes this bill.":""}</p>
        <a href="https://github.com/radalzubi/trial/blob/b90f8fb0dc36d8b1ca718213b2f7e08e8da55b5a/holdout.json#L${2+9*fixtures.indexOf(x)}-L${9+9*fixtures.indexOf(x)}">Case ${x.name}</a> ·
        <a href="https://github.com/radalzubi/trial/blob/b90f8fb0dc36d8b1ca718213b2f7e08e8da55b5a/lab/replay.js#L6-L31">Scorer</a> ·
        <a href="https://github.com/radalzubi/trial/blob/b90f8fb0dc36d8b1ca718213b2f7e08e8da55b5a/test_lab.py#${r.change==="review"?"L64-L67":r.change==="regression"?"L61-L63":"L57-L61"}">Scoring tests</a>`;
      };
      cells.append(b);
      if (selected===s.tenant+x.name) b.click();
    }
  }
  const first=document.querySelector(".cells .regression");
  el("find").disabled=!first;
  el("find").textContent=first?"Find a new error":"No new errors";
  el("find").onclick=()=>{first.click(); first.focus();};
  if (!el("trace").textContent) document.querySelector(".cells .regression, .cells .fix, .cells .error, .cells .review")?.click();
  if (!el("trace").textContent) document.querySelector(".cells button")?.click();
}
function reject() {
  rule=null;Recovery.cancel();
  el("json").textContent=el("link").value="";
  el("panel").hidden=true;
  el("source").textContent="No rule loaded";
  el("error").textContent="Import blocked. Choose an Imprint rule file up to 4 KB. Its examples must match its rule.";
}
function apply(raw,origin,settings) {
  try {rule=Workflow.parse(raw);} catch {reject();return;}
  el("source").textContent=`${origin} · ${rule.tenant} revision ${rule.revision} · ${rule.policy==="two_way"?"order only":"net receipts"} +${rule.tolerance}`;
  previous=null;selected=null;Recovery.cancel();
  el("link").value="";
  el("reteach").removeAttribute("href");
  el("other").textContent="Compare the other customer";
  el("nextCase").textContent="Next invoice";
  el("openWorker").textContent="Test a worker crash";
  checking=false;patched=false;
  el("diagnose").textContent="Find the first failure";
  let resume=null;
  el("panel").hidden=false;
  el("policy").value="actual";el("guard").checked=false;
  if(settings) {
    const [mode,manual,key,...prices]=settings;
    if(prices.length===4) {
      const extra=prices.pop();
      if(!extra || ![null,"start","same","changed","foreign"].includes(extra.branch)
        || !(extra.previous===null || (Array.isArray(extra.previous) && extra.previous.length===2
          && ["actual","order","receipt"].includes(extra.previous[0]) && typeof extra.previous[1]==="boolean"))) return reject();
      if(extra.challenge!==undefined) {
        const v=extra.challenge;
        if(!Array.isArray(v)||v.length!==2||!["north","south"].includes(v[0])||typeof v[1]!=="boolean") return reject();
        checking=true;el("scope").value=v[0];patched=v[1];
      }
      resume=extra.branch;
      previous=extra.previous;
    }
    if(!["actual","order","receipt"].includes(mode)||typeof manual!=="boolean"
      ||typeof key!=="string"||!/^(north|south)h(0[1-9]|1[0-9]|2[0-4])$/.test(key)
      ||prices.length!==3||prices.some(n=>!Number.isInteger(n)||n<0||n>100000)) return reject();
    if(!fixtures.some(x=>x.name===key.slice(5) && !rule.examples.some(r=>Workflow.key(x)===Workflow.key(r)))) return reject();
    el("policy").value=mode;el("guard").checked=manual;selected=key;
    ["clear","hold","review"].forEach((k,i)=>el(k).value=prices[i]);
  }
  el("json").textContent=JSON.stringify(rule,null,2);
  display();
  if(resume) Recovery.replay(resume);
}
el("experiment").hidden=el("holdout").hidden=false;
function openLink() {
  if(["#reserveLedger","#experiment"].includes(location.hash)) {
    el("experiment").open=true;
    el("experiment").scrollIntoView();
  }
  generation++;
  if (!location.hash || ["#reserveLedger","#experiment"].includes(location.hash)) return apply(JSON.stringify(sample),"Sample");
  el("holdout").open=true;
  el("holdout").scrollIntoView({block:"start"});
  if(location.hash==="#holdout") return apply(JSON.stringify(sample),"Sample");
  if(location.hash.startsWith("#replay=")&&location.hash.length<=13000) {
    try {
      const [workflow,...settings]=JSON.parse(decodeURIComponent(location.hash.slice(8)));
      return apply(workflow,"Replay",settings);
    } catch {return reject();}
  }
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
el("policy").onchange=el("guard").onchange=()=>{previous=null;display();};
function setTabStop(button) {
  const previous=button.parentElement.querySelector('[tabindex="0"]');
  if(previous) previous.tabIndex=-1;
  button.tabIndex=0;
}
el("cohorts").onkeydown=event=>{
  const current=event.target;
  if(!current.matches(".cells button")||event.altKey||event.ctrlKey||event.metaKey) return;
  const row=current.parentElement;
  const others=[...el("cohorts").querySelectorAll(".cells")];
  const i=Array.from(row.children).indexOf(current);
  const next={
    ArrowRight:current.nextElementSibling||row.firstElementChild,
    ArrowLeft:current.previousElementSibling||row.lastElementChild,
    ArrowUp:others[0].children[i],
    ArrowDown:others[1].children[i],
    Home:row.firstElementChild,
    End:row.lastElementChild
  };
  if(!Object.hasOwn(next,event.key)) return;
  event.preventDefault();
  setTabStop(next[event.key]);
  next[event.key].focus();
};
function chooseCase(key) {
  const b=document.querySelector('[data-key="'+key+'"]');
  if(b) b.click();
}
el("invoice").onchange=()=>chooseCase(selected.slice(0,5)+el("invoice").value);
el("other").onclick=()=>chooseCase((selected.startsWith("north")?"south":"north")+selected.slice(5));
el("openWorker").onclick=el("inspectWorker").onclick=Recovery.focus;
el("saveRule").onclick=()=>{
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(rule)],{type:"application/json"}));
  link.download="workflow.v2.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
for(const k of ["clear","hold","review"]) el(k).oninput=display;
el("undoRollback").onclick=()=>{
  if(!previous) return;
  el("policy").value=previous[0];el("guard").checked=previous[1];previous=null;
  display();
  el("summary").textContent+=" · Prior comparison restored";
  el("rollback").focus();
};
el("rollback").onclick=()=>{
  if(!previous) previous=[el("policy").value,el("guard").checked];
  el("policy").value="order";el("guard").checked=false;display();
  el("summary").textContent+=" · Simulation rolled back";
};
el("share").onclick=()=>{
  const state=[JSON.stringify(rule),el("policy").value,el("guard").checked,selected,
    ...["clear","hold","review"].map(k=>el(k).valueAsNumber),{branch:Recovery.branch(),previous,challenge:checking?[el("scope").value,patched]:undefined}];
  el("link").value=location.href.split("#")[0]+"#replay="+encodeURIComponent(JSON.stringify(state));
  el("linkBox").hidden=false;el("link").select();
};
function probe(received,billed) {
  const r=Replay.bounds(received,billed);
  el("limits").textContent=`${billed} billed · +4 permits ${r.fixed}, so ${r.byUnits}. 5% permits ${r.percent}, so ${r.byRate}. `+
    (r.byUnits===r.byRate?"Both rules agree on this delivery. Try the smaller one.":"The fixed allowance accepts one carton too many.");
}
el("large").onclick=()=>probe(80,84);
el("small").onclick=()=>probe(40,43);
probe(80,84);
let eventIndex=3;
el("next").onclick=()=>{
  const event=crashTrace[eventIndex++];
  el("log").textContent=event.id+" · "+event.detail;
  if(eventIndex===crashTrace.length) eventIndex=3;
  el("next").textContent=["Replay crash","Lose the reply","Restart worker","Retry same key"][eventIndex-3];
};
el("isolate").onclick=()=>{
  el("log").textContent=isolatedRetry+" Recorded in the separate nine-case replay. All nine decisions remained in place. Public policy comparisons grant no customer access.";
};
window.addEventListener("hashchange",openLink);
openLink();

function renderTest(costs) {
  const scope=el("scope").value;
  const r=Challenge.run(rule,fixtures,costs,scope);
  const {witness,baseline,untouched,count,fixed,conflicts}=r;
  const tested=patched&&!!witness;
  const imported=scope===rule.tenant;
  el("diagnose").textContent="Close failure test";
  el("specificity").textContent="Your examples · "+Specificity.explain(rule);
  el("report").hidden=false;
  el("scopeNote").textContent=(imported?"Imported customer":
    (baseline[rule.tenant].failed.length?"Other customer":rule.tenant+" passes · trying the other customer"))+
    " · "+count+" bills · "+r.excluded+" teaching bills skipped";
  el("watch").hidden=el("recheck").hidden=!witness;
  const lesson=tested&&imported?lessonLink(rule):null;
  el("returnLesson").hidden=!lesson;
  if(lesson) el("reteach").href=lesson;
  else el("reteach").removeAttribute("href");
  const basis=r.candidate.policy==="three_way"?"order and net receipts":"order alone";
  el("failure").textContent=witness?"First failure · "+scope+" / "+witness.x.name+
    (tested?" · "+witness.actual+" changed to "+witness.after:""):"No failures for "+scope+" on these bills";
  let reason="Try the other customer. These results cover the sample bills only.";
  if(witness) {
    const {x,actual,expected}=witness;
    const net=x.received-x.returned;
    const cap=(rule.policy==="two_way"?x.ordered:Math.min(x.ordered,net))+rule.tolerance;
    const allowed=scope==="north"?Math.min(x.ordered,net):x.ordered;
    reason=x.ordered+" ordered · "+x.received+" arrived − "+x.returned+" returned = "+net+" kept. "+
      x.billed+" billed. Your limit is "+cap+", so "+actual+". "+scope+" checks "+basis+
      " with no extra cartons. Limit "+allowed+", so "+expected+". "+
      (actual==="hold"?"The supplier waits on a valid bill.":"The buyer would approve too many cartons.")+
      " Penalty "+usd(costs[actual])+".";
    el("recheck").textContent=tested?"Undo change":"Recheck "+scope+" with "+basis+" and no extras";
    el("watch").onclick=()=>{
      chooseCase(scope+x.name);
      el("trace").scrollIntoView({block:"center"});
      el("flip").focus({preventScroll:true});
    };
  }
  el("reason").textContent=reason;
  el("repairRows").replaceChildren();
  for(const tenant of [scope,untouched]) {
    const row=document.createElement("div");
    const metrics=s=>s.failed.length+"/"+count+" wrong · "+usd(s.cost);
    row.textContent=tenant.toUpperCase()+"   "+metrics(baseline[tenant]);
    if(tested && tenant===scope) {
      row.textContent+=". After the change, "+metrics(fixed);
      row.className="tested";
    } else if(tested) row.textContent+=" · unchanged";
    el("repairRows").append(row);
  }
  el("delta").textContent=!tested?"Rechecking changes just this customer’s rule for this test.":
    r.fixes.length+" fixed · "+r.regressions.length+" new errors · "+
    (fixed.failed.length?"Still blocked. ":"All tested bills match for "+scope+". ")+
    (conflicts.length?"Conflicts with teaching answer "+conflicts.map(i=>"#"+i).join(", ")+
      ". Revisit those answers in Imprint before changing the rule.":imported?"All teaching answers retained.":"Your rule file still belongs to "+rule.tenant+".");
}
el("diagnose").onclick=()=>{
  checking=!checking;patched=false;
  if(checking) el("scope").value=Challenge.firstScope(rule,fixtures,{clear:0,hold:0});
  else el("diagnose").textContent="Find the first failure";
  display();
};
el("scope").onchange=()=>{patched=false;display();};
el("recheck").onclick=()=>{patched=!patched;display();};


// An external file can describe arbitrary orders. Only round-trip an unambiguous
// 96-carton lesson that Imprint can reopen without changing any teaching row.
function lessonLink(w) {
  const rows=w.examples;
  if(rows.length<2 || rows.some(x=>x.ordered!==96 || x.received===null ||
    x.received>96 || x.returned===null || x.billed>117)) return null;
  const other={...w,policy:w.policy==="two_way"?"three_way":"two_way"};
  if(rows.every(x=>Workflow.decide(other,x)===x.decision)) return null;
  const {ordered,billed,received,returned}=rows.at(-1);
  const draft={ordered,billed,received,returned};
  const state={tenant:w.tenant,t:w.tolerance,revision:w.revision,rows,draft,editing:-1,
    paused:false,probe:{x:draft,price:25},recheck:true};
  return el("teach").href+"#lesson="+encodeURIComponent(JSON.stringify(state));
}
