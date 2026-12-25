// Runs the engine as WebAssembly under Node and checks it writes the same bytes as Rust and Python.
// Usage: node wasm_same.mjs <wasm-bindgen output dir> <golden hash file>
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const [dir, goldenFile] = process.argv.slice(2);
const wasm = createRequire(import.meta.url)(`${dir}/web.js`);
const golden = readFileSync(goldenFile, "utf8").trim();
const sha = (text) => createHash("sha256").update(text).digest("hex");

const { us, com } = JSON.parse(wasm.generate_test_tape(["BTCUSD", "ETHUSDT", "USDCUSD"], 3000, 7n));
const replayed = wasm.replay_lines("{}", "test-hash", us, com);
if (sha(replayed) !== golden) throw new Error(`wasm replay gives ${sha(replayed)}, expected ${golden}`);

// The live path: one line at a time in receive order, the clock moved on before every line.
const micros = (line) => BigInt(/"r": ?(\d+)/.exec(line)[1]) / 1000n;
const lines = [...us.map((line) => ["us", line]), ...com.map((line) => ["com", line])];
lines.sort((a, b) => (micros(a[1]) < micros(b[1]) ? -1 : micros(a[1]) > micros(b[1]) ? 1 : 0));
const session = new wasm.Session("{}", "test-hash");
for (const [venue, line] of lines) {
  session.tick(Number(micros(line)));
  session.feed_line(venue, line);
}
const live = session.finish();
if (live !== replayed) throw new Error("a live wasm session gives different bytes from the wasm replay");

const reasons = JSON.parse(wasm.reason_sentences());
if (reasons.length !== 12) throw new Error("expected 12 reasons");
console.log(`wasm replay and live session both give ${sha(replayed)}`);
