# ruff: noqa
import gzip, sys, json

hours = sys.argv[1].split(",")
syms_us = {"btcusd", "xrpusd"}
syms_com = {"btcusdt", "xrpusdt"}
for venue, syms, out in (("binance_us", syms_us, "us.jsonl"), ("binance_com", syms_com, "com.jsonl")):
    with open(out, "w") as o:
        for h in hours:
            import glob

            for f in sorted(glob.glob(f"../../tape/{venue}/20261225/{h}-*.jsonl.gz")):
                for line in gzip.open(f, "rt"):
                    if line.endswith("}}}\n") or line.endswith("}}\n") and '"gap"' in line:
                        if '"gap"' in line:
                            o.write(line)
                            continue
                        i = line.find('"stream":"') + 10
                        j = line.find("@", i)
                        if line[i:j] in syms:
                            o.write(line)
