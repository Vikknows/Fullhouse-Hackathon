#!/usr/bin/env python3
"""Trace v9 hybrid_strong busts. Combines find + classify in one pass.

For each of the 200 hybrid_strong seeds where v9 busts, runs the match
with --verbose, finds the bust hand, classifies the death pattern.
"""
import subprocess
import re
import sys
import time
from collections import defaultdict

TABLE_BOTS = ["v9bot", "v5bot", "threebetbot", "overbetbot", "shark", "stationbot"]
CAND = "v9bot"


def run_match(seed, verbose=False):
    cmd = ["python3", "sandbox/match.py"] + [f"bots/{b}/bot.py" for b in TABLE_BOTS] + [
        "--hands", "400", "--seed", str(seed)
    ]
    if verbose:
        cmd.append("--verbose")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return r.stdout


def get_final_delta(out):
    for line in out.split('\n'):
        m = re.match(rf'\s*{CAND}\s+(\d+)\s+([+-]?\s*\d+)', line)
        if m:
            return int(m.group(2).replace(' ', ''))
    return None


def find_busts():
    """Step 1: find which seeds v9 busts on."""
    print("Phase 1: finding v9 bust seeds in hybrid_strong (200 seeds)")
    sys.stdout.flush()
    busts = []
    t0 = time.time()
    for s in range(200):
        out = run_match(s, verbose=False)
        delta = get_final_delta(out)
        if delta is not None and delta <= -10000:
            busts.append(s)
        if (s + 1) % 50 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (s + 1) * (200 - s - 1)
            print(f"  {s+1}/200 ({len(busts)} busts) eta {eta:.0f}s")
            sys.stdout.flush()
    print(f"\nFound {len(busts)} bust seeds")
    return busts


def classify_bust(verbose_out):
    """Step 2: classify the bust hand from verbose log.

    Engine verbose format:
      === Hand N/M ===
      v9bot         <stack>  XXXXXX
      otherbot      <stack>  XXXX
      [v9bot] {'action': 'foo'}
      [otherbot] {'action': 'bar'}
      ...
    """
    lines = verbose_out.split('\n')

    # Find each "=== Hand N/M ===" boundary and the v9 stack
    # The stack lines appear right after the Hand header
    hand_stacks = {}  # hand_num -> v9_stack at start of hand
    cur_hand = None
    hand_lines = {}  # hand_num -> list of action lines for that hand
    cur_hand_lines = []

    for ln in lines:
        m = re.search(r'===\s*Hand\s+(\d+)\s*/', ln)
        if m:
            if cur_hand is not None:
                hand_lines[cur_hand] = cur_hand_lines
            cur_hand = int(m.group(1))
            cur_hand_lines = []
            continue
        # Stack line: "  v9bot                 11768  XXXXXX"
        m2 = re.match(rf'\s*{CAND}\s+(\d+)\s+X+', ln)
        if m2 and cur_hand is not None and cur_hand not in hand_stacks:
            hand_stacks[cur_hand] = int(m2.group(1))
        # Action line: "[v9bot] {'action': 'foo'}"
        if cur_hand is not None:
            cur_hand_lines.append(ln)
    if cur_hand is not None:
        hand_lines[cur_hand] = cur_hand_lines

    if not hand_stacks:
        return "no_data", {}

    # Find first hand where stack reached 0
    bust_hand = None
    prior_stack = 10000
    for hn in sorted(hand_stacks.keys()):
        if hand_stacks[hn] == 0:
            bust_hand = hn
            break
        prior_stack = hand_stacks[hn]

    if bust_hand is None:
        last_hn = max(hand_stacks.keys())
        return "no_bust", {"final_stack": hand_stacks[last_hn]}

    # Get the bust hand's action lines
    # We need to find the LAST action of v9bot in the bust hand —
    # that's the action that caused or finalized the bust.
    bust_text_lines = hand_lines.get(bust_hand, [])

    # Find v9's actions and OTHER actions during the bust hand
    v9_actions = []
    all_actions = []
    for ln in bust_text_lines:
        m = re.search(r"\[(\w+)\]\s*\{'action':\s*'([\w_]+)'(?:.*?'amount':\s*(\d+))?", ln)
        if m:
            bot, action, amount = m.group(1), m.group(2), m.group(3)
            all_actions.append((bot, action, int(amount) if amount else 0))
            if bot == CAND:
                v9_actions.append((action, int(amount) if amount else 0))

    # In the engine, betting rounds are interspersed. To detect street:
    # We can count action sequences split by "everyone called/checked" gates.
    # Simpler approach: look at the action sequence and find when v9 went all-in
    # or made the chip-decisive call.
    has_allin = any(a[0] == "all_in" for a in v9_actions)
    n_raises = sum(1 for a in all_actions if a[1] in ("raise", "all_in"))
    n_total_actions = len(all_actions)

    # Heuristic for street: count how many "action completion" events happened
    # before v9's final action. Without explicit board markers in verbose output,
    # we estimate based on total action count in the hand.
    # Typically: preflop ~6-12 actions, flop +4-8, turn +4-8, river +4-8.
    # If hand has only ~5-10 actions and someone went all-in, it's preflop.
    saw_flop = n_total_actions >= 12
    saw_turn = n_total_actions >= 18
    saw_river = n_total_actions >= 24
    short_stack = prior_stack < 2000

    info = {
        "bust_hand": bust_hand,
        "prior_stack": prior_stack,
        "n_raises": n_raises,
        "n_actions": n_total_actions,
        "saw_flop": saw_flop,
        "saw_turn": saw_turn,
        "saw_river": saw_river,
        "had_allin": has_allin,
        "v9_actions": v9_actions[:6],
    }

    if short_stack and has_allin and not saw_flop:
        return "short_stack_jam", info
    if has_allin and not saw_flop:
        return "preflop_allin", info
    if n_raises >= 3 and not saw_flop:
        return "preflop_3bet_pot", info
    if saw_river and has_allin:
        return "river_stackoff", info
    if saw_turn and has_allin:
        return "turn_stackoff", info
    if saw_flop and has_allin:
        return "flop_stackoff", info
    if saw_river:
        return "river_call_lost", info
    if saw_turn:
        return "turn_call_lost", info
    if saw_flop:
        return "flop_call_lost", info
    return "preflop_misc", info


def main():
    busts = find_busts()
    if not busts:
        print("No busts found")
        return

    print(f"\nPhase 2: classifying {len(busts)} bust hands (verbose replay)")
    sys.stdout.flush()

    categories = defaultdict(list)
    sample_info = {}
    t0 = time.time()
    for i, seed in enumerate(busts[:80]):
        out = run_match(seed, verbose=True)
        cat, info = classify_bust(out)
        categories[cat].append(seed)
        if cat not in sample_info:
            sample_info[cat] = (seed, info)
        if (i + 1) % 15 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(busts[:80]) - i - 1)
            print(f"  {i+1}/{min(len(busts), 80)} eta {eta:.0f}s")
            sys.stdout.flush()

    print(f"\n{'='*70}\nv9 hybrid_strong BUST CATEGORY BREAKDOWN\n{'='*70}")
    for cat in sorted(categories.keys(), key=lambda k: -len(categories[k])):
        pct = 100 * len(categories[cat]) / len(busts[:80])
        print(f"  {cat:24s}  {len(categories[cat]):3d}/{len(busts[:80])} ({pct:.0f}%)")

    print(f"\n{'='*70}\nSAMPLE for each category\n{'='*70}")
    for cat, (seed, info) in sample_info.items():
        print(f"\n  [{cat}] seed {seed} (bust at hand {info.get('bust_hand', '?')}, prior_stack={info.get('prior_stack', '?')}):")
        print(f"    flop={info.get('saw_flop')} turn={info.get('saw_turn')} river={info.get('saw_river')} allin={info.get('had_allin')} raises={info.get('n_raises')}")
        for action, ln in info.get('v9_actions', [])[:5]:
            print(f"    [{action}] {ln}")


if __name__ == "__main__":
    main()
