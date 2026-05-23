#!/usr/bin/env python3
"""Decisive v6 vs v8 test — 100 seeds on the 3 most realistic table types.

50 seeds left field_like (-1171) and adversarial (+1786) within statistical
noise. This run doubles the sample to settle the question.
"""
import subprocess
import re
import statistics
import sys
import time

CANDIDATES = ["v6bot", "v8bot"]
SEEDS = list(range(100))

TABLES = {
    "field_like":     ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "adversarial":    ["{cand}", "nitbot", "stationbot", "overbetbot", "threebetbot", "smallbetbot"],
    "hybrid_strong":  ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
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

print("\n" + "="*78)
print("v6 vs v8 — 100 seeds, three realistic table types")
print("="*78)
print(f"{'table':16s}  {'v6 avg':>9s}  {'v6 med':>9s}  {'v6 busts':>9s}  |  "
      f"{'v8 avg':>9s}  {'v8 med':>9s}  {'v8 busts':>9s}  |  {'diff':>9s}  {'se*':>5s}")
for table_name in TABLES.keys():
    v6 = RESULTS["v6bot"][table_name].get("v6bot", [])
    v8 = RESULTS["v8bot"][table_name].get("v8bot", [])
    v6_busts = sum(1 for x in v6 if x <= -10000)
    v8_busts = sum(1 for x in v8 if x <= -10000)
    # Estimate of SE on the difference (independent samples)
    se = (statistics.pstdev(v6) ** 2 / len(v6) + statistics.pstdev(v8) ** 2 / len(v8)) ** 0.5
    sig = "**" if abs(statistics.mean(v8) - statistics.mean(v6)) > 2 * se else ""
    print(f"{table_name:16s}  "
          f"{statistics.mean(v6):+9.0f}  "
          f"{statistics.median(v6):+9.0f}  "
          f"{v6_busts:4d}/{len(v6):3d}  |  "
          f"{statistics.mean(v8):+9.0f}  "
          f"{statistics.median(v8):+9.0f}  "
          f"{v8_busts:4d}/{len(v8):3d}  |  "
          f"{statistics.mean(v8) - statistics.mean(v6):+9.0f}  "
          f"{int(se):5d} {sig}")
print("** = difference > 2*SE (likely significant at ~95%)")
