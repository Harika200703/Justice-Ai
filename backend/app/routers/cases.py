
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db

from app.models import (
    CaseRecord,
    LegalDocument,
    ChatConversation,
    CaseEvidence,
    CaseTimeline,
    CaseTask,
    CaseActivity,
    CaseNote,
    User,
)

from app.schemas import CaseCreate, CaseUpdate
from app.security import get_current_user
from app.services.case_activity import log_case_activity


router = APIRouter(
    prefix="/api/cases",
    tags=["Case Management"],
)


# ==================================================
# DATE SERIALIZATION
# ==================================================

def serialize_datetime(value):

    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.isoformat().replace("+00:00", "Z")


def serialize_date(value):

    return value.isoformat() if value else None


# ==================================================
# CASE OWNERSHIP VALIDATION
# ==================================================

def get_owned_case(
    case_id: int,
    user: User,
    db: Session,
) -> CaseRecord:

    case = (
        db.query(CaseRecord)
        .filter(
            CaseRecord.id == case_id,
            CaseRecord.owner_id == user.id,
        )
        .first()
    )

    if case is None:
        raise HTTPException(
            status_code=404,
            detail="Case not found."
        )

    return case


# ==================================================
# CASE STATISTICS
# ==================================================

def get_case_statistics(
    case: CaseRecord,
    db: Session,
):

    document_count = (
        db.query(LegalDocument)
        .filter(
            LegalDocument.case_id == case.id,
            LegalDocument.owner_id == case.owner_id,
        )
        .count()
    )

    conversation_count = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.case_id == case.id,
            ChatConversation.owner_id == case.owner_id,
        )
        .count()
    )

    evidence_count = (
        db.query(CaseEvidence)
        .filter(CaseEvidence.case_id == case.id)
        .count()
    )

    verified_evidence_count = (
        db.query(CaseEvidence)
        .filter(
            CaseEvidence.case_id == case.id,
            CaseEvidence.verification_status == "Verified",
        )
        .count()
    )

    timeline_count = (
        db.query(CaseTimeline)
        .filter(CaseTimeline.case_id == case.id)
        .count()
    )

    task_count = (
        db.query(CaseTask)
        .filter(CaseTask.case_id == case.id)
        .count()
    )

    pending_task_count = (
        db.query(CaseTask)
        .filter(
            CaseTask.case_id == case.id,
            CaseTask.status != "Completed",
        )
        .count()
    )

    notes_count = (
        db.query(CaseNote)
        .filter(CaseNote.case_id == case.id)
        .count()
    )

    activity_count = (
        db.query(CaseActivity)
        .filter(CaseActivity.case_id == case.id)
        .count()
    )

    return {
        "documents": document_count,
        "conversations": conversation_count,
        "evidence": evidence_count,
        "verified_evidence": verified_evidence_count,
        "timeline_events": timeline_count,
        "tasks": task_count,
        "pending_tasks": pending_task_count,
        "notes": notes_count,
        "activities": activity_count,
    }


# ==================================================
# CASE SERIALIZATION
# ==================================================

def serialize_case(
    case: CaseRecord,
    db: Session,
) -> dict:

    return {
        "id": case.id,
        "case_id": f"CASE-{case.id:06d}",

        # Basic information

        "title": case.title,
        "case_type": case.case_type,
        "description": case.description,
        "jurisdiction": case.jurisdiction,

        # Court information

        "court_name": case.court_name,
        "court_location": case.court_location,
        "official_case_number": case.official_case_number,
        "cnr_number": case.cnr_number,
        "judge_name": case.judge_name,

        # Parties

        "complainant_name": case.complainant_name,
        "respondent_name": case.respondent_name,
        "other_parties": case.other_parties,

        # Legal representatives

        "advocate_name": case.advocate_name,
        "advocate_contact": case.advocate_contact,
        "assigned_officer": case.assigned_officer,

        # Status

        "status": case.status,
        "priority": case.priority,

        # Dates

        "filing_date": serialize_date(
            case.filing_date
        ),

        "next_hearing_date": serialize_date(
            case.next_hearing_date
        ),

        "deadline_date": serialize_date(
            case.deadline_date
        ),

        "created_at": serialize_datetime(
            case.created_at
        ),

        "updated_at": serialize_datetime(
            case.updated_at
        ),

        # Workspace statistics

        "statistics": get_case_statistics(
            case,
            db
        ),
    }


# ==================================================
# ACTIVITY SERIALIZATION
# ==================================================

def serialize_activity(activity):

    return {
        "id": activity.id,
        "case_id": activity.case_id,
        "action": activity.action,
        "description": activity.description,
        "resource_type": activity.resource_type,
        "resource_id": activity.resource_id,
        "created_at": serialize_datetime(
            activity.created_at
        ),
    }


# ==================================================
# GET ALL CASES
# ==================================================

@router.get("")
def list_cases(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    cases = (
        db.query(CaseRecord)
        .filter(
            CaseRecord.owner_id == user.id
        )
        .order_by(
            CaseRecord.created_at.desc(),
            CaseRecord.id.desc(),
        )
        .all()
    )

    return {
        "total": len(cases),
        "cases": [
            serialize_case(case, db)
            for case in cases
        ],
    }


# ==================================================
# CREATE NEW CASE
# ==================================================

@router.post("", status_code=201)
def create_case(
    payload: CaseCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    data = payload.model_dump()

    for field, value in data.items():

        if isinstance(value, str):
            data[field] = value.strip()

    if not data["title"]:
        raise HTTPException(
            status_code=422,
            detail="Case title is required."
        )

    data["case_type"] = (
        data["case_type"] or "General"
    )

    data["jurisdiction"] = (
        data["jurisdiction"] or "India"
    )

    case = CaseRecord(
        owner_id=user.id,
        **data,
    )

    db.add(case)
    db.flush()

    # Record case creation.

    log_case_activity(
        db=db,
        case_id=case.id,
        action="Case Created",
        description=f"Case '{case.title}' was created.",
        resource_type="case",
        resource_id=case.id,
    )

    # Create the initial timeline event.

    timeline_event = CaseTimeline(
        case_id=case.id,
        title="Case Created",
        description=(
            f"Case '{case.title}' was created "
            "in Justice AI."
        ),
        event_type="Case Created",
    )

    db.add(timeline_event)

    db.commit()
    db.refresh(case)

    return serialize_case(case, db)


# ==================================================
# GET INDIVIDUAL CASE
# ==================================================

@router.get("/{case_id}")
def get_case(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    return serialize_case(case, db)


# ==================================================
# UPDATE CASE
# ==================================================

@router.patch("/{case_id}")
def update_case(
    case_id: int,
    payload: CaseUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    changes = payload.model_dump(
        exclude_unset=True
    )

    required_fields = {
        "title",
        "case_type",
        "description",
        "status",
        "priority",
    }

    changed_fields = []
    previous_status = case.status

    for field, value in changes.items():

        if isinstance(value, str):
            value = value.strip()

        if field in required_fields and value is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null."
            )

        if field == "title" and not value:
            raise HTTPException(
                status_code=422,
                detail="Case title cannot be empty."
            )

        if field == "case_type" and not value:
            value = "General"

        if field == "jurisdiction" and not value:
            value = "India"

        if getattr(case, field) != value:

            setattr(case, field, value)

            changed_fields.append(field)

    if changed_fields:

        case.updated_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        log_case_activity(
            db=db,
            case_id=case.id,
            action="Case Updated",
            description=(
                "Updated fields: "
                + ", ".join(changed_fields)
            ),
            resource_type="case",
            resource_id=case.id,
        )

    # Record status changes in the timeline.

    if previous_status != case.status:

        timeline_event = CaseTimeline(
            case_id=case.id,
            title="Case Status Changed",
            description=(
                f"Status changed from "
                f"{previous_status} to {case.status}."
            ),
            event_type="Status Update",
        )

        db.add(timeline_event)

    db.commit()
    db.refresh(case)

    return serialize_case(case, db)


# ==================================================
# CASE WORKSPACE OVERVIEW
# ==================================================

@router.get("/{case_id}/overview")
def get_case_overview(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    recent_activities = (
        db.query(CaseActivity)
        .filter(
            CaseActivity.case_id == case.id
        )
        .order_by(
            CaseActivity.created_at.desc(),
            CaseActivity.id.desc(),
        )
        .limit(10)
        .all()
    )

    upcoming_tasks = (
        db.query(CaseTask)
        .filter(
            CaseTask.case_id == case.id,
            CaseTask.status != "Completed",
            CaseTask.due_date.is_not(None),
            CaseTask.due_date >= datetime.now(
                timezone.utc
            ).replace(tzinfo=None),
        )
        .order_by(
            CaseTask.due_date.asc()
        )
        .limit(5)
        .all()
    )

    return {
        "case": serialize_case(case, db),

        "recent_activities": [
            serialize_activity(activity)
            for activity in recent_activities
        ],

        "upcoming_tasks": [
            {
                "id": task.id,
                "title": task.title,
                "priority": task.priority,
                "status": task.status,
                "due_date": serialize_datetime(
                    task.due_date
                ),
            }
            for task in upcoming_tasks
        ],
    }


# ==================================================
# GET CASE DOCUMENTS
# ==================================================

@router.get("/{case_id}/documents")
def get_case_documents(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    documents = (
        db.query(LegalDocument)
        .filter(
            LegalDocument.case_id == case.id,
            LegalDocument.owner_id == user.id,
        )
        .order_by(
            LegalDocument.created_at.desc()
        )
        .all()
    )

    return {
        "case_id": case.id,
        "total": len(documents),

        "documents": [
            {
                "id": document.id,
                "case_id": document.case_id,
                "filename": document.filename,
                "sha256_hash": document.sha256_hash,
                "state": document.state,
                "status": document.status,
                "blockchain_tx_hash": (
                    document.blockchain_tx_hash
                ),
                "created_at": serialize_datetime(
                    document.created_at
                ),
            }
            for document in documents
        ],
    }


# ==================================================
# GET CASE CONVERSATIONS
# ==================================================

@router.get("/{case_id}/conversations")
def get_case_conversations(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    conversations = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.case_id == case.id,
            ChatConversation.owner_id == user.id,
        )
        .order_by(
            ChatConversation.updated_at.desc()
        )
        .all()
    )

    return {
        "case_id": case.id,
        "total": len(conversations),

        "conversations": [
            {
                "id": conversation.id,
                "case_id": conversation.case_id,
                "title": conversation.title,
                "language": conversation.language,
                "jurisdiction": conversation.jurisdiction,
                "message_count": len(
                    conversation.messages
                ),
                "created_at": serialize_datetime(
                    conversation.created_at
                ),
                "updated_at": serialize_datetime(
                    conversation.updated_at
                ),
            }
            for conversation in conversations
        ],
    }


# ==================================================
# GET CASE ACTIVITY HISTORY
# ==================================================

@router.get("/{case_id}/activities")
def get_case_activities(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    activities = (
        db.query(CaseActivity)
        .filter(
            CaseActivity.case_id == case.id
        )
        .order_by(
            CaseActivity.created_at.desc(),
            CaseActivity.id.desc(),
        )
        .all()
    )

    return {
        "case_id": case.id,
        "total": len(activities),

        "activities": [
            serialize_activity(activity)
            for activity in activities
        ],
    }


# ==================================================
# GET CASE TIMELINE
# ==================================================

@router.get("/{case_id}/timeline")
def get_case_timeline(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    events = (
        db.query(CaseTimeline)
        .filter(
            CaseTimeline.case_id == case.id
        )
        .order_by(
            CaseTimeline.event_date.asc(),
            CaseTimeline.id.asc(),
        )
        .all()
    )

    return {
        "case_id": case.id,
        "total": len(events),

        "timeline": [
            {
                "id": event.id,
                "title": event.title,
                "description": event.description,
                "event_type": event.event_type,
                "event_date": serialize_datetime(
                    event.event_date
                ),
                "created_at": serialize_datetime(
                    event.created_at
                ),
            }
            for event in events
        ],
    }


# ==================================================
# SAFE CASE DELETION
# ==================================================

@router.delete("/{case_id}")
def delete_case(
    case_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    case = get_owned_case(
        case_id,
        user,
        db
    )

    statistics = get_case_statistics(
        case,
        db
    )

    protected_resources = (
        statistics["documents"]
        + statistics["conversations"]
        + statistics["evidence"]
        + statistics["tasks"]
        + statistics["notes"]
    )

    if protected_resources > 0:

        raise HTTPException(
            status_code=409,
            detail=(
                "This case contains associated records. "
                "Close the case instead of deleting it."
            ),
        )

    # Protect meaningful timeline and activity history.

    has_additional_events = (
        db.query(CaseTimeline)
        .filter(
            CaseTimeline.case_id == case.id,
            CaseTimeline.event_type != "Case Created",
        )
        .first()
        is not None
    )

    has_additional_activities = (
        db.query(CaseActivity)
        .filter(
            CaseActivity.case_id == case.id,
            CaseActivity.action != "Case Created",
        )
        .first()
        is not None
    )

    if has_additional_events or has_additional_activities:

        raise HTTPException(
            status_code=409,
            detail=(
                "This case contains activity history. "
                "Close the case instead of deleting it."
            ),
        )

    display_case_id = f"CASE-{case.id:06d}"

    db.delete(case)
    db.commit()

    return {
        "message": "Case deleted successfully.",
        "case_id": display_case_id,
    }
