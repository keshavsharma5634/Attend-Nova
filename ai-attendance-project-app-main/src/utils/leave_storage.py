"""
Private file storage for leave applications, proof documents and teacher
signatures, backed by a Supabase Storage bucket named "leave-files".

The bucket must be PRIVATE. Files are never exposed by a public URL; the
app hands out short-lived signed links instead.
"""

import re

from src.database.config import supabase

BUCKET = "leave-files"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

ALLOWED_PROOF_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}


def safe_filename(name):
    """Keeps only characters that are safe inside a storage path."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name or "file")
    return cleaned[-80:]


def file_extension(name):
    """Lower-case extension without the dot, or an empty string."""
    if not name or "." not in name:
        return ""
    return name.rsplit(".", 1)[-1].lower()


def upload_bytes(path, data, content_type):
    """Uploads (or replaces) a file and returns its storage path."""
    supabase.storage.from_(BUCKET).upload(
        path=path,
        file=data,
        file_options={"content-type": content_type, "upsert": "true"},
    )
    return path


def download_bytes(path):
    """Returns the file content as bytes."""
    return supabase.storage.from_(BUCKET).download(path)


def get_signed_url(path, expires_in=300):
    """Returns a temporary link to a private file, or None on failure."""
    try:
        result = supabase.storage.from_(BUCKET).create_signed_url(path, expires_in)
    except Exception:
        return None

    if isinstance(result, dict):
        return result.get("signedURL") or result.get("signedUrl") or result.get("signed_url")
    return None
