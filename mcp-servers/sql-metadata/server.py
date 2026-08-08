"""
MCP Server: sql-metadata
Connects to PostgreSQL and exposes tools for schema inspection and query execution.
Tools: get_table_schema, list_tables, run_query, explain_query, check_type_mismatch
"""
import os
import json
import sys

import psycopg2
import psycopg2.extras

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", "5432")),
    "dbname":   os.getenv("DB_NAME", "pipeline_db"),
    "user":     os.getenv("DB_USER", "pipeline_user"),
    "password": os.getenv("DB_PASSWORD", "pipeline_pass"),
}

app = Server("sql-metadata")


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


@app.list_tools()
async def list_tools():
    return [
        Tool(
            name="list_tables",
            description="List all tables in the database with their row counts and sizes.",
            inputSchema={"type": "object", "properties": {}}
        ),
        Tool(
            name="get_table_schema",
            description="Get the full schema of a table: column names, data types, nullable, default values.",
            inputSchema={
                "type": "object",
                "properties": {
                    "table_name": {"type": "string", "description": "Table name (without schema prefix)"}
                },
                "required": ["table_name"]
            }
        ),
        Tool(
            name="run_query",
            description="Execute a SELECT query and return results. Only SELECT statements are allowed.",
            inputSchema={
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "The SELECT SQL query to execute"},
                    "limit": {"type": "integer", "description": "Max rows to return (default 100)", "default": 100}
                },
                "required": ["sql"]
            }
        ),
        Tool(
            name="explain_query",
            description="Run EXPLAIN ANALYZE on a SQL query to get the query plan and actual execution stats.",
            inputSchema={
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "The SQL query to explain"}
                },
                "required": ["sql"]
            }
        ),
        Tool(
            name="check_type_mismatch",
            description="Compare column data types between two tables to detect type incompatibilities.",
            inputSchema={
                "type": "object",
                "properties": {
                    "source_table": {"type": "string", "description": "Source table name"},
                    "target_table": {"type": "string", "description": "Target table name"},
                    "column_name":  {"type": "string", "description": "Column to compare (optional — compares all if omitted)"}
                },
                "required": ["source_table", "target_table"]
            }
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict):
    try:
        conn = get_conn()
    except Exception as e:
        return [TextContent(type="text", text=json.dumps({
            "error": f"Cannot connect to PostgreSQL: {e}",
            "hint": "Run: docker compose up -d postgres  (from the project root)"
        }))]

    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:

            if name == "list_tables":
                cur.execute("""
                    SELECT
                        t.table_name,
                        pg_size_pretty(pg_total_relation_size('public.' || t.table_name)) AS total_size,
                        COALESCE(s.n_live_tup, 0) AS estimated_row_count
                    FROM information_schema.tables t
                    LEFT JOIN pg_stat_user_tables s ON s.relname = t.table_name
                    WHERE t.table_schema = 'public'
                    ORDER BY t.table_name
                """)
                result = [dict(r) for r in cur.fetchall()]

            elif name == "get_table_schema":
                table_name = arguments["table_name"]
                cur.execute("""
                    SELECT
                        column_name,
                        data_type,
                        udt_name,
                        character_maximum_length,
                        is_nullable,
                        column_default,
                        ordinal_position
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position
                """, (table_name,))
                cols = [dict(r) for r in cur.fetchall()]
                if not cols:
                    result = {"error": f"Table '{table_name}' not found in schema 'public'"}
                else:
                    result = {"table": table_name, "columns": cols, "column_count": len(cols)}

            elif name == "run_query":
                sql = arguments["sql"].strip()
                if not sql.upper().startswith("SELECT"):
                    result = {"error": "Only SELECT queries are allowed"}
                else:
                    limit = arguments.get("limit", 100)
                    if "limit" not in sql.lower():
                        sql = f"{sql} LIMIT {limit}"
                    cur.execute(sql)
                    rows = [dict(r) for r in cur.fetchall()]
                    result = {"row_count": len(rows), "rows": rows}

            elif name == "explain_query":
                sql = arguments["sql"].strip()
                cur.execute(f"EXPLAIN ANALYZE {sql}")
                plan_lines = [r[list(r.keys())[0]] for r in cur.fetchall()]
                result = {"query_plan": "\n".join(plan_lines)}

            elif name == "check_type_mismatch":
                source = arguments["source_table"]
                target = arguments["target_table"]
                col_filter = arguments.get("column_name")

                cur.execute("""
                    SELECT column_name, data_type, udt_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position
                """, (source,))
                source_cols = {r["column_name"]: r for r in cur.fetchall()}

                cur.execute("""
                    SELECT column_name, data_type, udt_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position
                """, (target,))
                target_cols = {r["column_name"]: r for r in cur.fetchall()}

                mismatches = []
                for col, src_info in source_cols.items():
                    if col_filter and col != col_filter:
                        continue
                    if col in target_cols:
                        tgt_info = target_cols[col]
                        if src_info["data_type"] != tgt_info["data_type"]:
                            mismatches.append({
                                "column": col,
                                "source_type": src_info["data_type"],
                                "target_type": tgt_info["data_type"],
                                "compatible": False,
                                "note": f"Inserting {src_info['data_type']} into {tgt_info['data_type']} column may fail"
                            })

                result = {
                    "source_table": source,
                    "target_table": target,
                    "mismatches_found": len(mismatches),
                    "mismatches": mismatches,
                    "all_columns_checked": list(source_cols.keys())
                }

            else:
                result = {"error": f"Unknown tool: {name}"}

    except psycopg2.Error as e:
        result = {"error": f"PostgreSQL error: {e.pgerror or str(e)}"}
    except Exception as e:
        result = {"error": str(e)}
    finally:
        conn.close()

    return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
