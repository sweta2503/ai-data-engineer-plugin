---
description: Diagnose slow or timing-out SQL queries and pipelines. Use when the user says a pipeline is slow, a query is timing out, or they want to understand query performance.
---

# Skill: Analyze Slow SQL

## Steps

### Step 1 — Get the slow query
Ask the user for the query, or find it from recent job logs:
```
get_error_logs(pipeline_name, hours_back=24)
```

### Step 2 — Run EXPLAIN ANALYZE
```
explain_query(sql)
```

Look for: Seq Scan on large tables, high row estimates vs actual, nested loop joins on large sets, missing indexes.

### Step 3 — Check table statistics
```
run_query("SELECT schemaname, tablename, n_live_tup, n_dead_tup, last_analyze FROM pg_stat_user_tables ORDER BY n_live_tup DESC")
```

Stale statistics (last_analyze old, high n_dead_tup) cause the planner to make bad choices.

### Step 4 — Summarize findings
- What the planner is doing wrong
- The exact SQL fix (add index, VACUUM ANALYZE, rewrite join)
- Estimated speedup

## MCP Tools Used
- `sql-metadata`: explain_query, run_query, get_table_schema
- `observability`: get_error_logs
