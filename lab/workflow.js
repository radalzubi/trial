// Browser equivalent of contract.py for workflow.v2. Shared verbatim with Trial.
"use strict";
function workflowContract() {
  const fields = ["ordered", "billed", "received", "returned"];
  const envelope = {
    schema:"workflow.v2", preconditions:["quantity.v1","single_line","same_unit","matched_price"],
    permissions:["line.read","quantity.record"], effects:["quantity.decision.v1"]
  };
  const integer = (x, min=0, max=1000000) => Number.isInteger(x) && x >= min && x <= max;
  const valid = x => integer(x.ordered,1) && integer(x.billed,1)
    && (x.received === null || integer(x.received))
    && (x.returned === null || integer(x.returned))
    && (x.returned === null || x.received === null || x.returned <= x.received);
  const key = x => fields.map(f => String(x[f])).join("/");
  function decide(w,x) {
    if (!valid(x) || x.received === null || x.returned === null || !integer(w.tolerance,0,20)
      || x.billed > x.ordered + w.tolerance) return "hold";
    if (w.policy === "two_way") return "clear";
    return w.policy === "three_way" && x.billed <= x.received - x.returned + w.tolerance ? "clear" : "hold";
  }
  function check(ok, msg) { if (!ok) throw Error(msg); }
  function exact(x,keys) {
    return !!x && typeof x === "object" && !Array.isArray(x)
      && Object.keys(x).length === keys.length && keys.every(k => Object.hasOwn(x,k));
  }
  function parse(raw) {
    check(typeof raw === "string" && raw.length <= 4096 && new TextEncoder().encode(raw).length <= 4096,
      "Use a workflow of at most 4 KiB.");
    // Compare all JSON member delimiters to surviving object keys, including escaped names.
    const tokens = raw.replace(/"(?:[^"\\]|\\.)*"/g,"");
    check(!/[.eE]/.test(tokens.replace(/true|false/g,"")), "Whole quantities only.");
    let n = 0;
    const w = JSON.parse(raw, (_,v) => {
      if (v && typeof v === "object" && !Array.isArray(v)) n += Object.keys(v).length;
      return v;
    });
    check(n === tokens.split(":").length - 1,"Duplicate key.");
    check(exact(w,[...Object.keys(envelope),"revision","tenant","policy","tolerance","examples"])
      && Object.keys(envelope).every(k => JSON.stringify(w[k]) === JSON.stringify(envelope[k])),
      "Expected workflow.v2 with only the standard quantity permissions and effect.");
    check(["north","south"].includes(w.tenant) && ["two_way","three_way"].includes(w.policy)
      && integer(w.tolerance,0,20) && integer(w.revision,1),"Check tenant, rule, allowance or revision.");
    check(Array.isArray(w.examples) && integer(w.examples.length,1,12),"Supply 1–12 examples.");
    const seen = new Set();
    for (const x of w.examples) {
      check(exact(x,[...fields,"decision"]) && valid(x)
        && x.decision === decide(w,x) && !seen.has(key(x)), "Invalid, contradictory or duplicate example.");
      seen.add(key(x));
    }
    return w;
  }
  function create(tenant, policy, tolerance, examples) {
    return parse(JSON.stringify({...envelope, revision:1, tenant, policy, tolerance, examples}));
  }
  return {parse,create,decide,key,valid};
}
const Workflow = workflowContract();
if (typeof module !== "undefined") module.exports = Workflow;
