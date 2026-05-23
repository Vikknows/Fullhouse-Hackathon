#!/usr/bin/env python3
"""Isolate fourmax_pressure_bot to determine if it's a real v12 exploit.

Tests:
  Phase 1: HU v12 vs fourmax_pressure (500 × 400h + 500 × 200h)
  Phase 2: 4-max controlled (3 tables × 300 seeds)
  Phase 3: Replacement (same tables but swap fourmax for solverishtag /
           smartthreebet / shark) — to see if it's about table dynamics
           or specifically about fourmax_pressure beating v12.

Decision rule:
  - If v12 wins HU strongly → fourmax_pressure is farming tablemates, not v12
  - If v12 loses HU → real direct exploit, build v13G
  - If 4-max v12 delta drops more with fourmax than with substitutes → real
"""
import sys, os, time, statistics
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"iso_{seed}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def run_suite(name, bots, n_seeds, hands=400):
    print(f"\n{'='*70}\n{name}\n{'='*70}")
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
            if max_b in table_wins:
                table_wins[max_b] += 1
        except Exception as e:
            for b in bots:
                deltas[b].append(0)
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
        print(f"    {b:32s}  avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
              f"  wins={wins}/{len(d)}  busts={busts}/{len(d)}  twins={table_wins[b]}/{len(d)}")
    return deltas


# ===== PHASE 1: HU isolation =====
print("="*78)
print("PHASE 1 — Direct HU isolation")
print("="*78)
hu_400 = run_suite("v12 vs fourmax_pressure_bot, 500 seeds × 400 hands",
                   ["v12bot", "fourmax_pressure_bot"], 500, hands=400)
hu_200 = run_suite("v12 vs fourmax_pressure_bot, 500 seeds × 200 hands",
                   ["v12bot", "fourmax_pressure_bot"], 500, hands=200)

# ===== PHASE 2: 4-max controlled with fourmax_pressure =====
print("\n" + "="*78)
print("PHASE 2 — 4-max controlled with fourmax_pressure_bot")
print("="*78)
ctrl_tables = [
    (["v12bot", "fourmax_pressure_bot", "solid_tag2", "shark"], "A: v12 + fourmax + solid_tag2 + shark"),
    (["v12bot", "fourmax_pressure_bot", "stationbot", "shark"], "B: v12 + fourmax + stationbot + shark"),
    (["v12bot", "fourmax_pressure_bot", "smart_short_stack_jam_bot", "solid_tag2"], "C: v12 + fourmax + shortstack + solid_tag2"),
]
ctrl_results = {}
for bots, label in ctrl_tables:
    ctrl_results[label] = run_suite(label, bots, 300, hands=400)

# ===== PHASE 3: Replacement test (swap fourmax for other bots) =====
print("\n" + "="*78)
print("PHASE 3 — Replacement tests (swap fourmax for substitutes)")
print("="*78)
replacements = ["solverishtagbot", "smartthreebetbot", "shark"]
swap_results = {}
for sub in replacements:
    for bots, label in ctrl_tables:
        new_bots = [sub if b == "fourmax_pressure_bot" else b for b in bots]
        # Avoid duplicates if sub already in table
        if len(set(new_bots)) != len(new_bots):
            continue
        new_label = label.replace("fourmax", sub)
        swap_results[new_label] = run_suite(new_label, new_bots, 200, hands=400)

# ===== ANALYSIS =====
print("\n" + "="*78)
print("ANALYSIS — Does fourmax_pressure DIRECTLY beat v12, or farm the table?")
print("="*78)

# HU result
hu400_v12_avg = statistics.mean(hu_400["v12bot"])
hu400_fp_avg = statistics.mean(hu_400["fourmax_pressure_bot"])
hu400_v12_wins = sum(1 for x in hu_400["v12bot"] if x > 0)
hu200_v12_avg = statistics.mean(hu_200["v12bot"])
hu200_v12_wins = sum(1 for x in hu_200["v12bot"] if x > 0)
print(f"\nHU 400h: v12 avg={hu400_v12_avg:+.0f}  wins={hu400_v12_wins}/500  ({100*hu400_v12_wins/500:.0f}%)")
print(f"HU 200h: v12 avg={hu200_v12_avg:+.0f}  wins={hu200_v12_wins}/500  ({100*hu200_v12_wins/500:.0f}%)")

# 4-max comparison
print(f"\n4-max controlled tables (with fourmax_pressure):")
for label, deltas in ctrl_results.items():
    v12_avg = statistics.mean(deltas["v12bot"])
    fp_avg = statistics.mean(deltas["fourmax_pressure_bot"])
    print(f"  {label}: v12={v12_avg:+.0f}  fourmax={fp_avg:+.0f}")

# Replacement comparison
print(f"\n4-max replacement tables (fourmax_pressure swapped):")
for label, deltas in swap_results.items():
    v12_avg = statistics.mean(deltas["v12bot"])
    print(f"  {label}: v12={v12_avg:+.0f}")

# Decision
print(f"\n{'='*78}\nDECISION HEURISTIC\n{'='*78}")
if hu400_v12_avg > 3000 and hu400_v12_wins >= 350:
    print(f"  v12 dominates fourmax_pressure HU ({hu400_v12_avg:+.0f}, {hu400_v12_wins}/500 wins)")
    print(f"  → fourmax_pressure is NOT a direct exploit, it FARMS the table")
    print(f"  → Do NOT build v13G. Keep v12.")
elif hu400_v12_avg < 1000:
    print(f"  v12 loses or barely beats fourmax HU ({hu400_v12_avg:+.0f})")
    print(f"  → REAL DIRECT EXPLOIT. Worth building v13G.")
else:
    print(f"  HU result is marginal ({hu400_v12_avg:+.0f})")
    print(f"  → Compare ctrl vs replacement tables to confirm direction")
