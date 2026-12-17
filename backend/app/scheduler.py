import asyncio
import logging

from sqlmodel import Session

from app.alerts import check_and_send_alerts
from app.core.db import engine

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 24 * 60 * 60  # once a day


def _run_check_once() -> int:
    with Session(engine) as session:
        return check_and_send_alerts(session)


async def alert_loop(interval_seconds: int = CHECK_INTERVAL_SECONDS) -> None:
    """Run the alert check forever, once per interval."""
    while True:
        try:
            sent = await asyncio.to_thread(_run_check_once)
            logger.info("Scheduled alert check done: %s email(s) sent", sent)
        except Exception:
            logger.exception("Scheduled alert check failed")
        await asyncio.sleep(interval_seconds)