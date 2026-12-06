import hashlib
import logging
import re

from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import SecretStr

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from supabase import create_client

from app.core.config import settings


logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parents[2]


# ==========================================
# STORAGE CONFIGURATION
# ==========================================

class StorageSettings(BaseSettings):

    supabase_url: str
    supabase_secret_key: SecretStr
    supabase_bucket: str

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


class StorageError(RuntimeError):
    pass


# ==========================================
# CONNECT TO PRIVATE STORAGE
# ==========================================

def _connect():

    try:

        config = StorageSettings()

        parsed = urlsplit(config.supabase_url)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".supabase.co")
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):

            raise StorageError(
                "Invalid Supabase project URL."
            )

        if not re.fullmatch(
            r"[a-zA-Z0-9_-]+",
            config.supabase_bucket
        ):

            raise StorageError(
                "Invalid storage bucket name."
            )

        client = create_client(
            config.supabase_url.rstrip("/"),
            config.supabase_secret_key.get_secret_value()
        )

        info = client.storage.get_bucket(
            config.supabase_bucket
        )

        if info.public is not False:

            raise StorageError(
                "The document storage bucket must be private."
            )

        bucket = client.storage.from_(
            config.supabase_bucket
        )

        return config, bucket

    except StorageError:

        raise

    except Exception:

        raise StorageError(
            "Cloud storage connection failed."
        ) from None


# ==========================================
# STORAGE REFERENCE VALIDATION
# ==========================================

def _validate_owner(owner_id):

    if type(owner_id) is not int or owner_id <= 0:

        raise StorageError(
            "Invalid storage owner."
        )


def _validate_kind(kind):

    if kind not in ("documents", "evidence"):

        raise StorageError(
            "Invalid storage category."
        )


def is_cloud_reference(reference):

    return (
        isinstance(reference, str)
        and reference.startswith("supabase://")
    )


def _object_path(reference, config, owner_id, kind):

    _validate_owner(owner_id)
    _validate_kind(kind)

    if not is_cloud_reference(reference):

        raise StorageError(
            "Invalid cloud storage reference."
        )

    prefix = (
        f"supabase://{config.supabase_bucket}/"
    )

    if not reference.startswith(prefix):

        raise StorageError(
            "Storage bucket does not match."
        )

    path = reference[len(prefix):]

    expected_pattern = (
        rf"justice-ai/{kind}/{owner_id}/"
        r"[a-f0-9]{32}"
    )

    if not re.fullmatch(
        expected_pattern,
        path
    ):

        raise StorageError(
            "Invalid storage object reference."
        )

    return path


# ==========================================
# SHA-256 FINGERPRINT
# ==========================================

def calculate_hash(data):

    return hashlib.sha256(data).hexdigest()


def _validate_hash(expected_hash):

    if not isinstance(expected_hash, str):

        raise StorageError(
            "Invalid SHA-256 fingerprint."
        )

    if not re.fullmatch(
        r"[a-fA-F0-9]{64}",
        expected_hash
    ):

        raise StorageError(
            "Invalid SHA-256 fingerprint."
        )

    return expected_hash.lower()


# ==========================================
# MAXIMUM FILE SIZE
# ==========================================

def _maximum_bytes():

    return int(settings.max_upload_mb) * 1024 * 1024


# ==========================================
# UPLOAD FILE TO SUPABASE
# ==========================================

def upload_file(
    local_path,
    owner_id,
    kind,
    expected_hash
):

    _validate_owner(owner_id)
    _validate_kind(kind)

    expected_hash = _validate_hash(
        expected_hash
    )

    path = Path(local_path)

    try:

        with path.open("rb") as stream:

            data = stream.read(
                _maximum_bytes() + 1
            )

    except OSError:

        raise StorageError(
            "Could not read the local file."
        ) from None

    if not data:

        raise StorageError(
            "Empty files cannot be uploaded."
        )

    if len(data) > _maximum_bytes():

        raise StorageError(
            "File exceeds the permitted upload size."
        )

    original_hash = calculate_hash(data)

    if original_hash != expected_hash:

        raise StorageError(
            "Original file fingerprint does not match."
        )

    config, bucket = _connect()

    # Generate a random storage identifier.
    # Do not expose original filenames in object paths.

    object_path = (
        f"justice-ai/{kind}/{owner_id}/"
        f"{uuid4().hex}"
    )

    try:

        bucket.upload(

            path=object_path,

            file=data,

            file_options={

                "content-type": "application/octet-stream",

                "cache-control": "0",

                "upsert": "false",

            }

        )

        # Download the uploaded file and verify integrity.

        downloaded = bucket.download(
            object_path
        )

        if (
            downloaded != data
            or calculate_hash(downloaded) != expected_hash
        ):

            raise StorageError(
                "Cloud file integrity verification failed."
            )

        return (
            f"supabase://{config.supabase_bucket}/"
            f"{object_path}"
        )

    except Exception:

        # Clean up this newly generated object if
        # upload or verification did not complete.

        try:

            bucket.remove([object_path])

        except Exception:

            logger.warning(
                "Temporary cloud object cleanup failed."
            )

        raise StorageError(
            "Cloud upload or integrity verification failed."
        ) from None


# ==========================================
# DOWNLOAD CLOUD FILE
# ==========================================

def download_file(
    reference,
    owner_id,
    kind
):

    config, bucket = _connect()

    path = _object_path(
        reference,
        config,
        owner_id,
        kind
    )

    try:

        data = bucket.download(path)

    except Exception:

        raise StorageError(
            "Cloud file could not be retrieved."
        ) from None

    if not data:

        raise StorageError(
            "Stored cloud file is empty."
        )

    if len(data) > _maximum_bytes():

        raise StorageError(
            "Stored file exceeds the permitted size."
        )

    return data


# ==========================================
# VERIFY CLOUD FILE INTEGRITY
# ==========================================

def verify_file(
    reference,
    owner_id,
    kind,
    expected_hash
):

    expected_hash = _validate_hash(
        expected_hash
    )

    data = download_file(
        reference,
        owner_id,
        kind
    )

    current_hash = calculate_hash(data)

    return {

        "matches": current_hash == expected_hash,

        "stored_sha256": expected_hash,

        "current_sha256": current_hash,

        "size_bytes": len(data),

    }


# ==========================================
# DELETE CLOUD FILE
# ==========================================

def delete_file(
    reference,
    owner_id,
    kind
):

    config, bucket = _connect()

    path = _object_path(
        reference,
        config,
        owner_id,
        kind
    )

    try:

        bucket.remove([path])

        folder, filename = path.rsplit("/", 1)

        remaining = bucket.list(
            folder,
            {
                "search": filename,
                "limit": 100
            }
        )

        if any(
            item.get("name") == filename
            for item in remaining
        ):

            raise StorageError(
                "Cloud file deletion could not be confirmed."
            )

        return True

    except Exception:

        raise StorageError(
            "Cloud file deletion failed."
        ) from None