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
    check()
    use("Hold")
    assert page.is_hidden("#probe")
    use("Try again")
    use("Pay now")
    assert "2 remain" in page.inner_text("#candidates")
    use("Hold")
    use("Full pallet")
    use("Return")
    assert "HOLD" in page.inner_text("#result")
    use("Missing")
    assert "HOLD" in page.inner_text("#result")
    use("Price changed")
    assert "REVIEW" in page.inner_text("#result")
    use("96 billed, 32 here")
    assert "$1,600" in page.inner_text("#correction")
    share()
    assert page.is_hidden("#exports")
    use("Request a corrected bill")
    assert "CLEAR" in page.inner_text("#result")
    activate(page.locator("#flip"))
    assert "HOLD" in page.inner_text("#result")
    use("Approve for sandbox testing")
    with page.expect_download() as download:
        use("Export workflow.v2")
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
    use("Find a regression")
    assert "south" in page.inner_text("#trace")
    activate(page.locator("#flip"))
    assert "clear" in page.inner_text("#flipResult")
    page.locator("#guard").check()
    assert "8 manual" in page.inner_text("#cohorts")
    page.fill("#review","3")
    share()
    assert "south" in page.inner_text("#trace")
    assert "$24" in page.inner_text("#cohorts")
    use("Roll back to order-only")
    assert "rolled back" in page.inner_text("#summary")
    page.set_input_files("#file",{"name":"bad.json","mimeType":"application/json","buffer":b"{}"})
    page.wait_for_selector("#panel",state="hidden")
    page.set_input_files("#file",str(saved))
    page.wait_for_selector("#panel")
    assert "File" in page.inner_text("#source")
    use("43 billed / 40 received")
    assert "42 → hold" in page.inner_text("#limits")
    for step in ["Replay crash","Lose the reply","Restart worker","Retry same key"]:
        use(step)
    assert "no second write" in page.inner_text("#log")
    use("Try a different customer")
    assert "Denied" in page.inner_text("#log")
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
