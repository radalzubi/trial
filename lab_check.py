"""Optional cross-repo browser test. Requires Playwright, Chromium and sibling Imprint."""
from pathlib import Path
import json
import os
import shutil
from statistics import median
import subprocess
from playwright.sync_api import sync_playwright
import contract

HERE = Path(__file__).resolve().parent
ROOT = "http://127.0.0.1:8732"
BASE = {"imprint":"58f07ef", "trial":"3df08c0"}


def files(name, old):
    repo = HERE.parent / name
    if old:
        # Read the historical tree, even when today's demo has extra assets.
        names = subprocess.check_output(
            ["git", "ls-tree", "--name-only", BASE[name] + ":lab"], cwd=repo, text=True)
        return {name + "/" + f: subprocess.check_output(
            ["git", "show", BASE[name] + ":lab/" + f], cwd=repo)
            for f in names.splitlines()}
    return {name + "/" + f.name: f.read_bytes()
            for f in (repo / "lab").iterdir() if f.is_file()}


def install(page, old=False):
    content = {k: v for name in BASE for k,v in files(name, old).items()}
    def serve(route):
        path = route.request.url[len(ROOT)+1:].split("#")[0]
        if path not in content:
            return route.abort()
        mime = {".html":"text/html",".js":"application/javascript",".css":"text/css"}[Path(path).suffix]
        route.fulfill(body=content[path], content_type=mime+";charset=utf-8")
    page.route(ROOT + "/**", serve)


def benchmark(browser, old):
    page = browser.new_page(viewport={"width":1440,"height":900},offline=True)
    install(page, old)
    for name in BASE:
        page.goto(ROOT+"/"+name+"/index.html")
        if page.locator("#experiment").count():
            page.click("#experiment > summary")
        if page.locator("#holdout").count():
            page.locator("#holdout > summary").click()
        timings = page.evaluate("""name => {
          const samples = [];
          for(let i=0;i<25;i++){
            const start=performance.now();
            if(name==="imprint") pallet(box(i%2 ? 96 : 95,96)); else display();
            document.body.getBoundingClientRect();
            samples.push(performance.now()-start);
          }
          return samples.slice(5);
        }""",name)
        print(name, "before" if old else "after", "median ms", round(median(timings),3))
    page.close()


def exercise(browser, width):
    mobile = width < 800
    context = browser.new_context(viewport={"width":width,"height":900},offline=True,
                                  has_touch=mobile,reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    install(page)
    def check():
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
    def activate(control):
        if mobile:
            control.tap()
        else:
            control.focus()
            page.keyboard.press("Enter")
        check()
    def use(name):
        activate(page.get_by_role("button",name=name,exact=True))
    def share():
        activate(page.locator("#share"))
        url=page.input_value("#link")
        page.goto(url)
        page.reload()
        check()
    page.goto(ROOT+"/imprint/index.html")
    page.locator("#experiment > summary").press("Enter")
    check()
    # A new customer must not inherit an approved lesson or an allowance.
    assert page.is_hidden("#possibilities")
    assert "Pay the whole" not in page.inner_text("body")
    assert "Both supported checks" not in page.inner_text("body")
    activate(page.locator("#lessonSettings > summary"))
    page.fill("#tolerance","20")
    use("Pay now")
    use("Hold")
    use("Approve rule for testing")
    page.select_option("#tenant","south")
    assert page.input_value("#tolerance")=="0"
    assert page.is_hidden("#exports") and page.get_attribute("#send","href") is None
    assert page.text_content("#json")=="" and not page.locator("#history button").count()
    page.select_option("#tenant","north")
    page.locator("#pallet").press("PageUp")
    assert page.input_value("#arrived")=="48"
    page.locator("#pallet").press("PageDown")
    assert page.input_value("#arrived")=="32"
    if not mobile:
        area=page.locator("#pallet").bounding_box()
        x=area["x"]+area["width"]/2
        y=area["y"]+area["height"]/2
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x,y-area["height"]/4,steps=3)
        page.mouse.up()
        assert int(page.input_value("#arrived"))>32
        use("Restart")
    use("Hold")
    assert page.is_hidden("#probe")
    use("Try again")
    use("Pay now")
    assert "All 42" in page.inner_text("#candidates")
    assert "95 on hand. 96 billed." in page.inner_text("#prompt")
    assert "$25" in page.inner_text("#money")
    use("Hold")
    assert "1 / 42" in page.inner_text("#survive")
    use("Contradict answer 2")
    assert "#2 and #3" in page.inner_text("#conflict")
    assert page.is_hidden("#probe")
    use("Share lesson")
    page.goto(page.input_value("#lessonLink"))
    page.reload()
    assert "0 / 42" in page.inner_text("#survive")
    use("Undo")
    use("Use saved answers")
    use("Edit answer 2")
    page.locator("#arrived").press("ArrowLeft")
    use("Hold")
    assert "2 / 42" in page.inner_text("#survive")
    use("Edit answer 2")
    page.locator("#arrived").press("ArrowRight")
    use("Hold")
    assert "1 / 42" in page.inner_text("#survive")
    # An unsupported first answer should not discard the second evidence row.
    use("Edit answer 1")
    use("Hold")
    assert "test_reference.py" in page.get_attribute("#logicTest","href")
    use("Try again")
    assert "95 received" in page.inner_text("#history")
    use("Pay now")
    use("Test & export")
    use("Full pallet")
    activate(page.locator("#nextProbe"))
    assert page.input_value("#received")=="32"
    use("Return")
    assert "HOLD" in page.inner_text("#result")
    use("Missing")
    assert "HOLD" in page.inner_text("#result")
    use("Price changed")
    assert "REVIEW" in page.inner_text("#result")
    assert "#L134-L135" in page.get_attribute("#decisionTest","href")
    page.fill("#received","97")
    assert "paused" in page.inner_text("#forecast")
    use("96 billed, 32 here")
    assert "$1,600" in page.inner_text("#correction")
    share()
    assert page.is_hidden("#exports")
    use("Request a corrected bill")
    assert "CLEAR" in page.inner_text("#result")
    activate(page.locator("#flip"))
    assert "HOLD" in page.inner_text("#result")
    use("Approve rule for testing")
    with page.expect_download() as download:
        use("Download rule")
    saved=download.value.path()
    workflow=contract.loads(saved.read_bytes())
    with page.expect_navigation():
        if mobile:
            page.locator("#send").tap()
        else:
            page.locator("#send").press("Enter")
    check()
    assert "Imprint link" in page.inner_text("#source")
    assert json.loads(page.text_content("#json"))==workflow
    assert "2,000 less" in page.inner_text("#summary")
    assert page.locator('.cells [tabindex="0"]').count()==2
    if not mobile:
        page.locator("#share").focus()
        page.keyboard.press("Tab")
        for key,target in [("ArrowRight","northh02"),("End","northh24"),("Home","northh01"),
                           ("ArrowDown","southh01"),("ArrowUp","northh01")]:
            page.keyboard.press(key)
            assert page.evaluate("document.activeElement.dataset.key")==target
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.dataset.key")=="southh01"
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.textContent")=="Case h01"
    activate(page.locator("#nextCase"))
    assert "h02" in page.inner_text("#trace")
    page.select_option("#invoice",value="h01")
    activate(page.locator("#openWorker"))
    def fault(button, phase):
        use(button)
        page.wait_for_selector('#ledger[data-phase="'+phase+'"]')
        assert "Live Web Worker" in page.text_content("#execution")
        assert "1 write" in page.text_content("#writeCount")
        check()
    fault("Crash after saving","lost")
    assert "HOLD" in page.inner_text("#recordState")
    fault("Retry unchanged","deduplicated")
    fault("Switch customer","denied")
    fault("Change billed units","blocked")
    share()
    page.wait_for_selector('#ledger[data-phase="blocked"]')
    assert "1 write" in page.text_content("#writeCount")
    use("Find a new error")
    assert "south" in page.inner_text("#trace")
    activate(page.locator("#other"))
    assert "north" in page.inner_text("#trace")
    activate(page.locator("#other"))
    assert "south" in page.inner_text("#trace")
    activate(page.locator("#flip"))
    assert "clear" in page.inner_text("#flipResult")
    activate(page.locator("#comparisonSettings > summary"))
    page.locator("#guard").check()
    assert "8 manual" in page.inner_text("#cohorts")
    page.fill("#review","3")
    share()
    assert "south" in page.inner_text("#trace")
    assert "$24" in page.inner_text("#cohorts")
    activate(page.locator("#comparisonSettings > summary"))
    use("Roll back to order-only")
    assert "rolled back" in page.inner_text("#summary")
    use("Undo rollback")
    assert page.locator("#guard").is_checked()
    assert "8 manual" in page.inner_text("#cohorts")
    page.set_input_files("#file",{"name":"bad.json","mimeType":"application/json","buffer":b"{}"})
    page.wait_for_selector("#panel",state="hidden")
    page.set_input_files("#file",str(saved))
    page.wait_for_selector("#panel")
    assert "File" in page.inner_text("#source")
    activate(page.locator("#allowanceTest > summary"))
    use("43 billed / 40 received")
    assert "42, so hold" in page.inner_text("#limits")
    page.locator("summary").filter(has_text="recorded SQLite").click()
    for step in ["Replay crash","Lose the reply","Restart worker","Retry same key"]:
        use(step)
    assert "no second write" in page.inner_text("#log")
    use("Try a different customer")
    assert "Denied" in page.inner_text("#log")
    foreign={**workflow,"tenant":"south","policy":"two_way","revision":19,"tolerance":4,
             "examples":[next(x for x in workflow["examples"] if x["decision"]=="clear")]}
    # Interrupted scoring cannot keep the prior tenant's controls or ledger.
    fault("Crash after saving","lost")
    assert page.inner_text("#intentLabel").lower()=="north"
    page.fill("#clear","")
    page.set_input_files("#file",{"name":"south.json","mimeType":"application/json",
                                 "buffer":json.dumps(foreign).encode()})
    page.wait_for_function("document.querySelector('#source').textContent.includes('south revision 19')")
    assert page.is_hidden("#ledger") and page.is_hidden("#clearWorker")
    assert not page.text_content("#effects") and not page.text_content("#intentLabel")
    assert page.is_disabled("#share")
    page.fill("#clear","250")
    assert page.inner_text("#intentLabel").lower()=="south" and "0 writes" in page.text_content("#writeCount")
    page.select_option("#invoice",value="h01")
    fault("Crash after saving","lost")
    assert "CLEAR" in page.inner_text("#recordState")
    fault("Change billed units","blocked")
    record=json.loads(page.text_content("#effects"))["stored"]
    assert (record["tenant"],record["policy"],record["allowance"],record["revision"])==("south","two_way",4,19)
    page.select_option("#invoice",value="h02")
    assert "0 writes" in page.text_content("#writeCount")
    check()
    print(width, "touch" if mobile else "keyboard","reduced motion OK")
    context.close()


if __name__=="__main__":
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(executable_path=os.getenv("CHROMIUM",shutil.which("chromium")))
        print("Chromium",browser.version)
        benchmark(browser,True)
        benchmark(browser,False)
        for width in (320,390,1024,1440):
            exercise(browser,width)
        browser.close()
