"""StationBot — adversarial test bot.

Calls almost everything. Never folds to small/medium bets. Useful for
testing whether v5 correctly stops bluffing and value-bets thin.
"""

BOT_NAME = "StationBot"
BOT_AVATAR = "robot_3"


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)

        if can_check:
            return {"action": "check"}

        # Always call any bet up to 2/3 of our stack
        if owed <= 0.67 * my_stack:
            return {"action": "call"}

        # For bigger bets, still call most of the time unless huge
        if owed < my_stack:
            # Call ~70% of even big bets
            import random
            if random.random() < 0.70:
                return {"action": "call"}

        if owed >= my_stack:
            return {"action": "all_in"}

        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "call"}
