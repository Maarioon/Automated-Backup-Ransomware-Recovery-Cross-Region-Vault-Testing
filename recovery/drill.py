"""Restore drill: verify dependencies, then judge achieved restore time."""
from __future__ import annotations

REQUIRED = ["iam_role", "kms_key", "security_group", "app_config", "subnet_group"]


def missing_dependencies(available: dict[str, bool], required: list[str] | None = None) -> list[str]:
    return [d for d in (required or REQUIRED) if not available.get(d)]


def evaluate(available: dict[str, bool], started: float, data_restored: float, service_healthy: float, rto_s: float) -> dict:
    missing = missing_dependencies(available)
    achieved = service_healthy - started
    return {"missing_dependencies": missing, "data_restore_s": data_restored - started, "rto_achieved_s": achieved,
            "passed": not missing and achieved <= rto_s}
