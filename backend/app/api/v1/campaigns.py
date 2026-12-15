
from uuid import UUID
from typing import Literal
from sqlalchemy import select
from app.models.campaign import Campaign

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user

from datetime import datetime, timezone
from app.workers.tasks import send_campaign

from app.modules.campaigns.service import (
    create_campaign,
    get_campaign,
    get_campaigns,
    update_campaign_status,
    schedule_campaign,
)

from app.modules.campaigns.eligibility import (
    get_campaign_recipient_eligibility,
)

from app.schemas.campaign import (
    CampaignCreate,
    CampaignResponse,
    CampaignSchedule,
    CampaignRecipientEligibilityResponse,
)


router = APIRouter(
    prefix="/campaigns",
    tags=["Campaigns"],
    dependencies=[Depends(get_current_user)],
)


class CampaignStatusUpdate(BaseModel):
    status: Literal[
        "scheduled",
        "running",
        "completed",
        "failed",
        "cancelled",
    ]


@router.post(
    "/",
    response_model=CampaignResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_campaign(
    campaign_data: CampaignCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        return create_campaign(
            db,
            campaign_data,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/", response_model=list[CampaignResponse])
def list_campaigns(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return get_campaigns(
        db,
        current_user.id,
        skip,
        limit,
    )


@router.get("/{campaign_id}", response_model=CampaignResponse)
def read_campaign(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    return campaign


@router.patch(
    "/{campaign_id}/status",
    response_model=CampaignResponse,
)
def change_campaign_status(
    campaign_id: UUID,
    status_data: CampaignStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    try:
        return update_campaign_status(
            db,
            campaign,
            status_data.status,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/{campaign_id}/schedule",
    response_model=CampaignResponse,
)
def schedule_existing_campaign(
    campaign_id: UUID,
    schedule_data: CampaignSchedule,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    try:
        return schedule_campaign(
            db,
            campaign,
            schedule_data,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/{campaign_id}/recipients/preview",
    response_model=CampaignRecipientEligibilityResponse,
)
def preview_campaign_recipients(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    return get_campaign_recipient_eligibility(
        db,
        campaign,
    )

@router.post("/{campaign_id}/dispatch")
def dispatch_campaign(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign)
        .where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        )
        .with_for_update()
    )

    if campaign is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    if campaign.status != "scheduled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only scheduled campaigns can be dispatched.",
        )

    if campaign.scheduled_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign has no scheduled time.",
        )

    now = datetime.now(timezone.utc)
    scheduled_at = campaign.scheduled_at

    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

    if scheduled_at > now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign is not due yet.",
        )

    campaign.status = "running"
    campaign.updated_at = now

    try:
        db.commit()
        db.refresh(campaign)

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to update campaign status.",
        )

    try:
        task = send_campaign.delay(str(campaign.id))

    except Exception:
        # The queue operation failed. Mark the campaign failed
        # rather than leaving it permanently running.
        try:
            campaign = db.scalar(
                select(Campaign).where(
                    Campaign.id == campaign_id,
                    Campaign.created_by == current_user.id,
                    Campaign.status == "running",
                )
            )

            if campaign is not None:
                campaign.status = "failed"
                campaign.updated_at = datetime.now(timezone.utc)
                db.commit()

        except Exception:
            db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to queue campaign delivery.",
        )

    return {
        "campaign_id": str(campaign.id),
        "status": "queued",
        "task_id": task.id,
        "message": "Campaign delivery has been queued.",
    }