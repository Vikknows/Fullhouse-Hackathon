#!/usr/bin/env python3
"""200-seed confirmation: v9 vs v11 on field_like, anti_v9, hybrid_strong.

Per ChatGPT methodology: run before doing any v12 work. Confirms v11's
improvements are not noise. Same seed range for both candidates.

Output: per-table avg, median, std, busts, positive finishes, table wins
AND records the seeds where v11 busts for the bust-trace step.
"""
import subprocess, re, statistics, sys, time, json

CANDIDATES = ["v9bot", "v11bot"]
SEEDS = list(range(200))

TABLES = {
    "field_like":    ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":       ["{cand}", "smartthreebetbot", "credibleriverpressurebot",
                      "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "hybrid_strong": ["{cand}", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}


def parse_match(out, names):
    res = {}
    for line in out.split('\n'):
        m = re.match(r'\s*(\w+)\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m and m.group(1) in names:
            res[m.group(1)] = int(m.group(3).replace(' ', ''))
    return res


def run_table(cand, table_name, bots):
    folders = [b.format(cand=cand) for b in bots]
    names = set(folders)
    deltas = {b: [] for b in folders}
    bust_seeds = []
    t0 = time.time()
    for i, s in enumerate(SEEDS):
        cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in folders] + [
            "--hands", "400", "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        res = parse_match(r.stdout, names)
        for b, d in res.items():
            deltas[b].append(d)
        if res.get(cand, 0) <= -10000:
            bust_seeds.append(s)
        if (i + 1) % 50 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(SEEDS) - i - 1)
            print(f"    {i+1}/{len(SEEDS)} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas, bust_seeds


RESULTS = {}
BUST_SEEDS = {}
for cand in CANDIDATES:
    RESULTS[cand] = {}
    BUST_SEEDS[cand] = {}
    for table_name, bots in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {table_name} ({len(SEEDS)} seeds)\n{'='*70}")
        sys.stdout.flush()
        deltas, busts = run_table(cand, table_name, bots)
        RESULTS[cand][table_name] = deltas
        BUST_SEEDS[cand][table_name] = busts
        my = deltas.get(cand, [])
        wins = sum(1 for x in my if x > 0)
        bust_n = sum(1 for x in my if x <= -10000)
        # table wins: did the candidate finish first?
        table_wins = 0
        for seed_idx in range(len(SEEDS)):
            this_seed_deltas = {b: deltas[b][seed_idx] for b in deltas if len(deltas[b]) > seed_idx}
            if this_seed_deltas and max(this_seed_deltas.values()) == this_seed_deltas.get(cand, -99999):
                table_wins += 1
        print(f"  {cand}: avg={statistics.mean(my):+7.0f}  med={statistics.median(my):+7.0f}"
              f"  std={statistics.pstdev(my):6.0f}  wins={wins}/{len(my)}  busts={bust_n}/{len(my)}"
              f"  table_wins={table_wins}/{len(my)}")

# Save bust seeds for trace step
with open("v11_bust_seeds.json", "w") as f:
    json.dump(BUST_SEEDS["v11bot"], f, indent=2)

print("\n" + "="*110)
print(f"{'table':16s}  {'v9 avg':>9s}  {'v9 med':>9s}  {'v9 busts':>9s}  {'v9 twin':>9s}  |  "
      f"{'v11 avg':>9s}  {'v11 med':>9s}  {'v11 busts':>9s}  {'v11 twin':>9s}  |  {'diff':>9s}  {'2*SE':>6s}")
v9_total = v11_total = 0
v9_busts_total = v11_busts_total = 0
v9_twin_total = v11_twin_total = 0
for table_name in TABLES.keys():
    v9 = RESULTS["v9bot"][table_name].get("v9bot", [])
    v11 = RESULTS["v11bot"][table_name].get("v11bot", [])
    v9_busts = sum(1 for x in v9 if x <= -10000)
    v11_busts = sum(1 for x in v11 if x <= -10000)
    # Table wins
    v9_twin = 0
    v11_twin = 0
    for i in range(len(SEEDS)):
        v9_table = {b: RESULTS["v9bot"][table_name][b][i] for b in RESULTS["v9bot"][table_name]}
        v11_table = {b: RESULTS["v11bot"][table_name][b][i] for b in RESULTS["v11bot"][table_name]}
        if v9_table and max(v9_table.values()) == v9_table.get("v9bot", -99999):
            v9_twin += 1
        if v11_table and max(v11_table.values()) == v11_table.get("v11bot", -99999):
            v11_twin += 1
    se = (statistics.pstdev(v9) ** 2 / len(v9) + statistics.pstdev(v11) ** 2 / len(v11)) ** 0.5
    diff = statistics.mean(v11) - statistics.mean(v9)
    sig = "**" if abs(diff) > 2 * se else ""
    v9_total += statistics.mean(v9)
    v11_total += statistics.mean(v11)
    v9_busts_total += v9_busts
    v11_busts_total += v11_busts
    v9_twin_total += v9_twin
    v11_twin_total += v11_twin
    print(f"{table_name:16s}  "
          f"{statistics.mean(v9):+9.0f}  {statistics.median(v9):+9.0f}  {v9_busts:4d}/{len(v9):3d}  {v9_twin:4d}/{len(v9):3d}  |  "
          f"{statistics.mean(v11):+9.0f}  {statistics.median(v11):+9.0f}  {v11_busts:4d}/{len(v11):3d}  {v11_twin:4d}/{len(v11):3d}  |  "
          f"{diff:+9.0f}  {int(2*se):6d} {sig}")

print(f"\nTOTAL across 3 tables (200 seeds each):")
print(f"  v9:  avg-sum={v9_total:+.0f}  busts={v9_busts_total}/600  table-wins={v9_twin_total}/600")
print(f"  v11: avg-sum={v11_total:+.0f}  busts={v11_busts_total}/600  table-wins={v11_twin_total}/600")
print(f"  diff: avg-sum {v11_total - v9_total:+.0f}  busts {v11_busts_total - v9_busts_total:+d}  table-wins {v11_twin_total - v9_twin_total:+d}")
print(f"\nv11 hybrid_strong bust seeds saved to v11_bust_seeds.json for next-step tracing")
