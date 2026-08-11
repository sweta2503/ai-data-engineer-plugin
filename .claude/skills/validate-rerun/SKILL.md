---
description: Check whether it is safe to rerun a failed pipeline. Use when the user asks "can I rerun?", "is it safe to retry?", or "should I rerun the pipeline?".
---

# Skill: Validate Pipeline Rerun Safety

## Steps

### Step 1 — Check idempotency
Read the pipeline code. Does it DELETE before INSERT, or use INSERT ON CONFLICT? A non-idempotent pipeline that partially loaded data will duplicate rows on rerun.

### Step 2 — Check current data state
```
run_query("SELECT COUNT(*) FROM warehouse_customer_orders WHERE run_date = '<date>'")
```
Were any rows written before the failure? If yes, a rerun needs to handle or clear them.

### Step 3 — Check upstream pipeline status
```
get_latest_job_run("upstream_pipeline_name")
```
If this pipeline depends on another, is the upstream data complete and valid?

### Step 4 — Confirm root cause is resolved
```
get_latest_job_run(pipeline_name)
```
Has the fix been deployed? Check git commits since the failure.

### Step 5 — Verdict

**SAFE** — idempotent, no partial data, upstream clean, fix deployed.
**NOT SAFE** — one or more of the above checks failed. State which.
**SAFE WITH CONDITIONS** — safe if the user takes a specific manual step first (e.g. delete partial rows).

## MCP Tools Used
- `job-telemetry`: get_latest_job_run
- `sql-metadata`: run_query
- `github`: list_commits
