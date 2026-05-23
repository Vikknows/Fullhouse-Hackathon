"""ProfileSwitchBot — tests classifier poisoning.

For the first ~60 hands, plays tight/credible. Once v12 has classified us
as TIGHT_AGG, we increase pressure and start exploiting their over-respect.
"""
import random

BOT_NAME = "ProfileSwitchBot"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

EARLY_OPEN = {"AA","KK","QQ","JJ","TT","99","AKs","AKo","AQs","AJs","KQs"}
LATE_PRESSURE_OPEN = EARLY_OPEN | {
    "88","77","66","55","AQo","AJo","ATs","ATo","KQo","KJs","KJo","KTs","K9s",
    "QJs","QTs","Q9s","JTs","J9s","T9s","98s","87s","76s","65s",
    "A9s","A8s","A5s","A4s","A3s","A2s",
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


def get_hand_num(state):
    """Approximate which hand we're on via match_action_log entries."""
    log = state.get("match_action_log") or []
    if not log:
        return 0
    return max((a.get("hand_num", 0) for a in log), default=0)


def decide(state):
    if state.get("type") == "warmup":
        return {"action": "fold"}
    try:
        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        action_log = state.get("action_log") or []
        n_active = sum(1 for p in state["players"] if not p["is_folded"])

        hand_num = get_hand_num(state)
        early_phase = hand_num < 60

        hand = canon(state["your_cards"])
        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        # Phase 1: tight credible play
        if early_phase:
            if street == "preflop":
                if hand in EARLY_OPEN:
                    if raises == 0:
                        target = max(state.get("min_raise_to", 250), 250)
                        return {"action": "raise", "amount": target}
                    # facing raise — only continue with premiums
                    if hand in {"AA","KK","QQ","JJ","AKs","AKo"}:
                        target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                        if target >= my_stack: return {"action": "all_in"}
                        return {"action": "raise", "amount": target}
                    if hand in {"TT","99","AQs","AJs","KQs"} and owed < 0.25 * my_stack:
                        return {"action": "call"}
                    return {"action": "fold"}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

            # Phase 1 postflop: pair+ only
            hole = state["your_cards"]
            board = state.get("community_cards", [])
            h_ranks = [c[0] for c in hole]
            b_ranks = [c[0] for c in board]
            has_pair = h_ranks[0] == h_ranks[1] or any(r in b_ranks for r in h_ranks)
            if has_pair:
                if can_check:
                    target = (pot // 2) + state.get("current_bet", 0)
                    return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
                if owed < 0.4 * my_stack:
                    return {"action": "call"}
                return {"action": "fold"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Phase 2: pressure mode — opponent thinks we're tight
        if street == "preflop":
            if hand in LATE_PRESSURE_OPEN:
                if raises == 0:
                    target = max(state.get("min_raise_to", 250), 250)
                    return {"action": "raise", "amount": target}
                # facing raise — 3-bet wider, value range only 4-bet shove
                if hand in {"AA","KK","QQ","AKs","AKo"}:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    if target >= my_stack: return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                if raises == 1 and hand in {"A5s","A4s","KQs","JJ","TT"} and random.random() < 0.45:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    return {"action": "raise", "amount": target}
                if hand in {"99","88","AQs","AJs","KQs","KJs"} and owed < 0.20 * my_stack:
                    return {"action": "call"}
                return {"action": "fold"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Phase 2 postflop: more pressure
        hole = state["your_cards"]
        board = state.get("community_cards", [])
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        has_pair = h_ranks[0] == h_ranks[1] or any(r in b_ranks for r in h_ranks)

        # River scare cards: bluff with no pair if board looks scary
        if street == "river" and not has_pair and can_check:
            # Bluff 50-70% pot
            target = (pot * 2 // 3) + state.get("current_bet", 0)
            return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}

        if has_pair:
            if can_check:
                target = (pot * 2 // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            if owed < 0.45 * my_stack:
                return {"action": "call"}
            return {"action": "fold"}

        # Pressure bluff frequency increases in phase 2
        if can_check and random.random() < 0.30:
            target = (pot // 2) + state.get("current_bet", 0)
            return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}

        if can_check: return {"action": "check"}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
