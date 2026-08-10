# Skill: Debug Failed Data Pipeline

## Trigger
Use this skill when a user reports a failed, errored, or stuck data pipeline job.

Examples:
- "The customer_orders pipeline failed last night"
- "Yesterday's ETL job didn't complete"
- "Pipeline {name} is showing status FAILED"

---

## Steps

### Step 1 — Retrieve the failed job run
Use the `job-telemetry` MCP server.

```
get_latest_job_run(pipeline_name)
```

Extract from the result:
- `job_run_id` — needed for all subsequent calls
- `status` — confirm it is FAILED or ERROR
- `start_time` and `end_time` — compute duration
- `error_message` — the raw error text
- `triggered_by` — was this scheduled, manual, or triggered by a deployment?

If no recent failure is found, tell the user and stop.

---

### Step 2 — Get the full execution logs
```
get_job_logs(job_run_id)
```

Scan the logs for:
- The exact line where the job failed (look for ERROR, FATAL, Exception, Traceback)
- The last successful step before failure
- Any WARNING lines in the 10 lines before the failure — these often indicate the real cause

---

### Step 3 — Check recent deployments
Use the `github` MCP server.

```
list_commits(repo, branch="main", since=<24h before job failure>)
```

For each commit in that window:
```
get_commit(repo, commit_sha)
```

Look for changes to:
- Pipeline scripts (`.py`, `.sql`)
- Schema files or migration scripts
- Configuration files (`config.yaml`, `.env`, `settings.py`)
- Dependency files (`requirements.txt`, `pyproject.toml`)

---

### Step 4 — Investigate the failure point
Based on the error message from Step 1, use the `sql-metadata` MCP server to verify:

If the error mentions a column or type:
```
get_table_schema(table_name)
```
Compare source schema vs target schema for the failing column.

If the error mentions a missing table or view:
```
list_tables()
```

If the error mentions a query:
```
explain_query(sql)
```

---

### Step 5 — Check observability for patterns
Use the `observability` MCP server.

```
get_error_logs(pipeline_name, hours_back=48)
```

Determine:
- Is this the first failure or a recurring pattern?
- Did the same error occur before this deployment?
- What was the last successful run?

---

### Step 6 — Summarize findings
Present your findings in this format:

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
2. {key finding from git diff if applicable}
3. {key finding from schema if applicable}

CONFIDENCE: {High / Medium / Low}
Reason: {why this confidence level}
```

Then hand off to the `generate-rca` skill for the formal report, or `validate-rerun` if the user asks whether it is safe to rerun.

---

## MCP Tools Used
- `job-telemetry`: `get_latest_job_run`, `list_job_runs`, `get_job_logs`
- `github`: `list_commits`, `get_commit`, `get_file_contents`
- `sql-metadata`: `get_table_schema`, `list_tables`, `explain_query`
- `observability`: `get_error_logs`, `search_logs`, `get_pipeline_metrics`
