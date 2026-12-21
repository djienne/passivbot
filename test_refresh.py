"""Offline check: docker compose exec -T -e PYTHONPATH=/app/src passivbot-hype-live python -B test_refresh.py"""
import asyncio
from unittest.mock import AsyncMock, Mock, patch

from passivbot import Passivbot
from exchanges.hyperliquid import HyperliquidBot


async def check():
    bot = Mock(exchange="hyperliquid", init_markets_last_update_ms=123,
               update_exchange_config=AsyncMock(), stop_websocket=False,
               execution_scheduled=False)
    with patch("passivbot.load_markets", AsyncMock(side_effect=TimeoutError)):
        try:
            await Passivbot.init_markets(bot)
        except TimeoutError:
            pass
        else:
            raise AssertionError("metadata timeout swallowed")
    assert bot.init_markets_last_update_ms == 123
    wakeups = []

    async def retry(_):
        wakeups.append(bot.execution_scheduled)
        bot.execution_scheduled = False
        bot.stop_websocket = len(wakeups) == 2

    bot.ccp.watch_orders = AsyncMock(side_effect=ConnectionError)
    with patch("asyncio.sleep", retry), patch("traceback.print_exc"), patch("logging.error"):
        await HyperliquidBot.watch_orders(bot)
    assert wakeups == [True, False]
    bot.stop_signal_received = False
    bot.update_positions = AsyncMock(return_value=False)
    assert not await Passivbot.update_pos_oos_pnls_ohlcvs(bot)
    bot.update_open_orders.assert_not_called()
    print("OK: metadata retry, single outage wakeup, failed reconciliation blocks execution")


if __name__ == "__main__":
    asyncio.run(check())
