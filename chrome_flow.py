"""Optional end-to-end checks for synthetic data on an isolated CI runner.

Uses the runner's matching Chrome and ChromeDriver. This is deliberately
separate from the offline unit tests and accepts no remote host or credentials.
"""

import base64
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "dist" / "browser"
HOST = "127.0.0.1"


class Driver:
    def __init__(self, port, width):
        self.port = port
        self.base = ""
        self.width = width

    def command(self, path, body=None, method=None):
        con = HTTPConnection(HOST, self.port, timeout=25)
        try:
            con.request(
                method or ("GET" if body is None else "POST"),
                self.base + path,
                json.dumps(body) if body is not None else None,
                {"Content-Type": "application/json"},
            )
            res = con.getresponse()
            value = json.loads(res.read())["value"]
            if res.status >= 400:
                raise RuntimeError(str(value.get("message", value))[:400])
            return value
        finally:
            con.close()

    def start(self, port, page=None):
        self.prefix = "offline-" if page else ""
        self.downloads = TemporaryDirectory(prefix="browser-check-")
        options = {
            "args": [
                "--headless",
                "--no-first-run",
                "--disable-background-networking",
                "--force-prefers-reduced-motion",
                "--window-size=1440,1000",
            ],
            "prefs": {
                "download.default_directory": self.downloads.name,
                "download.prompt_for_download": False,
            },
            "mobileEmulation": {
                "deviceMetrics": {
                    "width": self.width,
                    "height": 900,
                    "pixelRatio": 1,
                    "mobile": self.width < 600,
                    "touch": self.width < 600,
                }
            },
        }
        session = self.command(
            "/session",
            {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "chrome",
                        "goog:chromeOptions": options,
                        "goog:loggingPrefs": {"browser": "ALL"},
                    }
                }
            },
        )
        self.base = "/session/" + session["sessionId"]
        self.command(
            "/goog/cdp/execute",
            {
                "cmd": "Browser.setDownloadBehavior",
                "params": {"behavior": "allow", "downloadPath": self.downloads.name},
            },
        )
        if page:
            self.command("/goog/cdp/execute", {"cmd": "Network.enable", "params": {}})
            self.command(
                "/goog/cdp/execute",
                {
                    "cmd": "Network.emulateNetworkConditions",
                    "params": {
                        "offline": True,
                        "latency": 0,
                        "downloadThroughput": 0,
                        "uploadThroughput": 0,
                    },
                },
            )
            self.command("/url", {"url": page.resolve().as_uri()})
            if self.inspect("return navigator.onLine || location.protocol !== 'file:'"):
                raise AssertionError("Expected the offline file edition")
        else:
            self.command("/url", {"url": f"http://{HOST}:{port}/"})

    def inspect(self, script, *args):
        return self.command("/execute/sync", {"script": script, "args": args})

    def wait(self, selector, contains=""):
        until = monotonic() + 14
        while monotonic() < until:
            if self.inspect(
                """const el=document.querySelector(arguments[0]);
              return !!el && !el.disabled && el.getClientRects().length>0 &&
                el.textContent.includes(arguments[1]);""",
                selector,
                contains,
            ):
                return
            sleep(0.08)
        visible = self.inspect("return document.body.innerText.slice(0,650)")
        raise AssertionError(
            f"{selector} did not show {contains!r}. Visible text {visible}"
        )

    def click(self, selector):
        self.wait(selector)
        ident = self.command("/element", {"using": "css selector", "value": selector})
        self.command(
            "/element/" + ident["element-6066-11e4-a52e-4f735466cecf"] + "/click", {}
        )

    def download(self, selector, pattern):
        folder = Path(self.downloads.name)
        previous = set(folder.glob(pattern))
        self.click(selector)
        until = monotonic() + 10
        while monotonic() < until:
            files = set(folder.glob(pattern)) - previous
            if len(files) == 1:
                file = files.pop()
                if (
                    file.is_file()
                    and not file.is_symlink()
                    and 0 < file.stat().st_size <= 1048576
                ):
                    raw = file.read_bytes()
                    print(
                        f"Downloaded {file.name} at {self.width}px, {len(raw)} bytes",
                        flush=True,
                    )
                    return raw
            sleep(0.08)
        raise AssertionError(f"No complete {pattern} download")

    def upload_fixture(self, selector):
        self.wait(selector)
        ident = self.command("/element", {"using": "css selector", "value": selector})
        self.command(
            "/element/" + ident["element-6066-11e4-a52e-4f735466cecf"] + "/value",
            {"text": str(ROOT / "workflow.sample.json")},
        )

    def capture(self, name):
        actual, page = self.inspect(
            "return [innerWidth,document.documentElement.scrollWidth]"
        )
        name = self.prefix + name
        file = OUTPUT / f"{self.width}-{name}.png"
        file.write_bytes(base64.b64decode(self.command("/screenshot"), validate=True))
        print(f"Checked {name} at {actual}px, document {page}px", flush=True)
        if "--previews" in sys.argv and name != "failure":
            # Optional self-contained README assets from the public synthetic flow.
            data = self.command(
                "/goog/cdp/execute",
                {
                    "cmd": "Page.captureScreenshot",
                    "params": {"format": "jpeg", "quality": 86},
                },
            )["data"]
            file.with_suffix(".jpg").write_bytes(base64.b64decode(data, validate=True))
        if actual != self.width or page > actual + 1:
            raise AssertionError("Unexpected viewport or horizontal overflow")

    def finish(self):
        try:
            if self.base:
                self.command("", method="DELETE")
        finally:
            self.downloads.cleanup()

    def check_console(self):
        problems = [
            x["message"][:220]
            for x in self.command("/se/log", {"type": "browser"})
            if x["level"] == "SEVERE"
        ]
        if problems:
            raise AssertionError(problems)


def live(process, port):
    until = monotonic() + 15
    while monotonic() < until and process.poll() is None:
        try:
            with socket.create_connection((HOST, port), timeout=1):
                return
        except OSError:
            sleep(0.08)
    raise RuntimeError(f"Cannot start loopback service {port}")


def check(port, exercise, *, edition=None):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pages = [None]
    if edition:
        name, build = edition
        path = OUTPUT.parent / (name + ".html")
        path.write_text(build(), encoding="utf-8")
        pages.append(path)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        driver_port = sock.getsockname()[1]
    services = []
    try:
        for endpoint, args in [
            (port, [sys.executable, "-S", "-B", "app.py"]),
            (driver_port, ["chromedriver", f"--port={driver_port}"]),
        ]:
            services.append(subprocess.Popen(args, cwd=ROOT))
            live(services[-1], endpoint)
        for page, width in [(p, w) for p in pages for w in (1440, 390)]:
            driver = Driver(driver_port, width)
            try:
                driver.start(port, page)
                exercise(driver)
                driver.check_console()
            except Exception:
                if driver.base:
                    try:
                        driver.capture("failure")
                    except Exception:
                        pass
                raise
            finally:
                driver.finish()
    finally:
        for process in reversed(services):
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
