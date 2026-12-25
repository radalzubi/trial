"use strict";
// The worker can only propose. It never receives labels or a reference to the ledger.
const Recovery = (() => {
  const node=id=>document.getElementById(id);
  const write=(id,s)=>{node(id).textContent=s;};
  const ledger=node("ledger");
  let journal, fixture, imported, task, generation=0, attempt=0, mode, lastIntent, branch;
  let queued=null;
  const changes=["same","changed","foreign"];
  const controls=["kill","retrySame","retryChanged","retryForeign"];
  function stop() {
    generation++;
    if(task) {
      clearTimeout(task.timer);
      task.worker?.terminate();
      task=null;
    }
  }
  function controlsFor(phase) {
    const waiting=phase==="sending";
    const fault=journal.count()===1;
    ledger.dataset.phase=phase;
    node("kill").disabled=waiting||fault;
    for(const id of controls.slice(1)) node(id).disabled=waiting||!fault;
    write("writeCount",fault?"1 write":"0 writes");
    write("recordState",fault?journal.read().decision.toUpperCase():"Empty");
    write("workerLabel",attempt?"Worker "+attempt:"Worker");
    write("workerState",({idle:"Ready",sending:"Checking",lost:"Stopped",blocked:"Blocked",
      denied:"Denied",deduplicated:"Recovered",error:"Error"})[phase]);
    node("linkBox").hidden=true;
    node("receipt").hidden=!fault;
  }
  function event(text) {
    const log=node("eventLog");
    const row=document.createElement("li");
    row.textContent=text;
    log.append(row);
    if(log.children.length>5) log.children[2].remove();
  }
  function describe(intent) {
    const {ordered,billed,received,returned}=intent.line;
    const cap=(intent.policy==="three_way"?Math.min(ordered,received-returned):ordered)+intent.allowance;
    return billed+" billed "+(billed>cap?">":"≤")+" "+cap+" permitted → "+intent.decision.toUpperCase();
  }
  function fields() {
    write("execution",mode+" The ledger is in page memory. It survives worker termination and clears on reset or reload. The browser compares all intent fields directly. SQLite compares stored fingerprints.");
    write("effects",JSON.stringify({lastAttempt:lastIntent,stored:journal.read()},null,2));
  }
  function reset() {
    stop();
    journal=Delivery.create(imported,fixture);
    mode="The browser starts a local Web Worker if available.";
    attempt=0;branch=null;queued=null;
    lastIntent=Delivery.prepare(journal.job());
    node("eventLog").replaceChildren();
    write("intentLabel",imported.tenant);
    write("sourceState",fixture.name+" · r"+imported.revision);
    write("workerCase",`Supplied rule · ${imported.policy==="two_way"?"order only":"net receipts"} +${imported.tolerance} · ${describe(lastIntent)}.`);
    write("outcome","Stop the worker after it saves the quantity decision but before it receives confirmation. Can a retry overwrite the first result?");
    write("command","python3 -B -S replay_worker.py workflow.v2.json --case "+fixture.name);
    controlsFor("idle");fields();
  }
  function bind(rule,x) {
    // Public cohort labels can be compared, but recovery always uses the file's tenant.
    if(rule===imported && fixture===x) return;
    imported=rule;fixture=x;reset();
    ledger.hidden=false;
  }
  function finish(kind,intent) {
    const verdict=journal.receive(intent);
    stop();
    lastIntent=intent;
    const record=journal.read();
    if(!record || (kind==="start" && verdict!=="committed")) {
      controlsFor("error");
      write("outcome","The intent did not match the queued invoice. Reset the run.");
      return;
    }
    branch=kind;
    const key=record.tenant+"/"+record.invoice;
    let title,why;
    if(verdict==="committed") {
      title="Confirmation lost · The first decision survived.";
      why="Retry the original request or alter one field under the same invoice key.";
      event("Committed "+record.decision.toUpperCase()+" once under "+key+".");
      event("Stopped worker 1 before confirmation. The ledger remains readable.");
      controlsFor("lost");
    } else {
      if(verdict==="deduplicated") {
        title="Recovered · The worker read the existing decision. No second write.";
        why="Customer, invoice, revision, rule, observed quantities and decision matched.";
      } else if(verdict==="blocked") {
        title="Blocked · Same key, different bill.";
        why=`Billed ${record.line.billed} → ${intent.line.billed}. ${describe(intent)}. A changed payload requires review even if the result is unchanged.`;
      } else {
        title="Denied · This invoice belongs to "+record.tenant+".";
        why=intent.tenant+" cannot retry "+key+". The file's scope remains "+imported.tenant+".";
      }
      event("Attempt "+attempt+" · "+title);
      controlsFor(verdict);
    }
    write("outcome",title);
    write("difference",why);
    fields();
    if(queued && verdict==="committed") {
      const next=queued;
      queued=null;
      run(next);
    }
  }
  function run(kind) {
    if(!journal || task || (kind==="start")!==(journal.count()===0)) return;
    const job=journal.job(kind==="start"?"same":kind);
    const from=document.activeElement;
    function complete(intent) {
      finish(kind,intent);
      // Disabled pending controls lose focus. Do not steal it back after navigation.
      if(controls.includes(from?.id) && document.activeElement===document.body) {
        node(kind==="start"?"retrySame":from.id).focus({preventScroll:true});
      }
    }
    stop();
    const id=generation;
    attempt++;
    controlsFor("sending");
    write("outcome","Evaluating the supplied workflow in an isolated attempt…");
    function local() {
      if(id!==generation) return;
      mode="Worker unavailable. This is an in-thread simulation of worker loss.";
      task?.worker?.terminate();
      if(task) clearTimeout(task.timer);
      complete(Delivery.prepare(job));
      write("outcome",node("outcome").textContent+" (Simulated worker)");
    }
    try {
      const worker=Delivery.worker();
      task={worker,timer:setTimeout(local,3000)};
      worker.onerror=e=>{e.preventDefault();local();};
      worker.onmessage=({data})=>{
        if(id!==generation) return;
        mode="Live Web Worker terminated after the page received its proposal.";
        // Commit on the page and terminate the proposing worker without an acknowledgement.
        complete(data);
      };
      worker.postMessage(job);
    } catch { local(); }
  }
  node("kill").onclick=()=>run("start");
  changes.forEach((kind,i)=>node(controls[i+1]).onclick=()=>run(kind));
  node("clearWorker").onclick=reset;
  function focus() {
    ledger.scrollIntoView({block:"start"});
    node(journal.count()?"retrySame":"kill").focus({preventScroll:true});
  }
  function replay(kind) {
    if(!journal || !["start",...changes].includes(kind)) return;
    queued=kind==="start"?null:kind;
    run("start");
  }
  function cancel() {
    // An invalid cost can postpone binding the new invoice. The prior
    // customer's worker and its controls must disappear before that happens.
    stop();
    imported=fixture=journal=branch=queued=lastIntent=null;
    ledger.hidden=true;
    ledger.dataset.phase="idle";
    node("invoice").replaceChildren();
    for(const id of ["effects","eventLog","difference","intentLabel","sourceState",
      "workerCase","recordState","command","writeCount","outcome"]) write(id,"");
  }
  return {bind,focus,cancel,replay,branch:()=>branch};
})();
