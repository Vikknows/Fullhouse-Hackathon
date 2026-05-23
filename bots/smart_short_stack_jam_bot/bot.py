"""SmartShortStackJamBot — tests short-stack pressure on v12.

Below 20bb stack, shoves wide from late position. Reshoves over late opens.
Tighter from early position. Plays tight when deep-stacked.
"""
import random

BOT_NAME = "SmartShortStackJam"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}
BIG_BLIND = 100

# Wide late-position push range (BTN/SB/CO) when short
PUSH_WIDE = {
    "AA","KK","QQ","JJ","TT","99","88","77","66","55","44","33","22",
    "AKs","AKo","AQs","AQo","AJs","AJo","ATs","ATo","A9s","A9o","A8s","A8o","A7s","A6s","A5s","A4s","A3s","A2s",
    "KQs","KQo","KJs","KJo","KTs","KTo","K9s","K8s","K7s",
    "QJs","QJo","QTs","Q9s","Q8s",
    "JTs","J9s","J8s",
    "T9s","T8s","98s","87s","76s","65s","54s",
}
PUSH_TIGHT = {
    "AA","KK","QQ","JJ","TT","99","88","77",
    "AKs","AKo","AQs","AQo","AJs","KQs",
}
RESHOVE = {
    "AA","KK","QQ","JJ","TT","99",
    "AKs","AKo","AQs","AQo","AJs","KQs",
}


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


def find_blinds(action_log):
    sb = bb = None
    for a in action_log:
        if a.get("action") == "small_blind" and sb is None: sb = a.get("seat")
        elif a.get("action") == "big_blind" and bb is None: bb = a.get("seat")
        if sb is not None and bb is not None: return sb, bb
    return sb, bb


def position_label(my_seat, n_players, action_log):
    sb, bb = find_blinds(action_log)
    if sb is None or bb is None: return "MP"
    if my_seat == sb: return "SB"
    if my_seat == bb: return "BB"
    if n_players == 2: return "BB"
    offset = (my_seat - bb) % n_players
    if n_players == 4:
        return "CO" if offset == 1 else "BTN"
    if n_players == 5:
        return ["UTG", "CO", "BTN"][min(offset - 1, 2)]
    table = ["UTG", "MP", "CO", "BTN"]
    return table[min(offset - 1, len(table) - 1)] if offset >= 1 else "BTN"


def decide(state):
    if state.get("type") == "warmup": return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        street = state.get("street", "preflop")
        action_log = state.get("action_log") or []
        n_players = len(state["players"])
        my_seat = state["seat_to_act"]
        hand = canon(state["your_cards"])
        stack_bb = my_stack / BIG_BLIND

        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop" and stack_bb <= 22:
            position = position_label(my_seat, n_players, action_log)
            # Reshove over late opens
            if raises == 1:
                if hand in RESHOVE:
                    return {"action": "all_in"}
                if stack_bb < 12 and hand in {"AKo","AJs","ATs","AQo","JJ","TT","99","88"}:
                    return {"action": "all_in"}
                return {"action": "fold"}
            # Open shove
            if raises == 0:
                if position in ("BTN", "SB", "CO") and hand in PUSH_WIDE:
                    return {"action": "all_in"}
                if position in ("MP", "UTG", "BB") and hand in PUSH_TIGHT:
                    return {"action": "all_in"}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

        # Deep-stacked: play tight
        if street == "preflop":
            if hand in {"AA","KK","QQ","JJ","TT","AKs","AKo","AQs"}:
                if raises == 0:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                if hand in {"AA","KK","AKs"}:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    if target >= my_stack: return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if owed < 0.2 * my_stack:
                    return {"action": "call"}
                return {"action": "fold"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop: only continue with pair+
        hole = state["your_cards"]
        board = state.get("community_cards", [])
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        has_pair = h_ranks[0] == h_ranks[1] or any(r in b_ranks for r in h_ranks)
        if has_pair:
            if can_check:
                target = (state.get("pot", 200) * 2 // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            if owed < 0.4 * my_stack:
                return {"action": "call"}
            return {"action": "fold"}
        if can_check: return {"action": "check"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
