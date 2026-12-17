import logging
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, col, select

from app.core.config import settings
from app.forecast import forecast_aqi
from app.models import AlertSubscription, User
from app.utils import render_email_template, send_email

logger = logging.getLogger(__name__)

# Do not email the same subscription more than once per day
COOLDOWN = timedelta(hours=24)


def aqi_category(value: float) -> str:
    if value <= 50:
        return "Good"
    if value <= 100:
        return "Satisfactory"
    if value <= 200:
        return "Moderate"
    if value <= 300:
        return "Poor"
    if value <= 400:
        return "Very Poor"
    return "Severe"


def check_and_send_alerts(session: Session) -> int:
    """Check every subscription against the forecast and email if needed.

    Returns the number of emails sent.
    """
    sent = 0
    now = datetime.now(UTC)

    rows = session.exec(
        select(AlertSubscription, User)
        .join(User, col(AlertSubscription.owner_id) == col(User.id))
        .where(col(User.is_active).is_(True))
    ).all()

    for subscription, user in rows:
        forecast = forecast_aqi(subscription.city)
        if forecast is None:
            logger.info("No data for city %s, skipping", subscription.city)
            continue
        if forecast < subscription.aqi_threshold:
            continue

        last = subscription.last_notified_at
        if last is not None:
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            if now - last < COOLDOWN:
                continue

        html = render_email_template(
            template_name="aqi_alert.html",
            context={
                "project_name": settings.PROJECT_NAME,
                "city": subscription.city,
                "forecast": round(forecast),
                "category": aqi_category(forecast),
                "threshold": subscription.aqi_threshold,
            },
        )
        try:
            send_email(
                email_to=user.email,
                subject=f"AQI alert for {subscription.city}",
                html_content=html,
            )
        except Exception:
            logger.exception("Failed to send alert to %s", user.email)
            continue

        subscription.last_notified_at = now
        session.add(subscription)
        session.commit()
        sent += 1

    return sent