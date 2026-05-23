#!/bin/bash
# Portfolio Trading System — Stop daemons
#
# Usage:
#   ./scripts/stop.sh           # Stop everything
#   ./scripts/stop.sh vix       # Stop VIX only
#   ./scripts/stop.sh gamma     # Stop gamma only
#   ./scripts/stop.sh theta     # Stop Theta Terminal

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PID_DIR="$PROJECT_DIR/data"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

stop_pid() {
    local name=$1
    local pid_file=$2

    if [ -f "$pid_file" ]; then
        PID=$(cat "$pid_file")
        if kill -0 "$PID" 2>/dev/null; then
            kill "$PID"
            echo -e "  ${GREEN}$name stopped (PID $PID)${NC}"
        else
            echo -e "  ${YELLOW}$name was not running (stale PID $PID)${NC}"
        fi
        rm -f "$pid_file"
    else
        echo -e "  ${YELLOW}$name: no PID file${NC}"
    fi
}

echo -e "${YELLOW}Stopping portfolio services...${NC}"

case "${1:-all}" in
    gamma)
        stop_pid "Gamma daemon" "$PID_DIR/gamma-daemon.pid"
        ;;
    vix)
        stop_pid "VIX daemon" "$PID_DIR/vix-daemon.pid"
        ;;
    theta)
        stop_pid "Theta Terminal" "$PID_DIR/theta.pid"
        ;;
    all)
        stop_pid "VIX daemon" "$PID_DIR/vix-daemon.pid"
        stop_pid "Gamma daemon" "$PID_DIR/gamma-daemon.pid"
        # Don't stop Theta by default — other things might use it
        echo -e "  ${YELLOW}Theta Terminal left running (stop with: ./scripts/stop.sh theta)${NC}"
        ;;
    *)
        echo "Usage: $0 [all|gamma|vix|theta]"
        exit 1
        ;;
esac

echo -e "${GREEN}Done.${NC}"
