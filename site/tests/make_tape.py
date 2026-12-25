"""Writes a generated tape and the engine's own replay of it, for the page's test to compare with."""

import json
import sys
from pathlib import Path

from sortaquant import generate_test_tape, replay_lines

out = Path(sys.argv[1])
config = json.dumps({"pairs": ["BTCUSD", "ETHUSDT"]})
us, com = generate_test_tape(["BTCUSD", "ETHUSDT", "USDCUSD"], 3000, 7)
native = replay_lines(config, "web-test", us, com)
out.write_text(json.dumps({"config": config, "us": us, "com": com, "native": json.loads(native)}))
