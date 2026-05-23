#!/usr/bin/env python3
"""v6 evaluation suite — three test configurations.

Test A: Same-table 100 seeds. v6 + v5 + v3 + v1 + shark + aggressor.
   Cannibalisation alert: all our bots sit at same table.
Test B: Field-like 100 seeds. v6 + 4 references + stationbot.
   More representative of qualifier conditions (no clone effect).
Test C: Adversarial 6-max 50 seeds. v6 + nitbot + stationbot + overbetbot
   + threebetbot + shark.
"""
import subprocess
import re
import statistics
import sys
import time


def parse_match(out, bots_of_interest):
    """Parse match output, return {bot_name: delta} for bots in interest set."""
    res = {}
    for line in out.split('\n'):
        m = re.match(r'\s*(\w+)\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m and m.group(1) in bots_of_interest:
            res[m.group(1)] = int(m.group(3).replace(' ', ''))
    return res


def run_suite(name, bot_paths, seeds, bots_of_interest):
    print(f"\n{'='*70}\n{name}  ({len(seeds)} seeds)\n{'='*70}")
    sys.stdout.flush()
    deltas = {b: [] for b in bots_of_interest}
    t0 = time.time()
    for i, s in enumerate(seeds):
        cmd = ["python3", "sandbox/match.py"] + bot_paths + [
            "--hands", "400", "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        res = parse_match(r.stdout, bots_of_interest)
        for b, d in res.items():
            deltas[b].append(d)
        if (i + 1) % 10 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(seeds) - i - 1)
            print(f"  ...seed {s} ({i+1}/{len(seeds)}, eta {eta:.0f}s)")
            sys.stdout.flush()
    print(f"\n{name} results:")
    print(f"{'bot':12s}  {'avg':>9s}  {'median':>9s}  {'std':>7s}  {'wins':>7s}  {'busts':>7s}  {'max':>7s}  {'min':>7s}")
    for b, vals in deltas.items():
        if not vals:
            continue
        wins = sum(1 for x in vals if x > 0)
        busts = sum(1 for x in vals if x <= -10000)
        print(f"{b:12s}  "
              f"{statistics.mean(vals):+9.0f}  "
              f"{statistics.median(vals):+9.0f}  "
              f"{statistics.pstdev(vals):7.0f}  "
              f"{wins:3d}/{len(vals):3d}  "
              f"{busts:3d}/{len(vals):3d}  "
              f"{max(vals):+7d}  "
              f"{min(vals):+7d}")
    return deltas


# Test A: same-table — our bots may cannibalise each other
A = run_suite(
    "TEST A — Same-Table (100 seeds)",
    ["bots/v6bot/bot.py", "bots/v5bot/bot.py", "bots/v3bot/bot.py",
     "bots/v1bot/bot.py", "bots/shark/bot.py", "bots/aggressor/bot.py"],
    list(range(100)),
    {"v6bot", "v5bot", "v3bot", "v1bot", "shark", "aggressor"},
)

# Test B: field-like — v6 plus refs and a station
B = run_suite(
    "TEST B — Field-Like (100 seeds)",
    ["bots/v6bot/bot.py", "bots/shark/bot.py", "bots/template/bot.py",
     "bots/aggressor/bot.py", "bots/mathematician/bot.py",
     "bots/stationbot/bot.py"],
    list(range(100)),
    {"v6bot", "shark", "template", "aggressor", "mathematician", "stationbot"},
)

# Test C: adversarial 6-max
C = run_suite(
    "TEST C — Adversarial 6-Max (50 seeds)",
    ["bots/v6bot/bot.py", "bots/nitbot/bot.py", "bots/stationbot/bot.py",
     "bots/overbetbot/bot.py", "bots/threebetbot/bot.py",
     "bots/shark/bot.py"],
    list(range(50)),
    {"v6bot", "nitbot", "stationbot", "overbetbot", "threebetbot", "shark"},
)

print("\n" + "="*70)
print("HEADLINE COMPARISON  —  v6 across all three suites")
print("="*70)
for name, d in [("Same-Table", A), ("Field-Like", B), ("Adversarial", C)]:
    v = d.get("v6bot", [])
    if v:
        busts = sum(1 for x in v if x <= -10000)
        wins = sum(1 for x in v if x > 0)
        print(f"{name:14s}: avg={statistics.mean(v):+7.0f}  median={statistics.median(v):+7.0f}"
              f"  busts={busts:2d}/{len(v)}  wins={wins:2d}/{len(v)}")
