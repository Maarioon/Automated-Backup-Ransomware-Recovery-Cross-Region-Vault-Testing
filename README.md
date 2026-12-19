# Automated Backup, Ransomware Recovery & Cross-Region Vault Testing

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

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

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/Automated-Backup-Ransomware-Recovery-Cross-Region-Vault-Testing.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers vault validation, detector thresholds and drill results.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `recovery/detect.py` | Ransomware-like mass change detection over a stream of object events. |
| `recovery/drill.py` | Restore drill: verify dependencies, then judge achieved restore time. |
| `recovery/vaultcheck.py` | Validate vault lock and retention settings. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/main.tf` | Terraform configuration (8 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (3 test functions) |

## License

MIT
