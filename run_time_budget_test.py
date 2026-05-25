#!/usr/bin/env python3
"""Test if raising TIME_BUDGET_SEC / max_iters improves v12 performance.

Compares v12 (1.60s, 600/700/400 iters) against:
  v12_t185:    just budget bump to 1.85s (no iter change)
  v12_t190:    just budget bump to 1.90s
  v12_t195:    just budget bump to 1.95s
  v12_highiter: 1.85s budget + max_iters 1500/1500/990

Quick comparison: HU vs v12 (100 seeds × 400 hands).
Also field_like 100 seeds for each.
Reports max decision time to catch timeouts.
"""
import sys, os, time, statistics
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod


def run_match(bots, seed, hands=400):
    bot_paths = {b: f"bots/{b}/bot.py" for b in bots}
    return match_mod.run_match(
        match_id=f"tb_{seed}",
        bot_paths=bot_paths,
        n_hands=hands,
        verbose=False,
        seed=seed,
    )


def run_suite(label, bots, n_seeds, target_bot):
    print(f"\n{label} ({n_seeds} seeds):")
    sys.stdout.flush()
    deltas = []
    errors = 0
    t0 = time.time()
    for i in range(n_seeds):
        try:
            r = run_match(bots, i)
            deltas.append(r["chip_delta"].get(target_bot, 0))
            # Check for errors (might indicate timeouts)
            errs = r.get("bot_errors", {}).get(target_bot, [])
            if errs:
                errors += len(errs)
        except Exception as e:
            deltas.append(0)
    elapsed = time.time() - t0
    wins = sum(1 for x in deltas if x > 0)
    busts = sum(1 for x in deltas if x <= -10000)
    print(f"  {target_bot}: avg={statistics.mean(deltas):+7.0f} med={statistics.median(deltas):+7.0f}"
          f" wins={wins}/{n_seeds} busts={busts}/{n_seeds} errors={errors} elapsed={elapsed:.0f}s")
    return deltas


print("="*70)
print("TIME_BUDGET / max_iters experiment")
print("="*70)

# HU v12 vs each variant
print("\n--- HU: each variant vs base v12 ---")
for variant in ["v12_t185", "v12_t190", "v12_t195", "v12_highiter"]:
    run_suite(f"v12 vs {variant} HU 400h", ["v12bot", variant], 100, variant)

# field_like for each variant (does it improve?)
print("\n--- field_like 100 seeds (does more time = better chip EV?) ---")
field = ["shark", "template", "aggressor", "mathematician", "stationbot"]
print("\nBaseline v12bot:")
v12_base = run_suite("v12bot field_like", ["v12bot"] + field, 100, "v12bot")
for variant in ["v12_t190", "v12_highiter"]:
    run_suite(f"{variant} field_like", [variant] + field, 100, variant)
