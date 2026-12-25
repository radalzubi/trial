// Optional cross-repository check. Keep Imprint beside Trial, as for lab_check.py.
const assert=require("node:assert/strict");
const teacher=require("../imprint/lab/workflow");
const lesson=require("../imprint/lab/lesson");
const receiver=require("./lab/workflow");
const delivery=require("./lab/delivery");
const replay=require("./lab/replay");
const fixtures=require("./holdout.json");
const identify=require("../imprint/lab/specificity").identify;
const transferred=require("./lab/specificity").identify;
const costs={clear:37,hold:19,review:2};
let policies=0,decisions=0,attempts=0;

for(const tenant of ["north","south"]) for(const policy of ["two_way","three_way"]) {
  for(let tolerance=0;tolerance<=20;tolerance++){
    const examples=[{...lesson.box(32,32),decision:"clear"},
      {...lesson.box(95-tolerance,96),decision:policy==="three_way"?"hold":"clear"}];
    const fit=lesson.decision(examples,tolerance);
    assert.ok(fit.ready && fit.selected[0].policy===policy);
    const original=teacher.create(tenant,policy,tolerance,examples);
    const rule=receiver.parse(decodeURIComponent(encodeURIComponent(JSON.stringify(original))));
    assert.deepEqual(rule,original);
    assert.deepEqual(receiver.parse(JSON.stringify(original,null,2)),original);
    assert.deepEqual(transferred(rule),identify(original));
    const revised=require("../imprint/lab/sweep").repair(original,tenant).next;
    assert.deepEqual(transferred(receiver.parse(JSON.stringify(revised))),identify(revised));
    policies++;

    for(const cohort of ["north","south"]) for(const guard of [true,false]){
      const {rows}=replay.compare(rule,fixtures,cohort,costs,"actual",guard);
      assert.equal(rows.length,24);
      for(const {x,after,cost} of rows){
        // Check the inequalities directly, without calling the decision engine.
        const orderGap=x.billed-x.ordered;
        const receiptGap=x.billed+x.returned-x.received;
        const hold=orderGap>tolerance || (policy==="three_way" && receiptGap>tolerance);
        const review=guard && hold!==(orderGap>0);
        const expected=orderGap>0 || (cohort==="north" && receiptGap>0)?"hold":"clear";
        const predicted=review?"review":hold?"hold":"clear";
        assert.equal(after,predicted);
        assert.equal(cost,predicted===expected?0:costs[predicted]);
        decisions++;
      }
    }
    for(const line of fixtures){
      const ledger=delivery.create(rule,line);
      for(const [branch,status] of [
        ["foreign","denied"],["changed","blocked"],["same","committed"],
        ["foreign","denied"],["changed","blocked"],["same","deduplicated"]]){
        const intent=delivery.prepare(ledger.job(branch));
        assert.equal(ledger.receive(intent),status);
        attempts++;
      }
      assert.equal(ledger.count(),1);
      assert.equal(ledger.read().tenant,tenant);
    }
  }
}
console.log({policies,decisions,attempts});
