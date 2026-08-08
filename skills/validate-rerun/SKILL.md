# Skill: Validate Pipeline Rerun Safety

## Trigger
Use this skill when a user asks whether it is safe to rerun a failed pipeline.

Examples:
- "Is it safe to rerun the customer_orders job?"
- "Can I just trigger it again?"
- "What do I need to fix before rerunning?"

Always check all conditions before answering. Never say "yes it's safe" without completing all steps.

---

## Steps

### Step 1 — Get the failure details
```
get_latest_job_run(pipeline_name)
```

Record:
- What step failed
- What error occurred
- Was any data written before the failure?

---

### Step 2 — Check idempotency
Look at the pipeline code:
```
get_file_contents(repo, path="pipeline/{pipeline_name}.py")
```

Check:
- Does it use `INSERT ... ON CONFLICT` or `MERGE` / `UPSERT`? → Safe to rerun
- Does it use plain `INSERT`? → Will create duplicates if partial data was written
- Does it `TRUNCATE` before loading? → Safe if TRUNCATE happened before the failure, dangerous if failure was mid-load
- Does it have a `job_run_id` or `run_date` partition key? → Safe — only overwrites the same partition

---

### Step 3 — Check current data state
```
run_query("SELECT COUNT(*) FROM {target_table} WHERE run_date = '{failure_date}'")
run_query("SELECT MAX(created_at) FROM {target_table}")
```

Determine: was partial data written? If yes, rerunning a non-idempotent pipeline will create duplicates.

---

### Step 4 — Check upstream dependencies
```
run_query("SELECT COUNT(*) FROM {source_table} WHERE event_date = '{failure_date}'")
get_pipeline_metrics(upstream_pipeline_name)
```

Verify: did the upstream source table complete successfully? If upstream is also failed, rerunning this pipeline will produce incomplete results.

---

### Step 5 — Check if root cause is resolved
```
list_commits(repo, since=<failure time>, branch="main")
```

Is there a fix commit after the failure? If not, rerunning will fail for the same reason.

---

### Step 6 — State the verdict clearly

```
RERUN SAFETY ASSESSMENT
────────────────────────
Pipeline:  {name}
Run date:  {date}

VERDICT: {SAFE TO RERUN / NOT SAFE / SAFE WITH CONDITIONS}

REASON
{2 sentences explaining the verdict}

{If NOT SAFE or CONDITIONAL:}
REQUIRED ACTIONS BEFORE RERUN
1. {action}
2. {action}

{If partial data was written:}
DATA CLEANUP REQUIRED
Run this before rerunning:
  DELETE FROM {target_table} WHERE run_date = '{failure_date}';

CHECKLIST
[ ] Root cause resolved (commit merged / config fixed)
[ ] Upstream pipeline completed successfully
[ ] Partial data cleaned up (if needed)
[ ] Downstream consumers notified of delay
```

---

## MCP Tools Used
- `job-telemetry`: `get_latest_job_run`, `get_job_logs`
- `sql-metadata`: `run_query`, `get_table_schema`
- `github`: `get_file_contents`, `list_commits`
- `observability`: `get_pipeline_metrics`
