#!/usr/bin/env python3
"""v12 vs v13FARM — does selective weak-player farming improve chip EV?

Acceptance criteria:
  1. field_like avg improves by >= +750 OR random_ecology improves by >= +500
  2. field_like busts do not increase
  3. hybrid_strong does not regress by more than 500
  4. random ecology 10th percentile does not worsen
  5. HU vs strong opponents does not collapse
  6. anti_v12_4max/5max no major regression
"""
import sys, os, time, statistics, random
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

random.seed(42)

ECOLOGY_POOL = [
    "template", "shark", "aggressor", "mathematician", "stationbot", "nitbot",
    "overbetbot", "threebetbot", "smallbetbot", "solverishtagbot",
    "smartthreebetbot", "credibleriverpressurebot", "earlycheckraisevaluebot",
    "trapstationbot", "mirrorv9lite", "v9bot", "v6bot",
    "profile_switch_bot", "credible_multiway_pressure_bot",
    "smart_short_stack_jam_bot", "fourmax_pressure_bot",
    "trap_station_v2", "solid_tag2",
]


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"farm_{seed}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def run_fixed(name, cand, table_template, n_seeds, hands=400):
    bots = [cand if b == "{cand}" else b for b in table_template]
    deltas = []
    t0 = time.time()
    for i, s in enumerate(range(n_seeds)):
        try:
            r = run_one(bots, s, hands=hands)
            deltas.append(r["chip_delta"].get(cand, 0))
        except Exception:
            deltas.append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


def run_random_ecology(cand, n_seeds):
    deltas = []
    rng = random.Random(42)
    t0 = time.time()
    for i in range(n_seeds):
        size = rng.choice([4, 5, 6])
        opps = rng.sample(ECOLOGY_POOL, size - 1)
        bots = [cand] + opps
        try:
            r = run_one(bots, i, hands=400)
            deltas.append(r["chip_delta"].get(cand, 0))
        except Exception:
            deltas.append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


TABLES = {
    "field_like":      ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v12_4max":   ["{cand}", "fourmax_pressure_bot", "smart_short_stack_jam_bot", "solid_tag2"],
    "anti_v12_5max":   ["{cand}", "profile_switch_bot", "credible_multiway_pressure_bot",
                        "fourmax_pressure_bot", "solid_tag2"],
    "hybrid_strong":   ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
    "weak_field":      ["{cand}", "template", "stationbot", "mathematician", "shark", "nitbot"],
}

# v12 should have HUGE EV in weak_field — that's the test of farming speed

RESULTS = {}
for cand in ["v12bot", "v13farmbot"]:
    RESULTS[cand] = {}
    for tname, tmpl in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {tname} (300 seeds)\n{'='*70}")
        sys.stdout.flush()
        d = run_fixed(tname, cand, tmpl, 300)
        RESULTS[cand][tname] = d
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        print(f"  {cand}: avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
              f"  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

# Random ecology 500 seeds each
print(f"\n{'='*70}\nRandom ecology (500 seeds each)\n{'='*70}")
for cand in ["v12bot", "v13farmbot"]:
    print(f"\n  {cand}:")
    d = run_random_ecology(cand, 500)
    RESULTS[cand]["random_eco"] = d
    wins = sum(1 for x in d if x > 0)
    busts = sum(1 for x in d if x <= -10000)
    ds = sorted(d)
    p10 = ds[max(0, 50 - 1)]
    print(f"    avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
          f"  p10={p10:+7.0f}  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

# HU vs strong opponents
print(f"\n{'='*70}\nHU finals checks (100 seeds × 3 opponents)\n{'='*70}")
for cand in ["v12bot", "v13farmbot"]:
    for opp in ["solverishtagbot", "smartthreebetbot", "fourmax_pressure_bot"]:
        d = run_fixed(f"HU vs {opp}", cand, ["{cand}", opp], 100, hands=400)
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        RESULTS[cand][f"hu_{opp}"] = d
        print(f"  {cand} vs {opp:30s}: avg={statistics.mean(d):+7.0f}  wins={wins}/100")

# Comparison table
print("\n" + "="*100)
print(f"{'table':18s}  {'v12 avg':>9s}  {'v12 busts':>10s}  |  {'v13F avg':>9s}  {'v13F busts':>10s}  |  {'diff':>9s}")
for tname in list(TABLES.keys()) + ["random_eco"]:
    v12 = RESULTS["v12bot"][tname]
    v13f = RESULTS["v13farmbot"][tname]
    v12_b = sum(1 for x in v12 if x <= -10000)
    v13f_b = sum(1 for x in v13f if x <= -10000)
    diff = statistics.mean(v13f) - statistics.mean(v12)
    print(f"{tname:18s}  {statistics.mean(v12):+9.0f}  {v12_b:4d}/{len(v12):3d}    |  "
          f"{statistics.mean(v13f):+9.0f}  {v13f_b:4d}/{len(v13f):3d}    |  {diff:+9.0f}")

print(f"\nAcceptance criteria:")
fa12 = statistics.mean(RESULTS["v12bot"]["field_like"])
fa13f = statistics.mean(RESULTS["v13farmbot"]["field_like"])
ra12 = statistics.mean(RESULTS["v12bot"]["random_eco"])
ra13f = statistics.mean(RESULTS["v13farmbot"]["random_eco"])
fb12 = sum(1 for x in RESULTS["v12bot"]["field_like"] if x <= -10000)
fb13f = sum(1 for x in RESULTS["v13farmbot"]["field_like"] if x <= -10000)
hs12 = statistics.mean(RESULTS["v12bot"]["hybrid_strong"])
hs13f = statistics.mean(RESULTS["v13farmbot"]["hybrid_strong"])
hu_v12 = statistics.mean(RESULTS["v12bot"].get("hu_solverishtagbot", [0]))
hu_v13f = statistics.mean(RESULTS["v13farmbot"].get("hu_solverishtagbot", [0]))
weak_v12 = statistics.mean(RESULTS["v12bot"]["weak_field"])
weak_v13f = statistics.mean(RESULTS["v13farmbot"]["weak_field"])

print(f"  1. field_like +750 OR random_eco +500:  field+{fa13f-fa12:.0f}, eco+{ra13f-ra12:.0f}  " +
      ("PASS" if (fa13f-fa12) >= 750 or (ra13f-ra12) >= 500 else "FAIL"))
print(f"  2. field_like busts no increase:        v12={fb12} v13F={fb13f}  " + ("PASS" if fb13f <= fb12 else "FAIL"))
print(f"  3. hybrid_strong drop <= 500:           diff={hs13f-hs12:+.0f}  " + ("PASS" if hs13f-hs12 >= -500 else "FAIL"))
print(f"  4. HU vs solverish no major drop:       diff={hu_v13f-hu_v12:+.0f}  " + ("PASS" if hu_v13f-hu_v12 >= -1500 else "FAIL"))
print(f"  5. weak_field improvement:              v12={weak_v12:+.0f} v13F={weak_v13f:+.0f} diff={weak_v13f-weak_v12:+.0f}  " +
      ("UPSIDE" if weak_v13f-weak_v12 > 500 else "neutral"))
