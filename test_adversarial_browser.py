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
            press("#hunt")
            assert "96 arrived − 1 returned" in page.inner_text("#witness")
            assert "#2 → hold" in page.inner_text("#proposal")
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
            assert "0 mismatches / 556,101 bills · r2" in page.inner_text("#tally")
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
            page.wait_for_function("document.querySelector('#source').textContent.includes('north r1')")
            press("#diagnose")
            assert "north / h01" in page.inner_text("#failure")
            assert "107 → clear" in page.inner_text("#reason")
            assert "97 → hold" in page.inner_text("#reason")
            press("#recheck")
            assert "answer #2" in page.inner_text("#delta")
            page.fill("#clear","135")
            assert "$1,080" in page.inner_text("#repairRows")
            snapshot("challenge")
            press("#share")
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
            print("Adversarial replay OK",width,flush=True)
            page.close()
        b.close()
