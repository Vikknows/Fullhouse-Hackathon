#!/usr/bin/env python3
"""
debug_match.py — Diagnostic harness for bot iteration.

What it does:
  1. Runs N matches across multiple seeds (default 50)
  2. Logs every decision your bot makes (hand, street, board, equity, action, reason)
  3. Identifies the biggest losing hands for your bot
  4. Computes summary stats: win rate, bust rate, avg/median delta, std dev
  5. Compares against v1bot and reference bots
  6. Outputs a markdown report at ./debug_report.md

Usage:
    # Quick HU sanity check (5 seeds, fast):
    python3 debug_match.py --mode hu --bot v3bot --hands 400 --seeds 5

    # Full 6-max diagnostic (recommended before submitting):
    python3 debug_match.py --mode 6max --bot v3bot --hands 400 --seeds 30

    # Compare two bots:
    python3 debug_match.py --mode compare --bot v3bot --vs v1bot --hands 400 --seeds 30

    # See what your bot is THINKING on hands it loses big:
    python3 debug_match.py --mode trace --bot v3bot --seed 4 --hands 50

Outputs:
  - debug_report.md     human-readable summary
  - debug_hands.json    every hand's full decision trace (for deeper analysis)
"""
import argparse
import importlib.util
import json
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

# Set up paths — assumes we're running from inside fullhouse-engine-main/
SCRIPT_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(SCRIPT_DIR))

# Try importing engine — fall back to subprocess mode if it fails
try:
    from engine.game import PokerEngine, STARTING_STACK
    INPROCESS = True
except ImportError:
    INPROCESS = False
    print("WARNING: Cannot import engine in-process. Using subprocess mode (slower).")


REF_BOTS = ["template", "shark", "aggressor", "mathematician"]


def load_bot(bot_name):
    """Load a bot module from bots/<bot_name>/bot.py"""
    path = SCRIPT_DIR / "bots" / bot_name / "bot.py"
    if not path.exists():
        raise FileNotFoundError(f"Bot not found: {path}")
    spec = importlib.util.spec_from_file_location(f"bot_{bot_name}", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_match_inprocess(bot_modules, hands=400, seed=None, trace=False):
    """Run a match in-process. Returns dict with deltas and (optionally) per-hand traces."""
    bot_ids = list(bot_modules.keys())
    stacks = {b: STARTING_STACK for b in bot_ids}
    match_action_log = []
    dealer = 0
    hand_traces = []
    decision_times = defaultdict(list)
    exceptions = defaultdict(int)

    # Warmup
    for bid, mod in bot_modules.items():
        try:
            mod.decide({"type": "warmup"})
        except Exception:
            pass

    hand_num = 0
    for hand_num in range(hands):
        alive = [b for b in bot_ids if stacks[b] > 0]
        if len(alive) < 2:
            break

        stacks_before = dict(stacks)
        engine = PokerEngine(
            hand_id=f"d{hand_num:04d}",
            bot_ids=alive,
            dealer_seat=dealer % len(alive),
            starting_stacks={bid: stacks[bid] for bid in alive},
            seed=(seed * 1000003 + hand_num) if seed is not None else None,
        )
        state = engine.start_hand()
        state["match_action_log"] = match_action_log[-200:]
        trace_entries = []

        steps = 0
        while state.get("type") == "action_request":
            seat = state["seat_to_act"]
            bot_id = alive[seat]
            t0 = time.perf_counter()
            try:
                action = bot_modules[bot_id].decide(state)
            except Exception as e:
                exceptions[bot_id] += 1
                action = {"action": "fold"}
            elapsed = time.perf_counter() - t0
            decision_times[bot_id].append(elapsed)

            if trace:
                trace_entries.append({
                    "bot": bot_id,
                    "street": state.get("street", "?"),
                    "pot": state.get("pot", 0),
                    "owed": state.get("amount_owed", 0),
                    "can_check": state.get("can_check", False),
                    "cards": state.get("your_cards", []) if bot_id.endswith(("v1bot", "v2bot", "v3bot", "vikrambot")) else None,
                    "board": state.get("community_cards", []),
                    "stack": state.get("your_stack", 0),
                    "action": action,
                    "decision_ms": int(elapsed * 1000),
                })

            match_action_log.append({
                "hand_num": hand_num,
                "seat": seat,
                "bot_id": bot_id,
                "action": action.get("action"),
                "amount": action.get("amount"),
            })

            try:
                state = engine.apply_action(seat, action)
            except Exception:
                state = engine.apply_action(seat, {"action": "fold"})

            if state.get("type") == "action_request":
                state["match_action_log"] = match_action_log[-200:]
            steps += 1
            if steps > 500:
                break

        for b, s in state.get("final_stacks", {}).items():
            stacks[b] = s

        if trace:
            hand_traces.append({
                "hand_num": hand_num,
                "stacks_before": stacks_before,
                "stacks_after": dict(stacks),
                "actions": trace_entries,
            })

        dealer += 1

    return {
        "chip_delta": {b: stacks[b] - STARTING_STACK for b in bot_ids},
        "final_stacks": dict(stacks),
        "hands_played": hand_num + 1,
        "max_decision_time": {b: max(times) if times else 0 for b, times in decision_times.items()},
        "mean_decision_time": {b: sum(times) / len(times) if times else 0 for b, times in decision_times.items()},
        "exceptions": dict(exceptions),
        "hand_traces": hand_traces if trace else None,
    }


def run_match_subprocess(bot_names, hands=400, seed=None):
    """Fallback: use the sandbox/match.py CLI."""
    bot_paths = [f"bots/{n}/bot.py" for n in bot_names]
    cmd = ["python3", "sandbox/match.py"] + bot_paths + ["--hands", str(hands)]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(SCRIPT_DIR))
    # Parse output
    deltas = {}
    for line in result.stdout.split("\n"):
        # Lines look like: "v3bot                            20000 +    10000"
        # or              : "v3bot                                0    -10000"
        parts = line.split()
        if len(parts) >= 3 and parts[0] in bot_names:
            try:
                # Find the delta (last number with + or - sign)
                for tok in parts[1:]:
                    if tok.startswith("+") or tok.startswith("-"):
                        deltas[parts[0]] = int(tok)
                        break
                else:
                    # Plain number means delta = 0 or just final stack
                    deltas[parts[0]] = int(parts[-1]) - 10000
            except ValueError:
                continue
    return {"chip_delta": deltas, "hands_played": hands}


def stats_summary(deltas_per_seed, bot_name):
    """Compute summary statistics for one bot across seeds."""
    vals = [d.get(bot_name, 0) for d in deltas_per_seed]
    if not vals:
        return {}
    wins = sum(1 for v in vals if v > 0)
    busts = sum(1 for v in vals if v <= -10000)
    return {
        "n_matches": len(vals),
        "total": sum(vals),
        "avg": sum(vals) / len(vals),
        "median": statistics.median(vals),
        "min": min(vals),
        "max": max(vals),
        "std": statistics.pstdev(vals) if len(vals) > 1 else 0,
        "wins": wins,
        "win_rate": wins / len(vals),
        "busts": busts,
        "bust_rate": busts / len(vals),
    }


def mode_6max(args):
    """Run 6-max diagnostic: bot + v1 + 4 references."""
    if not INPROCESS:
        print("6-max mode requires in-process engine. Falling back to subprocess.")

    print(f"\n{'='*70}\n6-MAX DIAGNOSTIC: {args.bot} + 4 refs + v1bot, {args.hands} hands x {args.seeds} seeds\n{'='*70}\n")

    bot_names = [args.bot, "v1bot"] + REF_BOTS
    # Filter out bots that don't exist
    bot_names = [b for b in bot_names if (SCRIPT_DIR / "bots" / b).exists()]

    if INPROCESS:
        modules = {b: load_bot(b) for b in bot_names}

    deltas_per_seed = []
    for seed in range(1, args.seeds + 1):
        if INPROCESS:
            r = run_match_inprocess(modules, hands=args.hands, seed=seed)
        else:
            r = run_match_subprocess(bot_names, hands=args.hands, seed=seed)

        deltas_per_seed.append(r["chip_delta"])
        order = sorted(r["chip_delta"].items(), key=lambda x: -x[1])
        line = " ".join(f"{b[:8]:8s}={d:+6d}" for b, d in order)
        print(f"  Seed {seed:3d}: {line}")

    # Summary
    print(f"\n{'-'*70}\nSUMMARY (across {args.seeds} seeds)\n{'-'*70}")
    summaries = {}
    for b in bot_names:
        s = stats_summary(deltas_per_seed, b)
        summaries[b] = s
        if not s:
            continue
        print(f"\n  {b}:")
        print(f"    Total:     {s['total']:+8d}")
        print(f"    Avg/match: {s['avg']:+8.0f}")
        print(f"    Median:    {s['median']:+8.0f}")
        print(f"    Range:     [{s['min']:+6d}, {s['max']:+6d}]")
        print(f"    Std dev:   {s['std']:8.0f}")
        print(f"    Wins:      {s['wins']}/{s['n_matches']} ({s['win_rate']*100:.0f}%)")
        print(f"    Busts:     {s['busts']}/{s['n_matches']} ({s['bust_rate']*100:.0f}%)")

    # Verdict
    if args.bot in summaries and "v1bot" in summaries:
        v_avg = summaries[args.bot]["avg"]
        v1_avg = summaries["v1bot"]["avg"]
        v_bust = summaries[args.bot]["bust_rate"]
        v1_bust = summaries["v1bot"]["bust_rate"]
        print(f"\n{'='*70}\nVERDICT: {args.bot} vs v1bot\n{'='*70}")
        print(f"  Avg/match:  {args.bot}={v_avg:+.0f}  v1bot={v1_avg:+.0f}  diff={v_avg-v1_avg:+.0f}")
        print(f"  Bust rate:  {args.bot}={v_bust*100:.0f}%  v1bot={v1_bust*100:.0f}%")
        if v_avg > v1_avg and v_bust <= v1_bust + 0.05:
            print(f"  ✓ {args.bot} BEATS v1bot — submit {args.bot}")
        elif v_avg > v1_avg:
            print(f"  ~ {args.bot} wins more but busts more. Marginal — needs more seeds.")
        else:
            print(f"  ✗ {args.bot} LOSES to v1bot. Submit v1bot instead.")

    # Write report
    write_report(args.bot, args.hands, args.seeds, deltas_per_seed, summaries, "6max")
    return summaries


def mode_hu(args):
    """Run heads-up tests against each reference bot."""
    print(f"\n{'='*70}\nHEADS-UP DIAGNOSTIC: {args.bot} vs each ref, {args.hands} hands x {args.seeds} seeds\n{'='*70}\n")
    opponents = REF_BOTS + ["v1bot"] if (SCRIPT_DIR / "bots" / "v1bot").exists() else REF_BOTS

    if INPROCESS:
        modules = {b: load_bot(b) for b in [args.bot] + opponents}

    all_results = {}
    for opp in opponents:
        print(f"\nvs {opp}:")
        deltas_per_seed = []
        for seed in range(1, args.seeds + 1):
            if INPROCESS:
                bots = {args.bot: modules[args.bot], opp: modules[opp]}
                r = run_match_inprocess(bots, hands=args.hands, seed=seed)
            else:
                r = run_match_subprocess([args.bot, opp], hands=args.hands, seed=seed)
            deltas_per_seed.append(r["chip_delta"])
            d = r["chip_delta"].get(args.bot, 0)
            print(f"  Seed {seed:2d}: {args.bot}={d:+6d}")
        s = stats_summary(deltas_per_seed, args.bot)
        all_results[opp] = s
        print(f"  Total: {s['total']:+6d}  Avg: {s['avg']:+6.0f}  Wins: {s['wins']}/{s['n_matches']}")

    print(f"\n{'='*70}\nHU SUMMARY\n{'='*70}")
    for opp, s in all_results.items():
        print(f"  vs {opp:15s}: avg {s['avg']:+6.0f}, wins {s['wins']}/{s['n_matches']}, busts {s['busts']}")


def mode_compare(args):
    """Run head-to-head between two bots."""
    print(f"\n{'='*70}\nCOMPARE: {args.bot} vs {args.vs}, {args.hands} hands x {args.seeds} seeds\n{'='*70}\n")

    if INPROCESS:
        modules = {args.bot: load_bot(args.bot), args.vs: load_bot(args.vs)}

    deltas_per_seed = []
    for seed in range(1, args.seeds + 1):
        if INPROCESS:
            r = run_match_inprocess(modules, hands=args.hands, seed=seed)
        else:
            r = run_match_subprocess([args.bot, args.vs], hands=args.hands, seed=seed)
        deltas_per_seed.append(r["chip_delta"])
        d_us = r["chip_delta"].get(args.bot, 0)
        d_them = r["chip_delta"].get(args.vs, 0)
        winner = args.bot if d_us > d_them else args.vs
        print(f"  Seed {seed:2d}: {args.bot}={d_us:+6d}  {args.vs}={d_them:+6d}  ({winner})")

    s_us = stats_summary(deltas_per_seed, args.bot)
    s_them = stats_summary(deltas_per_seed, args.vs)
    print(f"\n{'-'*70}")
    print(f"  {args.bot}: total {s_us['total']:+6d}, avg {s_us['avg']:+.0f}, wins {s_us['wins']}/{s_us['n_matches']}")
    print(f"  {args.vs:}: total {s_them['total']:+6d}, avg {s_them['avg']:+.0f}, wins {s_them['wins']}/{s_them['n_matches']}")


def mode_trace(args):
    """Run ONE seed with full per-hand decision trace; identify biggest loss hands."""
    print(f"\n{'='*70}\nTRACE MODE: {args.bot} for {args.hands} hands, seed {args.seed}\n{'='*70}\n")

    if not INPROCESS:
        print("ERROR: trace mode requires in-process engine.")
        return

    # Use the full 6-max table
    bot_names = [args.bot, "v1bot"] + REF_BOTS
    bot_names = [b for b in bot_names if (SCRIPT_DIR / "bots" / b).exists()]
    modules = {b: load_bot(b) for b in bot_names}
    r = run_match_inprocess(modules, hands=args.hands, seed=args.seed, trace=True)

    # Identify biggest losses for our bot
    if not r["hand_traces"]:
        print("No traces collected.")
        return

    losses = []
    for h in r["hand_traces"]:
        delta = h["stacks_after"].get(args.bot, 0) - h["stacks_before"].get(args.bot, 0)
        losses.append((delta, h))
    losses.sort(key=lambda x: x[0])

    print(f"Final: {args.bot} {r['chip_delta'].get(args.bot, 0):+d}\n")
    print(f"Top 5 biggest losses:\n")

    for delta, h in losses[:5]:
        if delta >= 0:
            break
        print(f"--- Hand {h['hand_num']}: {args.bot} lost {delta} chips ---")
        print(f"    Stacks before: { {k: v for k, v in h['stacks_before'].items() if v > 0} }")
        my_actions = [a for a in h["actions"] if a["bot"] == args.bot]
        for a in h["actions"]:
            marker = "  ME >>" if a["bot"] == args.bot else "       "
            cards = f" cards={a['cards']}" if a.get("cards") else ""
            print(f"    {marker} [{a['street']:7s}] pot={a['pot']:5d} owed={a['owed']:4d}  "
                  f"board={a['board']}{cards} -> {a['action']}")
        print()

    # Write JSON dump for deeper analysis
    output = SCRIPT_DIR / f"trace_seed{args.seed}.json"
    with open(output, "w") as f:
        json.dump({
            "bot": args.bot,
            "seed": args.seed,
            "final_delta": r["chip_delta"].get(args.bot, 0),
            "hands": r["hand_traces"],
        }, f, indent=2, default=str)
    print(f"Full trace written to: {output}")


def write_report(bot_name, hands, seeds, deltas_per_seed, summaries, mode):
    report = SCRIPT_DIR / "debug_report.md"
    with open(report, "w") as f:
        f.write(f"# Debug Report: {bot_name}\n\n")
        f.write(f"- Mode: {mode}\n")
        f.write(f"- Hands per match: {hands}\n")
        f.write(f"- Seeds tested: {seeds}\n")
        f.write(f"- Run time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("## Summary by bot\n\n")
        f.write("| Bot | Total | Avg/match | Median | Min | Max | Std | Wins | Busts |\n")
        f.write("|-----|-------|-----------|--------|-----|-----|-----|------|-------|\n")
        for b, s in summaries.items():
            if not s:
                continue
            f.write(f"| {b} | {s['total']:+d} | {s['avg']:+.0f} | {s['median']:+.0f} | "
                    f"{s['min']:+d} | {s['max']:+d} | {s['std']:.0f} | "
                    f"{s['wins']}/{s['n_matches']} | {s['busts']}/{s['n_matches']} |\n")

        f.write("\n## Per-seed results\n\n")
        bots = list(summaries.keys())
        f.write("| Seed | " + " | ".join(bots) + " |\n")
        f.write("|------|" + "|".join(["----"] * len(bots)) + "|\n")
        for i, d in enumerate(deltas_per_seed):
            row = [f"{i+1}"] + [f"{d.get(b, 0):+d}" for b in bots]
            f.write("| " + " | ".join(row) + " |\n")

    print(f"\nReport written: {report}")


def main():
    ap = argparse.ArgumentParser(description="Debug harness for Fullhouse bots")
    ap.add_argument("--mode", choices=["6max", "hu", "compare", "trace"], default="6max",
                    help="6max: full table; hu: heads-up vs each ref; compare: bot vs bot; trace: detailed hand-by-hand")
    ap.add_argument("--bot", default="v3bot", help="Our bot to test (default: v3bot)")
    ap.add_argument("--vs", default="v1bot", help="Opponent in compare mode (default: v1bot)")
    ap.add_argument("--hands", type=int, default=400)
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1, help="Specific seed for trace mode")
    args = ap.parse_args()

    if args.mode == "6max":
        mode_6max(args)
    elif args.mode == "hu":
        mode_hu(args)
    elif args.mode == "compare":
        mode_compare(args)
    elif args.mode == "trace":
        mode_trace(args)


if __name__ == "__main__":
    main()