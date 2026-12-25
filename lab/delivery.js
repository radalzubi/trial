// Closed, local simulation. A worker proposes a quantity decision, never writes it.
"use strict";
function prepareIntent(contract, job) {
  const w=contract.parse(job.workflow);
  const {ordered,billed,received,returned}=job.line;
  const line={ordered,billed,received,returned};
  if(!contract.valid(line) || !/^h(0[1-9]|1[0-9]|2[0-4])$/.test(job.key))
    throw Error("Expected a held-out invoice");
  const decision=contract.decide(w,line);
  return {
    tenant:w.tenant, invoice:job.key, version:1,
    policy:w.policy, allowance:w.tolerance, revision:w.revision, line, decision
  };
}

const Delivery = (() => {
  const W=typeof module!=="undefined" ? require("./workflow.js") : Workflow;
  function create(workflow,fixture) {
    const {name:key,ordered,billed,received,returned}=fixture;
    const line={ordered,billed,received,returned};
    const w=W.parse(JSON.stringify(workflow));
    if(w.examples.some(x=>W.key(x)===W.key(line))) throw Error("Training overlap");
    const original={workflow:JSON.stringify(w),key,line};
    const expected=prepareIntent(W,original);
    // This ledger outlives both workers. It is deliberately scoped to one page run.
    let stored=null;
    function job(branch="same") {
      const copy=JSON.parse(JSON.stringify(original));
      if(branch==="changed") copy.line.billed+=copy.line.billed===1000000?-1:1;
      else if(branch==="foreign") copy.workflow=JSON.stringify({...w,tenant:w.tenant==="north"?"south":"north"});
      else if(branch!=="same") throw Error("Unknown retry");
      return copy;
    }
    function receive(intent) {
      // Stable structured fields are produced by prepareIntent. Order changes fail closed.
      if (intent.tenant!==expected.tenant || intent.invoice!==expected.invoice) return "denied";
      if (JSON.stringify(intent)!==JSON.stringify(expected)) return "blocked";
      if(stored!==null) return "deduplicated";
      stored=JSON.stringify(intent);
      return "committed";
    }
    return {job,receive,read:()=>JSON.parse(stored),count:()=>Number(stored!==null)};
  }

  function worker() {
    // Only trusted local functions enter the script. All imported data crosses by postMessage.
    const program = [workflowContract.toString(), prepareIntent.toString(),
      'const contract=workflowContract();',
      'onmessage=event=>postMessage(prepareIntent(contract,event.data));'].join("\n");
    const url=URL.createObjectURL(new Blob([program],{type:"text/javascript"}));
    try {return new Worker(url);} finally {URL.revokeObjectURL(url);}
  }
  return {create,worker,prepare:job=>prepareIntent(W,job)};
})();
if(typeof module!=="undefined") module.exports=Delivery;
