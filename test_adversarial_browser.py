"""Optional offline round trip using a deliberately permissive lesson."""
if __name__=="__main__":
    from lab_check import *
    from urllib.parse import urljoin
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which("chromium"))
        for width in [390,1440,320,1024]:
            mobile=width<700
            page=b.new_page(viewport={"width":width,"height":900},offline=True,has_touch=mobile,reduced_motion="reduce")
            page.set_default_timeout(5000)
            errors=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            install(page)
            page.goto(ROOT+"/imprint/index.html")
            page.locator("#experiment > summary").press("Enter")
            def check():
                assert not errors,errors
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
            def press(q):
                loc=page.locator(q)
                if mobile: loc.tap()
                else: loc.press("Enter")
                if q not in ("#send","#reteach"): check()
            def snapshot(name):
                Path("dist").mkdir(exist_ok=True)
                page.locator("#"+name).screenshot(path=f"dist/{name}-{width}.png")
            for _ in range(2): press("#actions button:first-child")
            check_text=page.inner_text("#why")
            assert "41 of 42" in check_text and "97 billed would hold" in check_text
            press("#hunt")
            assert "96 arrived − 1 returned" in page.inner_text("#witness")
            assert "#2 to hold" in page.inner_text("#proposal")
            snapshot("sweep")
            page.select_option("#standard","rate")
            assert page.is_hidden("#repair") and "No exact repair" in page.inner_text("#proposal")
            page.fill("#price","26")
            press("#shareLesson")
            page.goto(page.input_value("#lessonLink"))
            page.reload()
            assert page.input_value("#standard")=="rate"
            assert page.input_value("#price")=="26"
            assert "No exact repair" in page.inner_text("#proposal")
            page.select_option("#standard","north")
            original=json.loads(page.text_content("#json"))
            press("#approve")
            old=page.get_attribute("#send","href")
            press("#repair")
            assert page.is_hidden("#exports")
            assert "0 mismatches / 556,101 bills · Revision 2" in page.inner_text("#tally")
            press("#revert")
            assert json.loads(page.text_content("#json"))==original
            press("#repair")
            revised=json.loads(page.text_content("#json"))
            assert revised["revision"]==2
            press("#shareLesson")
            page.goto(page.input_value("#lessonLink"))
            page.reload()
            assert json.loads(page.text_content("#json"))==revised
            press("#approve")
            with page.expect_navigation(): press("#send")
            page.wait_for_selector("#diagnose")
            assert json.loads(page.text_content("#json"))==revised
            press("#diagnose")
            assert "north passes" in page.inner_text("#scopeNote")
            assert "south / h01" in page.inner_text("#failure")
            press("#recheck")
            assert "8 fixed" in page.inner_text("#delta")
            assert "0/24 wrong" in page.inner_text("#repairRows")
            page.goto(urljoin(ROOT+"/imprint/index.html",old))
            page.wait_for_function("document.querySelector('#source').textContent.includes('north revision 1')")
            press("#diagnose")
            assert "north / h01" in page.inner_text("#failure")
            assert check_text in page.inner_text("#specificity")
            assert "107, so clear" in page.inner_text("#reason")
            assert "97, so hold" in page.inner_text("#reason")
            press("#recheck")
            assert "answer #2" in page.inner_text("#delta")
            press("#comparisonSettings > summary")
            page.fill("#clear","135")
            assert "$1,080" in page.inner_text("#repairRows")
            press("#share")
            page.wait_for_selector("#link:visible")
            snapshot("challenge")
            page.goto(page.input_value("#link"))
            page.reload()
            assert "8 fixed" in page.inner_text("#delta")
            press("#recheck")
            assert "→" not in page.inner_text("#repairRows")
            press("#watch")
            assert "north" in page.inner_text("#trace")
            press("#kill")
            page.wait_for_selector("#ledger[data-phase=lost]")
            assert page.inner_text("#recordState")=="CLEAR"
            assert json.loads(page.text_content("#json"))==original
            check()
            press("#recheck")
            with page.expect_navigation(): press("#reteach")
            page.wait_for_selector("#witness")
            assert json.loads(page.text_content("#json"))==original
            assert page.is_hidden("#exports")
            press("#repair")
            press("#approve")
            with page.expect_navigation(): press("#send")
            press("#diagnose")
            assert "north passes" in page.inner_text("#scopeNote")
            assert json.loads(page.text_content("#json"))==revised
            assert page.is_hidden("#returnLesson")
            # An arbitrary valid v2 lesson can be underdetermined or outside
            # the 96-carton editor. Keep the supplied tenant and rule.
            missing=dict(ordered=1_000_000,billed=1,received=None,returned=5,decision="hold")
            arbitrary=dict(original,examples=[missing],revision=1_000_000,tolerance=20)
            def upload(w):
                page.set_input_files("#file",dict(name="external.json",mimeType="application/json",
                                                  buffer=json.dumps(w).encode()))
            upload(arbitrary)
            page.wait_for_function("document.querySelector('#source').textContent.includes('north revision 1000000')")
            press("#diagnose")
            assert "42 of 42" in page.inner_text("#specificity")
            assert "116 billed would clear" in page.inner_text("#specificity")
            press("#recheck")
            assert page.is_hidden("#returnLesson")
            assert json.loads(page.text_content("#json"))==arbitrary
            upload(dict(arbitrary,examples=[missing,dict(missing,decision="clear")]))
            page.wait_for_selector("#panel",state="hidden")
            assert "Import blocked" in page.inner_text("#error")
            check()
            # Narrow an ambiguous +4 order rule with exactly two additional
            # answers. A proposal cannot add evidence until explicitly answered.
            page.goto(ROOT+"/imprint/index.html")
            page.locator("#experiment > summary").press("Enter")
            press("#lessonSettings > summary")
            page.fill("#tolerance","4")
            for _ in range(2): press("#actions button:first-child")
            assert "37 of 42" in page.inner_text("#why")
            for n,bill,answer in [(2,100,1),(3,101,2)]:
                press("#actions button:last-child")
                assert page.input_value("#arrived")=="96"
                assert page.input_value("#bill")==str(bill)
                assert page.locator("#history > div").count()==n
                press("#actions button:nth-child("+str(answer)+")")
            assert "1 / 42" in page.inner_text("#survive")
            taught=json.loads(page.text_content("#json"))
            assert len(taught["examples"])==4
            press("#approve")
            with page.expect_navigation(): press("#send")
            press("#diagnose")
            assert "identify this rule alone" in page.inner_text("#specificity")
            assert json.loads(page.text_content("#json"))==taught
            print("Adversarial replay OK",width,flush=True)
            page.close()
        b.close()
