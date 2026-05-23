#!/bin/bash
# Portfolio Trading System — Start all strategies as detached daemons
# Survives terminal close, ctrl-C, logout
#
# Usage:
#   ./scripts/start.sh          # Start everything
#   ./scripts/start.sh vix      # Start VIX only
#   ./scripts/start.sh gamma    # Start gamma only
#   ./scripts/start.sh status   # Check what's running

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PID_DIR="$PROJECT_DIR/data"
LOG_DIR="$PROJECT_DIR/data/logs"

mkdir -p "$PID_DIR" "$LOG_DIR"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

GAMMA_DIR="$PROJECT_DIR/strategies/gamma"
VIX_DIR="$PROJECT_DIR/strategies/vix-roll-yield"
PORTFOLIO_VENV="$PROJECT_DIR/.venv/bin/python"
VIX_VENV="${PORTFOLIO_VENV}"
GAMMA_VENV="$GAMMA_DIR/.venv/bin/python"

# ── Status check ─────────────────────────────────────────

show_status() {
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}  Portfolio Trading System Status${NC}"
    echo -e "${BLUE}========================================${NC}"

    # Theta Terminal
    if nc -z localhost 25510 2>/dev/null; then
        echo -e "  Theta Terminal:  ${GREEN}RUNNING${NC} (port 25510)"
    else
        echo -e "  Theta Terminal:  ${RED}STOPPED${NC}"
    fi

    # Gamma daemon
    if [ -f "$PID_DIR/gamma-daemon.pid" ] && kill -0 "$(cat "$PID_DIR/gamma-daemon.pid")" 2>/dev/null; then
        echo -e "  Gamma Daemon:    ${GREEN}RUNNING${NC} (PID $(cat "$PID_DIR/gamma-daemon.pid"))"
    else
        echo -e "  Gamma Daemon:    ${YELLOW}STOPPED${NC}"
    fi

    # VIX daemon
    if [ -f "$PID_DIR/vix-daemon.pid" ] && kill -0 "$(cat "$PID_DIR/vix-daemon.pid")" 2>/dev/null; then
        echo -e "  VIX Daemon:      ${GREEN}RUNNING${NC} (PID $(cat "$PID_DIR/vix-daemon.pid"))"
    else
        echo -e "  VIX Daemon:      ${YELLOW}STOPPED${NC}"
    fi

    # Alpaca positions
    if [ -f "$PORTFOLIO_VENV" ]; then
        echo ""
        cd "$PROJECT_DIR"
        "$VIX_VENV" paper_trader.py --status 2>/dev/null || true
    fi

    echo -e "${BLUE}========================================${NC}"
    echo -e "  Logs: $LOG_DIR/"
    echo -e "  Stop: ./scripts/stop.sh"
    echo -e "${BLUE}========================================${NC}"
}

if [ "$1" = "status" ]; then
    show_status
    exit 0
fi

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  Portfolio Trading System Startup${NC}"
echo -e "${BLUE}========================================${NC}"
echo -e "  Time: $(date)"
echo ""

# ── Theta Terminal ───────────────────────────────────────

if nc -z localhost 25510 2>/dev/null; then
    echo -e "  ${GREEN}Theta Terminal already running${NC}"
else
    echo -e "  ${YELLOW}Starting Theta Terminal...${NC}"
    if [ -f "$GAMMA_DIR/ThetaTerminalv3.jar" ]; then
        cd "$GAMMA_DIR"
        nohup java -jar ThetaTerminalv3.jar --creds-file creds.txt > "$LOG_DIR/theta.log" 2>&1 &
        echo "$!" > "$PID_DIR/theta.pid"
        # Wait for it
        for i in $(seq 1 30); do
            nc -z localhost 25510 2>/dev/null && break
            sleep 1
        done
        if nc -z localhost 25510 2>/dev/null; then
            echo -e "  ${GREEN}Theta Terminal started${NC}"
        else
            echo -e "  ${RED}Theta Terminal failed to start — check $LOG_DIR/theta.log${NC}"
        fi
        cd "$PROJECT_DIR"
    else
        echo -e "  ${YELLOW}Theta Terminal jar not found — skipping${NC}"
    fi
fi

# ── Gamma Paper Daemon ───────────────────────────────────

start_gamma() {
    if [ -f "$PID_DIR/gamma-daemon.pid" ] && kill -0 "$(cat "$PID_DIR/gamma-daemon.pid")" 2>/dev/null; then
        echo -e "  ${GREEN}Gamma daemon already running (PID $(cat "$PID_DIR/gamma-daemon.pid"))${NC}"
        return
    fi

    if [ ! -f "$GAMMA_VENV" ]; then
        echo -e "  ${RED}Gamma venv not found at $GAMMA_VENV${NC}"
        return
    fi

    echo -e "  ${YELLOW}Starting Gamma paper daemon...${NC}"
    cd "$GAMMA_DIR"
    nohup "$GAMMA_VENV" -m gamma paper-daemon > "$LOG_DIR/gamma.log" 2>&1 &
    echo "$!" > "$PID_DIR/gamma-daemon.pid"
    echo -e "  ${GREEN}Gamma daemon started (PID $!)${NC}"
    echo -e "  ${BLUE}Log: tail -f $LOG_DIR/gamma.log${NC}"
    cd "$PROJECT_DIR"
}

# ── VIX Roll Yield Daemon ────────────────────────────────

start_vix() {
    if [ -f "$PID_DIR/vix-daemon.pid" ] && kill -0 "$(cat "$PID_DIR/vix-daemon.pid")" 2>/dev/null; then
        echo -e "  ${GREEN}VIX daemon already running (PID $(cat "$PID_DIR/vix-daemon.pid"))${NC}"
        return
    fi

    if [ ! -f "$VIX_VENV" ]; then
        echo -e "  ${RED}VIX venv not found at $VIX_VENV${NC}"
        return
    fi

    echo -e "  ${YELLOW}Starting VIX roll yield daemon...${NC}"
    cd "$PROJECT_DIR"
    nohup "$VIX_VENV" -c "
import time, logging, sys, os
os.chdir('$VIX_DIR')
sys.path.insert(0, '$VIX_DIR')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
logger = logging.getLogger('vix_daemon')

while True:
    try:
        logger.info('=== VIX Daily Check ===')
        os.chdir('$VIX_DIR')
        from data.cache import DataCache
        from data.store import DataStore
        from features.term_structure import compute_term_structure, compute_vix_basis
        from features.regime import classify_regime
        from features.signals import generate_daily_signals
        from execution.paper_trader import run_daily_paper_trade, fetch_latest_vix
        import config

        cache = DataCache()
        store = DataStore(cache)
        store.load_all()
        vx = store.get_vix_continuous()
        vix_spot = store.get_vix_spot()
        ts = compute_term_structure(vx)
        if not vix_spot.empty:
            ts = compute_vix_basis(ts, vix_spot)
        ts = classify_regime(ts)
        signals = generate_daily_signals(ts)
        if signals:
            latest = signals[-1]
            live_vix = fetch_latest_vix()
            effective_vix = live_vix if live_vix is not None else latest.vix_spot
            logger.info('Signal: %s | contango=%.3f | VIX=%s', latest.target_state.value, latest.contango_ratio, effective_vix)
            run_daily_paper_trade(latest.date, latest.target_state, latest.contango_ratio, effective_vix, latest.reason)
        else:
            logger.warning('No signals generated')
    except Exception as e:
        logger.error('VIX check failed: %s', e, exc_info=True)

    # Sleep until next check (every 6 hours — checks idempotency prevents double-trading)
    logger.info('Sleeping 6 hours until next check...')
    time.sleep(6 * 3600)
" > "$LOG_DIR/vix.log" 2>&1 &
    echo "$!" > "$PID_DIR/vix-daemon.pid"
    echo -e "  ${GREEN}VIX daemon started (PID $!)${NC}"
    echo -e "  ${BLUE}Log: tail -f $LOG_DIR/vix.log${NC}"
}

# ── Dispatch ─────────────────────────────────────────────

case "${1:-all}" in
    gamma)
        start_gamma
        ;;
    vix)
        start_vix
        ;;
    all)
        start_gamma
        start_vix
        ;;
    *)
        echo "Usage: $0 [all|gamma|vix|status]"
        exit 1
        ;;
esac

echo ""
echo -e "${GREEN}All services started. Detached from terminal.${NC}"
echo -e "  Check status:  ./scripts/start.sh status"
echo -e "  Stop all:      ./scripts/stop.sh"
echo -e "  Gamma log:     tail -f $LOG_DIR/gamma.log"
echo -e "  VIX log:       tail -f $LOG_DIR/vix.log"
