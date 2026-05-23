#!/usr/bin/env python3
"""Bust tracer v3 — uses hand['events'] for full per-action context.

Each event has: type, street, pot, seat, bot_id, action, amount, stacks.
This gives us full visibility into the bust hand.
"""
import sys
import os
import time
import json
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "sandbox"))
import match as match_mod

TABLE_BOTS = ["v12bot", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"]
CAND = "v12bot"


def run_seed(seed):
    bot_paths = {b: f"bots/{b}/bot.py" for b in TABLE_BOTS}
    return match_mod.run_match(
        match_id=f"trace_{seed}",
        bot_paths=bot_paths,
        n_hands=400,
        verbose=False,
        seed=seed,
    )


def classify_hand(hand, candidate, prior_stack):
    """Use events to classify candidate's bust hand."""
    events = hand.get("events", [])
    final_stack = hand.get("final_stacks", {}).get(candidate, prior_stack)

    if final_stack != 0:
        return None

    # Find candidate's final committed amount
    cand_events = [e for e in events if e.get("bot_id") == candidate]
    cand_actions = [(e.get("street"), e.get("action"), e.get("amount", 0)) for e in cand_events]

    # Streets visited by anyone
    streets = set(e.get("street") for e in events if e.get("street"))
    saw_flop = "flop" in streets
    saw_turn = "turn" in streets
    saw_river = "river" in streets

    # Preflop raises count
    pf_raises = sum(1 for e in events
                    if e.get("street") == "preflop" and e.get("action") in ("raise", "all_in"))

    # Was there an all_in event involving candidate?
    cand_allin_street = None
    for e in cand_events:
        if e.get("action") == "all_in":
            cand_allin_street = e.get("street")
            break

    # Did candidate face an all-in (someone else jammed and we called)?
    cand_called_someone_jam = False
    biggest_call_street = None
    biggest_call_amount = 0
    for e in cand_events:
        if e.get("action") == "call" and (e.get("amount") or 0) > biggest_call_amount:
            biggest_call_amount = e.get("amount") or 0
            biggest_call_street = e.get("street")
    if biggest_call_amount >= 5000:
        cand_called_someone_jam = True

    short_stack = prior_stack < 2000

    # How many active opponents at the time of bust action
    last_event = None
    for e in events:
        if e.get("bot_id") == candidate and e.get("action") in ("all_in", "call", "raise"):
            last_event = e
    multiway = False
    if last_event:
        stacks_at_action = last_event.get("stacks", {})
        active_at_action = sum(1 for b, s in stacks_at_action.items() if s > 0 and b != candidate)
        multiway = active_at_action >= 2

    info = {
        "hand_num": hand.get("hand_num"),
        "prior_stack": prior_stack,
        "delta": final_stack - prior_stack,
        "pf_raises": pf_raises,
        "saw_flop": saw_flop,
        "saw_turn": saw_turn,
        "saw_river": saw_river,
        "cand_allin_street": cand_allin_street,
        "biggest_call_street": biggest_call_street,
        "biggest_call_amount": biggest_call_amount,
        "cand_actions": cand_actions[:8],
        "multiway": multiway,
        "community_cards": hand.get("community_cards"),
    }

    # Classify
    if short_stack and cand_allin_street == "preflop":
        return "short_stack_jam", info
    if cand_allin_street == "preflop" and pf_raises >= 3:
        return "preflop_4bet_pot", info
    if cand_allin_street == "preflop":
        return "preflop_allin", info
    if cand_allin_street == "flop":
        if multiway:
            return "flop_stackoff_multiway", info
        return "flop_stackoff_hu", info
    if cand_allin_street == "turn":
        if multiway:
            return "turn_stackoff_multiway", info
        return "turn_stackoff_hu", info
    if cand_allin_street == "river":
        if multiway:
            return "river_stackoff_multiway", info
        return "river_stackoff_hu", info
    if cand_called_someone_jam:
        return f"called_jam_{biggest_call_street}", info
    if saw_river:
        return "river_lost", info
    if saw_turn:
        return "turn_lost", info
    if saw_flop:
        return "flop_lost", info
    return "preflop_misc", info


def main():
    print(f"Phase 1: finding {CAND} bust seeds in hybrid_strong (200 seeds)")
    sys.stdout.flush()
    bust_results = []
    t0 = time.time()
    for s in range(200):
        try:
            result = run_seed(s)
            if result["chip_delta"].get(CAND, 0) <= -10000:
                bust_results.append((s, result))
        except Exception as e:
            print(f"  seed {s} error: {type(e).__name__}: {e}")
        if (s + 1) % 50 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (s + 1) * (200 - s - 1)
            print(f"  {s+1}/200 ({len(bust_results)} busts) eta {eta:.0f}s")
            sys.stdout.flush()

    print(f"\nFound {len(bust_results)} bust seeds")
    sys.stdout.flush()

    # Classify all busts
    categories = defaultdict(list)
    samples = {}
    for seed, result in bust_results:
        hands = result.get("hands", [])
        prior_stack = 10000
        for h in hands:
            final = h.get("final_stacks", {}).get(CAND, prior_stack)
            if final == 0 and prior_stack > 0:
                cls = classify_hand(h, CAND, prior_stack)
                if cls is not None:
                    cat, info = cls
                    categories[cat].append(seed)
                    if cat not in samples:
                        samples[cat] = (seed, info)
                break
            prior_stack = final

    total = sum(len(v) for v in categories.values())
    print(f"\n{'='*70}")
    print(f"v9 hybrid_strong BUST CATEGORY BREAKDOWN ({total} classified)")
    print('='*70)
    for cat in sorted(categories.keys(), key=lambda k: -len(categories[k])):
        pct = 100 * len(categories[cat]) / max(total, 1)
        print(f"  {cat:32s}  {len(categories[cat]):3d}/{total} ({pct:.0f}%)")

    print(f"\n{'='*70}\nSAMPLES (first occurrence of each category)\n{'='*70}")
    for cat in sorted(categories.keys(), key=lambda k: -len(categories[k])):
        seed, info = samples[cat]
        print(f"\n  [{cat}] seed {seed}:")
        for k in ("hand_num", "prior_stack", "delta", "pf_raises",
                  "saw_flop", "saw_turn", "saw_river",
                  "cand_allin_street", "biggest_call_amount", "biggest_call_street",
                  "multiway", "community_cards"):
            print(f"    {k}: {info.get(k)}")
        print(f"    cand_actions: {info.get('cand_actions', [])}")


if __name__ == "__main__":
    main()
