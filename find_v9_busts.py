#!/usr/bin/env python3
"""Find v9's bust seeds in each of the 3 test tables (200 seeds each).
Saves to v9_bust_seeds.json for the trace step.
"""
import subprocess
import re
import json
import sys

TABLES = {
    "field_like":    ["v9bot", "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":       ["v9bot", "smartthreebetbot", "credibleriverpressurebot",
                      "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "hybrid_strong": ["v9bot", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}

bust_seeds = {}
for table_name, bots in TABLES.items():
    busts = []
    print(f"\nScanning {table_name}...")
    sys.stdout.flush()
    for s in range(200):
        cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in bots] + [
            "--hands", "400", "--seed", str(s)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        for line in r.stdout.split('\n'):
            m = re.match(r'\s*v9bot\s+(\d+)\s+([+-]?\s*\d+)', line)
            if m:
                delta = int(m.group(2).replace(' ', ''))
                if delta <= -10000:
                    busts.append(s)
                break
        if (s + 1) % 50 == 0:
            print(f"  {s+1}/200 ({len(busts)} busts so far)")
            sys.stdout.flush()
    bust_seeds[table_name] = busts
    print(f"  {table_name}: {len(busts)} busts at seeds {busts[:20]}...")

with open("v9_bust_seeds.json", "w") as f:
    json.dump(bust_seeds, f, indent=2)
print(f"\nSaved to v9_bust_seeds.json")
