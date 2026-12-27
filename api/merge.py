#!/usr/bin/env python3
"""Merges the two blocks of 3 rounds (min, median and max are the 3 values) into one results.json."""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
blocks = [json.loads((HERE / f"results-block{i}.json").read_text()) for i in (1, 2)]
out = {}
for key, fields in blocks[0].items():
    for field in fields:
        v = [b[key][field][x] for b in blocks for x in ("min", "med", "max")]
        out.setdefault(key, {})[field] = {"med": statistics.median(v), "min": min(v), "max": max(v)}
(HERE / "results.json").write_text(json.dumps(out, indent=1))
