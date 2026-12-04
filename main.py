#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records per input file and writes a ranked
shortlist (at most 10 ids) of eligible games (visits < 25,000) most likely
to pass 100,000 visits within the next 30 days.

Method (fitted on the 12 public practice snapshots):
  * Base rate r: median of the last 3 nonzero daily counts, each capped
    at 2.5x the median of all nonzero counts. The cap neuters one-day
    spikes, which decay within days and never break out.
  * Growth g: the conservative of two log-growth estimates -- the
    least-squares slope of log(daily+1) on capped counts, and the
    log ratio of the late-half median to the early-half median over
    7 days. A game must grow on both measures; a spike inflates only
    the slope, so taking the minimum kills it.
  * New launches (3 or fewer nonzero days) have no usable trend: a
    flat-or-rising launch gets a moderate default growth, a falling
    one keeps its negative slope.
  * Staying power D: favourites share and session length stretch how
    long growth lasts, D = clamp(5 + 60*(fav-0.02) + 0.5*(sess-10)).
  * 30-day projection: daily rate r*(1+g)^min(t, D), flat after D.
    Margin m = (visits + projected) / 100000. Keep m above the gate,
    rank by m, best first.
  * Week shape, read off the whole snapshot: count the games growing
    strongly on both measures ("strong") and the median late/early
    log-growth. A week with almost no strong growers and a negative
    median is a no-breakout week -> empty list. A week with very
    many strong growers is viral: growth runs faster and longer,
    so the cap, duration and gate all loosen.
"""

import json
import math
import os
import sys
from pathlib import Path

TARGET = 100000.0
MAX_VISITS = 25000
MAX_PICKS = 10
DEFAULT_GROWTH = 0.10


def median(values):
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(vals[mid])
    return (vals[mid - 1] + vals[mid]) / 2.0


def log_slope(days, capped):
    """Least-squares slope of log(count+1) against day index."""
    xs = []
    ys = []
    for i, v in enumerate(days):
        if v > 0:
            xs.append(float(i))
            ys.append(math.log(min(v, capped) + 1.0))
    if len(xs) < 2:
        return 0.0
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def analyse(game):
    """Per-game features; None when the game is not eligible."""
    visits = game.get("visits", 0)
    if not isinstance(visits, (int, float)) or visits >= MAX_VISITS:
        return None
    daily = game.get("daily_visits") or []
    daily = [max(0, int(v)) for v in daily]
    nonzero = [v for v in daily if v > 0]
    if not nonzero:
        return None
    all_med = median(nonzero)
    # Base rate: last 3 nonzero days, spike-capped.
    cap = 2.5 * all_med if all_med > 0 else 0.0
    last3 = [min(v, cap) if cap else float(v) for v in nonzero[-3:]]
    rate = median(last3)
    if rate <= 0:
        return None
    # Growth from the log slope (spike-capped at 3x the median).
    slope = log_slope(daily, 3.0 * all_med if all_med > 0 else 0.0)
    # Growth from the late/early half medians (robust to spikes).
    ratio_g = None
    if len(nonzero) > 7:
        early = median(nonzero[:7])
        late = median(nonzero[7:])
        if early > 0 and late > 0:
            ratio_g = math.log(late / early) / 7.0
    growth = slope if ratio_g is None else min(slope, ratio_g)
    n_nonzero = len(nonzero)
    if n_nonzero <= 3:
        # A new launch: no trend to trust. Flat or rising gets the
        # default; a falling launch keeps its negative slope.
        if growth >= 0:
            growth = max(growth, DEFAULT_GROWTH)
    fav = 0.0
    if visits:
        fav = (game.get("favorites", 0) or 0) / visits
    sess = float(game.get("avg_session_min", 0) or 0)
    return {
        "id": game.get("id"),
        "visits": float(visits),
        "rate": rate,
        "growth": growth,
        "ratio_g": ratio_g,
        "slope": slope,
        "fav": fav,
        "sess": sess,
        "n_nonzero": n_nonzero,
    }


def margin(feat, growth_cap, dur_cap):
    """Projected (visits + next-30-days) / 100000."""
    g = max(-0.02, min(growth_cap, feat["growth"]))
    dur = 5.0 + 60.0 * (feat["fav"] - 0.02) + 0.5 * (feat["sess"] - 10.0)
    dur = max(4.0, min(dur_cap, dur))
    rate = feat["rate"]
    projected = 0.0
    level = rate
    for t in range(1, 31):
        if t <= dur:
            level = rate * ((1.0 + g) ** t)
        projected += level
    return (feat["visits"] + projected) / TARGET


def rank_games(games):
    feats = []
    for game in games:
        feat = analyse(game)
        if feat is not None and isinstance(feat["id"], str):
            feats.append(feat)
    if not feats:
        return []
    # Week shape from the whole snapshot.
    strong = sum(
        1
        for f in feats
        if f["ratio_g"] is not None and f["ratio_g"] > 0.08 and f["slope"] > 0.08
    )
    ratios = [f["ratio_g"] for f in feats if f["ratio_g"] is not None]
    med_ratio = median(ratios) if ratios else 0.0
    if strong <= 10 and med_ratio < -0.015:
        # No-breakout week: almost nothing is really growing.
        return []
    viral = strong >= 40
    if viral:
        growth_cap, dur_cap, gate, launch_gate = 0.25, 20.0, 0.5, 0.5
    elif strong >= 30:
        growth_cap, dur_cap, gate, launch_gate = 0.15, 15.0, 0.55, 2.0
    else:
        growth_cap, dur_cap, gate, launch_gate = 0.15, 15.0, 0.7, 2.0
    scored = []
    for feat in feats:
        m = margin(feat, growth_cap, dur_cap)
        need = launch_gate if feat["n_nonzero"] <= 3 else gate
        if m >= need:
            scored.append((m, feat["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:MAX_PICKS]]


def process_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8-sig") as handle:
        snapshot = json.load(handle)
    games = snapshot.get("games", []) if isinstance(snapshot, dict) else []
    ranked = rank_games(games)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"ranked": ranked}, handle)
        handle.write("\n")


def main(argv):
    input_dir = Path(os.environ.get("MAKEFUN_INPUT_DIR", "/input"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    if len(argv) > 1:
        # Single-file mode: main.py <input> [<output>].
        in_path = Path(argv[1])
        if len(argv) > 2:
            out_path = Path(argv[2])
        else:
            out_path = output_dir / (in_path.stem + ".out")
        process_file(in_path, out_path)
        return 0
    inputs = sorted(input_dir.glob("*.in"))
    for in_path in inputs:
        process_file(in_path, output_dir / (in_path.stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
