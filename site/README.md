# The page

Plain files: `index.html`, `css/`, `fonts/` (Libre Franklin, SIL OFL, a subset of the variable font; the licence is beside it), `js/`, plus `pkg/` and `data/` which `scripts/build_site.sh` makes (the engine as
WebAssembly, and the instrument list). Publish the `site/` folder as it is. No framework: the page is a few small
modules and a canvas, and a framework would only add weight to the one phone-sensitive part.

    scripts/build_site.sh                       # needs the wasm32 target and wasm-bindgen-cli (version in Cargo.lock)
    python3 -m http.server -d site 42050        # then open http://127.0.0.1:42050/

Checks:

    scripts/check_site.sh                       # statistics, page helpers, and page engine == native engine on a generated tape
    uv run python site/tests/stub_results.py /tmp/stub
    python3 site/tests/page_test.py /tmp/stub /tmp/shots   # browser checks (Playwright); some need the live stream

`example/session.json` is what the page plays when the live stream is out of reach. It holds results only.
Rebuild it with `scripts/make_site_example.sh FIXTURE_DIR` (see `scripts/make_fixture.py`).

`example/exploratory.json` is the exploratory record the table and the grey lines of the fan show until the study has results: the plain robot run on each ten-minute stretch of the tape recorded before the study, with a random sample of its fills. It holds results only. Rebuild it with `scripts/make_site_record.py` (see `docs/EXPLORATORY.md`).

The page reads two small files from the `results` branch, `summary.json` and `record.json`, and does no statistics of its own: the intervals and the words yes, no and can't tell are the study's (`python/sortaquant/pagerecord.py` writes the second file when `refresh` runs). `example/exploratory.json` has the same shape. `site/tests/stub_results.py` builds a stand-in branch with the real tools (`add_run`, `refresh`), so the page tests see the real formats.
