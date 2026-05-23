#!/usr/bin/env python3
"""Mixed-ecology evaluation suite.

Runs each candidate (v6, v8) across five table types on the SAME seeds.
This gives apples-to-apples comparison while exercising the full bot
ecosystem: references, prior versions, adversarial bots, and mixed fields.

Table types:
  1. reference            — candidate + 4 repo refs + stationbot
  2. version_cannibal     — candidate + v5/v3/v1 + shark + aggressor
  3. field_like           — candidate + 4 refs + stationbot
                            (main qualifier proxy)
  4. adversarial          — candidate + 5 adversarial bots
  5. hybrid_strong        — candidate + v5 + threebet + overbet + shark + station
                            (approximates strong-bot field)
"""
import subprocess
import re
import statistics
import sys
import time

CANDIDATES = ["v6bot", "v8bot"]
SEEDS = list(range(50))

TABLES = {
    "reference":         ["{cand}", "template", "shark", "aggressor", "mathematician", "stationbot"],
    "version_cannibal":  ["{cand}", "v5bot", "v3bot", "v1bot", "shark", "aggressor"],
    "field_like":        ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "adversarial":       ["{cand}", "nitbot", "stationbot", "overbetbot", "threebetbot", "smallbetbot"],
    "hybrid_strong":     ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}

RESULTS = {}


def parse_match(out, names):
    res = {}
    for line in out.split('\n'):
        m = re.match(r'\s*(\w+)\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m and m.group(1) in names:
            res[m.group(1)] = int(m.group(3).replace(' ', ''))
    return res


def run_table(cand, table_name, bots):
    folders = [b.format(cand=cand) for b in bots]
    names = set(folders)
    deltas = {b: [] for b in folders}
    t0 = time.time()
    for i, s in enumerate(SEEDS):
        cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in folders] + [
            "--hands", "400", "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        res = parse_match(r.stdout, names)
        for b, d in res.items():
            deltas[b].append(d)
        if (i + 1) % 25 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(SEEDS) - i - 1)
            print(f"    seed {s+1}/{len(SEEDS)} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


for cand in CANDIDATES:
    RESULTS[cand] = {}
    for table_name, bots in TABLES.items():
        print(f"\n{'='*70}")
        print(f"{cand} on {table_name}  ({len(SEEDS)} seeds)")
        print(f"{'='*70}")
        sys.stdout.flush()
        deltas = run_table(cand, table_name, bots)
        RESULTS[cand][table_name] = deltas
        # Print this table's summary
        for b, vals in deltas.items():
            if not vals:
                continue
            wins = sum(1 for x in vals if x > 0)
            busts = sum(1 for x in vals if x <= -10000)
            print(f"  {b:18s} avg={statistics.mean(vals):+7.0f}  "
                  f"median={statistics.median(vals):+7.0f}  "
                  f"std={statistics.pstdev(vals):6.0f}  "
                  f"wins={wins:2d}/{len(vals)}  busts={busts:2d}/{len(vals)}")


# Final headline comparison: v6 vs v8 on each table
print("\n" + "="*70)
print("HEAD-TO-HEAD: v6 vs v8 by table (same seeds, candidate's own line only)")
print("="*70)
print(f"{'table':18s}  {'v6 avg':>9s}  {'v6 med':>9s}  {'v6 bust':>9s}  |  {'v8 avg':>9s}  {'v8 med':>9s}  {'v8 bust':>9s}  |  {'diff_avg':>9s}")
for table_name in TABLES.keys():
    v6 = RESULTS["v6bot"][table_name].get("v6bot", [])
    v8 = RESULTS["v8bot"][table_name].get("v8bot", [])
    if not v6 or not v8:
        continue
    v6_busts = sum(1 for x in v6 if x <= -10000)
    v8_busts = sum(1 for x in v8 if x <= -10000)
    print(f"{table_name:18s}  "
          f"{statistics.mean(v6):+9.0f}  "
          f"{statistics.median(v6):+9.0f}  "
          f"{v6_busts:4d}/{len(v6):3d}  |  "
          f"{statistics.mean(v8):+9.0f}  "
          f"{statistics.median(v8):+9.0f}  "
          f"{v8_busts:4d}/{len(v8):3d}  |  "
          f"{statistics.mean(v8) - statistics.mean(v6):+9.0f}")
