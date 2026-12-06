
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    ChatConversation,
    ChatMessage,
    CaseRecord,
    User,
)
from app.security import get_current_user
from app.services.case_activity import log_case_activity


router = APIRouter(
    prefix="/api/conversations",
    tags=["Chat History"],
)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ==========================================
# REQUEST SCHEMAS
# ==========================================

class CreateConversationRequest(BaseModel):
    title: str = Field(default="New conversation", max_length=200)
    language: str = Field(default="English", max_length=30)
    jurisdiction: str = Field(default="India", max_length=100)


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=30)
    jurisdiction: str | None = Field(default=None, max_length=100)


class CreateMessageRequest(BaseModel):
    role: str
    content: str = Field(min_length=1, max_length=30000)
    sources: list[dict[str, str]] = Field(default_factory=list)
    disclaimer: str = ""


class AssignConversationRequest(BaseModel):
    case_id: int = Field(gt=0)


# ==========================================
# OWNERSHIP VALIDATION
# ==========================================

def get_owned_conversation(
    conversation_id: int,
    user_id: int,
    db: Session,
) -> ChatConversation:

    conversation = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.id == conversation_id,
            ChatConversation.owner_id == user_id,
            ChatConversation.case_id.is_(None),
        )
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Standalone conversation not found.",
        )

    return conversation


# ==========================================
# SERIALIZATION
# ==========================================

def serialize_message(message: ChatMessage) -> dict:

    try:
        sources = json.loads(message.sources_json or "[]")

        if not isinstance(sources, list):
            sources = []

    except (json.JSONDecodeError, TypeError):
        sources = []

    return {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "sources": sources,
        "disclaimer": message.disclaimer or "",
        "created_at": message.created_at.isoformat() + "Z",
    }


def serialize_conversation(
    conversation: ChatConversation,
    include_messages: bool = False,
) -> dict:

    result = {
        "id": conversation.id,
        "case_id": conversation.case_id,
        "title": conversation.title,
        "language": conversation.language,
        "jurisdiction": conversation.jurisdiction,
        "created_at": conversation.created_at.isoformat() + "Z",
        "updated_at": conversation.updated_at.isoformat() + "Z",
        "message_count": len(conversation.messages),
    }

    if include_messages:

        ordered_messages = sorted(
            conversation.messages,
            key=lambda item: (item.created_at, item.id),
        )

        result["messages"] = [
            serialize_message(message)
            for message in ordered_messages
        ]

    return result


# ==========================================
# CREATE STANDALONE CONVERSATION
# ==========================================

@router.post("", status_code=201)
def create_conversation(
    payload: CreateConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = ChatConversation(
        owner_id=current_user.id,
        case_id=None,
        title=payload.title.strip() or "New conversation",
        language=payload.language.strip() or "English",
        jurisdiction=payload.jurisdiction.strip() or "India",
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return serialize_conversation(conversation)


# ==========================================
# LIST STANDALONE CONVERSATIONS
# ==========================================

@router.get("")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversations = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.owner_id == current_user.id,
            ChatConversation.case_id.is_(None),
        )
        .order_by(
            ChatConversation.updated_at.desc(),
            ChatConversation.id.desc(),
        )
        .all()
    )

    return {
        "conversations": [
            serialize_conversation(conversation)
            for conversation in conversations
        ]
    }


# ==========================================
# GET CONVERSATION
# ==========================================

@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = get_owned_conversation(
        conversation_id,
        current_user.id,
        db,
    )

    return serialize_conversation(
        conversation,
        include_messages=True,
    )


# ==========================================
# UPDATE CONVERSATION
# ==========================================

@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: int,
    payload: UpdateConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = get_owned_conversation(
        conversation_id,
        current_user.id,
        db,
    )

    changes = payload.model_dump(exclude_unset=True)

    for field, value in changes.items():

        if value is not None and value.strip():
            setattr(conversation, field, value.strip())

    conversation.updated_at = utcnow()

    db.commit()
    db.refresh(conversation)

    return serialize_conversation(conversation)


# ==========================================
# SAVE STANDALONE CHAT MESSAGE
# ==========================================

@router.post("/{conversation_id}/messages", status_code=201)
def add_message(
    conversation_id: int,
    payload: CreateMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = get_owned_conversation(
        conversation_id,
        current_user.id,
        db,
    )

    role = payload.role.strip().lower()
    content = payload.content.strip()

    if role not in {"user", "assistant"}:
        raise HTTPException(
            status_code=422,
            detail="Role must be 'user' or 'assistant'.",
        )

    if not content:
        raise HTTPException(
            status_code=422,
            detail="Message cannot be empty.",
        )

    message = ChatMessage(
        conversation_id=conversation.id,
        role=role,
        content=content,
        sources_json=json.dumps(
            payload.sources,
            ensure_ascii=False,
        ),
        disclaimer=payload.disclaimer,
    )

    db.add(message)

    if (
        role == "user"
        and conversation.title == "New conversation"
    ):
        conversation.title = content.splitlines()[0][:200]

    conversation.updated_at = utcnow()

    db.commit()
    db.refresh(message)

    return serialize_message(message)


# ==========================================
# ASSIGN EXISTING CHAT TO A CASE
# ==========================================

@router.patch("/{conversation_id}/assign-case")
def assign_conversation(
    conversation_id: int,
    payload: AssignConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = get_owned_conversation(
        conversation_id,
        current_user.id,
        db,
    )

    case = (
        db.query(CaseRecord)
        .filter(
            CaseRecord.id == payload.case_id,
            CaseRecord.owner_id == current_user.id,
        )
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Case not found.",
        )

    conversation.case_id = case.id
    conversation.updated_at = utcnow()

    log_case_activity(
        db=db,
        case_id=case.id,
        action="Conversation Assigned",
        description=(
            f"Existing conversation '{conversation.title}' "
            "was assigned to the case."
        ),
        resource_type="conversation",
        resource_id=conversation.id,
    )

    db.commit()
    db.refresh(conversation)

    return {
        "message": "Conversation assigned successfully.",
        "conversation": serialize_conversation(conversation),
    }


# ==========================================
# DELETE STANDALONE CONVERSATION
# ==========================================

@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    conversation = get_owned_conversation(
        conversation_id,
        current_user.id,
        db,
    )

    db.delete(conversation)
    db.commit()

    return None
