from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import numpy as np

from .serving import ShadowDecisionEngine, ShadowRequest


def run_shadow_load_test(
    engine: ShadowDecisionEngine,
    request: ShadowRequest,
    decisions: int = 10_000,
    workers: int = 1,
) -> dict[str, float | int]:
    if decisions <= 0 or workers <= 0:
        raise ValueError("decisions and workers must be positive")
    started = perf_counter()
    if workers == 1:
        results = [engine.decide(request) for _ in range(decisions)]
    else:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(engine.decide, [request] * decisions))
    elapsed = perf_counter() - started
    latencies = np.array([result.latency_us for result in results], dtype=float)
    return {
        "decisions": decisions,
        "workers": workers,
        "elapsed_seconds": elapsed,
        "throughput_per_second": decisions / max(elapsed, 1e-12),
        "latency_p50_us": float(np.quantile(latencies, 0.50)),
        "latency_p95_us": float(np.quantile(latencies, 0.95)),
        "latency_p99_us": float(np.quantile(latencies, 0.99)),
        "rejection_rate": engine.monitor.rejection_rate,
    }
