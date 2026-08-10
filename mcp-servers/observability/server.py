"""
MCP Server: observability
Reads real pipeline log files from the logs/ directory.
"""
import os
import re
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from mcp.server.mcpserver import MCPServer

LOG_DIR = Path(os.getenv("LOG_DIR", str(Path(__file__).parent.parent.parent / "pipeline" / "logs")))

app = MCPServer("observability")


def parse_log_line(line: str) -> dict:
    m = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s+(\w+)\s+(.+)$", line.strip())
    if m:
        return {"timestamp": m.group(1), "level": m.group(2), "message": m.group(3)}
    return {"timestamp": None, "level": "UNKNOWN", "message": line.strip()}


def get_log_files(pipeline_name: str) -> list:
    if not LOG_DIR.exists():
        return []
    return sorted(LOG_DIR.glob(f"{pipeline_name}_*.log"), reverse=True)


@app.tool()
def list_log_files(pipeline_name: str) -> str:
    """List all available log files for a pipeline."""
    files = get_log_files(pipeline_name)
    return json.dumps({
        "pipeline": pipeline_name,
        "log_dir": str(LOG_DIR),
        "files": [{"filename": f.name, "size_bytes": f.stat().st_size,
                   "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()} for f in files],
        "count": len(files)
    }, indent=2)


@app.tool()
def get_error_logs(pipeline_name: str, hours_back: int = 48) -> str:
    """Get all ERROR and FATAL log lines for a pipeline within the last N hours."""
    cutoff = datetime.now() - timedelta(hours=hours_back)
    files = get_log_files(pipeline_name)
    errors = []
    for log_file in files:
        if datetime.fromtimestamp(log_file.stat().st_mtime) < cutoff:
            continue
        lines = log_file.read_text(errors="replace").splitlines()
        for i, line in enumerate(lines):
            parsed = parse_log_line(line)
            if parsed["level"] in ("ERROR", "FATAL", "CRITICAL"):
                errors.append({
                    "file": log_file.name,
                    "line_number": i + 1,
                    "timestamp": parsed["timestamp"],
                    "level": parsed["level"],
                    "message": parsed["message"],
                    "context_before": lines[max(0, i-3):i],
                    "context_after": lines[i+1:min(len(lines), i+4)]
                })
    return json.dumps({"pipeline": pipeline_name, "hours_searched": hours_back,
                       "error_count": len(errors), "errors": errors}, indent=2)


@app.tool()
def search_logs(pipeline_name: str, pattern: str, context_lines: int = 3) -> str:
    """Search log files for a specific pattern or keyword."""
    files = get_log_files(pipeline_name)
    matches = []
    for log_file in files:
        lines = log_file.read_text(errors="replace").splitlines()
        for i, line in enumerate(lines):
            if re.search(pattern, line, re.IGNORECASE):
                matches.append({
                    "file": log_file.name,
                    "line_number": i + 1,
                    "match": line.strip(),
                    "context_before": lines[max(0, i-context_lines):i],
                    "context_after": lines[i+1:min(len(lines), i+context_lines+1)]
                })
    return json.dumps({"pipeline": pipeline_name, "pattern": pattern,
                       "match_count": len(matches), "matches": matches}, indent=2)


@app.tool()
def get_pipeline_metrics(pipeline_name: str) -> str:
    """Get pipeline run metrics: success rate, failure count, last successful run."""
    files = get_log_files(pipeline_name)
    success, failed = 0, 0
    last_success = None
    for log_file in files:
        content = log_file.read_text(errors="replace")
        if "Pipeline completed successfully" in content:
            success += 1
            if last_success is None:
                last_success = datetime.fromtimestamp(log_file.stat().st_mtime).isoformat()
        elif "Pipeline FAILED" in content:
            failed += 1
    total = len(files)
    return json.dumps({
        "pipeline": pipeline_name,
        "total_runs_in_logs": total,
        "successful_runs": success,
        "failed_runs": failed,
        "success_rate": round(success / total, 3) if total > 0 else None,
        "last_successful_run": last_success,
        "log_directory": str(LOG_DIR)
    }, indent=2)


@app.tool()
def get_full_log(pipeline_name: str, log_file: Optional[str] = None) -> str:
    """Read the complete log file for the most recent run (or a specific run)."""
    files = get_log_files(pipeline_name)
    if not files:
        return json.dumps({"error": f"No log files found for '{pipeline_name}' in {LOG_DIR}"})
    target = LOG_DIR / log_file if log_file else files[0]
    if not target.exists():
        return json.dumps({"error": f"Log file not found: {target}"})
    return json.dumps({"file": target.name, "size_bytes": target.stat().st_size,
                       "content": target.read_text(errors="replace")}, indent=2)


if __name__ == "__main__":
    import asyncio
    asyncio.run(app.run_stdio_async())
