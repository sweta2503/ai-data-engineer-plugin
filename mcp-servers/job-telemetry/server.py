"""
MCP Server: job-telemetry
Reads pipeline job run records from the SQLite database written by the pipeline runner.
"""
import os
import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from mcp.server.mcpserver import MCPServer

JOB_DB_PATH = os.getenv("JOB_DB_PATH", str(Path(__file__).parent.parent.parent / "pipeline" / "job_runs.db"))

app = MCPServer("job-telemetry")


def get_db():
    if not Path(JOB_DB_PATH).exists():
        return None
    conn = sqlite3.connect(JOB_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.tool()
def get_latest_job_run(pipeline_name: str) -> str:
    """Get the most recent job run for a pipeline. Returns status, timestamps, error message, and log file path."""
    db = get_db()
    if db is None:
        return json.dumps({"error": f"Job database not found at {JOB_DB_PATH}. Run: python pipeline/customer_orders_daily.py"})
    try:
        row = db.execute(
            "SELECT * FROM job_runs WHERE pipeline_name = ? ORDER BY start_time DESC LIMIT 1",
            (pipeline_name,)
        ).fetchone()
        if not row:
            return json.dumps({"error": f"No job runs found for pipeline '{pipeline_name}'"})
        result = dict(row)
        if result.get("end_time") and result.get("start_time"):
            try:
                start = datetime.fromisoformat(result["start_time"])
                end = datetime.fromisoformat(result["end_time"])
                secs = (end - start).total_seconds()
                result["duration_seconds"] = secs
                result["duration_human"] = f"{int(secs // 60)}m {int(secs % 60)}s"
            except Exception:
                pass
        return json.dumps(result, indent=2, default=str)
    finally:
        db.close()


@app.tool()
def list_job_runs(pipeline_name: str, limit: int = 10) -> str:
    """List recent job runs for a pipeline, newest first."""
    db = get_db()
    if db is None:
        return json.dumps({"error": f"Job database not found at {JOB_DB_PATH}"})
    try:
        rows = db.execute(
            "SELECT * FROM job_runs WHERE pipeline_name = ? ORDER BY start_time DESC LIMIT ?",
            (pipeline_name, limit)
        ).fetchall()
        return json.dumps([dict(r) for r in rows], indent=2, default=str)
    finally:
        db.close()


@app.tool()
def get_job_logs(job_run_id: int) -> str:
    """Read the full log file for a specific job run."""
    db = get_db()
    if db is None:
        return json.dumps({"error": f"Job database not found at {JOB_DB_PATH}"})
    try:
        row = db.execute(
            "SELECT log_file, pipeline_name, status, start_time FROM job_runs WHERE job_run_id = ?",
            (job_run_id,)
        ).fetchone()
        if not row:
            return json.dumps({"error": f"No job run found with job_run_id={job_run_id}"})
        log_file = row["log_file"]
        if log_file and Path(log_file).exists():
            return json.dumps({
                "job_run_id": job_run_id,
                "pipeline_name": row["pipeline_name"],
                "status": row["status"],
                "start_time": row["start_time"],
                "log_file": log_file,
                "log_content": Path(log_file).read_text()
            }, indent=2, default=str)
        return json.dumps({"error": f"Log file not found: {log_file}", "job_run_id": job_run_id})
    finally:
        db.close()


@app.tool()
def list_pipelines() -> str:
    """List all pipeline names that have job run records."""
    db = get_db()
    if db is None:
        return json.dumps({"error": f"Job database not found at {JOB_DB_PATH}"})
    try:
        rows = db.execute(
            "SELECT DISTINCT pipeline_name, COUNT(*) as run_count, MAX(start_time) as last_run FROM job_runs GROUP BY pipeline_name"
        ).fetchall()
        return json.dumps([dict(r) for r in rows], indent=2, default=str)
    finally:
        db.close()


if __name__ == "__main__":
    import asyncio
    asyncio.run(app.run_stdio_async())
