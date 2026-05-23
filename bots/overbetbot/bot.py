"""OverbetBot — adversarial test bot.

Overbets on later streets to exploit bots that fold too tight to MDF.
Polarized: bets very big with nutted hands and pure air, checks mid-strength.
"""

import random

BOT_NAME = "OverbetBot"
BOT_AVATAR = "robot_4"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        hole = state["your_cards"]
        board = state.get("community_cards", [])

        if street == "preflop":
            if can_check:
                # Random open
                if random.random() < 0.5:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            if owed <= 300:
                return {"action": "call"}
            return {"action": "fold"}

        # Postflop: polarize. Either we have it or we don't.
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_pair = h_ranks[0] == h_ranks[1]
        is_set = is_pair and h_ranks[0] in b_ranks
        is_two_pair_plus = matches >= 2 or is_set

        if can_check:
            # No bet to call — decide whether to overbet
            if is_two_pair_plus or random.random() < 0.40:
                # Overbet: 1.5x pot
                target = int(pot * 1.5) + state.get("current_bet", 0)
                target = max(target, state.get("min_raise_to", 100))
                # All-in if close
                if target >= my_stack * 0.8:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            return {"action": "check"}

        # Facing a bet
        if is_two_pair_plus:
            return {"action": "all_in"} if owed >= my_stack * 0.5 else {"action": "call"}
        if matches >= 1 and owed < pot * 0.5:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
