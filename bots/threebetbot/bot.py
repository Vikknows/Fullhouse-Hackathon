"""ThreeBetBot — adversarial test bot.

3-bets ~25% of hands preflop to punish bots with wide opens. Folds postflop
unless very strong. Useful for testing whether v5 correctly tightens opens
and handles facing 3-bets.
"""

import random

BOT_NAME = "ThreeBetBot"
BOT_AVATAR = "robot_5"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

THREE_BET_RANGE = {
    # Value
    "AA", "KK", "QQ", "JJ", "TT", "99",
    "AKs", "AKo", "AQs", "AQo", "AJs",
    # Bluffs (suited aces, suited connectors)
    "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "QJs", "JTs", "T9s", "98s", "76s",
    # Some extras
    "88", "77", "ATs", "KTs", "KQo", "ATo",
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
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        street = state.get("street", "preflop")
        hand = canon_hand(state["your_cards"])
        action_log = state.get("action_log", [])

        # Count raises this hand
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            # Open with premium
            if hand in {"AA", "KK", "QQ", "JJ", "AKs", "AKo"}:
                if raises == 0:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                # Facing a raise: 4-bet shove with premiums
                if hand in {"AA", "KK", "AKs"}:
                    return {"action": "all_in"}
                if owed < my_stack * 0.4:
                    return {"action": "call"}
                return {"action": "fold"}

            # 3-bet aggressively when facing one raise
            if raises == 1 and hand in THREE_BET_RANGE:
                current_bet = state.get("current_bet", 200)
                target = max(int(current_bet * 3.2), state.get("min_raise_to", 600))
                if target >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}

            if raises == 0 and hand in {"99", "88", "77", "AQs", "AQo", "KQs"}:
                target = max(state.get("min_raise_to", 250), 250)
                return {"action": "raise", "amount": target}

            if can_check:
                return {"action": "check"}
            return {"action": "fold"}

        # Postflop: tight. Only continue with pair+
        hole = state["your_cards"]
        board = state.get("community_cards", [])
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        has_pair = is_pair or any(r in b_ranks for r in h_ranks)

        if has_pair:
            if can_check:
                target = (state.get("pot", 200) * 2 // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            if owed < 0.6 * my_stack:
                return {"action": "call"}
            return {"action": "fold"}

        if can_check:
            return {"action": "check"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
