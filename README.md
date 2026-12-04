# Undervisited Radar: Rank the Next Roblox Breakout

[![Competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ardanfthllh/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ardanfthllh/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline forecaster that reads one snapshot of game records and writes a
ranked shortlist (at most 10 ids) of the games under 25,000 total visits most
likely to pass 100,000 visits within the next 30 days.

## How it works

- **Base rate, spike-proof:** the median of the last 3 nonzero daily
  counts, each capped at 2.5x the median of all nonzero counts. One-day
  spikes decay within days and never break out, so they must not set the
  rate.
- **Growth, confirmed twice:** the conservative of the log-slope of daily
  counts and the late-half / early-half median ratio. A spike inflates
  only the slope, so taking the minimum kills it.
- **New launches** (3 or fewer nonzero days) get a moderate default growth
  when flat or rising, and keep a negative slope when falling.
- **Staying power:** favourites share and session length stretch how long
  growth lasts: `D = clamp(5 + 60*(fav - 0.02) + 0.5*(sess - 10))`.
- **Projection:** daily rate `r * (1 + g)^min(t, D)` summed over 30 days;
  margin `m = (visits + projected) / 100000`. Keep games above the gate,
  rank by margin, best first.
- **Week shape:** the snapshot itself says what kind of week it is. Very
  few strong growers plus a negative median growth means a no-breakout
  week, so the answer is an empty list. Very many strong growers means a
  viral week, where growth runs faster and longer, so the caps and gate
  loosen.

## Run

```sh
python3 main.py
```

The program reads every `*.in` file from `MAKEFUN_INPUT_DIR` (default
`/input`) and writes the matching `*.out` file to `MAKEFUN_OUTPUT_DIR`
(default `/output`). A single file can be given instead:

```sh
python3 main.py snapshot.in answer.out
```

Python 3.13, standard library only, no network, deterministic.

## Topics

makefun, ai-agents, bounties, growth
