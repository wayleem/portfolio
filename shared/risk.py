"""Portfolio-level risk management across all strategies."""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

from shared.broker import AlpacaClient

load_dotenv()
logger = logging.getLogger(__name__)


class PortfolioRisk:
    """Track combined risk across all strategies on the Alpaca account."""

    def __init__(self, client: AlpacaClient):
        self.client = client
        self.max_drawdown_pct = float(os.getenv("MAX_PORTFOLIO_DRAWDOWN_PCT", "15.0"))
        self._peak_equity: float | None = None

    def check_health(self) -> dict:
        """Check portfolio health. Returns status dict."""
        if not self.client.is_connected:
            return {"healthy": False, "reason": "not_connected"}

        account = self.client.get_account()
        equity = account["equity"]
        positions = self.client.get_positions()

        # Track peak equity
        if self._peak_equity is None:
            self._peak_equity = equity
        self._peak_equity = max(self._peak_equity, equity)

        # Drawdown check
        drawdown_pct = (self._peak_equity - equity) / self._peak_equity * 100 if self._peak_equity > 0 else 0
        drawdown_ok = drawdown_pct < self.max_drawdown_pct

        # Position summary
        total_exposure = sum(abs(p["market_value"]) for p in positions)
        exposure_pct = total_exposure / equity * 100 if equity > 0 else 0

        status = {
            "healthy": drawdown_ok,
            "equity": equity,
            "peak_equity": self._peak_equity,
            "drawdown_pct": round(drawdown_pct, 2),
            "max_drawdown_pct": self.max_drawdown_pct,
            "total_exposure": round(total_exposure, 2),
            "exposure_pct": round(exposure_pct, 1),
            "positions": len(positions),
            "position_details": positions,
        }

        if not drawdown_ok:
            status["reason"] = f"drawdown {drawdown_pct:.1f}% >= limit {self.max_drawdown_pct}%"
            logger.warning("PORTFOLIO RISK: %s", status["reason"])

        return status

    def can_trade(self) -> tuple[bool, str]:
        """Check if new trades are allowed."""
        health = self.check_health()
        if not health["healthy"]:
            return False, health.get("reason", "unhealthy")
        return True, "ok"
