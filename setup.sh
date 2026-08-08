#!/bin/bash
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo ""
echo "================================================="
echo "  AI Data Engineer Plugin — Setup"
echo "================================================="
echo ""

# ── 1. Python venv ────────────────────────────────────────────────────────────
echo "[1/5] Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
echo "      ✓ Python dependencies installed"

# ── 2. .env file ─────────────────────────────────────────────────────────────
if [ ! -f .env ]; then
    cp .env.example .env
    echo "      ✓ Created .env from .env.example"
    echo "      ⚠  Edit .env and add your GITHUB_TOKEN before running experiments"
else
    echo "      ✓ .env already exists"
fi

# ── 3. PostgreSQL via Docker ──────────────────────────────────────────────────
echo "[2/5] Starting PostgreSQL (Docker)..."
docker compose up -d postgres
echo "      Waiting for PostgreSQL to be ready..."
for i in $(seq 1 20); do
    if docker compose exec -T postgres pg_isready -U pipeline_user -d pipeline_db -q 2>/dev/null; then
        echo "      ✓ PostgreSQL is ready"
        break
    fi
    sleep 2
done

# ── 4. Run the broken pipeline to generate real failure data ──────────────────
echo "[3/5] Running the broken pipeline to generate failure logs and job records..."
source .env 2>/dev/null || true
export DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD JOB_DB_PATH LOG_DIR
python pipeline/customer_orders_daily.py || true   # expected to fail — that's the point
echo "      ✓ Pipeline ran — check pipeline/logs/ and pipeline/job_runs.db"

# ── 5. Verify MCP servers start ───────────────────────────────────────────────
echo "[4/5] Verifying MCP servers can start..."
timeout 3 python mcp-servers/job-telemetry/server.py 2>/dev/null &
JOB_PID=$!
sleep 1
if kill -0 $JOB_PID 2>/dev/null; then
    kill $JOB_PID 2>/dev/null
    echo "      ✓ job-telemetry MCP server OK"
fi

timeout 3 python mcp-servers/observability/server.py 2>/dev/null &
OBS_PID=$!
sleep 1
if kill -0 $OBS_PID 2>/dev/null; then
    kill $OBS_PID 2>/dev/null
    echo "      ✓ observability MCP server OK"
fi

timeout 3 python mcp-servers/sql-metadata/server.py 2>/dev/null &
SQL_PID=$!
sleep 1
if kill -0 $SQL_PID 2>/dev/null; then
    kill $SQL_PID 2>/dev/null
    echo "      ✓ sql-metadata MCP server OK"
fi

echo "[5/5] Checking GitHub MCP (requires npm)..."
if command -v npx &>/dev/null; then
    echo "      ✓ npx available — GitHub MCP will work once GITHUB_TOKEN is set in .env"
else
    echo "      ✗ npx not found — install Node.js to use the GitHub MCP server"
fi

echo ""
echo "================================================="
echo "  Setup complete!"
echo "================================================="
echo ""
echo "What was created:"
echo "  pipeline/logs/           — real log files from the failed pipeline run"
echo "  pipeline/job_runs.db     — SQLite job telemetry database"
echo "  PostgreSQL running at localhost:5432"
echo ""
echo "Next steps:"
echo "  1. Edit .env and add your GITHUB_TOKEN"
echo "  2. Create a GitHub repo for the pipeline code (see README)"
echo "  3. Wire the plugin into Claude Code / Cursor / VS Code"
echo ""
echo "To run the pipeline again:"
echo "  source venv/bin/activate && python pipeline/customer_orders_daily.py"
echo ""
