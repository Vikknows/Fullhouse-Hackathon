#!/usr/bin/env python3
"""v8 vs v9 — mixed ecology 5-table 80 seeds.

Tests the v9 hypothesis: opponent-aware c-bet-raise discipline helps in
hybrid_strong / adversarial tables without hurting field_like or reference.
"""
import subprocess
import re
import statistics
import sys
import time

CANDIDATES = ["v8bot", "v9bot"]
SEEDS = list(range(80))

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
        if (i + 1) % 20 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(SEEDS) - i - 1)
            print(f"    {i+1}/{len(SEEDS)} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


for cand in CANDIDATES:
    RESULTS[cand] = {}
    for table_name, bots in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {table_name}\n{'='*70}")
        sys.stdout.flush()
        deltas = run_table(cand, table_name, bots)
        RESULTS[cand][table_name] = deltas
        my = deltas.get(cand, [])
        wins = sum(1 for x in my if x > 0)
        busts = sum(1 for x in my if x <= -10000)
        print(f"  {cand}: avg={statistics.mean(my):+7.0f}  med={statistics.median(my):+7.0f}"
              f"  std={statistics.pstdev(my):6.0f}  wins={wins}/{len(my)}  busts={busts}/{len(my)}")

print("\n" + "="*86)
print(f"{'table':18s}  {'v8 avg':>9s}  {'v8 med':>9s}  {'v8 busts':>9s}  |  "
      f"{'v9 avg':>9s}  {'v9 med':>9s}  {'v9 busts':>9s}  |  {'diff':>9s}  {'2*SE':>6s}")
for table_name in TABLES.keys():
    v8 = RESULTS["v8bot"][table_name].get("v8bot", [])
    v9 = RESULTS["v9bot"][table_name].get("v9bot", [])
    if not v8 or not v9:
        continue
    v8_busts = sum(1 for x in v8 if x <= -10000)
    v9_busts = sum(1 for x in v9 if x <= -10000)
    se = (statistics.pstdev(v8) ** 2 / len(v8) + statistics.pstdev(v9) ** 2 / len(v9)) ** 0.5
    diff = statistics.mean(v9) - statistics.mean(v8)
    sig = "**" if abs(diff) > 2 * se else ""
    print(f"{table_name:18s}  "
          f"{statistics.mean(v8):+9.0f}  "
          f"{statistics.median(v8):+9.0f}  "
          f"{v8_busts:4d}/{len(v8):3d}  |  "
          f"{statistics.mean(v9):+9.0f}  "
          f"{statistics.median(v9):+9.0f}  "
          f"{v9_busts:4d}/{len(v9):3d}  |  "
          f"{diff:+9.0f}  "
          f"{int(2*se):6d} {sig}")
