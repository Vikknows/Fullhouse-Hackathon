"""TrapStationBotV2 — calls wide, raises only strong rivers.

Tests v12's value-extraction and stack-off thresholds. Calls flop/turn with
medium strength. River raise only with 2pair+. Slowplays sets.
"""
import random

BOT_NAME = "TrapStationV2"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}


def canon(cards):
    if len(cards) != 2: return "32o"
    r1, s1 = cards[0][0], cards[0][1]
    r2, s2 = cards[1][0], cards[1][1]
    if r1 == r2: return r1+r2
    if RANK_INDEX[r1] > RANK_INDEX[r2]:
        hi, lo, hs, ls = r1, r2, s1, s2
    else:
        hi, lo, hs, ls = r2, r1, s2, s1
    return hi+lo+("s" if hs == ls else "o")


def hand_strength(hole, board):
    """Rough categorization. Returns:
    0 = nothing
    1 = pair
    2 = top pair / overpair
    3 = two pair
    4 = set or better
    """
    if not board:
        return 1 if hole[0][0] == hole[1][0] else 0
    h_ranks = [c[0] for c in hole]
    b_ranks = [c[0] for c in board]
    # Pocket pair = set?
    if h_ranks[0] == h_ranks[1] and h_ranks[0] in b_ranks:
        return 4
    # Overpair
    if h_ranks[0] == h_ranks[1]:
        b_vals = [RANK_INDEX[r] for r in b_ranks]
        if RANK_INDEX[h_ranks[0]] > max(b_vals):
            return 2
        return 1
    # Two pair
    matches = [r for r in h_ranks if r in b_ranks]
    if len(matches) >= 2:
        return 3
    if matches:
        # Top pair?
        top = max(RANK_INDEX[r] for r in b_ranks)
        if RANK_INDEX[matches[0]] == top:
            return 2
        return 1
    return 0


def decide(state):
    if state.get("type") == "warmup": return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        board = state.get("community_cards", [])
        action_log = state.get("action_log") or []
        hand = canon(state["your_cards"])
        hole = state["your_cards"]

        if street == "preflop":
            raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))
            # Don't open wide — trap when others raise
            if raises == 0:
                if hand in {"AA","KK","QQ","JJ","TT","AKs","AKo","AQs"}:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                # Limp / check with many hands
                if hand in {"99","88","77","66","55","44","33","22",
                            "AQo","AJs","AJo","ATs","ATo","A9s","A8s",
                            "KQs","KQo","KJs","KJo","KTs","K9s",
                            "QJs","QTs","Q9s","JTs","J9s","T9s","98s","87s","76s"}:
                    if can_check: return {"action": "check"}
                    if owed <= 100: return {"action": "call"}
                if can_check: return {"action": "check"}
                return {"action": "fold"}
            # Facing raise — call wide with pocket pairs and broadways
            if hand in {"AA","KK"}:
                target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                if target >= my_stack: return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            if hand in {"QQ","JJ","TT","99","88","77","66","55","44","33","22",
                        "AKs","AKo","AQs","AQo","AJs","AJo","ATs","KQs","KJs","QJs","JTs","T9s"}:
                if owed < 0.35 * my_stack:
                    return {"action": "call"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop: call wide, raise only with strong hands
        strength = hand_strength(hole, board)

        if can_check:
            # Trap with sets — slowplay
            if strength >= 4 and random.random() < 0.70:
                return {"action": "check"}
            # Bet for value with strong hands only
            if strength >= 3:
                target = (pot // 2) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            return {"action": "check"}

        # Facing a bet
        if street == "river":
            # Raise only with 2pair+
            if strength >= 3 and owed < 0.4 * my_stack:
                target = max(int(owed * 2.5), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            # Call with one-pair on dry boards
            if strength >= 2 and owed < 0.25 * pot:
                return {"action": "call"}
            if strength >= 1 and owed < 0.15 * pot:
                return {"action": "call"}
            return {"action": "fold"}

        # Flop/turn: call wide
        if strength >= 1 and owed < 0.4 * my_stack:
            return {"action": "call"}
        if strength == 0 and owed < 0.15 * my_stack:
            # Float occasionally
            if random.random() < 0.30:
                return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
