"""Unified paper trading orchestrator.

Runs daily after market close. Manages both strategies on one Alpaca account:
- VIX Roll Yield: computes daily signal, executes state transitions
- Gamma Pin IC: checks positions, reconciles (daemon runs separately)

Usage:
    python paper_trader.py                 # Run all strategies
    python paper_trader.py --strategy vix  # VIX only
    python paper_trader.py --status        # Show portfolio status
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Add strategy paths for imports
STRATEGIES_DIR = Path(__file__).parent / "strategies"
VIX_PATH = STRATEGIES_DIR / "vix-roll-yield"
GAMMA_PATH = STRATEGIES_DIR / "gamma" / "src"

if VIX_PATH.exists():
    sys.path.insert(0, str(VIX_PATH))
if GAMMA_PATH.exists():
    sys.path.insert(0, str(GAMMA_PATH))

from shared.broker import AlpacaClient
from shared.risk import PortfolioRisk
from shared.state import load_state, log_trade, save_state


def run_vix_strategy(client: AlpacaClient, risk: PortfolioRisk, state: dict) -> None:
    """Run VIX roll yield daily signal and execute."""
    logger.info("--- VIX Roll Yield ---")

    try:
        from data.cache import DataCache
        from data.store import DataStore
        from features.term_structure import compute_term_structure, compute_vix_basis
        from features.regime import classify_regime
        from features.signals import generate_daily_signals, State
        from execution.paper_trader import run_daily_paper_trade, fetch_latest_vix
        import config as vix_config
    except ImportError as e:
        logger.error("Could not import VIX strategy (is submodule cloned?): %s", e)
        return

    # Run from VIX strategy directory so relative paths (data/cache/) resolve correctly
    original_dir = os.getcwd()
    os.chdir(str(VIX_PATH))

    try:
        _run_vix_inner(client, risk, state)
    finally:
        os.chdir(original_dir)


def _run_vix_inner(client: AlpacaClient, risk: PortfolioRisk, state: dict) -> None:
    """Inner VIX logic — runs with cwd set to vix-roll-yield directory."""
    from data.cache import DataCache
    from data.store import DataStore
    from features.term_structure import compute_term_structure, compute_vix_basis
    from features.regime import classify_regime
    from features.signals import generate_daily_signals, State
    from execution.paper_trader import run_daily_paper_trade, fetch_latest_vix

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
    if not signals:
        logger.warning("No VIX signals generated")
        return

    latest = signals[-1]
    live_vix = fetch_latest_vix()
    effective_vix = live_vix if live_vix is not None else latest.vix_spot

    logger.info("VIX signal: %s | contango=%.3f | VIX=%s | %s",
                latest.target_state.value, latest.contango_ratio,
                f"{effective_vix:.1f}" if effective_vix else "N/A",
                latest.reason)

    # Check portfolio risk before trading
    can_trade, reason = risk.can_trade()
    if not can_trade:
        logger.warning("Portfolio risk blocks VIX trade: %s", reason)
        # Still allow emergency exits
        if latest.target_state != State.FLAT:
            return

    # Execute
    run_daily_paper_trade(
        signal_date=latest.date,
        target_state=latest.target_state,
        contango_ratio=latest.contango_ratio,
        vix_spot=effective_vix,
        signal_reason=latest.reason,
    )

    # Update combined state
    vix_state = state["strategies"].setdefault("vix_roll_yield", {})
    vix_state["state"] = latest.target_state.value
    vix_state["last_signal_date"] = str(latest.date)
    vix_state["contango_ratio"] = latest.contango_ratio
    vix_state["vix_spot"] = effective_vix


def check_gamma_positions(client: AlpacaClient, state: dict) -> None:
    """Check gamma strategy positions on Alpaca (daemon runs separately)."""
    logger.info("--- Gamma Pin IC ---")

    positions = client.get_positions()
    # Gamma trades SPY options — look for any SPY option positions
    gamma_positions = [p for p in positions if p["symbol"].startswith("SPY") and len(p["symbol"]) > 5]

    gamma_state = state["strategies"].setdefault("gamma_pin", {})

    if gamma_positions:
        gamma_state["state"] = "in_trade"
        gamma_state["positions"] = gamma_positions
        total_value = sum(p["market_value"] for p in gamma_positions)
        logger.info("Gamma has %d option positions, total value: $%.2f",
                     len(gamma_positions), total_value)
    else:
        gamma_state["state"] = "flat"
        gamma_state["positions"] = []
        logger.info("Gamma: no active positions")

    gamma_state["last_checked"] = datetime.now().isoformat()


def print_portfolio_status(client: AlpacaClient, risk: PortfolioRisk, state: dict) -> None:
    """Print combined portfolio status."""
    health = risk.check_health()

    print(f"\n{'=' * 70}")
    print(f"  Portfolio Status")
    print(f"{'=' * 70}")
    print(f"  Equity:            ${health['equity']:,.2f}")
    print(f"  Peak equity:       ${health['peak_equity']:,.2f}")
    print(f"  Drawdown:          {health['drawdown_pct']:.1f}% (limit: {health['max_drawdown_pct']}%)")
    print(f"  Total exposure:    ${health['total_exposure']:,.2f} ({health['exposure_pct']:.1f}%)")
    print(f"  Open positions:    {health['positions']}")
    print(f"  Health:            {'OK' if health['healthy'] else 'WARNING: ' + health.get('reason', '')}")

    print(f"\n  Strategy States:")
    for name, s in state.get("strategies", {}).items():
        st = s.get("state", "unknown")
        last = s.get("last_signal_date") or s.get("last_checked") or "never"
        print(f"    {name:20s} {st:>12s}  (last: {last})")

    if health["position_details"]:
        print(f"\n  Positions:")
        for p in health["position_details"]:
            print(f"    {p['symbol']:8s} {p['qty']:>6.0f} shares  "
                  f"${p['market_value']:>10,.2f}  "
                  f"P&L ${p['unrealized_pl']:>8,.2f}")

    recent_trades = state.get("trade_log", [])[-5:]
    if recent_trades:
        print(f"\n  Recent Trades:")
        for t in recent_trades:
            print(f"    {t.get('timestamp', '')[:19]}  {t.get('strategy', ''):>15s}  {t.get('action', '')}")

    print(f"{'=' * 70}\n")


def main():
    parser = argparse.ArgumentParser(description="Portfolio Paper Trader")
    parser.add_argument("--strategy", choices=["all", "vix", "gamma"], default="all",
                        help="Which strategy to run (default: all)")
    parser.add_argument("--status", action="store_true", help="Show portfolio status only")
    args = parser.parse_args()

    client = AlpacaClient()
    if not client.is_connected:
        logger.error("Cannot connect to Alpaca — exiting")
        sys.exit(1)

    risk = PortfolioRisk(client)
    state = load_state()

    if args.status:
        print_portfolio_status(client, risk, state)
        return

    logger.info("=== Portfolio Paper Trader ===")

    # Update peak equity
    account = client.get_account()
    state["peak_equity"] = max(state.get("peak_equity", 0), account["equity"])

    # Run strategies
    if args.strategy in ("all", "vix"):
        run_vix_strategy(client, risk, state)

    if args.strategy in ("all", "gamma"):
        check_gamma_positions(client, state)

    # Print status
    print_portfolio_status(client, risk, state)

    # Save combined state
    save_state(state)
    logger.info("Portfolio state saved")


if __name__ == "__main__":
    main()
