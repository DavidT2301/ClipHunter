"""Local, bounded highlight scoring from relative audio levels and scene cuts."""
import math
import re
import statistics

MAX_DURATION = 1800
MAX_RESULTS = 8

def metadata(text, key):
    """Parse FFmpeg metadata output, ignoring diagnostics and nonfinite values."""
    timestamp = None
    for line in text.splitlines():
        match = re.search(r"pts_time:([\d.eE+-]+)", line)
        if match:
            try:
                timestamp = float(match.group(1))
            except ValueError:
                timestamp = None
        elif line.startswith(key + "=") and timestamp is not None:
            try:
                value = float(line.split("=", 1)[1])
                if value == -math.inf and key == "lavfi.astats.Overall.RMS_level":
                    value = -100
                if math.isfinite(timestamp) and math.isfinite(value) and timestamp >= 0:
                    yield timestamp, value
            except ValueError:
                pass

def suggest(duration, audio, scenes, length=30):
    """Rank nonoverlapping windows; scores are heuristic, not confidence."""
    if not math.isfinite(duration) or not 0 < duration <= MAX_DURATION:
        raise ValueError("Duración fuera del límite")
    length = min(length, duration)
    levels = [v for _, v in audio if -100 <= v <= 0]
    baseline = statistics.median(levels) if levels else -100
    bins = {}
    for t, level in audio:
        if 0 <= t < duration and -100 <= level <= 0 and level > -45:
            strength = min(1, max(0, (level-baseline-3)/15))
            if strength >= .2:
                bins.setdefault(int(t), [0, 0])[0] = strength
    for t, score in scenes:
        if 0 <= t < duration and .30 <= score <= 1:
            bucket = bins.setdefault(int(t), [0, 0])
            bucket[1] = max(bucket[1], score)
    candidates = []
    for t, (a, v) in bins.items():
        start = round(max(0, min(t-length*.35, duration-length)), 2)
        end = round(min(duration, start+length), 2)
        score = round(100 * min(1, .65*a + .35*v))
        if score < 10:
            continue
        reasons = []
        if a: reasons.append("Pico de audio")
        if v: reasons.append("Cambio de escena")
        candidates.append(dict(start=start, end=end, peak=t, score=score, reasons=reasons))
    chosen = []
    for candidate in sorted(candidates, key=lambda c: (-c["score"], c["start"])):
        if all(candidate["end"] <= c["start"] or candidate["start"] >= c["end"] for c in chosen):
            chosen.append(candidate)
            if len(chosen) >= MAX_RESULTS:
                break
    return chosen
