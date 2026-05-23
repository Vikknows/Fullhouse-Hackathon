"""MirrorV9Lite — red-team sparring partner.

Implements the v9 design philosophy at a lighter level: tight-aggressive
baseline, hard river gates, push/fold short stack, position-aware. Uses
different thresholds than v9 so this is a true sparring partner, not a
clone. No eval7 — just heuristics.
"""
import random

BOT_NAME = "MirrorV9Lite"
BOT_AVATAR = "robot_12"

BIG_BLIND = 100
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}


def canon_hand(cards):
    if len(cards) != 2:
        return "32o"
    r1, s1 = cards[0][0], cards[0][1]
    r2, s2 = cards[1][0], cards[1][1]
    if r1 == r2:
        return r1 + r2
    if RANK_INDEX[r1] > RANK_INDEX[r2]:
        hi, lo, hs, ls = r1, r2, s1, s2
    else:
        hi, lo, hs, ls = r2, r1, s2, s1
    return hi + lo + ("s" if hs == ls else "o")


OPEN = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs", "A9s", "A5s", "A4s",
    "KQs", "KQo", "KJs", "KTs", "K9s",
    "QJs", "QTs", "Q9s", "JTs", "J9s", "T9s", "98s", "87s", "76s",
}
HU_SB_OPEN = OPEN | {
    "66", "55", "44", "33", "22", "ATo", "KJo", "KTo", "QJo", "QTo",
    "JTo", "T8s", "97s", "86s", "75s", "65s", "54s",
}
THREE_BET = {"AA", "KK", "QQ", "JJ", "AKs", "AKo", "AQs"}
THREE_BET_BLUFF = {"A5s", "A4s", "K9s"}
CONTINUE_VS_4BET = {"AA", "KK", "QQ", "AKs", "AKo"}


def find_position(state):
    n = len(state["players"])
    if n == 2:
        return "late"
    my_seat = state.get("seat_to_act")
    sb_seat = None
    for a in state.get("action_log", []):
        if a.get("action") == "small_blind":
            sb_seat = a.get("seat")
            break
    if sb_seat is None:
        return "late"
    offset = (my_seat - sb_seat) % n
    if offset <= 1:
        return "blind"
    if offset <= 2:
        return "early"
    if offset <= 3:
        return "mid"
    return "late"


def board_crush(board):
    if not board or len(board) < 3:
        return False
    ranks = [c[0] for c in board]
    suits = [c[1] for c in board]
    high_cards = sum(1 for r in ranks if RANK_INDEX[r] >= RANK_INDEX["T"])
    if high_cards >= 3:
        return True
    rank_counts = {r: ranks.count(r) for r in set(ranks)}
    if any(c >= 2 and RANK_INDEX[r] >= RANK_INDEX["T"] for r, c in rank_counts.items()):
        return True
    if max(suits.count(s) for s in set(suits)) >= 4:
        return True
    return False


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        hand = canon_hand(state["your_cards"])
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        stack_bb = my_stack / BIG_BLIND
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        action_log = state.get("action_log", [])
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))
        is_hu = len(state["players"]) == 2

        # Short stack push/fold
        if street == "preflop" and stack_bb < 18:
            push_set = {"AA","KK","QQ","JJ","TT","99","88","77","66","55","44",
                        "AKs","AKo","AQs","AQo","AJs","AJo","ATs","ATo","A9s","A5s",
                        "KQs","KQo","KJs","KTs","QJs","JTs"}
            if hand in push_set:
                return {"action": "all_in"}
            if can_check:
                return {"action": "check"}
            return {"action": "fold"}

        if street == "preflop":
            pos = find_position(state)
            if raises == 0:
                rng = HU_SB_OPEN if is_hu else OPEN
                if hand in rng:
                    target = max(int(2.4 * 100), state.get("min_raise_to", 240))
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if raises == 1:
                if hand in THREE_BET:
                    target = max(int(state.get("current_bet", 250) * 3),
                                 state.get("min_raise_to", 750))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if hand in THREE_BET_BLUFF and pos in ("late", "blind") and random.random() < 0.35:
                    target = max(int(state.get("current_bet", 250) * 3),
                                 state.get("min_raise_to", 750))
                    return {"action": "raise", "amount": target}
                if hand in {"JJ", "TT", "99", "AQo", "AJs", "ATs", "KQs", "KJs"} and owed < 0.25 * my_stack:
                    return {"action": "call"}
                if pos == "blind" and owed < pot * 0.4 and hand in OPEN:
                    return {"action": "call"}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if hand in CONTINUE_VS_4BET:
                if hand in {"AA", "KK", "AKs"}:
                    return {"action": "all_in"}
                if owed < 0.4 * my_stack:
                    return {"action": "call"}
            return {"action": "fold"}

        # Postflop
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_set = is_pair and h_ranks[0] in b_ranks
        is_overpair = is_pair and b_ranks and RANK_INDEX[h_ranks[0]] > max(RANK_INDEX[r] for r in b_ranks)
        is_two_pair_plus = matches >= 2 or is_set
        is_top_pair = (matches >= 1 and b_ranks and
                       any(r in b_ranks and RANK_INDEX[r] == max(RANK_INDEX[x] for x in b_ranks)
                           for r in h_ranks))
        crush = board_crush(board)

        # We were PFA?
        last_raiser = None
        for a in action_log:
            if a.get("action") in ("raise", "all_in"):
                last_raiser = a.get("seat")
        we_pfa = last_raiser == state.get("seat_to_act")

        if can_check:
            if street == "flop" and we_pfa:
                if is_two_pair_plus or is_overpair or is_top_pair:
                    target = max(int(pot * 0.66), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                if random.random() < 0.50:
                    target = max(int(pot * 0.50), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            if is_two_pair_plus:
                target = max(int(pot * 0.85), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            if is_overpair or is_top_pair:
                target = max(int(pot * 0.60), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            return {"action": "check"}

        # River hard gates (mirroring v9 conceptually)
        if street == "river":
            if matches == 0 and not is_pair:
                return {"action": "fold"}
            if not (is_two_pair_plus or is_overpair or is_top_pair) and crush:
                if owed > pot * 0.25:
                    return {"action": "fold"}

        if is_two_pair_plus or is_overpair:
            return {"action": "call"} if owed < my_stack * 0.6 else {"action": "all_in"}
        if is_top_pair and owed < pot * 0.7:
            return {"action": "call"}
        if matches >= 1 and owed < pot * 0.4 and not crush:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
