#!/usr/bin/env python3
"""v9 vs v12 — 200-seed confirmation across 3 critical tables.

Acceptance criteria (must beat v9 here to ship v12):
  1. field_like avg >= v9 (no qualifier-proxy regression)
  2. field_like busts <= v9
  3. hybrid_strong busts < v9 — THE LEAK WE PATCHED
  4. anti_v9 avg not worse by more than 1 SE
  5. total busts across 3 tables < v9

Uses run_match Python API directly for speed.
"""
import sys, os, time, statistics
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

CANDIDATES = ["v9bot", "v12bot"]
SEEDS = list(range(200))

TABLES = {
    "field_like":    ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":       ["{cand}", "smartthreebetbot", "credibleriverpressurebot",
                      "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "hybrid_strong": ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}


def run_match(cand, bots, seed):
    folders = [b.format(cand=cand) for b in bots]
    bot_paths = {b: f"bots/{b}/bot.py" for b in folders}
    return match_mod.run_match(
        match_id=f"t_{cand}_{seed}",
        bot_paths=bot_paths,
        n_hands=400,
        verbose=False,
        seed=seed,
    )


RESULTS = {}
for cand in CANDIDATES:
    RESULTS[cand] = {}
    for table_name, bots in TABLES.items():
        print(f"\n{'='*60}\n{cand} on {table_name} (200 seeds)\n{'='*60}")
        sys.stdout.flush()
        cand_deltas = []
        t0 = time.time()
        for i, s in enumerate(SEEDS):
            try:
                r = run_match(cand, bots, s)
                cand_deltas.append(r["chip_delta"].get(cand, 0))
            except Exception as e:
                print(f"  seed {s} error: {e}")
                cand_deltas.append(0)
            if (i + 1) % 50 == 0:
                elapsed = time.time() - t0
                eta = elapsed / (i + 1) * (len(SEEDS) - i - 1)
                print(f"  {i+1}/200 (eta {eta:.0f}s)")
                sys.stdout.flush()
        wins = sum(1 for x in cand_deltas if x > 0)
        busts = sum(1 for x in cand_deltas if x <= -10000)
        RESULTS[cand][table_name] = cand_deltas
        print(f"  {cand}: avg={statistics.mean(cand_deltas):+7.0f}  med={statistics.median(cand_deltas):+7.0f}"
              f"  std={statistics.pstdev(cand_deltas):6.0f}  wins={wins}/{len(cand_deltas)}  busts={busts}/{len(cand_deltas)}")

print("\n" + "="*100)
print(f"{'table':16s}  {'v9 avg':>9s}  {'v9 med':>9s}  {'v9 busts':>9s}  |  "
      f"{'v12 avg':>9s}  {'v12 med':>9s}  {'v12 busts':>9s}  |  {'diff':>9s}  {'2*SE':>6s}")
v9_total = v12_total = 0
v9_busts_total = v12_busts_total = 0
for table_name in TABLES.keys():
    v9 = RESULTS["v9bot"][table_name]
    v12 = RESULTS["v12bot"][table_name]
    v9_busts = sum(1 for x in v9 if x <= -10000)
    v12_busts = sum(1 for x in v12 if x <= -10000)
    se = (statistics.pstdev(v9) ** 2 / len(v9) + statistics.pstdev(v12) ** 2 / len(v12)) ** 0.5
    diff = statistics.mean(v12) - statistics.mean(v9)
    sig = "**" if abs(diff) > 2 * se else ""
    v9_total += statistics.mean(v9)
    v12_total += statistics.mean(v12)
    v9_busts_total += v9_busts
    v12_busts_total += v12_busts
    print(f"{table_name:16s}  "
          f"{statistics.mean(v9):+9.0f}  {statistics.median(v9):+9.0f}  {v9_busts:4d}/{len(v9):3d}  |  "
          f"{statistics.mean(v12):+9.0f}  {statistics.median(v12):+9.0f}  {v12_busts:4d}/{len(v12):3d}  |  "
          f"{diff:+9.0f}  {int(2*se):6d} {sig}")

print(f"\nTOTAL: v9 avg-sum={v9_total:+.0f} busts={v9_busts_total}/600  |  "
      f"v12 avg-sum={v12_total:+.0f} busts={v12_busts_total}/600")
print(f"\nAcceptance criteria:")
field_v9 = RESULTS["v9bot"]["field_like"]
field_v12 = RESULTS["v12bot"]["field_like"]
hyb_v9 = RESULTS["v9bot"]["hybrid_strong"]
hyb_v12 = RESULTS["v12bot"]["hybrid_strong"]
av9_v9 = RESULTS["v9bot"]["anti_v9"]
av9_v12 = RESULTS["v12bot"]["anti_v9"]
field_v9_b = sum(1 for x in field_v9 if x <= -10000)
field_v12_b = sum(1 for x in field_v12 if x <= -10000)
hyb_v9_b = sum(1 for x in hyb_v9 if x <= -10000)
hyb_v12_b = sum(1 for x in hyb_v12 if x <= -10000)
av9_se = (statistics.pstdev(av9_v9)**2/200 + statistics.pstdev(av9_v12)**2/200)**0.5
av9_diff = statistics.mean(av9_v12) - statistics.mean(av9_v9)
print(f"  1. field_like avg >= v9:        v9={statistics.mean(field_v9):+.0f} v12={statistics.mean(field_v12):+.0f}  " + ("PASS" if statistics.mean(field_v12) >= statistics.mean(field_v9) else "FAIL"))
print(f"  2. field_like busts <= v9:      v9={field_v9_b} v12={field_v12_b}  " + ("PASS" if field_v12_b <= field_v9_b else "FAIL"))
print(f"  3. hybrid_strong busts < v9:    v9={hyb_v9_b} v12={hyb_v12_b}  " + ("PASS" if hyb_v12_b < hyb_v9_b else "FAIL"))
print(f"  4. anti_v9 drop <= 1 SE:        diff={av9_diff:+.0f} SE={av9_se:.0f}  " + ("PASS" if av9_diff >= -av9_se else "FAIL"))
print(f"  5. total busts < v9:            v9={v9_busts_total} v12={v12_busts_total}  " + ("PASS" if v12_busts_total < v9_busts_total else "FAIL"))
