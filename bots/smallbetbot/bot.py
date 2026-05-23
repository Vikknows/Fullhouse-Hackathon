"""SmallBetBot — adversarial test bot.

Bets small (5-15% pot) on every street. Designed to farm bots that follow
"pot odds say call" logic without considering reverse-implied odds.
v6/v7's no-pair river gate should fold to even tiny bets.
"""

import random

BOT_NAME = "SmallBetBot"
BOT_AVATAR = "robot_6"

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
        min_raise = state.get("min_raise_to", 100)
        current_bet = state.get("current_bet", 0)

        h_ranks = [c[0] for c in hole]
        is_pair = h_ranks[0] == h_ranks[1]

        if street == "preflop":
            # Open very wide, small
            if can_check:
                if is_pair or "A" in h_ranks or "K" in h_ranks or "Q" in h_ranks:
                    target = max(min_raise, 200)
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            # Facing a raise: call small raises with playable hands
            if owed <= 400 and (is_pair or "A" in h_ranks):
                return {"action": "call"}
            return {"action": "fold"}

        # Postflop: bet small (8-12% pot) on every street
        if can_check:
            # Random small probe bet
            if random.random() < 0.70:
                small_bet = max(int(pot * random.uniform(0.06, 0.12)), 50)
                target = small_bet + current_bet
                target = max(target, min_raise)
                if target >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            return {"action": "check"}

        # Facing a bet: fold unless really cheap or we have a pair+
        b_ranks = [c[0] for c in board]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        has_pair_or_better = is_pair or matches > 0

        if owed < 0.15 * pot:
            return {"action": "call"}
        if has_pair_or_better and owed < 0.40 * pot:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
