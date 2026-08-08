"""
MCP Server: job-telemetry
Reads pipeline job run records from the SQLite database written by the pipeline runner.
Exposes tools: get_latest_job_run, list_job_runs, get_job_logs
"""
import os
import sys
import sqlite3
import json
from pathlib import Path
from datetime import datetime

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
import mcp.types as types

JOB_DB_PATH = os.getenv("JOB_DB_PATH", str(Path(__file__).parent.parent.parent / "pipeline" / "job_runs.db"))

app = Server("job-telemetry")


def get_db():
    if not Path(JOB_DB_PATH).exists():
        return None
    conn = sqlite3.connect(JOB_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def row_to_dict(row):
    return dict(row) if row else None


@app.list_tools()
async def list_tools():
    return [
        Tool(
            name="get_latest_job_run",
            description="Get the most recent job run record for a pipeline. Returns status, timestamps, error message, and log file path.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {
                        "type": "string",
                        "description": "Name of the pipeline, e.g. 'customer_orders_daily'"
                    }
                },
                "required": ["pipeline_name"]
            }
        ),
        Tool(
            name="list_job_runs",
            description="List recent job runs for a pipeline, newest first.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {
                        "type": "string",
                        "description": "Name of the pipeline"
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of runs to return (default 10)",
                        "default": 10
                    }
                },
                "required": ["pipeline_name"]
            }
        ),
        Tool(
            name="get_job_logs",
            description="Read the log file for a specific job run. Returns the full log content.",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_run_id": {
                        "type": "integer",
                        "description": "The job_run_id from get_latest_job_run or list_job_runs"
                    }
                },
                "required": ["job_run_id"]
            }
        ),
        Tool(
            name="list_pipelines",
            description="List all pipeline names that have job run records.",
            inputSchema={"type": "object", "properties": {}}
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict):
    db = get_db()
    if db is None:
        return [TextContent(type="text", text=json.dumps({
            "error": f"Job database not found at {JOB_DB_PATH}. Run the pipeline first: python pipeline/customer_orders_daily.py"
        }))]

    try:
        if name == "get_latest_job_run":
            pipeline_name = arguments["pipeline_name"]
            row = db.execute(
                "SELECT * FROM job_runs WHERE pipeline_name = ? ORDER BY start_time DESC LIMIT 1",
                (pipeline_name,)
            ).fetchone()
            if not row:
                result = {"error": f"No job runs found for pipeline '{pipeline_name}'"}
            else:
                result = dict(row)
                # Add computed duration
                if result.get("end_time") and result.get("start_time"):
                    try:
                        start = datetime.fromisoformat(result["start_time"])
                        end = datetime.fromisoformat(result["end_time"])
                        duration_s = (end - start).total_seconds()
                        result["duration_seconds"] = duration_s
                        result["duration_human"] = f"{int(duration_s // 60)}m {int(duration_s % 60)}s"
                    except Exception:
                        pass

        elif name == "list_job_runs":
            pipeline_name = arguments["pipeline_name"]
            limit = arguments.get("limit", 10)
            rows = db.execute(
                "SELECT * FROM job_runs WHERE pipeline_name = ? ORDER BY start_time DESC LIMIT ?",
                (pipeline_name, limit)
            ).fetchall()
            result = [dict(r) for r in rows]

        elif name == "get_job_logs":
            job_run_id = arguments["job_run_id"]
            row = db.execute(
                "SELECT log_file, pipeline_name, status, start_time FROM job_runs WHERE job_run_id = ?",
                (job_run_id,)
            ).fetchone()
            if not row:
                result = {"error": f"No job run found with job_run_id={job_run_id}"}
            else:
                log_file = row["log_file"]
                if log_file and Path(log_file).exists():
                    log_content = Path(log_file).read_text()
                    result = {
                        "job_run_id": job_run_id,
                        "pipeline_name": row["pipeline_name"],
                        "status": row["status"],
                        "start_time": row["start_time"],
                        "log_file": log_file,
                        "log_content": log_content
                    }
                else:
                    result = {
                        "error": f"Log file not found: {log_file}",
                        "job_run_id": job_run_id
                    }

        elif name == "list_pipelines":
            rows = db.execute(
                "SELECT DISTINCT pipeline_name, COUNT(*) as run_count, MAX(start_time) as last_run FROM job_runs GROUP BY pipeline_name"
            ).fetchall()
            result = [dict(r) for r in rows]

        else:
            result = {"error": f"Unknown tool: {name}"}

    except Exception as e:
        result = {"error": str(e)}
    finally:
        db.close()

    return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
