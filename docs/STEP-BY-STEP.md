# Automated Backup, Ransomware Recovery & Cross-Region Vault Testing: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Backups that survive an attacker: locked cross-region vaults, S3 Object Lock, mass-change detection and automated restore drills that check dependencies, not just data.

**The problem it solves.** Backups in the same compromised account, without immutability, or that nobody has restored, fail when needed. Drills regularly discover missing IAM roles, KMS keys and configs, and misconfigured retention either leaves thin windows or surprise bills.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (3 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Automated-Backup-Ransomware-Recovery-Cross-Region-Vault-Testing.git
cd Automated-Backup-Ransomware-Recovery-Cross-Region-Vault-Testing
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `recovery/__init__.py` | Package marker |
| `recovery/detect.py` | Ransomware-like mass change detection over a stream of object events. |
| `recovery/drill.py` | Restore drill: verify dependencies, then judge achieved restore time. |
| `recovery/vaultcheck.py` | Validate vault lock and retention settings. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (8 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (3 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
3 passed, 1 warning in 0.08s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. AWS Backup plans copy recovery points to a vault in another region (ideally another...

**What and why.** AWS Backup plans copy recovery points to a vault in another region (ideally another account); the vault lock enforces minimum retention so even admins cannot shorten it.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_backup_vault` | `primary` | AWS Backup vault |
| `aws_backup_vault` | `dr` | AWS Backup vault |
| `aws_backup_vault_lock_configuration` | `dr` | Vault Lock (immutable, WORM) settings |
| `aws_backup_plan` | `daily` | AWS Backup plan (schedule and retention) |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 1.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 2. S3 uses versioning and Object Lock in compliance mode for the critical bucket.

**What and why.** S3 uses versioning and Object Lock in compliance mode for the critical bucket.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_s3_bucket` | `critical` | S3 bucket |
| `aws_s3_bucket_versioning` | `critical` | Turns on object versioning for a bucket |
| `aws_s3_bucket_object_lock_configuration` | `critical` | Supporting resource; see the file |
| `aws_s3_bucket_public_access_block` | `critical` | Blocks all public access to a bucket |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 2.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 3. A mass-change detector flags ransomware-like behaviour (many modifications/deletions...

**What and why.** A **mass-change detector** flags ransomware-like behaviour (many modifications/deletions in a short window).

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 4. The restore drill verifies the dependencies a restore needs (roles, KMS keys, security...

**What and why.** The **restore drill** verifies the dependencies a restore needs (roles, KMS keys, security groups, config) and measures restore time against the RTO.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 5. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `recovery/detect.py`, `recovery/drill.py`, `recovery/vaultcheck.py`

`recovery/detect.py` explained: Ransomware-like mass change detection over a stream of object events.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `MassChangeDetector` | class | `` | Methods: `add` |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `MassChangeDetector.__init__` (line 8)
  - **Takes** `window_s` (`int`), `modify_threshold` (`int`), `delete_threshold` (`int`)
  - **Calls** `deque`
  - **Updates state** `self.events`
- `MassChangeDetector.add` (line 12)
  - **Takes** `ts` (`float`), `kind` (`str`)
  - **Decides on** `self.events and ts - self.events[0][0] > self.window`; `mods > self.mt`; `dels > self.dt`
  - **Calls** `popleft`
  - **Returns** `alerts`

<details>
<summary><code>recovery/detect.py</code> (23 lines) &mdash; click to read the full file</summary>

```python
"""Ransomware-like mass change detection over a stream of object events."""
from __future__ import annotations

from collections import deque


class MassChangeDetector:
    def __init__(self, window_s: int = 60, modify_threshold: int = 500, delete_threshold: int = 100):
        self.window, self.mt, self.dt = window_s, modify_threshold, delete_threshold
        self.events = deque()

    def add(self, ts: float, kind: str) -> list[str]:
        self.events.append((ts, kind))
        while self.events and ts - self.events[0][0] > self.window:
            self.events.popleft()
        mods = sum(1 for _, k in self.events if k in ("put", "overwrite"))
        dels = sum(1 for _, k in self.events if k == "delete")
        alerts = []
        if mods > self.mt:
            alerts.append("mass-modification")
        if dels > self.dt:
            alerts.append("mass-deletion")
        return alerts
```

</details>

`recovery/drill.py` explained: Restore drill: verify dependencies, then judge achieved restore time.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `missing_dependencies` | def | `(available: dict[str, bool], required: list[str] | None=None) -> list[str]` | see source |
| `evaluate` | def | `(available: dict[str, bool], started: float, data_restored: float, service_healthy: float, rto_s: float) -> di` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `missing_dependencies` (line 7)
  - **Takes** `available` (`dict[str, bool]`), `required` (`list[str] | None`)
  - **Returns** `[d for d in required or REQUIRED if not available.get(d)]`
- `evaluate` (line 11)
  - **Takes** `available` (`dict[str, bool]`), `started` (`float`), `data_restored` (`float`), `service_healthy` (`float`), `rto_s` (`float`)
  - **Calls** `missing_dependencies`
  - **Returns** `{'missing_dependencies': missing, 'data_restore_s': data_restored - st`

<details>
<summary><code>recovery/drill.py</code> (15 lines) &mdash; click to read the full file</summary>

```python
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
```

</details>

`recovery/vaultcheck.py` explained: Validate vault lock and retention settings.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `validate` | def | `(lock: dict, min_policy_days: int=30, max_days: int=365) -> list[str]` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `validate` (line 5)
  - **Takes** `lock` (`dict`), `min_policy_days` (`int`), `max_days` (`int`)
  - **Decides on** `not lock.get('locked')`; `lock.get('min_retention_days', 0) < min_policy_days`; `lock.get('max_retention_days', max_days) > max_days`; `lock.get('changeable_for_days', 0) > 0`
  - **Returns** `errs`

<details>
<summary><code>recovery/vaultcheck.py</code> (17 lines) &mdash; click to read the full file</summary>

```python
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
```

</details>

**Checkpoint 5.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_backup_vault` | `primary` | AWS Backup vault |
| `aws_backup_vault` | `dr` | AWS Backup vault |
| `aws_backup_vault_lock_configuration` | `dr` | Vault Lock (immutable, WORM) settings |
| `aws_backup_plan` | `daily` | AWS Backup plan (schedule and retention) |
| `aws_s3_bucket` | `critical` | S3 bucket |
| `aws_s3_bucket_versioning` | `critical` | Turns on object versioning for a bucket |
| `aws_s3_bucket_object_lock_configuration` | `critical` | Supporting resource; see the file |
| `aws_s3_bucket_public_access_block` | `critical` | Blocks all public access to a bucket |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
# no variables to set
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (76 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

provider "aws" {
  alias  = "dr"
  region = "us-west-2"
}

data "aws_caller_identity" "me" {}

resource "aws_backup_vault" "primary" {
  name = "primary-vault"
}

resource "aws_backup_vault" "dr" {
  provider = aws.dr
  name     = "dr-vault"
}

resource "aws_backup_vault_lock_configuration" "dr" {
  provider            = aws.dr
  backup_vault_name   = aws_backup_vault.dr.name
  min_retention_days  = 35
  max_retention_days  = 365
  changeable_for_days = 3
}

resource "aws_backup_plan" "daily" {
  name = "daily-cross-region"
  rule {
    rule_name         = "daily"
    target_vault_name = aws_backup_vault.primary.name
    schedule          = "cron(0 3 * * ? *)"
    lifecycle {
      delete_after = 35
    }
    copy_action {
      destination_vault_arn = aws_backup_vault.dr.arn
      lifecycle {
        delete_after = 90
      }
    }
  }
}

resource "aws_s3_bucket" "critical" {
  bucket              = "critical-data-${data.aws_caller_identity.me.account_id}"
  object_lock_enabled = true
}

resource "aws_s3_bucket_versioning" "critical" {
  bucket = aws_s3_bucket.critical.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_object_lock_configuration" "critical" {
  bucket = aws_s3_bucket.critical.id
  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = 30
    }
  }
  depends_on = [aws_s3_bucket_versioning.critical]
}

resource "aws_s3_bucket_public_access_block" "critical" {
  bucket                  = aws_s3_bucket.critical.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_vault_validation` | Vault validation. |
| `tests/test_core.py` | `test_detector_alerts_on_burst_only` | Detector alerts on burst only. |
| `tests/test_core.py` | `test_drill_reports_missing_dependencies` | Drill reports missing dependencies. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers vault validation, detector thresholds and drill results.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| Untested restores | Drill checks the full dependency list and records the achieved RTO |
| Vault lock misconfiguration | Validator enforces min retention >= policy minimum and a max that bounds cost |
| Compromised admin | Compliance-mode lock + cross-account copy; detector alarms on mass deletes |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

