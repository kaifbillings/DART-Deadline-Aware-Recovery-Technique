"""Scoring uses submitted requests, never drops rejected/late records."""
import numpy as np


def score(records):
    records = list(records)
    ids = [r["request_id"] for r in records]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate request records")
    if any(r["status"] not in ("completed", "rejected", "expired", "failed") for r in records):
        raise ValueError("All requests must have terminal records before scoring")
    completed = [r for r in records if r["status"] == "completed"]
    timely = [r for r in completed if r["completion"] <= r["deadline"]]
    known_labels = all(r.get("label") is not None for r in records)
    count = len(records)
    latency = [(r["completion"] - r["arrival"]) * 1000 for r in completed]
    return {
        "submitted": count, "completed": len(completed),
        "rejected": sum(r["status"] == "rejected" for r in records),
        "expired": sum(r["status"] == "expired" for r in records),
        "failed": sum(r["status"] == "failed" for r in records),
        "deadline_completion_rate": len(timely) / count if count else None,
        "J": sum(r["prediction"] == r["label"] for r in timely) / count if count and known_labels else None,
        "accuracy_among_completed": sum(r["prediction"] == r["label"] for r in completed) / len(completed)
            if completed and known_labels else None,
        "p50_ms": float(np.percentile(latency, 50)) if latency else None,
        "p95_ms": float(np.percentile(latency, 95)) if latency else None,
    }


def paired_interval(a, b, seed=0, resamples=5000):
    """Inputs map independent paired run IDs to scalar scores in one condition."""
    if not a or set(a) != set(b):
        raise ValueError("Nonempty matching paired run IDs required")
    delta = np.array([a[k] - b[k] for k in sorted(a)])
    if len(delta) < 2 or not np.isfinite(delta).all() or resamples < 1:
        raise ValueError("At least two finite paired runs and positive resamples required")
    rng = np.random.default_rng(seed)
    means = rng.choice(delta, (resamples, len(delta)), replace=True).mean(axis=1)
    return {"paired_runs": len(delta), "mean_difference": float(delta.mean()),
            "lower_95": float(np.percentile(means, 2.5)), "upper_95": float(np.percentile(means, 97.5))}
