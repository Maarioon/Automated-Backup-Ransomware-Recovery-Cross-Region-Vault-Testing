"""Validate vault lock and retention settings."""
from __future__ import annotations


def validate(lock: dict, min_policy_days: int = 30, max_days: int = 365) -> list[str]:
    errs = []
    if not lock.get("locked"):
        errs.append("vault is not locked; admins could shorten retention")
    if lock.get("min_retention_days", 0) < min_policy_days:
        errs.append(f"min retention {lock.get('min_retention_days', 0)}d is below policy {min_policy_days}d")
    if lock.get("max_retention_days", max_days) > max_days:
        errs.append(f"max retention exceeds {max_days}d (storage cost risk)")
    if lock.get("changeable_for_days", 0) > 0:
        errs.append("lock is still changeable (governance window); set it to compliance mode before relying on it")
    if not lock.get("cross_region_copy"):
        errs.append("no cross-region copy configured")
    return errs
