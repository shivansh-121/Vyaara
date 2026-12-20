"""Object storage service supporting S3/MinIO and controlled local storage with SHA-256 checks."""

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".xlsx",
    ".xls",
    ".csv",
    ".txt",
    ".docx",
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class StoredObject:
    object_key: str
    sha256_hash: str
    size_bytes: int
    sanitized_filename: str


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "document.bin").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "document.bin"


def validate_upload(filename: str, content: bytes) -> str:
    settings = get_settings()
    if not content:
        raise ValueError("Uploaded file cannot be empty.")
    if len(content) > settings.max_upload_size_bytes:
        raise ValueError(f"File exceeds maximum allowed size ({settings.max_upload_size_bytes} bytes).")
    sanitized = sanitize_filename(filename)
    ext = Path(sanitized).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")
    return sanitized


class StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _s3_client(self):
        return boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint_url,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
        )

    def put_bytes(self, *, namespace: str, filename: str, content: bytes, validate_ext: bool = True) -> StoredObject:
        sanitized = validate_upload(filename, content) if validate_ext else sanitize_filename(filename)
        digest = hashlib.sha256(content).hexdigest()
        key = f"{namespace.strip('/')}/{uuid.uuid4().hex}_{sanitized}"

        if self.settings.storage_backend == "s3":
            client = self._s3_client()
            try:
                client.head_bucket(Bucket=self.settings.s3_bucket_name)
            except ClientError:
                client.create_bucket(Bucket=self.settings.s3_bucket_name)
            client.put_object(
                Bucket=self.settings.s3_bucket_name,
                Key=key,
                Body=content,
                Metadata={"sha256": digest},
            )
        else:
            base_dir = self.settings.local_storage_dir.resolve()
            target = (base_dir / key).resolve()
            if not target.is_relative_to(base_dir):
                raise ValueError("Invalid storage object path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

        return StoredObject(
            object_key=key,
            sha256_hash=digest,
            size_bytes=len(content),
            sanitized_filename=sanitized,
        )

    def get_bytes(self, object_key: str) -> bytes:
        if self.settings.storage_backend == "s3":
            client = self._s3_client()
            response = client.get_object(Bucket=self.settings.s3_bucket_name, Key=object_key)
            return response["Body"].read()
        base_dir = self.settings.local_storage_dir.resolve()
        target = (base_dir / object_key).resolve()
        if not target.is_relative_to(base_dir) or not target.exists():
            raise FileNotFoundError(f"Stored object not found: {object_key}")
        return target.read_bytes()
