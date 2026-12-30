"""Scores for the evaluation. Pure functions, no database."""
import math
import random
from math import comb


def accuracy(labels: list, preds: list) -> float:
    return sum(a == b for a, b in zip(labels, preds)) / len(labels) if labels else math.nan


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95 % interval of a share; sound for small samples."""
    if not total:
        return math.nan, math.nan
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return centre - half, centre + half


NOISE = 0.05   # a difference inside this band is neither better nor worse


def verdict(difference: float, band: float = NOISE) -> int:
    """1 better, -1 worse, 0 no difference: the run-to-run spread is taken as 5 percentage points."""
    return 0 if math.isnan(difference) or abs(difference) <= band else (1 if difference > 0 else -1)


def share(flags: list[bool]) -> dict[str, float]:
    """The share of true flags with its Wilson interval."""
    hits = sum(flags)
    low, high = wilson(hits, len(flags))
    return {'n': len(flags), 'value': hits / len(flags) if flags else math.nan, 'low': low, 'high': high}


def mcnemar(correct_a: list[bool], correct_b: list[bool]) -> float:
    """Exact two-sided p value that two runs are equally good on the same items."""
    only_a = sum(a and not b for a, b in zip(correct_a, correct_b))
    only_b = sum(b and not a for a, b in zip(correct_a, correct_b))
    n = only_a + only_b
    if not n:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_bootstrap(correct_a: list[bool], correct_b: list[bool], rounds: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Accuracy of b minus accuracy of a with a 95 % interval, resampling the same items for both."""
    n = len(correct_a)
    if not n:
        return math.nan, math.nan, math.nan
    diffs = [int(b) - int(a) for a, b in zip(correct_a, correct_b)]
    rng = random.Random(seed)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(rounds))
    return sum(diffs) / n, means[int(0.025 * rounds)], means[int(0.975 * rounds) - 1]


def calibration(confidences: list[float], correct: list[bool], bins: int = 5) -> tuple[float, list[dict]]:
    """Expected calibration error and the table behind it: does 'confidence 0.9' mean right in 9 of 10 cases?"""
    rows, error, n = [], 0.0, len(confidences)
    for i in range(bins):
        low, high = i / bins, (i + 1) / bins
        inside = [(c, ok) for c, ok in zip(confidences, correct) if low <= c < high or (i == bins - 1 and c == 1)]
        if inside:
            mean_conf = sum(c for c, _ in inside) / len(inside)
            hit = sum(ok for _, ok in inside) / len(inside)
            error += len(inside) / n * abs(mean_conf - hit)
            rows.append({'from': low, 'to': high, 'n': len(inside), 'confidence': mean_conf, 'accuracy': hit})
    return (error if n else math.nan), rows


def flip_rate(runs: list[dict]) -> float:
    """Share of items that did not get the same answer in every run."""
    keys = set.intersection(*(set(r) for r in runs)) if runs else set()
    return sum(len({str(r[k]) for r in runs}) > 1 for k in keys) / len(keys) if keys else math.nan


def mean_sd(values: list[float]) -> tuple[float, float]:
    values = [v for v in values if not math.isnan(v)]
    if not values:
        return math.nan, math.nan
    mean = sum(values) / len(values)
    return mean, (sum((v - mean) ** 2 for v in values) / (len(values) - 1)) ** 0.5 if len(values) > 1 else 0.0
