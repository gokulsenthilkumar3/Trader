import hashlib
import hmac
from functools import lru_cache
import logging
from pathlib import Path
import re
import time

from fastapi import HTTPException

from app.core.config import settings

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".csv", ".txt", ".xlsx", ".docx"}
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/csv",
    "text/plain",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
}


def sanitize_filename(raw_name: str) -> str:
    base = Path(raw_name or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "trade_document.pdf"


def validate_upload_file(filename: str, content_type: str | None, data: bytes) -> tuple[str, str, str]:
    """Validate upload extension, MIME type, size limit, and compute SHA-256 digest."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
        )
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded document cannot be empty.")
    if len(data) > settings.document_max_upload_bytes:
        max_mb = round(settings.document_max_upload_bytes / (1024 * 1024), 1)
        raise HTTPException(status_code=413, detail=f"File exceeds {max_mb} MB limit.")
    ctype = (content_type or "application/pdf").split(";")[0].strip().lower()
    if ctype not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported Content-Type '{ctype}'.")
    # The declared type must be what the bytes really are (a renamed executable/HTML is rejected).
    signatures = {".pdf": (b"%PDF-",), ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
                  ".xlsx": (b"PK\x03\x04",), ".docx": (b"PK\x03\x04",)}
    if ext in signatures:
        if not data.startswith(signatures[ext]):
            raise HTTPException(status_code=400, detail=f"File content does not look like a valid {ext} document.")
    else:  # .csv / .txt must be text
        if b"\x00" in data[:8192]:
            raise HTTPException(status_code=400, detail="Text documents cannot contain binary data.")
    sha256_hex = hashlib.sha256(data).hexdigest()
    return safe_name, ctype, sha256_hex


logger = logging.getLogger("tradebridge.storage")


@lru_cache(maxsize=1)
def _s3_client():
    """Credentials come from the standard AWS variables or an instance role; s3_endpoint_url selects R2, MinIO, etc."""
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=settings.s3_endpoint_url or None,
                        config=Config(connect_timeout=5, read_timeout=20, retries={"max_attempts": 2}))


def _root_storage_path() -> Path:
    root = Path(settings.document_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_document_bytes(tenant_id: str, doc_id: str, safe_name: str, data: bytes) -> tuple[str, str]:
    """Persist bytes under a tenant-partitioned private key. Returns (backend, key)."""
    safe_tenant = re.sub(r"[^A-Za-z0-9_-]+", "_", tenant_id) or "default"
    rel_key = f"{safe_tenant}/{doc_id}_{safe_name}"
    if settings.document_storage_backend == "s3":
        try:
            _s3_client().put_object(Bucket=settings.s3_bucket, Key=rel_key, Body=data)
        except Exception as exc:
            logger.exception("Document upload to S3 failed")
            raise HTTPException(status_code=502, detail="Document storage is unavailable. Please try again.") from exc
        return "s3", rel_key
    target = (_root_storage_path() / rel_key).resolve()
    if not str(target).startswith(str(_root_storage_path())):
        raise HTTPException(status_code=400, detail="Invalid document storage path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "local", rel_key


def read_document_bytes(storage_key: str, backend: str = "local") -> bytes:
    """Read a stored document from the backend it was saved to, which may not be the one configured now."""
    if backend == "s3":
        client = _s3_client()
        try:
            return client.get_object(Bucket=settings.s3_bucket, Key=storage_key)["Body"].read()
        except client.exceptions.NoSuchKey as exc:
            raise HTTPException(status_code=404, detail="Stored document object not found.") from exc
        except Exception as exc:
            logger.exception("Document read from S3 failed")
            raise HTTPException(status_code=502, detail="Document storage is unavailable. Please try again.") from exc
    root = _root_storage_path()
    target = (root / storage_key).resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Stored document object not found.")
    return target.read_bytes()


def create_signed_download_params(doc_id: str, tenant_id: str, ttl_sec: int | None = None) -> tuple[int, str]:
    """Generate expiry timestamp and HMAC-SHA256 signature for time-limited document download."""
    exp = int(time.time()) + (ttl_sec if ttl_sec is not None else settings.document_signed_url_ttl_sec)
    msg = f"{doc_id}:{tenant_id}:{exp}".encode("utf-8")
    sig = hmac.new(settings.jwt_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return exp, sig


def verify_signed_download_params(doc_id: str, tenant_id: str, exp: int, sig: str) -> None:
    """Verify HMAC signature and expiry on temporary signed document links."""
    if int(time.time()) > int(exp):
        raise HTTPException(status_code=403, detail="Signed document link has expired.")
    msg = f"{doc_id}:{tenant_id}:{int(exp)}".encode("utf-8")
    expected = hmac.new(settings.jwt_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig or ""):
        raise HTTPException(status_code=403, detail="Invalid signed document signature.")


def storage_health() -> dict:
    if settings.document_storage_backend == "s3":
        try:
            _s3_client().head_bucket(Bucket=settings.s3_bucket)
            ok = True
        except Exception:
            ok = False
        return {"backend": "s3", "writable": ok, "path": settings.s3_bucket}
    root = _root_storage_path()
    return {
        "backend": settings.document_storage_backend,
        "writable": root.exists(),
        "path": str(root),
    }
