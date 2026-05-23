#!/usr/bin/env python3
"""Bust tracer v2 — uses run_match Python API to get full hand_log.

Engine's --verbose only prints every 25th hand. We need per-hand stacks
and per-hand action logs to classify bust hands. Solution: import
run_match and call it directly.
"""
import sys
import os
import time
from collections import defaultdict

# Make sandbox importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

TABLE_BOTS = ["v9bot", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"]
CAND = "v9bot"


def run_seed(seed):
    # run_match expects bot_paths as dict mapping bot_id -> path
    bot_paths = {b: f"bots/{b}/bot.py" for b in TABLE_BOTS}
    return match_mod.run_match(
        match_id=f"trace_{seed}",
        bot_paths=bot_paths,
        n_hands=400,
        verbose=False,
        seed=seed,
    )


def classify_hand(hand, candidate, prior_stack):
    """Given one hand_log entry, classify v9's outcome that hand.

    hand has: hand_num, final_stacks, actions (or action_log)
    """
    # Compute candidate's chip change this hand
    final_stack = hand.get("final_stacks", {}).get(candidate, prior_stack)
    delta = final_stack - prior_stack

    # Get the actions taken this hand
    action_log = hand.get("action_log", [])

    # Classify based on chip change + actions
    if delta == 0 or final_stack > 0:
        return None  # not a bust this hand

    # The bust happened — analyze how
    cand_actions = [a for a in action_log if a.get("seat") is not None]
    # Filter to candidate's actions only (need seat-bot mapping; try via match log)
    # Actually action_log in hand_log entries should have bot_id
    cand_acts = []
    for a in action_log:
        if a.get("bot_id") == candidate or a.get("bot_name") == candidate:
            cand_acts.append(a)

    # Streets: determine using action_log entries with street field
    # Engine assigns street to each action
    streets_with_actions = set(a.get("street") for a in action_log if a.get("street"))
    saw_flop = "flop" in streets_with_actions
    saw_turn = "turn" in streets_with_actions
    saw_river = "river" in streets_with_actions
    cand_streets = set(a.get("street") for a in cand_acts if a.get("street"))
    cand_actions_str = [a.get("action") for a in cand_acts]
    has_allin = "all_in" in cand_actions_str

    # n_preflop_raises (any actor)
    pf_raises = sum(1 for a in action_log
                    if a.get("street") == "preflop" and a.get("action") in ("raise", "all_in"))

    short_stack = prior_stack < 2000

    info = {
        "hand_num": hand.get("hand_num"),
        "prior_stack": prior_stack,
        "final_stack": final_stack,
        "delta": delta,
        "pf_raises": pf_raises,
        "saw_flop": saw_flop,
        "saw_turn": saw_turn,
        "saw_river": saw_river,
        "cand_streets": list(cand_streets),
        "cand_actions": cand_actions_str[:8],
        "had_allin": has_allin,
    }

    if short_stack and has_allin and not saw_flop:
        return "short_stack_jam", info
    if has_allin and not saw_flop and pf_raises >= 3:
        return "preflop_4bet_pot", info
    if has_allin and not saw_flop:
        return "preflop_allin", info
    if has_allin and saw_river:
        return "river_stackoff", info
    if has_allin and saw_turn:
        return "turn_stackoff", info
    if has_allin and saw_flop:
        return "flop_stackoff", info
    if saw_river:
        return "river_call_lost", info
    if saw_turn:
        return "turn_call_lost", info
    if saw_flop:
        return "flop_call_lost", info
    return "preflop_misc", info


def main():
    # Phase 1: find bust seeds
    print(f"Phase 1: finding {CAND} bust seeds in hybrid_strong (200 seeds)")
    sys.stdout.flush()
    bust_seeds = []
    bust_info = []
    t0 = time.time()
    for s in range(200):
        try:
            result = run_seed(s)
            delta = result["chip_delta"].get(CAND, 0)
            if delta <= -10000:
                bust_seeds.append(s)
                bust_info.append((s, result))
        except Exception as e:
            print(f"  seed {s} error: {e}")
        if (s + 1) % 50 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (s + 1) * (200 - s - 1)
            print(f"  {s+1}/200 ({len(bust_seeds)} busts) eta {eta:.0f}s")
            sys.stdout.flush()

    print(f"\nFound {len(bust_seeds)} bust seeds for {CAND} on hybrid_strong")

    # Phase 2: classify
    print(f"\nPhase 2: classifying bust hands")
    categories = defaultdict(list)
    samples = {}
    for seed, result in bust_info[:80]:
        # Walk through hands and find where candidate's stack hit 0
        hands = result.get("hands", [])
        prior_stack = 10000
        bust_classified = False
        for h in hands:
            final = h.get("final_stacks", {}).get(CAND, prior_stack)
            if final < prior_stack:  # we lost chips this hand
                if final == 0:
                    # bust hand!
                    cls = classify_hand(h, CAND, prior_stack)
                    if cls is not None:
                        cat, info = cls
                        categories[cat].append(seed)
                        if cat not in samples:
                            samples[cat] = (seed, info)
                        bust_classified = True
                        break
            prior_stack = final
        if not bust_classified:
            categories["never_bust_in_hands_log"].append(seed)

    print(f"\n{'='*70}")
    print(f"v9 hybrid_strong BUST CATEGORY BREAKDOWN ({len(bust_info[:80])} classified)")
    print('='*70)
    total = sum(len(v) for v in categories.values())
    for cat in sorted(categories.keys(), key=lambda k: -len(categories[k])):
        pct = 100 * len(categories[cat]) / max(total, 1)
        print(f"  {cat:24s}  {len(categories[cat]):3d}/{total} ({pct:.0f}%)")

    print(f"\n{'='*70}\nSAMPLES\n{'='*70}")
    for cat, (seed, info) in samples.items():
        print(f"\n  [{cat}] seed {seed}:")
        for k, v in info.items():
            print(f"    {k}: {v}")


if __name__ == "__main__":
    main()
