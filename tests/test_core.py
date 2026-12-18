from recovery.detect import MassChangeDetector
from recovery.drill import evaluate, missing_dependencies
from recovery.vaultcheck import validate

GOOD = {"locked": True, "min_retention_days": 35, "max_retention_days": 365, "changeable_for_days": 0, "cross_region_copy": True}


def test_vault_validation():
    assert validate(GOOD) == []
    bad = validate({"locked": False, "min_retention_days": 3, "max_retention_days": 3650, "changeable_for_days": 3})
    assert len(bad) == 5


def test_detector_alerts_on_burst_only():
    d = MassChangeDetector(window_s=60, modify_threshold=50, delete_threshold=20)
    assert not any(d.add(i * 2, "put") for i in range(20))
    out = []
    for i in range(60):
        out = d.add(100 + i * 0.1, "overwrite")
    assert out == ["mass-modification"]
    d2 = MassChangeDetector(delete_threshold=5)
    assert d2.add(1, "delete") == [] and any("mass-deletion" in d2.add(1 + i / 10, "delete") for i in range(10))


def test_drill_reports_missing_dependencies():
    avail = {"iam_role": True, "kms_key": False, "security_group": True, "app_config": True, "subnet_group": True}
    assert missing_dependencies(avail) == ["kms_key"]
    r = evaluate(avail, 0, 600, 900, 1800)
    assert not r["passed"] and r["rto_achieved_s"] == 900
    ok = evaluate({k: True for k in avail}, 0, 600, 900, 1800)
    assert ok["passed"]
    assert not evaluate({k: True for k in avail}, 0, 600, 2400, 1800)["passed"]
