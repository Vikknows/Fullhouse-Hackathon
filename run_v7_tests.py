#!/usr/bin/env python3
"""v7 evaluation suite — focused A/B vs v6.

Test A: 100-seed field-like with v7 (no v6 in same table) — the metric
   most representative of real qualifier conditions.
Test B: 100-seed field-like with v6 (control) — same field, same seeds.
Test C: 50-seed adversarial 6-max with v7, including new SmallBetBot.
Test D: 100-seed HU v7 vs v6 — direct head-to-head.
"""
import subprocess
import re
import statistics
import sys
import time


def parse_match(out, bots_of_interest):
    res = {}
    for line in out.split('\n'):
        m = re.match(r'\s*(\w+)\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m and m.group(1) in bots_of_interest:
            res[m.group(1)] = int(m.group(3).replace(' ', ''))
    return res


def run_suite(name, bot_paths, seeds, bots_of_interest, hands=400):
    print(f"\n{'='*70}\n{name}  ({len(seeds)} seeds)\n{'='*70}")
    sys.stdout.flush()
    deltas = {b: [] for b in bots_of_interest}
    t0 = time.time()
    for i, s in enumerate(seeds):
        cmd = ["python3", "sandbox/match.py"] + bot_paths + [
            "--hands", str(hands), "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        res = parse_match(r.stdout, bots_of_interest)
        for b, d in res.items():
            deltas[b].append(d)
        if (i + 1) % 20 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(seeds) - i - 1)
            print(f"  ...{i+1}/{len(seeds)} (eta {eta:.0f}s)")
            sys.stdout.flush()
    print(f"\n{name} results:")
    print(f"{'bot':14s}  {'avg':>9s}  {'median':>9s}  {'std':>7s}  {'wins':>9s}  {'busts':>9s}  {'max':>7s}  {'min':>7s}")
    for b, vals in deltas.items():
        if not vals:
            continue
        wins = sum(1 for x in vals if x > 0)
        busts = sum(1 for x in vals if x <= -10000)
        print(f"{b:14s}  "
              f"{statistics.mean(vals):+9.0f}  "
              f"{statistics.median(vals):+9.0f}  "
              f"{statistics.pstdev(vals):7.0f}  "
              f"{wins:4d}/{len(vals):4d}  "
              f"{busts:4d}/{len(vals):4d}  "
              f"{max(vals):+7d}  "
              f"{min(vals):+7d}")
    return deltas


# Same seeds for v6 and v7 field-like to enable apples-to-apples
SEEDS_FIELD = list(range(100))
SEEDS_ADV   = list(range(50))
SEEDS_HU    = list(range(60))

# Test A: v7 in realistic field
A = run_suite(
    "TEST A — v7 Field-Like (100 seeds)",
    ["bots/v7bot/bot.py", "bots/shark/bot.py", "bots/template/bot.py",
     "bots/aggressor/bot.py", "bots/mathematician/bot.py",
     "bots/stationbot/bot.py"],
    SEEDS_FIELD,
    {"v7bot", "shark", "template", "aggressor", "mathematician", "stationbot"},
)

# Test B: v6 in same field for direct comparison
B = run_suite(
    "TEST B — v6 Field-Like (100 seeds, same seeds as A)",
    ["bots/v6bot/bot.py", "bots/shark/bot.py", "bots/template/bot.py",
     "bots/aggressor/bot.py", "bots/mathematician/bot.py",
     "bots/stationbot/bot.py"],
    SEEDS_FIELD,
    {"v6bot", "shark", "template", "aggressor", "mathematician", "stationbot"},
)

# Test C: v7 vs adversarial field (now includes SmallBetBot)
C = run_suite(
    "TEST C — v7 vs Adversarial 6-Max (50 seeds, incl. SmallBetBot)",
    ["bots/v7bot/bot.py", "bots/nitbot/bot.py", "bots/stationbot/bot.py",
     "bots/overbetbot/bot.py", "bots/threebetbot/bot.py",
     "bots/smallbetbot/bot.py"],
    SEEDS_ADV,
    {"v7bot", "nitbot", "stationbot", "overbetbot", "threebetbot", "smallbetbot"},
)

# Test D: v7 vs v6 head-to-head HU
D = run_suite(
    "TEST D — v7 vs v6 HU (60 seeds)",
    ["bots/v7bot/bot.py", "bots/v6bot/bot.py"],
    SEEDS_HU,
    {"v7bot", "v6bot"},
)

# Test E: v6 vs SmallBetBot HU (does v6 leak to it?)
E = run_suite(
    "TEST E — v6 vs SmallBetBot HU (30 seeds)",
    ["bots/v6bot/bot.py", "bots/smallbetbot/bot.py"],
    list(range(30)),
    {"v6bot", "smallbetbot"},
)

print("\n" + "="*70)
print("HEADLINE")
print("="*70)
v7_field = A.get("v7bot", [])
v6_field = B.get("v6bot", [])
v7_adv   = C.get("v7bot", [])
v7_hu    = D.get("v7bot", [])

def summary(name, v):
    if not v: return f"{name}: no data"
    busts = sum(1 for x in v if x <= -10000)
    wins = sum(1 for x in v if x > 0)
    return (f"{name}: avg={statistics.mean(v):+7.0f}  median={statistics.median(v):+7.0f}"
            f"  wins={wins:3d}/{len(v)}  busts={busts:3d}/{len(v)}")

print(summary("v7 Field-Like ", v7_field))
print(summary("v6 Field-Like ", v6_field))
print(summary("v7 Adversarial", v7_adv))
print(summary("v7 HU vs v6   ", v7_hu))
