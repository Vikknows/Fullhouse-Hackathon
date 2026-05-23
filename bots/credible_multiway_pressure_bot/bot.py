"""CredibleMultiwayPressureBot — applies pressure on credible boards only.

Tests whether v12 over-folds to multiway pressure when boards look scary.
Multiway flop raise only on boards where its perceived range is strong.
"""
import random

BOT_NAME = "CredibleMultiwayBot"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}

OPEN_RANGE = {
    "AA","KK","QQ","JJ","TT","99","88","77",
    "AKs","AKo","AQs","AQo","AJs","AJo","ATs","KQs","KQo","KJs","KTs",
    "QJs","JTs","T9s","98s","87s","76s",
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


def board_credible_for_aggressor(board):
    """Boards where an aggressive line is credible:
    - paired high (KK4, QQ7)
    - monotone
    - low connected (754, 643, 985)
    """
    if not board or len(board) < 3:
        return False
    ranks = [c[0] for c in board]
    suits = [c[1] for c in board]
    rank_vals = sorted(RANK_INDEX[r] for r in ranks)
    counts = {r: ranks.count(r) for r in set(ranks)}
    # Paired high
    if any(c >= 2 and RANK_INDEX[r] >= RANK_INDEX["T"] for r, c in counts.items()):
        return True
    # Monotone (4+ same suit)
    if max(suits.count(s) for s in set(suits)) >= 4:
        return True
    # Low connected (all under 9, span <= 3)
    if max(rank_vals) <= RANK_INDEX["9"] and (max(rank_vals) - min(rank_vals)) <= 3:
        return True
    return False


def is_scare_card(board):
    """Turn/river: a scare card lands (Ace, King, suit completes, straight)."""
    if not board or len(board) < 4:
        return False
    last = board[-1]
    if last[0] in ("A", "K"):
        return True
    suits = [c[1] for c in board]
    if max(suits.count(s) for s in set(suits)) >= 3:
        return True
    return False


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
        n_active = sum(1 for p in state["players"] if not p["is_folded"])
        hand = canon(state["your_cards"])

        if street == "preflop":
            raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))
            if raises == 0 and hand in OPEN_RANGE:
                target = max(state.get("min_raise_to", 250), 250)
                return {"action": "raise", "amount": target}
            if raises == 1 and hand in {"AA","KK","QQ","JJ","AKs","AKo","AQs"}:
                target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                if target >= my_stack: return {"action": "all_in"}
                return {"action": "raise", "amount": target}
            if raises >= 1 and hand in {"TT","99","AQo","AJs","KQs"} and owed < 0.25 * my_stack:
                return {"action": "call"}
            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop: pressure on credible boards
        hole = state["your_cards"]
        h_ranks = [c[0] for c in hole]
        b_ranks = [c[0] for c in board]
        has_pair = h_ranks[0] == h_ranks[1] or any(r in b_ranks for r in h_ranks)
        credible = board_credible_for_aggressor(board)
        n_opp = n_active - 1

        if can_check:
            # Bet for value if we have something
            if has_pair:
                target = (pot * 2 // 3) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            # Credible multiway pressure bluff
            if credible and n_opp <= 2 and random.random() < 0.55:
                # Barrel on scare cards harder
                size_frac = 0.65 if is_scare_card(board) else 0.50
                target = int(pot * size_frac) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            return {"action": "check"}

        # Facing a bet
        if has_pair and owed < 0.4 * my_stack:
            return {"action": "call"}
        # Bluff-raise on credible boards
        if credible and n_opp == 1 and owed < 0.3 * pot and random.random() < 0.30:
            target = int(pot * 1.5) + state.get("current_bet", 0)
            return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
        return {"action": "fold"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
