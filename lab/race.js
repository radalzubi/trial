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
      set("status"+id,status==="ready"?(individual==="clear"?"Valid alone":"Hold"):status==="waiting"?"Waiting":id===winner&&lost?"Crashed":"Reserved");
    }
  }
  const sourceRoot="https://github.com/radalzubi/trial/blob/b90f8fb0dc36d8b1ca718213b2f7e08e8da55b5a/";
  function proof(phase) {
    const links={
      reserved:lost?["Lost reply","91-L103","test_reservations.py#L69-L75"]:
        ["Reservation code","57-L86","test_reservations.py#L31-L39"],
      replayed:["Replay check","34-L47","test_reservations.py#L42-L47"],
      received:["Delivery code","24-L33","test_race_browser.py#L64-L68"],
      reconciled:["Waiting bill","35-L55","test_reservations.py#L31-L40"]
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
    if(winner) $("raceSettings").open=false;
    $("retryWinner").hidden=!winner;
    $("receiveMore").hidden=!winner||received>32;
    $("reconcile").hidden=received<64||reserved===64;
    $("resetRace").hidden=!winner;
    $("reverseRace").hidden=reserved!==64;
    if(winner) set("reverseRace","Run again with "+(winner==="A"?"B":"A")+" first");
    if(winner) set("retryWinner","Retry invoice "+winner);
  }
  function setup() {
    const crash=$("crashRace").checked;
    set("race",crash?"Run both invoices with a crash":"Run both invoices");
    set("raceResult",crash?"One worker will save its claim, then crash before it can reply.":"Each worker will try to reserve the same 32 cartons.");
  }
  $("crashRace").onchange=setup;
  function initial() {
    const state=ReceiptBook.empty(tenant);
    show("idle",{state,...ReceiptBook.balance(state)},"");
    setup();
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
        const next={idle:"race",reserved:"retryWinner",replayed:root.dataset.reserved==="64"?"reverseRace":
          root.dataset.received==="64"?"reconcile":"receiveMore",received:"reconcile",reconciled:"reverseRace",error:"resetRace"};
        const target=$(next[root.dataset.phase]);
        for(const b of root.querySelectorAll(".raceButtons button"))b.classList.toggle("recommended",b===target);
        target?.focus({preventScroll:true});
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
    show("reserved",fresh,"Invoice "+winner+" reserved all 32 cartons. Invoice "+waiting+" has to wait. "+
      (lost?"Worker "+winner+" stopped before confirming. Retry "+winner+" to check whether it claims another $800.":"Only one $800 claim went through."));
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
    const other=state.reserved===64?"Both bills still have their own cartons.":state.free===32?
      "Check the waiting bill against the new delivery.":"The other bill still needs 32 more cartons.";
    show("replayed",state,"Retry added $0. Invoice "+winner+" already has a saved $800 claim. "+other);
  });
  bind("receiveMore",async()=>{
    const result=await ReceiptBook.transact(run,tenant,{tenant,action:"receive",id:"second",qty:32,revision:1});
    show("received",result,"Another 32 cartons arrived. The waiting invoice can now claim them.");
  });
  bind("reconcile",async()=>{
    const other=winner==="A"?"B":"A";
    await dispatchReservations([{run,scope:tenant,request:request(other,2)}]);
    const result=await query("read");
    if(result.reserved!==64||result.free!==0) throw Error("Reconciliation failed.");
    show("reconciled",result,"Each invoice now covers its own 32 cartons. The two deliveries cover $1,600. Another 32 cartons are still on order.");
  });
  bind("resetRace",async()=>{await clear();initial();});
  initial();
})();
