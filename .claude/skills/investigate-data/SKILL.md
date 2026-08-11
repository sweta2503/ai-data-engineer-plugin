---
description: Investigate data quality issues — nulls, duplicates, unexpected values, referential integrity failures. Use when the user says data looks wrong, counts are off, or a downstream report is showing bad numbers.
---

# Skill: Investigate Data Quality

## Steps

### Step 1 — Understand the symptom
Ask: which table, which column, what looks wrong (nulls, duplicates, wrong values, wrong count)?

### Step 2 — Check for nulls in required columns
```
run_query("SELECT COUNT(*) FILTER (WHERE {column} IS NULL) AS nulls, COUNT(*) AS total FROM {table}")
```

### Step 3 — Check for duplicates
```
run_query("SELECT {key_column}, COUNT(*) FROM {table} GROUP BY {key_column} HAVING COUNT(*) > 1 LIMIT 20")
```

### Step 4 — Check referential integrity
```
run_query("SELECT COUNT(*) FROM {child_table} c LEFT JOIN {parent_table} p ON c.{fk} = p.{pk} WHERE p.{pk} IS NULL")
```

### Step 5 — Sample bad rows
```
run_query("SELECT * FROM {table} WHERE {condition} LIMIT 20")
```

### Step 6 — Summarize
- How many rows are affected
- Which pipeline run introduced them (cross-reference with job_runs)
- Whether it is safe to delete/correct or requires a full rerun

## MCP Tools Used
- `sql-metadata`: run_query, get_table_schema, list_tables
- `job-telemetry`: list_job_runs
