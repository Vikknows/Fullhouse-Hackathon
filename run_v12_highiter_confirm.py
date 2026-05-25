#!/usr/bin/env python3
"""v12_highiter vs v12 — strict 300-seed confirmation.
Tests field_like + random_eco + hybrid_strong with same seeds.
"""
import sys, os, time, statistics, random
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
    return match_mod.run_match(match_id=f"hi_{seed}", bot_paths=bot_paths,
                                n_hands=hands, verbose=False, seed=seed)


def run_field(cand, table, n):
    deltas = []
    for s in range(n):
        try:
            r = run_one(table, s)
            deltas.append(r["chip_delta"].get(cand, 0))
        except: deltas.append(0)
        if (s+1) % 100 == 0: print(f"    {s+1}/{n}"); sys.stdout.flush()
    return deltas


def run_eco(cand, n):
    deltas = []
    rng = random.Random(42)
    for i in range(n):
        size = rng.choice([4,5,6])
        opps = rng.sample(ECOLOGY_POOL, size-1)
        try:
            r = run_one([cand]+opps, i)
            deltas.append(r["chip_delta"].get(cand, 0))
        except: deltas.append(0)
        if (i+1) % 100 == 0: print(f"    {i+1}/{n}"); sys.stdout.flush()
    return deltas


TABLES = {
    "field_like": ["shark","template","aggressor","mathematician","stationbot"],
    "hybrid_strong": ["v5bot","threebetbot","overbetbot","shark","stationbot"],
}

RESULTS = {}
for cand in ["v12bot", "v12_highiter"]:
    RESULTS[cand] = {}
    for tname, opps in TABLES.items():
        print(f"\n{cand} on {tname} 300s:")
        sys.stdout.flush()
        d = run_field(cand, [cand]+opps, 300)
        RESULTS[cand][tname] = d
        wins = sum(1 for x in d if x>0); busts = sum(1 for x in d if x<=-10000)
        print(f"  avg={statistics.mean(d):+.0f} med={statistics.median(d):+.0f} wins={wins}/300 busts={busts}/300")

    print(f"\n{cand} on random_eco 300s:")
    sys.stdout.flush()
    d = run_eco(cand, 300)
    RESULTS[cand]["random_eco"] = d
    wins = sum(1 for x in d if x>0); busts = sum(1 for x in d if x<=-10000)
    print(f"  avg={statistics.mean(d):+.0f} med={statistics.median(d):+.0f} wins={wins}/300 busts={busts}/300")

print(f"\n{'='*70}")
print(f"{'table':16s}  {'v12 avg':>9s}  {'v12 busts':>9s}  |  {'highiter avg':>13s}  {'highiter busts':>14s}  |  {'diff':>8s}  {'2*SE':>6s}")
for tname in list(TABLES.keys())+["random_eco"]:
    v12 = RESULTS["v12bot"][tname]
    hi = RESULTS["v12_highiter"][tname]
    v12_b = sum(1 for x in v12 if x<=-10000)
    hi_b = sum(1 for x in hi if x<=-10000)
    se = (statistics.pstdev(v12)**2/300 + statistics.pstdev(hi)**2/300)**0.5
    diff = statistics.mean(hi) - statistics.mean(v12)
    sig = "**" if abs(diff) > 2*se else ""
    print(f"{tname:16s}  {statistics.mean(v12):+9.0f}  {v12_b:4d}/300   |  {statistics.mean(hi):+13.0f}  {hi_b:4d}/300       |  {diff:+8.0f}  {int(2*se):6d} {sig}")
