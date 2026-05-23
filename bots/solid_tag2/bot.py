"""SolidTAG2 — disciplined low-variance TAG. The most realistic strong opponent.

Tight early, wider late. Small c-bets. Low bluff frequency multiway.
River value-heavy. No obvious station/maniac leak. Hard to farm.
"""
import random

BOT_NAME = "SolidTAG2"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

OPEN_UTG = {"AA","KK","QQ","JJ","TT","99","AKs","AKo","AQs","AQo","AJs","KQs"}
OPEN_MP  = OPEN_UTG | {"88","77","AJo","ATs","KQo","KJs","QJs","JTs"}
OPEN_CO  = OPEN_MP  | {"66","55","ATo","A5s","A4s","KJo","KTs","K9s","QTs","Q9s","J9s","T9s","98s","87s"}
OPEN_BTN = OPEN_CO  | {"44","33","22","A9s","A8s","A7s","A6s","A3s","A2s","KTo","K8s","K7s","K6s","K5s","K4s","K3s","K2s","QTo","Q8s","Q7s","Q6s","Q5s","JTo","J8s","J7s","T8s","T7s","97s","87s","86s","76s","75s","65s","54s"}
OPEN_SB  = OPEN_BTN

THREE_BET_VALUE = {"AA","KK","QQ","JJ","AKs","AKo","AQs"}
THREE_BET_BLUFF = {"A5s","A4s","A3s","KQs","JTs"}
CALL_3BET = {"TT","99","88","AQo","AJs","ATs","KQs","KJs"}


def canon(cards):
    if len(cards) != 2: return "32o"
    r1, s1 = cards[0][0], cards[0][1]
    r2, s2 = cards[1][0], cards[1][1]
    if r1 == r2: return r1+r2
    if RANK_INDEX[r1] > RANK_INDEX[r2]:
        hi, lo, hs, ls = r1, r2, s1, s2
    else:
        hi, lo, hs, ls = r2, r1, s2, s1
    return hi+lo+("s" if hs == ls else "o")


def find_blinds(action_log):
    sb = bb = None
    for a in action_log:
        if a.get("action") == "small_blind" and sb is None: sb = a.get("seat")
        elif a.get("action") == "big_blind" and bb is None: bb = a.get("seat")
        if sb is not None and bb is not None: return sb, bb
    return sb, bb


def position_label(my_seat, n_players, action_log):
    sb, bb = find_blinds(action_log)
    if sb is None or bb is None: return "MP"
    if my_seat == sb: return "SB"
    if my_seat == bb: return "BB"
    if n_players == 2: return "BB"
    offset = (my_seat - bb) % n_players
    if n_players == 4:
        return "CO" if offset == 1 else "BTN"
    if n_players == 5:
        return ["UTG", "CO", "BTN"][min(offset - 1, 2)]
    return ["UTG", "MP", "CO", "BTN"][min(offset - 1, 3)] if offset >= 1 else "BTN"


def hand_strength(hole, board):
    """0=nothing, 1=pair, 2=top pair/overpair, 3=two pair, 4=set+"""
    if not board:
        return 1 if hole[0][0] == hole[1][0] else 0
    h_ranks = [c[0] for c in hole]
    b_ranks = [c[0] for c in board]
    if h_ranks[0] == h_ranks[1] and h_ranks[0] in b_ranks:
        return 4
    if h_ranks[0] == h_ranks[1]:
        b_vals = [RANK_INDEX[r] for r in b_ranks]
        if RANK_INDEX[h_ranks[0]] > max(b_vals): return 2
        return 1
    matches = [r for r in h_ranks if r in b_ranks]
    if len(matches) >= 2: return 3
    if matches:
        top = max(RANK_INDEX[r] for r in b_ranks)
        if RANK_INDEX[matches[0]] == top: return 2
        return 1
    return 0


def decide(state):
    if state.get("type") == "warmup": return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        board = state.get("community_cards", [])
        action_log = state.get("action_log") or []
        n_players = len(state["players"])
        my_seat = state["seat_to_act"]
        hand = canon(state["your_cards"])
        hole = state["your_cards"]
        position = position_label(my_seat, n_players, action_log)
        n_active = sum(1 for p in state["players"] if not p["is_folded"])
        n_opp = n_active - 1

        if street == "preflop":
            raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))
            open_range = {"UTG": OPEN_UTG, "MP": OPEN_MP, "CO": OPEN_CO,
                          "BTN": OPEN_BTN, "SB": OPEN_SB, "BB": OPEN_BTN}.get(position, OPEN_MP)

            if raises == 0:
                if hand in open_range:
                    target = max(int(2.4 * 100), state.get("min_raise_to", 240))
                    return {"action": "raise", "amount": target}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

            if raises == 1:
                if hand in THREE_BET_VALUE:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    if target >= my_stack: return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                # Mix in occasional bluff 3-bet
                if hand in THREE_BET_BLUFF and random.random() < 0.25:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    return {"action": "raise", "amount": target}
                if hand in CALL_3BET and owed < 0.20 * my_stack:
                    return {"action": "call"}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

            if raises >= 2:
                if hand in {"AA","KK","AKs"}:
                    return {"action": "all_in"}
                if hand in {"QQ","JJ","AKo"} and owed < 0.4 * my_stack:
                    return {"action": "call"}
                return {"action": "fold"}

            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop: disciplined
        strength = hand_strength(hole, board)
        we_pfa = False
        last_raiser = None
        for a in action_log:
            if a.get("action") in ("raise", "all_in"):
                last_raiser = a.get("seat")
        we_pfa = last_raiser == my_seat

        if can_check:
            # Flop range-bet small on dry boards as PFA
            if street == "flop" and we_pfa and n_opp == 1:
                b_ranks = [c[0] for c in board]
                high_cards = sum(1 for r in b_ranks if RANK_INDEX[r] >= RANK_INDEX["T"])
                if high_cards <= 2 and random.random() < 0.65:
                    target = (pot // 3) + state.get("current_bet", 0)
                    return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            # Value bet strong hands
            if strength >= 2:
                # Smaller size with weaker top-pair
                size_frac = 0.50 if strength == 2 else 0.66
                target = int(pot * size_frac) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            # Multiway: check unless very strong (already covered above)
            return {"action": "check"}

        # Facing a bet
        if strength >= 3 and owed < 0.5 * my_stack:
            return {"action": "call"}
        if strength == 2:
            # Top pair: pot odds dependent
            if owed < 0.25 * pot: return {"action": "call"}
            if n_opp == 1 and owed < 0.4 * pot: return {"action": "call"}
            return {"action": "fold"}
        if strength == 1:
            # Pair, not top: only small bets
            if owed < 0.15 * pot: return {"action": "call"}
            return {"action": "fold"}
        # No pair
        if owed < 0.10 * pot and random.random() < 0.3 and street == "flop":
            return {"action": "call"}  # float occasionally
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
