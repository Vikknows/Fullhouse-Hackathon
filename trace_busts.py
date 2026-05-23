#!/usr/bin/env python3
"""Bust-trace tool — for each seed where the candidate bot busted, replay
the match with hand-by-hand logging and identify the bust hand.

Classifies bust hand into one of:
  preflop_allin       — bot lost a preflop all-in
  preflop_squeeze     — bot lost in a 3-bet+ pot preflop
  flop_cbet_raised    — bot c-bet and got raised, lost chips
  turn_barrel_call    — bot called turn barrel, lost
  river_bluff_catch   — bot called river with showdown value, lost
  multiway_stack_off  — bot got it in multiway, lost
  short_stack_jam     — bot was short, jammed and lost
  cooler              — strong vs stronger (AA vs KK, set vs set)

Usage:
  python3 trace_busts.py <candidate_bot> <table_type> <comma_separated_seeds>

Example:
  python3 trace_busts.py v11bot hybrid_strong 3,7,12,19,28
"""
import subprocess
import json
import sys
import re
from collections import defaultdict


CANDIDATE = sys.argv[1] if len(sys.argv) > 1 else "v11bot"
TABLE = sys.argv[2] if len(sys.argv) > 2 else "hybrid_strong"
SEEDS_ARG = sys.argv[3] if len(sys.argv) > 3 else None

TABLES = {
    "field_like":    [None, "shark", "template", "aggressor", "mathematician", "stationbot"],
    "anti_v9":       [None, "smartthreebetbot", "credibleriverpressurebot",
                      "earlycheckraisevaluebot", "solverishtagbot", "trapstationbot"],
    "hybrid_strong": [None, "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"],
}


def get_seeds():
    if SEEDS_ARG:
        return [int(s) for s in SEEDS_ARG.split(",")]
    # Read from saved file
    try:
        with open("v11_bust_seeds.json") as f:
            data = json.load(f)
        return data.get(TABLE, [])
    except Exception:
        return list(range(20))


def trace_seed(seed):
    """Run match with --verbose and parse hand-by-hand events."""
    bots = [b if b else CANDIDATE for b in TABLES[TABLE]]
    cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in bots] + [
        "--hands", "400", "--seed", str(seed), "--verbose"
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return r.stdout


def classify_bust_hand(verbose_text, candidate):
    """Find the hand where candidate's stack dropped to 0 and classify it.

    The verbose log lines look like:
      Hand N: <details>
      <bot>: <action> <amount>
      Stacks: <bot1>=<n>, <bot2>=<n>, ...

    We look for the last hand where candidate stack > 0, then identify
    what happened in the next hand.
    """
    lines = verbose_text.split('\n')

    # Find hand boundaries
    hands = []  # list of (hand_num, list_of_lines)
    cur_hand = None
    cur_lines = []
    for ln in lines:
        m = re.match(r'^(?:Hand|=+ Hand) (\d+)', ln, re.IGNORECASE)
        if m:
            if cur_hand is not None:
                hands.append((cur_hand, cur_lines))
            cur_hand = int(m.group(1))
            cur_lines = [ln]
        elif cur_hand is not None:
            cur_lines.append(ln)
    if cur_hand is not None:
        hands.append((cur_hand, cur_lines))

    if not hands:
        return "no_hands_parsed", {}

    # For each hand, find candidate's stack at end
    stacks_per_hand = {}
    for hn, hand_lines in hands:
        for ln in hand_lines:
            # Look for "<candidate>: <stack>" pattern in stack lines
            m = re.search(rf'{candidate}\s*[:=]\s*(\d+)', ln)
            if m:
                stacks_per_hand[hn] = int(m.group(1))

    if not stacks_per_hand:
        return "stacks_not_found", {}

    # Find first hand where stack reached 0
    bust_hand = None
    for hn in sorted(stacks_per_hand.keys()):
        if stacks_per_hand[hn] == 0:
            bust_hand = hn
            break

    if bust_hand is None:
        # Bot didn't reach 0 in verbose output (truncation?) — last hand it appeared
        return "no_bust_detected", {"last_stack": stacks_per_hand.get(max(stacks_per_hand.keys()))}

    # Get the bust hand's lines
    bust_lines = None
    for hn, hand_lines in hands:
        if hn == bust_hand:
            bust_lines = hand_lines
            break

    if not bust_lines:
        return "bust_hand_not_found", {"bust_hand": bust_hand}

    # Classify based on patterns
    text = "\n".join(bust_lines)
    cand_lines = [ln for ln in bust_lines if candidate in ln]
    bot_actions = []
    for ln in cand_lines:
        for action in ("fold", "check", "call", "raise", "all_in"):
            if action in ln.lower():
                # Try to find street context too
                bot_actions.append((action, ln))
                break

    # Heuristic classifications
    has_all_in = any("all_in" in a[0] for a in bot_actions)
    n_raises_in_hand = text.count("raise") + text.count("all_in")
    saw_flop = "flop" in text.lower() or "community" in text.lower()
    saw_turn = "turn" in text.lower()
    saw_river = "river" in text.lower()

    # Get prior stack (1 hand before bust)
    sorted_hands = sorted(stacks_per_hand.keys())
    prior_idx = sorted_hands.index(bust_hand) - 1 if bust_hand in sorted_hands else -1
    prior_stack = stacks_per_hand.get(sorted_hands[prior_idx]) if prior_idx >= 0 else None
    short_stack = prior_stack is not None and prior_stack < 2000

    # Active opponents in bust hand
    n_active_opps = len([b for b in TABLES[TABLE] if b and b != candidate])

    info = {
        "bust_hand": bust_hand,
        "prior_stack": prior_stack,
        "saw_flop": saw_flop,
        "saw_turn": saw_turn,
        "saw_river": saw_river,
        "n_raises": n_raises_in_hand,
        "all_in_used": has_all_in,
        "bot_actions": bot_actions[:6],
    }

    # Classify
    if short_stack and has_all_in and not saw_flop:
        return "short_stack_jam", info
    if has_all_in and not saw_flop:
        return "preflop_allin", info
    if n_raises_in_hand >= 3 and not saw_flop:
        return "preflop_squeeze", info
    if saw_flop and not saw_turn and has_all_in:
        return "flop_stackoff", info
    if saw_turn and not saw_river and has_all_in:
        return "turn_stackoff", info
    if saw_river:
        return "river_play", info
    if saw_flop:
        return "flop_loss", info
    return "preflop_misc", info


def main():
    seeds = get_seeds()
    if not seeds:
        print(f"No bust seeds to trace for {CANDIDATE} on {TABLE}")
        return

    print(f"Tracing {len(seeds)} bust seeds for {CANDIDATE} on {TABLE}")
    print()

    categories = defaultdict(list)
    for i, seed in enumerate(seeds[:30]):  # cap at 30
        sys.stdout.write(f"  seed {seed}... ")
        sys.stdout.flush()
        verbose = trace_seed(seed)
        cat, info = classify_bust_hand(verbose, CANDIDATE)
        categories[cat].append((seed, info))
        print(f"{cat} (hand {info.get('bust_hand', '?')}, prior_stack={info.get('prior_stack', '?')})")

    print(f"\n{'='*70}\nBUST CATEGORY SUMMARY for {CANDIDATE} on {TABLE}\n{'='*70}")
    for cat in sorted(categories.keys(), key=lambda k: -len(categories[k])):
        print(f"  {cat:24s}  {len(categories[cat])} seeds")
    print(f"\nTotal: {sum(len(v) for v in categories.values())} bust seeds classified")


if __name__ == "__main__":
    main()
