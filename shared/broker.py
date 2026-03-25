"""Unified Alpaca broker client for all strategies."""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


class AlpacaClient:
    """Alpaca broker client for stock and option orders."""

    def __init__(
        self,
        api_key: str | None = None,
        secret_key: str | None = None,
        paper: bool = True,
    ):
        self._api_key = api_key or os.getenv("ALPACA_API_KEY", "")
        self._secret_key = secret_key or os.getenv("ALPACA_SECRET_KEY", "")
        self._paper = paper if api_key else os.getenv("ALPACA_PAPER", "true").lower() == "true"
        self._client = None
        self._connected = False

        try:
            from alpaca.trading.client import TradingClient
            self._client = TradingClient(
                api_key=self._api_key,
                secret_key=self._secret_key,
                paper=self._paper,
            )
            self._connected = True
            logger.info("Alpaca %s connected", "PAPER" if self._paper else "LIVE")
        except ImportError:
            logger.warning("alpaca-py not installed")
        except Exception as e:
            logger.error("Alpaca connection failed: %s", e)

    @property
    def is_connected(self) -> bool:
        return self._connected

    def get_account(self) -> dict:
        """Get account info."""
        acct = self._client.get_account()
        return {
            "equity": float(acct.equity),
            "buying_power": float(acct.buying_power),
            "cash": float(acct.cash),
            "portfolio_value": float(acct.portfolio_value),
        }

    def get_positions(self) -> list[dict]:
        """Get all open positions."""
        if not self._connected:
            return []
        return [
            {
                "symbol": p.symbol,
                "qty": float(p.qty),
                "side": p.side.value,
                "market_value": float(p.market_value),
                "avg_entry_price": float(p.avg_entry_price),
                "unrealized_pl": float(p.unrealized_pl),
                "current_price": float(p.current_price),
            }
            for p in self._client.get_all_positions()
        ]

    def market_buy(self, symbol: str, qty: int) -> str:
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        order = self._client.submit_order(MarketOrderRequest(
            symbol=symbol, qty=qty, side=OrderSide.BUY, time_in_force=TimeInForce.DAY,
        ))
        logger.info("BUY %d %s -> %s", qty, symbol, order.id)
        return str(order.id)

    def market_sell(self, symbol: str, qty: int) -> str:
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        order = self._client.submit_order(MarketOrderRequest(
            symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.DAY,
        ))
        logger.info("SELL %d %s -> %s", qty, symbol, order.id)
        return str(order.id)

    def close_position(self, symbol: str) -> str | None:
        try:
            order = self._client.close_position(symbol)
            logger.info("CLOSE %s -> %s", symbol, order.id)
            return str(order.id)
        except Exception as e:
            logger.warning("Could not close %s: %s", symbol, e)
            return None

    def get_order(self, order_id: str) -> dict:
        order = self._client.get_order_by_id(order_id)
        return {
            "id": str(order.id),
            "status": order.status.value,
            "filled_qty": float(order.filled_qty) if order.filled_qty else 0,
            "filled_avg_price": float(order.filled_avg_price) if order.filled_avg_price else 0,
            "symbol": order.symbol,
            "side": order.side.value,
        }
