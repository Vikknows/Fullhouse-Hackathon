#!/usr/bin/env python3
"""v12 format-correct stress test.

Fullhouse rules say: 4-6 player tables, ranked by chip EV.
Previous testing was almost exclusively 6-max. This audit covers all
table sizes the actual qualifier will use, plus random ecology.

Phases:
  1. 6-max baseline (200 seeds — quick refresh)
  2. 5-player suite (300 seeds × 3 table compositions)
  3. 4-player suite (300 seeds × 3 table compositions)
  4. Random ecology (1000 seeds, random size 4/5/6, random opponents)
  5. Finals 200-hand HU brackets (50 seeds × 5 opponents)
  6. Finals 200-hand 4-player brackets (50 seeds × 3 tables)

Output: full distribution stats per test (avg, median, std, p5, p10,
positive rate, bust rate, table wins, worst 20 seeds).
"""
import sys, os, time, statistics, random, json
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

CAND = "v12bot"
random.seed(42)  # deterministic ecology sampling

# Bot pool for random ecology — everything except CAND
ECOLOGY_POOL = [
    "template", "shark", "aggressor", "mathematician", "stationbot", "nitbot",
    "overbetbot", "threebetbot", "smallbetbot", "solverishtagbot",
    "smartthreebetbot", "credibleriverpressurebot", "earlycheckraisevaluebot",
    "trapstationbot", "mirrorv9lite", "v9bot", "v6bot",
]


def run_one(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"audit_{seed}_{len(bots)}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def report(name, deltas, n_opps):
    """Print full distribution stats for candidate."""
    n = len(deltas)
    if n == 0:
        print(f"{name}: NO DATA")
        return {}
    deltas_sorted = sorted(deltas)
    avg = statistics.mean(deltas)
    med = statistics.median(deltas)
    std = statistics.pstdev(deltas)
    p5 = deltas_sorted[max(0, n*5//100 - 1)]
    p10 = deltas_sorted[max(0, n*10//100 - 1)]
    wins = sum(1 for x in deltas if x > 0)
    busts = sum(1 for x in deltas if x <= -10000)
    worst20 = deltas_sorted[:20]
    print(f"\n  {name} ({n} matches, {n_opps} opps avg):")
    print(f"    avg={avg:+7.0f}  med={med:+7.0f}  std={std:6.0f}")
    print(f"    p5={p5:+7.0f}  p10={p10:+7.0f}")
    print(f"    positive={wins}/{n} ({100*wins/n:.0f}%)  busts={busts}/{n} ({100*busts/n:.0f}%)")
    print(f"    worst 20: {worst20[:10]} ... (range {worst20[0]} to {worst20[-1]})")
    return {
        "n": n, "avg": avg, "med": med, "std": std,
        "p5": p5, "p10": p10, "wins": wins, "busts": busts,
    }


def run_fixed_table(name, bots, n_seeds, hands=400):
    print(f"\n{'='*72}\n{name}\n{'='*72}")
    sys.stdout.flush()
    cand_deltas = []
    table_wins = 0
    t0 = time.time()
    for i, s in enumerate(range(n_seeds)):
        try:
            r = run_one(bots, s, hands=hands)
            cd = r["chip_delta"].get(CAND, 0)
            cand_deltas.append(cd)
            if max(r["chip_delta"].values()) == cd:
                table_wins += 1
        except Exception as e:
            cand_deltas.append(0)
            print(f"    seed {s} error: {e}")
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    stats = report(name, cand_deltas, len(bots) - 1)
    stats["table_wins"] = table_wins
    return stats, cand_deltas


def run_random_ecology(n_seeds):
    print(f"\n{'='*72}\nRandom ecology (n={n_seeds}, table sizes 4/5/6 mixed)\n{'='*72}")
    sys.stdout.flush()
    cand_deltas = []
    by_size = defaultdict(list)
    t0 = time.time()
    for i, s in enumerate(range(n_seeds)):
        # Random size 4-6
        size = random.choice([4, 5, 6])
        # Sample size-1 opponents
        opponents = random.sample(ECOLOGY_POOL, size - 1)
        bots = [CAND] + opponents
        try:
            r = run_one(bots, s, hands=400)
            cd = r["chip_delta"].get(CAND, 0)
            cand_deltas.append(cd)
            by_size[size].append(cd)
        except Exception as e:
            cand_deltas.append(0)
        if (i + 1) % 100 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (n_seeds - i - 1)
            print(f"    {i+1}/{n_seeds} (eta {eta:.0f}s)")
            sys.stdout.flush()
    print(f"\n  Overall random ecology:")
    report("All random", cand_deltas, 0)
    for sz in sorted(by_size.keys()):
        print(f"\n  Size {sz}-player subset:")
        report(f"{sz}-player", by_size[sz], sz - 1)
    return cand_deltas, by_size


# ===== Phase 1: 6-max baseline refresh =====
print("="*78)
print("PHASE 1 — 6-max baseline (200 seeds, refresh)")
print("="*78)
stats_6_baseline, _ = run_fixed_table(
    "v12 + shark + template + aggressor + mathematician + stationbot",
    [CAND, "shark", "template", "aggressor", "mathematician", "stationbot"],
    200,
)

# ===== Phase 2: 5-player suite =====
print("\n" + "="*78)
print("PHASE 2 — 5-player suite (300 seeds × 3 tables)")
print("="*78)
five_results = {}
for i, table in enumerate([
    ([CAND, "shark", "template", "aggressor", "mathematician"], "5p-A: references"),
    ([CAND, "shark", "stationbot", "overbetbot", "threebetbot"], "5p-B: mixed exploit"),
    ([CAND, "solverishtagbot", "smartthreebetbot", "stationbot", "shark"], "5p-C: strong"),
]):
    bots, label = table
    stats, _ = run_fixed_table(label, bots, 300)
    five_results[label] = stats

# ===== Phase 3: 4-player suite =====
print("\n" + "="*78)
print("PHASE 3 — 4-player suite (300 seeds × 3 tables)")
print("="*78)
four_results = {}
for i, table in enumerate([
    ([CAND, "shark", "template", "aggressor"], "4p-A: references"),
    ([CAND, "solverishtagbot", "smartthreebetbot", "stationbot"], "4p-B: strong"),
    ([CAND, "overbetbot", "threebetbot", "credibleriverpressurebot"], "4p-C: hostile"),
]):
    bots, label = table
    stats, _ = run_fixed_table(label, bots, 300)
    four_results[label] = stats

# ===== Phase 4: Random ecology =====
print("\n" + "="*78)
print("PHASE 4 — Random ecology (1000 seeds)")
print("="*78)
random_deltas, by_size = run_random_ecology(1000)

# ===== Phase 5: Finals 200-hand HU brackets =====
print("\n" + "="*78)
print("PHASE 5 — Finals 200-hand HU brackets")
print("="*78)
hu_finals = {}
for opp in ["solverishtagbot", "smartthreebetbot", "credibleriverpressurebot",
            "mirrorv9lite", "v9bot"]:
    stats, _ = run_fixed_table(f"HU 200h vs {opp}", [CAND, opp], 100, hands=200)
    hu_finals[opp] = stats

# ===== Phase 6: Finals 200-hand 4-player brackets =====
print("\n" + "="*78)
print("PHASE 6 — Finals 200-hand 4-player brackets")
print("="*78)
finals_4p = {}
for i, table in enumerate([
    ([CAND, "solverishtagbot", "smartthreebetbot", "stationbot"], "4p-200h-A"),
    ([CAND, "overbetbot", "threebetbot", "shark"], "4p-200h-B"),
    ([CAND, "v9bot", "mirrorv9lite", "solverishtagbot"], "4p-200h-C"),
]):
    bots, label = table
    stats, _ = run_fixed_table(label, bots, 100, hands=200)
    finals_4p[label] = stats

# ===== Final summary =====
print("\n" + "="*78)
print("AUDIT SUMMARY — v12 across qualifier + finals format")
print("="*78)
print(f"\n6-max baseline (200s): avg={stats_6_baseline['avg']:+.0f}  busts={stats_6_baseline['busts']}/200")

print(f"\n5-player tables (300s each):")
for label, s in five_results.items():
    print(f"  {label}: avg={s['avg']:+.0f}  med={s['med']:+.0f}  busts={s['busts']}/{s['n']}  p10={s['p10']:+.0f}")

print(f"\n4-player tables (300s each):")
for label, s in four_results.items():
    print(f"  {label}: avg={s['avg']:+.0f}  med={s['med']:+.0f}  busts={s['busts']}/{s['n']}  p10={s['p10']:+.0f}")

print(f"\nRandom ecology (1000s):")
overall = report("Overall random", random_deltas, 0)
for sz in sorted(by_size.keys()):
    s = report(f"Size {sz}", by_size[sz], sz-1)

print(f"\n200-hand HU finals brackets:")
for opp, s in hu_finals.items():
    print(f"  vs {opp}: avg={s['avg']:+.0f}  busts={s['busts']}/{s['n']}  wins={s['wins']}/{s['n']}")

print(f"\n200-hand 4p finals brackets:")
for label, s in finals_4p.items():
    print(f"  {label}: avg={s['avg']:+.0f}  med={s['med']:+.0f}  busts={s['busts']}/{s['n']}")

# Save random ecology busts for trace
bust_seeds_by_size = {}
for sz, deltas in by_size.items():
    bust_seeds_by_size[str(sz)] = [i for i, d in enumerate(deltas) if d <= -10000]
with open("v12_audit_busts.json", "w") as f:
    json.dump(bust_seeds_by_size, f, indent=2)
print(f"\nAudit complete. Bust seeds saved to v12_audit_busts.json")
