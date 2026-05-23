"""ShortStackJamBot — red-team test bot.

When stack < 20BB, shoves wide from BTN/SB and re-shoves over late opens.
Otherwise plays tight. Tests v9's push/fold and reshove defense.
"""
import random

BOT_NAME = "ShortStackJamBot"
BOT_AVATAR = "robot_11"

BIG_BLIND = 100
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

# Push ranges by effective stack (in BB)
PUSH_LATE_LT15 = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs", "ATo", "A9s", "A8s", "A5s", "A4s",
    "KQs", "KQo", "KJs", "KTs", "K9s",
    "QJs", "QTs", "Q9s",
    "JTs", "J9s", "T9s", "98s", "87s", "76s",
}
PUSH_LATE_LT20 = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KJs", "QJs", "JTs",
}
RESHOVE_RANGE = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "AKs", "AKo", "AQs", "AQo", "AJs",
}
TIGHT_OPEN = {"AA", "KK", "QQ", "JJ", "AKs", "AKo", "AQs"}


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


def is_late_pos(state):
    n = len(state["players"])
    if n == 2:
        return True
    my_seat = state.get("seat_to_act")
    sb_seat = None
    for a in state.get("action_log", []):
        if a.get("action") == "small_blind":
            sb_seat = a.get("seat")
            break
    if sb_seat is None:
        return False
    offset = (my_seat - sb_seat) % n
    # SB, BB don't matter; BTN/SB are "late"
    return offset == 0 or offset >= n - 1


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
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            late = is_late_pos(state)

            if stack_bb < 20:
                # Push/fold mode
                if raises == 0:
                    push_range = PUSH_LATE_LT15 if stack_bb < 15 else PUSH_LATE_LT20
                    if late and hand in push_range:
                        return {"action": "all_in"}
                    if not late and hand in {"AA", "KK", "QQ", "JJ", "AKs", "AKo", "AQs"}:
                        return {"action": "all_in"}
                    if can_check:
                        return {"action": "check"}
                    return {"action": "fold"}
                # Facing raise — reshove
                if hand in RESHOVE_RANGE:
                    return {"action": "all_in"}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}

            # Deeper stack: tight
            if raises == 0:
                if hand in TIGHT_OPEN:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if hand in {"AA", "KK", "AKs"}:
                return {"action": "all_in"}
            if hand in {"QQ", "JJ", "AKo"} and owed < 0.3 * my_stack:
                return {"action": "call"}
            return {"action": "fold"}

        # Postflop: tight (only got here with strong hand or stack short)
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        has_pair_any = is_pair or matches >= 1

        if can_check:
            if has_pair_any:
                target = max(int(pot * 0.66), state.get("min_raise_to", 100))
                if target >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            return {"action": "check"}
        if matches >= 2 or (is_pair and h_ranks[0] in b_ranks):
            return {"action": "call"} if owed < my_stack else {"action": "all_in"}
        if has_pair_any and owed < pot * 0.5:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
