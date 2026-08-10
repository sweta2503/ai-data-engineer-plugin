# Skill: Investigate Data Quality Failure

## Trigger
Use this skill when a user reports unexpected data in a table, a row count mismatch, missing records, or a data quality check failure.

Examples:
- "customer_orders table has wrong row count today"
- "nulls appearing in customer_id column"
- "downstream dashboard showing wrong numbers"
- "data quality check failed for {table}"

---

## Steps

### Step 1 — Get current table state
Use `sql-metadata` MCP.

```
get_table_schema(table_name)
run_query("SELECT COUNT(*) as row_count FROM {table_name}")
run_query("SELECT COUNT(*) as null_count FROM {table_name} WHERE {key_column} IS NULL")
```

Record: total rows, null counts in key columns, schema definition.

---

### Step 2 — Compare against expected state
Check what the row count and schema looked like before the failure.

```
get_job_logs(job_run_id)   # look for "rows inserted/updated" log lines
get_pipeline_metrics(pipeline_name)   # observability MCP
```

Calculate:
- Expected rows vs actual rows — delta and percentage
- Any columns with types that changed recently

---

### Step 3 — Schema drift detection
```
get_table_schema(source_table)
get_table_schema(target_table)
```

Compare column by column:
- Same column names?
- Same data types? (INTEGER vs VARCHAR vs BIGINT is a common failure)
- Same nullable constraints?
- Any columns added or dropped?

If drift found, move to Step 4. If not, move to Step 5.

---

### Step 4 — Trace schema change to a commit
Use `github` MCP.

```
search_code(repo, query="CREATE TABLE {table_name}")
list_commits(repo, path="models/{table_name}.sql", since=<last 7 days>)
get_commit(repo, commit_sha)
```

Find: who changed what column, in which commit, at what time.

---

### Step 5 — Check for upstream data issues
```
run_query("SELECT DATE(created_at) as dt, COUNT(*) FROM {source_table} GROUP BY 1 ORDER BY 1 DESC LIMIT 7")
run_query("SELECT {key_column}, COUNT(*) FROM {table_name} GROUP BY 1 HAVING COUNT(*) > 1")
```

Check for:
- Duplicates in key columns
- Sudden drop in source row count on the failure date
- Data arriving late (source table has fewer rows than expected for a given date)

---

### Step 6 — Report findings

```
DATA QUALITY INVESTIGATION
──────────────────────────
Table:    {table_name}
Checked:  {timestamp}

ANOMALIES FOUND
1. {anomaly type}: {description with numbers}
2. {anomaly type}: {description with numbers}

ROOT INDICATOR
{plain English: what the data is telling us}

SOURCE
{commit / upstream table / pipeline step that introduced it}

IMPACT
{which downstream tables/dashboards are affected}
```

---

## MCP Tools Used
- `sql-metadata`: `get_table_schema`, `run_query`, `list_tables`
- `job-telemetry`: `get_job_logs`, `get_latest_job_run`
- `github`: `list_commits`, `get_commit`, `search_code`
- `observability`: `get_pipeline_metrics`, `get_error_logs`
