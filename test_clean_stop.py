"""Offline check that SIGINT (docker stop) ends the real main() cleanly, from the 30 s wait and from the restart countdown:
docker run --rm --network none -e PYTHONPATH=/app/src -v "<repo>/src:/app/src:ro" -v "<repo>/configs:/app/configs:ro" -v "<repo>/test_clean_stop.py:/app/test_clean_stop.py:ro" -w /app passivbot:latest python -B test_clean_stop.py"""
import asyncio
import os
import signal
import sys
import time
from unittest.mock import AsyncMock, Mock, patch

import passivbot
from passivbot import Passivbot


def stop_after(start_bot, seconds):
    """Runs main() on a bot without a venue, sends this process SIGINT after `seconds`; returns (bot, seconds to stop)."""
    bot = Mock(spec=Passivbot, exchange="hyperliquid", stop_signal_received=False, execution_scheduled=False,
               _shutdown_in_progress=False, _shutdown_task=None, debug_mode=False, config={},
               ccp=Mock(close=AsyncMock()), cca=Mock(close=AsyncMock()))
    bot.update_pos_oos_pnls_ohlcvs = AsyncMock(return_value=True)
    bot.execute_to_exchange = AsyncMock()
    bot.live_value = Mock(return_value=0.1)
    bot.start_bot = lambda: start_bot(bot)
    bot.shutdown_gracefully = lambda: Passivbot.shutdown_gracefully(bot)
    sent = []

    async def run():
        def send():
            sent.append(time.monotonic())
            os.kill(os.getpid(), signal.SIGINT)
        asyncio.get_running_loop().call_later(seconds, send)
        await asyncio.wait_for(passivbot.main(), 20)

    with patch("passivbot.setup_bot", Mock(return_value=bot)) as made, patch("passivbot.load_markets", AsyncMock()), \
            patch("passivbot.load_user_info", Mock(return_value={"exchange": "hyperliquid"})), \
            patch("passivbot.parse_overrides", lambda config, verbose: config), \
            patch("passivbot.require_live_value", Mock(return_value=10)), patch("traceback.print_exc"):
        asyncio.run(run())
    assert made.call_count == 1, "a stopped bot was started again"
    assert bot.ccp.close.await_count and bot.cca.close.await_count, "sessions left open"
    return bot, time.monotonic() - sent[0]


async def crash(bot):
    raise RuntimeError("simulated crash")

sys.argv = ["passivbot", "configs/config_hype.json"]
bot, took = stop_after(Passivbot.run_execution_loop, 2)
assert bot.execute_to_exchange.await_count >= 1 and took < 2, took
bot, took = stop_after(crash, 2)
assert took < 2, took
print("clean stop OK")
