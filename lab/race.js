"use strict";
(() => {
  const $=id=>document.getElementById(id);
  const root=$("reserveLedger");
  const controls=[...root.querySelectorAll("button,input,select")];
  const tenant="north";
  const request=(id,revision=1)=>({tenant,action:"reserve",id,qty:32,version:1,revision});
  const command=action=>({tenant,action});
  const dollars=n=>"$"+n.toLocaleString("en-US");
  let run, winner, lost=false, pending=false;
  const set=(id,value)=>$(id).textContent=value;
  async function query(action) {
    return ReceiptBook.transact(run,tenant,command(action));
  }
  async function clear() {
    if(run) await query("delete");
    run=Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
    winner=null;lost=false;
  }
  function carton(x,y,fill,light,side) {
    return `<g transform="translate(${x} ${y})" stroke="#142236" stroke-linejoin="round" stroke-width="1">
      <path fill="${fill}" d="M-22 0 0 10v18L-22 18Z"/>
      <path fill="${side}" d="M22 0 0 10v18l22-10Z"/>
      <path fill="${light}" d="M-22 0 0-10 22 0 0 10Z"/>
      <path stroke="#fff4d7" opacity=".72" stroke-width="3" d="M-11-5 11 5v6"/></g>`;
  }
  function draw(state,received,reserved) {
    const colors={A:["#17b99e","#72f4d7","#117b71"],B:["#9d80ed","#d1beff","#7555c0"],
      open:["#e9a755","#ffdf98","#ab6d3a"]};
    let svg='<path d="M14 131 120 180 226 131v10L120 190 14 141Z" fill="#ac774b"/><path d="M14 131 120 82 226 131 120 180Z" fill="#ffd596"/>';
    for(let i=0;i<received;i++){
      const row=Math.floor(i/4)%4,col=i%4,z=Math.floor(i/16);
      const group=i>=reserved?"open":i<32?winner:winner==="A"?"B":"A";
      svg+=carton(120+25*(col-row),98+11.5*(row+col)-18*(z+1),...colors[group]);
    }
    $("crateStack").innerHTML=svg;
    $("crateStack").setAttribute("aria-label",received+" cartons received, "+reserved+" reserved");
    for(const id of ["A","B"]) {
      const status=state.claims[id]?.status||"ready";
      $("lane"+id).dataset.state=status;
      const individual=Workflow.decide({policy:"three_way",tolerance:0},
        {ordered:state.ordered,received,billed:32,returned:0});
      set("status"+id,status==="ready"?(individual==="clear"?"Passes alone":"Hold"):status==="waiting"?"Waiting":id===winner&&lost?"Reply lost":"Reserved");
    }
  }
  const sourceRoot="https://github.com/radalzubi/trial/blob/b90f8fb0dc36d8b1ca718213b2f7e08e8da55b5a/";
  function proof(phase) {
    const links={
      reserved:lost?["Lost reply","91-L103","test_reservations.py#L69-L75"]:
        ["Atomic reservation","57-L86","test_reservations.py#L31-L39"],
      replayed:["Replay check","34-L47","test_reservations.py#L42-L47"],
      received:["Delivery revision","24-L33","test_race_browser.py#L64-L68"],
      reconciled:["Waiting invoice","35-L55","test_reservations.py#L31-L40"]
    }[phase];
    $("raceProof").hidden=!links;
    if(!links) return;
    set("raceSource",links[0]);
    $("raceSource").href=sourceRoot+"lab/receipt.js#L"+links[1];
    $("raceTest").href=sourceRoot+links[2];
  }
  function show(phase,result,message) {
    proof(phase);
    const {state,received,reserved,free}=result;
    Object.assign(root.dataset,{phase,winner:winner||"",reserved,received});
    draw(state,received,reserved);
    set("receiptTotal",received+" of 96 received");
    set("receiptUsage",reserved+" held · "+free+" free");
    set("receiptMoney",dollars(reserved*25)+" reserved");
    set("raceResult",message);
    set("raceEvidence",JSON.stringify({simulation:"North / PO-96 / $25 each",...result},null,2));
    $("race").hidden=!!winner;
    $("raceSettings").hidden=!!winner;
    $("retryWinner").hidden=!winner;
    $("receiveMore").hidden=!winner||received>32;
    $("reconcile").hidden=received<64||reserved===64;
    $("resetRace").hidden=!winner;
    $("reverseRace").hidden=reserved!==64;
    if(winner) set("reverseRace","New race · "+(winner==="A"?"B":"A")+" first");
    if(winner) set("retryWinner","Replay "+winner);
  }
  function initial() {
    const state=ReceiptBook.empty(tenant);
    show("idle",{state,...ReceiptBook.balance(state)},"Each invoice passes on its own. Which one gets the 32 cartons?");
  }
  function bind(id,fn) {
    $(id).onclick=async()=>{
      if(pending) return;
      pending=true;
      controls.forEach(c=>c.disabled=true);
      root.setAttribute("aria-busy","true");
      try {await fn();}
      catch(err) {
        set("raceResult","Stopped. "+err.message+" Allow local storage and workers, or use the SQLite replay.");
        $("resetRace").hidden=false;
        root.dataset.phase="error";
      } finally {
        controls.forEach(c=>c.disabled=false);
        root.removeAttribute("aria-busy");
        pending=false;
      }
    };
  }
  async function race() {
    set("raceResult","Both workers are checking the same purchase order…");
    await clear();
    const order=$("arrival").value;
    const jobs=(order==="B"?["B","A"]:["A","B"]).map(id=>({run,scope:tenant,request:request(id),crash:$("crashRace").checked}));
    const results=order==="simultaneous"?await dispatchReservations(jobs):
      [...await dispatchReservations([jobs[0]]),...await dispatchReservations([jobs[1]])];
    const fresh=await query("read");
    winner=fresh.state.events.find(e=>e.status==="reserved").id;
    lost=results.some(r=>r.lost);
    const waiting=winner==="A"?"B":"A";
    show("reserved",fresh,`${winner} reserved the pallet. ${waiting} waits for delivery. $800 in excess billing avoided.`+
      (lost?" The winning worker stopped after commit. Replay it to verify the result.":""));
  }
  bind("race",race);
  bind("reverseRace",async()=>{
    $("arrival").value=winner==="A"?"B":"A";
    await race();
  });
  bind("retryWinner",async()=>{
    const [ack]=await dispatchReservations([{run,scope:tenant,request:request(winner)}]);
    if(ack.status!=="replayed") throw Error("Unexpected second reservation.");
    lost=false;
    const state=await query("read");
    const other=state.reserved===64?"Both bills remain backed.":state.free===32?
      "Reconcile the other bill against delivery 2.":"The other bill still needs its own cartons.";
    show("replayed",state,winner+" already holds 32. The same invoice ID adds $0. "+other);
  });
  bind("receiveMore",async()=>{
    const result=await ReceiptBook.transact(run,tenant,{tenant,action:"receive",id:"second",qty:32,revision:1});
    show("received",result,"Delivery 2 adds 32 cartons. Reconcile the waiting invoice against receipt revision 2.");
  });
  bind("reconcile",async()=>{
    const other=winner==="A"?"B":"A";
    await dispatchReservations([{run,scope:tenant,request:request(other,2)}]);
    const result=await query("read");
    if(result.reserved!==64||result.free!==0) throw Error("Reconciliation failed.");
    show("reconciled",result,"Both invoices now have 32 cartons each. $1,600 backed by deliveries. The final 32 on the order remain unbilled.");
  });
  bind("resetRace",async()=>{await clear();initial();});
  initial();
})();
