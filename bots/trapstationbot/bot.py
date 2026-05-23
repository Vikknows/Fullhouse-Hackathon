"""TrapStationBot — red-team test bot.

Calls flop/turn wide with any pair or draw. Raises river only with two
pair+. Slow-plays sets on dry boards. Designed to test v9's value bet
sizing and stack-off thresholds (do we overvalue top pair vs a trap?).
"""
import random

BOT_NAME = "TrapStationBot"
BOT_AVATAR = "robot_10"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

OPEN = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KQo", "KJs", "QJs", "JTs",
}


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


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        hand = canon_hand(state["your_cards"])
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        action_log = state.get("action_log", [])
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            if raises == 0:
                if hand in OPEN:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            # Facing raise: call wide, 3-bet only AA/KK
            if hand in {"AA", "KK"}:
                target = max(int(state.get("current_bet", 250) * 3),
                             state.get("min_raise_to", 750))
                if target >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            if hand in OPEN and owed < 0.25 * my_stack:
                return {"action": "call"}
            if can_check:
                return {"action": "check"}
            return {"action": "fold"}

        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        b_suits = [c[1] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_set = is_pair and h_ranks[0] in b_ranks
        is_two_pair_plus = matches >= 2 or is_set
        is_overpair = is_pair and b_ranks and RANK_INDEX[h_ranks[0]] > max(RANK_INDEX[r] for r in b_ranks)
        has_flush_draw = (hole[0][1] == hole[1][1] and
                          sum(1 for c in board if c[1] == hole[0][1]) == 2)
        has_pair_any = matches >= 1 or is_pair

        # Flop/turn: call wide, almost never raise (except 2pair+ in select spots)
        if street in ("flop", "turn"):
            if can_check:
                # Slow-play sets — check
                if is_set or is_two_pair_plus:
                    return {"action": "check"}
                # Otherwise small probe if checked to twice (rarely)
                return {"action": "check"}
            # Facing a bet
            if has_pair_any or has_flush_draw:
                if owed < 0.5 * my_stack:
                    return {"action": "call"}
                if is_two_pair_plus or is_overpair:
                    return {"action": "call"} if owed < my_stack else {"action": "all_in"}
            return {"action": "fold"}

        # River — raise only with two pair+
        if can_check:
            if is_two_pair_plus:
                # Big value bet
                target = max(int(pot * 1.0), state.get("min_raise_to", 100))
                if target >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            # Otherwise check
            return {"action": "check"}
        # Facing river bet
        if is_two_pair_plus:
            # Check-raise massive
            target = max(int(state.get("current_bet", 100) * 3.5),
                         state.get("min_raise_to", 100))
            if target >= my_stack:
                return {"action": "all_in"}
            return {"action": "raise", "amount": target}
        if has_pair_any and owed < pot * 0.4:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
