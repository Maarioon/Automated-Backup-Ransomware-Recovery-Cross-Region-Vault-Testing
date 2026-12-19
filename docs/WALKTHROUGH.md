# Hands-on walkthrough: backups an attacker cannot delete, and restores you have actually tested

Ransomware attackers do not just encrypt your data; they hunt your backups and delete them. Three defences make backups survive that: **immutability** (backups that cannot be deleted even by an administrator), **separation** (a copy in another region), and **proof** (a restore drill that you have really run and timed). This project provides each as tested code (`recovery/detect.py`, `vaultcheck.py`, `drill.py`) plus the AWS Backup and S3 Object Lock Terraform.

Time: about 90 minutes. Python 3.11+ locally; Terraform 1.6+ and a lab AWS account for the cloud part.

> **Read Step 5 before you run `terraform apply`.** Backup Vault Lock and S3 Object Lock in **compliance mode** can become **irreversible**. Use a throwaway account.

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/Automated-Backup-Ransomware-Recovery-Cross-Region-Vault-Testing.git
cd Automated-Backup-Ransomware-Recovery-Cross-Region-Vault-Testing
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. Spot ransomware-like behaviour (`recovery/detect.py`)

Encryption malware overwrites or deletes huge numbers of objects in a short time. `MassChangeDetector(window_s=60, modify_threshold=500, delete_threshold=100)` keeps a sliding window of recent events (`put`, `overwrite`, `delete`) and returns alerts: `mass-modification` when more than 500 writes land inside the window, `mass-deletion` when more than 100 deletes do. Real runs with small thresholds:

```text
threshold 5 modifications, 7 puts one second apart  -> last three calls: [], ['mass-modification'], ['mass-modification']
threshold 3 deletes, 5 deletes                      -> [], [], [], ['mass-deletion'], ['mass-deletion']
window 10 s, threshold 3, puts at t=0,1,2,3,30,31   -> alert only at t=3; by t=30 the old events have left the window -> []
```

The window is the point: a legitimate nightly batch of 400 writes spread over an hour does not alert, a burst does. Feed it from S3 event notifications or CloudTrail data events, and tune thresholds on a quiet week of real traffic first. On alert: stop the writer's credentials, snapshot, and page.

## Step 3. Validate the vault lock (`recovery/vaultcheck.py`)

`validate(lock, min_policy_days=30, max_days=365)` returns problems with a vault's lock settings:

- the vault is **not locked** (an admin, or an attacker with admin keys, could shorten retention and delete backups),
- minimum retention is below policy,
- maximum retention exceeds the policy (storage cost),
- the lock is **still changeable** (inside its cool-off), so it is not yet a real guarantee,
- **no cross-region copy** exists.

Real outputs:

```text
locked, 35-365 days, no cool-off, cross-region copy   -> []
same but changeable_for_days = 3                      -> ['lock is still changeable (governance window); set it to compliance mode before relying on it']
empty settings {}                                     -> ['vault is not locked; admins could shorten retention',
                                                          'min retention 0d is below policy 30d',
                                                          'no cross-region copy configured']
```

Run this in CI against `aws backup describe-backup-vault` output.

## Step 4. Prove restores work (`recovery/drill.py`)

A backup that cannot be restored is not a backup. A restore needs more than data: the IAM role, KMS key, security group, application config and subnet group must also exist in the recovery region. `evaluate(available, started, data_restored, service_healthy, rto_s)` checks that all five required dependencies exist and that the time from restore start to a healthy service is within the **RTO**. Real runs (data back after 300 s, service healthy after 900 s, RTO 1800 s):

```text
all dependencies present            -> {'missing_dependencies': [], 'data_restore_s': 300, 'rto_achieved_s': 900,  'passed': True}
kms_key missing                     -> {'missing_dependencies': ['kms_key'], ..., 'passed': False}
service healthy only after 4000 s   -> {..., 'rto_achieved_s': 4000, 'passed': False}
```

The missing-dependency case is the classic real failure: the encrypted backup is there, but the key that decrypts it only exists in the region that just burned down. Run a drill at least quarterly and record the result.

## Step 5. The infrastructure (`terraform/main.tf`)

| Resource | What it does |
|---|---|
| Two providers | Primary `us-east-1`, DR `us-west-2` |
| `aws_backup_vault.primary` / `.dr` | A vault in each region |
| `aws_backup_vault_lock_configuration.dr` | Locks the DR vault: min retention **35 days**, max 365, `changeable_for_days = 3` |
| `aws_backup_plan.daily` | Daily 03:00 UTC backup, kept 35 days in the primary vault, **copied to the DR vault** and kept 90 days there |
| `aws_s3_bucket.critical` | Bucket `critical-data-<account id>` with **Object Lock enabled**, versioning on, and a default **COMPLIANCE** retention of 30 days |

**What "compliance" means:** during retention nobody, **not even the account root user**, can delete the protected versions or shorten the retention. That is exactly the point, and also the danger: test data you put in this bucket cannot be removed for 30 days, and after the 3-day `changeable_for_days` cool-off the vault lock itself becomes permanent (the backups it holds can only age out). Use a lab account, expect to pay for the retained data, and do not put anything real in it while experimenting. If you only want to learn the mechanics, set `mode = "GOVERNANCE"` for the bucket and omit the vault lock.

Not in this file: the backup *selection* (which resources the plan backs up). Add an `aws_backup_selection` by tag or ARN or the plan protects nothing.

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -out tfplan      # read it; do not apply in a real account
```

## Step 6. Run a recovery game day

1. Back up a small test resource (an RDS snapshot or an EFS file system).
2. Copy lands in the DR vault (`aws backup list-recovery-points-by-backup-vault --backup-vault-name dr-vault --region us-west-2`).
3. Start timing; restore in the DR region; record `started`, `data_restored`, `service_healthy`.
4. Run `missing_dependencies` first (everything the app needs exists in the DR region); then `evaluate`.
5. File every missing dependency as a ticket; repeat next quarter.

## Exercises

1. Combine `MassChangeDetector` with an automatic response (disable the writing IAM user).
2. Add a rule to `validate` that requires `min_retention_days` less than or equal to the plan's `delete_after`.
3. Add a second copy to a separate **account** (logical air gap): attackers who own the production account cannot reach it.
4. Add `aws_backup_selection` and a restore-testing plan (`aws_backup_restore_testing_plan`).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Cannot delete test objects or vault | Compliance lock working as designed | Wait for retention to end; use governance mode in labs |
| Backups not appearing | No backup selection | Add `aws_backup_selection` |
| Restore fails in DR region | Missing KMS key, role, or subnet group | Use `missing_dependencies` before the drill |
| Object Lock error on bucket creation | Versioning not enabled first | The Terraform orders it with `depends_on` |

## Clean up

In a lab, you may need to wait out retention before everything can be deleted; that is the feature.
