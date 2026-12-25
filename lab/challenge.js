// A proposed customer-specific override is fixed by the written acceptance criteria.
// Do not fit on the answer key or change which rows count after a repair.
"use strict";
const Challenge=(()=>{
  const W=typeof module!=="undefined"?require("./workflow"):Workflow;
  const standard=tenant=>({policy:tenant==="north"?"three_way":"two_way",tolerance:0});
  function run(rule,data,costs,scope=rule.tenant) {
    const other=rule.tenant==="north"?"south":"north";
    if(![rule.tenant,other].includes(scope)) throw Error("Unknown scope");
    const seen=new Set(rule.examples.map(W.key));
    const eligible=data.filter(x=>!seen.has(W.key(x)));
    function check(tenant,policy) {
      let cost=0;
      const failed=[];
      for(const x of eligible) {
        const decision=W.decide(policy,x);
        if(decision!==x[tenant]) {
          failed.push(x);
          cost+=costs[decision];
        }
      }
      return {cost,failed};
    }
    const baseline={};
    for(const tenant of [rule.tenant,other]) baseline[tenant]=check(tenant,rule);
    const candidate=standard(scope);
    const fixed=check(scope,candidate);
    const conflicts=[];
    if(scope===rule.tenant) rule.examples.forEach((x,i)=>{
      if(W.decide(candidate,x)!==x.decision) conflicts.push(i+1);
    });
    const first=baseline[scope].failed[0];
    const witness=first?{
      x:first,actual:W.decide(rule,first),expected:first[scope],after:W.decide(candidate,first)
    }:null;
    // No automatic changes to the other customer, even if that would improve totals.
    const untouched=scope===rule.tenant?other:rule.tenant;
    const mistakes=baseline[scope].failed;
    const regressions=fixed.failed.filter(x=>!mistakes.includes(x));
    const fixes=mistakes.filter(x=>!fixed.failed.includes(x));
    return {scope,untouched,baseline,fixed,conflicts,candidate,witness,
      count:eligible.length,excluded:data.length-eligible.length,fixes,regressions};
  }
  function firstScope(rule,data,costs) {
    const r=run(rule,data,costs);
    return !r.witness && r.baseline[r.untouched].failed.length?r.untouched:rule.tenant;
  }
  return {run,firstScope};
})();
if(typeof module!=="undefined") module.exports=Challenge;
