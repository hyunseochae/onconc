"""통계: 부트스트랩 95% 신뢰구간 + 짝지은 부호 뒤집기(permutation) 검정 (scipy 불필요)."""

from __future__ import annotations

import itertools
from typing import Optional

import numpy as np

_RNG = np.random.default_rng(42)


def bootstrap_ci(values: list[float], iters: int = 5000, alpha: float = 0.05) -> tuple[float, float, float]:
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    if arr.size == 0:
        return (float("nan"),) * 3
    if arr.size == 1:
        return float(arr[0]), float(arr[0]), float(arr[0])
    means = _RNG.choice(arr, size=(iters, arr.size), replace=True).mean(axis=1)
    return float(arr.mean()), float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def paired_permutation_p(diffs: list[float], iters: int = 20000) -> Optional[float]:
    """H0: 평균 차이 = 0. n이 작으면 모든 부호 조합(2^n)을 정확히 계산 (양측)."""
    d = np.asarray([x for x in diffs if x is not None], dtype=float)
    n = d.size
    if n < 2 or np.allclose(d, 0):
        return None
    observed = abs(d.mean())
    if n <= 16:
        signs = np.array(list(itertools.product([1, -1], repeat=n)), dtype=float)
    else:
        signs = _RNG.choice([1.0, -1.0], size=(iters, n))
    null = np.abs((signs * d).mean(axis=1))
    return float((null >= observed - 1e-12).mean())


def min_achievable_p(n: int) -> float:
    """짝 n개로 얻을 수 있는 최소 양측 p값 (n=5 → 0.0625)."""
    return 2 / (2**n) if n > 0 else 1.0
