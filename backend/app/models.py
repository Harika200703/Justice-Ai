
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Date,
    ForeignKey,
    Text,
    Boolean,
)
from sqlalchemy.orm import relationship

from app.db import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ==================================================
# USER MODEL
# ==================================================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(
        String(254),
        unique=True,
        index=True,
        nullable=False
    )
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    documents = relationship(
        "LegalDocument",
        back_populates="owner",
        cascade="all, delete-orphan",
    )

    conversations = relationship(
        "ChatConversation",
        back_populates="owner",
        cascade="all, delete-orphan",
    )

    cases = relationship(
        "CaseRecord",
        back_populates="owner",
        cascade="all, delete-orphan",
    )


# ==================================================
# LEGAL DOCUMENT MODEL
# ==================================================

class LegalDocument(Base):
    __tablename__ = "legal_documents"

    id = Column(Integer, primary_key=True, index=True)

    owner_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    case_id = Column(
        Integer,
        ForeignKey("case_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    sha256_hash = Column(String(64), nullable=False, index=True)

    state = Column(
        String(100),
        default="Not specified",
        nullable=False
    )

    extracted_text = Column(Text, nullable=False)
    report_json = Column(Text, nullable=False)

    status = Column(
        String(30),
        default="analysed",
        nullable=False
    )

    blockchain_tx_hash = Column(String(100))
    created_at = Column(DateTime, default=utcnow, nullable=False)

    owner = relationship(
        "User",
        back_populates="documents"
    )

    case = relationship(
        "CaseRecord",
        back_populates="documents"
    )


# ==================================================
# CHAT CONVERSATION MODEL
# ==================================================

class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id = Column(Integer, primary_key=True, index=True)

    owner_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    case_id = Column(
        Integer,
        ForeignKey("case_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title = Column(
        String(200),
        default="New conversation",
        nullable=False
    )

    language = Column(
        String(30),
        default="English",
        nullable=False
    )

    jurisdiction = Column(
        String(100),
        default="India",
        nullable=False
    )

    created_at = Column(DateTime, default=utcnow, nullable=False)

    updated_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    owner = relationship(
        "User",
        back_populates="conversations"
    )

    case = relationship(
        "CaseRecord",
        back_populates="conversations"
    )

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


# ==================================================
# CHAT MESSAGE MODEL
# ==================================================

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("chat_conversations.id"),
        nullable=False,
        index=True,
    )

    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)

    sources_json = Column(
        Text,
        nullable=False,
        default="[]"
    )

    disclaimer = Column(
        Text,
        nullable=False,
        default=""
    )

    created_at = Column(DateTime, default=utcnow, nullable=False)

    conversation = relationship(
        "ChatConversation",
        back_populates="messages",
    )


# ==================================================
# EXTENDED CASE RECORD MODEL
# ==================================================

class CaseRecord(Base):
    __tablename__ = "case_records"

    id = Column(Integer, primary_key=True, index=True)

    owner_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    # Basic case information

    title = Column(String(200), nullable=False)

    case_type = Column(
        String(80),
        default="General",
        nullable=False
    )

    description = Column(Text, default="", nullable=False)

    jurisdiction = Column(String(100), default="India")

    # Court information

    court_name = Column(String(200))
    court_location = Column(String(200))
    official_case_number = Column(String(100))
    cnr_number = Column(String(50))
    judge_name = Column(String(200))

    # Parties involved

    complainant_name = Column(String(200))
    respondent_name = Column(String(200))
    other_parties = Column(Text)

    # Legal representatives

    advocate_name = Column(String(200))
    advocate_contact = Column(String(200))
    assigned_officer = Column(String(200))

    # Case status and priority

    status = Column(
        String(30),
        default="Open",
        nullable=False
    )

    priority = Column(
        String(20),
        default="Medium",
        nullable=False
    )

    # Important dates

    filing_date = Column(Date)
    next_hearing_date = Column(Date)
    deadline_date = Column(Date)

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=utcnow,
        onupdate=utcnow,
        nullable=False
    )

    # Relationships

    owner = relationship(
        "User",
        back_populates="cases"
    )

    documents = relationship(
        "LegalDocument",
        back_populates="case"
    )

    conversations = relationship(
        "ChatConversation",
        back_populates="case"
    )

    evidence = relationship(
        "CaseEvidence",
        back_populates="case",
        cascade="all, delete-orphan"
    )

    timeline = relationship(
        "CaseTimeline",
        back_populates="case",
        cascade="all, delete-orphan"
    )

    tasks = relationship(
        "CaseTask",
        back_populates="case",
        cascade="all, delete-orphan"
    )

    activities = relationship(
        "CaseActivity",
        back_populates="case",
        cascade="all, delete-orphan"
    )

    notes = relationship(
        "CaseNote",
        back_populates="case",
        cascade="all, delete-orphan"
    )


# ==================================================
# CASE EVIDENCE MODEL
# ==================================================

class CaseEvidence(Base):
    __tablename__ = "case_evidence"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("case_records.id"),
        nullable=False,
        index=True
    )

    document_id = Column(
        Integer,
        ForeignKey("legal_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    evidence_type = Column(String(100), default="Document")

    filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)

    sha256_hash = Column(
        String(64),
        nullable=False,
        index=True
    )

    blockchain_tx_hash = Column(String(100))
    contract_address = Column(String(100))
    blockchain_network = Column(String(100))

    blockchain_registered = Column(
        Boolean,
        default=False,
        nullable=False
    )

    verification_status = Column(
        String(30),
        default="Not verified",
        nullable=False
    )

    registered_at = Column(DateTime)
    verified_at = Column(DateTime)

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    case = relationship(
        "CaseRecord",
        back_populates="evidence"
    )

    document = relationship("LegalDocument")


# ==================================================
# CASE TIMELINE MODEL
# ==================================================

class CaseTimeline(Base):
    __tablename__ = "case_timeline"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("case_records.id"),
        nullable=False,
        index=True
    )

    title = Column(String(200), nullable=False)
    description = Column(Text, default="")

    event_type = Column(
        String(80),
        default="General",
        nullable=False
    )

    event_date = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    case = relationship(
        "CaseRecord",
        back_populates="timeline"
    )


# ==================================================
# CASE TASKS AND DEADLINES MODEL
# ==================================================

class CaseTask(Base):
    __tablename__ = "case_tasks"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("case_records.id"),
        nullable=False,
        index=True
    )

    title = Column(String(200), nullable=False)
    description = Column(Text, default="")

    priority = Column(
        String(20),
        default="Medium",
        nullable=False
    )

    status = Column(
        String(30),
        default="Pending",
        nullable=False
    )

    assigned_to = Column(String(200))
    due_date = Column(DateTime)
    completed_at = Column(DateTime)

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=utcnow,
        onupdate=utcnow,
        nullable=False
    )

    case = relationship(
        "CaseRecord",
        back_populates="tasks"
    )


# ==================================================
# CASE ACTIVITY HISTORY MODEL
# ==================================================

class CaseActivity(Base):
    __tablename__ = "case_activities"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("case_records.id"),
        nullable=False,
        index=True
    )

    action = Column(String(100), nullable=False)
    description = Column(Text, default="")

    resource_type = Column(String(50))
    resource_id = Column(Integer)

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    case = relationship(
        "CaseRecord",
        back_populates="activities"
    )


# ==================================================
# CASE NOTES MODEL
# ==================================================

class CaseNote(Base):
    __tablename__ = "case_notes"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("case_records.id"),
        nullable=False,
        index=True
    )

    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)

    created_at = Column(
        DateTime,
        default=utcnow,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=utcnow,
        onupdate=utcnow,
        nullable=False
    )

    case = relationship(
        "CaseRecord",
        back_populates="notes"
    )
