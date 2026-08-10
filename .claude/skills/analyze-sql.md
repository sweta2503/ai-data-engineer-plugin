# Skill: Analyze SQL Performance

## Trigger
Use this skill when a user reports slow queries, high database CPU, long-running pipeline steps, or asks to optimize a SQL query.

Examples:
- "The pipeline transformation step is taking 45 minutes"
- "This query is slow, can you analyze it?"
- "Database CPU is spiking during the nightly load"

---

## Steps

### Step 1 — Get the slow query
Either the user provides the SQL directly, or retrieve it:

```
get_job_logs(job_run_id)    # look for "Executing query:" log lines
get_file_contents(repo, path="pipeline/models/{model_name}.sql")
```

---

### Step 2 — Explain the query plan
```
explain_query(sql)
```

In the output look for:
- **Seq Scan** on large tables — missing index
- **Hash Join** or **Nested Loop** on millions of rows — possible missing index or bad join order
- High `rows=` estimates with high `cost=` — query planner using wrong statistics
- `Sort` operations on large datasets — missing index on ORDER BY / GROUP BY columns

---

### Step 3 — Check table sizes and statistics
```
run_query("SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size FROM pg_tables WHERE schemaname = 'public' ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC LIMIT 10")

run_query("SELECT tablename, last_analyze, last_autoanalyze, n_live_tup, n_dead_tup FROM pg_stat_user_tables ORDER BY n_live_tup DESC")
```

---

### Step 4 — Check existing indexes
```
run_query("SELECT indexname, indexdef FROM pg_indexes WHERE tablename = '{table_name}'")
```

Cross-reference against the query's WHERE, JOIN ON, and ORDER BY columns.
Identify columns used in filters that have no index.

---

### Step 5 — Check for stale statistics
```
run_query("SELECT tablename, n_live_tup, n_dead_tup, last_vacuum, last_analyze FROM pg_stat_user_tables WHERE tablename = '{table_name}'")
```

If `last_analyze` is NULL or older than 7 days on a frequently updated table, the query planner is using stale row estimates.

---

### Step 6 — Report findings

```
SQL PERFORMANCE ANALYSIS
─────────────────────────
Query:    {first 80 chars of the SQL}
Table(s): {table names}
Est. cost: {from EXPLAIN}

ISSUES FOUND
1. {issue}: {explanation + line reference in query}
2. {issue}: {explanation}

RECOMMENDED FIXES
1. {fix}: {exact SQL or config change}
2. {fix}: {exact SQL or config change}

EXPECTED IMPROVEMENT
{estimated speedup if the fix is applied}
```

---

## MCP Tools Used
- `sql-metadata`: `explain_query`, `run_query`, `get_table_schema`
- `job-telemetry`: `get_job_logs`
- `github`: `get_file_contents`
