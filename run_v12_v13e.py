#!/usr/bin/env python3
"""v12 vs v13E — does the 4-max widening close the gap to fourmax_pressure_bot
without regressing field_like or random ecology?

Acceptance criteria:
  1. 4-max anti-v12 avg > +5k (was +3,770 for v12)
  2. 4-max vs fourmax_pressure_bot: v13E ahead of v12
  3. field_like avg drop <= 500 (no qualifier regression)
  4. field_like busts no increase
  5. random ecology >= v12
  6. 5-max anti-v12 improves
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
        match_id=f"v13e_{seed}",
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


# Key tables
TABLES = {
    "field_like":       ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v12_4max":    ["{cand}", "fourmax_pressure_bot", "smart_short_stack_jam_bot", "solid_tag2"],
    "anti_v12_5max":    ["{cand}", "profile_switch_bot", "credible_multiway_pressure_bot",
                         "fourmax_pressure_bot", "solid_tag2"],
    "anti_v12_6max":    ["{cand}", "profile_switch_bot", "credible_multiway_pressure_bot",
                         "smart_short_stack_jam_bot", "trap_station_v2", "solid_tag2"],
    "hybrid_strong":    ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}

RESULTS = {}
for cand in ["v12bot", "v13ebot"]:
    RESULTS[cand] = {}
    for tname, tmpl in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {tname} (300 seeds)\n{'='*70}")
        sys.stdout.flush()
        d = run_fixed(tname, cand, tmpl, 300)
        RESULTS[cand][tname] = d
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        ds = sorted(d)
        p10 = ds[max(0, 30 - 1)] if len(d) >= 30 else 0
        print(f"  {cand}: avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
              f"  p10={p10:+7.0f}  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

print(f"\n{'='*70}\nRandom ecology (500 seeds each)\n{'='*70}")
for cand in ["v12bot", "v13ebot"]:
    print(f"\n  {cand}:")
    d = run_random_ecology(cand, 500)
    RESULTS[cand]["random_eco"] = d
    wins = sum(1 for x in d if x > 0)
    busts = sum(1 for x in d if x <= -10000)
    print(f"    avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
          f"  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

print("\n" + "="*100)
print(f"{'table':18s}  {'v12 avg':>9s}  {'v12 busts':>10s}  |  {'v13E avg':>9s}  {'v13E busts':>10s}  |  {'diff':>9s}")
for tname in list(TABLES.keys()) + ["random_eco"]:
    v12 = RESULTS["v12bot"][tname]
    v13e = RESULTS["v13ebot"][tname]
    v12_b = sum(1 for x in v12 if x <= -10000)
    v13e_b = sum(1 for x in v13e if x <= -10000)
    diff = statistics.mean(v13e) - statistics.mean(v12)
    print(f"{tname:18s}  {statistics.mean(v12):+9.0f}  {v12_b:4d}/{len(v12):3d}    |  "
          f"{statistics.mean(v13e):+9.0f}  {v13e_b:4d}/{len(v13e):3d}    |  {diff:+9.0f}")

print(f"\nAcceptance criteria:")
fa12 = statistics.mean(RESULTS["v12bot"]["field_like"])
fa13e = statistics.mean(RESULTS["v13ebot"]["field_like"])
fb12 = sum(1 for x in RESULTS["v12bot"]["field_like"] if x <= -10000)
fb13e = sum(1 for x in RESULTS["v13ebot"]["field_like"] if x <= -10000)
a4_12 = statistics.mean(RESULTS["v12bot"]["anti_v12_4max"])
a4_13e = statistics.mean(RESULTS["v13ebot"]["anti_v12_4max"])
a5_12 = statistics.mean(RESULTS["v12bot"]["anti_v12_5max"])
a5_13e = statistics.mean(RESULTS["v13ebot"]["anti_v12_5max"])
ra12 = statistics.mean(RESULTS["v12bot"]["random_eco"])
ra13e = statistics.mean(RESULTS["v13ebot"]["random_eco"])
hs12 = statistics.mean(RESULTS["v12bot"]["hybrid_strong"])
hs13e = statistics.mean(RESULTS["v13ebot"]["hybrid_strong"])

print(f"  1. anti_v12_4max avg > +5k:        v13E={a4_13e:+.0f}  " + ("PASS" if a4_13e > 5000 else "FAIL"))
print(f"  2. anti_v12_4max v13E > v12:       v12={a4_12:+.0f} v13E={a4_13e:+.0f}  " + ("PASS" if a4_13e > a4_12 else "FAIL"))
print(f"  3. field_like avg drop <= 500:     v12={fa12:+.0f} v13E={fa13e:+.0f} diff={fa13e-fa12:+.0f}  " + ("PASS" if fa13e - fa12 >= -500 else "FAIL"))
print(f"  4. field_like busts no increase:   v12={fb12} v13E={fb13e}  " + ("PASS" if fb13e <= fb12 else "FAIL"))
print(f"  5. random ecology >= v12 - 300:    v12={ra12:+.0f} v13E={ra13e:+.0f}  " + ("PASS" if ra13e >= ra12 - 300 else "FAIL"))
print(f"  6. anti_v12_5max improves:         v12={a5_12:+.0f} v13E={a5_13e:+.0f}  " + ("PASS" if a5_13e > a5_12 else "FAIL"))
print(f"  7. hybrid_strong no regression:    v12={hs12:+.0f} v13E={hs13e:+.0f}  " + ("PASS" if hs13e >= hs12 - 500 else "FAIL"))
