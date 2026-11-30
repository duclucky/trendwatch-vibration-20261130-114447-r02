"""Detect persistent departures from a machine's active vibration baseline."""

import json
import os
from bisect import bisect_left
from itertools import groupby
from pathlib import Path
from statistics import median


def active_readings(times, values):
    ordered = sorted(values)
    # Find the strongest eligible split between floor and active values.
    boundary, ratio = 0, 1.45
    for i in range(2, len(ordered) - 2):
        gap = ordered[i] / ordered[i - 1]
        typical_active = ordered[(i + len(ordered)) // 2]
        if gap > ratio and ordered[i - 1] <= typical_active * .40:
            ratio, boundary = gap, i
    if not boundary:
        return times, values, [], 0
    cutoff = ordered[boundary - 1]
    typical_active = ordered[(boundary + len(ordered)) // 2]
    active, restarts = [], []
    low_after_high = False
    end = 0
    for low, group in groupby(values, key=lambda value: value <= cutoff):
        start = end
        end += len(list(group))
        if low and end - start >= 2:
            low_after_high |= start > 0
            if end < len(times):
                restarts.append(times[end])
        else:
            active.extend(range(start, end))
    # A moderate opening level alone does not establish a shutdown.
    if cutoff > typical_active * .25 and not low_after_high:
        return times, values, [], 0
    return [times[i] for i in active], [values[i] for i in active], restarts, cutoff


def daily_points(t, y):
    """Take one median point per observed day."""
    x, a = [], []
    i = 0
    while i < len(t):
        j = bisect_left(t, int(t[i]) + 1, i + 1)
        x.append(median(t[i:j]))
        a.append(median(y[i:j]))
        i = j
    return x, a


def classify(times, values):
    t, y, restarts, floor = active_readings(times, values)
    if len(t) < 15 or t[-1] - t[0] < 14:
        return "insufficient_data", None
    usable = [(day, value) for day, value in zip(t, y) if value > floor]
    if len(usable) < 3:
        return "no_change", None
    x, raw = daily_points(*map(list, zip(*usable)))
    n = len(x)
    if n < 3:
        return "no_change", None
    cadence = median(b - a for a, b in zip(x, x[1:]))
    gap_days = max(4, 4 * cadence)
    a = raw[:]
    for i in range(1, n - 1):
        if max(x[i] - x[i - 1], x[i + 1] - x[i]) <= gap_days:
            a[i] = median(raw[i - 1:i + 2])

    early = bisect_left(x, x[0] + 12)
    early = min(n, max(4, early + 1), max(4, n // 3))
    base = median(a[:early])
    noise = median(abs(raw[i] - base) for i in range(early))
    # Prefer a quieter early window over a transient-biased baseline.
    original_base, original_noise = base, noise
    for i in range(0, min(n // 3 + 2, n - 6), 2):
        block = raw[i:i + 7]
        level = median(block)
        spread = median(abs(value - level) for value in block)
        if (x[i + 6] - x[i] >= 5 and .8 * original_base <= level <= 1.04 * original_base
                and spread * 2.8 < original_noise and level + .04 * original_base < base):
            base, noise = level, spread
    margin = max(.13 * base, 3.4 * noise)
    threshold = base + margin
    runs = []
    i = 0
    while i < n:
        if a[i] <= threshold:
            i += 1
            continue
        start = i
        i += 1
        while i < n and (a[i] > threshold or
                         (i + 1 < n and a[i + 1] > threshold
                          and x[i + 1] - x[i - 1] <= gap_days)):
            i += 1
        if i - start >= 2:
            runs.append((start, i))

    # Count the tail before daily smoothing.
    glitches = set()
    for i in range(1, len(y) - 1):
        low, high = sorted((y[i - 1], y[i + 1]))
        if high <= 1.3 * low and (y[i] < .45 * low or y[i] > 2.2 * high):
            glitches.add(i)
    tail, elevated = len(y), 0
    for i in range(len(y) - 1, -1, -1):
        if i in glitches:
            continue
        if y[i] <= threshold:
            break
        tail = i
        elevated += 1
    short = (0 < tail and 2 <= elevated <= 5
             and t[-1] - (t[tail] + t[tail - 1]) / 2 < 7
             and not any(tail_time >= t[tail - 1] for tail_time in restarts)
             and not any(x[e - 1] < t[tail]
                         and median(a[s:e]) >= .84 * median(y[tail:]) for s, e in runs))

    candidates = []
    for start, end in runs:
        if x[end - 1] - x[start] < max(2, 1.5 * cadence):
            continue
        # Trace the ramp shoulder without crossing a sampling gap.
        left = start
        shoulder = base + max(.035 * base, 1.1 * noise)
        if noise > .055 * base:
            lo = bisect_left(x, x[start] - 15)
            hi = bisect_left(x, x[start] - 3)
            if hi - lo >= 4:
                local = median(a[lo:hi])
                shoulder = max(shoulder, local + .06 * local)
        abrupt = start > 0 and a[start] - a[start - 1] > .55 * margin
        while (left > 0 and x[start] - x[left - 1] <= 12
               and not abrupt
               and x[left] - x[left - 1] <= gap_days
               and a[left - 1] > shoulder):
            left -= 1
        k = bisect_left(t, x[left])
        if not (6 <= k <= len(t) - 7 and t[k - 1] - t[0] >= 10
                and t[-1] - t[k] >= 14):
            continue
        onset = (t[k - 1] + t[k]) / 2
        peak = max(range(start, end), key=a.__getitem__)
        summit = a[peak]
        began_at_restart = any(abs(r - x[left]) <= max(2, cadence) for r in restarts)
        end_level = median(a[max(start, n - max(3, n // 9)):])
        recovered = (x[-1] - x[peak] >= max(5, 2 * cadence)
                     and end_level < base + .46 * (summit - base))
        if began_at_restart:
            # Judge the settled level, not the restart overshoot.
            if end_level <= threshold:
                continue
            recovered = False
        candidates.append((start, end, onset, recovered))

    if len(candidates) > 1:
        # Repeated excursions to the same level are operating regimes.
        levels = [median(a[s:e]) for s, e, _, _ in candidates]
        if max(levels) - min(levels) <= max(margin, .23 * (max(levels) - base)):
            return "no_change", None
    if candidates:
        start, end, onset, recovered = candidates[0]
        if recovered:
            return "spike_recovery", onset
        # Keep an unconfirmed tail out of the plateau's slope estimate.
        stop = end
        if 2 <= len(y) - tail <= 5 and tail and t[-1] - t[tail] < 7:
            prior = y[max(0, tail - 7):tail]
            if prior and median(prior) > threshold:
                stop = max(start + 1, bisect_left(x, t[tail]))
        length = stop - start
        block = max(2, length // 4)
        last = median(a[max(start, stop - block):stop])
        earlier = median(a[max(start, stop - 2 * block):max(start + 1, stop - block)])
        growing = last - earlier > max(.055 * base, 1.35 * noise, .075 * (last - base))
        return ("sustained_rise" if growing else "step_stable"), onset
    return ("insufficient_data" if short else "no_change"), None


def main():
    source, = Path(os.environ.get("MAKEFUN_INPUT_DIR", "/input")).glob("*.in")
    data = json.loads(source.read_text(encoding="utf-8"))
    label, onset = classify(data["timestamps"], data["values"])
    output = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output.mkdir(parents=True, exist_ok=True)
    answer = json.dumps({"label": label, "onset_time": onset}, allow_nan=False)
    (output / source.with_suffix(".out").name).write_text(answer + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
