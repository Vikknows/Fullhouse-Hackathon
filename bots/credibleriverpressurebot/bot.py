"""CredibleRiverPressureBot — red-team test bot.

Plays tight preflop to gain credibility, then attacks the river with 50-70%
pot bets on scare boards. Designed to exploit v9's hard river gates
(no-pair always folds, bottom pair folds scary boards). The river bluff
frequency is calibrated to NOT be exploitable by an MDF-aware caller.
"""
import random

BOT_NAME = "CredibleRiverPressureBot"
BOT_AVATAR = "robot_7"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

OPEN = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KQo", "KJs", "KTs", "QJs", "QTs", "JTs",
    "77", "66", "55", "T9s", "98s",
}
TIGHT_3BET_CONTINUE = {"AA", "KK", "QQ", "AKs", "AKo"}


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


def scary_board(board):
    """Boards where a river bluff is most credible."""
    if not board or len(board) < 5:
        return False
    ranks = [c[0] for c in board]
    suits = [c[1] for c in board]
    high_dense = sum(1 for r in ranks if RANK_INDEX[r] >= RANK_INDEX["T"]) >= 3
    paired_high = any(ranks.count(r) >= 2 and RANK_INDEX[r] >= RANK_INDEX["T"]
                      for r in set(ranks))
    flush_complete = max(suits.count(s) for s in set(suits)) >= 4
    return high_dense or paired_high or flush_complete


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
        action_log = state.get("action_log", [])
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            if raises == 0:
                if hand in OPEN:
                    target = max(int(2.5 * 100), state.get("min_raise_to", 250))
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if raises >= 1:
                if hand in TIGHT_3BET_CONTINUE:
                    if owed < 0.3 * my_stack:
                        target = max(int(state.get("current_bet", 250) * 3),
                                     state.get("min_raise_to", 750))
                        if target >= my_stack:
                            return {"action": "all_in"}
                        return {"action": "raise", "amount": target}
                    return {"action": "call"}
                if hand in {"JJ", "TT", "AQs", "AKo"} and owed < 0.2 * my_stack:
                    return {"action": "call"}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}

        # Postflop
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        has_pair = is_pair or matches >= 1

        # We were preflop raiser?
        last_raiser = None
        for a in action_log:
            if a.get("action") in ("raise", "all_in"):
                last_raiser = a.get("seat")
        we_pfa = last_raiser == state.get("seat_to_act")

        if street in ("flop", "turn"):
            # Standard play: c-bet pair+ ~70%, check otherwise
            if can_check:
                if has_pair and we_pfa:
                    target = max(int(pot * 0.6), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                # check-call with pair, check-fold without
                return {"action": "check"}
            if has_pair:
                if owed < 0.4 * my_stack:
                    return {"action": "call"}
                if (is_pair and h_ranks[0] in b_ranks) or matches >= 2:
                    return {"action": "call"} if owed < my_stack else {"action": "all_in"}
            return {"action": "fold"}

        # River — credible pressure
        if street == "river":
            if can_check:
                # Always bet pair+ for value; bluff on scary boards 35% of time
                if has_pair:
                    if (is_pair and h_ranks[0] in b_ranks) or matches >= 2:
                        # Two pair+ overbet
                        target = max(int(pot * 1.0), state.get("min_raise_to", 100))
                        return {"action": "raise", "amount": target}
                    # one pair value bet
                    target = max(int(pot * 0.5), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                # No pair: bluff if board is scary
                if scary_board(board) and random.random() < 0.40:
                    # Bluff 60% pot (credible)
                    target = max(int(pot * 0.60), state.get("min_raise_to", 100))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            # Facing a river bet
            if (is_pair and h_ranks[0] in b_ranks) or matches >= 2:
                return {"action": "call"} if owed < my_stack else {"action": "all_in"}
            if has_pair and owed < pot * 0.4:
                return {"action": "call"}
            return {"action": "fold"}

        if can_check:
            return {"action": "check"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
