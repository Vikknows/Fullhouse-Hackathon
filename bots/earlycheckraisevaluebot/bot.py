"""EarlyCheckRaiseValueBot — red-team test bot.

Targets v9's specific innovation: the flop c-bet-raise discipline that
relaxes against unknown/low-sample raisers. Strategy:
  - First ~60 hands: check-raise flop with strong made hands only (3x sizing)
  - Later: mix in some bluff check-raises

If v9 floats early raises (because it has no read), this bot will print chips.
"""
import random

BOT_NAME = "EarlyCheckRaiseValueBot"
BOT_AVATAR = "robot_8"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

_HAND_COUNT = {"n": 0, "last_hand": None}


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


OPEN_RANGE = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KQo", "KJs", "QJs", "JTs", "T9s", "98s",
}


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        # Track hand count using match action log
        match_log = state.get("match_action_log") or []
        if match_log:
            last_hn = match_log[-1].get("hand_num")
            if last_hn != _HAND_COUNT["last_hand"]:
                _HAND_COUNT["n"] = (last_hn or 0) + 1
                _HAND_COUNT["last_hand"] = last_hn

        hand_n = _HAND_COUNT["n"]
        hand = canon_hand(state["your_cards"])
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        action_log = state.get("action_log", [])
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            if raises == 0:
                if hand in OPEN_RANGE:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if raises >= 1:
                if hand in {"AA", "KK", "QQ", "AKs", "AKo"}:
                    target = max(int(state.get("current_bet", 250) * 3),
                                 state.get("min_raise_to", 750))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if hand in {"JJ", "TT", "AQs", "AJs", "KQs"} and owed < 0.2 * my_stack:
                    return {"action": "call"}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}

        # Postflop: check-raise for value (always) or bluff (later only)
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        b_suits = [c[1] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_set = is_pair and h_ranks[0] in b_ranks
        is_overpair = is_pair and b_ranks and RANK_INDEX[h_ranks[0]] > max(RANK_INDEX[r] for r in b_ranks)
        is_two_pair_plus = matches >= 2 or is_set
        is_top_pair_strong = matches >= 1 and any(
            RANK_INDEX[r] == max(RANK_INDEX[x] for x in b_ranks)
            for r in h_ranks if r in b_ranks
        ) and any(RANK_INDEX[c[0]] >= RANK_INDEX["T"] for c in hole)

        # Strong hand for check-raise
        strong = is_two_pair_plus or is_overpair or is_top_pair_strong

        # Decent draw (flush draw or open-ended)
        has_flush_draw = False
        if hole[0][1] == hole[1][1]:
            same_suit_board = sum(1 for c in board if c[1] == hole[0][1])
            if same_suit_board == 2:
                has_flush_draw = True

        # Check-raise on flop/turn — this is the attack
        if street in ("flop", "turn"):
            if can_check:
                # Check to induce a c-bet
                return {"action": "check"}
            # Facing a bet — check-raise for value
            if strong:
                # 3x raise sizing
                raise_to = max(int(state.get("current_bet", 100) * 3),
                               state.get("min_raise_to", 100))
                if raise_to >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": raise_to}
            # After ~60 hands, mix in bluff check-raises with draws
            if hand_n >= 60 and has_flush_draw and random.random() < 0.30:
                raise_to = max(int(state.get("current_bet", 100) * 3),
                               state.get("min_raise_to", 100))
                if raise_to >= my_stack:
                    return {"action": "all_in"}
                return {"action": "raise", "amount": raise_to}
            # Call with draws / made hands
            if matches >= 1 and owed < pot * 0.5:
                return {"action": "call"}
            if has_flush_draw and owed < pot * 0.4:
                return {"action": "call"}
            return {"action": "fold"}

        # River
        if can_check:
            if is_two_pair_plus:
                target = max(int(pot * 0.85), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            if matches >= 1 or is_pair:
                target = max(int(pot * 0.55), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            return {"action": "check"}
        if is_two_pair_plus:
            return {"action": "call"} if owed < my_stack else {"action": "all_in"}
        if matches >= 1 and owed < pot * 0.3:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
