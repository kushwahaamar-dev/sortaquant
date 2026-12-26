"""Browser checks of the page. Run with a Python that has Playwright and scipy:

    python3 site/tests/page_test.py STUB_DIR [SHOTS_DIR]

STUB_DIR comes from stub_results.py. SHOTS_DIR gets screenshots of the states. The live checks need the real
Binance.US stream; the blocked checks need none. Prints one line per check and exits non-zero if any failed.
"""

import functools
import http.server
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, Route, sync_playwright
from scipy import stats

SITE = Path(__file__).resolve().parent.parent
STUB = Path(sys.argv[1])
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
PORT = 42051
BASE = f"http://127.0.0.1:{PORT}/"
RESULTS = "https://raw.githubusercontent.com/kushwahaamar-dev/sortaquant/results/"
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def serve() -> None:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

    handler = functools.partial(Quiet, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def stub_routes(page: Page | BrowserContext, mode: str) -> None:
    cors = {"access-control-allow-origin": "*"}  # what raw.githubusercontent.com sends

    def handle(route: Route) -> None:
        rel = route.request.url.removeprefix(RESULTS)
        if mode == "missing":
            route.fulfill(status=404, body="404: Not Found", headers=cors)
        elif mode == "down":
            route.abort()
        elif (STUB / rel).exists():
            route.fulfill(
                status=200, content_type="application/json", body=(STUB / rel).read_text(), headers=cors
            )
        else:
            route.fulfill(status=404, body="404", headers=cors)

    page.route(RESULTS + "**", handle)


def minus(v: float, digits: int = 1) -> str:
    text = f"{abs(v):.{digits}f}"
    zero = float(text) == 0
    return ("" if zero else "\u2212" if v < 0 else "+") + text


def interval_text(xs: list[float], looks: int, digits: int = 1) -> str:
    n = len(xs)
    mean = sum(xs) / n
    if n < 2:
        return f"{minus(mean, digits)}no interval yet"
    sd = (sum((x - mean) ** 2 for x in xs) / (n - 1)) ** 0.5
    half = stats.t.ppf(1 - 0.05 / (2 * looks), n - 1) * sd / n**0.5
    return f"{minus(mean, digits)}{minus(mean - half, digits)} to {minus(mean + half, digits)}"


def expected_table() -> dict[str, dict[str, str]]:
    """Recomputes the table from the stub files with no code from the page."""
    index = json.loads((STUB / "index.json").read_text())
    sessions = [json.loads((STUB / e["path"]).read_text()) for e in index["sessions"]]
    day = lambda s: time.strftime("%Y-%m-%d", time.gmtime(s["start_us"] / 1e6))  # noqa: E731
    days = sorted({day(s) for s in sessions})
    symbols = sorted({p["symbol"] for s in sessions for p in s["pairs"]})
    per_pair: dict[str, dict[str, Any]] = {}
    for sym in symbols:
        nets, mo1s, fills = [], [], 0
        for d in days:
            todays = [s for s in sessions if day(s) == d and any(p["symbol"] == sym for p in s["pairs"])]
            if not todays:
                continue
            nets.append(
                sum(float(p["net_quote"]) for s in todays for p in s["pairs"] if p["symbol"] == sym) * 100
            )
            marks = [
                f["markout_own_bp"][1]
                for s in todays
                for f in s["fills"]
                if f["pair"] == sym and f["kind"] == "maker" and f["markout_own_bp"][1] is not None
            ]
            if marks:
                mo1s.append(sum(marks) / len(marks))
            fills += sum(p["maker_fills"] for s in todays for p in s["pairs"] if p["symbol"] == sym)
        per_pair[sym] = {"nets": nets, "mo1": mo1s, "fills": fills, "days": len(nets)}
    looks = sum(1 for v in per_pair.values() if v["days"] >= 2) or 1
    out: dict[str, dict[str, str]] = {}
    for sym, v in per_pair.items():
        out[sym] = {
            "fills": f"{v['fills']:,}",
            "days": str(v["days"]),
            "mo1": interval_text(v["mo1"], looks) if v["mo1"] else "\u2013",
            "net": interval_text(v["nets"], looks),
        }
    totals = [
        sum(
            sum(float(p["net_quote"]) for s in sessions if day(s) == d for p in s["pairs"]) * 100 for _ in [0]
        )
        for d in days
    ]
    out["ALL"] = {
        "fills": f"{sum(v['fills'] for v in per_pair.values()):,}",
        "days": str(len(days)),
        "net": interval_text(totals, 1),
    }
    return out


def cell_text(row: Any, field: str) -> str:
    return (
        re.sub(r"\s+", "", row.locator(f'[data-field="{field}"]').inner_text())
        .replace("bp", "")
        .replace("\u00a2", "")
    )


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text).replace("bp", "").replace("\u00a2", "")


def shot(page: Page, name: str, **kw: Any) -> None:
    if SHOTS:
        page.screenshot(path=str(SHOTS / name), **kw)


def numbers_match(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "ok")
    page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
    page.goto(BASE + "?example=1")
    page.wait_for_function(
        "/sessions on/.test(document.querySelector('#record-status').textContent)", timeout=60000
    )
    want = expected_table()
    status = page.inner_text("#record-status")
    check("record status counts sessions and days", status.startswith("4 sessions on 3 days"), status)
    bad = []
    for sym, fields in want.items():
        row = page.locator("tr.all" if sym == "ALL" else f'tr[data-pair="{sym}"]')
        if row.count() != 1:
            bad.append(f"{sym}: row missing")
            continue
        for field, text in fields.items():
            got = norm(row.locator(f'[data-field="{field}"]').inner_text())
            if got != norm(text):
                bad.append(f"{sym}.{field}: page {got!r} vs file {norm(text)!r}")
    # Three days is fewer than the eight a pair needs to be tested, so the page must say so instead of
    # printing an interval for it.
    thin = [m for m in bad if ".net: page 'toothintotest" in m]
    bad = [m for m in bad if m not in thin]
    check("table numbers equal the result files", not bad and len(want) == 4, "; ".join(bad))
    check(
        "pairs filled on fewer days than the rule needs are marked too thin", len(thin) == 3, "; ".join(thin)
    )
    check("header says per day for real results", page.text_content("#result-head") == "Result per day")
    shot(page, "t-record.png", full_page=True)
    ctx.close()


def missing_and_down(browser: Browser) -> None:
    for mode, words in [("missing", "does not exist yet"), ("down", "could not be reached")]:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        stub_routes(page, mode)
        page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
        page.goto(BASE + "?example=1")
        page.wait_for_function(
            f"document.querySelector('#record-status').textContent.includes({json.dumps(words)})",
            timeout=15000,
        )
        check(
            f"results {mode}: says so and labels the exploratory record",
            "not part of the study" in page.inner_text("#record-status")
            and "exploratory record" in page.inner_text("#record-status"),
        )
        check(
            f"results {mode}: no per-day claim", page.text_content("#result-head") == "Result per 10 minutes"
        )
        if mode == "missing":
            page.evaluate("document.querySelector('details.data').open = true")
            page.wait_for_timeout(500)
            row = page.inner_text("#fan-table tbody tr:nth-child(2)")
            count = re.search(r"([\d,]+) fills\s*$", row)
            check(
                "exploratory record behind the fan holds more than a handful of fills",
                bool(count) and int(count.group(1).replace(",", "")) > 100,
                row,
            )
            check("a one-line answer is on the first screen", len(page.inner_text("#answer")) > 40)
            shot(page, "t-results-missing.png", full_page=True)
        ctx.close()


def blocked_stream(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "missing")
    page.goto(BASE)
    page.evaluate("1")
    ctx.close()
    blocked = browser_with_rules()
    ctx = blocked.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "missing")
    page.goto(BASE)
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('computed example')", timeout=30000
    )
    check("blocked socket: computed example is announced", "not live" in page.inner_text("#status"))
    time.sleep(6)
    check(
        "blocked socket: example fills appear in the fan",
        "fills so far" in page.inner_text("#status")
        and int(re.search(r"(\d+) of", page.inner_text("#status")).group(1)) > 0,
    )  # type: ignore[union-attr]
    shot(page, "t-blocked.png")
    check("blocked socket: sentence says nothing is live", "not running" in page.inner_text("#sentence"))
    ctx.close()
    blocked.close()


_pw: Any = None


def browser_with_rules() -> Browser:
    return _pw.chromium.launch(
        args=[
            "--host-resolver-rules=MAP stream.binance.us ~NOTFOUND, MAP data-stream.binance.vision ~NOTFOUND"
        ]
    )


def old_browser(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "missing")
    page.add_init_script("delete window.WebAssembly")
    page.goto(BASE)
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('computed example')", timeout=15000
    )
    check("no WebAssembly: says what is missing", "cannot run WebAssembly" in page.inner_text("#status"))
    check("no WebAssembly: options explain themselves", "needs WebAssembly" in page.inner_text("#hint-brain"))
    shot(page, "t-old-browser.png")
    ctx.close()


def live_states(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    page = ctx.new_page()
    stub_routes(page, "missing")
    page.add_init_script(
        "window.__ws = []; const O = WebSocket;"
        "window.WebSocket = function (u, p) { const s = new O(u, p); window.__ws.push(s); return s; };"
        "window.WebSocket.prototype = O.prototype;"
    )
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.wait_for_function(
        "/Your session: [1-9]/.test(document.querySelector('#status').textContent)", timeout=60000
    )
    check("live: first fill arrives and the status counts it", True)
    shot(page, "t-live-first.png")
    page.locator("#fan").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    check(
        "keyboard: arrow keys move the fan readout",
        "1 s after a fill" in page.inner_text("#fan-readout"),
        page.inner_text("#fan-readout"),
    )
    summary = page.text_content("#fan-summary") or ""
    check("screen reader: fan has a text summary", len(summary) > 40 and "Fan chart" in summary, summary)
    page.keyboard.press("Escape")
    # connection lost
    page.evaluate("window.__ws.forEach((s) => s.close())")
    page.wait_for_function(
        "/dropped|Connecting/.test(document.querySelector('#status').textContent)", timeout=10000
    )
    check("connection lost: says so", True)
    page.wait_for_function(
        "/Your session: \\d+ fill/.test(document.querySelector('#status').textContent)", timeout=40000
    )
    check("connection lost: reconnects by itself", True)
    # sleeping tab
    page.evaluate(
        "Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});"
        "document.dispatchEvent(new Event('visibilitychange'))"
    )
    page.wait_for_function("document.querySelector('#status').textContent.includes('Paused')", timeout=5000)
    check("hidden tab: paused with a sentence", "Paused" in page.inner_text("#sentence"))
    page.evaluate(
        "Object.defineProperty(document, 'hidden', {configurable: true, get: () => false});"
        "document.dispatchEvent(new Event('visibilitychange'))"
    )
    page.wait_for_function("!document.querySelector('#status').textContent.includes('Paused')", timeout=15000)
    check("hidden tab: resumes", True)
    check("no script errors", not errors, "; ".join(errors))
    ctx.close()


def quiet_pair(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "missing")
    # With the example and exploratory records every pair has a record, so take them away.
    page.route("**/example/*.json", lambda route: route.fulfill(status=404, body="404"))
    page.goto(BASE + "?pair=ALGOUSDT")
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('Waiting for the first fill')", timeout=30000
    )
    text = page.inner_text("#status")
    check(
        "quiet pair: says there is no record and fills can take minutes",
        "no record for this pair" in text and "minutes" in text,
        text,
    )
    shot(page, "t-quiet.png")
    ctx.close()


def sizes_and_themes(browser: Browser) -> None:
    for w, h in [(360, 740), (768, 900), (1280, 900), (2560, 1300)]:
        for scheme in ("light", "dark"):
            ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)  # type: ignore[arg-type]
            page = ctx.new_page()
            stub_routes(page, "ok")
            page.goto(BASE)
            time.sleep(8)
            width = page.evaluate("document.documentElement.scrollWidth")
            check(f"{w}px {scheme}: no sideways scrolling", width <= w, f"scrollWidth {width}")
            if w == 360:
                caption = page.evaluate(
                    "document.querySelector('#record-caption').getBoundingClientRect().width"
                )
                check(
                    f"{w}px {scheme}: the table caption uses the full width",
                    caption > 0.8 * w,
                    f"{caption}px",
                )
            shot(page, f"t-{w}-{scheme}.png")
            ctx.close()


def main() -> None:
    global _pw
    only = os.environ.get("ONLY")
    serve()
    with sync_playwright() as pw:
        _pw = pw
        browser = pw.chromium.launch()
        steps = [
            numbers_match,
            missing_and_down,
            old_browser,
            blocked_stream,
            quiet_pair,
            live_states,
            sizes_and_themes,
        ]
        for step in steps:
            if not only or step.__name__ == only:
                step(browser)
        browser.close()
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    sys.exit(1 if failures else 0)


main()
