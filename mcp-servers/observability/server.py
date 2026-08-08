"""
MCP Server: observability
Reads real pipeline log files from the logs/ directory.
Tools: get_error_logs, search_logs, get_pipeline_metrics, list_log_files
"""
import os
import re
import json
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

LOG_DIR = Path(os.getenv("LOG_DIR", str(Path(__file__).parent.parent.parent / "pipeline" / "logs")))

app = Server("observability")


def parse_log_line(line: str) -> dict:
    """Parse a structured log line into components."""
    pattern = r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s+(\w+)\s+(.+)$"
    m = re.match(pattern, line.strip())
    if m:
        return {"timestamp": m.group(1), "level": m.group(2), "message": m.group(3)}
    return {"timestamp": None, "level": "UNKNOWN", "message": line.strip()}


def get_log_files_for_pipeline(pipeline_name: str) -> list[Path]:
    if not LOG_DIR.exists():
        return []
    files = sorted(LOG_DIR.glob(f"{pipeline_name}_*.log"), reverse=True)
    return files


@app.list_tools()
async def list_tools():
    return [
        Tool(
            name="list_log_files",
            description="List all available log files for a pipeline.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {"type": "string", "description": "Pipeline name"}
                },
                "required": ["pipeline_name"]
            }
        ),
        Tool(
            name="get_error_logs",
            description="Get all ERROR and FATAL log lines for a pipeline within the last N hours.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {"type": "string"},
                    "hours_back": {"type": "integer", "description": "How many hours back to search (default 48)", "default": 48}
                },
                "required": ["pipeline_name"]
            }
        ),
        Tool(
            name="search_logs",
            description="Search log files for a specific pattern or keyword.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {"type": "string"},
                    "pattern": {"type": "string", "description": "Text or regex pattern to search for"},
                    "context_lines": {"type": "integer", "description": "Lines before/after each match (default 3)", "default": 3}
                },
                "required": ["pipeline_name", "pattern"]
            }
        ),
        Tool(
            name="get_pipeline_metrics",
            description="Get pipeline run metrics: success rate, avg duration, failure count, last successful run.",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {"type": "string"}
                },
                "required": ["pipeline_name"]
            }
        ),
        Tool(
            name="get_full_log",
            description="Read the complete log file for a specific run (most recent by default).",
            inputSchema={
                "type": "object",
                "properties": {
                    "pipeline_name": {"type": "string"},
                    "log_file": {"type": "string", "description": "Specific log filename (optional — uses most recent if omitted)"}
                },
                "required": ["pipeline_name"]
            }
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict):
    try:
        if name == "list_log_files":
            pipeline_name = arguments["pipeline_name"]
            files = get_log_files_for_pipeline(pipeline_name)
            result = {
                "pipeline": pipeline_name,
                "log_dir": str(LOG_DIR),
                "files": [
                    {
                        "filename": f.name,
                        "size_bytes": f.stat().st_size,
                        "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()
                    }
                    for f in files
                ],
                "count": len(files)
            }

        elif name == "get_error_logs":
            pipeline_name = arguments["pipeline_name"]
            hours_back = arguments.get("hours_back", 48)
            cutoff = datetime.now() - timedelta(hours=hours_back)
            files = get_log_files_for_pipeline(pipeline_name)

            all_errors = []
            for log_file in files:
                mod_time = datetime.fromtimestamp(log_file.stat().st_mtime)
                if mod_time < cutoff:
                    continue
                lines = log_file.read_text(errors="replace").splitlines()
                for i, line in enumerate(lines):
                    parsed = parse_log_line(line)
                    if parsed["level"] in ("ERROR", "FATAL", "CRITICAL"):
                        context_before = lines[max(0, i-3):i]
                        context_after = lines[i+1:min(len(lines), i+4)]
                        all_errors.append({
                            "file": log_file.name,
                            "line_number": i + 1,
                            "timestamp": parsed["timestamp"],
                            "level": parsed["level"],
                            "message": parsed["message"],
                            "context_before": context_before,
                            "context_after": context_after
                        })

            result = {
                "pipeline": pipeline_name,
                "hours_searched": hours_back,
                "error_count": len(all_errors),
                "errors": all_errors
            }

        elif name == "search_logs":
            pipeline_name = arguments["pipeline_name"]
            pattern = arguments["pattern"]
            context_lines = arguments.get("context_lines", 3)
            files = get_log_files_for_pipeline(pipeline_name)
            matches = []
            for log_file in files:
                lines = log_file.read_text(errors="replace").splitlines()
                for i, line in enumerate(lines):
                    if re.search(pattern, line, re.IGNORECASE):
                        before = lines[max(0, i - context_lines):i]
                        after = lines[i + 1:min(len(lines), i + context_lines + 1)]
                        matches.append({
                            "file": log_file.name,
                            "line_number": i + 1,
                            "match": line.strip(),
                            "context_before": before,
                            "context_after": after
                        })
            result = {
                "pipeline": pipeline_name,
                "pattern": pattern,
                "match_count": len(matches),
                "matches": matches
            }

        elif name == "get_pipeline_metrics":
            pipeline_name = arguments["pipeline_name"]
            files = get_log_files_for_pipeline(pipeline_name)
            total_runs = len(files)
            success = 0
            failed = 0
            last_success = None

            for log_file in files:
                content = log_file.read_text(errors="replace")
                if "Pipeline completed successfully" in content or "STATUS: SUCCESS" in content:
                    success += 1
                    if last_success is None:
                        ts = datetime.fromtimestamp(log_file.stat().st_mtime).isoformat()
                        last_success = ts
                elif "Pipeline FAILED" in content or "STATUS: FAILED" in content or "FAILED" in content:
                    failed += 1

            result = {
                "pipeline": pipeline_name,
                "total_runs_in_logs": total_runs,
                "successful_runs": success,
                "failed_runs": failed,
                "success_rate": round(success / total_runs, 3) if total_runs > 0 else None,
                "last_successful_run": last_success,
                "log_directory": str(LOG_DIR)
            }

        elif name == "get_full_log":
            pipeline_name = arguments["pipeline_name"]
            log_file_name = arguments.get("log_file")
            files = get_log_files_for_pipeline(pipeline_name)
            if not files:
                result = {"error": f"No log files found for pipeline '{pipeline_name}' in {LOG_DIR}"}
            else:
                if log_file_name:
                    target = LOG_DIR / log_file_name
                else:
                    target = files[0]
                if not target.exists():
                    result = {"error": f"Log file not found: {target}"}
                else:
                    result = {
                        "file": target.name,
                        "size_bytes": target.stat().st_size,
                        "content": target.read_text(errors="replace")
                    }

        else:
            result = {"error": f"Unknown tool: {name}"}

    except Exception as e:
        result = {"error": str(e)}

    return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
