# AI Data Engineer Plugin

An Agent Plugins 1.0 project that gives Claude Code (and OpenAI Codex) MCP-based tools to investigate, diagnose, and fix data pipeline failures.

## Project structure

```
.
├── plugin.json                         # Agent Plugins 1.0 root spec
├── mcp.json                            # MCP server definitions (vendor-neutral)
├── com.anthropic.claude-code/          # Claude Code extension namespace
│   └── plugin.json
├── .claude/
│   ├── settings.json                   # Claude Code MCP server wiring
│   └── skills/                         # Project skills (available as /skill-name)
│       ├── debug-pipeline.md
│       ├── analyze-sql.md
│       ├── validate-rerun.md
│       ├── generate-rca.md
│       └── investigate-data.md
├── mcp-servers/
│   ├── job-telemetry/server.py         # SQLite job run history
│   ├── sql-metadata/server.py          # PostgreSQL schema introspection
│   └── observability/server.py         # Log file analysis
├── pipeline/
│   ├── customer_orders_daily.py        # ETL pipeline (has deliberate bug at line 126)
│   ├── job_runs.db                     # SQLite job telemetry
│   ├── logs/                           # Per-run log files
│   └── data/seed_data.sql              # Postgres seed data
└── docker-compose.yml                  # Postgres on port 5433
```

## Running the infrastructure

```bash
docker compose up -d          # Start PostgreSQL on port 5433
```

## Running the pipeline

```bash
# Normal run (uses today's date — seed data has 2026-08-06 through 2026-08-08)
DB_PORT=5433 RUN_DATE=2026-08-08 python3 pipeline/customer_orders_daily.py

# The pipeline has a deliberate bug in transform() at line 126:
# customer_id is cast to "CUST-{id}" string, but warehouse expects BIGINT
# This causes: invalid input syntax for type bigint: "CUST-1009"
```

## Available skills

These skills are available as slash commands. Use them by typing `/skill-name` or by invoking them naturally — Claude will follow the SOP.

| Skill | When to use |
|---|---|
| `/debug-pipeline` | Pipeline failed or is showing FAILED status |
| `/analyze-sql` | Pipeline is slow or queries are timing out |
| `/validate-rerun` | Before rerunning a failed pipeline — checks safety |
| `/generate-rca` | Produce a formal Root Cause Analysis document |
| `/investigate-data` | Data quality issues — nulls, duplicates, wrong values |

## MCP tools available

**job-telemetry** (SQLite job_runs.db):
- `get_latest_job_run(pipeline_name)` — most recent run status + error
- `list_job_runs(pipeline_name, limit)` — run history
- `get_job_logs(job_run_id)` — full log file for a run
- `list_pipelines()` — all known pipeline names

**sql-metadata** (PostgreSQL on 127.0.0.1:5433):
- `list_tables()` — all tables in public schema
- `get_table_schema(table_name)` — columns + types
- `run_query(sql)` — SELECT only
- `explain_query(sql)` — EXPLAIN ANALYZE output
- `check_type_mismatch(source_table, target_table)` — compares column types

**observability** (pipeline/logs/):
- `list_log_files(pipeline_name)` — all log files for a pipeline
- `get_error_logs(pipeline_name, hours_back)` — ERROR/FATAL lines with context
- `search_logs(pipeline_name, query)` — full-text search across logs
- `get_pipeline_metrics(pipeline_name)` — success rate, last success
- `get_full_log(log_file_name)` — entire log file contents

## The deliberate bug

`pipeline/customer_orders_daily.py` line 126:
```python
# BUG (current): produces VARCHAR — fails on INSERT to BIGINT column
customer_id = f"CUST-{row['customer_id']}"

# FIX: cast to int
customer_id = int(row["customer_id"])
```

The bug was introduced to simulate a real incident. Use `/debug-pipeline` to have Claude find it automatically.
