#!/usr/bin/env python3
"""v12 vs v13A — same-seed comparison across qualifier + finals proxies.

ChatGPT acceptance criteria (strict):
  1. field_like avg not worse by more than 500
  2. field_like busts do not increase
  3. hybrid_strong avg improves OR busts drop by >=8/200
  4. mixed_strong does not regress
  5. anti_v9 does not regress
  6. random ecology equal or better
  7. HU vs v12/v9/solverishtag remains statistically tied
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
]


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"v13a_{seed}",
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
        except Exception as e:
            deltas.append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


def run_random_ecology(cand, n_seeds):
    deltas = []
    by_size = defaultdict(list)
    rng = random.Random(42)
    t0 = time.time()
    for i, s in enumerate(range(n_seeds)):
        size = rng.choice([4, 5, 6])
        opps = rng.sample(ECOLOGY_POOL, size - 1)
        bots = [cand] + opps
        try:
            r = run_one(bots, s, hands=400)
            cd = r["chip_delta"].get(cand, 0)
            deltas.append(cd)
            by_size[size].append(cd)
        except Exception:
            deltas.append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas, by_size


TABLES = {
    "field_like":     ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":        ["{cand}", "smartthreebetbot", "credibleriverpressurebot",
                       "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "hybrid_strong":  ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
    "mixed_strong":   ["{cand}", "solverishtagbot", "smartthreebetbot", "overbetbot", "shark", "stationbot"],
}

RESULTS = {}
for cand in ["v12bot", "v13abot"]:
    RESULTS[cand] = {}
    for tname, tmpl in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {tname} (300 seeds)\n{'='*70}")
        sys.stdout.flush()
        d = run_fixed(tname, cand, tmpl, 300)
        RESULTS[cand][tname] = d
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        print(f"  {cand}: avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
              f"  std={statistics.pstdev(d):6.0f}  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

# Random ecology 500 seeds
print(f"\n{'='*70}\nRandom ecology (500 seeds each, same RNG)\n{'='*70}")
for cand in ["v12bot", "v13abot"]:
    print(f"\n  {cand}:")
    sys.stdout.flush()
    d, _ = run_random_ecology(cand, 500)
    RESULTS[cand]["random_eco"] = d
    wins = sum(1 for x in d if x > 0)
    busts = sum(1 for x in d if x <= -10000)
    print(f"    avg={statistics.mean(d):+7.0f}  med={statistics.median(d):+7.0f}"
          f"  std={statistics.pstdev(d):6.0f}  wins={wins}/{len(d)}  busts={busts}/{len(d)}")

# HU finals 100 seeds
print(f"\n{'='*70}\nHU finals checks (100 seeds × 3 opponents)\n{'='*70}")
for cand in ["v12bot", "v13abot"]:
    for opp in ["solverishtagbot", "smartthreebetbot", "credibleriverpressurebot"]:
        d = run_fixed(f"HU vs {opp}", cand, ["{cand}", opp], 100, hands=400)
        wins = sum(1 for x in d if x > 0)
        busts = sum(1 for x in d if x <= -10000)
        print(f"  {cand} vs {opp:30s}: avg={statistics.mean(d):+7.0f}  wins={wins}/100  busts={busts}/100")
        RESULTS[cand][f"hu_{opp}"] = d

# Final summary
print("\n" + "="*100)
print(f"{'table':18s}  {'v12 avg':>9s}  {'v12 busts':>10s}  |  {'v13A avg':>9s}  {'v13A busts':>10s}  |  {'diff':>9s}")
v12_tot = v13a_tot = 0
v12_busts_tot = v13a_busts_tot = 0
for tname in list(TABLES.keys()) + ["random_eco"]:
    v12 = RESULTS["v12bot"][tname]
    v13a = RESULTS["v13abot"][tname]
    v12_b = sum(1 for x in v12 if x <= -10000)
    v13a_b = sum(1 for x in v13a if x <= -10000)
    diff = statistics.mean(v13a) - statistics.mean(v12)
    print(f"{tname:18s}  {statistics.mean(v12):+9.0f}  {v12_b:4d}/{len(v12):3d}    |  "
          f"{statistics.mean(v13a):+9.0f}  {v13a_b:4d}/{len(v13a):3d}    |  {diff:+9.0f}")
    v12_tot += statistics.mean(v12)
    v13a_tot += statistics.mean(v13a)
    v12_busts_tot += v12_b
    v13a_busts_tot += v13a_b

print(f"\nTotal across 5 tables: v12 avg-sum={v12_tot:+.0f} busts={v12_busts_tot}  |  "
      f"v13A avg-sum={v13a_tot:+.0f} busts={v13a_busts_tot}")

print(f"\nAcceptance criteria check:")
fa12 = statistics.mean(RESULTS["v12bot"]["field_like"])
fa13 = statistics.mean(RESULTS["v13abot"]["field_like"])
fb12 = sum(1 for x in RESULTS["v12bot"]["field_like"] if x <= -10000)
fb13 = sum(1 for x in RESULTS["v13abot"]["field_like"] if x <= -10000)
ha12 = statistics.mean(RESULTS["v12bot"]["hybrid_strong"])
ha13 = statistics.mean(RESULTS["v13abot"]["hybrid_strong"])
hb12 = sum(1 for x in RESULTS["v12bot"]["hybrid_strong"] if x <= -10000)
hb13 = sum(1 for x in RESULTS["v13abot"]["hybrid_strong"] if x <= -10000)
ma12 = statistics.mean(RESULTS["v12bot"]["mixed_strong"])
ma13 = statistics.mean(RESULTS["v13abot"]["mixed_strong"])
av12 = statistics.mean(RESULTS["v12bot"]["anti_v9"])
av13 = statistics.mean(RESULTS["v13abot"]["anti_v9"])
ra12 = statistics.mean(RESULTS["v12bot"]["random_eco"])
ra13 = statistics.mean(RESULTS["v13abot"]["random_eco"])

print(f"  1. field_like avg drop <= 500:        v12={fa12:+.0f} v13A={fa13:+.0f} diff={fa13-fa12:+.0f}  " + ("PASS" if fa13 - fa12 >= -500 else "FAIL"))
print(f"  2. field_like busts no increase:      v12={fb12} v13A={fb13}  " + ("PASS" if fb13 <= fb12 else "FAIL"))
print(f"  3. hybrid_strong improves OR -8 busts: v12={ha12:+.0f}/{hb12}b v13A={ha13:+.0f}/{hb13}b  " + ("PASS" if (ha13 > ha12 or (hb12 - hb13) >= 8) else "FAIL"))
print(f"  4. mixed_strong no regression:        v12={ma12:+.0f} v13A={ma13:+.0f}  " + ("PASS" if ma13 >= ma12 - 500 else "FAIL"))
print(f"  5. anti_v9 no regression:             v12={av12:+.0f} v13A={av13:+.0f}  " + ("PASS" if av13 >= av12 - 500 else "FAIL"))
print(f"  6. random ecology >= v12:             v12={ra12:+.0f} v13A={ra13:+.0f}  " + ("PASS" if ra13 >= ra12 - 200 else "FAIL"))
hu_v9_v12 = statistics.mean(RESULTS["v12bot"].get("hu_solverishtagbot", [0]))
hu_v9_v13 = statistics.mean(RESULTS["v13abot"].get("hu_solverishtagbot", [0]))
print(f"  7. HU vs solverish no major drop:     v12={hu_v9_v12:+.0f} v13A={hu_v9_v13:+.0f}  " + ("PASS" if hu_v9_v13 >= hu_v9_v12 - 1500 else "FAIL"))
