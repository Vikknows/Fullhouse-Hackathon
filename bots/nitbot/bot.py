"""NitBot — adversarial test bot.

Plays an extremely tight range. Folds anything that isn't premium.
Useful for testing whether v5 correctly steals blinds and bluffs vs nits.
"""

BOT_NAME = "NitBot"
BOT_AVATAR = "robot_2"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

PREMIUM = {"AA", "KK", "QQ", "JJ", "TT", "AKs", "AKo", "AQs"}
GOOD    = {"99", "88", "AQo", "AJs", "KQs"}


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
        street = state.get("street", "preflop")

        if street == "preflop":
            if hand in PREMIUM:
                target = max(state.get("min_raise_to", 300), 300)
                return {"action": "raise", "amount": target}
            if hand in GOOD and owed == 0:
                target = max(state.get("min_raise_to", 250), 250)
                return {"action": "raise", "amount": target}
            if hand in GOOD and owed <= 250:
                return {"action": "call"}
            if can_check:
                return {"action": "check"}
            return {"action": "fold"}

        # Postflop: only continue with very strong hands
        hole = state["your_cards"]
        board = state.get("community_cards", [])
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]

        is_pair = h_ranks[0] == h_ranks[1]
        is_overpair = is_pair and (not b_ranks or RANK_INDEX[h_ranks[0]] > max(RANK_INDEX[r] for r in b_ranks))
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_top_pair = matches and any(r in h_ranks for r in b_ranks if RANK_INDEX[r] == max(RANK_INDEX[x] for x in b_ranks))

        if is_overpair or matches >= 2:
            if can_check:
                target = (state.get("pot", 200) // 2) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            if owed < 0.5 * state.get("your_stack", 10000):
                return {"action": "call"}
            return {"action": "fold"}

        if is_top_pair and owed < 200:
            return {"action": "call"}

        if can_check:
            return {"action": "check"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
