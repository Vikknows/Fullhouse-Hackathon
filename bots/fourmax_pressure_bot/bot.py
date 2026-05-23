"""FourMaxPressureBot — exploits potential 4-max weakness.

Aggressive BTN/SB stealing. Wider 3-bets in 4-player tables. Small c-bets.
Turn barrels. Tests whether v12 is too 6-max oriented.
"""
import random

BOT_NAME = "FourMaxPressure"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

BTN_WIDE = {  # Roughly 60% of hands
    "AA","KK","QQ","JJ","TT","99","88","77","66","55","44","33","22",
    "AKs","AKo","AQs","AQo","AJs","AJo","ATs","ATo","A9s","A9o","A8s","A8o","A7s","A6s","A5s","A4s","A3s","A2s",
    "KQs","KQo","KJs","KJo","KTs","KTo","K9s","K9o","K8s","K7s","K6s","K5s","K4s","K3s","K2s",
    "QJs","QJo","QTs","QTo","Q9s","Q9o","Q8s","Q7s","Q6s","Q5s",
    "JTs","JTo","J9s","J9o","J8s","J7s","J6s",
    "T9s","T9o","T8s","T7s","T6s",
    "98s","98o","97s","96s","87s","86s","76s","75s","65s","54s","43s",
}
THREE_BET = {
    "AA","KK","QQ","JJ","TT","99",
    "AKs","AKo","AQs","AQo","AJs","AJo","ATs",
    "KQs","KQo","KJs","KTs","QJs","QTs",
    "A5s","A4s","A3s","K9s","JTs","T9s","98s","76s",
}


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


def decide(state):
    if state.get("type") == "warmup": return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        action_log = state.get("action_log") or []
        n_players = len(state["players"])
        my_seat = state["seat_to_act"]
        hand = canon(state["your_cards"])

        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))
        position = position_label(my_seat, n_players, action_log)

        if street == "preflop":
            # Aggressive steal from BTN/SB
            if raises == 0 and position in ("BTN", "SB") and hand in BTN_WIDE:
                target = max(int(2.2 * 100), state.get("min_raise_to", 220))
                return {"action": "raise", "amount": target}
            if raises == 0 and position == "CO" and hand in BTN_WIDE:
                target = max(int(2.5 * 100), state.get("min_raise_to", 250))
                return {"action": "raise", "amount": target}
            # Open premium UTG/MP
            if raises == 0 and hand in {"AA","KK","QQ","JJ","TT","99","88","AKs","AKo","AQs","AQo","AJs","KQs"}:
                target = max(int(2.5 * 100), state.get("min_raise_to", 250))
                return {"action": "raise", "amount": target}
            # 3-bet wide
            if raises == 1 and hand in THREE_BET:
                target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                if target >= my_stack: return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            # 4-bet only premiums
            if raises >= 2 and hand in {"AA","KK","QQ","AKs","AKo"}:
                return {"action": "all_in"}
            if raises >= 1 and hand in {"99","88","77","TT","JJ","AJs","KJs","QJs"} and owed < 0.20 * my_stack:
                return {"action": "call"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop
        hole = state["your_cards"]
        board = state.get("community_cards", [])
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        has_pair = h_ranks[0] == h_ranks[1] or any(r in b_ranks for r in h_ranks)
        # Check if board is high card dense (good for aggressor)
        high_cards = sum(1 for r in b_ranks if RANK_INDEX[r] >= RANK_INDEX["T"])
        favors_aggressor = high_cards >= 2

        if can_check:
            if has_pair:
                # Value bet small
                target = (pot // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            # C-bet small on high-card boards (range advantage)
            if street == "flop" and favors_aggressor and random.random() < 0.70:
                target = (pot // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            # Turn barrel if scare card
            if street == "turn" and favors_aggressor and random.random() < 0.50:
                target = (pot // 2) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            return {"action": "check"}

        # Facing a bet
        if has_pair and owed < 0.5 * my_stack:
            return {"action": "call"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
