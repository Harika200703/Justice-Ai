from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CaseRecord, CaseTimeline, User
from app.security import get_current_user
from app.services.case_activity import log_case_activity


router = APIRouter(
    prefix="/api/case-timeline",
    tags=["Case Timeline"]
)

LEGAL_PREFIX = "Legal: "

EventType = Literal[
    "Agreement",
    "Filing",
    "Notice",
    "Scheduled hearing",
    "Hearing held",
    "Court order",
    "Evidence submitted",
    "Meeting",
    "Other",
]


# REQUEST SCHEMA

class TimelineEventRequest(BaseModel):

    title: str = Field(min_length=1, max_length=200)

    description: str = Field(
        default="",
        max_length=10000
    )

    event_type: EventType = "Other"

    event_date: date


# CASE OWNERSHIP

def get_owned_case(case_id, user, db):

    case = db.query(CaseRecord).filter(
        CaseRecord.id == case_id,
        CaseRecord.owner_id == user.id,
    ).first()

    if case is None:

        raise HTTPException(
            404,
            "Case not found."
        )

    return case


# DISTINGUISH LEGAL AND WORKSPACE EVENTS

def is_legal(event):

    return (event.event_type or "").startswith(
        LEGAL_PREFIX
    )


# SERIALIZE EVENT

def serialize(event):

    legal = is_legal(event)

    return {
        "id": event.id,
        "case_id": event.case_id,
        "title": event.title,
        "description": event.description or "",

        "event_type": (
            event.event_type[len(LEGAL_PREFIX):]
            if legal else event.event_type
        ),

        "event_date": (
            event.event_date.date().isoformat()
            if legal
            else event.event_date.isoformat() + "Z"
        ),

        "origin": "legal" if legal else "workspace",

        "editable": legal,
    }


# CHECK EVENT OWNERSHIP AND EDIT PERMISSION

def get_editable_event(case_id, event_id, user, db):

    get_owned_case(case_id, user, db)

    event = db.query(CaseTimeline).filter(
        CaseTimeline.case_id == case_id,
        CaseTimeline.id == event_id,
    ).first()

    if event is None:

        raise HTTPException(
            404,
            "Timeline event not found."
        )

    if not is_legal(event):

        raise HTTPException(
            403,
            "Existing workspace events are read-only."
        )

    return event


# APPLY EVENT DETAILS

def apply_event(event, payload):

    title = payload.title.strip()

    if not title:

        raise HTTPException(
            422,
            "Event title is required."
        )

    event.title = title

    event.description = payload.description.strip()

    event.event_type = LEGAL_PREFIX + payload.event_type

    # Manual legal events use calendar dates.
    event.event_date = datetime.combine(
        payload.event_date,
        time.min
    )


# RECORD SYSTEM ACTIVITY

def record_activity(db, event, action):

    log_case_activity(
        db=db,
        case_id=event.case_id,
        action=action,
        description="Timeline event: " + event.title,
        resource_type="timeline",
        resource_id=event.id,
    )


# GET CASE TIMELINE

@router.get("/{case_id}")
def list_events(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    get_owned_case(case_id, user, db)

    events = db.query(CaseTimeline).filter(
        CaseTimeline.case_id == case_id,
    ).order_by(
        CaseTimeline.event_date.desc(),
        CaseTimeline.id.desc()
    ).all()

    return {
        "timeline": [
            serialize(event)
            for event in events
        ]
    }


# CREATE LEGAL EVENT

@router.post("/{case_id}", status_code=201)
def create_event(
    case_id: int,
    payload: TimelineEventRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    get_owned_case(case_id, user, db)

    event = CaseTimeline(
        case_id=case_id
    )

    apply_event(event, payload)

    db.add(event)
    db.flush()

    record_activity(
        db,
        event,
        "Timeline Event Added"
    )

    db.commit()
    db.refresh(event)

    return serialize(event)


# UPDATE LEGAL EVENT

@router.put("/{case_id}/{event_id}")
def update_event(
    case_id: int,
    event_id: int,
    payload: TimelineEventRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    event = get_editable_event(
        case_id,
        event_id,
        user,
        db
    )

    apply_event(event, payload)

    record_activity(
        db,
        event,
        "Timeline Event Updated"
    )

    db.commit()
    db.refresh(event)

    return serialize(event)


# DELETE LEGAL EVENT

@router.delete("/{case_id}/{event_id}")
def delete_event(
    case_id: int,
    event_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    event = get_editable_event(
        case_id,
        event_id,
        user,
        db
    )

    record_activity(
        db,
        event,
        "Timeline Event Deleted"
    )

    db.delete(event)
    db.commit()

    return {
        "message": "Timeline event deleted."
    }