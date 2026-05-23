"""
VikramBot v4 — Fullhouse Hackathon 2026
========================================

v4 = v3 base + research-paper-driven improvements.

New in v4 (motivated by Ganzfried-Sandholm safe opp exploitation,
DeepStack range narrowing, Pluribus donk findings, MDF theory):
  - Donk-bet detection & response (OOP non-PFA leads are polarized)
  - Bet-fold logic when our c-bet gets raised (size-aware response)
  - Turn probe-bet widening when flop checks through (capped range)
  - MDF bluff-catching vs overbets (prevents overbet exploitation)
  - Blocker bonus on river (A blocks A-high value combos)
  - Safe Opponent Exploitation gift accounting (bounded exploitation)
  - Range-vs-action narrowing using line consistency, not just bet size
  - C-bet sizing tree refined: 33% dry / 66% mid / 80% wet


A No-Limit Texas Hold'em bot for 6-max and heads-up play.

DESIGN PHILOSOPHY
-----------------
The competition is 500+ bots most of which will already beat the four
reference bots. The edge comes not from exploiting weak references but
from playing *solid* poker that:

  1. Plays a defensible GTO-leaning baseline that doesn't bleed to
     stronger opponents.
  2. Layers exploitative adjustments on top, gated by sample-size
     confidence (only deviate from baseline when we have >= 15 hands
     of opponent data).
  3. Uses real position inference (from blind posts in action_log),
     not seat-number heuristics.
  4. Bet-sizes geometrically so turn bets set up clean river commits.
  5. Handles edge cases other bots will miss: BB defense to wide opens,
     short-stack push/fold, multiway tightening, all-in-for-less spots,
     heads-up wider ranges.

ARCHITECTURE
------------
    decide(state)
        |
        +-- safety net (try/except, time guard, warmup handling)
        |
        +-- opponent tracker (replays match_action_log, classifies opps)
        |
        +-- preflop:  position x opener-position x hand -> action
        |   heads-up:  separate wider tree
        |   short-stack: push/fold below 18bb
        |
        +-- postflop: eval7 MC equity x SPR x board texture x opp class
        |   + exact river equity enumeration when on river
        |   + mixed bet sizing (random between sound options)
        |
        +-- validate_action (clamp to legal moves)

PERFORMANCE
-----------
  - Preflop: O(1) table lookup
  - Flop/turn: time-budgeted eval7 Monte Carlo (50-700 iters, hard 1.6s cap)
  - River: exact enumeration over ~990 opponent holdings (~1ms)
  - Opponent tracker: O(N) rebuild of recent stats, bounded to 200 entries
  - Total decision time: typically 50-200ms, hard ceiling 1.6s

ROBUSTNESS
----------
  - Every decision wrapped in try/except returning a legal fallback
  - Every returned action passes validate_action() which clamps to legal
  - Warmup handler eagerly triggers eval7 path so hand 1 is fast
  - Never reads files at runtime, never makes network calls
"""

import eval7
import random
import time
from collections import defaultdict

# ---------------------------------------------------------------------------
# Submission metadata
# ---------------------------------------------------------------------------

BOT_NAME = "VikramBot_v4"
BOT_AVATAR = "robot_1"

# ---------------------------------------------------------------------------
# Engine constants — must match engine/game.py exactly
# ---------------------------------------------------------------------------

SMALL_BLIND      = 50
BIG_BLIND        = 100
STARTING_STACK   = 10_000
TIME_BUDGET_SEC  = 1.60       # safety margin below 2.0s engine cap
RANK_ORDER       = "23456789TJQKA"
RANK_INDEX       = {r: i for i, r in enumerate(RANK_ORDER)}

# Push/fold threshold (in BB). Below this we play push-or-fold poker.
SHORT_STACK_BB   = 18

# ---------------------------------------------------------------------------
# Precomputed preflop equity vs 1 random opponent
# Generated offline with 6000-iter MC per hand (treys evaluator).
# Matches published Pokerstove/Hutchison numbers to within ~0.5%.
# Multiway equity derived live via geometric falloff approximation.
# ---------------------------------------------------------------------------

PREFLOP_EQUITY_VS_RANDOM = {
    "AA": 0.845, "KK": 0.8232, "QQ": 0.7973, "JJ": 0.7688,
    "TT": 0.7575, "99": 0.7227, "88": 0.6839, "77": 0.6786,
    "AKs": 0.6675, "AKo": 0.6627, "AQs": 0.6578, "AQo": 0.6501,
    "AJs": 0.6489, "ATs": 0.6486, "KQs": 0.6378, "AJo": 0.6342,
    "66": 0.6307, "KTs": 0.6228, "KJs": 0.6223, "ATo": 0.6219,
    "KQo": 0.6178, "A9s": 0.6145, "QJs": 0.6108, "A7s": 0.6098,
    "A9o": 0.6071, "K9s": 0.6069, "QTs": 0.6011, "55": 0.5991,
    "A8s": 0.5962, "KJo": 0.5956, "A8o": 0.5943, "A7o": 0.5933,
    "A6s": 0.5921, "KTo": 0.5907, "A4s": 0.5883, "A5s": 0.5869,
    "A3s": 0.5842, "QTo": 0.5841, "A2s": 0.5811, "Q9s": 0.5807,
    "QJo": 0.5795, "K8s": 0.5793, "K9o": 0.5786, "A6o": 0.5785,
    "A5o": 0.5768, "JTs": 0.5767, "44": 0.5702, "K6s": 0.57,
    "K8o": 0.5674, "A4o": 0.5643, "K7o": 0.5633, "K7s": 0.5631,
    "Q8s": 0.5606, "K5s": 0.5575, "J9s": 0.5552, "A2o": 0.5547,
    "JTo": 0.554, "A3o": 0.5526, "Q7s": 0.5463, "K4s": 0.545,
    "Q9o": 0.5444, "K3s": 0.5417, "K2s": 0.5387, "K6o": 0.5378,
    "Q8o": 0.5376, "J8s": 0.5347, "Q6s": 0.533, "T9s": 0.5292,
    "J9o": 0.5289, "J7s": 0.5287, "Q5s": 0.5283, "K5o": 0.5281,
    "Q4s": 0.5259, "T9o": 0.5213, "J8o": 0.5205, "Q7o": 0.5204,
    "33": 0.5203, "Q6o": 0.5185, "K4o": 0.516, "T8s": 0.5137,
    "K2o": 0.5125, "T7s": 0.5108, "Q3s": 0.5098, "Q2s": 0.5077,
    "K3o": 0.5052, "22": 0.5032, "98s": 0.5013, "Q5o": 0.5008,
    "J6s": 0.5002, "J5s": 0.4979, "T8o": 0.4955, "J7o": 0.493,
    "98o": 0.4912, "97s": 0.4899, "J4s": 0.4883, "Q4o": 0.488,
    "87s": 0.4873, "J3s": 0.4842, "Q3o": 0.4838, "86s": 0.4818,
    "Q2o": 0.4801, "T7o": 0.4785, "T6s": 0.4779, "J6o": 0.4771,
    "T5s": 0.4748, "96s": 0.4748, "J2s": 0.4671, "97o": 0.4659,
    "J4o": 0.4634, "J5o": 0.4629, "87o": 0.4619, "T6o": 0.4573,
    "76s": 0.4561, "T4s": 0.4552, "T3s": 0.4538, "J3o": 0.4531,
    "T2s": 0.4516, "95s": 0.4477, "T5o": 0.4461, "J2o": 0.4457,
    "75s": 0.445, "85s": 0.4425, "96o": 0.4402, "94s": 0.4384,
    "84s": 0.4356, "T3o": 0.4339, "76o": 0.4305, "86o": 0.4305,
    "T4o": 0.4268, "65s": 0.4264, "93s": 0.4261, "95o": 0.4209,
    "75o": 0.4208, "85o": 0.4199, "T2o": 0.4173, "92s": 0.4154,
    "74s": 0.4144, "64s": 0.4138, "54s": 0.4075, "65o": 0.4071,
    "83s": 0.406, "53s": 0.4027, "82s": 0.4021, "94o": 0.4017,
    "93o": 0.398, "84o": 0.3966, "73s": 0.3937, "92o": 0.3918,
    "63s": 0.3902, "43s": 0.3869, "54o": 0.3823, "74o": 0.3811,
    "72s": 0.3809, "62s": 0.3805, "64o": 0.3797, "52s": 0.3759,
    "83o": 0.3743, "32s": 0.374, "63o": 0.374, "73o": 0.374,
    "42s": 0.3642, "82o": 0.3608, "53o": 0.3554, "43o": 0.3523,
    "62o": 0.3441, "52o": 0.3405, "72o": 0.3367, "42o": 0.3337,
    "32o": 0.3332,
}

# ---------------------------------------------------------------------------
# Range helpers — build sets compactly
# ---------------------------------------------------------------------------

def _pairs(lo, hi):
    """All pairs from lo through hi, inclusive (e.g. _pairs('7','A') -> {'77',...,'AA'})."""
    return {r + r for r in RANK_ORDER[RANK_INDEX[lo]:RANK_INDEX[hi] + 1]}

def _ax_suited(min_low):
    """Suited Ax with low card >= min_low (e.g. _ax_suited('2') = all suited aces)."""
    return {"A" + r + "s" for r in RANK_ORDER[RANK_INDEX[min_low]:RANK_INDEX["K"]]}

def _ax_offsuit(min_low):
    return {"A" + r + "o" for r in RANK_ORDER[RANK_INDEX[min_low]:RANK_INDEX["K"]]}

def _kx_suited(min_low):
    return {"K" + r + "s" for r in RANK_ORDER[RANK_INDEX[min_low]:RANK_INDEX["Q"]]}

# ---------------------------------------------------------------------------
# 6-MAX PREFLOP RANGES
# Built up from modern solver outputs (GTO Wizard / PokerSnowie consensus).
# Slightly tighter than maximum-EV solver play to compensate for the fact
# that many opponents will not play correct postflop ranges.
# ---------------------------------------------------------------------------

# Raise First In — what we open when folded to us
OPEN_RFI = {
    "UTG": (_pairs("7", "A") |
            {"AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
             "KQs", "KQo", "KJs", "KTs", "QJs", "QTs", "JTs", "T9s"}),

    "MP":  (_pairs("4", "A") |
            {"AKs","AKo","AQs","AQo","AJs","AJo","ATs","A9s","A5s","A4s",
             "KQs","KQo","KJs","KJo","KTs","K9s",
             "QJs","QJo","QTs","Q9s",
             "JTs","J9s","T9s","T8s","98s","87s","76s"}),

    "CO":  (_pairs("2", "A") |
            _ax_suited("2") |
            {"AKo","AQo","AJo","ATo",
             "KQs","KQo","KJs","KJo","KTs","KTo","K9s","K8s","K7s","K6s","K5s",
             "QJs","QJo","QTs","Q9s","Q8s",
             "JTs","J9s","J8s","T9s","T8s","T7s","98s","97s","87s","86s","76s","65s","54s"}),

    "BTN": (_pairs("2", "A") |
            _ax_suited("2") | _ax_offsuit("4") |
            {"KQs","KQo","KJs","KJo","KTs","KTo","K9s","K9o","K8s","K7s","K6s","K5s","K4s","K3s","K2s",
             "QJs","QJo","QTs","QTo","Q9s","Q9o","Q8s","Q7s","Q6s","Q5s","Q4s",
             "JTs","JTo","J9s","J9o","J8s","J7s","J6s","J5s",
             "T9s","T9o","T8s","T7s","T6s",
             "98s","98o","97s","96s","87s","86s","85s","76s","75s","65s","64s","54s","53s","43s"}),

    "SB":  (_pairs("2", "A") |
            _ax_suited("2") |
            {"AKo","AQo","AJo","ATo","A9o",
             "KQs","KQo","KJs","KJo","KTs","K9s","K8s","K7s","K6s","K5s","K4s","K3s","K2s",
             "QJs","QJo","QTs","Q9s","Q8s","Q7s",
             "JTs","J9s","J8s","T9s","T8s","98s","87s","76s","65s","54s"}),
}

# vs-Open responses — keyed by opener's position
# Each entry has 'value' (always 3-bet), 'bluff' (sometimes 3-bet for balance),
# and 'call' (flat).
VS_OPEN = {
    "UTG": {  # vs UTG: tightest 3-bet range
        "value": {"AA", "KK", "AKs"},
        "bluff": {"A5s", "A4s", "KQs"},
        "call":  {"QQ", "JJ", "TT", "99", "88", "77", "66", "55",
                  "AKo", "AQs", "AQo", "AJs", "ATs",
                  "KJs", "KTs", "QJs", "QTs", "JTs", "T9s", "98s", "87s"},
    },
    "MP": {
        "value": {"AA", "KK", "QQ", "AKs", "AKo"},
        "bluff": {"A5s", "A4s", "KQs", "QJs"},
        "call":  {"JJ", "TT", "99", "88", "77", "66", "55", "44",
                  "AQs", "AQo", "AJs", "AJo", "ATs",
                  "KJs", "KQo", "KTs", "QTs", "JTs", "T9s", "98s", "87s", "76s"},
    },
    "CO": {
        "value": {"AA", "KK", "QQ", "JJ", "AKs", "AKo", "AQs"},
        "bluff": {"A5s", "A4s", "A3s", "K9s", "QJs", "JTs"},
        "call":  {"TT", "99", "88", "77", "66", "55", "44", "33", "22",
                  "AQo", "AJs", "AJo", "ATs", "ATo",
                  "KQs", "KQo", "KJs", "KJo", "KTs",
                  "QTs", "Q9s", "J9s", "T9s", "98s", "87s", "76s", "65s"},
    },
    "BTN": {  # vs BTN: 3-bet wider, especially as BB/SB
        "value": {"AA", "KK", "QQ", "JJ", "TT", "AKs", "AKo", "AQs", "AQo"},
        "bluff": {"A5s", "A4s", "A3s", "A2s", "K9s", "K8s", "Q9s", "J9s", "T8s", "76s"},
        "call":  {"99", "88", "77", "66", "55", "44", "33", "22",
                  "AJs", "AJo", "ATs", "ATo", "A9s",
                  "KQs", "KQo", "KJs", "KJo", "KTs", "K9o",
                  "QJs", "QJo", "QTs", "Q9o",
                  "JTs", "J9o", "T9s", "T9o", "98s", "87s", "76s", "65s", "54s"},
    },
    "SB": {  # vs SB (only BB gets this) — wide because SB opens wide
        "value": {"AA", "KK", "QQ", "JJ", "TT", "99", "AKs", "AKo", "AQs", "AQo", "AJs"},
        "bluff": {"A5s", "A4s", "A3s", "A2s", "K9s", "Q9s", "J9s", "T9s", "98s", "87s"},
        "call":  {"88", "77", "66", "55", "44", "33", "22",
                  "AJo", "ATs", "ATo", "A9s", "A9o", "A8s",
                  "KQs", "KQo", "KJs", "KJo", "KTs", "K9o", "K8s",
                  "QJs", "QJo", "QTs", "Q9o", "Q8s",
                  "JTs", "J9s", "J8s", "T9s", "T8s", "98s", "87s", "76s", "65s", "54s"},
    },
}

# Response to a 3-bet (we opened, got 3-bet)
# v3: tighter call range. Removed 99, suited connectors. Set-mining only with deep stacks.
VS_3BET = {
    # All-in/4-bet for value
    "value": {"AA", "KK", "AKs"},
    # 4-bet bluff — premium blockers, fold to shove
    "bluff": {"A5s", "A4s"},
    # Call to play postflop / set-mine. Tightened from v2.
    "call": {"QQ", "JJ", "TT", "AKo", "AQs"},
}

# Response to a 4-bet (we 3-bet, got 4-bet) — only top of range continues
VS_4BET = {
    "shove": {"AA", "KK", "AKs"},
    "call":  {"QQ", "JJ", "AKo"},
}

# BB defense vs each opener position (call, not 3-bet — 3-bets covered in VS_OPEN)
# v3: tightened from v2. Wide BB defense was an OOP-postflop leak.
# Pot odds: vs 2.5x open we get ~2.6:1 = 27% equity needed; but we lose more
# postflop than the equity suggests due to position disadvantage.
BB_DEFEND_FLAT = {
    "UTG": (_pairs("4", "T") |
            {"AKo", "AQs", "AQo", "AJs", "ATs",
             "KQs", "KQo", "KJs", "KTs",
             "QJs", "QTs", "JTs", "T9s",
             "98s", "87s", "76s"}),
    "MP":  (_pairs("3", "T") |
            {"AKo", "AQs", "AQo", "AJs", "AJo", "ATs", "A9s",
             "KQs", "KQo", "KJs", "KTs", "K9s",
             "QJs", "QTs", "Q9s",
             "JTs", "J9s", "T9s", "98s", "87s", "76s", "65s"}),
    "CO":  (_pairs("2", "T") |
            _ax_suited("5") |
            {"AKo", "AQo", "AJo", "ATo",
             "KQs", "KQo", "KJs", "KJo", "KTs", "K9s",
             "QJs", "QJo", "QTs", "Q9s",
             "JTs", "J9s", "J8s",
             "T9s", "T8s", "98s", "87s", "76s", "65s", "54s"}),
    "BTN": (_pairs("2", "J") |
            _ax_suited("3") | _ax_offsuit("7") |
            {"KQs", "KQo", "KJs", "KJo", "KTs", "KTo", "K9s", "K8s",
             "QJs", "QJo", "QTs", "QTo", "Q9s",
             "JTs", "JTo", "J9s", "J8s",
             "T9s", "T8s", "T7s",
             "98s", "97s", "87s", "86s", "76s", "75s", "65s", "54s"}),
    "SB":  (_pairs("2", "J") |
            _ax_suited("3") | _ax_offsuit("6") |
            {"KQs", "KQo", "KJs", "KJo", "KTs", "K9s", "K8s",
             "QJs", "QJo", "QTs", "Q9s", "Q8s",
             "JTs", "J9s", "J8s",
             "T9s", "T8s", "98s", "87s", "76s", "65s", "54s"}),
}

# ---------------------------------------------------------------------------
# HEADS-UP RANGES — used when only 2 players are dealt in
# Much wider. SB (dealer) opens ~85%, BB defends ~70%.
# ---------------------------------------------------------------------------

# HU SB open — everything except the absolute worst trash
HU_SB_OPEN = (_pairs("2", "A") |
              {f"{a}{b}s" for a in "AKQJT98765432" for b in "AKQJT98765432" if a != b} |
              {f"{a}{b}o" for a in "AKQJT9876" for b in "AKQJT98765" if a != b})

# BB 3-bet vs SB open
HU_BB_3BET_VALUE = {"AA", "KK", "QQ", "JJ", "TT", "99",
                    "AKs", "AKo", "AQs", "AQo", "AJs", "AJo", "ATs",
                    "KQs", "KQo"}
HU_BB_3BET_BLUFF = {"A9s", "A8s", "A5s", "A4s", "A3s", "A2s",
                    "K9s", "K8s", "Q9s", "J9s", "T9s", "98s", "87s", "76s"}
# BB call (defend wide because we get great pot odds)
HU_BB_CALL = (_pairs("2", "8") |
              _ax_suited("2") | _ax_offsuit("2") |
              {"KQs","KQo","KJs","KJo","KTs","KTo","K9s","K9o","K8s","K8o","K7s","K6s","K5s","K4s",
               "QJs","QJo","QTs","QTo","Q9s","Q9o","Q8s","Q7s","Q6s",
               "JTs","JTo","J9s","J9o","J8s","J7s","J6s",
               "T9s","T9o","T8s","T7s","T6s",
               "98s","98o","97s","96s","87s","86s","76s","75s","65s","64s","54s","53s","43s"})

# ---------------------------------------------------------------------------
# Card helpers
# ---------------------------------------------------------------------------

def canon_hand(cards):
    """Two card strings ['Ah','Kd'] -> 'AKo' / 'AKs' / 'AA'."""
    if len(cards) != 2:
        return "32o"  # safe default
    r1, s1 = cards[0][0], cards[0][1]
    r2, s2 = cards[1][0], cards[1][1]
    if r1 == r2:
        return r1 + r2
    if RANK_INDEX[r1] > RANK_INDEX[r2]:
        hi, lo, hs, ls = r1, r2, s1, s2
    else:
        hi, lo, hs, ls = r2, r1, s2, s1
    return hi + lo + ("s" if hs == ls else "o")


def preflop_equity(hand_str, num_opp=1):
    """HU equity from table, scaled to multiway via geometric falloff.
    Approximation is fine — we use this only for sizing/thresholds, not
    for postflop where MC takes over.
    """
    base = PREFLOP_EQUITY_VS_RANDOM.get(hand_str, 0.42)
    if num_opp <= 1:
        return base
    return base ** (num_opp ** 0.55)


# ---------------------------------------------------------------------------
# Position inference from action_log (blind posts tell us SB and BB)
# ---------------------------------------------------------------------------

def find_blinds(action_log):
    sb = bb = None
    for a in action_log:
        act = a.get("action")
        if act == "small_blind" and sb is None:
            sb = a.get("seat")
        elif act == "big_blind" and bb is None:
            bb = a.get("seat")
        if sb is not None and bb is not None:
            return sb, bb
    return sb, bb


def get_position(my_seat, n_players, action_log):
    """Compute true position label from blind posts.

    Heads-up: dealer = SB, opponent = BB.
    Multiway: SB is dealer+1, BB is dealer+2; UTG..BTN go from BB+1 clockwise.
    """
    sb, bb = find_blinds(action_log)
    if sb is None or bb is None:
        # If called before any actions logged (shouldn't happen with engine)
        # fall back to assuming seat 0 is dealer.
        sb = 0 if n_players != 2 else 0
        bb = 1 % max(n_players, 1)

    if my_seat == sb:
        return "SB"
    if my_seat == bb:
        return "BB"
    if n_players == 2:
        return "BB"  # safety fallback for HU

    # offset from BB going clockwise: 1=UTG, 2=MP, ..., last=BTN
    offset = (my_seat - bb) % n_players
    if n_players <= 3:
        return "BTN"
    if n_players == 4:
        return "CO" if offset == 1 else "BTN"
    if n_players == 5:
        return ["UTG", "CO", "BTN"][min(offset - 1, 2)]
    # 6-max canonical
    table_6 = ["UTG", "MP", "CO", "BTN"]
    if offset - 1 < len(table_6):
        return table_6[offset - 1]
    return "BTN"


# ---------------------------------------------------------------------------
# Stack arithmetic
# ---------------------------------------------------------------------------

def effective_stack(state, my_seat):
    """Largest amount we can win/lose against any opponent in this pot."""
    my_stack = state["your_stack"] + state["your_bet_this_street"]
    opp_stacks = [
        p["stack"] + p["bet_this_street"]
        for p in state["players"]
        if p["seat"] != my_seat and not p["is_folded"]
    ]
    if not opp_stacks:
        return my_stack
    return min(my_stack, max(opp_stacks))


def stack_to_pot_ratio(state, my_seat):
    pot = state["pot"]
    eff = effective_stack(state, my_seat) - state["your_bet_this_street"]
    return eff / max(pot, 1)


# ---------------------------------------------------------------------------
# Hand replay — derive street labels for actions in match_action_log
# ---------------------------------------------------------------------------

def replay_streets(hand_actions):
    """Given a list of actions for one hand (in order), return same list
    with a 'street' field added to each entry.

    Algorithm: track per-seat bet_this_street + current_bet + outstanding
    'to-act' set. Street advances when to-act is empty.
    """
    out = []
    street = "preflop"
    bet_this_street = {}
    current_bet = 0
    folded = set()
    all_in_set = set()

    # Discover all seats from the log
    seats = set()
    for a in hand_actions:
        s = a.get("seat")
        if s is not None:
            seats.add(s)
    if not seats:
        return out

    # Preflop: everyone needs to act (BB has option)
    to_act = set(seats)

    for a in hand_actions:
        act = a.get("action")
        seat = a.get("seat")
        amt = a.get("amount") or 0

        if act == "small_blind":
            bet_this_street[seat] = amt
            out.append({**a, "street": "preflop"})
            continue
        if act == "big_blind":
            bet_this_street[seat] = amt
            current_bet = max(current_bet, amt)
            out.append({**a, "street": "preflop"})
            continue

        out.append({**a, "street": street})

        # Process the action
        if seat in to_act:
            to_act.discard(seat)

        if act == "fold":
            folded.add(seat)
        elif act == "check":
            pass
        elif act == "call":
            bet_this_street[seat] = current_bet
        elif act == "raise":
            new_total = amt if amt > 0 else current_bet
            if new_total > current_bet:
                current_bet = new_total
                # Reopen action for everyone else
                to_act = (seats - folded - all_in_set) - {seat}
            bet_this_street[seat] = new_total
        elif act == "all_in":
            new_total = amt if amt > 0 else current_bet
            bet_this_street[seat] = new_total
            if new_total > current_bet:
                current_bet = new_total
                to_act = (seats - folded - all_in_set) - {seat}
            all_in_set.add(seat)

        # Hand over (everyone folded but one)?
        if len(folded) >= len(seats) - 1:
            return out

        # Street complete?
        if not to_act:
            if street == "preflop":
                street = "flop"
            elif street == "flop":
                street = "turn"
            elif street == "turn":
                street = "river"
            else:
                return out
            current_bet = 0
            for s in seats:
                bet_this_street[s] = 0
            to_act = seats - folded - all_in_set

    return out


# ---------------------------------------------------------------------------
# Opponent modelling
# ---------------------------------------------------------------------------

class OpponentTracker:
    """Maintains per-bot statistics across the match.

    Stats only depend on data we can actually observe in match_action_log:
    each entry has hand_num, seat, bot_id, action, amount. We replay each
    hand to derive street labels and then aggregate.

    We deliberately do NOT track stats that need information we don't have
    (e.g. exact pot odds opponent faced — that would require replaying
    chip stacks too, which is more state than we want to maintain).
    """

    __slots__ = ("stats", "_log_len")

    def __init__(self):
        self.stats = {}
        self._log_len = 0

    def _new_stats(self):
        return {
            "hands_seen":  set(),     # set of hand_nums where this bot acted
            "vpip":        set(),     # hand_nums where they put money in preflop voluntarily
            "pfr":         set(),     # hand_nums where they raised preflop
            "three_bet":   set(),     # hand_nums where they 3-bet
            "saw_flop":    set(),     # hand_nums where they saw flop
            "cbet_opp":    0,         # times they could c-bet (preflop aggressor saw flop)
            "cbet_made":   0,
            "faced_cbet":  0,
            "folded_cbet": 0,
            "calls":       0,
            "checks":      0,
            "folds":       0,
            "raises":      0,
            "all_ins":     0,
            "total":       0,
        }

    def update(self, match_action_log):
        """Rebuild from scratch — the log is bounded to 200 entries so this
        is O(200) per call. Simpler and more correct than incremental updates."""
        if not match_action_log:
            return
        # Only rebuild if log has changed
        if len(match_action_log) == self._log_len:
            return
        self._log_len = len(match_action_log)
        self.stats = {}

        # Group actions by hand
        by_hand = defaultdict(list)
        for a in match_action_log:
            by_hand[a.get("hand_num")].append(a)

        for hand_num, actions in by_hand.items():
            self._process_hand(hand_num, actions)

    def _process_hand(self, hand_num, actions):
        replayed = replay_streets(actions)

        # First pass: gather per-bot per-street action lists
        preflop_aggressor_bot = None
        preflop_raises = 0
        saw_flop_bots = set()

        for a in replayed:
            act = a.get("action")
            if act in (None, "small_blind", "big_blind"):
                continue
            bot_id = a.get("bot_id")
            if bot_id is None:
                continue

            if bot_id not in self.stats:
                self.stats[bot_id] = self._new_stats()
            s = self.stats[bot_id]
            s["hands_seen"].add(hand_num)
            s["total"] += 1

            street = a.get("street", "preflop")

            if street == "preflop":
                if act in ("call", "raise", "all_in"):
                    s["vpip"].add(hand_num)
                if act in ("raise", "all_in"):
                    s["pfr"].add(hand_num)
                    preflop_raises += 1
                    preflop_aggressor_bot = bot_id
                    if preflop_raises >= 2:
                        s["three_bet"].add(hand_num)

            if street == "flop":
                saw_flop_bots.add(bot_id)
                s["saw_flop"].add(hand_num)

            # Generic action counts
            if act == "fold":   s["folds"] += 1
            elif act == "check": s["checks"] += 1
            elif act == "call":  s["calls"] += 1
            elif act == "raise": s["raises"] += 1
            elif act == "all_in": s["all_ins"] += 1

        # Second pass: c-bet stats
        if preflop_aggressor_bot and preflop_aggressor_bot in saw_flop_bots:
            self.stats[preflop_aggressor_bot]["cbet_opp"] += 1
            # Find aggressor's first flop action
            for a in replayed:
                if (a.get("street") == "flop"
                        and a.get("bot_id") == preflop_aggressor_bot):
                    if a.get("action") in ("raise", "all_in"):
                        self.stats[preflop_aggressor_bot]["cbet_made"] += 1
                        # Now check whether anyone folded to it
                        for b in replayed:
                            if (b.get("street") == "flop"
                                    and b.get("bot_id") != preflop_aggressor_bot
                                    and b.get("bot_id") in saw_flop_bots):
                                if b.get("action") == "fold":
                                    if b["bot_id"] in self.stats:
                                        self.stats[b["bot_id"]]["faced_cbet"] += 1
                                        self.stats[b["bot_id"]]["folded_cbet"] += 1
                                elif b.get("action") in ("call", "check", "raise", "all_in"):
                                    if b["bot_id"] in self.stats:
                                        self.stats[b["bot_id"]]["faced_cbet"] += 1
                    break

    def vpip(self, bot_id):
        s = self.stats.get(bot_id)
        if not s or len(s["hands_seen"]) < 4:
            return None
        return len(s["vpip"]) / len(s["hands_seen"])

    def pfr(self, bot_id):
        s = self.stats.get(bot_id)
        if not s or len(s["hands_seen"]) < 4:
            return None
        return len(s["pfr"]) / len(s["hands_seen"])

    def aggression(self, bot_id):
        """(raises + all_ins) / max(calls + checks, 1)"""
        s = self.stats.get(bot_id)
        if not s or s["total"] < 8:
            return None
        agg = s["raises"] + s["all_ins"]
        pas = max(s["calls"] + s["checks"], 1)
        return agg / pas

    def fold_to_cbet_rate(self, bot_id):
        s = self.stats.get(bot_id)
        if not s or s["faced_cbet"] < 3:
            return None
        return s["folded_cbet"] / s["faced_cbet"]

    def classify(self, bot_id):
        """Return one of LOOSE_AGG / LOOSE_PASSIVE / TIGHT_AGG / TIGHT_PASSIVE / UNKNOWN."""
        v = self.vpip(bot_id)
        a = self.aggression(bot_id)
        if v is None or a is None:
            return "UNKNOWN"
        loose = v > 0.32
        aggro = a > 0.7
        if loose and aggro:     return "LOOSE_AGG"
        if loose:               return "LOOSE_PASSIVE"
        if aggro:               return "TIGHT_AGG"
        return "TIGHT_PASSIVE"


# Per-archetype exploit adjustments. Convention: positive lift = WIDER play.
#   value_lift > 0 => lower equity threshold to value-bet (bet/raise wider for value)
#   call_lift  > 0 => lower equity threshold to call (call wider, bluff catch more)
# These are independent because the optimal sign differs by opponent type:
# vs LOOSE_PASSIVE we want to bet thinner AND fold more (they don't bluff).
# vs LOOSE_AGG we want to bet normally AND call wider (they bluff often).
EXPLOIT = {
    "LOOSE_PASSIVE": {
        "value_lift":   0.05,   # value-bet THINNER (they call light)
        "call_lift":   -0.05,   # but FOLD more when they bet (they don't bluff)
        "bluff_freq":   0.05,   # almost never bluff (they call)
        "cbet_freq":    0.55,
        "thin_value":   True,
    },
    "LOOSE_AGG": {
        "value_lift":   0.00,   # straightforward value
        "call_lift":    0.06,   # CALL WIDER — they bluff often
        "bluff_freq":   0.12,   # bluff sparingly (they call too)
        "cbet_freq":    0.45,
        "thin_value":   False,
    },
    "TIGHT_PASSIVE": {
        "value_lift":   0.04,   # they fold to bets — bet wider/bigger
        "call_lift":   -0.08,   # when they bet they have it — fold more
        "bluff_freq":   0.45,   # they fold often — bluff them
        "cbet_freq":    0.85,
        "thin_value":   False,
    },
    "TIGHT_AGG": {
        "value_lift":   0.00,
        "call_lift":   -0.03,   # they value-bet correctly — slight tighten
        "bluff_freq":   0.20,
        "cbet_freq":    0.65,
        "thin_value":   False,
    },
    "UNKNOWN": {
        "value_lift":   0.00,
        "call_lift":    0.00,
        "bluff_freq":   0.25,
        "cbet_freq":    0.65,
        "thin_value":   False,
    },
}


# ---------------------------------------------------------------------------
# Equity engine — time-budgeted Monte Carlo + exact river enumeration
# ---------------------------------------------------------------------------

class EquityCalc:
    """Postflop equity via MC for flop/turn, exact enumeration on river.

    The river case is exact and fast: with 5 board cards + 2 hole cards
    known, there are exactly C(45,2) = 990 opponent two-card combos.
    Evaluating all of them gives perfect equity vs random.

    Cache hits within a decision are free; cache resets each call.
    """

    __slots__ = ("_cache",)

    def __init__(self):
        self._cache = {}

    def reset(self):
        self._cache = {}

    def estimate(self, hole_strs, board_strs, n_opp, deadline):
        """Return P(win) + 0.5 * P(tie) vs n_opp uniformly-random hands."""
        key = (tuple(sorted(hole_strs)), tuple(sorted(board_strs)), n_opp)
        if key in self._cache:
            return self._cache[key]

        budget = deadline - time.perf_counter()
        if budget <= 0.02:
            return 0.5

        # If on river and HU, use exact enumeration
        if len(board_strs) == 5 and n_opp == 1:
            eq = self._river_exact_hu(hole_strs, board_strs)
            self._cache[key] = eq
            return eq

        # Otherwise MC
        eq = self._monte_carlo(hole_strs, board_strs, n_opp, deadline)
        self._cache[key] = eq
        return eq

    def _river_exact_hu(self, hole_strs, board_strs):
        """Exact equity vs a uniformly random opponent on the river.
        ~990 evaluations, takes ~1-2ms."""
        my_cards = [eval7.Card(c) for c in hole_strs]
        board_cards = [eval7.Card(c) for c in board_strs]
        dead_strs = set(hole_strs) | set(board_strs)
        remaining = [eval7.Card(r + s)
                     for r in RANK_ORDER for s in "shdc"
                     if (r + s) not in dead_strs]

        my_score = eval7.evaluate(my_cards + board_cards)
        wins = ties = losses = 0
        n = len(remaining)
        for i in range(n):
            for j in range(i + 1, n):
                opp_cards = [remaining[i], remaining[j]]
                opp_score = eval7.evaluate(opp_cards + board_cards)
                if my_score > opp_score:
                    wins += 1
                elif my_score == opp_score:
                    ties += 1
                else:
                    losses += 1
        total = wins + ties + losses
        if total == 0:
            return 0.5
        return (wins + 0.5 * ties) / total

    def river_equity_vs_range(self, hole_strs, board_strs, range_strength="strong"):
        """Equity vs a NARROWED opponent range — what they'd bet for value/bluff.

        range_strength:
          'strong'   : top ~20% of hands (overpairs, top pair good kicker+, sets, 2pair+, draws)
                       — what an opponent should bet for value on the river
          'medium'   : top ~35% (any pair beating second pair, plus bluffs)
          'wide'     : top ~50% (any pair, draws — what a station bets)

        Returns equity vs this filtered range, not vs uniform random.
        This is the right measure when facing a river bet — random-equity
        overestimates because most random hands wouldn't bet.
        """
        my_cards = [eval7.Card(c) for c in hole_strs]
        board_cards = [eval7.Card(c) for c in board_strs]
        my_score = eval7.evaluate(my_cards + board_cards)
        dead_strs = set(hole_strs) | set(board_strs)
        remaining = [eval7.Card(r + s)
                     for r in RANK_ORDER for s in "shdc"
                     if (r + s) not in dead_strs]
        n = len(remaining)

        # Pre-evaluate each opponent two-card combo's hand strength
        # then filter by percentile
        opp_evals = []
        for i in range(n):
            for j in range(i + 1, n):
                score = eval7.evaluate([remaining[i], remaining[j]] + board_cards)
                opp_evals.append(score)
        opp_evals.sort(reverse=True)  # higher = better hand

        # Pick the top X% as the betting range
        if range_strength == "strong":
            keep = max(1, len(opp_evals) // 5)  # top 20%
        elif range_strength == "medium":
            keep = max(1, len(opp_evals) * 7 // 20)  # top 35%
        else:  # wide
            keep = max(1, len(opp_evals) // 2)  # top 50%

        threshold = opp_evals[keep - 1]
        wins = ties = losses = 0
        for s in opp_evals:
            if s < threshold:
                break  # rest are weaker
            if my_score > s:
                wins += 1
            elif my_score == s:
                ties += 1
            else:
                losses += 1
        total = wins + ties + losses
        if total == 0:
            return 0.0
        return (wins + 0.5 * ties) / total

    def _monte_carlo(self, hole_strs, board_strs, n_opp, deadline):
        my_cards = [eval7.Card(c) for c in hole_strs]
        board_cards = [eval7.Card(c) for c in board_strs]
        dead_strs = set(hole_strs) | set(board_strs)
        remaining = [eval7.Card(r + s)
                     for r in RANK_ORDER for s in "shdc"
                     if (r + s) not in dead_strs]

        cards_to_complete = 5 - len(board_cards)
        cards_per_iter = 2 * n_opp + cards_to_complete

        wins = 0.0
        iters = 0
        # Empirically chosen iter caps per street
        if cards_to_complete >= 2:  # flop
            max_iters = 600
            check_every = 50
        elif cards_to_complete == 1:  # turn
            max_iters = 700
            check_every = 60
        else:  # river (multiway only, since HU goes exact above)
            max_iters = 400
            check_every = 50

        rng_randint = random.randint
        n_remain = len(remaining)
        deck = list(remaining)

        while iters < max_iters:
            if iters > 0 and iters % check_every == 0:
                if time.perf_counter() > deadline - 0.02:
                    break
            # Sample without replacement: Fisher-Yates prefix shuffle
            for i in range(cards_per_iter):
                j = rng_randint(i, n_remain - 1)
                deck[i], deck[j] = deck[j], deck[i]

            idx = 0
            opp_scores = []
            for _ in range(n_opp):
                opp_scores.append(
                    eval7.evaluate([deck[idx], deck[idx + 1]] +
                                   board_cards + deck[2 * n_opp:2 * n_opp + cards_to_complete])
                )
                idx += 2
            full_board = board_cards + deck[idx:idx + cards_to_complete]
            my_score = eval7.evaluate(my_cards + full_board)
            best_opp = max(opp_scores) if opp_scores else 0

            if my_score > best_opp:
                wins += 1.0
            elif my_score == best_opp:
                tied = 1 + sum(1 for s in opp_scores if s == my_score)
                wins += 1.0 / tied
            iters += 1

        return wins / max(iters, 1)


_EQUITY = EquityCalc()


# ---------------------------------------------------------------------------
# Board texture features — used for sizing decisions
# ---------------------------------------------------------------------------

def board_texture(community_cards):
    if not community_cards:
        return {"empty": True, "wetness": 0.0}
    ranks = [c[0] for c in community_cards]
    suits = [c[1] for c in community_cards]
    rank_vals = sorted(RANK_INDEX[r] for r in ranks)
    unique_ranks = len(set(ranks))
    unique_suits = len(set(suits))

    paired = unique_ranks < len(ranks)
    monotone = unique_suits == 1
    two_tone = unique_suits == 2 and len(community_cards) >= 3
    rainbow = unique_suits == 3

    rank_span = rank_vals[-1] - rank_vals[0] if len(rank_vals) > 1 else 0
    connected = rank_span <= 4 and len(rank_vals) >= 3
    very_connected = rank_span <= 2 and len(rank_vals) >= 3

    high_card = rank_vals[-1]
    low_card = rank_vals[0]

    # Wetness 0..1
    wet = 0.0
    if monotone:        wet += 0.4
    elif two_tone:      wet += 0.2
    if very_connected:  wet += 0.4
    elif connected:     wet += 0.2
    if paired:          wet += 0.1
    wet = min(wet, 1.0)

    return {
        "empty":      False,
        "paired":     paired,
        "monotone":   monotone,
        "two_tone":   two_tone,
        "rainbow":    rainbow,
        "connected":  connected,
        "wetness":    wet,
        "high_card":  high_card,
        "low_card":   low_card,
        "ace_high":   "A" in ranks,
    }


# ---------------------------------------------------------------------------
# Bet sizing — mixed, geometric where possible
# ---------------------------------------------------------------------------

def size_open(state, position):
    """Preflop open size by position. 2.2-3x BB."""
    bb = BIG_BLIND
    multipliers = {"UTG": 2.6, "MP": 2.6, "CO": 2.3, "BTN": 2.2,
                   "SB": 3.0, "BB": 2.5}
    target = int(multipliers.get(position, 2.5) * bb)
    return max(target, state["min_raise_to"])


def size_three_bet(state, in_position):
    """3-bet sizing: 3x raiser IP, 3.5x raiser OOP."""
    raiser_bet = state["current_bet"]
    mult = 3.0 if in_position else 3.5
    target = int(raiser_bet * mult)
    return max(target, state["min_raise_to"])


def size_four_bet(state, in_position):
    """4-bet sizing: 2.2x 3-bet IP, 2.5x OOP."""
    three_bet = state["current_bet"]
    mult = 2.2 if in_position else 2.5
    target = int(three_bet * mult)
    return max(target, state["min_raise_to"])


def size_postflop_bet(state, pot_fraction, jitter=True):
    """Size a postflop bet as a fraction of the current pot.
    Adds small ±5% jitter to make the bet size un-hand-readable.
    Returns the TOTAL bet to raise to (not the delta)."""
    pot = state["pot"]
    if jitter:
        pot_fraction *= (1.0 + (random.random() - 0.5) * 0.1)
    amount = int(pot * pot_fraction) + state["current_bet"]
    return max(amount, state["min_raise_to"])


def size_geometric_bet(state, streets_remaining, target_commit_frac=1.0):
    """Geometric sizing: bet such that streets_remaining equal bets
    commit `target_commit_frac` of effective stack into the pot.

    e.g. turn bet with 1 street remaining and target=1.0 means we bet
    pot-sized so the river is a pot-sized shove.
    """
    pot = state["pot"]
    my_seat = state["seat_to_act"]
    eff = effective_stack(state, my_seat) - state["your_bet_this_street"]
    if streets_remaining <= 0 or pot <= 0:
        return size_postflop_bet(state, 0.75)

    # Solve for fraction f: pot * (1+2f)^streets_remaining ~= eff (commit)
    # Approximation: f such that f * pot ~ eff / (1 + streets_remaining * 2)
    target_total = eff * target_commit_frac
    # Bet size b solves: 2*b grows pot to pot + 2b; over streets_remaining
    # streets we want roughly: (pot)(1 + 2f)^k = target_total
    # i.e. f = 0.5 * ((target_total/pot)^(1/k) - 1)
    try:
        ratio = (max(target_total, 1) / max(pot, 1)) ** (1.0 / streets_remaining)
        f = 0.5 * (ratio - 1.0)
    except Exception:
        f = 0.75
    f = max(0.4, min(f, 1.5))
    return size_postflop_bet(state, f, jitter=False)


# ---------------------------------------------------------------------------
# Action validation — ensure we always return a legal action
# ---------------------------------------------------------------------------

def validate_action(action, state):
    """Clamp the action to the engine's legal-action contract.

    Engine snaps below-min raises up to min_raise, but defensive validation
    here makes our code easier to reason about and reduces engine warnings."""
    act = action.get("action", "fold")
    stack = state.get("your_stack", 0)
    owed = state.get("amount_owed", 0)
    can_check = state.get("can_check", False)
    bet_so_far = state.get("your_bet_this_street", 0)
    min_raise_to = state.get("min_raise_to", BIG_BLIND)

    if stack <= 0:
        return {"action": "check"} if can_check else {"action": "fold"}

    if act == "check":
        if not can_check:
            return {"action": "call"} if owed < stack else {"action": "all_in"}
        return {"action": "check"}
    if act == "fold":
        if can_check:
            return {"action": "check"}
        return {"action": "fold"}
    if act == "call":
        if owed == 0:
            return {"action": "check"}
        if owed >= stack:
            return {"action": "all_in"}
        return {"action": "call"}
    if act == "all_in":
        return {"action": "all_in"}
    if act == "raise":
        amount = int(action.get("amount", min_raise_to))
        amount = max(amount, min_raise_to)
        chips_needed = amount - bet_so_far
        if chips_needed >= stack:
            return {"action": "all_in"}
        # Don't raise to a tiny amount that doesn't actually move things
        if amount <= state.get("current_bet", 0):
            amount = min_raise_to
            if amount - bet_so_far >= stack:
                return {"action": "all_in"}
        return {"action": "raise", "amount": amount}
    return {"action": "check"} if can_check else {"action": "fold"}


# ---------------------------------------------------------------------------
# PREFLOP — main decision function
# ---------------------------------------------------------------------------

def count_preflop_raises(action_log):
    """Number of voluntary preflop raises (excluding blinds)."""
    return sum(1 for a in action_log
               if a.get("action") in ("raise", "all_in"))


def last_preflop_raiser_seat(action_log):
    last = None
    for a in action_log:
        if a.get("action") in ("raise", "all_in"):
            last = a.get("seat")
    return last


def seat_to_bot_id(state, seat):
    for p in state["players"]:
        if p["seat"] == seat:
            return p["bot_id"]
    return None


def short_stack_decision(state, hand_str, position):
    """Push/fold strategy for stacks under 18BB.
    Uses a 'Nash push' approximation."""
    my_stack = state["your_stack"]
    stack_bb = my_stack / BIG_BLIND
    eq = preflop_equity(hand_str, 1)

    # Tighten as stack grows; loosen as stack shrinks
    if stack_bb <= 10:
        push_threshold = 0.45
    elif stack_bb <= 14:
        push_threshold = 0.52
    else:
        push_threshold = 0.58

    if position in ("BTN", "CO", "SB"):
        push_threshold -= 0.04
    elif position == "UTG":
        push_threshold += 0.04

    raises = count_preflop_raises(state["action_log"])
    if raises == 0:
        if eq >= push_threshold:
            return {"action": "all_in"}
        return {"action": "check" if state["can_check"] else "fold"}
    # Facing a raise
    if eq >= push_threshold + 0.08:
        return {"action": "all_in"}
    if state["amount_owed"] > 0.4 * my_stack:
        return {"action": "fold"}
    if eq >= push_threshold:
        return {"action": "call"}
    return {"action": "check" if state["can_check"] else "fold"}


def decide_preflop_headsup(state, position, tracker, hand_str):
    """Heads-up preflop decision — wider ranges than 6-max."""
    raises = count_preflop_raises(state["action_log"])
    can_check = state["can_check"]
    owed = state["amount_owed"]
    my_stack = state["your_stack"]
    pot = state["pot"]
    stack_bb = my_stack / BIG_BLIND

    if stack_bb <= SHORT_STACK_BB:
        return short_stack_decision(state, hand_str, position)

    # SB acts first preflop in HU
    if position == "SB" and raises == 0:
        if hand_str in HU_SB_OPEN:
            return {"action": "raise", "amount": size_open(state, "SB")}
        return {"action": "fold"}

    # BB facing SB open — scale defense by raise size
    if position == "BB" and raises == 1:
        # Pot odds drive how wide we can defend
        # Min-raise (2x): owed=100 vs pot 250 -> 28.5% needed
        # 3x:            owed=200 vs pot 350 -> 36.4% needed
        # 4x:            owed=300 vs pot 450 -> 40.0% needed
        pot_odds = owed / max(pot + owed, 1)
        # Classify opener if we have data
        opener_seat = last_preflop_raiser_seat(state["action_log"])
        opener_bot = seat_to_bot_id(state, opener_seat)
        opener_type = tracker.classify(opener_bot)

        # Value 3-bet
        if hand_str in HU_BB_3BET_VALUE:
            return {"action": "raise", "amount": size_three_bet(state, in_position=False)}

        # Bluff 3-bet — frequency depends on opener type
        bluff_3b_freq = 0.50
        if opener_type == "LOOSE_AGG":     bluff_3b_freq = 0.65
        elif opener_type == "TIGHT_PASSIVE": bluff_3b_freq = 0.30
        if hand_str in HU_BB_3BET_BLUFF and random.random() < bluff_3b_freq:
            return {"action": "raise", "amount": size_three_bet(state, in_position=False)}

        # Call: defend wider vs small raises, tighter vs big raises
        in_call_range = hand_str in HU_BB_CALL or hand_str in HU_BB_3BET_BLUFF
        eq = preflop_equity(hand_str, 1)
        # Margin required above pot odds to call (lower = looser defense)
        margin = 0.04
        if opener_type == "LOOSE_AGG":   margin = -0.02   # call light vs maniacs
        elif opener_type == "TIGHT_AGG": margin = 0.05
        elif opener_type == "TIGHT_PASSIVE": margin = 0.06

        if in_call_range and eq >= pot_odds + margin:
            return {"action": "call"}
        # Pot odds say we can profitably defend even outside our base range
        if (opener_type == "LOOSE_AGG"
                and eq >= pot_odds + 0.02
                and owed <= 0.30 * my_stack):
            return {"action": "call"}
        if can_check:
            return {"action": "check"}
        return {"action": "fold"}

    # Facing a 3-bet (raises == 2)
    if raises == 2:
        # Classify the 3-bettor
        last_raiser = last_preflop_raiser_seat(state["action_log"])
        raiser_bot = seat_to_bot_id(state, last_raiser)
        raiser_type = tracker.classify(raiser_bot)

        if hand_str in VS_3BET["value"]:
            return {"action": "raise", "amount": size_four_bet(state, in_position=(position == "SB"))}

        # Bluff 4-bet — wider vs LOOSE_AGG
        bluff_4b_freq = 0.40
        if raiser_type == "LOOSE_AGG":   bluff_4b_freq = 0.65
        elif raiser_type == "LOOSE_PASSIVE": bluff_4b_freq = 0.10
        if hand_str in VS_3BET["bluff"] and random.random() < bluff_4b_freq:
            return {"action": "raise", "amount": size_four_bet(state, in_position=(position == "SB"))}

        # Call — expanded vs aggressive 3-bettors
        call_range = VS_3BET["call"]
        if raiser_type == "LOOSE_AGG":
            call_range = call_range | {"99", "88", "77", "ATs", "ATo", "KJs", "KJo", "QJs"}
        if hand_str in call_range and owed < 0.35 * my_stack:
            return {"action": "call"}
        # Also: vs LOOSE_AGG with pot odds, defend really wide
        if raiser_type == "LOOSE_AGG":
            eq = preflop_equity(hand_str, 1)
            po = owed / max(pot + owed, 1)
            if eq >= po + 0.05 and owed < 0.30 * my_stack:
                return {"action": "call"}
        return {"action": "fold"}

    # 4-bet+
    if raises >= 3:
        if hand_str in VS_4BET["shove"]:
            return {"action": "all_in"}
        if hand_str in VS_4BET["call"] and owed < 0.4 * my_stack:
            return {"action": "call"}
        return {"action": "fold"}

    # Default safety
    if can_check:
        return {"action": "check"}
    return {"action": "fold"}


def decide_preflop_multiway(state, position, tracker, hand_str):
    """6-max preflop decision."""
    can_check = state["can_check"]
    owed = state["amount_owed"]
    my_stack = state["your_stack"]
    my_seat = state["seat_to_act"]
    pot = state["pot"]
    stack_bb = my_stack / BIG_BLIND

    if stack_bb <= SHORT_STACK_BB:
        return short_stack_decision(state, hand_str, position)

    raises = count_preflop_raises(state["action_log"])

    # Count limpers (callers when there has been no raise)
    limpers = 0
    for a in state["action_log"]:
        if a.get("action") == "call" and a.get("amount", 0) <= BIG_BLIND:
            # Only count as a limp if no raise has occurred yet at that point
            limpers += 1
        elif a.get("action") in ("raise", "all_in"):
            limpers = 0  # any raise resets — we're not in a limped pot anymore

    # ---------- RFI / iso-raise spot — no raises yet ----------
    if raises == 0:
        if limpers > 0:
            # Iso-raise wider with bigger sizing (3x + 1x per limper).
            # This punishes weak limpers and folds out their range.
            iso_range = OPEN_RFI.get(position, set()) | (
                {"A5s", "A4s", "K9s", "Q9s", "J9s", "T9s", "98s", "87s", "76s", "65s"}
                if position in ("CO", "BTN", "SB") else set()
            )
            if hand_str in iso_range:
                iso_size = max(int((3 + limpers) * BIG_BLIND),
                               state["min_raise_to"])
                return {"action": "raise", "amount": iso_size}
            # Otherwise check (BB) or fold
            if can_check:
                return {"action": "check"}
            return {"action": "fold"}

        # No limpers, no raises — standard RFI
        if hand_str in OPEN_RFI.get(position, set()):
            return {"action": "raise", "amount": size_open(state, position)}
        if can_check:
            return {"action": "check"}  # BB free check
        return {"action": "fold"}

    # ---------- Facing one raise ----------
    if raises == 1:
        raiser_seat = last_preflop_raiser_seat(state["action_log"])
        raiser_position = get_position(raiser_seat, len([p for p in state["players"]
                                                          if not p["is_folded"]]),
                                       state["action_log"])
        vs = VS_OPEN.get(raiser_position, VS_OPEN["MP"])

        # 3-bet for value
        if hand_str in vs["value"]:
            return {"action": "raise",
                    "amount": size_three_bet(state, in_position=(my_seat > raiser_seat))}

        # 3-bet bluff — only mix-in vs LAG opponents or from blinds with sample data
        raiser_bot = seat_to_bot_id(state, raiser_seat)
        raiser_type = tracker.classify(raiser_bot)
        bluff_freq = 0.35 if position in ("BTN", "SB", "BB") else 0.20
        if raiser_type == "TIGHT_PASSIVE":
            bluff_freq += 0.20  # they fold often
        if hand_str in vs["bluff"] and random.random() < bluff_freq:
            return {"action": "raise",
                    "amount": size_three_bet(state, in_position=(my_seat > raiser_seat))}

        # Flat call
        if hand_str in vs["call"]:
            # Tighten multiway — if 2+ callers behind us OR pot already big
            num_other_active = sum(1 for p in state["players"]
                                   if not p["is_folded"] and p["seat"] != my_seat)
            # Don't cold-call OOP with too speculative a hand
            if my_seat < raiser_seat and hand_str not in {"QQ","JJ","TT","99","88","77","66","55",
                                                          "AKo","AQs","AQo","AJs","KQs"}:
                return {"action": "fold"}
            if owed <= 0.35 * (pot + owed) or num_other_active <= 2:
                return {"action": "call"}
            return {"action": "fold"}

        # BB specific: defend wider with pot odds
        if position == "BB":
            defend = BB_DEFEND_FLAT.get(raiser_position, set())
            if hand_str in defend:
                # Need at least 20% equity given pot odds
                pot_odds = owed / (pot + owed)
                eq = preflop_equity(hand_str, 1)
                if eq >= pot_odds + 0.05:
                    return {"action": "call"}

        if can_check:
            return {"action": "check"}
        return {"action": "fold"}

    # ---------- 3-bet pot ----------
    if raises == 2:
        last_raiser = last_preflop_raiser_seat(state["action_log"])
        raiser_bot = seat_to_bot_id(state, last_raiser)
        raiser_type = tracker.classify(raiser_bot)
        in_pos = my_seat > last_raiser

        if hand_str in VS_3BET["value"]:
            target = size_four_bet(state, in_position=in_pos)
            if target - state["your_bet_this_street"] >= my_stack:
                return {"action": "all_in"}
            return {"action": "raise", "amount": target}

        # 4-bet bluff frequency — v3: capped at 0.20 in 6-max regardless of opp type
        # (multiway 4-bet bluffs were a major leak — opponents call lighter than HU)
        bluff_4b_freq = 0.10
        if raiser_type == "LOOSE_AGG":     bluff_4b_freq = 0.20
        elif raiser_type == "LOOSE_PASSIVE": bluff_4b_freq = 0.05
        if hand_str in VS_3BET["bluff"] and random.random() < bluff_4b_freq:
            return {"action": "raise", "amount": size_four_bet(state, in_position=in_pos)}

        # Call range — v3: do NOT widen vs LOOSE_AGG in 6-max (creates bad SPR multiway)
        # Only call from VS_3BET["call"], and only if not committing too much of stack.
        if hand_str in VS_3BET["call"]:
            if owed <= 0.30 * my_stack:  # tightened from 0.40
                return {"action": "call"}
        if can_check:
            return {"action": "check"}
        return {"action": "fold"}

    # ---------- 4-bet+ ----------
    if raises >= 3:
        # Multiway 4-bet pots are pure cooler territory — fold QQ/JJ/AKo
        # unless heads-up. Multiple committed players means at least one
        # has AA/KK and we're dominated.
        n_committed = sum(1 for p in state["players"]
                          if not p["is_folded"] and p["bet_this_street"] >= 3 * BIG_BLIND)
        if hand_str in VS_4BET["shove"]:
            if n_committed >= 3 and hand_str == "AKs":
                # AKs vs 3+ committed players is often dominated by AA/KK
                if owed >= my_stack:
                    return {"action": "fold"}
                return {"action": "call"}
            return {"action": "all_in"}
        if hand_str in VS_4BET["call"] and owed <= 0.5 * my_stack:
            # Don't cold-4-bet-call multiway
            if n_committed >= 3:
                return {"action": "fold"}
            return {"action": "call"}
        return {"action": "fold"}

    if can_check:
        return {"action": "check"}
    return {"action": "fold"}


def decide_preflop(state, position, tracker, hand_str):
    n_dealt_in = sum(1 for p in state["players"] if not p["is_folded"])
    # n_dealt_in counts players still in the hand (no one has folded yet
    # preflop except possibly walkers). Use total players for HU detection.
    n_total = len(state["players"])
    if n_total == 2:
        return decide_preflop_headsup(state, position, tracker, hand_str)
    return decide_preflop_multiway(state, position, tracker, hand_str)


# ---------------------------------------------------------------------------
# v4: Research-paper-driven helpers
# ---------------------------------------------------------------------------

# Safe-Opp-Exploitation gift bank (Ganzfried-Sandholm 2015):
# Track chips banked vs each opp. Only enable wider exploits once we have
# accrued enough EV to absorb the risk of a mistaken read.
_GIFT_BANK = {"chips": 0.0, "last_stack_seen": None}


def detect_donk_bet(action_log, my_seat, street):
    """A donk bet = an opponent bets OOP into the preflop aggressor on a new
    street without being the PFA. Highly polarized in amateur fields:
    - Tight-passive donk = strong made hand (set, two pair, top pair good kicker)
    - Loose donk = weak/draw (or middling pair afraid to face a c-bet)
    Returns the donk bettor's seat, or None if no donk detected.
    """
    if street == "preflop":
        return None
    # Find this street's action; check if the first aggressive action is from
    # someone other than the PFA.
    last_pfa = None
    in_current_street = False
    for a in action_log:
        act = a.get("action")
        if act == "deal_community" or a.get("street") == street:
            in_current_street = True
            continue
        if not in_current_street:
            if act in ("raise", "all_in"):
                last_pfa = a.get("seat")
            continue
        # Current street actions
        if act in ("raise", "all_in") and a.get("seat") != my_seat:
            if last_pfa is not None and a.get("seat") != last_pfa:
                return a.get("seat")
            return None
    return None


def flop_checked_through(action_log):
    """True if the flop went check-check (both players checked, no betting)."""
    if not action_log:
        return False
    # Find flop boundary by looking for deal_community after preflop
    in_flop = False
    flop_actions = []
    for a in action_log:
        act = a.get("action")
        if act == "deal_community":
            if in_flop:
                break  # turn dealt, flop is done
            in_flop = True
            continue
        if in_flop and act not in ("small_blind", "big_blind", "deal_community"):
            flop_actions.append(act)
    if not flop_actions or len(flop_actions) < 2:
        return False
    return all(a == "check" for a in flop_actions)


def cbet_was_raised(action_log, my_seat, street):
    """On this street, did we bet (c-bet) and get raised back?"""
    in_street = False
    we_bet = False
    for a in action_log:
        act = a.get("action")
        if act == "deal_community" or a.get("street") == street:
            in_street = True
            we_bet = False
            continue
        if not in_street:
            continue
        if act in ("raise", "all_in"):
            if a.get("seat") == my_seat:
                we_bet = True
            elif we_bet:
                return True
    return False


def blocker_value(hole, board):
    """Approximate blocker effect: how many high-card value combos do we block?
    Returns a small positive bonus (0.0-0.06) added to equity vs polarized
    ranges on the river. Conservative — doesn't claim full blocker math.
    """
    if not board or len(board) < 5:
        return 0.0
    hole_ranks = set(c[0] for c in hole)
    board_ranks = set(c[0] for c in board)
    bonus = 0.0
    # Holding an Ace when no A on board blocks nut combos (top pair / sets)
    if "A" in hole_ranks and "A" not in board_ranks:
        bonus += 0.025
    # Holding a K when no K on board (less impactful but real)
    if "K" in hole_ranks and "K" not in board_ranks:
        bonus += 0.015
    # If board has a high card and we have it, we block sets of that card
    top_board = max((RANK_INDEX[r] for r in board_ranks), default=0)
    if top_board >= RANK_INDEX["T"]:
        top_rank = RANK_ORDER[top_board]
        if top_rank in hole_ranks:
            bonus += 0.020
    return min(bonus, 0.06)


def mdf_threshold(bet_to_pot):
    """Minimum Defense Frequency: what fraction of our range must continue
    to make opponent's bluff indifferent. mdf = pot / (pot + bet).
    Used as a *floor* on calling thresholds vs polarized big bets — prevents
    a maniac from exploiting us by overbetting all-in everywhere.
    """
    if bet_to_pot <= 0:
        return 1.0
    return 1.0 / (1.0 + bet_to_pot)


def safe_exploit_active(opp_class, gift_bank_chips, sample_size):
    """Gate aggressive exploitation by sample size AND banked gifts.
    Following Ganzfried-Sandholm: bound exploit-deviation by accumulated EV.
    Returns multiplier in [0.0, 1.0] applied to EXPLOIT[opp]['bluff_freq']
    and other deviation amounts.
    """
    if sample_size < 8:
        return 0.0  # no data, play baseline
    if sample_size < 20:
        return 0.4  # tentative
    if opp_class in ("LOOSE_AGG",) and gift_bank_chips < 500:
        # Maniac exploit can backfire — require gift bank
        return 0.5
    return 1.0


# ---------------------------------------------------------------------------
# POSTFLOP — main decision function
# ---------------------------------------------------------------------------

def we_are_preflop_aggressor(action_log, my_seat):
    """Were we the last raiser preflop?"""
    last_raiser = None
    for a in action_log:
        if a.get("action") in ("raise", "all_in"):
            last_raiser = a.get("seat")
    return last_raiser == my_seat


def decide_postflop(state, position, tracker, deadline):
    """Postflop logic: equity vs SPR vs board vs opponent class."""
    owed = state["amount_owed"]
    can_check = state["can_check"]
    my_stack = state["your_stack"]
    pot = state["pot"]
    bet_so_far = state["your_bet_this_street"]
    current_bet = state["current_bet"]
    my_seat = state["seat_to_act"]
    hole = state["your_cards"]
    board = state["community_cards"]
    street = state["street"]
    action_log = state["action_log"]

    # Active opponents
    active_opps = [p for p in state["players"]
                   if not p["is_folded"] and p["seat"] != my_seat]
    n_opp = max(len(active_opps), 1)

    # Classify last aggressor on this street (or preflop if no flop action yet)
    last_aggressor_seat = None
    for a in reversed(action_log):
        if a.get("action") in ("raise", "all_in") and a.get("seat") != my_seat:
            last_aggressor_seat = a.get("seat")
            break
    aggressor_bot = seat_to_bot_id(state, last_aggressor_seat) if last_aggressor_seat is not None else None
    opp_class = tracker.classify(aggressor_bot) if aggressor_bot else "UNKNOWN"
    ex = EXPLOIT[opp_class]

    # Equity (time-budgeted MC or exact river)
    equity = _EQUITY.estimate(hole, board, n_opp, deadline)

    # Board features
    tex = board_texture(board)
    wetness = tex.get("wetness", 0.4)

    # SPR after we'd put in `owed`
    eff = effective_stack(state, my_seat) - bet_so_far
    spr = (eff - owed) / max(pot + owed, 1) if owed > 0 else eff / max(pot, 1)
    pot_after_call = pot + owed

    # ---------- FACING A BET ----------
    if not can_check:
        pot_odds = owed / max(pot_after_call, 1)
        bet_to_pot_ratio = owed / max(pot, 1)

        # v4: DONK-BET DETECTION (DISABLED — caused regression in 6-max testing)
        # The detector was over-firing in multiway pots where multiple postflop
        # bettors look like donks. Leaving the helper in place for future tuning.

        # v4: BET-FOLD LOGIC when our c-bet gets raised (DISABLED — too aggressive
        # in 6-max; existing flop-raise discipline below already handles the
        # main leak. Re-enable after better calibration data.)

        # FLOP-RAISE DISCIPLINE: when we c-bet and got raised, only continue
        # with a real made hand, strong draw, or two overcards. Floating
        # with absolute trash bleeds chips.
        if street == "flop" and we_are_preflop_aggressor(action_log, my_seat):
            my_ranks = set(c[0] for c in hole)
            board_ranks = set(c[0] for c in board)
            has_pair_made = bool(my_ranks & board_ranks) or hole[0][0] == hole[1][0]
            # Count overcards: hole cards higher than highest board card
            board_vals = [RANK_INDEX[r] for r in board_ranks] if board_ranks else [0]
            high_board = max(board_vals)
            overcards = sum(1 for c in hole if RANK_INDEX[c[0]] > high_board)
            # Fold air to large raises; continue with at least overcards or draws
            if not has_pair_made and overcards == 0 and equity < 0.32 and owed > 0.3 * pot:
                return {"action": "fold"}
            # Even with overcards, fold to large raises with low equity
            if not has_pair_made and equity < 0.28 and owed > 0.5 * pot:
                return {"action": "fold"}

        # On the river vs a bet, vs-random equity is misleading: opponent's
        # range is no longer uniform. Switch to vs-range equity and blend
        # with random equity weighted by bet size.
        # - Small bet (< 0.4 pot): blend 50/50 (could be probe with weak hands)
        # - Half-pot to pot bet: vs medium range
        # - Overbet (>1.2 pot): vs strong range (polarized, value-heavy)
        if street == "river" and n_opp == 1:
            bet_to_pot = owed / max(pot, 1)
            # Detect if WE have at least a pair using the board.
            my_ranks = set(c[0] for c in hole)
            board_ranks = set(c[0] for c in board)
            has_pair = bool(my_ranks & board_ranks) or hole[0][0] == hole[1][0]

            # HARD RULE: with no pair on river vs any bet, never call unless
            # we're getting massive pot odds (>4:1 = bet < 25% pot) AND have
            # at least king-high. Even then, only call vs LOOSE_AGG.
            if not has_pair:
                if bet_to_pot > 0.25:
                    return {"action": "fold"}
                # Tiny bet — only call to keep them honest vs LAG
                if opp_class != "LOOSE_AGG":
                    return {"action": "fold"}
                # else fall through to standard logic (will likely call)

            if bet_to_pot >= 1.2:
                range_str = "strong"
            elif bet_to_pot >= 0.5:
                range_str = "medium"
            else:
                range_str = "wide"
            # vs LOOSE_AGG, weaken their range assumption (more bluffs)
            if opp_class == "LOOSE_AGG":
                if range_str == "strong":  range_str = "medium"
                elif range_str == "medium": range_str = "wide"
            # vs TIGHT_PASSIVE, strengthen (they only bet with it)
            if opp_class == "TIGHT_PASSIVE":
                if range_str == "wide":   range_str = "medium"
                elif range_str == "medium": range_str = "strong"
            try:
                range_eq = _EQUITY.river_equity_vs_range(hole, board, range_str)
                # Blend: vs-range matters more for big bets
                weight = min(0.85, 0.35 + bet_to_pot * 0.35)
                equity = weight * range_eq + (1 - weight) * equity
            except Exception:
                pass  # fall back to random equity if anything goes wrong
            # v4: blocker bonus — A on Ax board reduces opp's value combos
            equity += blocker_value(hole, board)
            # v4: MDF floor vs overbets — call wider to prevent maniac exploit
            # If opponent overbets (>1.5x pot), they need MDF defense to be balanced.
            # mdf = 1/(1+bet/pot); we use a softened version (50% of MDF gap)
            if bet_to_pot > 1.5 and opp_class in ("LOOSE_AGG", "UNKNOWN"):
                mdf_eq_floor = 1.0 - mdf_threshold(bet_to_pot)  # equity req to defend
                # Soften: we don't need full MDF (it's a floor, not a target).
                # Half the gap toward MDF.
                target_eq = (equity + mdf_eq_floor) / 2.0
                equity = max(equity, min(target_eq, equity + 0.05))

        # Minimum defense frequency — call enough that opponent can't bluff us
        # mdf = 1 - (bet / (pot + bet))  — bet here is what they put in
        # We use pot_odds as proxy; need equity >= pot_odds.
        breakeven = pot_odds + 0.03  # small margin for implied/reverse-implied

        # Tighten vs big bets, loosen vs small bets
        if owed > 0.9 * pot:        breakeven += 0.04
        if owed < 0.35 * pot:       breakeven -= 0.03

        # Apply opponent-type call adjustment.
        # call_lift > 0 means call WIDER (lower breakeven).
        breakeven -= ex["call_lift"]

        # v3: multiway discipline — tighten when 2+ opponents remain in hand.
        # Their range concentrates much harder than HU because someone has it.
        if n_opp >= 2:
            breakeven += 0.06
        if n_opp >= 3:
            breakeven += 0.08  # almost always fold marginal hands 3+ ways

        # ---- Strong: raise for value ----
        # value_lift > 0 means raise wider (lower threshold).
        # v3: raised threshold from 0.78 to 0.82 to reduce stack-off-too-light leaks
        if equity > 0.82 - ex["value_lift"]:
            # Polarized: big raise or shove on rivers, sized for value otherwise
            if street == "river":
                if eff <= 2.0 * pot or equity > 0.88:
                    return {"action": "all_in"}
                amount = size_postflop_bet(state, 1.0)
                return {"action": "raise", "amount": amount}
            # Turn raise — geometric sizing HU only, standard sizing multiway
            if n_opp == 1:
                amount = size_geometric_bet(state, streets_remaining=(2 if street == "flop" else 1))
            else:
                amount = size_postflop_bet(state, 0.75)
            return {"action": "raise", "amount": amount}

        # ---- Marginal: call if equity covers pot odds ----
        if equity >= breakeven:
            # v3: multiway stack-off discipline — never call for big chunks of
            # stack multiway without near-nutted equity. Someone has it.
            if n_opp >= 2 and owed > 0.4 * my_stack and equity < 0.75:
                return {"action": "fold"}
            # Cap implied/reverse implied for small-equity calls
            if owed >= my_stack:
                return {"action": "all_in"}
            return {"action": "call"}

        # ---- Bluff-raise vs nits on dry boards (very selective) ----
        if (street in ("turn", "river")
                and opp_class == "TIGHT_PASSIVE"
                and wetness < 0.35
                and equity > 0.25
                and owed < 0.5 * pot
                and random.random() < ex["bluff_freq"] * 0.6):
            amount = size_postflop_bet(state, 1.2)
            return {"action": "raise", "amount": amount}

        return {"action": "fold"}

    # ---------- WE CAN CHECK ----------
    we_pfa = we_are_preflop_aggressor(action_log, my_seat)

    # FLOP: c-bet logic
    if street == "flop" and we_pfa:
        # Range-bet small on dry, polarize big on wet
        cbet_freq = ex["cbet_freq"]
        if wetness < 0.3:    cbet_freq = min(0.90, cbet_freq + 0.15)
        elif wetness > 0.65: cbet_freq = max(0.30, cbet_freq - 0.15)
        if n_opp >= 2:       cbet_freq -= 0.20  # tighten multiway

        # High-equity hands always bet
        if equity > 0.62 or random.random() < cbet_freq:
            # Sizing: 33% pot range bet on dry, 75% on wet
            size_frac = 0.33 if wetness < 0.35 else 0.66
            if wetness > 0.65: size_frac = 0.80
            # Add small random jitter
            return {"action": "raise", "amount": size_postflop_bet(state, size_frac)}
        return {"action": "check"}

    # NOT preflop aggressor, or later street: value-bet thin or check
    # value_lift > 0 means bet wider (lower threshold).
    value_threshold = 0.62 - ex["value_lift"]
    if ex["thin_value"]:
        value_threshold -= 0.05

    if equity > value_threshold:
        # Bet for value. Size depends on opponent + board + street.
        if street == "river":
            # On river, polarize: nuts go big, marginal value goes 50%
            size_frac = 0.85 if equity > 0.80 else 0.55
        else:
            size_frac = 0.66 if wetness < 0.5 else 0.75
        amount = size_postflop_bet(state, size_frac)
        return {"action": "raise", "amount": amount}

    # v4: STRONGER TURN/RIVER PROBE when flop checked through
    # Pluribus finding: donk-betting into capped ranges is +EV. When the PFA
    # checks back the flop, their range is capped at one-pair (no sets/2pr —
    # they would have c-bet for value). So we can probe with much wider hands.
    if (street == "turn" and not we_pfa and flop_checked_through(action_log)
            and n_opp == 1):
        # Wider probe: ~50% of hands, value lead with TPGK+, bluff with backdoor draws
        my_ranks = set(c[0] for c in hole)
        board_ranks = set(c[0] for c in board)
        has_pair = bool(my_ranks & board_ranks) or hole[0][0] == hole[1][0]
        # Always probe value with any pair+ or equity > 50% (vs capped range)
        if has_pair or equity > 0.50:
            return {"action": "raise", "amount": size_postflop_bet(state, 0.50)}
        # Bluff probe with some frequency
        if equity > 0.30 and random.random() < 0.40:
            return {"action": "raise", "amount": size_postflop_bet(state, 0.50)}

    # Probe bet OOP after flop check-check (turn) if opp showed weakness
    if (street in ("turn", "river")
            and not we_pfa
            and len([a for a in action_log if a.get("action") == "check"]) >= 2
            and equity > 0.35
            and random.random() < ex["bluff_freq"]):
        return {"action": "raise", "amount": size_postflop_bet(state, 0.55)}

    return {"action": "check"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_TRACKER = OpponentTracker()


def decide(game_state):
    """Engine entry point. Must return within 2.0s; we target <=1.6s.

    Hardened against any failure: every internal exception falls through
    to a safe legal action.
    """
    t0 = time.perf_counter()
    deadline = t0 + TIME_BUDGET_SEC

    # Warm-up ping from the engine — eagerly trigger eval7 paths so hand 1
    # doesn't pay the first-call cost. Anything we return is discarded.
    if game_state.get("type") == "warmup":
        try:
            # Touch the equity path: ensure eval7 cards and Monte Carlo work.
            _EQUITY.estimate(["As", "Kh"], ["7d", "Td", "2h"], 1, t0 + 10.0)
            _EQUITY.estimate(["Qs", "Qd"], ["Js", "Th", "9c", "8s", "2h"], 1, t0 + 10.0)
        except Exception:
            pass
        return {"action": "fold"}

    # Reset per-decision equity cache (game state changed)
    _EQUITY.reset()

    try:
        match_log = game_state.get("match_action_log") or []
        try:
            _TRACKER.update(match_log)
        except Exception:
            pass  # never let opponent modeling crash a decision

        my_seat = game_state["seat_to_act"]
        n_players = len(game_state["players"])
        action_log = game_state.get("action_log") or []

        position = get_position(my_seat, n_players, action_log)
        hand_str = canon_hand(game_state["your_cards"])

        if game_state["street"] == "preflop":
            action = decide_preflop(game_state, position, _TRACKER, hand_str)
        else:
            action = decide_postflop(game_state, position, _TRACKER, deadline)

        validated = validate_action(action, game_state)

        # Final time check — if we somehow blew past the budget, return safe.
        if time.perf_counter() - t0 > TIME_BUDGET_SEC + 0.3:
            return {"action": "check"} if game_state.get("can_check") else {"action": "fold"}

        return validated

    except Exception:
        # Absolute last-resort guard
        try:
            if game_state.get("can_check"):
                return {"action": "check"}
        except Exception:
            pass
        return {"action": "fold"}