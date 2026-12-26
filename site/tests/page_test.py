"""Browser checks of the page. Run with a Python that has Playwright:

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


def expected_table() -> dict[str, dict[str, str]]:
    """What the table should say, from record.json, which is what the study's own code wrote."""
    record = json.loads((STUB / "record.json").read_text())

    def net(row: dict[str, Any]) -> str:
        e = row.get("estimate")
        if not e:
            return "\u2013"
        return f"{minus(e['bp'], 2)} bp{minus(e['lo'], 2)} to {minus(e['hi'], 2)}"

    def call(row: dict[str, Any]) -> str:
        word = calls[row["result"]]
        return f"{word}traded on {row['active_units']} days only" if row["result"] == "too thin" else word

    calls = {"yes": "Yes", "no": "No", "cant_tell": "Can\u2019t tell", "too thin": "Too few days to test"}
    out: dict[str, dict[str, str]] = {}
    for p in record["pairs"]:
        out[p["symbol"]] = {
            "fills": f"{p['fills']:,}{p['bursts']:,} bursts",
            "net": net(p),
            "call": call(p),
        }
    a = record["all"]
    out["ALL"] = {"fills": f"{a['fills']:,}{a['bursts']:,} bursts", "net": net(a), "call": call(a)}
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
    requested: list[str] = []
    page.on("request", lambda r: requested.append(r.url) if r.url.startswith(RESULTS) else None)
    page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
    page.goto(BASE + "?example=1")
    page.wait_for_function(
        "/sessions on/.test(document.querySelector('#record-status').textContent)", timeout=60000
    )
    want = expected_table()
    status = page.inner_text("#record-status")
    check("record status counts sessions and days", status.startswith("4 sessions on 3 days"), status)
    check(
        "the page reads two small files, not one per session",
        sorted(u.removeprefix(RESULTS) for u in requested) == ["record.json", "summary.json"],
        str(requested),
    )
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
    check("table numbers equal record.json", not bad and len(want) == 4, "; ".join(bad))
    summary = json.loads((STUB / "summary.json").read_text())
    check(
        "the study's own verdict sentence is shown, not one the page made up",
        summary["verdict_text"] in page.inner_text("#answer").replace("\n", " "),
        page.inner_text("#answer"),
    )
    check(
        "the page says the verdict is not final",
        "final verdict comes on 15 January 2027" in page.inner_text("#answer-sub"),
        page.inner_text("#answer-sub"),
    )
    shot(page, "t-record.png", full_page=True)
    ctx.close()


def first_screen(browser: Browser) -> None:
    for w, h, limit in [(1280, 800, 330), (390, 844, 450)]:
        ctx = browser.new_context(viewport={"width": w, "height": h})
        page = ctx.new_page()
        stub_routes(page, "missing")
        page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
        page.goto(BASE)
        page.wait_for_function("document.querySelector('#answer').textContent.length > 20", timeout=20000)
        top = page.evaluate("document.querySelector('#fan').getBoundingClientRect().top")
        check(f"{w}px: the fan starts within {limit}px of the top", top < limit, f"{top}px")
        answer = page.inner_text("#answer")
        check(
            f"{w}px: the one-line answer is plain and says cents per 100 dollars",
            answer.startswith("So far") and "cents on every 100 dollars it traded" in answer,
            answer,
        )
        weight = page.evaluate("getComputedStyle(document.querySelector('#answer')).fontWeight")
        check(f"{w}px: the answer is not bold", int(weight) < 600, str(weight))
        check(
            f"{w}px: the slow-robot note is on the page",
            "slow and simple" in page.inner_text("#scope"),
        )
        footer = page.inner_text("footer")
        check(f"{w}px: the footer does not say nothing is stored", "nothing is stored" not in footer)
        ctx.close()


def missing_and_down(browser: Browser) -> None:
    for mode, words in [("missing", "first session is not in yet"), ("down", "could not be reached")]:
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
            f"results {mode}: says so and labels the practice record",
            "not part of the study" in page.inner_text("#record-status")
            and "practice record" in page.inner_text("#record-status"),
        )
        check(
            f"results {mode}: the table is in stretches, not days",
            page.locator("#record-caption").inner_text().startswith("Practice"),
        )
        if mode == "missing":
            page.evaluate("document.querySelector('details.data').open = true")
            page.wait_for_timeout(500)
            row = page.inner_text("#fan-table tbody tr:nth-child(2)")
            count = re.search(r"([\d,]+) trades\s*$", row)
            check(
                "practice record behind the chart holds more than a handful of trades",
                bool(count) and int(count.group(1).replace(",", "")) > 100,
                row,
            )
            check("a one-line answer is on the first screen", len(page.inner_text("#answer")) > 40)
            shot(page, "t-results-missing.png", full_page=True)
        ctx.close()


def pale_lines(browser: Browser) -> None:
    """A pair with no record still gets pale recorded lines and an honest label until its first trade."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "missing")
    page.route("**/example/exploratory.json", lambda route: route.fulfill(status=404, body="404"))
    page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
    page.goto(BASE + "?pair=ALGOUSDT")
    page.wait_for_function(
        "document.querySelector('#fan-summary').textContent.includes('Pale lines')", timeout=20000
    )
    text = page.inner_text("#fan-summary")
    check(
        "no record for the pair: the pale lines are named, with the date and the busiest pair",
        "ten minutes recorded on 25 December 2026" in text and "the busiest pair there" in text,
        text,
    )
    shot(page, "t-pale.png")
    ctx.close()


def record_strip(browser: Browser) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    stub_routes(page, "ok")
    page.route(re.compile(r"wss?://.*"), lambda r: r.abort())
    page.clock.set_fixed_time("2026-12-28T00:00:00Z")
    page.goto(BASE + "?example=1")
    marks = "document.querySelectorAll('#strip .slot[data-index]').length > 0"
    page.wait_for_function(marks, timeout=20000)
    drawn = page.locator("#strip .slot[data-index]").count()
    check("strip: one mark for each of the 80 sessions", drawn == 80, str(drawn))
    status = "/sessions on/.test(document.querySelector('#record-status').textContent)"
    page.wait_for_function(status, timeout=20000)
    check(
        "strip: marks up to the last recorded session are in, later ones not yet",
        page.locator("#strip .slot.in").count() == 5 and page.locator("#strip .slot.ahead").count() > 60,
        str(page.locator("#strip .slot.in").count()),
    )
    page.locator("#strip .slot.in").first.focus()
    readout = page.inner_text("#strip-readout")
    check("strip: focusing a mark tells its time", "UTC: inside the record" in readout, readout)
    check(
        "strip: the readout links the day on GitHub",
        (page.locator("#strip-readout a").get_attribute("href") or "").startswith(
            "https://github.com/kushwahaamar-dev/sortaquant/tree/results/sessions/"
        ),
    )
    page.keyboard.press("ArrowDown")
    check(
        "strip: arrow keys move between marks",
        page.evaluate("document.activeElement.dataset.index") == "1",
    )
    shot(page, "t-strip.png", full_page=True)
    for width in (320, 360, 390, 768, 1280):
        page.set_viewport_size({"width": width, "height": 844})
        off = page.evaluate(
            """() => {
                const days = [...document.querySelectorAll('#strip .day')].map((day) =>
                    [...day.querySelectorAll('.slot')].map((s) => Math.round(s.getBoundingClientRect().top)));
                return days.filter((tops) => tops.some((top, i) => top !== days[0][i])).length;
            }"""
        )
        check(f"strip: marks stand beside their times at {width} px", off == 0, f"{off} days are off")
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
        "trades so far" in page.inner_text("#status")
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
    note = page.inner_text("#strategy-note")
    check("no WebAssembly: options explain themselves", "need WebAssembly" in note)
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
    page.locator("#fan").focus()
    page.keyboard.press("ArrowRight")
    few = page.inner_text("#fan-readout")
    check(
        "live: no average is claimed from a handful of fills",
        "drawn from ten" in few,
        few,
    )
    page.keyboard.press("Escape")
    shot(page, "t-live-first.png")
    page.locator("#fan").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    check(
        "keyboard: arrow keys move the fan readout",
        "1 s after a trade" in page.inner_text("#fan-readout"),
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
        "/Your session: \\d+ trade/.test(document.querySelector('#status').textContent)", timeout=40000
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
        "document.querySelector('#status').textContent.includes('Waiting for the first trade')", timeout=30000
    )
    text = page.inner_text("#status")
    check(
        "quiet pair: says there is no record and trades can take minutes",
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
            first_screen,
            missing_and_down,
            old_browser,
            blocked_stream,
            quiet_pair,
            pale_lines,
            record_strip,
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
