"""Optional offline checks for both case studies. Run with python test_reading_browser.py."""
if __name__ == "__main__":
    from lab_check import ROOT, install, shutil, sync_playwright

    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=shutil.which("chromium"))
        for width in (320, 1440):
            page = browser.new_page(java_script_enabled=False, offline=True,
                                    viewport={"width": width, "height": 900})
            install(page)
            for name, expected in (("imprint", ["42", "41", "1"]),
                                   ("trial", ["$0", "$800", "$800", "$800"])):
                page.goto(f"{ROOT}/{name}/index.html")
                assert page.locator("tbody td:last-child").all_inner_texts() == expected
                assert page.locator("summary:visible").count() == 0
                assert page.locator("nav").first.locator("a").count() == 2
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.close()

        page = browser.new_page(offline=True)
        install(page)
        for route, selector in (("imprint/index.html#experiment", "#pallet"),
                                ("trial/index.html#reserveLedger", "#race"),
                                ("trial/index.html#holdout", "#diagnose")):
            page.goto(f"{ROOT}/{route}")
            page.wait_for_selector(selector, timeout=6000)
        browser.close()
