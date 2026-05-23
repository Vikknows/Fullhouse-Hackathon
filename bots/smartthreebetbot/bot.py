"""SmartThreeBetBot — red-team test bot.

Approximates a competent student bot with wide preflop 3-bet ranges,
position-aware, folds to 4-bet without QQ+/AK, and small c-bets on A/K
high dry boards. Designed to pressure v9's preflop open/fold and 3-bet
defense.
"""
import random

BOT_NAME = "SmartThreeBetBot"
BOT_AVATAR = "robot_6"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

# Wide 3-bet ranges
THREEBET_VS_LATE = {  # vs CO/BTN/SB — wide
    "AA", "KK", "QQ", "JJ", "TT", "99", "88",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KQo", "KJs", "KTs", "QJs", "QTs", "JTs",
    "A5s", "A4s", "A3s", "A2s", "K9s", "K8s", "Q9s", "J9s", "T9s",
    "98s", "87s", "76s",
}
THREEBET_VS_MID = {  # vs MP — tighter
    "AA", "KK", "QQ", "JJ", "TT", "AKs", "AKo", "AQs", "AQo",
    "AJs", "KQs", "A5s", "A4s",
}
THREEBET_VS_EARLY = {  # vs UTG — tight
    "AA", "KK", "QQ", "AKs", "AKo", "AQs",
}

FOUR_BET_CONTINUE = {"AA", "KK", "QQ", "AKs", "AKo"}
OPEN_RANGE = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs", "A9s",
    "KQs", "KQo", "KJs", "KTs", "QJs", "QTs", "JTs",
    "T9s", "98s", "87s", "76s",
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


def find_position(state):
    """Crude: late if seat after >= half table size from blinds."""
    seats = [p["seat"] for p in state["players"] if not p["is_folded"]]
    n = len(state["players"])
    if n == 2:
        return "late"
    raisers = [a for a in state.get("action_log", []) if a.get("action") in ("raise", "all_in")]
    if not raisers:
        return "early"
    # rough guess for first raiser's position
    first_raiser_seat = raisers[0].get("seat")
    if first_raiser_seat is None:
        return "late"
    # Find blinds
    sb_seat = None
    for a in state.get("action_log", []):
        if a.get("action") == "small_blind":
            sb_seat = a.get("seat")
            break
    if sb_seat is None:
        return "late"
    offset = (first_raiser_seat - sb_seat) % n
    if offset <= 2:
        return "early"
    if offset == 3:
        return "mid"
    return "late"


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
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            if raises == 0:
                if hand in OPEN_RANGE:
                    target = max(int(2.5 * 100), state.get("min_raise_to", 250))
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}

            if raises == 1:
                pos = find_position(state)
                if pos == "early":
                    threebet = THREEBET_VS_EARLY
                elif pos == "mid":
                    threebet = THREEBET_VS_MID
                else:
                    threebet = THREEBET_VS_LATE
                if hand in threebet:
                    target = max(int(state.get("current_bet", 250) * 3.2),
                                 state.get("min_raise_to", 750))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}

            # Facing 4-bet
            if hand in FOUR_BET_CONTINUE:
                if hand in {"AA", "KK", "AKs"}:
                    return {"action": "all_in"}
                if owed < 0.4 * my_stack:
                    return {"action": "call"}
            return {"action": "fold"}

        # Postflop: small c-bet on A/K high dry, check otherwise
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        b_suits = [c[1] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        high_board = any(r in ("A", "K") for r in b_ranks) if b_ranks else False
        dry = len(set(b_suits)) >= 2 and len(b_ranks) >= 1 and b_ranks[0] not in b_ranks[1:]

        # We were preflop raiser?
        last_raiser = None
        for a in action_log:
            if a.get("action") in ("raise", "all_in"):
                last_raiser = a.get("seat")
        we_pfa = last_raiser == state.get("seat_to_act")

        if can_check:
            if street == "flop" and we_pfa and high_board and dry:
                # small c-bet
                target = max(int(pot * 0.4), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            if is_pair or matches >= 1:
                target = max(int(pot * 0.6), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            return {"action": "check"}

        # Facing a bet
        if is_pair and h_ranks[0] in "AKQJT":
            if owed < 0.5 * my_stack:
                return {"action": "call"}
            return {"action": "fold"}
        if matches >= 2 or (is_pair and h_ranks[0] in b_ranks):
            return {"action": "call"} if owed < my_stack else {"action": "all_in"}
        if matches >= 1 and owed < pot * 0.5:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
