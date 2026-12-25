from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.campaign import Campaign
from app.models.delivery import Delivery
from app.models.user import User
from app.schemas.delivery import CampaignAnalyticsResponse


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
    dependencies=[Depends(get_current_user)],
)


STATUSES = (
    "pending",
    "processing",
    "sent",
    "failed",
    "unknown",
    "skipped",
)


@router.get(
    "/campaigns/{campaign_id}",
    response_model=CampaignAnalyticsResponse,
)
def get_campaign_analytics(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        )
    )

    if campaign is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found.",
        )

    rows = db.execute(
        select(
            Delivery.status,
            func.count(Delivery.id),
        )
        .where(Delivery.campaign_id == campaign_id)
        .group_by(Delivery.status)
    ).all()

    counts = {key: 0 for key in STATUSES}

    for delivery_status, count in rows:
        counts[delivery_status] = count

    total = sum(counts.values())
    sent = counts["sent"]

    success_rate = (
        round((sent / total) * 100, 2)
        if total
        else 0.0
    )

    return CampaignAnalyticsResponse(
        campaign_id=campaign.id,
        campaign_status=campaign.status,
        total_deliveries=total,
        by_status=counts,
        sent=counts["sent"],
        pending=counts["pending"],
        processing=counts["processing"],
        failed=counts["failed"],
        unknown=counts["unknown"],
        skipped=counts["skipped"],
        success_rate=success_rate,
    )