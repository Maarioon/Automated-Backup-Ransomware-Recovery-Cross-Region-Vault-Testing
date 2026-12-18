# Automated Backup, Ransomware Recovery & Cross-Region Vault Testing

Backups that survive an attacker: locked cross-region vaults, S3 Object Lock, mass-change detection and automated restore drills that check dependencies, not just data.

![Architecture](docs/architecture.svg)

## Problem

Backups in the same compromised account, without immutability, or that nobody has restored, fail when needed. Drills regularly discover missing IAM roles, KMS keys and configs, and misconfigured retention either leaves thin windows or surprise bills.

## Architecture

- AWS Backup plans copy recovery points to a vault in another region (ideally another account); the vault lock enforces minimum retention so even admins cannot shorten it.
- S3 uses versioning and Object Lock in compliance mode for the critical bucket.
- A **mass-change detector** flags ransomware-like behaviour (many modifications/deletions in a short window).
- The **restore drill** verifies the dependencies a restore needs (roles, KMS keys, security groups, config) and measures restore time against the RTO.

| Component | Role |
|---|---|
| `recovery/vaultcheck.py` | Validates vault-lock and retention settings |
| `recovery/detect.py` | Mass-modification/deletion detector over object events |
| `recovery/drill.py` | Restore drill: dependency verification and RTO evaluation |
| `terraform/` | Vault with lock, cross-region copy plan, Object Lock bucket |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| Untested restores | Drill checks the full dependency list and records the achieved RTO |
| Vault lock misconfiguration | Validator enforces min retention >= policy minimum and a max that bounds cost |
| Compromised admin | Compliance-mode lock + cross-account copy; detector alarms on mass deletes |

## Getting started

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers vault validation, detector thresholds and drill results.
- `terraform validate`.

## Layout

```
src dirs   recovery
terraform/  infrastructure
tests/      unit tests
```

## License

MIT
