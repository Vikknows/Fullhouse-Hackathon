#!/usr/bin/env python3
"""v11 vs v9 — does tighter UTG/MP open reduce 6-max busts without hurting field_like?

Acceptance criteria:
  1. field_like avg >= v9 (no regression on qualifier proxy)
  2. field_like busts <= v9
  3. anti-v9 6-max avg >= v9 (target: beat solverishtag this time)
  4. anti-v9 6-max busts < v9 (the specific leak we're patching)
  5. total busts across all tables <= v9
"""
import subprocess, re, statistics, sys, time

CANDIDATES = ["v9bot", "v11bot"]
SEEDS = list(range(100))

TABLES = {
    "field_like":   ["{cand}", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":      ["{cand}", "smartthreebetbot", "credibleriverpressurebot",
                     "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "mixed_strong": ["{cand}", "solverishtagbot", "smartthreebetbot",
                     "overbetbot", "shark", "stationbot"],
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
    t0 = time.time()
    for i, s in enumerate(SEEDS):
        cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in folders] + [
            "--hands", "400", "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        res = parse_match(r.stdout, names)
        for b, d in res.items():
            deltas[b].append(d)
        if (i + 1) % 25 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(SEEDS) - i - 1)
            print(f"    {i+1}/{len(SEEDS)} (eta {eta:.0f}s)")
            sys.stdout.flush()
    return deltas


RESULTS = {}
for cand in CANDIDATES:
    RESULTS[cand] = {}
    for table_name, bots in TABLES.items():
        print(f"\n{'='*70}\n{cand} on {table_name}\n{'='*70}")
        sys.stdout.flush()
        deltas = run_table(cand, table_name, bots)
        RESULTS[cand][table_name] = deltas
        my = deltas.get(cand, [])
        wins = sum(1 for x in my if x > 0)
        busts = sum(1 for x in my if x <= -10000)
        print(f"  {cand}: avg={statistics.mean(my):+7.0f}  med={statistics.median(my):+7.0f}"
              f"  std={statistics.pstdev(my):6.0f}  wins={wins}/{len(my)}  busts={busts}/{len(my)}")

print("\n" + "="*100)
print(f"{'table':16s}  {'v9 avg':>9s}  {'v9 med':>9s}  {'v9 busts':>9s}  |  "
      f"{'v11 avg':>9s}  {'v11 med':>9s}  {'v11 busts':>9s}  |  {'diff':>9s}  {'2*SE':>6s}")
v9_total = v11_total = 0
v9_busts_total = v11_busts_total = 0
for table_name in TABLES.keys():
    v9 = RESULTS["v9bot"][table_name].get("v9bot", [])
    v11 = RESULTS["v11bot"][table_name].get("v11bot", [])
    v9_busts = sum(1 for x in v9 if x <= -10000)
    v11_busts = sum(1 for x in v11 if x <= -10000)
    se = (statistics.pstdev(v9) ** 2 / len(v9) + statistics.pstdev(v11) ** 2 / len(v11)) ** 0.5
    diff = statistics.mean(v11) - statistics.mean(v9)
    sig = "**" if abs(diff) > 2 * se else ""
    v9_total += statistics.mean(v9)
    v11_total += statistics.mean(v11)
    v9_busts_total += v9_busts
    v11_busts_total += v11_busts
    print(f"{table_name:16s}  "
          f"{statistics.mean(v9):+9.0f}  {statistics.median(v9):+9.0f}  {v9_busts:4d}/{len(v9):3d}  |  "
          f"{statistics.mean(v11):+9.0f}  {statistics.median(v11):+9.0f}  {v11_busts:4d}/{len(v11):3d}  |  "
          f"{diff:+9.0f}  {int(2*se):6d} {sig}")

print(f"\nTOTAL across 4 tables: v9 avg-sum={v9_total:+.0f} busts={v9_busts_total}/400  |  "
      f"v11 avg-sum={v11_total:+.0f} busts={v11_busts_total}/400")
print(f"\nAcceptance criteria for v11 (vs v9):")
field_v9_avg = statistics.mean(RESULTS["v9bot"]["field_like"]["v9bot"])
field_v11_avg = statistics.mean(RESULTS["v11bot"]["field_like"]["v11bot"])
field_v9_busts = sum(1 for x in RESULTS["v9bot"]["field_like"]["v9bot"] if x<=-10000)
field_v11_busts = sum(1 for x in RESULTS["v11bot"]["field_like"]["v11bot"] if x<=-10000)
av9_v9_avg = statistics.mean(RESULTS["v9bot"]["anti_v9"]["v9bot"])
av9_v11_avg = statistics.mean(RESULTS["v11bot"]["anti_v9"]["v11bot"])
av9_v9_busts = sum(1 for x in RESULTS["v9bot"]["anti_v9"]["v9bot"] if x<=-10000)
av9_v11_busts = sum(1 for x in RESULTS["v11bot"]["anti_v9"]["v11bot"] if x<=-10000)
print(f"  1. field_like avg >= v9:      v9={field_v9_avg:+.0f}  v11={field_v11_avg:+.0f}  " + ("PASS" if field_v11_avg >= field_v9_avg else "FAIL"))
print(f"  2. field_like busts <= v9:    v9={field_v9_busts}  v11={field_v11_busts}  " + ("PASS" if field_v11_busts <= field_v9_busts else "FAIL"))
print(f"  3. anti_v9 avg >= v9:         v9={av9_v9_avg:+.0f}  v11={av9_v11_avg:+.0f}  " + ("PASS" if av9_v11_avg >= av9_v9_avg else "FAIL"))
print(f"  4. anti_v9 busts < v9:        v9={av9_v9_busts}  v11={av9_v11_busts}  " + ("PASS" if av9_v11_busts < av9_v9_busts else "FAIL"))
print(f"  5. total busts <= v9:         v9={v9_busts_total}  v11={v11_busts_total}  " + ("PASS" if v11_busts_total <= v9_busts_total else "FAIL"))
