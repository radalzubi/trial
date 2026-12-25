"use strict";
const Replay = (() => {
  const contract = typeof module !== "undefined" ? require("./workflow.js") : Workflow;
  const baseline = {policy:"two_way",tolerance:0};
  const receipt = {policy:"three_way",tolerance:0};
  function compare(w, data, tenant, costs, challenger="actual", guard=false) {
    if (![costs.clear,costs.hold,costs.review].every(n=>Number.isInteger(n)&&n>=0&&n<=100000))
      throw Error("Enter whole dollar costs from 0 to 100,000.");
    if (!["north","south"].includes(tenant)) throw Error("Unknown cohort");
    const policies={actual:w, order:baseline, receipt};
    if (!Object.hasOwn(policies,challenger)) throw Error("Unknown policy");
    const policy=policies[challenger];
    const training = new Set(w.examples.map(contract.key));
    const rows = data.filter(x=>!training.has(contract.key(x))).map(x=>{
      const before = contract.decide(baseline,x);
      const raw = contract.decide(policy,x);
      const missing = !contract.valid(x)||x.received===null||x.returned===null;
      const after = guard && (missing || raw!==before) ? "review" : raw;
      const want = x[tenant];
      const cost = decision => decision===want ? 0 : costs[decision];
      const change = after==="review"?"review":before===after?(before===want?"same":"error"):
        before===want?"regression":"fix";
      return {x,before,after,want,change,baseCost:cost(before),cost:cost(after)};
    });
    const total = fn => rows.reduce((n,r)=>n+Number(fn(r)),0);
    const correct = total(r=>r.want===r.after);
    return {rows,excluded:data.length-rows.length,correct,pass:!!rows.length&&correct===rows.length,
      before:total(r=>r.before===r.want),baseCost:total(r=>r.baseCost),cost:total(r=>r.cost),
      reviews:total(r=>r.change==="review"), regressions:total(r=>r.change==="regression"),
      fixes:total(r=>r.change==="fix")};
  }
  function bounds(received,billed) {
    const fixed=received+4, percent=Math.floor(received*105/100);
    return {fixed,percent,byUnits:billed<=fixed?"clear":"hold",byRate:billed<=percent?"clear":"hold"};
  }
  function opposite(policy,x) {
    if(!contract.valid(x)||x.received===null||x.returned===null) return null;
    const limit=(policy.policy==="two_way"?x.ordered:Math.min(x.ordered,x.received-x.returned))+policy.tolerance;
    const bill=x.billed>limit?limit:limit+1;
    if(bill<1||bill>1000000) return null;
    return {...x,billed:bill};
  }
  return {compare,bounds,opposite};
})();
if (typeof module !== "undefined") module.exports=Replay;
