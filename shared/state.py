"""Combined state persistence for all strategies."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

STATE_FILE = Path("data/portfolio_state.json")


def load_state() -> dict:
    """Load combined portfolio state."""
    if not STATE_FILE.exists():
        return _default()
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception as e:
        logger.warning("Could not load state: %s", e)
        return _default()


def save_state(state: dict) -> None:
    """Save state to disk."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state["last_updated"] = datetime.now().isoformat()
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str))


def _default() -> dict:
    return {
        "strategies": {
            "gamma_pin": {"state": "unknown", "last_checked": None},
            "vix_roll_yield": {"state": "FLAT", "position": None, "last_signal_date": None},
        },
        "peak_equity": 0.0,
        "trade_log": [],
        "last_updated": None,
    }


def log_trade(state: dict, strategy: str, action: str, details: dict) -> None:
    """Append a trade to the combined log."""
    state.setdefault("trade_log", []).append({
        "timestamp": datetime.now().isoformat(),
        "strategy": strategy,
        "action": action,
        **details,
    })
