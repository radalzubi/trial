"use strict";
// Runs unchanged inside a browser worker or on the page for verification.
function receiptStore() {
  function check(ok,msg) { if(!ok) throw Error(msg); }
  function empty(tenant) {
    return {tenant,ordered:96,receipts:{first:32},revision:1,claims:{},events:[]};
  }
  function balance(state) {
    const received=Object.values(state.receipts).reduce((sum,q)=>sum+q,0);
    const reserved=Object.values(state.claims).reduce((n,x)=>n+(x.status==="reserved"?x.qty:0),0);
    const receiptsAgree = state.revision===Object.keys(state.receipts).length;
    const bounded = reserved>=0 && reserved<=received && received<=state.ordered;
    check(receiptsAgree && bounded,"Receipt balance mismatch.");
    return {received,reserved,free:received-reserved};
  }
  function transition(state,request) {
    const {action,id,qty,revision,version=1}=request;
    if(action==="read") return "read";
    check(Number.isInteger(qty)&&qty>=1&&qty<=96,"Bad quantity.");
    check(Number.isInteger(version)&&version>0,"Bad version.");
    check(Number.isInteger(revision)&&revision>0,"Bad receipt revision.");
    check(revision<=state.revision,"Future receipt revision.");
    let status;
    if(action==="receive") {
      check(id==="second","Unexpected delivery.");
      if(state.receipts[id]) {
        check(state.receipts[id]===qty,"Delivery was changed.");
        return "replayed";
      }
      check(revision===state.revision,"Stale delivery.");
      state.receipts[id]=qty;
      state.revision++;
      status="received";
    } else {
      check(action==="reserve" && ["A","B"].includes(id),"Unknown invoice.");
      const old=state.claims[id];
      let {free}=balance(state);
      if(old) {
        if(version===old.version) {
          check(old.qty===qty,"Same invoice, changed payload.");
          // A peer's smaller amendment can release cartons without a new receipt.
          const stillWaiting=old.seen===state.revision && qty>free;
          if(old.status==="reserved" || stillWaiting) return "replayed";
        } else check(version===old.version+1,"Stale or skipped version.");
        if(old.status==="reserved") {
          free+=old.qty;
          check(qty<=free,"Amendment would lose prior reservation.");
        }
      } else check(version===1,"First version required.");
      check(revision===state.revision,"Stale receipt revision.");
      status=qty<=free?"reserved":"waiting";
      state.claims[id]={qty,version,status,seen:state.revision};
    }
    state.events.push({id,status,free:balance(state).free,revision:state.revision});
    return status;
  }
  function transact(run,scope,request,fail=false) {
    return new Promise((resolve,reject)=>{
      check(scope===request.tenant && ["north","south"].includes(scope),"Customer mismatch.");
      const key=[run,scope,"PO-96"];
      const connection=indexedDB.open("trial.synthetic.reservations",1);
      connection.onupgradeneeded=()=>connection.result.createObjectStore("orders");
      connection.onerror=()=>reject(connection.error);
      connection.onsuccess=()=>{
        const db=connection.result;
        // Read both invoices and receipts, check capacity and persist in ONE transaction.
        const tx=db.transaction("orders","readwrite");
        const store=tx.objectStore("orders");
        const lookup=store.get(key);
        let result,error;
        tx.oncomplete=()=>{db.close();resolve(result);};
        tx.onabort=()=>{db.close();reject(error||tx.error||Error("Transaction rolled back."));};
        lookup.onsuccess=()=>{
          try {
            const state=lookup.result||empty(scope);
            check(state.tenant===scope,"Invalid record.");
            if(request.action==="delete") {store.delete(key);return;}
            const status=transition(state,request);
            result={state,status,...balance(state)};
            if(!["read","replayed"].includes(status)) store.put(state,key);
            if(fail) tx.abort();
          } catch(e) {error=e;tx.abort();}
        };
      };
    });
  }
  return {transact,balance,empty,transition};
}
const ReceiptBook=receiptStore();

function reserveWorker() {
  const store=receiptStore();
  self.onmessage=async ({data})=>{
    try {
      const result=await store.transact(data.run,data.scope,data.request);
      if(data.crash && result.status==="reserved") {
        // Fault signal only. The caller must reopen the ledger to discover the outcome.
        self.postMessage({lost:true});
        self.close();
      } else self.postMessage({status:result.status});
    } catch(error) {self.postMessage({error:error.message});}
  };
  self.postMessage({ready:true});
}

async function dispatchReservations(jobs) {
  const code=receiptStore.toString()+"\n("+reserveWorker.toString()+")()";
  const url=URL.createObjectURL(new Blob([code],{type:"text/javascript"}));
  const workers=[];
  try {
    // Release both workers only after both have started. Each opens its own connection.
    await Promise.all(jobs.map(()=>new Promise((resolve,reject)=>{
      const worker=new Worker(url);
      workers.push(worker);
      worker.onmessage=({data})=>data.ready&&resolve();
      worker.onerror=()=>reject(Error("A browser worker could not start."));
    })));
    return await Promise.all(workers.map((worker,i)=>new Promise((resolve,reject)=>{
      worker.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data);
      worker.onerror=()=>reject(Error("Worker failed. Reset the run."));
      worker.postMessage(jobs[i]);
    })));
  } finally {
    workers.forEach(worker=>worker.terminate());
    URL.revokeObjectURL(url);
  }
}

if(typeof module!=="undefined") module.exports=receiptStore;
