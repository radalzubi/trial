// Shared by Imprint and Trial. Check which other workflow.v2 rules the examples
// still permit. Suggested probes never become evidence without a user decision.
"use strict";
const Specificity=(()=>{
  const W=typeof module!=="undefined"?require("./workflow.js"):Workflow;
  const policies=["two_way","three_way"].flatMap(policy=>
    Array.from({length:21},(_,tolerance)=>({policy,tolerance})));
  // Each bit denotes one policy and allowance. JS bitwise numbers stop at 32.
  const bit=i=>1n<<BigInt(i);
  const all=bit(policies.length)-1n;
  function accepts(line){
    let mask=0n;
    for(const [i,p] of policies.entries()) if(W.decide(p,line)==="clear") mask|=bit(i);
    return mask;
  }
  const fits=x=>x.decision==="clear"?accepts(x):all^accepts(x);
  const intersection=masks=>masks.reduce((a,b)=>a&b,all);

  // Among conflicting answers, minimize the number of rows, breaking ties
  // by their order in the lesson. At most 12 answers can be present.
  function conflict(rows){
    const masks=rows.map(fits);
    if(intersection(masks)) return [];
    function find(start,remaining,live){
      if(!remaining) return live?null:[];
      for(let i=start;i<=rows.length-remaining;i++){
        const rest=find(i+1,remaining-1,live&masks[i]);
        if(rest) return [i,...rest];
      }
      return null;
    }
    for(let n=1;n<=rows.length;n++){
      const witness=find(0,n,all);
      if(witness) return witness;
    }
  }

  // Every complete line reduces to the minimum passing allowance for each
  // family, clamped to 0..21. A missing count distinguishes no candidates.
  let questions;
  function probes(){
    if(questions)return questions;
    questions=[];
    for(let receipt=0;receipt<=21;receipt++) for(let order=0;order<=receipt;order++){
      const line={ordered:96,billed:96+order,received:96+order-receipt,returned:0};
      questions.push({line,clear:accepts(line)});
    }
    return questions;
  }

  function identify(workflow){
    const rule=W.parse(JSON.stringify(workflow));
    const live=intersection(rule.examples.map(fits));
    const target=bit(policies.findIndex(p=>p.policy===rule.policy&&p.tolerance===rule.tolerance));
    const others=live^target;
    const count=policies.filter((_,i)=>live&bit(i)).length;
    const result=witnesses=>({count,witnesses,space:rule.examples.length+witnesses.length<=12});
    if(!others)return result([]);
    const choices=[];
    for(const {line,clear} of probes()){
      const passes=Boolean(target&clear);
      const rivals=others&(passes?clear:all^clear);
      const x={...line,decision:passes?"clear":"hold"};
      if(!rivals)return result([x]);
      if(rivals!==others) choices.push({x,rivals});
    }
    // Two examples suffice even from scratch. The constructive bounds and
    // independent single-question impossibility check are in LAB.md.
    for(let i=0;i<choices.length;i++) for(let j=i+1;j<choices.length;j++){
      if(!(choices[i].rivals&choices[j].rivals)) return result([choices[i].x,choices[j].x]);
    }
    throw Error("Incomplete probe domain");
  }

  function explain(rule){
    const {count,witnesses,space}=identify(rule);
    if(!witnesses.length) return "Your answers identify this rule alone.";
    const lines=witnesses.map(x=>x.received+" received, "+x.billed+" billed would "+x.decision);
    return count+" of 42 rules still fit. For 96 ordered with no returns, try " + lines.length + (lines.length===1?" more bill. ":" more bills. ")+
      lines.join(" and ")+". These predictions do not change your answers."+
      (space?"":" The full check would exceed 12 answers.");
  }
  return {identify,conflict,explain};
})();
if(typeof module!=="undefined") module.exports=Specificity;
