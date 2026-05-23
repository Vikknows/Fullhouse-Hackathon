"""SolverishTAGBot — red-team test bot. THE MOST IMPORTANT SPARRING PARTNER.

Approximates a competent student bot: GTO-ish preflop charts, polarised
3-bets, small c-bets on range boards, MDF-ish defense, no obvious
exploitable leaks. If v9 only beats reference bots, it'll fail vs this.

Reasonable preflop ranges, discrete bet sizes (33/66/100% pot only),
position-aware, low bluff frequency multiway, value-heavy river.
"""
import random

BOT_NAME = "SolverishTAGBot"
BOT_AVATAR = "robot_9"

RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}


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


# GTO-ish open ranges
OPEN_EARLY = {
    "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
    "KQs", "KQo", "KJs", "KTs", "QJs", "QTs", "JTs", "T9s",
}
OPEN_MID = OPEN_EARLY | {
    "66", "55", "A9s", "A5s", "A4s", "K9s", "Q9s", "J9s", "98s", "87s", "76s",
}
OPEN_LATE = OPEN_MID | {
    "44", "33", "22", "A8s", "A7s", "A6s", "A3s", "A2s",
    "K8s", "K7s", "K6s", "K5s", "K4s", "Q8s", "J8s", "T8s",
    "65s", "54s", "ATo", "KJo", "KTo", "QJo", "JTo",
}

THREEBET_VALUE = {"AA", "KK", "QQ", "JJ", "AKs", "AKo", "AQs"}
THREEBET_BLUFF = {"A5s", "A4s", "A3s", "K9s", "Q9s"}
FOURBET_CONT = {"AA", "KK", "AKs"}
CALL_3BET = {"TT", "99", "AQo", "AJs", "ATs", "KQs", "KJs"}


def find_position(state):
    n = len(state["players"])
    if n == 2:
        return "late"
    my_seat = state.get("seat_to_act")
    sb_seat = None
    for a in state.get("action_log", []):
        if a.get("action") == "small_blind":
            sb_seat = a.get("seat")
            break
    if sb_seat is None:
        return "late"
    offset = (my_seat - sb_seat) % n
    if offset <= 1:  # SB or BB
        return "late"
    if offset <= 2:
        return "early"
    if offset <= 3:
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
        board = state.get("community_cards", [])
        hole = state["your_cards"]
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        if street == "preflop":
            pos = find_position(state)
            if raises == 0:
                rng = OPEN_LATE if pos == "late" else (OPEN_MID if pos == "mid" else OPEN_EARLY)
                if hand in rng:
                    target = max(int(2.4 * 100), state.get("min_raise_to", 240))
                    return {"action": "raise", "amount": target}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            if raises == 1:
                if hand in THREEBET_VALUE:
                    target = max(int(state.get("current_bet", 250) * 3),
                                 state.get("min_raise_to", 750))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if hand in THREEBET_BLUFF and pos == "late" and random.random() < 0.40:
                    target = max(int(state.get("current_bet", 250) * 3),
                                 state.get("min_raise_to", 750))
                    if target >= my_stack:
                        return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if hand in CALL_3BET and owed < 0.2 * my_stack:
                    return {"action": "call"}
                # BB defense with pot odds
                if pos == "late" and owed < pot * 0.35 and hand in OPEN_LATE:
                    return {"action": "call"}
                if can_check:
                    return {"action": "check"}
                return {"action": "fold"}
            # 3-bet or 4-bet
            if hand in FOURBET_CONT:
                if hand in {"AA", "KK", "AKs"}:
                    return {"action": "all_in"}
                if owed < 0.4 * my_stack:
                    return {"action": "call"}
            return {"action": "fold"}

        # Postflop
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        b_suits = [c[1] for c in board]
        is_pair = h_ranks[0] == h_ranks[1]
        matches = sum(1 for r in h_ranks if r in b_ranks)
        is_set = is_pair and h_ranks[0] in b_ranks
        is_overpair = is_pair and b_ranks and RANK_INDEX[h_ranks[0]] > max(RANK_INDEX[r] for r in b_ranks)
        is_two_pair_plus = matches >= 2 or is_set
        is_top_pair = (matches >= 1 and b_ranks and
                       any(r in b_ranks and RANK_INDEX[r] == max(RANK_INDEX[x] for x in b_ranks)
                           for r in h_ranks))
        has_flush_draw = (hole[0][1] == hole[1][1] and
                          sum(1 for c in board if c[1] == hole[0][1]) == 2)

        # We were preflop raiser?
        last_raiser = None
        for a in action_log:
            if a.get("action") in ("raise", "all_in"):
                last_raiser = a.get("seat")
        we_pfa = last_raiser == state.get("seat_to_act")

        active_opps = sum(1 for p in state["players"]
                          if not p["is_folded"] and p["seat"] != state.get("seat_to_act"))

        # n_opp aware: bluff less multiway
        is_multiway = active_opps >= 2

        if can_check:
            # We can check or bet
            if street == "flop" and we_pfa:
                # Range c-bet 33% on dry boards
                if is_two_pair_plus or is_overpair or is_top_pair:
                    target = max(int(pot * 0.66), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                # Range bet 33% with all hands on safe boards (no multiway)
                if not is_multiway and random.random() < 0.55:
                    target = max(int(pot * 0.33), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            # Turn/river
            if street == "turn":
                if is_two_pair_plus or (is_top_pair and not is_multiway):
                    target = max(int(pot * 0.66), state.get("min_raise_to", 100))
                    return {"action": "raise", "amount": target}
                return {"action": "check"}
            # River
            if is_two_pair_plus:
                target = max(int(pot * 1.0), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            if is_top_pair and not is_multiway:
                target = max(int(pot * 0.55), state.get("min_raise_to", 100))
                return {"action": "raise", "amount": target}
            return {"action": "check"}

        # Facing a bet — MDF-ish defense
        if is_two_pair_plus or is_overpair:
            return {"action": "call"} if owed < my_stack * 0.6 else {"action": "all_in"}
        if is_top_pair:
            if owed < pot * 0.7:
                return {"action": "call"}
            return {"action": "fold"}
        if matches >= 1 and owed < pot * 0.4 and not is_multiway:
            return {"action": "call"}
        if has_flush_draw and owed < pot * 0.4:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"):
            return {"action": "check"}
        return {"action": "fold"}
