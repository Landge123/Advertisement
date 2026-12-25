from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.campaign import Campaign
from app.models.delivery import Delivery
from app.models.user import User
from app.schemas.delivery import (
    DeliveryHistoryItem,
    DeliveryHistoryResponse,
)


router = APIRouter(
    prefix="/deliveries",
    tags=["Deliveries"],
    dependencies=[Depends(get_current_user)],
)


def campaign_access_condition(user: User):
    return Campaign.created_by == user.id


@router.get("/", response_model=DeliveryHistoryResponse)
def list_deliveries(
    campaign_id: UUID | None = None,
    delivery_status: Literal[
        "pending",
        "processing",
        "sent",
        "failed",
        "unknown",
        "skipped",
    ] | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = (
        select(Delivery)
        .join(Campaign, Campaign.id == Delivery.campaign_id)
        .where(campaign_access_condition(current_user))
    )

    count_query = (
        select(func.count(Delivery.id))
        .join(Campaign, Campaign.id == Delivery.campaign_id)
        .where(campaign_access_condition(current_user))
    )

    if campaign_id is not None:
        query = query.where(Delivery.campaign_id == campaign_id)
        count_query = count_query.where(
            Delivery.campaign_id == campaign_id
        )

    if delivery_status is not None:
        query = query.where(Delivery.status == delivery_status)
        count_query = count_query.where(
            Delivery.status == delivery_status
        )

    total = db.scalar(count_query) or 0

    deliveries = db.scalars(
        query.order_by(Delivery.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        DeliveryHistoryItem(
            id=item.id,
            campaign_id=item.campaign_id,
            status=item.status,
            attempt_count=item.attempt_count,
            provider_message_id=item.provider_message_id,
            created_at=item.created_at,
            updated_at=item.updated_at,
            sent_at=item.sent_at,
            has_error=bool(item.error_message),
        )
        for item in deliveries
    ]

    return DeliveryHistoryResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )