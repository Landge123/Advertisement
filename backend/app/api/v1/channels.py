from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.channel import Channel
from app.schemas.channel import (
    ChannelCreate,
    ChannelUpdate,
    ChannelResponse,
)


router = APIRouter(
    prefix="/channels",
    tags=["Channels"],
)


@router.post(
    "/",
    response_model=ChannelResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_channel(
    data: ChannelCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    channel = Channel(
        **data.model_dump(),
        user_id=current_user.id,
    )
    db.add(channel)

    try:
        db.commit()
        db.refresh(channel)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A channel with this name already exists in your workspace.",
        )

    return channel


@router.get("/", response_model=list[ChannelResponse])
def list_channels(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    query = (
        select(Channel)
        .where(Channel.user_id == current_user.id)
        .order_by(Channel.name)
    )
    return list(db.scalars(query).all())


@router.get("/{channel_id}", response_model=ChannelResponse)
def read_channel(
    channel_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    channel = db.scalar(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.user_id == current_user.id,
        )
    )

    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Channel not found.",
        )

    return channel


@router.patch("/{channel_id}", response_model=ChannelResponse)
def update_channel(
    channel_id: UUID,
    data: ChannelUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    channel = db.scalar(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.user_id == current_user.id,
        )
    )

    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Channel not found.",
        )

    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(channel, key, value)

    try:
        db.commit()
        db.refresh(channel)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A channel with this name already exists in your workspace.",
        )

    return channel
