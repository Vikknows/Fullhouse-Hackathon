#!/usr/bin/env python3
"""Anti-v9 evaluation suite.

A) HU 50 seeds vs each of the 7 red-team bots (350 matches total)
B) Anti-v9 6-max table 100 seeds — 5 red-team bots + v9
C) Mixed strong 6-max 100 seeds — solverishtagbot + smartthreebetbot + overbetbot + shark + station + v9
D) Field_like 200 seeds — v9 + 4 refs + stationbot (high-precision baseline)

Reports avg, median, std, wins, busts per scenario.
"""
import subprocess
import re
import statistics
import sys
import time

RED_TEAM = ["smartthreebetbot", "credibleriverpressurebot", "earlycheckraisevaluebot",
            "solverishtagbot", "trapstationbot", "shortstackjambot", "mirrorv9lite"]


def parse_match(out, names):
    res = {}
    for line in out.split('\n'):
        m = re.match(r'\s*(\w+)\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m and m.group(1) in names:
            res[m.group(1)] = int(m.group(3).replace(' ', ''))
    return res


def run_match(bots, seed, hands=400):
    cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in bots] + [
        "--hands", str(hands), "--seed", str(seed)
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    return parse_match(r.stdout, set(bots))


# ===== A) HU vs each red-team bot =====
print("="*78)
print("A) HU 50 seeds — v9 vs each red-team bot")
print("="*78)
for opp in RED_TEAM:
    v9_d, opp_d = [], []
    t0 = time.time()
    for s in range(50):
        res = run_match(["v9bot", opp], s)
        v9_d.append(res.get("v9bot", 0))
        opp_d.append(res.get(opp, 0))
    v9_wins = sum(1 for x in v9_d if x > 0)
    v9_busts = sum(1 for x in v9_d if x <= -10000)
    print(f"  vs {opp:30s} v9 avg={statistics.mean(v9_d):+7.0f}  med={statistics.median(v9_d):+7.0f}"
          f"  wins={v9_wins:2d}/50  busts={v9_busts:2d}/50  ({time.time()-t0:.0f}s)")
    sys.stdout.flush()

# ===== B) Anti-v9 6-max table =====
print("\n" + "="*78)
print("B) Anti-v9 6-max — 100 seeds")
print("v9 + smartthreebet + credibleriver + earlycheckraise + solverishtag + trapstation")
print("="*78)
table = ["v9bot", "smartthreebetbot", "credibleriverpressurebot",
         "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"]
deltas = {b: [] for b in table}
t0 = time.time()
for s in range(100):
    res = run_match(table, s)
    for b, d in res.items():
        deltas[b].append(d)
    if (s + 1) % 25 == 0:
        elapsed = time.time() - t0
        eta = elapsed / (s + 1) * (100 - s - 1)
        print(f"    {s+1}/100 (eta {eta:.0f}s)")
        sys.stdout.flush()
print("\n  results:")
for b, vals in deltas.items():
    wins = sum(1 for x in vals if x > 0)
    busts = sum(1 for x in vals if x <= -10000)
    print(f"  {b:30s} avg={statistics.mean(vals):+7.0f}  med={statistics.median(vals):+7.0f}"
          f"  std={statistics.pstdev(vals):6.0f}  wins={wins:3d}/{len(vals)}  busts={busts:3d}/{len(vals)}")
sys.stdout.flush()

# ===== C) Mixed strong table =====
print("\n" + "="*78)
print("C) Mixed strong 6-max — 100 seeds")
print("v9 + solverishtag + smartthreebet + overbet + shark + station")
print("="*78)
table_c = ["v9bot", "solverishtagbot", "smartthreebetbot",
           "overbetbot", "shark", "stationbot"]
deltas_c = {b: [] for b in table_c}
t0 = time.time()
for s in range(100):
    res = run_match(table_c, s)
    for b, d in res.items():
        deltas_c[b].append(d)
    if (s + 1) % 25 == 0:
        elapsed = time.time() - t0
        eta = elapsed / (s + 1) * (100 - s - 1)
        print(f"    {s+1}/100 (eta {eta:.0f}s)")
        sys.stdout.flush()
print("\n  results:")
for b, vals in deltas_c.items():
    wins = sum(1 for x in vals if x > 0)
    busts = sum(1 for x in vals if x <= -10000)
    print(f"  {b:30s} avg={statistics.mean(vals):+7.0f}  med={statistics.median(vals):+7.0f}"
          f"  std={statistics.pstdev(vals):6.0f}  wins={wins:3d}/{len(vals)}  busts={busts:3d}/{len(vals)}")
sys.stdout.flush()

# ===== D) High-precision field_like baseline =====
print("\n" + "="*78)
print("D) Field_like 200 seeds — v9 high-precision baseline")
print("v9 + shark + template + aggressor + mathematician + stationbot")
print("="*78)
table_d = ["v9bot", "shark", "template", "aggressor", "mathematician", "stationbot"]
deltas_d = {b: [] for b in table_d}
t0 = time.time()
for s in range(200):
    res = run_match(table_d, s)
    for b, d in res.items():
        deltas_d[b].append(d)
    if (s + 1) % 50 == 0:
        elapsed = time.time() - t0
        eta = elapsed / (s + 1) * (200 - s - 1)
        print(f"    {s+1}/200 (eta {eta:.0f}s)")
        sys.stdout.flush()
print("\n  results:")
for b, vals in deltas_d.items():
    wins = sum(1 for x in vals if x > 0)
    busts = sum(1 for x in vals if x <= -10000)
    print(f"  {b:30s} avg={statistics.mean(vals):+7.0f}  med={statistics.median(vals):+7.0f}"
          f"  std={statistics.pstdev(vals):6.0f}  wins={wins:3d}/{len(vals)}  busts={busts:3d}/{len(vals)}")

# ===== Final summary: identify v9's weakest spots =====
print("\n" + "="*78)
print("HEADLINE — v9 across all anti-v9 scenarios")
print("="*78)
print(f"Field_like baseline (200s): v9 avg={statistics.mean(deltas_d['v9bot']):+7.0f}  "
      f"busts={sum(1 for x in deltas_d['v9bot'] if x<=-10000)}/{len(deltas_d['v9bot'])}")
print(f"Anti-v9 6-max (100s):       v9 avg={statistics.mean(deltas['v9bot']):+7.0f}  "
      f"busts={sum(1 for x in deltas['v9bot'] if x<=-10000)}/{len(deltas['v9bot'])}")
print(f"Mixed strong (100s):        v9 avg={statistics.mean(deltas_c['v9bot']):+7.0f}  "
      f"busts={sum(1 for x in deltas_c['v9bot'] if x<=-10000)}/{len(deltas_c['v9bot'])}")
