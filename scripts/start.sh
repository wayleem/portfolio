#!/bin/bash
# Start portfolio paper trading
# Usage: ./scripts/start.sh [vix|gamma|all]

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

STRATEGY=${1:-all}

echo "=== Portfolio Paper Trader ==="
echo "Strategy: $STRATEGY"
echo "Time: $(date)"

# Activate venv (use the vix-roll-yield venv which has all deps)
VENV="strategies/vix-roll-yield/.venv/bin/python"
if [ ! -f "$VENV" ]; then
    echo "Error: venv not found at $VENV"
    echo "Run: cd strategies/vix-roll-yield && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
fi

# Run the orchestrator
$VENV paper_trader.py --strategy "$STRATEGY"
