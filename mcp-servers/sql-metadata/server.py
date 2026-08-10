"""
MCP Server: sql-metadata
Connects to PostgreSQL and exposes tools for schema inspection and query execution.
"""
import os
import json
from typing import Optional

import psycopg2
import psycopg2.extras

from mcp.server.mcpserver import MCPServer

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "127.0.0.1"),
    "port":     int(os.getenv("DB_PORT", "5433")),
    "dbname":   os.getenv("DB_NAME", "pipeline_db"),
    "user":     os.getenv("DB_USER", "pipeline_user"),
    "password": os.getenv("DB_PASSWORD", "pipeline_pass"),
}

app = MCPServer("sql-metadata")


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


@app.tool()
def list_tables() -> str:
    """List all tables in the database with their row counts and sizes."""
    try:
        conn = get_conn()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT t.table_name,
                       pg_size_pretty(pg_total_relation_size('public.' || t.table_name)) AS total_size,
                       COALESCE(s.n_live_tup, 0) AS estimated_row_count
                FROM information_schema.tables t
                LEFT JOIN pg_stat_user_tables s ON s.relname = t.table_name
                WHERE t.table_schema = 'public'
                ORDER BY t.table_name
            """)
            return json.dumps([dict(r) for r in cur.fetchall()], indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "Run: docker compose up -d postgres"})
    finally:
        conn.close()


@app.tool()
def get_table_schema(table_name: str) -> str:
    """Get the full schema of a table: column names, data types, nullable, defaults."""
    try:
        conn = get_conn()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT column_name, data_type, udt_name, character_maximum_length,
                       is_nullable, column_default, ordinal_position
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
            """, (table_name,))
            cols = [dict(r) for r in cur.fetchall()]
            if not cols:
                return json.dumps({"error": f"Table '{table_name}' not found"})
            return json.dumps({"table": table_name, "columns": cols, "column_count": len(cols)}, indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})
    finally:
        conn.close()


@app.tool()
def run_query(sql: str, limit: int = 100) -> str:
    """Execute a SELECT query and return results. Only SELECT statements are allowed."""
    if not sql.strip().upper().startswith("SELECT"):
        return json.dumps({"error": "Only SELECT queries are allowed"})
    try:
        conn = get_conn()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            query = sql if "limit" in sql.lower() else f"{sql} LIMIT {limit}"
            cur.execute(query)
            rows = [dict(r) for r in cur.fetchall()]
            return json.dumps({"row_count": len(rows), "rows": rows}, indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})
    finally:
        conn.close()


@app.tool()
def explain_query(sql: str) -> str:
    """Run EXPLAIN ANALYZE on a SQL query to get the execution plan."""
    try:
        conn = get_conn()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(f"EXPLAIN ANALYZE {sql}")
            lines = [list(r.values())[0] for r in cur.fetchall()]
            return json.dumps({"query_plan": "\n".join(lines)}, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})
    finally:
        conn.close()


@app.tool()
def check_type_mismatch(source_table: str, target_table: str, column_name: Optional[str] = None) -> str:
    """Compare column data types between two tables to detect type incompatibilities."""
    try:
        conn = get_conn()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            def get_cols(table):
                cur.execute("""
                    SELECT column_name, data_type, udt_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position
                """, (table,))
                return {r["column_name"]: dict(r) for r in cur.fetchall()}

            src = get_cols(source_table)
            tgt = get_cols(target_table)
            mismatches = []
            for col, si in src.items():
                if column_name and col != column_name:
                    continue
                if col in tgt and si["data_type"] != tgt[col]["data_type"]:
                    mismatches.append({
                        "column": col,
                        "source_type": si["data_type"],
                        "target_type": tgt[col]["data_type"],
                        "note": f"Inserting {si['data_type']} into {tgt[col]['data_type']} column may cause DataError"
                    })
            return json.dumps({
                "source_table": source_table,
                "target_table": target_table,
                "mismatches_found": len(mismatches),
                "mismatches": mismatches
            }, indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})
    finally:
        conn.close()


if __name__ == "__main__":
    import asyncio
    asyncio.run(app.run_stdio_async())
