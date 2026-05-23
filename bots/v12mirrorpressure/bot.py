"""V12MirrorPressureBot — the ultimate anti-v12 test.

Concept: copy v12's basic discipline (eval7 equity, position-aware ranges,
opponent classification) but ADD one exploit layer designed to pressure v12:
  - Solid v12-like baseline (avoid spew, multiway discipline)
  - DON'T give v12 thin value (fold pair-blocker hands to repeated barrels)
  - Pressure v12's medium-strength hands with small/medium barrels on scare cards
  - Avoid huge bluffs (v12 punishes spew, hard river gates)
  - Farm weak bots aggressively (similar to fourmax_pressure)

If this bot CAN'T beat v12 HU, we've truly exhausted the anti-v12 design space.
"""
import eval7
import random
import time
from collections import defaultdict

BOT_NAME = "V12MirrorPressure"
RANK_ORDER = "23456789TJQKA"
RANK_INDEX = {r: i for i, r in enumerate(RANK_ORDER)}
BIG_BLIND = 100
TIME_BUDGET = 1.50

# Strong-baseline ranges (v12-style)
OPEN_BTN = {
    "AA","KK","QQ","JJ","TT","99","88","77","66","55","44","33","22",
    "AKs","AKo","AQs","AQo","AJs","AJo","ATs","ATo","A9s","A9o","A8s","A8o","A7s","A6s","A5s","A4s","A3s","A2s",
    "KQs","KQo","KJs","KJo","KTs","KTo","K9s","K9o","K8s","K7s","K6s","K5s",
    "QJs","QJo","QTs","QTo","Q9s","Q8s","Q7s",
    "JTs","JTo","J9s","J9o","J8s","J7s",
    "T9s","T9o","T8s","T7s",
    "98s","98o","97s","87s","86s","76s","65s","54s",
}
OPEN_CO = OPEN_BTN - {"K7s","K6s","K5s","Q7s","J7s","T7s","86s","43s"}
OPEN_MP = {"AA","KK","QQ","JJ","TT","99","88","77","AKs","AKo","AQs","AQo","AJs","AJo","ATs","KQs","KQo","KJs","KTs","QJs","QTs","JTs"}
OPEN_UTG = {"AA","KK","QQ","JJ","TT","99","AKs","AKo","AQs","AQo","AJs","KQs","KQo"}
OPEN_SB = OPEN_BTN

THREE_BET_VALUE = {"AA","KK","QQ","JJ","AKs","AKo","AQs"}
THREE_BET_BLUFF = {"A5s","A4s","A3s","KQs","KJs","QJs","JTs"}
CALL_3BET = {"TT","99","88","AQo","AJs","ATs","KQs","KJs"}

PRESSURE_TARGETS = ("UNKNOWN", "TIGHT_AGG", "TIGHT_PASSIVE")  # bots that fold to small bets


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


def quick_equity(hole, board, n_opp=1, iters=120):
    """Fast eval7 MC for postflop decisions."""
    try:
        my = [eval7.Card(c) for c in hole]
        bd = [eval7.Card(c) for c in board]
        dead = set(hole) | set(board)
        deck = [eval7.Card(r+s) for r in RANK_ORDER for s in "shdc" if (r+s) not in dead]
        wins = 0
        ties = 0
        n_done = 0
        for _ in range(iters):
            random.shuffle(deck)
            idx = 0
            opp_cards = []
            for _ in range(n_opp):
                opp_cards.append(deck[idx:idx+2])
                idx += 2
            need = 5 - len(bd)
            full_board = bd + deck[idx:idx+need]
            my_score = eval7.evaluate(my + full_board)
            best_opp = max(eval7.evaluate(oc + full_board) for oc in opp_cards)
            if my_score > best_opp: wins += 1
            elif my_score == best_opp: ties += 1
            n_done += 1
        return (wins + 0.5 * ties) / max(n_done, 1)
    except Exception:
        return 0.5


def hand_strength(hole, board):
    """0=nothing, 1=pair, 2=top pair, 3=two pair, 4=set+"""
    if not board:
        return 1 if hole[0][0] == hole[1][0] else 0
    h_ranks = [c[0] for c in hole]
    b_ranks = [c[0] for c in board]
    if h_ranks[0] == h_ranks[1] and h_ranks[0] in b_ranks: return 4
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


def is_scare_card(board):
    """Last card landed: ace, king, completes flush, completes straight."""
    if not board or len(board) < 4: return False
    last = board[-1]
    if last[0] in ("A", "K"): return True
    suits = [c[1] for c in board]
    if max(suits.count(s) for s in set(suits)) >= 3: return True
    return False


# Lightweight opponent tracker
class _Tracker:
    def __init__(self):
        self.stats = defaultdict(lambda: {"hands": set(), "vpip": 0, "pfr": 0, "raises": 0, "calls": 0, "checks": 0, "folds": 0})
        self._last_n = 0

    def update(self, log):
        if len(log) == self._last_n: return
        self._last_n = len(log)
        self.stats.clear()
        for a in log:
            bot = a.get("bot_id")
            if not bot: continue
            s = self.stats[bot]
            s["hands"].add(a.get("hand_num"))
            act = a.get("action")
            if act == "fold": s["folds"] += 1
            elif act == "check": s["checks"] += 1
            elif act == "call": s["calls"] += 1
            elif act in ("raise", "all_in"): s["raises"] += 1

    def classify(self, bot):
        s = self.stats.get(bot)
        if not s or len(s["hands"]) < 8: return "UNKNOWN"
        total = s["raises"] + s["calls"] + s["checks"] + s["folds"]
        if total < 12: return "UNKNOWN"
        aggression = s["raises"] / max(s["raises"] + s["calls"] + s["checks"], 1)
        fold_rate = s["folds"] / max(total, 1)
        if aggression > 0.4 and fold_rate < 0.35: return "LOOSE_AGG"
        if fold_rate > 0.55: return "TIGHT_PASSIVE"
        if aggression > 0.4: return "TIGHT_AGG"
        return "LOOSE_PASSIVE"


_TRACKER = _Tracker()


def decide(state):
    if state.get("type") == "warmup":
        try:
            quick_equity(["As","Kh"], ["7d","Td","2h"], 1, iters=20)
        except Exception: pass
        return {"action": "fold"}

    try:
        t0 = time.perf_counter()
        _TRACKER.update(state.get("match_action_log") or [])

        can_check = state.get("can_check", False)
        owed = state.get("amount_owed", 0)
        my_stack = state.get("your_stack", 10000)
        pot = state.get("pot", 200)
        street = state.get("street", "preflop")
        board = state.get("community_cards", [])
        action_log = state.get("action_log") or []
        n_players = len(state["players"])
        my_seat = state["seat_to_act"]
        hole = state["your_cards"]
        hand = canon(hole)
        position = position_label(my_seat, n_players, action_log)
        n_active = sum(1 for p in state["players"] if not p["is_folded"])
        n_opp = n_active - 1

        raises = sum(1 for a in action_log if a.get("action") in ("raise", "all_in"))

        # Identify last aggressor + class
        last_aggressor_seat = None
        for a in reversed(action_log):
            if a.get("action") in ("raise", "all_in") and a.get("seat") != my_seat:
                last_aggressor_seat = a.get("seat")
                break
        opp_bot_id = None
        if last_aggressor_seat is not None:
            for p in state["players"]:
                if p["seat"] == last_aggressor_seat:
                    opp_bot_id = p["bot_id"]
                    break
        opp_class = _TRACKER.classify(opp_bot_id) if opp_bot_id else "UNKNOWN"

        if street == "preflop":
            open_range = {"UTG": OPEN_UTG, "MP": OPEN_MP, "CO": OPEN_CO,
                          "BTN": OPEN_BTN, "SB": OPEN_SB, "BB": OPEN_BTN}.get(position, OPEN_MP)

            if raises == 0:
                if hand in open_range:
                    target = max(int(2.4 * BIG_BLIND), state.get("min_raise_to", 240))
                    return {"action": "raise", "amount": target}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

            if raises == 1:
                if hand in THREE_BET_VALUE:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    if target >= my_stack: return {"action": "all_in"}
                    return {"action": "raise", "amount": target}
                # 3-bet bluff vs likely-folding opps (this is the "anti-v12" pressure)
                if hand in THREE_BET_BLUFF and opp_class in PRESSURE_TARGETS and random.random() < 0.35:
                    target = max(int(state.get("current_bet", 200) * 3), state.get("min_raise_to", 600))
                    return {"action": "raise", "amount": target}
                if hand in CALL_3BET and owed < 0.20 * my_stack:
                    return {"action": "call"}
                if can_check: return {"action": "check"}
                return {"action": "fold"}

            if raises >= 2:
                if hand in {"AA","KK","AKs"}: return {"action": "all_in"}
                if hand in {"QQ","JJ","AKo"} and owed < 0.4 * my_stack:
                    return {"action": "call"}
                return {"action": "fold"}

            if can_check: return {"action": "check"}
            return {"action": "fold"}

        # Postflop
        strength = hand_strength(hole, board)
        deadline = t0 + TIME_BUDGET
        if time.perf_counter() < deadline - 0.05:
            equity = quick_equity(hole, board, n_opp=max(n_opp, 1), iters=80)
        else:
            equity = 0.4

        we_pfa = False
        last_pf_raiser = None
        in_pf = True
        for a in action_log:
            if a.get("action") == "deal_community":
                in_pf = False
            if in_pf and a.get("action") in ("raise", "all_in"):
                last_pf_raiser = a.get("seat")
        we_pfa = last_pf_raiser == my_seat

        # FACING A BET
        if not can_check:
            pot_odds = owed / max(pot + owed, 1)

            # Discipline: hard fold no-pair to large bets (v12-style)
            if street == "river" and strength == 0 and (owed / max(pot, 1)) > 0.15:
                return {"action": "fold"}

            # Value: raise strong hands
            if equity > 0.82:
                if street == "river" and equity > 0.88:
                    return {"action": "all_in"}
                target = int(pot * 0.75) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}

            # Call if equity + pot odds reasonable
            if equity > pot_odds + 0.05:
                # Multiway discipline
                if n_opp >= 2 and owed > 0.3 * my_stack and equity < 0.80:
                    return {"action": "fold"}
                if owed >= my_stack: return {"action": "all_in"}
                return {"action": "call"}
            return {"action": "fold"}

        # WE CAN CHECK — apply MIRROR PRESSURE here
        # 1. C-bet wider as PFA HU on dry boards vs pressure_targets
        if street == "flop" and we_pfa and n_opp == 1:
            b_ranks = [c[0] for c in board]
            high_cards = sum(1 for r in b_ranks if RANK_INDEX[r] >= RANK_INDEX["T"])
            is_dry = high_cards <= 1 and len(set(c[1] for c in board)) >= 2
            cbet_freq = 0.75 if (opp_class in PRESSURE_TARGETS and is_dry) else 0.55
            if strength >= 2 or random.random() < cbet_freq:
                size = 0.33 if is_dry else 0.60
                target = int(pot * size) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}
            return {"action": "check"}

        # 2. Turn pressure: barrel scare cards vs pressure targets
        if street == "turn" and we_pfa and n_opp == 1 and opp_class in PRESSURE_TARGETS:
            if is_scare_card(board) and random.random() < 0.55:
                target = int(pot * 0.55) + state.get("current_bet", 0)
                return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}

        # 3. Value bet thin
        if strength >= 2:
            size = 0.66 if strength == 2 else 0.75
            target = int(pot * size) + state.get("current_bet", 0)
            return {"action": "raise", "amount": max(target, state.get("min_raise_to", 100))}

        return {"action": "check"}
    except Exception:
        if state.get("can_check"): return {"action": "check"}
        return {"action": "fold"}
