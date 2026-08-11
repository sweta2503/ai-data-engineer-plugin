---
description: Debug a failed data pipeline. Use when the user says a pipeline failed, errored, or is showing FAILED status — e.g. "the customer_orders pipeline failed last night", "yesterday's ETL didn't complete".
---

# Skill: Debug Failed Data Pipeline

## Steps

### Step 1 — Retrieve the failed job run
Use the `job-telemetry` MCP server.

```
get_latest_job_run(pipeline_name)
```

Extract: `job_run_id`, `status`, `start_time`, `end_time`, `error_message`, `triggered_by`.
If no recent failure is found, tell the user and stop.

---

### Step 2 — Get the full execution logs
```
get_job_logs(job_run_id)
```

Scan for: the exact line where the job failed (ERROR, FATAL, Exception, Traceback), the last successful step before failure, any WARNINGs in the 10 lines before failure.

---

### Step 3 — Check recent deployments
Use the `github` MCP server.

```
list_commits(repo, branch="main", since=<24h before job failure>)
get_commit(repo, commit_sha)
```

Look for changes to: pipeline scripts (.py, .sql), schema/migration files, config files, dependency files.

---

### Step 4 — Investigate the failure point

If the error mentions a column or type:
```
check_type_mismatch(source_table, target_table)
get_table_schema(table_name)
```

If the error mentions a missing table:
```
list_tables()
```

---

### Step 5 — Check observability for patterns
```
get_error_logs(pipeline_name, hours_back=48)
get_pipeline_metrics(pipeline_name)
```

Is this the first failure or recurring? Did the same error occur before this deployment?

---

### Step 6 — Summarize findings

```
PIPELINE FAILURE SUMMARY
─────────────────────────
Pipeline:     {name}
Failed at:    {timestamp}
Duration:     {duration} before failure
Last success: {timestamp}

FAILURE POINT
Step:   {step name}
Error:  {exact error message}

LIKELY CAUSE
{1-2 sentence plain English description}

EVIDENCE
1. {key finding from logs}
2. {key finding from git diff}
3. {key finding from schema}

CONFIDENCE: High / Medium / Low
Reason: {why this confidence level}
```

Then offer to run `/generate-rca` for the formal report, or `/validate-rerun` if the user asks whether it is safe to rerun.

## MCP Tools Used
- `job-telemetry`: get_latest_job_run, list_job_runs, get_job_logs
- `github`: list_commits, get_commit
- `sql-metadata`: check_type_mismatch, get_table_schema, list_tables
- `observability`: get_error_logs, get_pipeline_metrics
