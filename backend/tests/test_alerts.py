import random
import string
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session

from app import alerts, forecast
from app.models import AlertSubscription
from tests.utils.user import create_random_user


def random_city() -> str:
    return "".join(random.choices(string.ascii_lowercase, k=12)).title()


def make_subscription(
    db: Session, threshold: int = 200, last_notified_at: datetime | None = None
):
    user = create_random_user(db)
    subscription = AlertSubscription(
        city=random_city(),
        aqi_threshold=threshold,
        owner_id=user.id,
        last_notified_at=last_notified_at,
    )
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    db.refresh(user)
    return user, subscription


@pytest.fixture
def outbox(monkeypatch) -> list[dict]:
    """Replace send_email with a function that records the emails instead."""
    sent: list[dict] = []
    monkeypatch.setattr(alerts, "send_email", lambda **kwargs: sent.append(kwargs))
    return sent


def set_forecast(monkeypatch, city: str, value: float | None) -> None:
    monkeypatch.setattr(
        alerts, "forecast_aqi", lambda c: value if c == city else None
    )


def emails_to(outbox: list[dict], user) -> list[dict]:
    return [m for m in outbox if m["email_to"] == user.email]


def test_alert_sent_when_forecast_above_threshold(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, 350.0)

    alerts.check_and_send_alerts(db)

    messages = emails_to(outbox, user)
    assert len(messages) == 1
    assert sub.city in messages[0]["subject"]
    db.refresh(sub)
    assert sub.last_notified_at is not None


def test_alert_sent_when_forecast_equals_threshold(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, 200.0)

    alerts.check_and_send_alerts(db)

    assert len(emails_to(outbox, user)) == 1


def test_no_alert_below_threshold(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, 100.0)

    alerts.check_and_send_alerts(db)

    assert emails_to(outbox, user) == []
    db.refresh(sub)
    assert sub.last_notified_at is None


def test_no_alert_when_city_has_no_data(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, None)

    alerts.check_and_send_alerts(db)

    assert emails_to(outbox, user) == []


def test_cooldown_blocks_repeat_alert(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, 350.0)

    alerts.check_and_send_alerts(db)
    alerts.check_and_send_alerts(db)

    assert len(emails_to(outbox, user)) == 1


def test_alert_sent_again_after_cooldown(db: Session, outbox, monkeypatch):
    old = datetime.now(UTC) - timedelta(hours=25)
    user, sub = make_subscription(db, threshold=200, last_notified_at=old)
    set_forecast(monkeypatch, sub.city, 350.0)

    alerts.check_and_send_alerts(db)

    assert len(emails_to(outbox, user)) == 1


def test_failed_email_is_not_marked_as_notified(db: Session, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    set_forecast(monkeypatch, sub.city, 350.0)

    def boom(**kwargs):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(alerts, "send_email", boom)

    alerts.check_and_send_alerts(db)

    db.refresh(sub)
    assert sub.last_notified_at is None


def test_inactive_user_is_not_emailed(db: Session, outbox, monkeypatch):
    user, sub = make_subscription(db, threshold=200)
    user.is_active = False
    db.add(user)
    db.commit()
    set_forecast(monkeypatch, sub.city, 350.0)

    alerts.check_and_send_alerts(db)

    assert emails_to(outbox, user) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "Good"),
        (50, "Good"),
        (51, "Satisfactory"),
        (100, "Satisfactory"),
        (101, "Moderate"),
        (200, "Moderate"),
        (201, "Poor"),
        (300, "Poor"),
        (301, "Very Poor"),
        (400, "Very Poor"),
        (401, "Severe"),
        (500, "Severe"),
    ],
)
def test_aqi_category(value: float, expected: str) -> None:
    assert alerts.aqi_category(value) == expected


def test_forecast_is_average_of_last_three_readings(tmp_path, monkeypatch):
    data = tmp_path / "data.csv"
    data.write_text("City,AQI\nDelhi,100\nDelhi,200\nDelhi,300\nDelhi,400\nMumbai,50\n")
    monkeypatch.setattr(forecast, "DATA_FILE", data)

    assert forecast.get_recent_aqi("delhi") == [200.0, 300.0, 400.0]
    assert forecast.forecast_aqi("Delhi") == 300.0


def test_forecast_unknown_city_returns_none(tmp_path, monkeypatch):
    data = tmp_path / "data.csv"
    data.write_text("City,AQI\nDelhi,100\n")
    monkeypatch.setattr(forecast, "DATA_FILE", data)

    assert forecast.forecast_aqi("Nowhere") is None