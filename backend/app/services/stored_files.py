import logging

from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings

from app.services.storage import (
    StorageError,
    StorageSettings,
    is_cloud_reference,
    upload_file,
    download_file,
    delete_file,
    calculate_hash,
    _object_path,
)


logger = logging.getLogger(__name__)


# ==========================================
# UPLOAD SIZE LIMIT
# ==========================================

def maximum_bytes():

    return settings.max_upload_mb * 1024 * 1024


# ==========================================
# VALIDATE FILE NAME
# ==========================================

def safe_filename(filename):

    name = Path(
        (filename or "document").replace("\\", "/")
    ).name

    if not name or len(name) > 255:

        raise HTTPException(
            422,
            "Invalid or excessively long filename."
        )

    if any(ord(char) < 32 for char in name):

        raise HTTPException(
            422,
            "Invalid filename."
        )

    return name


# ==========================================
# SAVE TEMPORARY UPLOAD
# ==========================================

def save_temporary_file(stream, destination):

    destination = Path(destination)

    total = 0

    try:

        with destination.open("wb") as output:

            while True:

                chunk = stream.read(1024 * 1024)

                if not chunk:
                    break

                total += len(chunk)

                if total > maximum_bytes():

                    raise HTTPException(
                        413,
                        f"File exceeds {settings.max_upload_mb} MB."
                    )

                output.write(chunk)

        if total == 0:

            raise HTTPException(
                400,
                "Uploaded file is empty."
            )

        return destination

    except Exception:

        destination.unlink(missing_ok=True)

        raise


# ==========================================
# VALIDATE LEGACY LOCAL FILE
# ==========================================

def resolve_local_file(
    reference,
    require_exists=True
):

    if not reference or is_cloud_reference(reference):

        raise HTTPException(
            404,
            "Stored local file is unavailable."
        )

    try:

        root = Path(
            settings.upload_dir
        ).resolve()

        path = Path(reference).resolve()

        if path == root or not path.is_relative_to(root):

            raise ValueError()

        if path.exists() and not path.is_file():

            raise ValueError()

    except (OSError, ValueError, RuntimeError):

        raise HTTPException(
            409,
            "Stored file reference is unsafe."
        ) from None

    if require_exists and not path.is_file():

        raise HTTPException(
            404,
            "Stored file is missing."
        )

    return path


# ==========================================
# VALIDATE STORED REFERENCE
# ==========================================

def validate_reference(
    reference,
    owner_id,
    kind
):

    if is_cloud_reference(reference):

        try:

            config = StorageSettings()

            _object_path(
                reference,
                config,
                owner_id,
                kind
            )

        except Exception:

            raise HTTPException(
                409,
                "Invalid cloud storage reference."
            ) from None

    else:

        resolve_local_file(
            reference,
            require_exists=False
        )


# ==========================================
# UPLOAD NEW FILE TO CLOUD
# ==========================================

def upload_to_cloud(
    path,
    owner_id,
    kind,
    digest
):

    try:

        return upload_file(
            path,
            owner_id,
            kind,
            digest
        )

    except StorageError:

        logger.warning(
            "Cloud file upload failed."
        )

        raise HTTPException(
            503,
            "Cloud storage is unavailable. Please retry."
        ) from None


# ==========================================
# READ LOCAL OR CLOUD FILE
# ==========================================

def read_stored_bytes(
    reference,
    owner_id,
    kind
):

    if is_cloud_reference(reference):

        try:

            return download_file(
                reference,
                owner_id,
                kind
            )

        except StorageError:

            raise HTTPException(
                503,
                "Cloud file could not be retrieved."
            ) from None

    path = resolve_local_file(reference)

    try:

        with path.open("rb") as stream:

            data = stream.read(
                maximum_bytes() + 1
            )

    except OSError:

        raise HTTPException(
            503,
            "Stored file could not be read."
        ) from None

    if not data:

        raise HTTPException(
            409,
            "Stored file is empty."
        )

    if len(data) > maximum_bytes():

        raise HTTPException(
            413,
            "Stored file exceeds the permitted size."
        )

    return data


# ==========================================
# CALCULATE STORED FILE FINGERPRINT
# ==========================================

def stored_file_hash(
    reference,
    owner_id,
    kind
):

    data = read_stored_bytes(
        reference,
        owner_id,
        kind
    )

    return calculate_hash(data)


# ==========================================
# DELETE LOCAL OR CLOUD FILE
# ==========================================

def delete_stored_file(
    reference,
    owner_id,
    kind
):

    validate_reference(
        reference,
        owner_id,
        kind
    )

    if is_cloud_reference(reference):

        try:

            return delete_file(
                reference,
                owner_id,
                kind
            )

        except StorageError:

            raise HTTPException(
                503,
                "Cloud file deletion could not be confirmed."
            ) from None

    path = resolve_local_file(
        reference,
        require_exists=False
    )

    try:

        if path.is_file():

            path.unlink()

            return True

        return False

    except OSError:

        raise HTTPException(
            503,
            "Local file deletion failed."
        ) from None


# ==========================================
# CLEAN UP FAILED NEW UPLOAD
# ==========================================

def cleanup_new_upload(
    reference,
    owner_id,
    kind
):

    if not reference:

        return

    try:

        delete_stored_file(
            reference,
            owner_id,
            kind
        )

    except Exception:

        logger.warning(
            "Uncommitted upload requires administrator "
            "cleanup: %s",
            reference
        )