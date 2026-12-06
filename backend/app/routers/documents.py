import json
import logging

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    Query,
)

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db import get_db

from app.models import (
    LegalDocument,
    CaseRecord,
    CaseEvidence,
    User,
)

from app.security import get_current_user

from app.services.text_extractor import (
    extract_text,
    SUPPORTED,
)

from app.services.legal_analysis import analyze_document

from app.services.evidence import (
    sha256_file,
    register_hash_on_chain,
    verify_hash_on_chain,
)

from app.services.case_activity import log_case_activity

from app.services.storage import is_cloud_reference

from app.services.stored_files import (
    safe_filename,
    save_temporary_file,
    upload_to_cloud,
    stored_file_hash,
    validate_reference,
    delete_stored_file,
    cleanup_new_upload,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/documents",
    tags=["documents"],
)


INTEGRITY_NOTE = (
    "A matching fingerprint supports file-integrity checking. "
    "It does not prove truth, authorship, origin, "
    "or court admissibility."
)


# ==========================================
# DOCUMENT ASSIGNMENT SCHEMA
# ==========================================

class DocumentCaseAssignment(BaseModel):

    case_id: int | None = Field(..., gt=0)


# ==========================================
# DOCUMENT SERIALIZATION
# ==========================================

def serialise(document, include_report=False):

    result = {

        "id": document.id,

        "case_id": document.case_id,

        "filename": document.filename,

        "sha256_hash": document.sha256_hash,

        "state": document.state,

        "status": document.status,

        "created_at":
            document.created_at.isoformat() + "Z",

        "blockchain_tx_hash":
            document.blockchain_tx_hash,

        "storage_type": (
            "cloud"
            if is_cloud_reference(document.stored_path)
            else "local"
        ),

    }

    if include_report:

        result["report"] = json.loads(
            document.report_json
        )

    return result


# ==========================================
# DOCUMENT OWNERSHIP
# ==========================================

def get_owned_document(
    document_id,
    user,
    db,
    lock=False
):

    query = db.query(LegalDocument).filter(

        LegalDocument.id == document_id,

        LegalDocument.owner_id == user.id,

    )

    if lock:

        query = query.with_for_update()

    document = query.first()

    if not document:

        raise HTTPException(
            404,
            "Document not found."
        )

    return document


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
# CHECK EVIDENCE ASSOCIATION
# ==========================================

def document_has_evidence(document, db):

    return (

        db.query(CaseEvidence)

        .filter(
            CaseEvidence.document_id == document.id
        )

        .first()

        is not None

    )


# ==========================================
# UPLOAD AND ANALYSE DOCUMENT
# ==========================================

@router.post("/analyze")
async def upload_analyse(

    file: UploadFile = File(...),

    state: str = Form("Not specified"),

    case_id: int | None = Form(None),

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    reference = None

    commit_started = False

    committed = False

    owner_id = user.id

    try:

        name = safe_filename(file.filename)

        ext = Path(name).suffix.lower()

        if ext not in SUPPORTED:

            raise HTTPException(
                415,
                "Upload PDF, DOCX, or TXT."
            )

        # Validate case ownership.

        if case_id is not None:

            case = get_owned_case(
                case_id,
                user,
                db
            )

            if (
                not state.strip()
                or state == "Not specified"
            ):

                state = (
                    case.jurisdiction
                    or "Not specified"
                )

        state = state.strip() or "Not specified"

        if len(state) > 100:

            raise HTTPException(
                422,
                "State must not exceed 100 characters."
            )

        # Release the current database transaction
        # before lengthy analysis and cloud operations.

        db.rollback()

        with TemporaryDirectory(
            prefix="justice-ai-"
        ) as folder:

            temporary = Path(folder) / f"document{ext}"

            # Save only a temporary working copy.

            await run_in_threadpool(
                save_temporary_file,
                file.file,
                temporary
            )

            # Extract document text.

            try:

                extracted_text = await run_in_threadpool(
                    extract_text,
                    str(temporary)
                )

            except ValueError as exc:

                raise HTTPException(
                    422,
                    str(exc)
                ) from None

            if not extracted_text.strip():

                raise HTTPException(
                    422,
                    "No readable text was extracted."
                )

            # Calculate the original SHA-256 fingerprint.

            digest = await run_in_threadpool(
                sha256_file,
                str(temporary)
            )

            # Run existing AI analysis.

            try:

                report = await analyze_document(
                    name,
                    state,
                    extracted_text
                )

            except Exception as exc:

                logger.warning(
                    "Document AI analysis failed: %s",
                    type(exc).__name__
                )

                raise HTTPException(
                    502,
                    "Document AI analysis failed. "
                    "Please retry."
                ) from None

            analysis_completed = (
                report.get("analysis_mode") == "ai"
            )

            # Upload the original bytes to Supabase.

            reference = await run_in_threadpool(

                upload_to_cloud,

                temporary,

                owner_id,

                "documents",

                digest

            )

        # Temporary local file is now removed.

        # Recheck case ownership before saving the record.

        if case_id is not None:

            get_owned_case(
                case_id,
                user,
                db,
                lock=True
            )

        document = LegalDocument(

            owner_id=owner_id,

            case_id=case_id,

            filename=name,

            stored_path=reference,

            sha256_hash=digest,

            state=state,

            extracted_text=extracted_text[:1000000],

            report_json=json.dumps(
                report,
                ensure_ascii=False
            ),

            status=(
                "analysed"
                if analysis_completed
                else "analysis_unavailable"
            ),

        )

        db.add(document)

        db.flush()

        # Preserve existing case activity records.

        if case_id is not None:

            log_case_activity(

                db=db,

                case_id=case_id,

                action="Document Uploaded",

                description=(
                    f"Document '{name}' was "
                    "uploaded to the case."
                ),

                resource_type="document",

                resource_id=document.id,

            )

            log_case_activity(

                db=db,

                case_id=case_id,

                action=(
                    "Analysis Completed"
                    if analysis_completed
                    else "Analysis Unavailable"
                ),

                description=(
                    f"AI legal analysis completed for '{name}'."
                    if analysis_completed
                    else f"AI analysis unavailable for '{name}'."
                ),

                resource_type="document",

                resource_id=document.id,

            )

        commit_started = True

        db.commit()

        committed = True

        db.refresh(document)

        return {

            **serialise(document, True),

            "blockchain": {

                "registered": False,

                "reason": (
                    "The original file is stored privately "
                    "in cloud storage. Register its fingerprint "
                    "using the evidence integrity controls."
                ),

            },

        }

    except Exception:

        db.rollback()

        if reference and not commit_started:

            await run_in_threadpool(

                cleanup_new_upload,

                reference,

                owner_id,

                "documents"

            )

        elif reference and not committed:

            # Preserve the object if the database commit
            # outcome is uncertain.

            logger.warning(
                "Cloud upload requires database reconciliation: %s",
                reference
            )

        raise

    finally:

        await file.close()


# ==========================================
# LIST DOCUMENTS
# ==========================================

@router.get("")
def list_documents(

    case_id: int | None = Query(None, gt=0),

    standalone: bool = Query(False),

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    query = db.query(LegalDocument).filter(
        LegalDocument.owner_id == user.id
    )

    if case_id is not None and standalone:

        raise HTTPException(
            422,
            "Select either a case or standalone documents."
        )

    if case_id is not None:

        get_owned_case(
            case_id,
            user,
            db
        )

        query = query.filter(
            LegalDocument.case_id == case_id
        )

    elif standalone:

        query = query.filter(
            LegalDocument.case_id.is_(None)
        )

    documents = (

        query.order_by(

            LegalDocument.created_at.desc(),

            LegalDocument.id.desc(),

        )

        .limit(100)

        .all()

    )

    return [
        serialise(document)
        for document in documents
    ]


# ==========================================
# GET DOCUMENT AND SAVED ANALYSIS
# ==========================================

@router.get("/{document_id}")
def get_document(

    document_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    document = get_owned_document(
        document_id,
        user,
        db
    )

    return serialise(
        document,
        True
    )


# ==========================================
# ASSIGN OR REMOVE DOCUMENT FROM CASE
# ==========================================

@router.patch("/{document_id}/assign-case")
def assign_document_to_case(

    document_id: int,

    payload: DocumentCaseAssignment,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    document = get_owned_document(

        document_id,

        user,

        db,

        lock=True

    )

    previous_case_id = document.case_id

    new_case_id = payload.case_id

    previous_case = None

    new_case = None

    if previous_case_id is not None:

        previous_case = get_owned_case(
            previous_case_id,
            user,
            db
        )

    if new_case_id is not None:

        new_case = get_owned_case(
            new_case_id,
            user,
            db,
            lock=True
        )

    if previous_case_id == new_case_id:

        return {

            "message": (
                "Document case association "
                "is already up to date."
            ),

            "document": serialise(
                document,
                True
            ),

        }

    if document_has_evidence(document, db):

        raise HTTPException(
            409,
            "This document is linked to case evidence "
            "and cannot be reassigned."
        )

    document.case_id = new_case_id

    if previous_case is not None:

        log_case_activity(

            db=db,

            case_id=previous_case.id,

            action="Document Removed",

            description=(
                f"Document '{document.filename}' "
                "was removed from the case."
            ),

            resource_type="document",

            resource_id=document.id,

        )

    if new_case is not None:

        log_case_activity(

            db=db,

            case_id=new_case.id,

            action="Document Assigned",

            description=(
                f"Existing document '{document.filename}' "
                "was assigned to the case."
            ),

            resource_type="document",

            resource_id=document.id,

        )

    db.commit()

    db.refresh(document)

    return {

        "message": (

            "Document assigned to case successfully."

            if new_case_id is not None

            else "Document returned to standalone storage."

        ),

        "document": serialise(document, True),

    }


# ==========================================
# DELETE DOCUMENT
# ==========================================

@router.delete("/{document_id}")
def delete_document(

    document_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    document = get_owned_document(

        document_id,

        user,

        db,

        lock=True

    )

    owner_id = user.id

    if document_has_evidence(document, db):

        raise HTTPException(
            409,
            "This document is linked to case evidence "
            "and cannot be deleted."
        )

    has_recorded_transaction = bool(
        document.blockchain_tx_hash
    )

    if (
        has_recorded_transaction
        and document.case_id is not None
    ):

        raise HTTPException(
            409,
            "Remove the registered document from its "
            "case before deleting it."
        )

    if document.case_id is not None:

        get_owned_case(
            document.case_id,
            user,
            db
        )

    reference = document.stored_path

    validate_reference(
        reference,
        owner_id,
        "documents"
    )

    # Prevent deletion of a shared evidence file.

    shared_evidence = (

        db.query(CaseEvidence)

        .filter(
            CaseEvidence.stored_path == reference
        )

        .first()

    )

    if shared_evidence:

        raise HTTPException(
            409,
            "This file is used by a case evidence record."
        )

    shared_document = (

        db.query(LegalDocument)

        .filter(

            LegalDocument.stored_path == reference,

            LegalDocument.id != document.id,

        )

        .first()

    )

    if shared_document:

        raise HTTPException(
            409,
            "This file is used by another document record."
        )

    try:

        if document.case_id is not None:

            log_case_activity(

                db=db,

                case_id=document.case_id,

                action="Document Deleted",

                description=(
                    f"Document '{document.filename}' "
                    "was deleted."
                ),

                resource_type="document",

                resource_id=document.id,

            )

        db.delete(document)

        db.commit()

    except Exception:

        db.rollback()

        raise HTTPException(
            500,
            "Could not delete the document."
        ) from None

    # Delete the stored file only after database
    # deletion has successfully committed.

    file_deleted = False

    file_cleanup_failed = False

    try:

        file_deleted = delete_stored_file(

            reference,

            owner_id,

            "documents"

        )

    except Exception:

        file_cleanup_failed = True

        logger.warning(
            "Deleted document requires file cleanup: %s",
            reference
        )

    if file_cleanup_failed:

        message = (
            "Document record and analysis deleted, "
            "but file removal could not be confirmed. "
            "Contact the administrator for cleanup."
        )

    else:

        message = (
            "Document and analysis deleted successfully."
        )

    if has_recorded_transaction:

        message += (
            " Existing blockchain fingerprints and "
            "transaction history remain on-chain."
        )

    return {

        "message": message,

        "document_id": document_id,

        "file_deleted": file_deleted,

        "file_cleanup_failed": file_cleanup_failed,

        "blockchain_transaction_recorded":
            has_recorded_transaction,

    }


# ==========================================
# VERIFY DOCUMENT INTEGRITY
# ==========================================

@router.post("/{document_id}/verify-integrity")
def verify_integrity(

    document_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    document = get_owned_document(
        document_id,
        user,
        db,
        lock=True
    )

    if document.case_id is not None:

        get_owned_case(
            document.case_id,
            user,
            db
        )

    current_hash = stored_file_hash(

        document.stored_path,

        user.id,

        "documents"

    )

    local_matches = (
        current_hash == document.sha256_hash
    )

    if local_matches:

        blockchain = verify_hash_on_chain(
            document.sha256_hash
        )

    else:

        blockchain = {

            "checked": False,

            "matches": None,

            "reason": (
                "Blockchain check skipped because "
                "the stored file fingerprint changed."
            ),

        }

    blockchain_matches = (

        blockchain.get("checked") is True

        and blockchain.get("matches") is True

    )

    if not local_matches:

        verification_result = (
            "Stored file fingerprint does not match."
        )

    elif blockchain_matches:

        verification_result = (
            "Stored file fingerprint matches and "
            "hash was found on the configured chain."
        )

    elif blockchain.get("checked") is True:

        verification_result = (
            "Stored file fingerprint matches, "
            "but hash was not found on the configured chain."
        )

    else:

        verification_result = (
            "Stored file fingerprint matches. "
            "Blockchain verification unavailable."
        )

    if document.case_id is not None:

        log_case_activity(

            db=db,

            case_id=document.case_id,

            action="Integrity Checked",

            description=(
                f"'{document.filename}': "
                f"{verification_result}"
            ),

            resource_type="document",

            resource_id=document.id,

        )

        db.commit()

    return {

        "document_id": document.id,

        "case_id": document.case_id,

        "filename": document.filename,

        # Retain the existing frontend response field.

        "local_sha256_matches": local_matches,

        "stored_sha256": document.sha256_hash,

        "current_sha256": current_hash,

        "blockchain": blockchain,

        "blockchain_tx_hash": (

            document.blockchain_tx_hash

            or blockchain.get("transaction_hash")

        ),

        "storage_type": (

            "cloud"

            if is_cloud_reference(document.stored_path)

            else "local"

        ),

        "note": INTEGRITY_NOTE,

    }


# ==========================================
# REGISTER DOCUMENT FINGERPRINT
# ==========================================

@router.post("/{document_id}/register-evidence")
def register_evidence(

    document_id: int,

    user: User = Depends(get_current_user),

    db: Session = Depends(get_db),

):

    document = get_owned_document(
        document_id,
        user,
        db,
        lock=True
    )

    if document.case_id is not None:

        get_owned_case(
            document.case_id,
            user,
            db
        )

    current_hash = stored_file_hash(

        document.stored_path,

        user.id,

        "documents"

    )

    if current_hash != document.sha256_hash:

        raise HTTPException(
            409,
            "Stored file integrity check failed. "
            "Evidence was not registered."
        )

    result = register_hash_on_chain(
        document.sha256_hash
    )

    confirmed = bool(

        result.get("registered")

        or result.get("already_registered")

    )

    transaction_hash = result.get(
        "transaction_hash"
    )

    if confirmed and transaction_hash:

        document.blockchain_tx_hash = transaction_hash

    if document.case_id is not None:

        if result.get("registered"):

            action = "Evidence Registered"

            description = (
                f"Fingerprint of '{document.filename}' "
                "was registered on the blockchain."
            )

        elif result.get("already_registered"):

            action = "Evidence Already Registered"

            description = (
                f"Fingerprint of '{document.filename}' "
                "was already present on the blockchain."
            )

        else:

            action = "Evidence Registration Unsuccessful"

            description = (
                f"Blockchain registration was not confirmed "
                f"for '{document.filename}'."
            )

        log_case_activity(

            db=db,

            case_id=document.case_id,

            action=action,

            description=description,

            resource_type="document",

            resource_id=document.id,

        )

    try:

        db.commit()

        db.refresh(document)

    except Exception:

        db.rollback()

        raise HTTPException(
            500,
            "The blockchain result was returned, "
            "but the database update failed."
        ) from None

    return {

        **result,

        "document_id": document.id,

        "case_id": document.case_id,

        "filename": document.filename,

        "sha256_hash": document.sha256_hash,

        "blockchain_tx_hash":
            document.blockchain_tx_hash,

    }