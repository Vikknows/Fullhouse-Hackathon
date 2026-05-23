#!/usr/bin/env python3
"""Anti-v12 red-team evaluation per ChatGPT methodology.

Find which red-team bot actually damages v12's chip EV across formats.
Reports full distribution including 5th/10th percentile and worst seeds.
"""
import sys, os, time, statistics, random, json
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

CAND = "v12bot"
random.seed(42)

# All bots eligible for random ecology
ECOLOGY_POOL = [
    "template", "shark", "aggressor", "mathematician", "stationbot", "nitbot",
    "overbetbot", "threebetbot", "smallbetbot", "solverishtagbot",
    "smartthreebetbot", "credibleriverpressurebot", "earlycheckraisevaluebot",
    "trapstationbot", "mirrorv9lite", "v9bot", "v6bot",
    # NEW red-team bots
    "profile_switch_bot", "credible_multiway_pressure_bot",
    "smart_short_stack_jam_bot", "fourmax_pressure_bot",
    "trap_station_v2", "solid_tag2",
]


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"av12_{seed}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def full_report(name, deltas, opps_in_table=None):
    n = len(deltas)
    if n == 0: return {}
    ds = sorted(deltas)
    avg = statistics.mean(deltas)
    med = statistics.median(deltas)
    std = statistics.pstdev(deltas)
    p5 = ds[max(0, n*5//100 - 1)]
    p10 = ds[max(0, n*10//100 - 1)]
    wins = sum(1 for x in deltas if x > 0)
    busts = sum(1 for x in deltas if x <= -10000)
    print(f"\n  {name} ({n} matches):")
    print(f"    avg={avg:+7.0f}  med={med:+7.0f}  std={std:6.0f}")
    print(f"    p5={p5:+7.0f}  p10={p10:+7.0f}")
    print(f"    positive={wins}/{n} ({100*wins/n:.0f}%)  busts={busts}/{n} ({100*busts/n:.0f}%)")
    print(f"    worst 20: {ds[:10]} ...")
    return {"avg": avg, "med": med, "std": std, "p5": p5, "p10": p10, "wins": wins, "busts": busts, "n": n}


def run_table(name, bots, n_seeds, hands=400):
    print(f"\n{'='*72}\n{name}\n{'='*72}")
    sys.stdout.flush()
    cand_deltas = []
    opponent_deltas = defaultdict(list)
    bust_seed_opps = []  # (seed, [opps]) for bust seeds
    table_wins = 0
    t0 = time.time()
    for i, s in enumerate(range(n_seeds)):
        try:
            r = run_one(bots, s, hands=hands)
            cd = r["chip_delta"].get(CAND, 0)
            cand_deltas.append(cd)
            for b in bots:
                if b != CAND:
                    opponent_deltas[b].append(r["chip_delta"].get(b, 0))
            if max(r["chip_delta"].values()) == cd:
                table_wins += 1
            if cd <= -10000:
                bust_seed_opps.append((s, [b for b in bots if b != CAND]))
        except Exception as e:
            cand_deltas.append(0)
            print(f"    seed {s} error: {e}")
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    stats = full_report(name, cand_deltas)
    stats["table_wins"] = table_wins
    print(f"    table_wins: {table_wins}/{n_seeds}")
    # Per-opponent performance
    print(f"    opponents:")
    for b, ds in opponent_deltas.items():
        if ds:
            print(f"      {b:30s} avg={statistics.mean(ds):+7.0f}  busts={sum(1 for x in ds if x<=-10000)}/{len(ds)}")
    return stats, bust_seed_opps


# ===== Tables =====
print("="*78)
print("ANTI-v12 RED-TEAM EVALUATION")
print("="*78)

stats_6max, busts_6max = run_table(
    "A. anti_v12_6max (300 seeds)",
    [CAND, "profile_switch_bot", "credible_multiway_pressure_bot",
     "smart_short_stack_jam_bot", "trap_station_v2", "solid_tag2"],
    300,
)

stats_5max, busts_5max = run_table(
    "B. anti_v12_5max (300 seeds)",
    [CAND, "profile_switch_bot", "credible_multiway_pressure_bot",
     "fourmax_pressure_bot", "solid_tag2"],
    300,
)

stats_4max, busts_4max = run_table(
    "C. anti_v12_4max (300 seeds)",
    [CAND, "fourmax_pressure_bot", "smart_short_stack_jam_bot", "solid_tag2"],
    300,
)

stats_hybrid, busts_hybrid = run_table(
    "D. hybrid_qualifier (300 seeds)",
    [CAND, "solid_tag2", "smartthreebetbot", "overbetbot", "shark", "stationbot"],
    300,
)

# ===== Random ecology =====
print(f"\n{'='*72}\nE. random_ecology (1000 seeds, mixed sizes, all bots)\n{'='*72}")
sys.stdout.flush()
ecology_deltas = []
ecology_by_size = defaultdict(list)
worst_ecology_seeds = []  # (seed, delta, opps)
rng = random.Random(42)
t0 = time.time()
for i in range(1000):
    size = rng.choice([4, 5, 6])
    opps = rng.sample(ECOLOGY_POOL, size - 1)
    bots = [CAND] + opps
    try:
        r = run_one(bots, i, hands=400)
        cd = r["chip_delta"].get(CAND, 0)
        ecology_deltas.append(cd)
        ecology_by_size[size].append(cd)
        if cd <= -10000:
            worst_ecology_seeds.append((i, cd, opps))
    except Exception:
        ecology_deltas.append(0)
    if (i + 1) % 100 == 0:
        elapsed = time.time() - t0
        eta = elapsed / (i + 1) * (1000 - i - 1)
        print(f"    {i+1}/1000 (eta {eta:.0f}s)")
        sys.stdout.flush()

eco_stats = full_report("Overall ecology", ecology_deltas)
for sz in sorted(ecology_by_size.keys()):
    full_report(f"  Size {sz}", ecology_by_size[sz])

# Count how often each red-team bot appeared in v12's busts
print(f"\n  Bust-seed opponent frequency (which bots appear when v12 busts):")
bust_opp_counts = defaultdict(int)
for seed, delta, opps in worst_ecology_seeds:
    for o in opps:
        bust_opp_counts[o] += 1
total_busts = len(worst_ecology_seeds)
for opp, cnt in sorted(bust_opp_counts.items(), key=lambda x: -x[1]):
    pct = 100 * cnt / max(total_busts, 1)
    print(f"    {opp:32s} {cnt:3d}/{total_busts} ({pct:.0f}%)")

# ===== Final summary =====
print("\n" + "="*78)
print("ANTI-v12 SCORECARD")
print("="*78)
print(f"\n{'test':25s}  {'avg':>9s}  {'med':>9s}  {'p10':>9s}  {'busts':>9s}  {'table_wins':>11s}")
for name, s in [("A. anti_6max", stats_6max), ("B. anti_5max", stats_5max),
                ("C. anti_4max", stats_4max), ("D. hybrid_qual", stats_hybrid)]:
    print(f"{name:25s}  {s['avg']:+9.0f}  {s['med']:+9.0f}  {s['p10']:+9.0f}  {s['busts']:4d}/{s['n']:3d}  {s.get('table_wins', 0):4d}/{s['n']:3d}")
print(f"{'E. random_ecology':25s}  {eco_stats['avg']:+9.0f}  {eco_stats['med']:+9.0f}  {eco_stats['p10']:+9.0f}  {eco_stats['busts']:4d}/{eco_stats['n']:4d}")

print(f"\n{'='*78}")
print(f"LEAK DETECTION (per ChatGPT thresholds)")
print(f"{'='*78}")
print(f"  v12 avg drops below +5k in any anti-v12 table:")
for name, s in [("A.6max", stats_6max), ("B.5max", stats_5max), ("C.4max", stats_4max)]:
    flag = "ALARM" if s['avg'] < 5000 else "OK"
    print(f"    {name}: avg={s['avg']:+.0f}  [{flag}]")
print(f"  v12 bust rate > 35% in any anti-v12 table:")
for name, s in [("A.6max", stats_6max), ("B.5max", stats_5max), ("C.4max", stats_4max)]:
    bust_pct = 100 * s['busts'] / s['n']
    flag = "ALARM" if bust_pct > 35 else "OK"
    print(f"    {name}: busts={s['busts']}/{s['n']} ({bust_pct:.0f}%)  [{flag}]")
print(f"  v12 random ecology 10th percentile:")
flag = "ALARM" if eco_stats['p10'] <= -10000 else "OK"
print(f"    p10={eco_stats['p10']:+.0f}  [{flag}]")

# Save data
with open("anti_v12_data.json", "w") as f:
    json.dump({
        "anti_6max": stats_6max, "anti_5max": stats_5max, "anti_4max": stats_4max,
        "hybrid": stats_hybrid, "ecology": eco_stats,
        "bust_opp_counts": dict(bust_opp_counts),
    }, f, indent=2)
print(f"\nData saved to anti_v12_data.json")
