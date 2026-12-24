/* Optional axe-core DOM checks only. jsdom cannot measure visual contrast or geometry. */
const {Script}=require("node:vm");
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const assert=require("node:assert/strict");
module.exports=async function inspect(dom,dir,label){
  const w=dom.window;
  if(!w.axe){
    const {createCanvas}=require("@napi-rs/canvas");
    w.HTMLCanvasElement.prototype.getContext=function(type){
      return createCanvas(this.width,this.height).getContext(type);
    };
    const style=w.document.createElement("style");
    const css=w.document.querySelector("link[rel=stylesheet]").getAttribute("href");
    style.textContent=readFileSync(join(dir,"web",css),"utf8");
    w.document.head.append(style);
    new Script(require("axe-core").source).runInContext(dom.getInternalVMContext());
  }
  const {violations}=await w.axe.run(w.document,{
    runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]},
    rules:{"color-contrast":{enabled:false}},resultTypes:["violations"]
  });
  const issues=violations.map(e=>[e.id,e.nodes.slice(0,3).map(n=>n.target)]);
  assert.deepEqual(JSON.stringify(issues),"[]",label+" · "+JSON.stringify(issues));
};
