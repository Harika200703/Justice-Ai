import logging

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)

from pydantic import BaseModel, Field

from sqlalchemy.orm import Session

from app.db import get_db

from app.models import (
    CaseRecord,
    CaseEvidence,
    LegalDocument,
    User,
)

from app.security import get_current_user

from app.services.case_activity import log_case_activity

from app.services.evidence import (
    sha256_file,
    register_hash_on_chain,
    verify_hash_on_chain,
    _contract,
)

from app.services.storage import (
    is_cloud_reference,
    calculate_hash,
)

from app.services.stored_files import (
    safe_filename,
    save_temporary_file,
    upload_to_cloud,
    read_stored_bytes,
    stored_file_hash,
    cleanup_new_upload,
)


logger = logging.getLogger(__name__)


router = APIRouter(

    prefix="/api/case-evidence",

    tags=["Case Evidence"],

)


SUPPORTED_EXTENSIONS = {

    ".pdf", ".docx", ".txt",

    ".jpg", ".jpeg", ".png", ".webp",

    ".mp3", ".wav", ".m4a",

    ".mp4", ".mov",

    ".csv", ".xlsx",

}


INTEGRITY_NOTE = (

    "A matching fingerprint supports file integrity. "

    "It does not establish truth, authorship, "

    "origin or court admissibility."

)


# ==========================================
# DATE HELPERS
# ==========================================

def utcnow():

    return datetime.now(
        timezone.utc
    ).replace(tzinfo=None)


def format_datetime(value):

    return value.isoformat() + "Z" if value else None


# ==========================================
# REQUEST SCHEMA
# ==========================================

class ImportEvidenceRequest(BaseModel):

    document_id: int = Field(gt=0)

    title: str = Field(
        default="",
        max_length=200
    )

    description: str = Field(
        default="",
        max_length=10000
    )

    evidence_type: str = Field(
        default="Document",
        max_length=100
    )


# ==========================================
# CASE OWNERSHIP
# ==========================================

def get_owned_case(
    case_id,
    user,
    db,
    lock=False
):

    query = db.query(CaseRecord).filter(

        CaseRecord.id == case_id,

        CaseRecord.owner_id == user.id,

    )

    if lock:

        query = query.with_for_update()

    case = query.first()

    if not case:

        raise HTTPException(
            404,
            "Case not found."
        )

    return case


# ==========================================
# EVIDENCE OWNERSHIP
# ==========================================

def get_owned_evidence(
    case_id,
    evidence_id,
    user,
    db,
    lock=False
):

    get_owned_case(
        case_id,
        user,
        db
    )

    query = db.query(CaseEvidence).filter(

        CaseEvidence.id == evidence_id,

        CaseEvidence.case_id == case_id,

    )

    if lock:

        query = query.with_for_update()

    evidence = query.first()

    if not evidence:

        raise HTTPException(
            404,
            "Evidence not found."
        )

    return evidence


# ==========================================
# SERIALIZE EVIDENCE
# ==========================================

def serialize_evidence(evidence):

    return {

        "id": evidence.id,

        "evidence_id": f"EVD-{evidence.id:06d}",

        "case_id": evidence.case_id,

        "document_id": evidence.document_id,

        "title": evidence.title,

        "description": evidence.description,

        "evidence_type": evidence.evidence_type,

        "filename": evidence.filename,

        "sha256_hash": evidence.sha256_hash,

        "blockchain_tx_hash":
            evidence.blockchain_tx_hash,

        "blockchain_registered":
            evidence.blockchain_registered,

        "contract_address":
            evidence.contract_address,

        "blockchain_network":
            evidence.blockchain_network,

        "verification_status":
            evidence.verification_status,

        "registered_at":
            format_datetime(evidence.registered_at),

        "verified_at":
            format_datetime(evidence.verified_at),

        "created_at":
            format_datetime(evidence.created_at),

        "storage_type": (

            "cloud"

            if is_cloud_reference(evidence.stored_path)

            else "local"

        ),

    }


# ==========================================
# VALIDATE EVIDENCE FILENAME
# ==========================================

def validate_filename(filename):

    name = safe_filename(filename)

    extension = Path(name).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:

        raise HTTPException(
            415,
            "Unsupported evidence file format."
        )

    return name, extension


# ==========================================
# CREATE EVIDENCE RECORD
# ==========================================

def create_evidence_record(

    db,

    case_id,

    owner_id,

    filename,

    reference,

    digest,

    title,

    description,

    evidence_type,

    document_id=None,

    action="Evidence Uploaded",

):

    commit_started = False

    committed = False

    try:

        evidence = CaseEvidence(

            case_id=case_id,

            document_id=document_id,

            title=title.strip() or filename[:200],

            description=description.strip(),

            evidence_type=(
                evidence_type.strip()
                or "Document"
            ),

            filename=filename,

            stored_path=reference,

            sha256_hash=digest,

            blockchain_registered=False,

            verification_status="Not verified",

        )

        db.add(evidence)

        db.flush()

        log_case_activity(

            db=db,

            case_id=case_id,

            action=action,

            description=(
                f"Evidence '{evidence.title}' was added."
            ),

            resource_type="evidence",

            resource_id=evidence.id,

        )

        commit_started = True

        db.commit()

        committed = True

        db.refresh(evidence)

        return serialize_evidence(evidence)

    except Exception:

        db.rollback()

        if not commit_started:

            cleanup_new_upload(

                reference,

                owner_id,

                "evidence"

            )

        elif not committed:

            logger.warning(
                "Cloud evidence requires database reconciliation: %s",
                reference
            )

        raise


# ==========================================
# LIST CASE EVIDENCE
# ==========================================

@router.get("/{case_id}")
def list_evidence(

    case_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    get_owned_case(
        case_id,
        user,
        db
    )

    records = (

        db.query(CaseEvidence)

        .filter(
            CaseEvidence.case_id == case_id
        )

        .order_by(

            CaseEvidence.created_at.desc(),

            CaseEvidence.id.desc(),

        )

        .all()

    )

    return {

        "total": len(records),

        "registered": sum(
            bool(item.blockchain_registered)
            for item in records
        ),

        "verified": sum(
            item.verification_status == "Verified"
            for item in records
        ),

        "evidence": [

            serialize_evidence(item)

            for item in records

        ],

    }


# ==========================================
# UPLOAD INDEPENDENT EVIDENCE
# ==========================================

@router.post(
    "/{case_id}/upload",
    status_code=201
)
def upload_evidence(

    case_id: int,

    file: UploadFile = File(...),

    title: str = Form(..., max_length=200),

    description: str = Form(
        "",
        max_length=10000
    ),

    evidence_type: str = Form(
        "Document",
        max_length=100
    ),

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    owner_id = user.id

    reference = None

    record_creation_started = False

    try:

        get_owned_case(
            case_id,
            user,
            db
        )

        if not title.strip():

            raise HTTPException(
                422,
                "Evidence title is required."
            )

        filename, extension = validate_filename(
            file.filename
        )

        db.rollback()

        with TemporaryDirectory(
            prefix="justice-ai-evidence-"
        ) as folder:

            temporary = (

                Path(folder)

                / f"evidence{extension}"

            )

            save_temporary_file(

                file.file,

                temporary

            )

            digest = sha256_file(
                str(temporary)
            )

            reference = upload_to_cloud(

                temporary,

                owner_id,

                "evidence",

                digest

            )

        # Recheck case ownership after the cloud upload.

        get_owned_case(

            case_id,

            user,

            db,

            lock=True

        )

        record_creation_started = True

        return create_evidence_record(

            db=db,

            case_id=case_id,

            owner_id=owner_id,

            filename=filename,

            reference=reference,

            digest=digest,

            title=title,

            description=description,

            evidence_type=evidence_type,

        )

    except Exception:

        db.rollback()

        if reference and not record_creation_started:

            cleanup_new_upload(

                reference,

                owner_id,

                "evidence"

            )

        raise

    finally:

        file.file.close()


# ==========================================
# IMPORT EXISTING DOCUMENT AS EVIDENCE
# ==========================================

@router.post(
    "/{case_id}/import-document",
    status_code=201
)
def import_document(

    case_id: int,

    payload: ImportEvidenceRequest,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    owner_id = user.id

    reference = None

    record_creation_started = False

    try:

        get_owned_case(
            case_id,
            user,
            db
        )

        # Lock the owned document while importing.
        # This prevents another import or reassignment
        # through the updated document routes.

        document = (

            db.query(LegalDocument)

            .filter(

                LegalDocument.id == payload.document_id,

                LegalDocument.case_id == case_id,

                LegalDocument.owner_id == owner_id,

            )

            .with_for_update()

            .first()

        )

        if not document:

            raise HTTPException(
                404,
                "Document not found in this case."
            )

        existing = (

            db.query(CaseEvidence)

            .filter(

                CaseEvidence.case_id == case_id,

                CaseEvidence.document_id == document.id,

            )

            .first()

        )

        if existing:

            raise HTTPException(
                409,
                "This document has already "
                "been imported as evidence."
            )

        filename, extension = validate_filename(
            document.filename
        )

        # Retrieve the original document from
        # Supabase or the legacy local directory.

        original_data = read_stored_bytes(

            document.stored_path,

            owner_id,

            "documents"

        )

        digest = calculate_hash(
            original_data
        )

        if digest != document.sha256_hash:

            raise HTTPException(
                409,
                "The document no longer matches "
                "its original fingerprint."
            )

        # Create an independent evidence copy.

        with TemporaryDirectory(
            prefix="justice-ai-import-"
        ) as folder:

            temporary = (

                Path(folder)

                / f"evidence{extension}"

            )

            temporary.write_bytes(
                original_data
            )

            reference = upload_to_cloud(

                temporary,

                owner_id,

                "evidence",

                digest

            )

        get_owned_case(

            case_id,

            user,

            db,

            lock=True

        )

        record_creation_started = True

        return create_evidence_record(

            db=db,

            case_id=case_id,

            owner_id=owner_id,

            filename=filename,

            reference=reference,

            digest=digest,

            title=payload.title,

            description=payload.description,

            evidence_type=payload.evidence_type,

            document_id=document.id,

            action="Document Imported as Evidence",

        )

    except Exception:

        db.rollback()

        if reference and not record_creation_started:

            cleanup_new_upload(

                reference,

                owner_id,

                "evidence"

            )

        raise


# ==========================================
# VIEW INDIVIDUAL EVIDENCE
# ==========================================

@router.get("/{case_id}/{evidence_id}")
def get_evidence(

    case_id: int,

    evidence_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    evidence = get_owned_evidence(

        case_id,

        evidence_id,

        user,

        db,

    )

    return serialize_evidence(evidence)


# ==========================================
# BLOCKCHAIN NETWORK INFORMATION
# ==========================================

def chain_information():

    w3, contract = _contract()

    return {

        "network":
            "Chain ID " + str(w3.eth.chain_id),

        "contract_address":
            contract.address,

    }


# ==========================================
# VALIDATE BLOCKCHAIN IDENTITY
# ==========================================

def check_chain_identity(evidence, chain):

    if (

        evidence.blockchain_network

        and evidence.blockchain_network != chain["network"]

    ):

        raise HTTPException(
            409,
            "The configured blockchain network has changed."
        )

    if (

        evidence.contract_address

        and evidence.contract_address.lower()

        != chain["contract_address"].lower()

    ):

        raise HTTPException(
            409,
            "The configured evidence contract has changed."
        )


# ==========================================
# SAVE BLOCKCHAIN METADATA
# ==========================================

def save_chain_metadata(
    evidence,
    result,
    chain
):

    evidence.blockchain_registered = True

    evidence.blockchain_network = chain["network"]

    evidence.contract_address = chain["contract_address"]

    if result.get("transaction_hash"):

        evidence.blockchain_tx_hash = (
            result["transaction_hash"]
        )

    timestamp = result.get("registered_at")

    if timestamp:

        evidence.registered_at = (

            datetime.fromtimestamp(

                int(timestamp),

                tz=timezone.utc

            )

            .replace(tzinfo=None)

        )


# ==========================================
# REGISTER EVIDENCE ON BLOCKCHAIN
# ==========================================

@router.post("/{case_id}/{evidence_id}/register")
def register_evidence(

    case_id: int,

    evidence_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    evidence = get_owned_evidence(

        case_id,

        evidence_id,

        user,

        db,

        lock=True

    )

    # Verify actual stored bytes before registration.

    current_hash = stored_file_hash(

        evidence.stored_path,

        user.id,

        "evidence"

    )

    if current_hash != evidence.sha256_hash:

        evidence.verification_status = "Local mismatch"

        evidence.verified_at = utcnow()

        log_case_activity(

            db=db,

            case_id=case_id,

            action="Evidence Registration Blocked",

            description="Stored file fingerprint mismatch.",

            resource_type="evidence",

            resource_id=evidence.id,

        )

        db.commit()

        raise HTTPException(
            409,
            "Evidence integrity check failed. "
            "Registration blocked."
        )

    try:

        chain = chain_information()

    except Exception:

        raise HTTPException(
            503,
            "Blockchain is unavailable. "
            "Stored evidence remains saved."
        ) from None

    check_chain_identity(
        evidence,
        chain
    )

    result = register_hash_on_chain(
        evidence.sha256_hash
    )

    confirmed = bool(

        result.get("registered")

        or result.get("already_registered")

    )

    if confirmed:

        save_chain_metadata(

            evidence,

            result,

            chain

        )

        evidence.verification_status = "Registered"

    else:

        evidence.verification_status = (
            "Registration unconfirmed"
        )

    log_case_activity(

        db=db,

        case_id=case_id,

        action=(

            "Evidence Registered"

            if confirmed

            else "Evidence Registration Unconfirmed"

        ),

        description=(

            f"Blockchain registration requested "
            f"for '{evidence.title}'. "

            f"Confirmed: {confirmed}."

        ),

        resource_type="evidence",

        resource_id=evidence.id,

    )

    db.commit()

    db.refresh(evidence)

    return {

        "confirmed": confirmed,

        "blockchain": result,

        "evidence": serialize_evidence(evidence),

        "note": INTEGRITY_NOTE,

    }


# ==========================================
# VERIFY EVIDENCE INTEGRITY
# ==========================================

@router.post("/{case_id}/{evidence_id}/verify")
def verify_evidence(

    case_id: int,

    evidence_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    evidence = get_owned_evidence(

        case_id,

        evidence_id,

        user,

        db,

        lock=True

    )

    current_hash = stored_file_hash(

        evidence.stored_path,

        user.id,

        "evidence"

    )

    local_matches = (
        current_hash == evidence.sha256_hash
    )

    blockchain = {

        "checked": False,

        "matches": None,

    }

    if not local_matches:

        verification_status = "Local mismatch"

        blockchain["reason"] = (
            "Blockchain check skipped because "
            "the stored file changed."
        )

    else:

        try:

            chain = chain_information()

        except Exception:

            verification_status = "Blockchain unavailable"

            blockchain["reason"] = (
                "The stored file fingerprint matches, "
                "but blockchain is unavailable."
            )

        else:

            try:

                check_chain_identity(
                    evidence,
                    chain
                )

            except HTTPException as exc:

                verification_status = "Chain mismatch"

                blockchain["reason"] = exc.detail

            else:

                blockchain = verify_hash_on_chain(
                    evidence.sha256_hash
                )

                if (

                    blockchain.get("checked") is True

                    and blockchain.get("matches") is True

                ):

                    verification_status = "Verified"

                    save_chain_metadata(

                        evidence,

                        blockchain,

                        chain

                    )

                elif blockchain.get("checked") is True:

                    verification_status = "Not on chain"

                else:

                    verification_status = "Blockchain unavailable"

    evidence.verification_status = verification_status

    evidence.verified_at = utcnow()

    log_case_activity(

        db=db,

        case_id=case_id,

        action="Evidence Integrity Checked",

        description=(

            f"Evidence '{evidence.title}': "

            f"{verification_status}. "

            f"Stored file fingerprint matches: {local_matches}."

        ),

        resource_type="evidence",

        resource_id=evidence.id,

    )

    db.commit()

    db.refresh(evidence)

    return {

        # Preserve existing frontend compatibility.

        "local_sha256_matches": local_matches,

        "stored_sha256": evidence.sha256_hash,

        "current_sha256": current_hash,

        "verification_status": verification_status,

        "blockchain": blockchain,

        "evidence": serialize_evidence(evidence),

        "note": INTEGRITY_NOTE,

    }