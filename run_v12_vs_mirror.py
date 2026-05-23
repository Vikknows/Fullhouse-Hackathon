#!/usr/bin/env python3
"""V12MirrorPressure vs v12 — the definitive anti-v12 test.

If the mirror-pressure bot (v12-style baseline + targeted exploit) cannot
beat v12 HU, then we've truly exhausted the anti-v12 design space.
"""
import sys, os, time, statistics
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"mirror_{seed}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def run_suite(label, bots, n_seeds, hands=400):
    print(f"\n{'='*70}\n{label} ({n_seeds} seeds × {hands} hands)\n{'='*70}")
    sys.stdout.flush()
    deltas = {b: [] for b in bots}
    table_wins = {b: 0 for b in bots}
    t0 = time.time()
    for i in range(n_seeds):
        try:
            r = run_one(bots, i, hands=hands)
            cd = r["chip_delta"]
            for b in bots:
                deltas[b].append(cd.get(b, 0))
            max_b = max(cd, key=cd.get)
            if max_b in table_wins: table_wins[max_b] += 1
        except Exception as e:
            for b in bots: deltas[b].append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    print(f"  results:")
    for b in bots:
        d = deltas[b]
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        print(f"    {b:30s}  avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
              f"  wins={wins}/{len(d)}  busts={busts}/{len(d)}  twins={table_wins[b]}/{len(d)}")
    return deltas


# ===== PHASE 1: HU at multiple sample sizes =====
print("="*78)
print("PHASE 1 — Definitive HU isolation tests")
print("="*78)

hu_400 = run_suite("v12 vs v12mirrorpressure HU 400h",
                   ["v12bot", "v12mirrorpressure"], 500, hands=400)
hu_200 = run_suite("v12 vs v12mirrorpressure HU 200h",
                   ["v12bot", "v12mirrorpressure"], 500, hands=200)

# ===== PHASE 2: 4-max with mirror as predator =====
print("\n" + "="*78)
print("PHASE 2 — 4-max with mirror as competing predator")
print("="*78)

results_4max = run_suite(
    "v12 + v12mirror + shark + stationbot (300 seeds)",
    ["v12bot", "v12mirrorpressure", "shark", "stationbot"],
    300,
)

# ===== PHASE 3: 6-max field with mirror present =====
print("\n" + "="*78)
print("PHASE 3 — 6-max field with mirror present")
print("="*78)

results_6max = run_suite(
    "v12 + v12mirror + 4 references (300 seeds)",
    ["v12bot", "v12mirrorpressure", "shark", "template", "aggressor", "mathematician"],
    300,
)

# ===== DECISION =====
print("\n" + "="*78)
print("DECISION — Does v12mirrorpressure beat v12?")
print("="*78)
v12_hu400 = statistics.mean(hu_400["v12bot"])
mirror_hu400 = statistics.mean(hu_400["v12mirrorpressure"])
v12_hu200 = statistics.mean(hu_200["v12bot"])
mirror_hu200 = statistics.mean(hu_200["v12mirrorpressure"])
v12_wins_400 = sum(1 for x in hu_400["v12bot"] if x > 0)
v12_wins_200 = sum(1 for x in hu_200["v12bot"] if x > 0)
v12_4max = statistics.mean(results_4max["v12bot"])
mirror_4max = statistics.mean(results_4max["v12mirrorpressure"])
v12_6max = statistics.mean(results_6max["v12bot"])
mirror_6max = statistics.mean(results_6max["v12mirrorpressure"])

print(f"\nHU 400h: v12={v12_hu400:+.0f} mirror={mirror_hu400:+.0f}  v12 wins {v12_wins_400}/500 ({100*v12_wins_400/500:.0f}%)")
print(f"HU 200h: v12={v12_hu200:+.0f} mirror={mirror_hu200:+.0f}  v12 wins {v12_wins_200}/500 ({100*v12_wins_200/500:.0f}%)")
print(f"4-max:   v12={v12_4max:+.0f} mirror={mirror_4max:+.0f}")
print(f"6-max:   v12={v12_6max:+.0f} mirror={mirror_6max:+.0f}")

print(f"\nVerdict:")
if v12_hu400 > 1000 and v12_wins_400 >= 300:
    print(f"  v12 BEATS mirror HU → no direct anti-v12 exists. v12 is the answer.")
elif mirror_hu400 > 1000 and v12_wins_400 < 200:
    print(f"  mirror BEATS v12 HU → real exploit found! Build defense based on mirror's tactics.")
else:
    print(f"  Marginal/inconclusive. Look at 4-max and 6-max for pattern.")
