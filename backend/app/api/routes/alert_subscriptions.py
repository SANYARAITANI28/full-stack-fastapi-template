import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, func, select

from app.alerts import check_and_send_alerts
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.models import (
    AlertSubscription,
    AlertSubscriptionCreate,
    AlertSubscriptionPublic,
    AlertSubscriptionsPublic,
    Message,
)

router = APIRouter(prefix="/alert-subscriptions", tags=["alert-subscriptions"])


@router.get("/", response_model=AlertSubscriptionsPublic)
def read_subscriptions(
    session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
) -> Any:
    """
    Retrieve the current user's alert subscriptions.
    """
    count_statement = (
        select(func.count())
        .select_from(AlertSubscription)
        .where(AlertSubscription.owner_id == current_user.id)
    )
    count = session.exec(count_statement).one()
    statement = (
        select(AlertSubscription)
        .where(AlertSubscription.owner_id == current_user.id)
        .order_by(col(AlertSubscription.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    subscriptions = session.exec(statement).all()
    return AlertSubscriptionsPublic(
        data=[AlertSubscriptionPublic.model_validate(s) for s in subscriptions],
        count=count,
    )


@router.post("/", response_model=AlertSubscriptionPublic)
def create_subscription(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    subscription_in: AlertSubscriptionCreate,
) -> Any:
    """
    Subscribe to AQI alerts for a city.
    """
    city = subscription_in.city.strip().title()
    if not city:
        raise HTTPException(status_code=422, detail="City must not be blank")
    existing = session.exec(
        select(AlertSubscription).where(
            AlertSubscription.owner_id == current_user.id,
            AlertSubscription.city == city,
        )
    ).first()
    if existing:
        raise HTTPException(
            status_code=409, detail="You already have an alert for this city"
        )
    subscription = AlertSubscription.model_validate(
        subscription_in, update={"owner_id": current_user.id, "city": city}
    )
    session.add(subscription)
    session.commit()
    session.refresh(subscription)
    return subscription


@router.delete("/{id}")
def delete_subscription(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Delete an alert subscription.
    """
    subscription = session.get(AlertSubscription, id)
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")
    if subscription.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    session.delete(subscription)
    session.commit()
    return Message(message="Subscription deleted successfully")


@router.post(
    "/run-check",
    dependencies=[Depends(get_current_active_superuser)],
)
def run_alert_check(session: SessionDep) -> Message:
    """
    Check all subscriptions against the forecast and send alert emails.
    Superusers only.
    """
    sent = check_and_send_alerts(session)
    return Message(message=f"Alert check complete: {sent} email(s) sent")