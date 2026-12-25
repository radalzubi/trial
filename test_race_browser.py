"""Optional integration checks. Invoke with python test_race_browser.py."""
if __name__=="__main__":
    from lab_check import *
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which("chromium"))
        for width in [390,1440,320,1024]:
            page=b.new_page(viewport={"width":width,"height":900},offline=True,has_touch=width<700)
            page.set_default_timeout(8000)
            errors=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            install(page)
            page.goto(ROOT+"/trial/index.html")
            page.locator("#experiment > summary").press("Enter")
            assert page.is_hidden("#cohorts")
            def check():
                assert not errors,errors
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
            check()
            def activate(id):
                if width<700: page.tap("#"+id)
                else: page.press("#"+id,"Enter")
            def expect(id,phase,n):
                activate(id)
                page.wait_for_selector(f'#reserveLedger[data-phase="{phase}"][data-reserved="{n}"]')
                check()
            target=Path("dist")
            target.mkdir(exist_ok=True)
            page.screenshot(path=target/f"race{width}.png",full_page=True)
            assert page.is_checked("#crashRace")
            assert page.input_value("#arrival")=="simultaneous"
            assert page.inner_text("#race")=="Run both invoices with a crash"
            for order in ("B","A","simultaneous"):
                page.click("#raceSettings > summary")
                page.select_option("#arrival",value=order)
                page.check("#crashRace")
                expect("race","reserved",32)
                winner=page.get_attribute("#reserveLedger","data-winner")
                assert winner in ["A","B"]
                assert order=="simultaneous" or winner==order
                assert "stopped" in page.inner_text("#raceResult")
                assert "receipt.js#L91-L103" in page.get_attribute("#raceSource","href")
                if order=="B": page.screenshot(path=target/f"lost{width}.png",full_page=True)
                expect("retryWinner","replayed",32)
                assert "Retry added $0" in page.inner_text("#raceResult")
                expect("receiveMore","received",32)
                expect("reconcile","reconciled",64)
                assert "$1,600" in page.inner_text("#receiptMoney")
                expect("retryWinner","replayed",64)
                assert "Both bills still have their own cartons" in page.inner_text("#raceResult")
                if order=="B":
                    expect("reverseRace","reserved",32)
                    assert page.get_attribute("#reserveLedger","data-winner")=="A"
                expect("resetRace","idle",0)
            page.evaluate("""async()=>{
              const id=crypto.randomUUID(),scope='north';
              const tx=(req,fail=false)=>ReceiptBook.transact(id,scope,{tenant:scope,...req},fail);
              const verify=x=>{if(!x)throw Error('reservation invariant failed')};
              const reject=async fn=>{try{await fn()}catch{return}throw Error('expected rejection')};
              const a={action:'reserve',id:'A',qty:32,revision:1};
              await reject(()=>tx({...a,tenant:'south'}));
              await reject(()=>tx(a,true));
              verify((await tx({action:'read'})).reserved===0);
              const same=await Promise.all([tx(a),tx(a)]);
              verify(same.filter(x=>x.status==='replayed').length===1);
              verify(same.every(x=>x.reserved===32));
              await reject(()=>tx({...a,qty:31}));
              await reject(()=>tx({...a,version:3}));
              await reject(()=>tx({...a,version:2,qty:34}));
              const b={...a,id:"B",qty:1};
              verify((await tx(b)).status==="waiting");
              verify((await tx({...a,version:2,qty:31})).reserved===31);
              verify((await tx(b)).status==="reserved");
              verify((await tx(b)).reserved===32);
              await reject(()=>tx({...b,revision:9}));
              await reject(()=>tx(a));
              const receive={action:'receive',qty:32,id:'second',revision:1};
              await reject(()=>tx(receive,true));
              verify((await tx(receive)).received===64);
              verify((await tx(receive)).received===64);
              await reject(()=>tx({...a,id:'B'}));
              await tx({action:'delete'});
            }""")
            print("race OK",width,flush=True)
            page.close()
        b.close()
