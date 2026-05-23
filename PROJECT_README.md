# Fullhouse Hackathon 2026 — Bot Development

UK's first quantitative poker hackathon. 4-6 player No-Limit Texas Hold'em.
500+ submissions, top 64 qualify by chip EV, live finals at UCL East.

This repo documents the full iterative development of `VikramBot_v12`, the
submission candidate, plus the entire validation infrastructure used to
arrive at it.

## Submission

**`bots/submission_candidate/bot.py`** — currently `VikramBot_v12`
(also at `bots/v12bot/bot.py`).

Backup: `bots/v9bot/bot.py`.

## Final v12 metrics (validated across ~12,000+ matches)

### Qualifier suite (4–6 player chip EV)

| Test | Sample | Avg | Median | Positive | Bust rate |
|---|---|---|---|---|---|
| field_like (4 refs + station) | 300 seeds | **+20,520** | +24,471 | **85%** | **14%** |
| 5-player tables | 900 seeds (3×300) | +13,520 avg | — | — | ~14% |
| 4-player tables | 900 seeds (3×300) | +11,657 avg | — | — | ~14% |
| Random ecology (4/5/6-max mixed) | 1000 seeds | **+8,629** | +8,575 | **71%** | 21% |

### Finals 200-hand HU bracket

| Opponent | Win rate | Avg chips/match |
|---|---|---|
| solverishtagbot | 96/100 | +5,495 |
| smartthreebetbot | 97/100 | +5,183 |
| credibleriverpressurebot | **100/100** | +9,907 |
| mirrorv9lite | 93/100 | +5,282 |

### Anti-v12 isolation (the definitive empirical test)

After designing 7 red-team bots specifically to exploit v12:
- v12 beats `fourmax_pressure_bot` HU **84% (421/500 seeds)** at 400 hands
- v12 beats `V12MirrorPressure` HU **75% (376/500 seeds)** at 400 hands
- No designed counter beats v12 heads-up

The "exploits" seen in some multiplayer scenarios are ecological — other
strong bots competing for the same weak-player chips, not direct exploits
of v12's strategy.

## Development methodology

The pattern that worked:

```
red-team test → identify repeated leak via bust trace →
surgical narrow patch → strict 200+ seed same-seed validation →
keep ONLY if every criterion passes
```

### Iteration history

| Version | Change | Outcome |
|---|---|---|
| v1 | Initial baseline | working baseline |
| v2 | Wider exploits | rejected |
| v3 | v1 discipline + v2 modules | accepted as new baseline |
| v4 | Experimental — bugs | discarded |
| v5 | DBR confidence + hard gates + stack mode | major architectural improvement |
| v6 | **Bug fixes** (tracker freeze, position inference) | **ACCEPTED** |
| v7 | Board taxonomy split | REJECTED — broader patch made things worse |
| v8 | `we_are_preflop_aggressor` helper fix | accepted (neutral, code-correct) |
| v9 | **Opponent-aware c-bet-raise discipline** | **ACCEPTED** |
| v10 | Opp value sizing (raw class) | REJECTED |
| v10b | Opp value sizing (DBR-scaled) | REJECTED |
| v11 | Tighter UTG/MP opens | REJECTED at 200 seeds (noisy 100-seed signal) |
| v12 | **Multiway commitment thresholds + sizing** | **ACCEPTED — current submission** |
| v13A | Multiway delayed-commitment guard | REJECTED |
| v13E | 4-max preflop widening | REJECTED |
| v13FARM | Weak-player farming acceleration | REJECTED (made weak_field WORSE) |

**Three patches survived strict testing: v6, v9, v12.** Each came from
identified bugs or trace-driven leak diagnosis. Six patches failed under
200-seed confirmation — the discipline that "smart-looking" features need
to be empirically proven.

## Bot architecture (v12)

`bots/v12bot/bot.py` (~1900 lines). Single file, no external data.

```
decide(state)
  ├── safety net (try/except, time guard, warmup handling)
  ├── opponent tracker (replays match_action_log, DBR confidence)
  ├── preflop:  position × opener-position × hand → action
  │   ├── heads-up: separate wider tree
  │   └── short-stack: push/fold below 18BB
  ├── postflop: eval7 MC equity × SPR × board × opp class
  │   ├── exact river enumeration (~990 combos, ~1ms)
  │   ├── hard made-hand gates (no-pair never calls river bets >5% pot)
  │   ├── multiway commitment thresholds (v12 patch)
  │   ├── line credibility scoring (multiway + multi-barrel + board-crush)
  │   └── stack-state mode (CRITICAL/RECOVERY/NORMAL/BIG_STACK)
  └── validate_action (clamp to legal moves)
```

### Research backing
- **Counterfactual Regret Minimization** (Zinkevich et al. 2007) — foundational
- **Computing Robust Counter-Strategies** (Johanson et al. 2008) — bounded exploitation
- **Data Biased Robust Counter Strategies** (Johanson & Bowling 2009) — DBR confidence: `Pmax * n / (S + n)`
- **DeepStack** (Moravčík et al. 2017) — range narrowing on river
- **Pluribus** (Brown & Sandholm 2019) — discrete bet sizes, donk-bet validity, no opponent-identity adaptation

## Repository structure

### Core bots
```
bots/submission_candidate/      ← v12, the actual submission
bots/v12bot/                    ← canonical v12
bots/v1bot/ ... bots/v11bot/    ← iteration history (kept for diffing)
bots/v13abot/, v13ebot/, v13farmbot/  ← rejected v13 experiments
bots/v9bot/                     ← backup if v12 has runtime issue
```

### Reference bots (from upstream repo)
```
bots/template/        — pocket pairs + pot odds
bots/aggressor/       — raises constantly
bots/mathematician/   — calls only at 3:1 odds
bots/shark/           — tight position-aware
```

### Adversarial / red-team bots (built for testing)
```
bots/nitbot/                          — premium-only nit
bots/stationbot/                      — calls everything
bots/overbetbot/                      — polarized overbets
bots/threebetbot/                     — wide preflop 3-bets
bots/smallbetbot/                     — tiny-bet harassment
bots/profile_switch_bot/              — classifier poisoning
bots/credible_multiway_pressure_bot/  — selective multiway pressure
bots/smart_short_stack_jam_bot/       — short-stack push tests
bots/fourmax_pressure_bot/            — 4-max exploitation
bots/trap_station_v2/                 — value-extraction limits
bots/solid_tag2/                      — realistic strong-student bot
bots/v12mirrorpressure/               — final mirror anti-v12 test
```

### Test harnesses
```
run_mixed_tests.py            — 5-table mixed ecology
run_v9_v11_confirm.py         — 200-seed same-seed v9 vs v11
run_v9_v12.py                 — v9 vs v12 confidence test (v12 promoted)
run_v12_confidence.py         — full v12 confidence suite (qual + finals)
run_v12_format_audit.py       — 4/5/6-player + random ecology audit
run_anti_v12.py               — 6 red-team bots × 5 table compositions
run_v12_v13a.py               — v12 vs v13A (rejected)
run_v12_v13e.py               — v12 vs v13E (rejected)
run_v12_v13farm.py            — v12 vs v13FARM (rejected)
run_v12_vs_mirror.py          — definitive mirror HU test
run_isolate_fourmax.py        — isolation test (proved fourmax doesn't exploit v12)
trace_v9_v3.py / trace_v12    — bust classification tools (events-based)
```

### Test result data
```
test_results_*.txt        — raw output from every test campaign
v9_bust_seeds.json        — v9 bust seeds for trace analysis
v12_bust_seeds.json       — v12 bust seeds
v12_audit_busts.json      — random ecology bust seeds by table size
anti_v12_data.json        — anti-v12 result aggregate
```

### Permanent backups
```
final_backups/v12_submission_candidate.py
final_backups/v9_backup.py
final_backups/submission_candidate_current.py
```

## Engine credit

The `engine/`, `sandbox/`, `db/`, `tests/`, `demo.py`, `Makefile`, and
reference bots in `bots/template/`, `bots/aggressor/`, `bots/mathematician/`,
`bots/shark/` are from the official **Fullhouse Hackathon** repo at
[uzlez/fullhouse-engine](https://github.com/uzlez/fullhouse-engine) (MIT
licensed). See `LICENSE` and `README.md` for the engine's own documentation.

All other files in this repo (`bots/v*bot/`, `bots/*_pressure_bot/`,
`bots/*_v2/`, `bots/solid_tag2/`, etc., plus the `run_*.py` and
`trace_*.py` test harnesses) are original work for this submission.

## Running locally

```bash
# Install
pip3 install "Cython<3"
pip3 install --no-build-isolation eval7==0.1.7
pip3 install flask numpy scipy treys scikit-learn

# Validate submission
python3 sandbox/validator.py bots/submission_candidate/bot.py

# Single match
python3 sandbox/match.py bots/submission_candidate/bot.py bots/shark/bot.py --hands 400

# 6-bot field_like
python3 sandbox/match.py bots/submission_candidate/bot.py bots/shark/bot.py \
  bots/template/bot.py bots/aggressor/bot.py bots/mathematician/bot.py \
  bots/stationbot/bot.py --hands 400

# Live demo
python3 demo.py
# → http://localhost:5000
```

## Event details

- **Fullhouse Hackathon 2026** — 01-05 June 2026, online + London
- 500+ submissions, top 64 advance to finals
- Sponsors: Quadrature Capital, Jane Street, SIG, QRT, Five Rings, Teza
- Prize pool: £4,000+ + office tours at top quant firms
- Site: [fullhousehackathon.com](https://fullhousehackathon.com)
