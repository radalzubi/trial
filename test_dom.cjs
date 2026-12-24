/* Optional DOM integration test. Uses real Trial dispatch via a private pipe. */
"use strict";
const {JSDOM} = require("jsdom");
const fs = require("node:fs"), vm = require("node:vm");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const {setTimeout: sleep} = require("node:timers/promises");
const assert = require("node:assert/strict");
const py = spawn("python3",["-B","-u","-c",`
import json, sys
from app import dispatch
for line in sys.stdin:
    path, data = json.loads(line)
    try:
        print(json.dumps([200,dispatch(path,data,"trial-test")]))
    except PermissionError:
        print(json.dumps([403,{}]))
    except ValueError as exc:
        print(json.dumps([400,dict(error=str(exc))]))
from app import _remove
_remove("trial-test")
`],{cwd:__dirname,stdio:["pipe","pipe","inherit"]});
const res = createInterface({input:py.stdout})[Symbol.asyncIterator]();
const dom = new JSDOM(fs.readFileSync(__dirname+"/web/index.html","utf8"),
  {runScripts:"outside-only",url:"http://127.0.0.1:8715/"});
const w=dom.window, $=s=>w.document.querySelector(s), body=s=>$(s).textContent;
let download,requests=0;
w.matchMedia=()=>({matches:false});
w.confirm=()=>true;
w.TextDecoder=TextDecoder;
w.Blob=Blob;
w.URL.createObjectURL=blob=>{download=blob;return "blob:trial";};
w.URL.revokeObjectURL=()=>{};
w.Element.prototype.scrollIntoView=()=>{};
w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
w.HTMLDialogElement.prototype.close=function(){this.open=false;};
w.HTMLAnchorElement.prototype.click=function(){assert.match(this.download,/^trial-(?:[a-f0-9]{20}\.json|(?:north|south)-[a-f0-9]{20}\.md)$/);};
w.fetch=async(path,opts)=>{
  assert.equal(opts.method,"POST");
  assert.equal(opts.headers["X-Local"],"1");
  requests++;
  py.stdin.write(JSON.stringify([path,JSON.parse(opts.body)])+"\n");
  const reply=await res.next();
  assert.equal(reply.done,false);
  const [status, data]=JSON.parse(reply.value);
  return {ok:status===200,status,json:async()=>data};
};
const context=dom.getInternalVMContext();
new vm.Script(fs.readFileSync(__dirname+"/web/trial.js","utf8"),{filename:"web/trial.js"}).runInContext(context);
async function settled() {
  for(let i=0;i<500 && vm.runInContext("loading",context);i++) await sleep(5);
  assert.equal(vm.runInContext("loading",context),false);
  assert.equal(body("#notice"),"");
}
async function click(selector) {
  const node=$(selector);
  assert.ok(node&&!node.disabled,selector);
  node.click();await settled();
}
async function choose(selector,value) {
  $(selector).value=value;
  $(selector).dispatchEvent(new w.Event("change",{bubbles:true}));
  await settled();
}
async function main(){
  await settled();
  assert.match(body("#cards"),/3 fixed/);
  assert.match(body("#cards"),/3 regressed/);
  assert.match(body("#trace"),/Unnecessary hold/);
  assert.match(body("#paper"),/One unit short/);
  assert.match(body("#event-list"),/Receipt and returns must be known/);
  assert.doesNotMatch(body("#event-list"),/Receipt quantity is optional/);
  if(process.env.DOM_AXE) await require("./accessibility.cjs")(dom,__dirname,"review screen 1");
  await click(".card.active .brief-open");
  assert.match(body("#brief-title"),/South release review/);
  assert.match(body("#brief-body"),/\$42 more/);
  assert.match(body("#brief-body"),/Restore it in the sandbox/);
  if (process.env.DOM_AXE) await require("./accessibility.cjs")(dom,__dirname,"review release brief");
  await click("#save-brief");
  assert.equal(await download.text(),fs.readFileSync(__dirname+"/checks/south.md","utf8"));
  await click(".brief-case");
  assert.equal($("#brief-dialog").open,false);
  assert.match(body("#paper"),/One unit short/);
  await click("#trace .accent");
  assert.match(body(".reversal"),/Received 95 → 96 · Clear/);
  await click("#trace .textbtn");
  await click("#apply");
  assert.match(body("#matrix"),/Frozen score 6\/9/);
  assert.match(body("#cards"),/2 regressed/);
  await click(".card.active .brief-open");
  assert.match(body("#brief-body"),/Original score before challenges/);
  assert.match(body("#brief-body"),/disputed label/);
  await click("#brief-dialog .cancel");
  await click("#trace .textbtn");
  assert.match(body("#cards"),/3 regressed/);
  await click("#price");
  $("#needless").value="19";
  await click("#price-form .solid");
  assert.match(body("#cards"),/\$57/);
  await click("#export");
  let saved=JSON.parse(await download.text());
  assert.equal(saved.results.south.candidate.cost,57);
  await click(".card.active .brief-open");
  assert.match(body("#brief-body"),/\$57 more/);
  await click("#save-brief");
  assert.match(await download.text(),new RegExp(saved.replay_id));
  await click("#brief-dialog .cancel");
  await click('[data-suite="month"]');
  assert.equal(w.document.querySelectorAll(".tile").length,60);
  await click(".card.active .tile:nth-child(8)");
  assert.match(body("#event-list"),/code 86/);
  if(process.env.DOM_AXE) await require("./accessibility.cjs")(dom,__dirname,"review screen 2");
  await click(".card.active .tile:nth-child(23)");
  assert.match(body("#event-list"),/No retry/);
  await click('[data-suite="holdout"]');
  await choose("#agent","qwen");
  assert.match(body("#special"),/Qwen3/);
  assert.match(body("#cards"),/4 false clear/);
  await choose("#agent","nearest");
  assert.match(body("#special"),/128 synthetic/);
  await click('[data-suite="public"]');
  await click("#open-import");
  const file = new Blob([fs.readFileSync(__dirname+"/workflow.sample.json")]);
  Object.defineProperty($("#file"),"files",{value:[file]});
  $("#import-form").noValidate=true;
  await choose("#tenant","south");
  await click("#import-dialog .solid");
  assert.match(body("#import-dialog .error"),/Access denied/);
  await choose("#tenant","north");
  await click("#import-dialog .solid");
  assert.equal($("#import-dialog").open,false);
  assert.equal(w.document.querySelectorAll(".card").length,1);
  assert.match(body("#cards"),/Fixture pass/);
  await click("#export");
  saved=JSON.parse(await download.text());
  assert.deepEqual(Object.keys(saved.results),["north"]);
  assert(!saved.config.examples);
  await click(".card.active .brief-open");
  assert.match(body("#brief-body"),/workflow.v2/);
  assert.match(body("#brief-body"),/Route this check to a person/);
  const current=vm.runInContext("state.run",context);
  assert.equal((await w.fetch("/api/forget", {method:"POST",headers:{"X-Local":"1"},body:JSON.stringify({run:current})})).status,200);
  assert.equal((await w.fetch("/api/export", {method:"POST",headers:{"X-Local":"1"},body:JSON.stringify({run:current})})).status,403);
  const previous=download;
  await click("#save-brief");
  assert.match(body("#brief-dialog .error"),/Access denied/);
  assert.equal(download,previous);
  console.log(JSON.stringify({dom:"jsdom",requests,status:"pass",visual:false}));
}
main().catch(err=>{console.error(err);process.exitCode=1;}).finally(()=>{py.stdin.end();w.close();});
