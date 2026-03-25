#!/bin/bash
# Stop gamma paper daemon if running
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Check for gamma daemon PID
PID_FILE="$PROJECT_DIR/strategies/gamma/data/paper_daemon.pid"
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "Stopping gamma daemon (PID $PID)..."
        kill "$PID"
        rm "$PID_FILE"
    else
        echo "Gamma daemon not running (stale PID file)"
        rm "$PID_FILE"
    fi
else
    echo "No gamma daemon running"
fi
